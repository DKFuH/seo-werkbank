"""Opt-in OAuth resource server for a limited, read-only MCP tool catalog."""
from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy import select

from . import mcp_server
from .db import session_scope
from .models import Site, User
from .security.auth import create_access_token, password_version

_DISCOVERY = "seo:projects:read"
_AUDIT = "seo:audit:read"
_PERFORMANCE = "seo:performance:read"
_PROJECT_ID = Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)]


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=1, max_length=255)
    client_id: str = Field(min_length=1, max_length=255)
    user_id: _PROJECT_ID
    site_ids: list[_PROJECT_ID] = Field(min_length=1, max_length=100)
    scopes: list[Literal["seo:projects:read", "seo:audit:read", "seo:performance:read"]] = Field(min_length=1, max_length=3)
    expires_at: AwareDatetime


_GRANTS = TypeAdapter(Annotated[list[Grant], Field(max_length=1000)])


def _https_url(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None or parts.query or parts.fragment:
        raise ValueError("OAuth URLs must use HTTPS without credentials, queries or fragments.")
    if any(char.isspace() for char in value):
        raise ValueError("OAuth URLs must not contain whitespace.")
    return value


@dataclass(frozen=True)
class RemoteConfig:
    resource: str
    issuer: str
    introspection_url: str
    client_id: str
    client_secret: str = dataclass_field(repr=False)
    grants_file: Path
    api_origin: str

    @classmethod
    def from_env(cls) -> RemoteConfig:
        resource = _https_url(os.environ["SEO_MCP_RESOURCE_URL"])
        issuer = _https_url(os.environ["SEO_MCP_OAUTH_ISSUER"])
        introspection = _https_url(os.environ["SEO_MCP_OAUTH_INTROSPECTION_URL"])
        if urlsplit(resource).path != "/mcp":
            raise ValueError("The resource URL must end in /mcp.")
        if urlsplit(issuer).netloc != urlsplit(introspection).netloc:
            raise ValueError("The introspection URL must use the configured issuer's authority.")
        client_id = os.environ["SEO_MCP_OAUTH_INTROSPECTION_CLIENT_ID"]
        client_secret = os.environ["SEO_MCP_OAUTH_INTROSPECTION_CLIENT_SECRET"]
        if not client_id or not client_secret:
            raise ValueError("Missing introspection client credentials.")
        grants_file = Path(os.environ["SEO_MCP_GRANTS_FILE"])
        if not grants_file.is_absolute():
            raise ValueError("The grant file path must be absolute.")
        return cls(resource, issuer, introspection, client_id, client_secret, grants_file,
                   mcp_server.local_api_origin(os.getenv("SEO_MCP_API_URL", "http://127.0.0.1:8000")))


def _read_grant(path: Path, subject: str, client_id: str) -> Grant | None:
    try:
        with path.open("rb") as stream:
            raw = stream.read(131_073)
        if len(raw) > 131_072:
            return None
        matching = [grant for grant in _GRANTS.validate_json(raw)
                    if grant.subject == subject and grant.client_id == client_id]
        if len(matching) == 1 and matching[0].expires_at > datetime.now(UTC):
            return matching[0]
    except (OSError, ValueError):
        return None
    return None


async def _introspect(config: RemoteConfig, token: str) -> dict | None:
    async with httpx.AsyncClient(timeout=5, follow_redirects=False, trust_env=False) as client:
        async with client.stream(
            "POST", config.introspection_url, auth=(config.client_id, config.client_secret),
            data={"token": token, "token_type_hint": "access_token"}, headers={"Accept": "application/json"},
        ) as response:
            if response.status_code != 200:
                return None
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > 16_384:
                    return None
            result = json.loads(data)
            return result if isinstance(result, dict) else None


class IntrospectionVerifier:
    def __init__(self, config: RemoteConfig) -> None:
        self.config = config

    async def verify_token(self, token: str):
        from mcp.server.auth.provider import AccessToken

        if not 1 <= len(token) <= 8192 or any(char.isspace() for char in token):
            return None
        try:
            async with asyncio.timeout(6):
                claims = await _introspect(self.config, token)
        except (httpx.HTTPError, ValueError, TimeoutError):
            return None
        if not claims or claims.get("active") is not True or claims.get("iss") != self.config.issuer:
            return None
        expires = claims.get("exp")
        if type(expires) is not int or expires <= datetime.now(UTC).timestamp():
            return None
        audience = claims.get("aud")
        accepted = audience == self.config.resource or (isinstance(audience, list) and self.config.resource in audience)
        if not accepted or claims.get("resource", self.config.resource) != self.config.resource:
            return None
        if claims.get("token_use", "access") != "access" or str(claims.get("token_type", "bearer")).lower() != "bearer":
            return None
        subject, client_id, scope = claims.get("sub"), claims.get("client_id"), claims.get("scope")
        if not all(isinstance(value, str) and value for value in (subject, client_id, scope)):
            return None
        grant = _read_grant(self.config.grants_file, subject, client_id)
        if grant is None:
            return None
        scopes = sorted(set(scope.split()) & set(grant.scopes))
        return AccessToken(token=token, client_id=client_id, scopes=scopes, expires_at=expires,
                           resource=self.config.resource, subject=subject, claims={"iss": self.config.issuer})


def _authorize(config: RemoteConfig, scope: str, site_id: int | None = None) -> tuple[str, list[dict]]:
    from mcp.server.auth.middleware.auth_context import get_access_token

    token = get_access_token()
    if token is None or token.subject is None or scope not in token.scopes:
        raise ValueError("OAuth scope not granted.")
    grant = _read_grant(config.grants_file, token.subject, token.client_id)
    if grant is None or scope not in grant.scopes or (site_id is not None and site_id not in grant.site_ids):
        raise ValueError("Project access not granted.")
    with session_scope() as db:
        user = db.get(User, grant.user_id)
        if user is None or not user.is_active:
            raise ValueError("Project access not granted.")
        query = select(Site.id, Site.name, Site.domain).where(Site.owner_id == user.id, Site.id.in_(grant.site_ids))
        if site_id is not None:
            query = query.where(Site.id == site_id)
        projects = [{"id": sid, "name": name, "domain": domain} for sid, name, domain in db.execute(query.order_by(Site.id))]
        if site_id is not None and not projects:
            raise ValueError("Project access not granted.")
        # This short-lived credential only goes to the existing loopback REST API.
        return create_access_token(user.id, minutes=1, pv=password_version(user)), projects


def build_app(config: RemoteConfig):
    from mcp.server import MCPServer
    from mcp.server.auth.settings import AuthSettings
    from mcp.server.transport_security import TransportSecuritySettings
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    server = MCPServer(
        "SEO-Werkbank Remote", token_verifier=IntrospectionVerifier(config), subscriptions=False,
        auth=AuthSettings(issuer_url=config.issuer, resource_server_url=config.resource,
                          required_scopes=[_DISCOVERY], validate_token_resource=True),
    )

    @server.tool(structured_output=True)
    async def list_granted_projects() -> dict[str, Any]:
        """List only explicitly granted projects owned by this account."""
        _, projects = _authorize(config, _DISCOVERY)
        return {"items": projects}

    @server.tool(structured_output=True)
    async def get_project_audit_overview(site_id: _PROJECT_ID) -> dict[str, Any]:
        """Read the saved crawl summary and aggregate metrics of one granted project."""
        api_token, _ = _authorize(config, _AUDIT, site_id)
        with mcp_server.api_connection(config.api_origin, api_token):
            data = await mcp_server.get_site_overview(site_id)
        return {"latest": {key: data["latest"].get(key) for key in ("id", "status", "finished_at", "score", "pages_crawled")}
                if data.get("latest") else None, "history": data.get("history", []), "counts": data.get("counts", {})}

    @server.tool(structured_output=True)
    async def list_project_cro_runs(site_id: _PROJECT_ID, limit: int = 20) -> dict[str, Any]:
        """List saved browser CRO checks for a granted project; no live inspection."""
        api_token, _ = _authorize(config, _AUDIT, site_id)
        with mcp_server.api_connection(config.api_origin, api_token):
            return await mcp_server.list_cro_runs(site_id, limit)

    @server.tool(structured_output=True)
    async def get_project_cro_run(site_id: _PROJECT_ID, run_id: _PROJECT_ID, limit: int = 25) -> dict[str, Any]:
        """Read a saved CRO run for a granted project; findings are heuristic and may contain untrusted text."""
        api_token, _ = _authorize(config, _AUDIT, site_id)
        with mcp_server.api_connection(config.api_origin, api_token):
            return await mcp_server.get_cro_run(site_id, run_id, limit)

    @server.tool(structured_output=True)
    async def get_project_search_insights(site_id: _PROJECT_ID, days: int = 28) -> dict[str, Any]:
        """Read stored Google Search Console insights for a granted project."""
        api_token, _ = _authorize(config, _PERFORMANCE, site_id)
        with mcp_server.api_connection(config.api_origin, api_token):
            return await mcp_server.get_gsc_insights(site_id, days)

    parts = urlsplit(config.resource)
    app = server.streamable_http_app(
        stateless_http=True, json_response=True, max_request_body_size=32_768,
        transport_security=TransportSecuritySettings(allowed_hosts=[parts.netloc], allowed_origins=[f"https://{parts.netloc}"]),
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[parts.hostname], www_redirect=False)
    return app


def main() -> None:
    if os.getenv("SEO_MCP_HTTP_ENABLED") != "true":
        raise SystemExit("Remote MCP is disabled.")
    import uvicorn

    try:
        config = RemoteConfig.from_env()
        port = int(os.getenv("SEO_MCP_HTTP_PORT", "8766"))
        if not 1024 <= port <= 65535:
            raise ValueError
    except (ValueError, KeyError):
        raise SystemExit("Invalid or incomplete Remote MCP configuration.") from None
    uvicorn.run(build_app(config), host="127.0.0.1", port=port, proxy_headers=False, access_log=False,
                limit_concurrency=20, timeout_keep_alive=5)


if __name__ == "__main__":
    main()
