import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "full_stack.py"
BACKUP_ID = "20261201T120000Z-1234abcd"


def _published_backup(root, backup_id=BACKUP_ID, *, project=None):
    directory = root / backup_id
    directory.mkdir()
    artifacts = {}
    for name in ("database.dump", "app-data.tar.gz"):
        contents = f"synthetic backup {name}".encode()
        (directory / name).write_bytes(contents)
        artifacts[name] = {"size_bytes": len(contents), "sha256": hashlib.sha256(contents).hexdigest()}
    manifest = {"schema_version": 1, "backup_id": backup_id, "artifacts": artifacts, "note": "synthetic-private-marker"}
    if project is not None:
        manifest["project"] = project
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return directory, manifest


def _run(root, *args):
    return subprocess.run([sys.executable, str(SCRIPT), *args, "--destination", str(root)],
                          cwd=root, capture_output=True, text=True, check=False)


def test_list_distinguishes_unverified_and_invalid_manifests(tmp_path):
    _published_backup(tmp_path)
    broken = "20261201T121000Z-8765abcd"
    (tmp_path / broken).mkdir()
    (tmp_path / ".staging-partial").mkdir()
    result = _run(tmp_path, "backup-list")
    assert result.returncode == 0
    assert result.stdout.splitlines() == [
        f"{broken}\tinvalid manifest", f"{BACKUP_ID}\tmanifest found; integrity not checked",
    ]
    assert not (tmp_path / ".env").exists()


def test_verify_detects_same_size_corruption_and_keeps_details_private(tmp_path):
    directory, _ = _published_backup(tmp_path)
    verified = _run(tmp_path, "backup-verify", BACKUP_ID)
    assert verified.returncode == 0 and "Restore was not tested" in verified.stdout
    assert "synthetic-private-marker" not in verified.stdout
    dump = directory / "database.dump"
    dump.write_bytes(b"x" * dump.stat().st_size)
    corrupt = _run(tmp_path, "backup-verify", BACKUP_ID)
    assert corrupt.returncode == 2 and "Checksum mismatch for database.dump" in corrupt.stderr


def test_verify_rejects_bad_ids_unexpected_artifacts_and_large_manifests(tmp_path):
    directory, manifest = _published_backup(tmp_path)
    invalid_id = _run(tmp_path, "backup-verify", "outside/backup")
    assert invalid_id.returncode == 2 and "Invalid backup ID" in invalid_id.stderr
    manifest["artifacts"]["extra.bin"] = {"size_bytes": 1, "sha256": "0" * 64}
    path = directory / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _run(tmp_path, "backup-verify", BACKUP_ID).returncode == 2
    path.write_bytes(b" " * 33_000)
    oversized = _run(tmp_path, "backup-verify", BACKUP_ID)
    assert oversized.returncode == 2 and "Manifest is too large" in oversized.stderr


def test_verify_rejects_linked_artifacts(tmp_path):
    directory, _ = _published_backup(tmp_path)
    dump = directory / "database.dump"
    relocated = tmp_path / "unrelated.bin"
    dump.rename(relocated)
    try:
        dump.symlink_to(relocated)
    except OSError:
        pytest.skip("Synthetic symlink creation unavailable")
    result = _run(tmp_path, "backup-verify", BACKUP_ID)
    assert result.returncode == 2 and "Unexpected file type for database.dump" in result.stderr


