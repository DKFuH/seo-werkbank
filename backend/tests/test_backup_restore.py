import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

BACKUP_ID = "20200101T120000Z-1042abcd"
TARGET = "seo-restore-fixture"
PASSWORD = "fixture-target-password-only"  # noqa: S105 - synthetic fixture


@pytest.fixture
def snapshot(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "scripts"))
    import backup_restore

    directory = tmp_path / BACKUP_ID
    directory.mkdir()

    def prepare(name="restore-marker", *, member_type=tarfile.REGTYPE, external_key=False, local_key=True):
        (directory / "database.dump").write_bytes(b"fixture database")
        with tarfile.open(directory / "app-data.tar.gz", "w:gz") as archive:
            member = tarfile.TarInfo(name)
            member.type = member_type
            payload = b"fixture file" if member.isfile() else b""
            member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))
            if local_key and not external_key:
                marker = tarfile.TarInfo("./.integration_master_key")
                marker.size = len(b"fixture local key")
                archive.addfile(marker, io.BytesIO(b"fixture local key"))
        manifest = {
            "schema_version": 1, "backup_id": BACKUP_ID, "project": "fixture-source",
            "app_image_id": "sha256:" + "a" * 64, "postgres_image_id": "sha256:" + "b" * 64,
            "external_master_key_configured": external_key,
            "artifacts": {
                path.name: {"size_bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                for path in directory.iterdir() if path.name != "manifest.json"
            },
        }
        (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    return backup_restore, prepare, root, tmp_path


def _mock_commands(monkeypatch, module, *, occupied=False, fail_dump=False):
    commands = []

    def run(argv, *, env, stdin, **kwargs):
        commands.append(argv)
        assert PASSWORD not in " ".join(argv)
        assert env["COMPOSE_DISABLE_ENV_FILE"] == "1"
        if "pg_restore" in argv and fail_dump:
            raise subprocess.CalledProcessError(1, argv, stderr=PASSWORD.encode())
        if stdin:
            assert stdin.read()
        return subprocess.CompletedProcess(argv, 0, stdout=b"existing\n" if occupied else b"")

    monkeypatch.setattr(module.subprocess, "run", run)
    return commands


def test_restore_uses_dedicated_empty_stack_and_checks_app_last(snapshot, monkeypatch):
    module, prepare, root, source = snapshot
    prepare()
    commands = _mock_commands(monkeypatch, module)
    module.restore_backup(root, source, BACKUP_ID, TARGET, {"POSTGRES_PASSWORD": PASSWORD})
    compose = [argv for argv in commands if argv[:2] == ["docker", "compose"]]
    assert all(argv[2:6] == ["-f", "docker-compose.restore.yml", "-p", TARGET] for argv in compose)
    assert [argv[6] for argv in compose] == ["up", "exec", "run", "up"]
    assert "pg_restore" in compose[1] and "--single-transaction" in compose[1]
    assert compose[-1][-1] == "app" and "--wait" in compose[-1]
    spec = (root / "docker-compose.restore.yml").read_text(encoding="utf-8")
    assert "internal: true" in spec and "network_mode: none" in spec
    assert 'SEO_SCHEDULER_ENABLED: "false"' in spec and "ports:" not in spec


def test_restore_extractor_executes_against_empty_target(snapshot, monkeypatch):
    module, prepare, _, source = snapshot
    prepare()
    root = source / "empty-target"
    root.mkdir()
    code = module._EXTRACT.replace("Path('/data')", f"Path({str(root)!r})")
    ownership_changes = []
    monkeypatch.setattr(os, "chown", lambda path, uid, gid, **kwargs: ownership_changes.append((path, uid, gid)), raising=False)
    with (source / BACKUP_ID / "app-data.tar.gz").open("rb") as stream:
        monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=stream))
        exec(compile(code, "<restore extractor>", "exec"), {})
    marker = root / "restore-marker"
    assert marker.read_bytes() == b"fixture file"
    assert (marker, 1000, 1000) in ownership_changes and (root, 1000, 1000) in ownership_changes


