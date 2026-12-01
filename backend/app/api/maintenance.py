"""Admin-only read access to the host-maintenance status allowlist."""
from __future__ import annotations

import json
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from ..config import get_settings
from ..models import User
from ..security.auth import admin_user

router = APIRouter(prefix="/admin/maintenance", tags=["maintenance"])
MAX_STATUS_BYTES = 65_536
MAX_AGE = timedelta(hours=24)


class DeploymentStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    deployed_commit: str | None = None
    deployed_image_id: str | None = None
    phase: Literal["planned", "backed_up", "built", "deploying", "verifying", "healthy", "failed"] | None = None
    target_commit: str | None = None
    candidate_image_id: str | None = None
    update_available: bool | None = None
    checked_at: str | None = None


class BackupStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    last_success_at: str | None = None
    last_failed_at: str | None = None
    size_bytes: int | None = Field(default=None, ge=0)
    integrity: Literal["unknown", "verified", "failed"] = "unknown"
    restore_test_at: str | None = None


class ComponentStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    postgres: Literal["unknown", "available", "healthy", "unavailable"] = "unknown"
    searxng: Literal["unknown", "available", "healthy", "unavailable"] = "unknown"
    chromium: Literal["unknown", "available", "smoke_test_passed", "unavailable"] = "unknown"
    ollama: Literal["unknown", "available", "unavailable"] = "unknown"


class MaintenanceStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    generated_at: str
    deployment: DeploymentStatus = Field(default_factory=DeploymentStatus)
    backup: BackupStatus = Field(default_factory=BackupStatus)
    components: ComponentStatus = Field(default_factory=ComponentStatus)


def _fresh(generated_at: str) -> bool:
    try:
        timestamp = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        return datetime.now(UTC) - timestamp <= MAX_AGE
    except (TypeError, ValueError):
        return False


@router.get("/status")
def maintenance_status(user: User = Depends(admin_user)) -> dict:
    del user
    path = Path(get_settings().maintenance_status_file)
    if not path.is_file():
        return {"available": False, "fresh": False, "reason": "missing", "status": None}
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return {"available": False, "fresh": False, "reason": "invalid_file", "status": None}
    raw = path.read_bytes()
    if len(raw) > MAX_STATUS_BYTES:
        return {"available": False, "fresh": False, "reason": "too_large", "status": None}
    try:
        payload = json.loads(raw)
        status = MaintenanceStatus.model_validate(payload)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return {"available": False, "fresh": False, "reason": "invalid", "status": None}
    fresh = _fresh(status.generated_at)
    return {
        "available": True,
        "fresh": fresh,
        "reason": "ok" if fresh else "stale",
        "status": status.model_dump(mode="json"),
    }
