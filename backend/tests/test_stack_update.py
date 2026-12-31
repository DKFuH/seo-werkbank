import json
from contextlib import contextmanager
from pathlib import Path

import pytest

TARGET = "a" * 40
OLD = "sha256:" + "1" * 64
CANDIDATE = "sha256:" + "2" * 64
BACKUP_ID = "20261201T120000Z-1042abcd"
PROJECT = "test-update-stack"


@pytest.fixture
def update_fixture(tmp_path, monkeypatch):
    repo = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(repo / "scripts"))
    import stack_update

    backup_dir = tmp_path / "backups"
    backup = backup_dir / BACKUP_ID
    backup.mkdir(parents=True)
    manifest = backup / "manifest.json"
    manifest.write_text(json.dumps({"project": PROJECT, "app_image_id": OLD}), "utf-8")
    commands = []

    def git(root, args):
        commands.append(args)
        if args == ("status", "--porcelain"):
            return ""
        if args == ("rev-parse", "HEAD"):
            return TARGET
        return ""

    monkeypatch.setattr(stack_update, "git_output", git)
    monkeypatch.setattr(stack_update, "inspect_update_target", lambda root: TARGET)
    monkeypatch.setattr(stack_update, "verify_backup", lambda directory, backup_id: 100)

    class FakeStack:
        root = tmp_path
        compose = ["docker", "compose", "-p", PROJECT, "-f", "override.yml"]
        build_fails = False
        deploy_wrong_image = False
        running_image = OLD
        tag = OLD

        def config(self):
            return PROJECT, "fixture:app"

        def image_id(self, image, revision):
            assert revision == TARGET
            return self.tag

        def app(self):
            return self.running_image, "healthy"

        def run(self, args, phase):
            commands.append(tuple(args))
            if "build" in args:
                if self.build_fails:
                    raise stack_update.DeploymentError("Build candidate image failed.")
                self.tag = CANDIDATE
            if "up" in args:
                self.running_image = OLD if self.deploy_wrong_image else self.tag

        def verify_app(self, expected):
            if self.running_image != expected:
                raise stack_update.DeploymentError("Unexpected running image.")

    return stack_update, FakeStack(), backup_dir, commands, manifest


def test_same_head_build_failure_is_resumable_and_keeps_old_deployment(update_fixture):
    mod, stack, backup_dir, commands, _ = update_fixture
    stack.build_fails = True
    @contextmanager
    def deployment_window():
        assert stack.tag == CANDIDATE
        commands.append(("maintenance-on",))
        try:
            yield
        finally:
            assert stack.running_image == CANDIDATE
            commands.append(("maintenance-off",))

    with pytest.raises(mod.DeploymentError, match="Build candidate"):
        mod.run_update(stack, backup_dir, BACKUP_ID, resume=False, deployment_window=deployment_window)
    path = mod.state_path(stack.root, PROJECT)
    failed = mod.read_state(path)
    assert failed.phase == "failed" and failed.deployed_image_id == OLD
    assert failed.target_commit == TARGET and failed.candidate_image_id is None
    assert ("rev-parse", "HEAD") in commands
    stack.build_fails = False
    resolved = mod.run_update(stack, backup_dir, None, resume=True, deployment_window=deployment_window)
    assert resolved.phase == "healthy" and resolved.deployed_image_id == CANDIDATE
    assert mod.read_state(path).recovery_image_id == OLD
    pin = ("docker", "image", "tag", OLD, "seo-werkbank-recovery:" + "1" * 64)
    build = next(cmd for cmd in commands if "build" in cmd)
    assert commands.index(pin) < commands.index(build)
    deploy = next(cmd for cmd in commands if "up" in cmd)
    assert commands.index(("maintenance-on",)) < commands.index(deploy) < commands.index(("maintenance-off",))
    assert deploy[:len(stack.compose)] == tuple(stack.compose)
    assert "--no-deps" in deploy and "--wait" in deploy


