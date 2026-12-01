import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "full_stack.py"
BACKUP_ID = "20261201T120000Z-1234abcd"


def _published_backup(root, backup_id=BACKUP_ID):
    directory = root / backup_id
    directory.mkdir()
    artifacts = {}
    for name in ("database.dump", "app-data.tar.gz"):
        contents = f"synthetic backup {name}".encode()
        (directory / name).write_bytes(contents)
        artifacts[name] = {"size_bytes": len(contents), "sha256": hashlib.sha256(contents).hexdigest()}
    manifest = {"schema_version": 1, "backup_id": backup_id, "artifacts": artifacts, "note": "synthetic-private-marker"}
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


def test_retention_cli_requires_dry_run_and_keeps_most_recent_verified_backup(tmp_path):
    old = "20200101T120000Z-0000aaaa"
    _published_backup(tmp_path, old)
    assert _run(tmp_path, "backup-prune").returncode == 2
    result = _run(tmp_path, "backup-prune", "--dry-run", "--days", "1", "--keep-min", "1")
    assert result.returncode == 0
    assert json.loads(result.stdout)["kept"] == [old]
    assert json.loads(result.stdout)["candidates"] == []
    assert _run(tmp_path, "backup-prune", "--dry-run", "--days", "0").returncode == 2
