import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "full_stack.py"
BACKUP_ID = "20261201T120000Z-1234abcd"


def _published_backup(root):
    directory = root / BACKUP_ID
    directory.mkdir()
    artifacts = {}
    for name in ("database.dump", "app-data.tar.gz"):
        contents = f"synthetic backup {name}".encode()
        (directory / name).write_bytes(contents)
        artifacts[name] = {"size_bytes": len(contents), "sha256": hashlib.sha256(contents).hexdigest()}
    manifest = {"schema_version": 1, "backup_id": BACKUP_ID, "artifacts": artifacts, "note": "synthetic-private-marker"}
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
