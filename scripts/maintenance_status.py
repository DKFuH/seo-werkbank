"""Export a safe, allowlisted maintenance status for the web application."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

_COMMIT = re.compile(r"[a-f0-9]{7,40}")
_IMAGE = re.compile(r"sha256:[a-f0-9]{64}")


def _identifier(pattern: re.Pattern, value: object) -> str | None:
    return value if isinstance(value, str) and pattern.fullmatch(value) else None

def write_status(status_dir: Path, payload: dict) -> Path:
    status_dir.mkdir(parents=True, exist_ok=True)
    path = status_dir / "maintenance-status.json"
    temporary = status_dir / f".maintenance-status.{os.getpid()}.tmp"
    data = json.dumps(payload, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            fd = -1
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if os.name == "posix":
            # Only the allowlisted status is shared with the non-root container.
            temporary.chmod(0o644)
        os.replace(temporary, path)
    finally:
        if fd >= 0:
            os.close(fd)
        temporary.unlink(missing_ok=True)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a read-only maintenance status allowlist")
    parser.add_argument("--status-dir", type=Path, default=Path("data/maintenance-status"))
    parser.add_argument("--backup-dir", type=Path)
    parser.add_argument("--backup-id")
    args = parser.parse_args()
    if bool(args.backup_dir) != bool(args.backup_id):
        parser.error("--backup-dir and --backup-id must be supplied together")
    root = Path(__file__).resolve().parent.parent
    try:
        from deployment_state import read_state

        state = read_state(root / "data" / "deployment-state.json")
    except (ValueError, OSError):
        state = None
    deployment = {}
    if state is not None:
        deployment = {
            "deployed_commit": _identifier(_COMMIT, state.deployed_commit),
            "deployed_image_id": _identifier(_IMAGE, state.deployed_image_id),
            "phase": state.phase,
            "target_commit": _identifier(_COMMIT, state.target_commit),
            "candidate_image_id": _identifier(_IMAGE, state.candidate_image_id),
        }
    checked_at = datetime.now(UTC)
    backup = {"integrity": "unknown"}
    if args.backup_id:
        from backup_integrity import BackupError, verify_backup
        try:
            size = verify_backup(args.backup_dir, args.backup_id)
            backup = {
                "integrity": "verified", "size_bytes": size,
                "last_success_at": datetime.strptime(args.backup_id.split("-", 1)[0], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).isoformat(),
            }
        except (BackupError, OSError, ValueError):
            backup = {"integrity": "failed", "last_failed_at": checked_at.isoformat()}
    payload = {
        "schema_version": 1,
        "generated_at": checked_at.isoformat(),
        "deployment": deployment,
        "backup": backup,
        "components": {
            "postgres": "unknown",
            "searxng": "unknown",
            "chromium": "unknown",
            "ollama": "unknown",
        },
    }
    path = write_status(args.status_dir, payload)
    print(json.dumps({"status_file": str(path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
