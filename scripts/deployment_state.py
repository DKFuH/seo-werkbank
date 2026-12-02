"""Persistent, host-side deployment state for the Docker update workflow."""
from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_VERSION = 1
VALID_PHASES = {
    "planned", "backed_up", "built", "deploying",
    "verifying", "healthy", "failed",
}


class DeploymentError(ValueError):
    def __init__(self, message: str, *, reason: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass
class DeploymentState:
    deployed_commit: str
    deployed_image_id: str
    target_commit: str | None = None
    candidate_image_id: str | None = None
    backup_id: str | None = None
    phase: str = "healthy"
    updated_at: str = ""
    recovery_image_id: str | None = None

    def __post_init__(self) -> None:
        if self.phase not in VALID_PHASES:
            raise DeploymentError("Unknown deployment phase.")
        if not self.updated_at:
            self.updated_at = datetime.now(UTC).isoformat()


def read_state(path: Path) -> DeploymentState | None:
    if not path.is_file():
        return None
    raw = path.read_bytes()
    if len(raw) > 32_768:
        raise DeploymentError("Deployment state is too large.")
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DeploymentError("Deployment state is invalid JSON.") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise DeploymentError("Deployment state schema is unsupported.")
    try:
        return DeploymentState(
            deployed_commit=payload["deployed_commit"],
            deployed_image_id=payload["deployed_image_id"],
            target_commit=payload.get("target_commit"),
            candidate_image_id=payload.get("candidate_image_id"),
            backup_id=payload.get("backup_id"),
            phase=payload.get("phase", "healthy"),
            updated_at=payload.get("updated_at", ""),
            recovery_image_id=payload.get("recovery_image_id"),
        )
    except (KeyError, TypeError) as exc:
        raise DeploymentError("Deployment state fields are incomplete.") from exc


def write_state(path: Path, state: DeploymentState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    state.updated_at = datetime.now(UTC).isoformat()
    payload = {"schema_version": SCHEMA_VERSION, **asdict(state)}
    data = json.dumps(payload, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    fd, temporary = _exclusive_temp(path)
    try:
        os.write(fd, data)
        os.close(fd)
        fd = -1
        os.replace(temporary, path)
        if os.name == "posix":
            path.chmod(0o600)
    finally:
        if fd >= 0:
            os.close(fd)
        temporary.unlink(missing_ok=True)


def _exclusive_temp(path: Path) -> tuple[int, Path]:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    return fd, temporary


def needs_update(state: DeploymentState | None, target_commit: str, running_image_id: str) -> bool:
    if state is None:
        return True
    return (
        state.phase != "healthy"
        or state.deployed_commit != target_commit
        or state.deployed_image_id != running_image_id
    )


def git_output(root: Path, args: Iterable[str]) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or "git command failed"
        raise DeploymentError(detail)
    return result.stdout.strip()
