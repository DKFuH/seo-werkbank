"""Bounded file protocol shared by the admin API and the optional Docker host worker."""
from __future__ import annotations

import json
import os
import re
import stat
import tempfile
import time
from pathlib import Path
from typing import Literal, get_args

BACKUP_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}")
REQUEST_ID = re.compile(r"[a-f0-9]{32}")
Action = Literal["refresh", "check_update", "backup", "verify_backup", "restart_app", "rollback_plan",
                 "update_auto", "update", "resume_update"]
ACTIONS = get_args(Action)
UpdateStage = Literal["preflight", "backup", "verify_backup", "recovery_image", "download", "build",
                      "deploy", "healthcheck", "restart_worker", "up_to_date"]
ActionError = Literal["dirty_worktree", "maintenance_locked", "update_check_failed", "source_unhealthy",
                      "resume_unavailable", "recovery_pending", "backup_project_mismatch", "backup_image_mismatch",
                      "recovery_image_mismatch", "compose_changed", "action_disabled", "target_not_fast_forward"]
WITH_BACKUP_ID = {"verify_backup", "update"}
DISRUPTIVE = {"backup", "restart_app", "update_auto", "update", "resume_update"}
REQUEST_FILE = "request.json"
CONTROL_FILE = "controls.json"
MAX_BYTES = 4096


def read_message(path: Path) -> dict | None:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return None
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None
            raw = stream.read(MAX_BYTES + 1)
        data = json.loads(raw) if len(raw) <= MAX_BYTES else None
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def valid_request(payload: dict | None) -> bool:
    if not payload or set(payload) != {"id", "action", "backup_id", "confirmed", "created_at"}:
        return False
    request_id, action, backup_id, confirmed, created = (
        payload[key] for key in ("id", "action", "backup_id", "confirmed", "created_at")
    )
    return (
        isinstance(request_id, str) and REQUEST_ID.fullmatch(request_id) is not None
        and isinstance(action, str) and action in ACTIONS
        and (isinstance(backup_id, str) and BACKUP_ID.fullmatch(backup_id) is not None
             if action in WITH_BACKUP_ID else backup_id is None)
        and type(confirmed) is bool and (confirmed or action not in DISRUPTIVE)
        and type(created) is int and -10 <= time.time() - created <= 120
    )


def write_control(path: Path, payload: dict) -> None:
    fd, filename = tempfile.mkstemp(dir=path.parent, prefix=".controls-")
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "posix":
            temporary.chmod(0o644)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
