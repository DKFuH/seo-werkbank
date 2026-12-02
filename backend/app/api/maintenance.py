"""Admin-only read access to the host-maintenance status allowlist."""
from __future__ import annotations

import json
import os
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from ..config import APP_VERSION, get_settings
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
