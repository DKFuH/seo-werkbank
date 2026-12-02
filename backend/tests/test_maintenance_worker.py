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
                     project_name="fixture-stack", compose_file=[], env_file=None, enable_updates=False)
    instance = maintenance_worker.Worker(args)
    return maintenance_worker, instance, args


def _request(worker, action, **changes):
    payload = {"id": "a" * 32, "action": action, "confirmed": True, "backup_id": None, "created_at": int(time.time()), **changes}
    worker.request.write_text(json.dumps(payload), encoding="utf-8")
    return payload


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
