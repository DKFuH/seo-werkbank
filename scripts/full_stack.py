#!/usr/bin/env python3
"""Cross-platform launcher for the SEO-Werkbank full Docker Compose stack.

Creates missing random secrets in .env without printing them or overwriting existing
credentials. Both the existing SQLite demo and its Compose file remain unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
COMPOSE_FILE = "docker-compose.full.yml"
SECRET_KEYS = ("POSTGRES_PASSWORD", "SEARXNG_SECRET")
SAFE_SECRET = re.compile(r"^[A-Za-z0-9_-]{24,128}$")
PROJECT_NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
STATE_FILE = ROOT / "data" / "deployment-state.json"


def _values(lines: str) -> dict[str, str]:
    """Read only plain KEY=value assignments; never interpret or execute .env."""
    result: dict[str, str] = {}
    for line in lines.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, raw = line.split("=", 1)
        result[key.strip()] = raw.strip().strip('"').strip("'")
    return result


def prepare_env(env_file: Path | None = None) -> list[str]:
    """Generate missing secrets once; existing secrets are immutable."""
    env_file = ENV_FILE if env_file is None else env_file
    if not env_file.exists():
        fd = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write("# SEO-Werkbank environment (local only; do not commit this file).\n")
    original = env_file.read_text(encoding="utf-8")
    values = _values(original)
    for key in SECRET_KEYS:
        if key in values and not SAFE_SECRET.fullmatch(values[key]):
            raise ValueError(
                f"{key} is too short or contains URL/Compose-unsafe characters. "
                "Use at least 24 ASCII letters, digits, '_' or '-'; do not set example passwords."
            )
    missing = [key for key in SECRET_KEYS if key not in values]
    if missing:
        additions = ["", "# Random secrets for the full Docker stack; generated once."]
        additions += [f"{key}={secrets.token_hex(32)}" for key in missing]
        with env_file.open("a", encoding="utf-8") as handle:
            if original and not original.endswith("\n"):
                handle.write("\n")
            handle.write("\n".join(additions) + "\n")
    if os.name == "posix":
        env_file.chmod(0o600)
    return missing


class ComposeContext:
    """Keep the CLI's targeted Compose project, overrides and environment together."""

    def __init__(self, project_name: str | None, overrides: list[Path], env_file: Path | None) -> None:
        self.argv = ["docker", "compose", "-f", COMPOSE_FILE]
        self.env = os.environ.copy()
        self.env_file = ENV_FILE if env_file is None else (ROOT / env_file).resolve()
        if project_name is not None:
            if PROJECT_NAME.fullmatch(project_name) is None:
                raise ValueError("Invalid Compose project name")
            self.argv.extend(("--project-name", project_name))
        for override in overrides:
            path = (ROOT / override).resolve()
            if not path.is_file():
                raise ValueError(f"Compose override is not a file: {override}")
            self.argv.extend(("-f", path.as_posix()))
        if env_file is not None:
            self.argv.extend(("--env-file", self.env_file.as_posix()))
            self.env["SEO_FULL_STACK_ENV_FILE"] = self.env_file.as_posix()


def command(args: list[str], context: ComposeContext) -> int:
    try:
        return subprocess.run([*context.argv, *args], cwd=ROOT, env=context.env, check=False).returncode
    except FileNotFoundError:
        print("Docker Compose is missing. Install Docker Desktop / Docker Engine with Compose.", file=sys.stderr)
        return 127


def backup_command(action: str, destination: Path, backup_id: str | None) -> int:
    from backup_integrity import BackupError, list_backups, verify_backup

    try:
        if action == "backup-list":
            entries = list_backups(destination)
            for entry_id, status in entries:
                print(f"{entry_id}\t{status}")
            if not entries:
                print("No published backup manifests found.")
        elif backup_id is not None:
            size = verify_backup(destination, backup_id)
            print(f"{backup_id}: SHA-256 integrity verified ({size} bytes). Restore was not tested.")
    except BackupError as exc:
        print(f"Backup check failed: {exc}", file=sys.stderr)
        return 2
    except OSError:
        print("Backup check failed: destination or backup files are missing or unreadable.", file=sys.stderr)
        return 2
    return 0


