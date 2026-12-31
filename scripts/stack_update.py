"""Verify and update one explicitly selected Compose application service."""
from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Callable
from contextlib import AbstractContextManager, contextmanager, nullcontext
from pathlib import Path

from backup_integrity import verify_backup
from deployment_state import (
    DeploymentError,
    DeploymentState,
    git_output,
    read_state,
    write_state,
)

_COMMIT = re.compile(r"[0-9a-f]{40,64}")
_IMAGE = re.compile(r"sha256:[0-9a-f]{64}")
_PROJECT = re.compile(r"[a-z0-9][a-z0-9_-]*")


def state_path(root: Path, project: str) -> Path:
    if _PROJECT.fullmatch(project) is None:
        raise DeploymentError("Invalid Compose project name.")
    name = "deployment-state.json" if project == "seo-werkbank-full" else f"deployment-state-{project}.json"
    return root / "data" / name


def recovery_image_tag(image_id: str | None) -> str | None:
    if isinstance(image_id, str) and _IMAGE.fullmatch(image_id):
        return "seo-werkbank-recovery:" + image_id.removeprefix("sha256:")
    return None


@contextmanager
def maintenance_lock(path: Path):
    """Reserve exclusive maintenance in this checkout, on POSIX and Windows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise DeploymentError("Another maintenance operation holds the lock.", reason="maintenance_locked") from exc
    try:
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            stream.write(f"{os.getpid()}\n")
        yield
    finally:
        path.unlink(missing_ok=True)


def trusted_origin(root: Path) -> None:
    origin = git_output(root, ("remote", "get-url", "origin"))
    if not re.fullmatch(r"(?:https://github\.com/|git@github\.com:)[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?", origin):
        raise DeploymentError("Only a credential-free GitHub HTTPS or SSH origin is accepted.")


def inspect_update_target(root: Path) -> str:
    trusted_origin(root)
    try:
        result = git_output(root, ("ls-remote", "--exit-code", "origin", "refs/heads/main"))
    except DeploymentError:
        raise DeploymentError("Could not check the configured origin main branch.") from None
    commit, _, reference = result.partition("\t")
    if _COMMIT.fullmatch(commit) is None or reference != "refs/heads/main":
        raise DeploymentError("Invalid response for the origin main branch.")
    return commit


class UpdateStack:
    def __init__(self, root: Path, compose_argv: list[str], env: dict[str, str]) -> None:
        self.root = root
        self.compose = compose_argv
        self.env = env

    def run(self, args: list[str], phase: str, *, capture: bool = True) -> str:
        try:
            result = subprocess.run(args, cwd=self.root, env=self.env, check=True, capture_output=capture, text=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise DeploymentError(f"{phase} failed.") from exc
        return (result.stdout or "").strip()

    def config(self) -> tuple[str, str]:
        raw = self.run([*self.compose, "config", "--format", "json"], "Compose configuration validation")
        try:
            config = json.loads(raw)
            project = config["name"]
            app_image = config["services"]["app"]["image"]
            if not isinstance(project, str) or not _PROJECT.fullmatch(project) or not isinstance(app_image, str) or not app_image:
                raise ValueError
        except (ValueError, KeyError, TypeError):
            raise DeploymentError("Compose configuration did not resolve an app image and project.") from None
        return project, app_image

    def app(self) -> tuple[str, str]:
        container = self.run([*self.compose, "ps", "-a", "-q", "app"], "Locate the selected app container")
        if not re.fullmatch(r"[a-f0-9]{12,64}", container):
            raise DeploymentError("Expected one app container in the selected Compose project.")
        status = self.run([
            "docker", "inspect", "--type", "container", "--format",
            "{{.Image}}|{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{end}}", container,
        ], "Inspect the selected app").split("|", 2)
        if len(status) != 3 or not _IMAGE.fullmatch(status[0]):
            raise DeploymentError("The app container did not report a valid image ID.")
        image, state, health = status
        return image, health if state == "running" else state

    def image_id(self, image: str, revision: str) -> str:
        resolved = self.run([
            "docker", "image", "inspect", "--format",
            '{{.Id}}|{{index .Config.Labels "org.opencontainers.image.revision"}}', image,
        ], "Inspect app image").split("|", 1)
        if len(resolved) != 2 or not _IMAGE.fullmatch(resolved[0]) or resolved[1] != revision:
            raise DeploymentError("The built app has no valid image ID or does not carry the target revision.")
        return resolved[0]

    def verify_app(self, expected: str) -> None:
        image, health = self.app()
        if image != expected or health != "healthy":
            raise DeploymentError("The selected app is not healthy on the expected image.")
        self.run([*self.compose, "exec", "-T", "app", "python", "-c",
                  "from app.db import engine; from sqlalchemy import text\nwith engine.connect() as conn:\n    conn.execute(text('SELECT 1'))"],
                 "Check application database readiness")


def run_update(stack: UpdateStack, backup_dir: Path, backup_id: str | None, *, resume: bool,
               deployment_window: Callable[[], AbstractContextManager[None]] = nullcontext,
               create_backup: Callable[[], str] | None = None,
               report: Callable[[str], None] = lambda _stage: None) -> DeploymentState:
    root = stack.root
    report("preflight")
    with maintenance_lock(root / "data" / "maintenance.lock"):
        if git_output(root, ("status", "--porcelain")):
            raise DeploymentError("Refuse update with a dirty Git worktree.", reason="dirty_worktree")
        try:
            target = inspect_update_target(root)
        except DeploymentError as exc:
            raise DeploymentError(str(exc), reason="update_check_failed") from exc
        project, image_tag = stack.config()
        path = state_path(root, project)
        previous = read_state(path)
        if resume:
            if previous is None or previous.phase == "healthy" or previous.target_commit != target or previous.backup_id is None:
                raise DeploymentError("No matching interrupted update. Verify the running app and choose a recovery plan.",
                                      reason="resume_unavailable")
            backup_id = previous.backup_id
        elif previous is not None and previous.phase != "healthy":
            raise DeploymentError("An interrupted update exists. Use --resume or inspect rollback --plan.",
                                  reason="recovery_pending")
        before = git_output(root, ("rev-parse", "HEAD"))
        running_image, running_health = stack.app()
        already_deployed = (previous is not None and previous.phase == "healthy" and previous.deployed_commit == target
                            and running_image == previous.deployed_image_id and running_health == "healthy" and before == target)
        if create_backup is not None:
            if resume or backup_id is not None:
                raise DeploymentError("Automatic backup requires a new update without a supplied backup ID.")
            if running_health != "healthy":
                raise DeploymentError("The source app must be healthy before making an update backup.",
                                      reason="source_unhealthy")
            try:
                stack.verify_app(running_image)
            except DeploymentError as exc:
                raise DeploymentError("The source app or its database is not ready.", reason="source_unhealthy") from exc
            if already_deployed:
                report("up_to_date")
                return previous
            try:
                git_output(root, ("fetch", "--no-tags", "origin", target))
                git_output(root, ("merge-base", "--is-ancestor", before, target))
            except DeploymentError as exc:
                raise DeploymentError("The target commit is unavailable or cannot be fast-forwarded.",
                                      reason="target_not_fast_forward") from exc
            report("backup")
            backup_id = create_backup()
        if backup_id is None:
            raise DeploymentError("A verified backup ID is required.")
        report("verify_backup")
        verify_backup(backup_dir, backup_id)
        manifest = json.loads((backup_dir / backup_id / "manifest.json").read_text(encoding="utf-8"))
        observed_image, running_health = stack.app()
        if create_backup is not None and (observed_image, running_health) != (running_image, "healthy"):
            raise DeploymentError("The app did not return healthy on the original image after backup.",
                                  reason="source_unhealthy")
        running_image = observed_image
        if manifest.get("project") != project:
            raise DeploymentError("Backup belongs to a different Compose project.", reason="backup_project_mismatch")
        expected_backup_image = previous.deployed_image_id if resume else running_image
        if manifest.get("app_image_id") != expected_backup_image:
            raise DeploymentError("Backup image does not match the previous deployment.", reason="backup_image_mismatch")
        if not resume and running_health not in {"healthy", "exited"}:
            raise DeploymentError("The source app must be healthy or cleanly stopped for maintenance.",
                                  reason="source_unhealthy")
        if resume and running_image not in {previous.deployed_image_id, previous.candidate_image_id}:
            raise DeploymentError("The running image no longer matches the recorded recovery state.",
                                  reason="recovery_image_mismatch")
        if already_deployed and running_image == previous.deployed_image_id and running_health == "healthy":
            report("up_to_date")
            return previous
        state = previous if resume else DeploymentState(
            deployed_commit=previous.deployed_commit if previous and previous.deployed_image_id == running_image else "",
            deployed_image_id=running_image, target_commit=target, backup_id=backup_id, phase="backed_up",
        )
        recovery_tag = recovery_image_tag(expected_backup_image)
        if recovery_tag is None:
            raise DeploymentError("The previous app image ID is invalid.")
        try:
            report("recovery_image")
            # Keep the original local image available when Compose replaces its deployment tag.
            stack.run(["docker", "image", "tag", expected_backup_image, recovery_tag], "Pin the previous app image for recovery")
            state.recovery_image_id = expected_backup_image
            write_state(path, state)
            report("download")
            if create_backup is None:
                # Fetch the observed branch without assuming a second remote lookup returns the same commit.
                git_output(root, ("fetch", "--no-tags", "origin", target))
                git_output(root, ("merge-base", "--is-ancestor", before, target))
            if git_output(root, ("status", "--porcelain")):
                raise DeploymentError("Refuse update with a dirty Git worktree.", reason="dirty_worktree")
            git_output(root, ("merge", "--ff-only", target))
            if git_output(root, ("rev-parse", "HEAD")) != target:
                raise DeploymentError("The checked-out commit does not match the verified target.")
            if stack.config() != (project, image_tag):
                raise DeploymentError("The app image tag or Compose project changed. Inspect the new configuration before deploying.",
                                      reason="compose_changed")
            report("build")
            if not state.candidate_image_id:
                stack.run([*stack.compose, "build", "--build-arg", f"SEO_BUILD_REVISION={target}", "app"], "Build candidate image")
                state.candidate_image_id = stack.image_id(image_tag, target)
                state.phase = "built"
                write_state(path, state)
            elif stack.image_id(image_tag, target) != state.candidate_image_id:
                raise DeploymentError("The app image tag no longer points to the recorded candidate.")
            state.phase = "deploying"
            write_state(path, state)
            running_image, running_health = stack.app()
            redeploy = running_image != state.candidate_image_id or running_health != "healthy"
            report("deploy")
            with deployment_window() if redeploy else nullcontext():
                if redeploy:
                    stack.run([*stack.compose, "up", "-d", "--no-build", "--no-deps", "--force-recreate",
                               "--wait", "--wait-timeout", "120", "app"], "Deploy the candidate app")
                report("healthcheck")
                state.phase = "verifying"
                write_state(path, state)
                stack.verify_app(state.candidate_image_id)
        except (DeploymentError, OSError, KeyboardInterrupt):
            state.phase = "failed"
            write_state(path, state)
            raise
        state.phase = "healthy"
        state.deployed_commit = target
        state.deployed_image_id = state.candidate_image_id
        write_state(path, state)
        return state
