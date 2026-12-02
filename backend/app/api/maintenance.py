"""Admin-only read access to the host-maintenance status allowlist."""
from __future__ import annotations

import json
import os
import re
import stat
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, StringConstraints

from ..config import APP_VERSION, get_settings
from ..maintenance_protocol import (
    ACTIONS,
    CONTROL_FILE,
    REQUEST_FILE,
    Action,
    ActionError,
    UpdateStage,
    read_message,
    valid_request,
)
from ..models import User
from ..security.auth import admin_user

router = APIRouter(prefix="/admin/maintenance", tags=["maintenance"])
MAX_STATUS_BYTES = 65_536
MAX_AGE = timedelta(hours=24)
MAX_CLOCK_SKEW = timedelta(minutes=5)
Commit = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{7,40}$")]
ImageID = Annotated[str, StringConstraints(pattern=r"^sha256:[a-f0-9]{64}$")]
BackupID = Annotated[str, StringConstraints(pattern=r"^[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}$")]


class DeploymentStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deployed_commit: Commit | None = None
    deployed_image_id: ImageID | None = None
    phase: Literal["planned", "backed_up", "built", "deploying", "verifying", "healthy", "failed"] | None = None
    target_commit: Commit | None = None
    candidate_image_id: ImageID | None = None
    update_available: bool | None = None
    update_check: Literal["ok", "failed"] | None = None
    available_commit: Commit | None = None
    checked_at: AwareDatetime | None = None
    checked_out_commit: Commit | None = None
    running_commit: Commit | None = None
    running_image_id: ImageID | None = None
    started_at: AwareDatetime | None = None
    last_healthcheck_at: AwareDatetime | None = None


class BackupStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    last_success_at: AwareDatetime | None = None
    last_failed_at: AwareDatetime | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    integrity: Literal["unknown", "verified", "failed"] = "unknown"
    last_backup_id: BackupID | None = None
    restore_test_at: AwareDatetime | None = None
    restore_test_backup_id: BackupID | None = None


ContainerStatus = Literal["unknown", "running", "available", "healthy", "unavailable"]


class ComponentStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app: ContainerStatus = "unknown"
    postgres: ContainerStatus = "unknown"
    searxng: ContainerStatus = "unknown"
    chromium: Literal["unknown", "available", "smoke_test_passed", "unavailable"] = "unknown"
    ollama: Literal["unknown", "available", "unavailable"] = "unknown"


class MaintenanceStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    generated_at: AwareDatetime
    deployment: DeploymentStatus = Field(default_factory=DeploymentStatus)
    backup: BackupStatus = Field(default_factory=BackupStatus)
    components: ComponentStatus = Field(default_factory=ComponentStatus)


class ActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Action
    backup_id: BackupID | None = None
    confirmed: StrictBool = False


class ActionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{32}$")]
    action: Action
    phase: Literal["queued", "running", "succeeded", "failed", "interrupted"]
    backup_id: BackupID | None = None
    recovery_image_id: ImageID | None = None
    stage: UpdateStage | None = None
    error_code: ActionError | None = None
    deployed_commit: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{40,64}$")] | None = None


def _controls() -> tuple[Path | None, dict]:
    settings = get_settings()
    empty = {"enabled": False, "online": False, "busy": False, "actions": [], "latest": None, "project": None}
    if not settings.maintenance_request_dir:
        return None, empty
    inbox = Path(settings.maintenance_request_dir) / REQUEST_FILE
    reported = read_message(Path(settings.maintenance_status_file).with_name(CONTROL_FILE)) or {}
    project = reported.get("project")
    if not isinstance(project, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", project):
        project = None
    stamp = reported.get("heartbeat")
    online = type(stamp) is int and -10 <= time.time() - stamp <= 30
    actions = reported.get("actions")
    actions = [item for item in ACTIONS if isinstance(actions, list) and item in actions]
    busy = os.path.lexists(inbox)
    latest = None
    try:
        if reported.get("latest"):
            latest = ActionResult.model_validate(reported["latest"])
        pending = read_message(inbox) if busy else None
        if valid_request(pending) and (latest is None or latest.id != pending["id"]):
            latest = ActionResult(id=pending["id"], action=pending["action"], phase="queued", backup_id=pending["backup_id"])
    except ValueError:
        latest = None
    if latest and latest.phase == "running" and latest.stage == "restart_worker":
        busy = True
    return inbox, {"enabled": True, "online": online, "busy": busy, "actions": actions, "project": project,
                   "latest": latest.model_dump() if latest else None}


@router.get("/actions")
def maintenance_actions(user: User = Depends(admin_user)) -> dict:
    return _controls()[1]


@router.post("/actions", status_code=202)
def request_maintenance_action(body: ActionRequest, user: User = Depends(admin_user)) -> dict:
    inbox, state = _controls()
    if inbox is None or not state["online"]:
        raise HTTPException(503, "Der Wartungsdienst ist nicht erreichbar.")
    if body.action not in state["actions"]:
        raise HTTPException(403, "Diese Aktion ist auf dem Docker-Host nicht freigegeben.")
    payload = {**body.model_dump(), "id": uuid4().hex, "created_at": int(time.time())}
    if not valid_request(payload):
        if body.action == "update_auto":
            raise HTTPException(422, "Bestätige die Installation. Das Update legt die benötigte Sicherung automatisch an.")
        raise HTTPException(422, "Bestätigung oder Backup-ID für diese Aktion fehlt oder ist ungültig.")
    if state["busy"]:
        raise HTTPException(409, "Ein Wartungsauftrag läuft bereits.")
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(inbox, flags, 0o644), "wb") as stream:
            stream.write(json.dumps(payload).encode("utf-8"))
    except FileExistsError as exc:
        raise HTTPException(409, "Ein Wartungsauftrag läuft bereits.") from exc
    except OSError as exc:
        raise HTTPException(503, "Der Wartungsauftrag konnte nicht übergeben werden.") from exc
    return {"id": payload["id"], "phase": "queued"}


def _unavailable(reason: str) -> dict:
    return {"available": False, "fresh": False, "reason": reason, "status": None, "app_version": APP_VERSION}


@router.get("/status")
def maintenance_status(user: User = Depends(admin_user)) -> dict:
    del user
    path = Path(get_settings().maintenance_status_file)
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            return _unavailable("invalid_file")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return _unavailable("invalid_file")
            raw = stream.read(MAX_STATUS_BYTES + 1)
    except FileNotFoundError:
        return _unavailable("missing")
    except OSError:
        return _unavailable("unreadable")
    if len(raw) > MAX_STATUS_BYTES:
        return _unavailable("too_large")
    try:
        payload = json.loads(raw)
        status = MaintenanceStatus.model_validate(payload)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return _unavailable("invalid")
    age = datetime.now(UTC) - status.generated_at
    fresh = -MAX_CLOCK_SKEW <= age <= MAX_AGE
    return {
        "available": True,
        "fresh": fresh,
        "reason": "ok" if fresh else "future" if age < -MAX_CLOCK_SKEW else "stale",
        "status": status.model_dump(mode="json"),
        "app_version": APP_VERSION,
    }
