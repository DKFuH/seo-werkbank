"""Issue project credentials and serve the bounded MCP tool catalog."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
from datetime import UTC, timedelta
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator, validate_call
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..backlink_inputs import BacklinkIn
from ..crawler.engine import CrawlConfig
from ..db import get_db
from ..mcp_server import TOKEN_PREFIX, TOOLS, request_json, rest_scope
from ..models import Backlink, Crawl, Job, McpToken, SeoWorkItem, Site, User, utcnow
from ..security.auth import create_access_token, current_user, get_site_for, password_version
from .cro import RunIn as CroRunIn
from .cro import create_run as create_cro_run
from .integrations import _save_backlink, backlink_verify
from .intelligence_operations import CaptureIn, create_snapshot
from .sites import start_crawl
from .workflow import STATES, ItemIn, ItemPatch, Status, _item_out, create_item, delete_item, update_item

router = APIRouter(prefix="/mcp", tags=["mcp"])
_bearer = HTTPBearer(auto_error=False)
_token = re.compile(re.escape(TOKEN_PREFIX) + r"[A-Za-z0-9_-]{43}")
_resource = re.compile(r"/api/(sites|crawls)/([1-9][0-9]*)(?:/.*)?")
_tools = {name: validate_call(tool) for name, tool in TOOLS.items()}
_REQUEST_KIND = "mcp_action_request"
_REQUEST_TTL = timedelta(minutes=30)


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    site_id: int
    expires_in_days: Literal[7, 30, 90] = 30
    allow_action_requests: bool = False


class ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    site_id: int
    action: Literal["crawl", "report_snapshot", "backlink_save", "backlink_verify", "measure_create", "measure_status", "measure_delete", "cro_check"]
    cro_urls: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)]] | None = Field(default=None, min_length=1, max_length=25)
    cro_source: Literal["auto", "matomo", "ga4", "gsc"] | None = None
    backlink_id: Annotated[int, Field(gt=0, le=2_147_483_647)] | None = None
    backlink: BacklinkIn | None = None

    measure: ItemIn | None = None
    work_item_id: Annotated[int, Field(gt=0, le=2_147_483_647)] | None = None
    status: Status | None = None

    @model_validator(mode="after")
    def check_payload(self):
        if self.action == "cro_check":
            if not self.cro_urls:
                raise ValueError("CRO URLs are required.")
        elif self.cro_urls is not None or self.cro_source is not None:
            raise ValueError("CRO fields are only available for cro_check.")
        if (self.backlink is not None or self.backlink_id is not None) and self.action != "backlink_save":
            raise ValueError("Backlink fields are only available for backlink_save.")
        if self.action == "backlink_save" and self.backlink is None:
            raise ValueError("Backlink data is required.")
        if self.action == "measure_create":
            if self.measure is None or self.work_item_id is not None or self.status is not None:
                raise ValueError("A new measure is required.")
        elif self.action in ("measure_status", "measure_delete"):
            if self.measure is not None or self.work_item_id is None or (self.status is None) != (self.action == "measure_delete"):
                raise ValueError("A measure ID and, for status changes, a status are required.")
        elif self.measure is not None or self.work_item_id is not None or self.status is not None:
            raise ValueError("Measure fields are unavailable for this action.")
        return self


class ActionStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: Annotated[int, Field(gt=0, le=2_147_483_647)]


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def _edit_hash(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=True).encode("ascii")).hexdigest()


def _backlink_for_edit(db: Session, site_id: int, backlink_id: int, *, lock: bool = False) -> Backlink:
    stmt = select(Backlink).where(Backlink.site_id == site_id, Backlink.id == backlink_id)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise HTTPException(404, "Backlink in diesem Projekt nicht gefunden.")
    return row


def _backlink_revision(row: Backlink) -> str:
    return _edit_hash({"first_seen": row.first_seen.isoformat(), "source_url": row.source_url,
                       "target_url": row.target_url, "anchor": row.anchor, "assessment": row.assessment})


def _measure_for_edit(db: Session, site_id: int, item_id: int, *, lock: bool = False) -> SeoWorkItem:
    stmt = select(SeoWorkItem).where(SeoWorkItem.site_id == site_id, SeoWorkItem.id == item_id)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise HTTPException(404, "Maßnahme in diesem Projekt nicht gefunden.")
    return row


def _metadata(row: McpToken, current_password_version: str) -> dict:
    status = "active"
    if row.password_version != current_password_version:
        status = "invalidated"
    elif row.expires_at <= utcnow():
        status = "expired"
    return {"id": row.id, "name": row.name, "site_id": row.site_id, "scope": "project:read",
            "created_at": row.created_at.replace(tzinfo=UTC), "expires_at": row.expires_at.replace(tzinfo=UTC),
            "status": status, "allow_action_requests": row.allow_action_requests}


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
                   allow_action_requests=body.allow_action_requests,
                   action_grant_id=secrets.token_hex(16) if body.allow_action_requests else None,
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
    if path in ("/api/health", "/api/search-capabilities"):
        return path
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


def _managed_token(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
                   db: Session = Depends(get_db)) -> tuple[McpToken, User, Site]:
    token = credentials.credentials if credentials else ""
    row = db.scalar(select(McpToken).where(McpToken.digest == _digest(token))) if _token.fullmatch(token) else None
    owner = db.get(User, row.owner_id) if row is not None else None
    if (row is None or row.expires_at <= utcnow() or owner is None or not owner.is_active
            or row.password_version != password_version(owner)):
        raise HTTPException(401, "Ungültiges oder abgelaufenes MCP-Token.")
    site = db.get(Site, row.site_id)
    if site is None or site.owner_id != owner.id:
        raise HTTPException(404, "Projekt für dieses MCP-Token nicht verfügbar.")
    return row, owner, site


@router.post("/read/{tool_name}")
async def read_mcp_tool(tool_name: str, request: Request, arguments: dict = Body(default_factory=dict),
                        grant: tuple[McpToken, User, Site] = Depends(_managed_token),
                        db: Session = Depends(get_db)) -> dict | list:
    _, owner, site = grant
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


@router.post("/action-requests")
def request_action(body: ActionRequest, grant: tuple[McpToken, User, Site] = Depends(_managed_token),
                  db: Session = Depends(get_db)) -> dict:
    token, owner, site = grant
    if site.id != body.site_id:
        raise HTTPException(404, "Projekt für dieses MCP-Token nicht verfügbar.")
    if not token.allow_action_requests or token.action_grant_id is None:
        raise HTTPException(403, "Dieses MCP-Token darf keine Aktionen anfragen.")
    payload = {}
    if body.action == "cro_check":
        payload = {"cro_urls": list(dict.fromkeys(body.cro_urls)), "cro_source": body.cro_source or "auto"}
    if body.backlink is not None:
        payload = {"backlink": body.backlink.model_dump(mode="json"), "backlink_id": body.backlink_id}
        if body.backlink_id is not None:
            row = _backlink_for_edit(db, site.id, body.backlink_id)
            payload["backlink_revision"] = _backlink_revision(row)
        payload["proposal_hash"] = _edit_hash(payload)
    if body.action == "measure_create":
        payload = {"measure": body.measure.model_dump(mode="json")}
    elif body.action in ("measure_status", "measure_delete"):
        row = _measure_for_edit(db, site.id, body.work_item_id)
        if body.action == "measure_status" and body.status not in STATES[row.kind]:
            raise HTTPException(422, "Status für diesen Vorgangstyp ungültig.")
        payload = {"work_item_id": row.id, "measure_current": _item_out(row),
                   "measure_revision": _edit_hash(_item_out(row))}
        if body.status is not None:
            payload["status"] = body.status
    if payload and "proposal_hash" not in payload:
        payload["proposal_hash"] = _edit_hash(payload)
    scope = (
        Job.owner_id == owner.id, Job.site_id == site.id, Job.kind == _REQUEST_KIND,
        Job.status == "pending_approval", Job.created_at > utcnow() - _REQUEST_TTL,
        Job.result["token_id"].as_integer() == token.id,
        Job.result["action_grant_id"].as_string() == token.action_grant_id,
        Job.result["action"].as_string() == body.action,
    )
    if payload:
        scope += (Job.result["proposal_hash"].as_string() == payload["proposal_hash"],)
    pending = db.scalar(select(Job).where(*scope).order_by(Job.id.desc()).limit(1))
    if pending is None:
        pending = Job(kind=_REQUEST_KIND, owner_id=owner.id, site_id=site.id, status="pending_approval",
                      result={"token_id": token.id, "action_grant_id": token.action_grant_id, "action": body.action, **payload})
        db.add(pending)
        db.commit()
    return {"id": pending.id, "status": "pending_approval", "approval": "Einstellungen → MCP"}


@router.post("/action-status")
def action_status(body: ActionStatusRequest, grant: tuple[McpToken, User, Site] = Depends(_managed_token),
                  db: Session = Depends(get_db)) -> dict:
    token, owner, site = grant
    if token.action_grant_id is None:
        raise HTTPException(404, "MCP-Anfrage nicht gefunden.")
    job = db.scalar(select(Job).where(
        Job.id == body.request_id, Job.owner_id == owner.id, Job.site_id == site.id,
        Job.kind == _REQUEST_KIND, Job.result["token_id"].as_integer() == token.id,
        Job.result["action_grant_id"].as_string() == token.action_grant_id,
    ))
    if job is None:
        raise HTTPException(404, "MCP-Anfrage nicht gefunden.")
    status = {"completed": "approved", "cancelled": "rejected"}.get(job.status, job.status)
    if status == "pending_approval" and job.created_at <= utcnow() - _REQUEST_TTL:
        status = "expired"
    result = {"id": job.id, "status": status, "action": job.result["action"],
              **{key: job.result[key] for key in ("crawl_id", "report_id", "backlink_id", "verification_job_id", "work_item_id", "cro_run_id", "cro_job_id")
                 if job.status == "completed" and key in job.result}}
    if "verification_job_id" in result:
        verification = db.scalar(select(Job).where(
            Job.id == result["verification_job_id"], Job.site_id == site.id,
            Job.owner_id == owner.id, Job.kind == "backlink_verify",
        ))
        if verification is not None:
            result["verification"] = {"status": verification.status, "progress": verification.progress,
                                      "counts": verification.result if verification.status == "completed" else {}}
    return result


@router.get("/action-requests")
def list_action_requests(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.execute(select(Job, Site, McpToken).join(Site, Site.id == Job.site_id)
                      .join(McpToken, McpToken.id == Job.result["token_id"].as_integer()).where(
        Job.owner_id == user.id, Site.owner_id == user.id, McpToken.owner_id == user.id,
        McpToken.site_id == Site.id, McpToken.allow_action_requests.is_(True),
        McpToken.action_grant_id == Job.result["action_grant_id"].as_string(),
        McpToken.password_version == password_version(user), McpToken.expires_at > utcnow(),
        Job.kind == _REQUEST_KIND, Job.status == "pending_approval", Job.created_at > utcnow() - _REQUEST_TTL,
    ).order_by(Job.id.desc()).limit(30))
    return [{"id": job.id, "action": job.result["action"], "site_name": site.name, "site_url": site.url, "token_name": token.name,
             "expires_at": (job.created_at + _REQUEST_TTL).replace(tzinfo=UTC),
             **{key: job.result[key] for key in ("backlink", "backlink_id", "measure", "work_item_id", "measure_current", "status", "cro_urls", "cro_source") if key in job.result}}
            for job, site, token in rows]


@router.post("/action-requests/{request_id}/{decision}")
async def decide_action_request(request_id: int, decision: Literal["approve", "reject"],
                               user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    job = db.scalar(select(Job).where(Job.id == request_id, Job.owner_id == user.id, Job.kind == _REQUEST_KIND,
                                     Job.status == "pending_approval", Job.created_at > utcnow() - _REQUEST_TTL))
    if job is None:
        raise HTTPException(404, "Offene MCP-Anfrage nicht gefunden.")
    site = get_site_for(db, user, job.site_id)
    token = db.get(McpToken, job.result["token_id"])
    if (token is None or not token.allow_action_requests or token.site_id != site.id or token.owner_id != user.id
            or token.action_grant_id is None or token.action_grant_id != job.result.get("action_grant_id")
            or token.expires_at <= utcnow() or token.password_version != password_version(user)):
        raise HTTPException(409, "Das zugehörige MCP-Token ist nicht mehr berechtigt.")
    status = "running" if decision == "approve" else "cancelled"
    still_eligible = select(McpToken.id).where(
        McpToken.id == token.id, McpToken.allow_action_requests.is_(True), McpToken.expires_at > utcnow(),
        McpToken.password_version == password_version(user),
        McpToken.action_grant_id == job.result["action_grant_id"],
    ).exists()
    changed = db.execute(update(Job).where(
        Job.id == job.id, Job.status == "pending_approval", Job.created_at > utcnow() - _REQUEST_TTL, still_eligible,
    ).values(status=status))
    if changed.rowcount != 1:
        raise HTTPException(409, "Diese Anfrage wurde bereits entschieden.")
    db.commit()
    if decision == "reject":
        return {"status": "rejected"}
    try:
        if job.result["action"] == "crawl":
            config = CrawlConfig(**(site.crawl_config or {}))
            result = {"crawl_id": start_crawl(db, site, user, config).id}
        elif job.result["action"] == "cro_check":
            started = await create_cro_run(site.id, CroRunIn(urls=job.result["cro_urls"], source=job.result["cro_source"]), user, db)
            result = {"cro_run_id": started["id"], "cro_job_id": started["job_id"]}
        elif job.result["action"] == "report_snapshot":
            result = {"report_id": create_snapshot(site.id, CaptureIn(), user, db)["id"]}
        elif job.result["action"] == "backlink_save":
            proposal = BacklinkIn.model_validate(job.result["backlink"])
            backlink_id = job.result.get("backlink_id")
            row = None
            if backlink_id is not None:
                row = _backlink_for_edit(db, site.id, backlink_id, lock=True)
                if _backlink_revision(row) != job.result.get("backlink_revision"):
                    raise HTTPException(409, "Der Backlink wurde seit dem Vorschlag geändert.")
            result = {"backlink_id": _save_backlink(db, site, proposal, row)["id"]}
        elif job.result["action"] == "measure_create":
            result = {"work_item_id": create_item(site.id, ItemIn.model_validate(job.result["measure"]), user, db)["id"]}
        elif job.result["action"] in ("measure_status", "measure_delete"):
            item_id = job.result["work_item_id"]
            row = _measure_for_edit(db, site.id, item_id, lock=True)
            if _edit_hash(_item_out(row)) != job.result.get("measure_revision"):
                raise HTTPException(409, "Die Maßnahme wurde seit dem Vorschlag geändert.")
            if job.result["action"] == "measure_status":
                update_item(site.id, item_id, ItemPatch(status=job.result["status"]), user, db)
            else:
                delete_item(site.id, item_id, user, db)
            result = {"work_item_id": item_id}
        elif job.result["action"] == "backlink_verify":
            verification = await backlink_verify(site.id, limit=300, estimate_relevance=False, user=user, db=db)
            result = {"verification_job_id": verification["job_id"]}
        else:
            raise HTTPException(422, "Unbekannte MCP-Aktion.")
    except (HTTPException, ValueError):
        job.status, job.finished_at = "failed", utcnow()
        db.commit()
        raise
    job.status, job.finished_at = "completed", utcnow()
    job.result = {**job.result, **result}
    db.commit()
    return {"status": "approved", **result}