def deployment_status(root: Path) -> dict:
    from deployment_state import DeploymentError, read_state

    try:
        from deployment_state import git_output

        head = git_output(root, ("rev-parse", "--short=12", "HEAD"))
        state = read_state(STATE_FILE)
        return {
            "head_commit": head,
            "deployed": None if state is None else {
                "deployed_commit": state.deployed_commit,
                "deployed_image_id": state.deployed_image_id,
                "target_commit": state.target_commit,
                "candidate_image_id": state.candidate_image_id,
                "backup_id": state.backup_id,
                "phase": state.phase,
                "updated_at": state.updated_at,
            },
        }
    except DeploymentError as exc:
        return {"error": str(exc)}


def check_update(root: Path, deployment_file: Path | None = None) -> dict:
    from deployment_state import DeploymentError, git_output, read_state
    from stack_update import inspect_update_target

    try:
        head = git_output(root, ("rev-parse", "HEAD"))
        target = inspect_update_target(root)
        state = read_state(deployment_file or STATE_FILE)
        pending = state is not None and (state.phase != "healthy" or state.deployed_commit != target)
        return {
            "head_commit": head,
            "target_commit": target,
            "checkout_update_available": head != target,
            "update_available": True if head != target or pending else False if state is not None else None,
            "phase": "unknown" if state is None else state.phase,
        }
    except DeploymentError as exc:
        return {"error": str(exc)}


def update_plan(root: Path, deployment_file: Path | None = None) -> dict:
    status = check_update(root, deployment_file)
    if "error" in status:
        return status
    from deployment_state import git_output

    dirty = bool(git_output(root, ("status", "--porcelain")))
    status["dirty_worktree"] = dirty
    if status["phase"] not in {"unknown", "healthy"}:
        status["plan"] = "review interrupted deployment; use update --resume when the target is unchanged"
    elif status["update_available"]:
        status["plan"] = "fast-forward if needed, build, deploy and verify"
    else:
        status["plan"] = "verify the running app and image before assuming the deployment is current"
    return status


