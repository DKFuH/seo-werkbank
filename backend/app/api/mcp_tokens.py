"""Issue project credentials and serve the bounded MCP tool catalog."""
from __future__ import annotations

import hashlib
import re
import secrets
from datetime import UTC, timedelta
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, StringConstraints, validate_call
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..mcp_server import TOKEN_PREFIX, TOOLS, request_json, rest_scope
from ..models import Crawl, McpToken, Site, User, utcnow
from ..security.auth import create_access_token, current_user, get_site_for, password_version

router = APIRouter(prefix="/mcp", tags=["mcp"])
_bearer = HTTPBearer(auto_error=False)
_token = re.compile(re.escape(TOKEN_PREFIX) + r"[A-Za-z0-9_-]{43}")
_resource = re.compile(r"/api/(sites|crawls)/([1-9][0-9]*)(?:/.*)?")
_tools = {name: validate_call(tool) for name, tool in TOOLS.items()}


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    site_id: int
    expires_in_days: Literal[7, 30, 90] = 30


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _metadata(row: McpToken, current_password_version: str) -> dict:
    status = "active"
    if row.password_version != current_password_version:
        status = "invalidated"
    elif row.expires_at <= utcnow():
        status = "expired"
    return {"id": row.id, "name": row.name, "site_id": row.site_id, "scope": "project:read",
            "created_at": row.created_at.replace(tzinfo=UTC), "expires_at": row.expires_at.replace(tzinfo=UTC), "status": status}


@router.get("/tokens")
def list_mcp_tokens(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    tokens = db.scalars(select(McpToken).where(McpToken.owner_id == user.id).order_by(McpToken.id.desc()))
    revision = password_version(user)
    return [_metadata(token, revision) for token in tokens]


@router.post("/tokens", status_code=201)
def create_mcp_token(body: TokenRequest, response: Response, user: User = Depends(current_user),
                     db: Session = Depends(get_db)) -> dict:
    get_site_for(db, user, body.site_id)
    if db.scalar(select(func.count()).select_from(McpToken).where(McpToken.owner_id == user.id)) >= 30:
        raise HTTPException(409, "Widerrufe zuerst ein vorhandenes MCP-Token.")
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = McpToken(owner_id=user.id, site_id=body.site_id, name=body.name, digest=_digest(token),
                   password_version=password_version(user), expires_at=utcnow() + timedelta(days=body.expires_in_days))
    db.add(row)
    db.commit()
    db.refresh(row)
    response.headers["Cache-Control"] = "no-store"
    return {**_metadata(row, password_version(user)), "token": token}


@router.delete("/tokens/{token_id}", status_code=204)
def revoke_mcp_token(token_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> None:
    row = db.scalar(select(McpToken).where(McpToken.id == token_id, McpToken.owner_id == user.id))
    if row is None:
        raise HTTPException(404, "MCP-Token nicht gefunden.")
    db.delete(row)
    db.commit()


def _project_path(db: Session, path: str, site_id: int) -> str:
    if path == "/api/sites":
        return f"/api/sites/{site_id}"
    resource = _resource.fullmatch(path)
    if resource:
        kind, identifier = resource.groups()
        if kind == "sites" and int(identifier) == site_id:
            return path
        if kind == "crawls":
            crawl = db.get(Crawl, int(identifier))
            if crawl is not None and crawl.site_id == site_id:
                return path
    raise HTTPException(404, "Ressource für dieses MCP-Token nicht verfügbar.")


@router.post("/read/{tool_name}")
async def read_mcp_tool(tool_name: str, request: Request, arguments: dict = Body(default_factory=dict),
                        credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
                        db: Session = Depends(get_db)) -> dict | list:
    token = credentials.credentials if credentials else ""
    row = db.scalar(select(McpToken).where(McpToken.digest == _digest(token))) if _token.fullmatch(token) else None
    owner = db.get(User, row.owner_id) if row is not None else None
    if (row is None or row.expires_at <= utcnow() or owner is None or not owner.is_active
            or row.password_version != password_version(owner)):
        raise HTTPException(401, "Ungültiges oder abgelaufenes MCP-Token.")
    site = db.get(Site, row.site_id)
    if site is None or site.owner_id != owner.id:
        raise HTTPException(404, "Projekt für dieses MCP-Token nicht verfügbar.")
    tool = _tools.get(tool_name)
    if tool is None:
        raise HTTPException(404, "MCP-Werkzeug nicht gefunden.")
    internal_token = create_access_token(owner.id, minutes=1, pv=password_version(owner))
    transport = httpx.ASGITransport(app=request.app)
    async with httpx.AsyncClient(base_url="http://127.0.0.1", transport=transport, follow_redirects=False) as client:
        async def scoped_read(path: str, params: dict | None) -> dict | list:
            scoped_path = _project_path(db, path, site.id)
            data = await request_json(client, "GET", scoped_path, internal_token, params=params)
            return [data] if path == "/api/sites" else data

        scope = rest_scope.set(scoped_read)
        try:
            return await tool(**arguments)
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, "Ungültige Eingabe oder MCP-Antwort außerhalb der zulässigen Grenzen.") from exc
        finally:
            rest_scope.reset(scope)