def test_retention_uses_both_age_and_verified_minimum(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    from backup_integrity import plan_retention

    newest = "20261201T120000Z-0000aaaa"
    corrupt = "20261129T120000Z-0000bbbb"
    keep = "20261101T120000Z-0000cccc"
    candidate = "20261001T120000Z-0000dddd"
    for backup_id in (newest, corrupt, keep, candidate):
        _published_backup(tmp_path, backup_id)
    (tmp_path / corrupt / "database.dump").write_bytes(b"damaged")
    plan = plan_retention(tmp_path, days=14, keep_min=2, now=datetime(2026, 12, 1, 13, tzinfo=UTC))
    assert plan["verified"] == 3
    assert plan["kept"] == [newest, keep]
    assert plan["candidates"] == [candidate]
    assert plan["skipped_unverified"] == [corrupt]
    assert {directory.name for directory in tmp_path.iterdir()} == {newest, corrupt, keep, candidate}


def test_retention_cli_requires_explicit_mode_and_keeps_most_recent_verified_backup(tmp_path):
    old = "20200101T120000Z-0000aaaa"
    _published_backup(tmp_path, old)
    assert _run(tmp_path, "backup-prune").returncode == 2
    assert _run(tmp_path, "backup-prune", "--apply").returncode == 2
    assert _run(tmp_path, "backup-prune", "--dry-run", "--apply", "-p", "ours").returncode == 2
    result = _run(tmp_path, "backup-prune", "--dry-run", "--days", "1", "--keep-min", "1")
    assert result.returncode == 0
    assert json.loads(result.stdout)["kept"] == [old]
    assert json.loads(result.stdout)["candidates"] == []
    assert _run(tmp_path, "backup-prune", "--dry-run", "--days", "0").returncode == 2


@pytest.fixture
def retention_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    import full_stack

    repository = tmp_path / "checkout"
    repository.mkdir()
    destination = tmp_path / "backups"
    destination.mkdir()
    monkeypatch.setattr(full_stack, "ROOT", repository)

    def run(*options):
        monkeypatch.setattr(sys, "argv", [str(SCRIPT), "backup-prune", "--destination", str(destination),
                                        "--project-name", "ours", "--keep-min", "1", *options])
        code = full_stack.main()
        result = capsys.readouterr()
        return code, json.loads(result.out) if result.out else {}, result.err

    return run, repository, destination


def test_scoped_preview_and_apply_preserve_recovery_and_foreign_backups(retention_cli):
    from deployment_state import DeploymentState, write_state
    from stack_update import state_path

    run, repository, destination = retention_cli
    newest = "20200301T120000Z-0000aaaa"
    candidate = "20200201T120000Z-0000bbbb"
    recovery = "20200101T120000Z-0000cccc"
    foreign = "20200401T120000Z-0000dddd"
    unscoped = "20200501T120000Z-0000eeee"
    extra = "20200801T120000Z-0000abcd"
    corrupt = "20200901T120000Z-0000bbbb"
    for backup_id in (newest, candidate, recovery, extra, corrupt):
        _published_backup(destination, backup_id, project="ours")
    (destination / extra / "unrelated.txt").write_text("keep this file", encoding="utf-8")
    (destination / corrupt / "database.dump").write_bytes(b"corrupt")
    _published_backup(destination, foreign, project="theirs")
    _published_backup(destination, unscoped)
    write_state(state_path(repository, "ours"), DeploymentState("", "", backup_id=recovery, phase="failed"))

    code, preview, _ = run("--dry-run")
    assert code == 0 and preview["candidates"] == [candidate]
    assert preview["kept"] == [newest, recovery] and preview["protected_backup"] == recovery
    assert preview["skipped_outside_project"] == [unscoped, foreign]
    assert preview["skipped_unverified"] == [corrupt, extra]
    assert (destination / candidate).is_dir()

    code, result, _ = run("--apply")
    assert code == 0 and result["removed"] == [candidate] and not result["failed"]
    assert "synthetic-private-marker" not in json.dumps(result)
    assert {directory.name for directory in destination.iterdir()} == {newest, recovery, foreign, unscoped, extra, corrupt}
    assert run("--apply")[1]["removed"] == []


def test_prune_refuses_shared_maintenance_lock(retention_cli):
    from stack_update import maintenance_lock

    run, repository, destination = retention_cli
    previous = "20200101T120000Z-0000aaaa"
    _published_backup(destination, previous, project="ours")
    _published_backup(destination, "20200201T120000Z-0000bbbb", project="ours")
    with maintenance_lock(repository / "data" / "maintenance.lock"):
        code, _, error = run("--apply")
        assert code == 2 and "holds the lock" in error
    assert (destination / previous).is_dir()


def test_scoped_plan_excludes_future_backups_and_keeps_cutoff_boundary(retention_cli):
    from backup_integrity import plan_retention

    _, _, destination = retention_cli
    before = "20261117T115959Z-0000aaaa"
    boundary = "20261117T120000Z-0000bbbb"
    recent = "20261128T120000Z-0000cccc"
    future = "20261202T120000Z-0000dddd"
    for backup_id in (before, boundary, recent, future):
        _published_backup(destination, backup_id, project="ours")
    plan = plan_retention(destination, days=14, keep_min=2, now=datetime(2026, 12, 1, 12, tzinfo=UTC), project="ours")
    assert plan["kept"] == [recent, boundary] and plan["candidates"] == [before]
    assert plan["skipped_unverified"] == [future]


def test_interrupted_prune_reports_quarantine_without_touching_other_files(retention_cli, monkeypatch):
    run, _, destination = retention_cli
    earliest = "20200101T120000Z-0000aaaa"
    previous = "20200201T120000Z-0000bbbb"
    newest = "20200301T120000Z-0000cccc"
    for backup_id in (earliest, previous, newest):
        _published_backup(destination, backup_id, project="ours")
    interrupted = destination / f".pruning-{previous}"
    original_unlink = Path.unlink

    def fail_unlink(path, *args, **kwargs):
        if path == interrupted / "app-data.tar.gz":
            raise PermissionError("test filesystem failure")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_unlink)
    code, result, _ = run("--apply")
    assert code == 2 and result["failed"] == [previous] and result["removed"] == [earliest]
    assert (interrupted / "manifest.json").is_file() and (destination / newest).is_dir()
    assert not (destination / previous).exists()
    code, repeated, _ = run("--apply")
    assert code == 0 and repeated["previously_interrupted"] == [previous] and repeated["removed"] == []
