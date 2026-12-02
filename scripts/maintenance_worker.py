"""Run explicitly enabled SEO-Werkbank maintenance actions on the Docker host."""
from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import time
from contextlib import contextmanager, suppress
from pathlib import Path

from backup_capture import capture_backup
from backup_integrity import BackupError, backup_project, list_backups, verify_backup
from deployment_state import DeploymentError, read_state
from full_stack import ROOT, ComposeContext
from proxy_maintenance import publish_page
from stack_update import UpdateStack, maintenance_lock, run_update, state_path

sys.path.insert(0, str(ROOT / "backend"))
from app.maintenance_protocol import (  # noqa: E402
    CONTROL_FILE,
    REQUEST_FILE,
    read_message,
    valid_request,
    write_control,
)

DEFAULT_ACTIONS = ("refresh", "check_update", "backup", "verify_backup", "restart_app", "rollback_plan")
UPDATE_ACTIONS = ("update", "resume_update")


class Worker:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.backups = args.backup_dir.resolve(strict=True)
        if not self.backups.is_dir() or self.backups.is_relative_to(ROOT.resolve()):
            raise BackupError("Select an existing private backup directory outside the checkout.")
        context = ComposeContext(args.project_name, args.compose_file, args.env_file)
        self.stack = UpdateStack(ROOT, context.argv, context.env)
        self.request = args.request_dir.resolve(strict=True) / REQUEST_FILE
        self.control = args.status_dir.resolve(strict=True) / CONTROL_FILE
        inbox = self.request.parent
        if any(inbox.is_relative_to(path) or path.is_relative_to(inbox) for path in (self.control.parent, self.backups)):
            raise DeploymentError("Keep the app-writable inbox separate from backup and status directories.")
        proxy_dir = args.proxy_maintenance_dir.resolve(strict=True) if args.proxy_maintenance_dir else None
        if proxy_dir is not None and (not proxy_dir.is_dir() or any(
            proxy_dir.is_relative_to(path) or path.is_relative_to(proxy_dir)
            for path in (inbox, self.control.parent, self.backups)
        )):
            raise DeploymentError("Use a separate public directory for the proxy maintenance page.")
        self.proxy_page = proxy_dir / "current.html" if proxy_dir else None
        self.actions = DEFAULT_ACTIONS + (UPDATE_ACTIONS if args.enable_updates else ())
        old = read_message(self.control) or {}
        self.latest = old["latest"] if isinstance(old.get("latest"), dict) else None
        if self.latest and self.latest.get("phase") == "running":
            self.latest["phase"] = "interrupted"

    def publish(self, *, online: bool = True) -> None:
        write_control(self.control, {"heartbeat": int(time.time()) if online else 0, "actions": self.actions, "latest": self.latest,
                                     "project": self.args.project_name})

    def wait_for_app(self, expected: str) -> None:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            image, health = self.stack.app()
            if image == expected and health == "healthy":
                self.stack.verify_app(expected)
                return
            time.sleep(2)
        raise DeploymentError("The app did not return healthy on the expected image.")

    def reconcile_proxy(self) -> None:
        page = self.proxy_page
        if page is None or not page.is_file():
            return
        try:
            image, health = self.stack.app()
            if health != "healthy":
                raise DeploymentError("App unavailable after maintenance.")
            self.stack.verify_app(image)
        except (OSError, DeploymentError):
            publish_page(page, "failed")
        else:
            page.unlink(missing_ok=True)

    @contextmanager
    def outage(self, action: str):
        if self.proxy_page is not None:
            publish_page(self.proxy_page, action)
        try:
            yield
        finally:
            self.reconcile_proxy()

    def refresh(self, *, check_update: bool = False, backup_id: str | None = None) -> None:
        args = [sys.executable, str(ROOT / "scripts" / "maintenance_status.py"), "--inspect-compose",
                "--status-dir", str(self.control.parent), "--project-name", self.args.project_name]
        for path in self.args.compose_file:
            args.extend(("-f", str(path)))
        if self.args.env_file:
            args.extend(("--env-file", str(self.args.env_file)))
        if backup_id is None:
            for candidate, status in list_backups(self.backups):
                if status != "invalid manifest" and backup_project(self.backups, candidate) == self.args.project_name:
                    backup_id = candidate
                    break
        if backup_id:
            args.extend(("--backup-dir", str(self.backups), "--backup-id", backup_id))
        if check_update:
            args.append("--check-update")
        subprocess.run(args, cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if check_update:
            status = read_status_for_check(self.control.with_name("maintenance-status.json"))
            if status != "ok":
                raise DeploymentError("The update check did not succeed.")

    def execute(self, action: str, backup_id: str | None) -> dict:
        with_backup = {"backup_id": backup_id} if backup_id else {}
        if action in UPDATE_ACTIONS:
            result = run_update(self.stack, self.backups, backup_id, resume=action == "resume_update",
                                deployment_window=lambda: self.outage("update"))
            return {"backup_id": result.backup_id, "recovery_image_id": result.recovery_image_id}
        with maintenance_lock(ROOT / "data" / "maintenance.lock"):
            project = self.args.project_name
            if action == "verify_backup":
                if backup_project(self.backups, backup_id) != project:
                    raise BackupError("Backup is outside the configured project.")
                verify_backup(self.backups, backup_id)
            elif action == "rollback_plan":
                state = read_state(state_path(ROOT, project))
                if state is None or not state.recovery_image_id:
                    raise DeploymentError("There is no recorded recovery image.")
                return {"backup_id": state.backup_id, "recovery_image_id": state.recovery_image_id}
            elif action == "restart_app":
                image, _ = self.stack.app()
                with self.outage("restart_app"):
                    self.stack.run([*self.stack.compose, "restart", "--timeout", "90", "app"], "Restart selected app")
                    self.wait_for_app(image)
            elif action == "backup":
                image, health = self.stack.app()
                if health != "healthy":
                    raise DeploymentError("The app must be healthy before making a browser-initiated backup.")
                with self.outage("backup"):
                    try:
                        self.stack.run([*self.stack.compose, "stop", "--timeout", "90", "app"], "Stop selected app")
                        backup_id = capture_backup(ROOT, self.backups, self.stack.compose, self.stack.env)
                        with_backup = {"backup_id": backup_id}
                    finally:
                        self.stack.run([*self.stack.compose, "start", "app"], "Start selected app")
                        self.wait_for_app(image)
        return with_backup

    def step(self) -> None:
        payload = read_message(self.request)
        if not valid_request(payload):
            try:
                # The API creates the slot before flushing its small JSON request.
                if time.time() - self.request.lstat().st_mtime > 10:
                    self.request.unlink()
            except FileNotFoundError:
                pass
            return
        if self.latest and self.latest.get("id") == payload["id"]:
            self.request.unlink(missing_ok=True)
            return
        action, backup_id = payload["action"], payload["backup_id"]
        self.latest = {"id": payload["id"], "action": action, "phase": "running", "backup_id": backup_id}
        self.publish()
        try:
            if action not in self.actions:
                raise DeploymentError("Action is disabled by the host configuration.")
            if action in ("refresh", "check_update"):
                self.refresh(check_update=action == "check_update")
            else:
                self.latest.update(self.execute(action, backup_id))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.latest["phase"] = "failed"
            print(f"Maintenance action {action} failed ({type(exc).__name__}).", file=sys.stderr, flush=True)
        else:
            self.latest["phase"] = "succeeded"
            if action not in ("refresh", "check_update", "rollback_plan"):
                try:
                    self.refresh(backup_id=self.latest.get("backup_id"))
                except (OSError, ValueError, subprocess.SubprocessError):
                    print("Maintenance completed, but its dashboard status could not be refreshed.", file=sys.stderr, flush=True)
        self.publish()
        self.request.unlink(missing_ok=True)


def read_status_for_check(path: Path) -> str | None:
    with path.open("rb") as stream:
        status = json.loads(stream.read(65_536))
    deployment = status.get("deployment") if isinstance(status, dict) else None
    return deployment.get("update_check") if isinstance(deployment, dict) else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup-dir", type=Path, required=True)
    parser.add_argument("--request-dir", type=Path, default=ROOT / "data" / "maintenance-requests")
    parser.add_argument("--status-dir", type=Path, default=ROOT / "data" / "maintenance-status")
    parser.add_argument("--project-name", default="seo-werkbank-full")
    parser.add_argument("-f", "--compose-file", action="append", type=Path, default=[])
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--enable-updates", action="store_true")
    parser.add_argument("--proxy-maintenance-dir", type=Path)
    args = parser.parse_args()
    stopping = False

    def request_stop(_signal, _frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, request_stop)
    try:
        # Keep the worker's trust configuration outside the app-writable inbox.
        with maintenance_lock(ROOT / "data" / "maintenance-console.lock"):
            worker = Worker(args)
            worker.publish()
            next_probe = 0.0
            try:
                while not stopping:
                    if time.monotonic() >= next_probe:
                        with suppress(DeploymentError):
                            if worker.proxy_page is not None and worker.proxy_page.is_file():
                                with maintenance_lock(ROOT / "data" / "maintenance.lock"):
                                    worker.reconcile_proxy()
                        next_probe = time.monotonic() + 15
                    worker.step()
                    worker.publish()
                    time.sleep(2)
            finally:
                worker.publish(online=False)
    except KeyboardInterrupt:
        return 0
    except (OSError, ValueError):
        print("The maintenance worker could not start or access its directories.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