def main() -> int:
    parser = argparse.ArgumentParser(description="SEO-Werkbank Docker full-stack launcher")
    parser.add_argument("action", choices=("init", "up", "down", "ps", "logs", "config", "backup", "backup-list",
                                           "backup-verify", "backup-prune", "restore", "status",
                                           "check-update", "update", "rollback"),
                        nargs="?", default="up")
    parser.add_argument("backup_id", nargs="?", help="Backup ID for backup-verify or restore")
    parser.add_argument("--destination", type=Path, help="Local directory for backup commands")
    parser.add_argument("-p", "--project-name", help="Target one Compose project explicitly")
    parser.add_argument("-f", "--compose-file", type=Path, action="append", default=[],
                        help="Additional Compose override; repeat in merge order")
    parser.add_argument("--env-file", type=Path, help="Environment file for Compose interpolation and the app service")
    parser.add_argument("--target-project", help="New isolated Compose project for restore")
    parser.add_argument("--days", type=int, help="Age threshold for backup-prune (default 14)")
    parser.add_argument("--keep-min", type=int, help="Minimum verified backups to retain (default 3)")
    parser.add_argument("--dry-run", action="store_true", help="Display retention candidates without deleting anything")
    parser.add_argument("--apply", action="store_true", help="Remove verified expired backups for an explicitly selected project")
    parser.add_argument("--backup-id", help="Verified backup used as the update recovery point")
    parser.add_argument("--plan", action="store_true", help="Show a rollback plan without changing Docker or Git")
    parser.add_argument("--resume", action="store_true", help="Resume a previously recorded safe update phase")
    args = parser.parse_args()
    if args.apply and args.action != "backup-prune":
        parser.error("--apply is only available for backup-prune.")
    if args.action == "status":
        if args.destination is not None or args.project_name or args.compose_file or args.env_file or args.backup_id or args.plan or args.resume:
            parser.error("status accepts no deployment options.")
        status = deployment_status(ROOT)
        print(json.dumps(status, indent=2))
        return 2 if "error" in status else 0
    if args.action == "check-update":
        if args.destination is not None or args.project_name or args.compose_file or args.env_file or args.backup_id or args.plan or args.resume:
            parser.error("check-update accepts no deployment options.")
        result = check_update(ROOT)
        print(json.dumps(result, indent=2))
        return 2 if "error" in result else 0
    if args.action == "update":
        if args.plan or args.target_project or args.days is not None or args.keep_min is not None:
            parser.error("Use rollback --plan, restore or backup-prune for these options.")
        if args.dry_run:
            if args.backup_id is not None or args.resume:
                parser.error("Use update --dry-run without a backup or resume option.")
            if args.compose_file or args.env_file:
                parser.error("Pass --project-name for a project-specific dry-run. No Compose files are evaluated.")
            if args.project_name and PROJECT_NAME.fullmatch(args.project_name) is None:
                parser.error("Invalid Compose project name.")
            from stack_update import state_path

            result = update_plan(ROOT, state_path(ROOT, args.project_name) if args.project_name else None)
            print(json.dumps(result, indent=2))
            return 2 if "error" in result else 0
        if args.resume == bool(args.backup_id):
            parser.error("Supply either --backup-id for a new update or --resume for an interrupted update.")
        from backup_integrity import BackupError
        from deployment_state import DeploymentError
        from stack_update import UpdateStack, run_update

        try:
            context = ComposeContext(args.project_name, args.compose_file, args.env_file)
            result = run_update(UpdateStack(ROOT, context.argv, context.env), args.destination or (ROOT / "backups"),
                                args.backup_id, resume=args.resume)
        except (BackupError, DeploymentError) as exc:
            print(f"Update failed: {exc} Inspect status or rollback --plan.", file=sys.stderr)
            return 2
        except (OSError, ValueError):
            print("Update failed: check local backup, configuration and deployment state files.", file=sys.stderr)
            return 2
        print(json.dumps({"target_commit": result.target_commit, "backup_id": result.backup_id, "phase": result.phase}, indent=2))
        return 0
    if args.action == "rollback":
        if not args.plan:
            parser.error("Use rollback --plan to display the recovery plan.")
        if args.destination is not None or args.compose_file or args.env_file or args.backup_id or args.resume:
            parser.error("rollback --plan only accepts a Compose project name.")
        from deployment_state import read_state
        from stack_update import recovery_image_tag, state_path

        if args.project_name and PROJECT_NAME.fullmatch(args.project_name) is None:
            parser.error("Invalid Compose project name.")
        state = read_state(state_path(ROOT, args.project_name) if args.project_name else STATE_FILE)
        previous_image = state.recovery_image_id if state else None
        if previous_image is None and state is not None and state.phase != "healthy":
            previous_image = state.deployed_image_id
        plan = {
            "action": "rollback-plan",
            "automatic_rollback": False,
            "backup_id": None if state is None else state.backup_id,
            "deployed_commit": None if state is None else state.deployed_commit,
            "previous_image": previous_image,
            "recovery_image_tag": recovery_image_tag(previous_image),
            "candidate_commit": None if state is None else state.target_commit,
            "guidance": "Verify schema/configuration compatibility before image rollback or isolated restore.",
        }
        print(json.dumps(plan, indent=2))
        return 0
    if args.action == "restore":
        from backup_integrity import BackupError, record_restore_test
        from backup_restore import restore_backup
        from deployment_state import DeploymentError
        from stack_update import maintenance_lock

        if not (args.backup_id and args.destination and args.target_project and args.env_file) or args.project_name or args.compose_file:
            parser.error("Restore requires BACKUP_ID, --destination, --target-project and --env-file. Overrides are unavailable.")
        if args.dry_run or args.days is not None or args.keep_min is not None:
            parser.error("Retention options require backup-prune.")
        try:
            values = _values((ROOT / args.env_file).read_text(encoding="utf-8"))
            with maintenance_lock(ROOT / "data" / "maintenance.lock"):
                project = restore_backup(ROOT, args.destination, args.backup_id, args.target_project, values)
                if project:
                    try:
                        record_restore_test(args.destination, project, args.backup_id)
                    except (BackupError, OSError):
                        print("Restore verification could not be recorded in the backup directory.", file=sys.stderr)
        except (BackupError, DeploymentError) as exc:
            print(f"Restore failed: {exc}", file=sys.stderr)
            return 2
        except (OSError, ValueError):
            print("Restore failed: backup or credentials file could not be read.", file=sys.stderr)
            return 2
        print(f"Restore completed and the isolated app passed its healthcheck in {args.target_project}.")
        return 0
    if args.target_project is not None:
        parser.error("--target-project is only available for restore.")
    if args.action == "backup-prune":
        from backup_integrity import BackupError, apply_retention, plan_retention
        from deployment_state import DeploymentError, read_state
        from stack_update import maintenance_lock, state_path

        if (args.destination is None or args.dry_run == args.apply or args.backup_id is not None
                or args.compose_file or args.env_file is not None or args.plan or args.resume):
            parser.error("Use backup-prune --destination PATH (--dry-run | --apply) [--days DAYS] [--keep-min COUNT].")
        if args.apply and not args.project_name:
            parser.error("--apply requires an explicit --project-name.")
        if args.project_name is not None and PROJECT_NAME.fullmatch(args.project_name) is None:
            parser.error("Invalid Compose project name.")
        days = args.days if args.days is not None else 14
        keep_min = args.keep_min if args.keep_min is not None else 3
        try:
            if args.project_name is None:
                plan = plan_retention(args.destination, days, keep_min)
            else:
                with maintenance_lock(ROOT / "data" / "maintenance.lock"):
                    state = read_state(state_path(ROOT, args.project_name))
                    protected = state.backup_id if state is not None else None
                    if args.apply:
                        plan = apply_retention(args.destination, ROOT, days, keep_min,
                                               project=args.project_name, protected_backup=protected)
                    else:
                        plan = plan_retention(args.destination, days, keep_min,
                                              project=args.project_name, protected_backup=protected)
        except (BackupError, DeploymentError) as exc:
            print(f"Backup retention failed: {exc}", file=sys.stderr)
            return 2
        except OSError:
            print("Backup retention failed: check the destination and maintenance state permissions.", file=sys.stderr)
            return 2
        print(json.dumps(plan, indent=2))
        return 2 if plan.get("failed") else 0
    if args.dry_run or args.days is not None or args.keep_min is not None:
        parser.error("Retention options require backup-prune.")
    if args.action in ("backup-list", "backup-verify"):
        if args.destination is None or (args.action == "backup-verify") != (args.backup_id is not None):
            parser.error("Use --destination and provide a backup ID only for backup-verify.")
        if args.project_name is not None or args.compose_file or args.env_file is not None:
            parser.error("Backup checks use the destination instead of Compose options.")
        return backup_command(args.action, args.destination, args.backup_id)
    if args.backup_id is not None or (args.destination is not None) != (args.action == "backup"):
        parser.error("Use --destination for backup and provide a backup ID only for backup-verify.")
    try:
        context = ComposeContext(args.project_name, args.compose_file, args.env_file)
    except ValueError as exc:
        parser.error(str(exc))

    if args.action == "backup":
        from backup_capture import capture_backup
        from backup_integrity import BackupError
        from deployment_state import DeploymentError
        from stack_update import maintenance_lock

        try:
            with maintenance_lock(ROOT / "data" / "maintenance.lock"):
                backup_id = capture_backup(ROOT, args.destination, context.argv, context.env)
        except (BackupError, DeploymentError) as exc:
            print(f"Backup failed: {exc}", file=sys.stderr)
            return 2
        except OSError:
            print("Backup failed: destination is missing, unwritable or full.", file=sys.stderr)
            return 2
        print(f"{backup_id}: published after SHA-256 verification. Keep this backup private. Restore was not tested.")
        return 0

    if args.action in ("init", "up", "config"):
        try:
            added = prepare_env(context.env_file)
        except (OSError, ValueError) as exc:
            print(f"Unable to prepare local environment: {exc}", file=sys.stderr)
            return 2
        if added:
            print("Generated local secrets: " + ", ".join(added) + " (values not displayed).")
    if args.action == "init":
        return 0
    if args.action == "up":
        result = command(["up", "-d", "--build"], context)
        if not result:
            print("Open http://localhost:" + _values(context.env_file.read_text(encoding="utf-8")).get("SEO_PORT", "8000"))
            print("First account becomes administrator. SearXNG is internal only.")
        return result
    if args.action == "down":
        print("Stopping without deleting data volumes.")
        return command(["down"], context)
    if args.action == "ps":
        return command(["ps"], context)
    if args.action == "logs":
        return command(["logs", "--tail=100", "-f"], context)
    return command(["config", "--quiet"], context)


if __name__ == "__main__":
    sys.exit(main())
