"""List published SEO-Werkbank backup manifests and verify local artifact integrity."""
from __future__ import annotations

import hashlib
import json
import re
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

_BACKUP_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}")
_SHA256 = re.compile(r"[a-f0-9]{64}")
_REQUIRED = {"database.dump", "app-data.tar.gz"}
_ALLOWED = _REQUIRED | {"compose.tar.gz"}
_MANIFEST_LIMIT = 32_768


class BackupError(ValueError):
    """A missing, invalid or damaged backup."""


def _entry(path: Path, expected_directory: bool) -> None:
    info = path.lstat()
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    expected_type = stat.S_ISDIR if expected_directory else stat.S_ISREG
    if reparse or not expected_type(info.st_mode):
        raise BackupError(f"Unexpected file type for {path.name}.")


def _valid_manifest(directory: Path, backup_id: str) -> dict:
    _entry(directory, expected_directory=True)
    path = directory / "manifest.json"
    _entry(path, expected_directory=False)
    try:
        with path.open("rb") as stream:
            raw = stream.read(_MANIFEST_LIMIT + 1)
        if len(raw) > _MANIFEST_LIMIT:
            raise BackupError("Manifest is too large.")
        manifest = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise BackupError("Invalid manifest JSON.") from exc
    if not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1:
        raise BackupError("Unsupported backup manifest version.")
    if manifest.get("backup_id") != backup_id:
        raise BackupError("Backup ID does not match the manifest.")
    try:
        datetime.strptime(backup_id.split("-", 1)[0], "%Y%m%dT%H%M%SZ")
    except ValueError as exc:
        raise BackupError("Invalid backup timestamp.") from exc
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict) or not _REQUIRED <= artifacts.keys() <= _ALLOWED:
        raise BackupError("Manifest must name the database dump and app data archive.")
    for metadata in artifacts.values():
        if (not isinstance(metadata, dict) or type(metadata.get("size_bytes")) is not int or metadata["size_bytes"] < 1
                or not isinstance(metadata.get("sha256"), str) or _SHA256.fullmatch(metadata["sha256"]) is None):
            raise BackupError("Invalid backup artifact metadata.")
    return artifacts


def list_backups(root: Path) -> list[tuple[str, str]]:
    entries = []
    for directory in sorted(root.iterdir(), reverse=True):
        if _BACKUP_ID.fullmatch(directory.name) is None:
            continue
        try:
            _valid_manifest(directory, directory.name)
        except (OSError, BackupError):
            entries.append((directory.name, "invalid manifest"))
        else:
            entries.append((directory.name, "manifest found; integrity not checked"))
    return entries


def verify_backup(root: Path, backup_id: str) -> int:
    if _BACKUP_ID.fullmatch(backup_id) is None:
        raise BackupError("Invalid backup ID.")
    directory = root / backup_id
    artifacts = _valid_manifest(directory, backup_id)
    total = 0
    for name, metadata in artifacts.items():
        path = directory / name
        _entry(path, expected_directory=False)
        if path.stat().st_size != metadata["size_bytes"]:
            raise BackupError(f"Size mismatch for {name}.")
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum != metadata["sha256"]:
            raise BackupError(f"Checksum mismatch for {name}.")
        total += metadata["size_bytes"]
    return total


def plan_retention(root: Path, days: int, keep_min: int, now: datetime | None = None) -> dict:
    if not 1 <= days <= 3650 or not 1 <= keep_min <= 1000:
        raise BackupError("Retention requires 1–3650 days and 1–1000 backups to retain.")
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    verified = []
    skipped = []
    # Entries are newest first. Corrupt or unreadable backups cannot count toward the minimum.
    for backup_id, status in list_backups(root):
        if status != "invalid manifest":
            try:
                verify_backup(root, backup_id)
            except (OSError, BackupError):
                pass
            else:
                verified.append(backup_id)
                continue
        skipped.append(backup_id)
    candidates = []
    for backup_id in verified[keep_min:]:
        stamp = datetime.strptime(backup_id.split("-", 1)[0], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        if stamp < cutoff:
            candidates.append(backup_id)
    candidate_set = set(candidates)
    return {
        "dry_run": True,
        "verified": len(verified),
        "keep_min": keep_min,
        "cutoff_utc": cutoff.isoformat(),
        "candidates": candidates,
        "kept": [backup_id for backup_id in verified if backup_id not in candidate_set],
        "skipped_unverified": skipped,
    }
