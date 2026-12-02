import copy
import errno
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def capture(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import backup_capture as module

    repository = tmp_path / "source"
    repository.mkdir()
    destination = tmp_path / "backups"
    destination.mkdir()
    app_id, db_id = "a" * 64, "b" * 64
    labels = {"com.docker.compose.project": "seo-test"}
    image = "sha256:" + "c" * 64
    state = {"StartedAt": "start", "FinishedAt": "finish", "Status": "exited"}
    app = {"Id": app_id, "Image": image, "State": state, "RestartCount": 0,
           "Config": {"Labels": labels, "Env": ["SEO_DATA_DIR=/data", "SEO_MASTER_KEY=private-marker",
                                               "SEO_DATABASE_URL=postgresql+psycopg://user:db-private-marker@postgres/db"]},
           "Mounts": [{"Destination": "/data", "Type": "volume", "Name": "seo-test_data"}]}
    db = {"Id": db_id, "Image": image, "State": {**state, "Status": "running"}, "RestartCount": 0,
          "Config": {"Labels": labels, "Env": ["POSTGRES_USER=user", "POSTGRES_DB=db"]}}
    return module, repository, destination, {"app": app, "postgres": db}


def _fake_docker(monkeypatch, module, services, *, fail_archive=False, restart_app=False, disk_full=False, missing_key=False):
    sequence = []
    app = services["app"]

    def run(argv, *, stdout, **kwargs):
        sequence.append(argv)
        if argv[:2] == ["docker", "inspect"]:
            service = next(item for item in services.values() if item["Id"] == argv[-1])
            if service is not app:
                # Health probes may advance while a backup is running.
                service["State"]["Health"] = {"probe": len(sequence)}
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps([service]).encode())
        if "ps" in argv:
            return subprocess.CompletedProcess(argv, 0, stdout=services[argv[-1]]["Id"].encode())
        if "pg_database_size" in argv[-1]:
            return subprocess.CompletedProcess(argv, 0, stdout=b"4096\n")
        if argv[-1] == "/data/.integration_master_key" and missing_key:
            raise subprocess.CalledProcessError(1, argv, stderr=b"private-marker")
        if "--entrypoint" in argv and argv[argv.index("--entrypoint") + 1] == "du":
            return subprocess.CompletedProcess(argv, 0, stdout=b"8 /data\n")
        if "pg_dump" in argv[-1]:
            stdout.write(b"PGDMP synthetic backup")
        if "--entrypoint" in argv and argv[argv.index("--entrypoint") + 1] == "tar":
            stdout.write(b"synthetic volume archive")
            if disk_full:
                raise OSError(errno.ENOSPC, "disk full")
            if fail_archive:
                raise subprocess.CalledProcessError(1, argv, stderr=b"private-marker")
            if restart_app:
                app["RestartCount"] += 1
        return subprocess.CompletedProcess(argv, 0, stdout=None)

    monkeypatch.setattr(module.subprocess, "run", run)
    return sequence


def test_stopped_stack_is_published_without_secret_values(monkeypatch, capture):
    module, repository, destination, services = capture
    sequence = _fake_docker(monkeypatch, module, copy.deepcopy(services))
    backup_id = module.capture_backup(repository, destination, ["docker", "compose", "-p", "seo-test"], {})
    assert module.verify_backup(destination, backup_id) > 0
    manifest = (destination / backup_id / "manifest.json").read_text(encoding="utf-8")
    assert json.loads(manifest)["external_master_key_configured"] is True
    assert "private-marker" not in manifest
    mount = "type=volume,source=seo-test_data,target=/data,readonly"
    assert any(mount in argv and "none" in argv for argv in sequence)
    assert not any("stop" in argv or "start" in argv for argv in sequence)


@pytest.mark.parametrize(("fail_archive", "restart_app"), [(True, False), (False, True)])
def test_capture_does_not_publish_partial_or_inconsistent_backups(monkeypatch, capture, fail_archive, restart_app):
    module, repository, destination, services = capture
    _fake_docker(monkeypatch, module, services, fail_archive=fail_archive, restart_app=restart_app)
    with pytest.raises(module.BackupError, match="Archive app volume failed|state changed") as exc:
        module.capture_backup(repository, destination, ["docker", "compose"], {})
    assert "private-marker" not in str(exc.value)
    assert list(destination.iterdir()) == []


def test_capture_rejects_running_app_and_destination_inside_repository(monkeypatch, capture):
    module, repository, destination, services = capture
    services["app"]["State"]["Status"] = "running"
    sequence = _fake_docker(monkeypatch, module, services)
    with pytest.raises(module.BackupError, match="Stop the app"):
        module.capture_backup(repository, destination, ["docker", "compose"], {})
    assert not any("exec" in argv or "run" in argv for argv in sequence)
    with pytest.raises(module.BackupError, match="outside the repository"):
        module.capture_backup(repository, repository, ["docker", "compose"], {})


def test_capture_checks_space_before_creating_a_dump(monkeypatch, capture):
    module, repository, destination, services = capture
    sequence = _fake_docker(monkeypatch, module, services)
    monkeypatch.setattr(shutil, "disk_usage", lambda path: SimpleNamespace(free=0))
    with pytest.raises(module.BackupError, match="Not enough free space"):
        module.capture_backup(repository, destination, ["docker", "compose"], {})
    assert not any("pg_dump" in argv[-1] for argv in sequence)
    assert not list(destination.iterdir())


def test_space_exhausted_during_capture_cleans_staging(monkeypatch, capture):
    module, repository, destination, services = capture
    _fake_docker(monkeypatch, module, services, disk_full=True)
    with pytest.raises(module.BackupError, match="Archive app volume failed"):
        module.capture_backup(repository, destination, ["docker", "compose"], {})
    assert not list(destination.iterdir())


def test_capture_rejects_missing_local_key_before_dump(monkeypatch, capture):
    module, repository, destination, services = capture
    services["app"]["Config"]["Env"].remove("SEO_MASTER_KEY=private-marker")
    sequence = _fake_docker(monkeypatch, module, services, missing_key=True)
    with pytest.raises(module.BackupError, match="Check local integration master-key file failed") as exc:
        module.capture_backup(repository, destination, ["docker", "compose"], {})
    assert "private-marker" not in str(exc.value)
    assert not any("pg_dump" in argv[-1] for argv in sequence)
    assert not list(destination.iterdir())
