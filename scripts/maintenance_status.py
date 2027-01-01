"""Export a safe, allowlisted maintenance status for the web application."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

_COMMIT = re.compile(r"[a-f0-9]{7,40}")
_IMAGE = re.compile(r"sha256:[a-f0-9]{64}")
_CONTAINER = re.compile(r"[a-f0-9]{12,64}")
_INSPECT_FORMAT = (
    '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}|'
    '{{.State.StartedAt}}|'
    '{{if .State.Health}}{{range .State.Health.Log}}{{json .End}} {{end}}{{end}}|'
    '{{.Image}}|{{index .Config.Labels "org.opencontainers.image.revision"}}'
)


def _identifier(pattern: re.Pattern, value: object) -> str | None:
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


def _read_command(argv: list[str], root: Path, env: dict[str, str]) -> str | None:
    try:
        result = subprocess.run(
            argv, cwd=root, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _timestamp(value: str, now: datetime) -> str | None:
    if "T" not in value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.year < 1970 or parsed > now:
        return None
    return parsed.astimezone(UTC).isoformat()


def observe_stack(argv: list[str], root: Path, env: dict[str, str], now: datetime) -> tuple[dict, dict]:
    deployment = {"checked_out_commit": _identifier(_COMMIT, _read_command(["git", "rev-parse", "HEAD"], root, env))}
    components = dict.fromkeys(("app", "postgres", "searxng"), "unknown")
    for service in components:
        container = _identifier(_CONTAINER, _read_command([*argv, "ps", "--all", "-q", service], root, env))
        if container is None:
            continue
        raw = _read_command(["docker", "inspect", "--type", "container", "--format", _INSPECT_FORMAT, container], root, env)
        parts = (raw or "").split("|")
        if len(parts) != 6:
            continue
        state, health, started, checked, image, revision = parts
        checks = checked.split()
        if state in {"created", "exited", "dead", "paused", "restarting", "removing"} or health == "unhealthy":
            components[service] = "unavailable"
        elif state == "running":
            components[service] = {"healthy": "healthy", "": "running"}.get(health, "unknown")
            if service == "app":
                deployment.update(
                    running_commit=_identifier(_COMMIT, revision),
                    running_image_id=_identifier(_IMAGE, image),
                    started_at=_timestamp(started, now),
                    last_healthcheck_at=_timestamp(checks[-1].strip('"'), now) if checks else None,
                )
    return deployment, components


def observe_update(root: Path, running_commit: str | None) -> dict:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    raw = _read_command([sys.executable, str(root / "scripts" / "full_stack.py"), "check-update"], root, env)
    target = None
    try:
        result = json.loads(raw or "null")
    except ValueError:
        result = None
    if isinstance(result, dict):
        target = _identifier(_COMMIT, result.get("target_commit"))
    return {
        "update_check": "ok" if target else "failed",
        "checked_at": datetime.now(UTC).isoformat(),
        "available_commit": target,
        "update_available": not target.startswith(running_commit) if target and running_commit else None,
    }


def previous_update(status_dir: Path, running_commit: str | None) -> dict:
    """Keep the last check across ordinary refreshes only for the same running revision."""
    if not running_commit:
        return {}
    try:
        with (status_dir / "maintenance-status.json").open("rb") as stream:
            old = json.loads(stream.read(65_537))
        deployment = old["deployment"]
        stamp = deployment["checked_at"]
        parsed = datetime.fromisoformat(stamp)
        target = _identifier(_COMMIT, deployment.get("available_commit"))
        state = deployment["update_check"]
        if (deployment.get("running_commit") != running_commit or parsed.tzinfo is None
                or parsed > datetime.now(UTC) or state not in ("ok", "failed")
                or (state == "ok") != bool(target)):
            return {}
    except (OSError, ValueError, TypeError, KeyError):
        return {}
    return {"checked_at": stamp, "update_check": state, "available_commit": target,
            "update_available": not target.startswith(running_commit) if target else None}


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
    parser.add_argument("--inspect-compose", action="store_true", help="Read status of the selected local Compose stack")
    parser.add_argument("--check-update", action="store_true", help="Check the configured origin main branch (uses network)")
    parser.add_argument("--project-name")
    parser.add_argument("-f", "--compose-file", action="append", type=Path, default=[])
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    if bool(args.backup_dir) != bool(args.backup_id):
        parser.error("--backup-dir and --backup-id must be supplied together")
    if not args.inspect_compose and (args.project_name or args.compose_file or args.env_file):
        parser.error("Compose selection requires --inspect-compose")
    root = Path(__file__).resolve().parent.parent
    uses_default_stack = not (args.project_name or args.compose_file or args.env_file or os.getenv("COMPOSE_PROJECT_NAME"))
    try:
        from deployment_state import read_state

        if args.project_name:
            from stack_update import state_path

            state = read_state(state_path(root, args.project_name))
        else:
            state = read_state(root / "data" / "deployment-state.json") if uses_default_stack else None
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
    components = {}
    if args.inspect_compose:
        from full_stack import ComposeContext

        try:
            context = ComposeContext(args.project_name, args.compose_file, args.env_file)
        except ValueError:
            parser.error("Invalid Compose project selection")
        observed, components = observe_stack(context.argv, root, context.env, checked_at)
        deployment.update(observed)
    if args.check_update:
        current = deployment.get("running_commit")
        if (current is None and deployment.get("phase") == "healthy" and deployment.get("running_image_id")
                and deployment.get("running_image_id") == deployment.get("deployed_image_id")):
            current = deployment.get("deployed_commit")
        deployment.update(observe_update(root, current))
    else:
        deployment.update(previous_update(args.status_dir, deployment.get("running_commit")))
    backup = {"integrity": "unknown"}
    if args.backup_id:
        from backup_integrity import BackupError, backup_project, read_restore_test, verify_backup
        try:
            size = verify_backup(args.backup_dir, args.backup_id)
            project = backup_project(args.backup_dir, args.backup_id)
            backup = {
                "integrity": "verified", "size_bytes": size,
                "last_backup_id": args.backup_id,
                "last_success_at": datetime.strptime(args.backup_id.split("-", 1)[0], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC).isoformat(),
            }
            if project:
                backup.update(read_restore_test(args.backup_dir, project))
        except (BackupError, OSError, ValueError):
            backup = {"integrity": "failed", "last_failed_at": checked_at.isoformat()}
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "deployment": deployment,
        "backup": backup,
        "components": components,
    }
    path = write_status(args.status_dir, payload)
    print(json.dumps({"status_file": str(path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
