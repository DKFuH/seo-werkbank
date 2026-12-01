"""Export a safe, allowlisted maintenance status for the web application."""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path


def write_status(status_dir: Path, payload: dict) -> Path:
    status_dir.mkdir(parents=True, exist_ok=True)
    path = status_dir / "maintenance-status.json"
    temporary = status_dir / f".maintenance-status.{os.getpid()}.tmp"
    data = json.dumps(payload, sort_keys=True, indent=2).encode("utf-8") + b"\n"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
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
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a read-only maintenance status allowlist")
    parser.add_argument("--status-dir", type=Path, default=Path("data/maintenance-status"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    try:
        from deployment_state import read_state

        state = read_state(root / "data" / "deployment-state.json")
    except (ValueError, OSError):
        state = None
    deployment = {}
    if state is not None:
        deployment = {
            "deployed_commit": state.deployed_commit,
            "deployed_image_id": state.deployed_image_id,
            "phase": state.phase,
            "target_commit": state.target_commit,
            "candidate_image_id": state.candidate_image_id,
        }
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "deployment": deployment,
        "backup": {
            "integrity": "unknown",
        },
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