def test_status_export_verifies_backup_without_claiming_restore(snapshot, monkeypatch):
    _, prepare, _, source = snapshot
    import maintenance_status

    prepare()
    status_dir = source / "status"
    monkeypatch.setattr(sys, "argv", ["maintenance_status.py", "--status-dir", str(status_dir),
                                    "--backup-dir", str(source), "--backup-id", BACKUP_ID])
    assert maintenance_status.main() == 0
    path = status_dir / "maintenance-status.json"
    status = json.loads(path.read_text(encoding="utf-8"))
    assert status["backup"]["integrity"] == "verified"
    assert status["backup"]["size_bytes"] > 0
    assert "restore_test_at" not in status["backup"]
    assert str(source) not in path.read_text(encoding="utf-8")

    from backup_integrity import record_restore_test

    record_restore_test(source, "unrelated-fixture", BACKUP_ID)
    assert maintenance_status.main() == 0
    assert "restore_test_at" not in json.loads(path.read_text(encoding="utf-8"))["backup"]

    record_restore_test(source, "fixture-source", BACKUP_ID)
    assert maintenance_status.main() == 0
    status = json.loads(path.read_text(encoding="utf-8"))["backup"]
    assert status["restore_test_backup_id"] == BACKUP_ID and status["restore_test_at"]
    record = source / ".restore-verified-fixture-source.json"
    record.write_text(json.dumps({"schema_version": 1, "backup_id": BACKUP_ID, "tested_at": "2099-12-01T12:00:00Z"}),
                      encoding="utf-8")
    assert maintenance_status.main() == 0
    assert "restore_test_at" not in json.loads(path.read_text(encoding="utf-8"))["backup"]


@pytest.mark.parametrize(("path", "member_type"), [
    ("/unexpected", tarfile.REGTYPE), ("parent/../unexpected", tarfile.REGTYPE),
    ("unexpected-link", tarfile.SYMTYPE), ("unexpected-device", tarfile.CHRTYPE),
])
def test_restore_rejects_unsafe_archive_before_docker(snapshot, monkeypatch, path, member_type):
    module, prepare, root, source = snapshot
    prepare(path, member_type=member_type)
    commands = _mock_commands(monkeypatch, module)
    with pytest.raises(module.BackupError, match="unsafe or duplicate"):
        module.restore_backup(root, source, BACKUP_ID, TARGET, {"POSTGRES_PASSWORD": PASSWORD})
    assert commands == []


def test_restore_rejects_missing_external_key_or_existing_target(snapshot, monkeypatch):
    module, prepare, root, source = snapshot
    prepare(external_key=True)
    commands = _mock_commands(monkeypatch, module, occupied=True)
    with pytest.raises(module.BackupError, match="key configuration"):
        module.restore_backup(root, source, BACKUP_ID, TARGET, {"POSTGRES_PASSWORD": PASSWORD})
    assert commands == []
    with pytest.raises(module.BackupError, match="already contains Docker resources"):
        module.restore_backup(root, source, BACKUP_ID, TARGET, {"POSTGRES_PASSWORD": PASSWORD, "SEO_MASTER_KEY": "fixture"})
    assert len(commands) == 1


def test_restore_rejects_missing_local_key_before_docker(snapshot, monkeypatch):
    module, prepare, root, source = snapshot
    prepare(local_key=False)
    commands = _mock_commands(monkeypatch, module)
    with pytest.raises(module.BackupError, match="missing the local integration master-key file"):
        module.restore_backup(root, source, BACKUP_ID, TARGET, {"POSTGRES_PASSWORD": PASSWORD})
    assert commands == []


def test_restore_does_not_start_app_on_dump_failure(snapshot, monkeypatch):
    module, prepare, root, source = snapshot
    prepare()
    commands = _mock_commands(monkeypatch, module, fail_dump=True)
    with pytest.raises(module.BackupError, match="Restore PostgreSQL failed") as exc:
        module.restore_backup(root, source, BACKUP_ID, TARGET, {"POSTGRES_PASSWORD": PASSWORD})
    assert PASSWORD not in str(exc.value)
    assert not any(argv[-1] == "app" for argv in commands)