def test_wrong_running_image_is_not_marked_deployed(update_fixture):
    mod, stack, backup_dir, _, _ = update_fixture
    stack.deploy_wrong_image = True
    with pytest.raises(mod.DeploymentError, match="Unexpected running image"):
        mod.run_update(stack, backup_dir, BACKUP_ID, resume=False)
    failed = mod.read_state(mod.state_path(stack.root, PROJECT))
    assert failed.phase == "failed" and failed.deployed_image_id == OLD and failed.candidate_image_id == CANDIDATE
    stack.deploy_wrong_image = False
    resolved = mod.run_update(stack, backup_dir, None, resume=True)
    assert resolved.phase == "healthy"


def test_update_rejects_foreign_backup_and_shared_lock_conflict(update_fixture):
    mod, stack, backup_dir, commands, manifest = update_fixture
    manifest.write_text(json.dumps({"project": "other-project", "app_image_id": OLD}), "utf-8")
    with pytest.raises(mod.DeploymentError, match="different Compose project"):
        mod.run_update(stack, backup_dir, BACKUP_ID, resume=False)
    assert not any("build" in cmd for cmd in commands)
    lock = stack.root / "data" / "maintenance.lock"
    with mod.maintenance_lock(lock):
        with pytest.raises(mod.DeploymentError, match="holds the lock"):
            mod.run_update(stack, backup_dir, BACKUP_ID, resume=False)
    assert not lock.exists()


def test_one_click_update_checks_checkout_before_backup(update_fixture, monkeypatch):
    mod, stack, backup_dir, commands, _ = update_fixture
    lock = stack.root / "data" / "maintenance.lock"

    def create_backup():
        assert lock.is_file()
        commands.append(("capture",))
        return BACKUP_ID

    def report(stage):
        commands.append((stage,))

    result = mod.run_update(stack, backup_dir, None, resume=False, create_backup=create_backup, report=report)
    assert result.deployed_commit == TARGET
    assert commands.index(("capture",)) < commands.index(("verify_backup",)) < commands.index(("recovery_image",))
    assert [cmd[0] for cmd in commands if len(cmd) == 1] == [
        "preflight", "backup", "capture", "verify_backup", "recovery_image", "download", "build", "deploy", "healthcheck",
    ]

    commands.clear()
    mod.run_update(stack, backup_dir, None, resume=False, create_backup=create_backup, report=report)
    assert ("up_to_date",) in commands and ("capture",) not in commands

    monkeypatch.setattr(mod, "git_output", lambda root, args: "?? docker-compose.vps.yml.bak-20261202-113800")
    with pytest.raises(mod.DeploymentError, match="dirty Git worktree") as error:
        mod.run_update(stack, backup_dir, None, resume=False, create_backup=create_backup, report=report)
    assert error.value.reason == "dirty_worktree"
    assert ("capture",) not in commands and not lock.exists()


def test_old_backup_is_rejected_after_app_image_changes(update_fixture):
    mod, stack, backup_dir, commands, _ = update_fixture
    stack.running_image = CANDIDATE
    with pytest.raises(mod.DeploymentError, match="image does not match") as error:
        mod.run_update(stack, backup_dir, BACKUP_ID, resume=False)
    assert error.value.reason == "backup_image_mismatch"
    assert not any("build" in cmd for cmd in commands)


def test_one_click_update_refuses_divergent_checkout_before_stopping_app(update_fixture, monkeypatch):
    mod, stack, backup_dir, _, _ = update_fixture
    git_output = mod.git_output

    def git(root, args):
        if args[:2] == ("merge-base", "--is-ancestor"):
            raise mod.DeploymentError("Not an ancestor")
        return git_output(root, args)

    monkeypatch.setattr(mod, "git_output", git)
    with pytest.raises(mod.DeploymentError) as error:
        mod.run_update(stack, backup_dir, None, resume=False,
                       create_backup=lambda: pytest.fail("Backup should not run"))
    assert error.value.reason == "target_not_fast_forward"
