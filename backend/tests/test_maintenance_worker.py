import json
import time
from argparse import Namespace
from pathlib import Path

import pytest


@pytest.fixture
def worker(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import maintenance_worker

    folders = {name: tmp_path / name for name in ("checkout", "status", "requests", "backups")}
    for path in folders.values():
        path.mkdir()
    monkeypatch.setattr(maintenance_worker, "ROOT", folders["checkout"])
    args = Namespace(backup_dir=folders["backups"], request_dir=folders["requests"], status_dir=folders["status"],
                     project_name="fixture-stack", compose_file=[], env_file=None, enable_updates=False,
                     proxy_maintenance_dir=None)
    instance = maintenance_worker.Worker(args)
    return maintenance_worker, instance, args


def _request(worker, action, **changes):
    payload = {"id": "a" * 32, "action": action, "confirmed": True, "backup_id": None, "created_at": int(time.time()), **changes}
    worker.request.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def test_automatic_check_runs_in_background_without_installing(worker, monkeypatch):
    module, instance, args = worker
    launches = []
    ticks = iter([0, 0, 0, 0, 2, 2, 2, 2, 86403, 86403, 86403, 86403])
    monkeypatch.setattr(module, "Worker", lambda args: instance)
    monkeypatch.setattr(module.time, "monotonic", lambda: next(ticks, 86403))
    monkeypatch.setattr(module, "signal", Namespace(signal=lambda *args: None, SIGTERM=15))
    monkeypatch.setattr(instance, "step", lambda: False)
    monkeypatch.setattr(instance, "refresh_command", lambda **kw: ["check-update"] if kw.get("check_update") else [])

    class Process:
        def poll(self):
            return 0

        def wait(self):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(module.subprocess, "Popen", lambda command, **kw: launches.append(command) or Process())
    monkeypatch.setattr(module.time, "sleep", lambda seconds: (_ for _ in ()).throw(KeyboardInterrupt()) if len(launches) == 2 else None)
    monkeypatch.setattr(module.sys, "argv", ["maintenance_worker.py", "--backup-dir", str(args.backup_dir)])
    assert module.main() == 0
    assert launches == [["check-update"], ["check-update"]]


def test_worker_revalidates_action_and_recovers_interrupted_request(worker, monkeypatch):
    module, instance, args = worker
    calls = []
    monkeypatch.setattr(instance, "execute", lambda action, backup: calls.append((action, backup)) or {})
    monkeypatch.setattr(instance, "refresh", lambda **kwargs: None)
    _request(instance, "update", backup_id="20201201T000000Z-abcd1234")
    instance.step()
    assert instance.latest["phase"] == "failed" and calls == []
    payload = _request(instance, "restart_app", id="b" * 32)
    instance.latest = {"id": payload["id"], "action": payload["action"], "phase": "running"}
    instance.publish()
    restarted = module.Worker(args)
    monkeypatch.setattr(restarted, "execute", lambda *args: pytest.fail("Interrupted action was replayed"))
    restarted.step()
    assert restarted.latest["phase"] == "interrupted" and not restarted.request.exists()
    _request(instance, "restart_app", id="c" * 32)
    instance.step()
    assert instance.latest["phase"] == "succeeded" and calls == [("restart_app", None)]


def test_worker_restarts_app_after_failed_capture(worker, monkeypatch):
    module, instance, _ = worker
    image = "sha256:" + "1" * 64
    calls = []
    monkeypatch.setattr(instance.stack, "app", lambda: (image, "healthy"))
    monkeypatch.setattr(instance.stack, "run", lambda args, phase: calls.append(args))
    monkeypatch.setattr(instance, "wait_for_app", lambda expected: calls.append(expected))

    def failed(*args):
        raise module.BackupError("capture failed")

    monkeypatch.setattr(module, "capture_backup", failed)
    with pytest.raises(module.BackupError, match="capture failed"):
        instance.execute("backup", None)
    assert [args[len(instance.stack.compose):] for args in calls[:2]] == [
        ["stop", "--timeout", "90", "app"], ["start", "app"],
    ]
    assert calls[-1] == image


def test_update_reports_failure_without_exposing_host_output(worker, monkeypatch):
    module, instance, args = worker
    args.enable_updates = True
    instance = module.Worker(args)
    monkeypatch.setattr(instance, "refresh", lambda **kwargs: None)

    def blocked(stack, backups, backup_id, *, create_backup, report, **kwargs):
        assert backup_id is None and create_backup == instance.create_backup
        report("preflight")
        status = json.loads(instance.control.read_text(encoding="utf-8"))
        assert status["latest"]["phase"] == "running" and status["latest"]["stage"] == "preflight"
        raise module.DeploymentError("private host detail", reason="dirty_worktree")

    monkeypatch.setattr(module, "run_update", blocked)
    _request(instance, "update_auto")
    assert not instance.step()
    status = json.loads(instance.control.read_text(encoding="utf-8"))
    assert status["latest"]["phase"] == "failed"
    assert status["latest"]["error_code"] == "dirty_worktree"
    assert "private host detail" not in json.dumps(status)


@pytest.mark.parametrize("stage", ["healthcheck", "up_to_date"])
def test_update_worker_reloads_only_after_install(worker, monkeypatch, stage):
    module, _, args = worker
    args.enable_updates = True
    instance = module.Worker(args)
    commit = "d" * 40
    calls = []

    def execute(action, backup_id):
        instance.report_update_stage(stage)
        return {"deployed_commit": commit}

    def reload(executable, argv):
        assert not instance.request.exists()
        assert not (module.ROOT / "data" / "maintenance-console.lock").exists()
        state = json.loads(instance.control.read_text(encoding="utf-8"))
        assert state["latest"]["phase"] == "running" and state["latest"]["stage"] == "restart_worker"
        assert state["latest"]["deployed_commit"] == commit
        restarted = new_worker(args)
        assert restarted.latest["phase"] == "succeeded"
        calls.append((executable, argv))

    monkeypatch.setattr(instance, "execute", execute)
    monkeypatch.setattr(instance, "refresh", lambda **kwargs: None)
    new_worker = module.Worker
    monkeypatch.setattr(module, "Worker", lambda args: instance)
    monkeypatch.setattr(module, "signal", Namespace(signal=lambda *args: None, SIGTERM=15))
    monkeypatch.setattr(module.sys, "argv", ["maintenance_worker.py", "--backup-dir", str(args.backup_dir)])
    monkeypatch.setattr(module.os, "execv", reload)
    _request(instance, "update_auto")
    if stage == "up_to_date":
        assert not instance.step()
    else:
        assert module.main() == 0
    assert len(calls) == (1 if stage == "healthcheck" else 0)


def test_restart_publishes_proxy_page_until_app_is_verified(worker, monkeypatch, tmp_path):
    module, _, args = worker
    proxy_dir = tmp_path / "nginx-page"
    proxy_dir.mkdir()
    args.proxy_maintenance_dir = proxy_dir
    instance = module.Worker(args)
    page = proxy_dir / "current.html"
    image = "sha256:" + "1" * 64
    monkeypatch.setattr(instance.stack, "app", lambda: (image, "healthy"))
    monkeypatch.setattr(instance.stack, "verify_app", lambda expected: None)
    monkeypatch.setattr(instance, "wait_for_app", lambda expected: None)

    def restart(command, phase):
        assert "App-Neustart läuft" in page.read_text(encoding="utf-8")

    monkeypatch.setattr(instance.stack, "run", restart)
    instance.execute("restart_app", None)
    assert not page.exists()


def test_unhealthy_app_leaves_failure_page_until_recovery(worker, monkeypatch, tmp_path):
    module, _, args = worker
    proxy_dir = tmp_path / "nginx-page"
    proxy_dir.mkdir()
    args.proxy_maintenance_dir = proxy_dir
    instance = module.Worker(args)
    page = proxy_dir / "current.html"
    image = "sha256:" + "1" * 64
    monkeypatch.setattr(instance.stack, "app", lambda: (image, "exited"))
    monkeypatch.setattr(instance.stack, "run", lambda *args: None)

    def failed(expected):
        assert page.is_file()
        raise module.DeploymentError("App unavailable")

    monkeypatch.setattr(instance, "wait_for_app", failed)
    with pytest.raises(module.DeploymentError, match="App unavailable"):
        instance.execute("restart_app", None)
    assert "Anwendung derzeit nicht verfügbar" in page.read_text(encoding="utf-8")
    monkeypatch.setattr(instance.stack, "app", lambda: (image, "healthy"))
    monkeypatch.setattr(instance.stack, "verify_app", lambda expected: None)
    instance.reconcile_proxy()
    assert not page.exists()
