"""List published SEO-Werkbank backup manifests and verify local artifact integrity."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

_BACKUP_ID = re.compile(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}")
_SHA256 = re.compile(r"[a-f0-9]{64}")
_PROJECT = re.compile(r"[a-z0-9][a-z0-9_-]*")
_REQUIRED = {"database.dump", "app-data.tar.gz"}
_ALLOWED = _REQUIRED | {"compose.tar.gz"}
_MANIFEST_LIMIT = 32_768
_PRUNING = ".pruning-"


class BackupError(ValueError):
    """A missing, invalid or damaged backup."""


def _entry(path: Path, expected_directory: bool) -> os.stat_result:
    info = path.lstat()
    reparse = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    expected_type = stat.S_ISDIR if expected_directory else stat.S_ISREG
    if reparse or not expected_type(info.st_mode):
        raise BackupError(f"Unexpected file type for {path.name}.")
    return info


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
        _backup_timestamp(backup_id)
    except ValueError as exc:
        raise BackupError("Invalid backup timestamp.") from exc
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict) or not _REQUIRED <= artifacts.keys() <= _ALLOWED:
        raise BackupError("Manifest must name the database dump and app data archive.")
    for metadata in artifacts.values():
        if (not isinstance(metadata, dict) or type(metadata.get("size_bytes")) is not int or metadata["size_bytes"] < 1
                or not isinstance(metadata.get("sha256"), str) or _SHA256.fullmatch(metadata["sha256"]) is None):
            raise BackupError("Invalid backup artifact metadata.")
    return manifest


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
    return _verify_artifacts(root / backup_id, read_backup_manifest(root, backup_id)["artifacts"])


def read_backup_manifest(root: Path, backup_id: str) -> dict:
    if _BACKUP_ID.fullmatch(backup_id) is None:
        raise BackupError("Invalid backup ID.")
    return _valid_manifest(root / backup_id, backup_id)


def backup_project(root: Path, backup_id: str) -> str | None:
    project = read_backup_manifest(root, backup_id).get("project")
    return project if isinstance(project, str) and _PROJECT.fullmatch(project) else None


def _verify_artifacts(directory: Path, artifacts: dict) -> int:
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


def _retention_artifacts(manifest: dict, directory: Path) -> dict:
    artifacts = manifest["artifacts"]
    expected = {"manifest.json", *artifacts}
    present = {path.name for path in directory.iterdir()}
    if present != expected:
        raise BackupError("Unexpected contents in backup directory.")
    return artifacts


def plan_retention(root: Path, days: int, keep_min: int, now: datetime | None = None, *,
                   project: str | None = None, protected_backup: str | None = None) -> dict:
    if not 1 <= days <= 3650 or not 1 <= keep_min <= 1000:
        raise BackupError("Retention requires 1–3650 days and 1–1000 backups to retain.")
    if protected_backup is not None and (not isinstance(protected_backup, str) or not _BACKUP_ID.fullmatch(protected_backup)):
        raise BackupError("The deployment recovery backup ID is invalid.")
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(days=days)
    verified = []
    skipped = []
    outside_project = []
    # Entries are newest first. Corrupt or unreadable backups cannot count toward the minimum.
    for directory in sorted(root.iterdir(), reverse=True):
        backup_id = directory.name
        if _BACKUP_ID.fullmatch(backup_id) is None:
            continue
        try:
            manifest = _valid_manifest(directory, backup_id)
            if project is not None and manifest.get("project") != project:
                outside_project.append(backup_id)
                continue
            if project is not None and _backup_timestamp(backup_id) > now:
                raise BackupError("Backup timestamp is in the future.")
            artifacts = manifest["artifacts"] if project is None else _retention_artifacts(manifest, directory)
            _verify_artifacts(directory, artifacts)
        except (OSError, BackupError):
            skipped.append(backup_id)
        else:
            verified.append(backup_id)
    candidates = []
    for backup_id in verified[keep_min:]:
        if backup_id != protected_backup and _backup_timestamp(backup_id) < cutoff:
            candidates.append(backup_id)
    candidate_set = set(candidates)
    plan = {
        "dry_run": True,
        "verified": len(verified),
        "keep_min": keep_min,
        "cutoff_utc": cutoff.isoformat(),
        "candidates": candidates,
        "kept": [backup_id for backup_id in verified if backup_id not in candidate_set],
        "skipped_unverified": skipped,
    }
    if project is not None:
        plan.update(project=project, skipped_outside_project=outside_project,
                    protected_backup=protected_backup)
    return plan


def _backup_timestamp(backup_id: str) -> datetime:
    return datetime.strptime(backup_id.split("-", 1)[0], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def _restore_record_path(destination: Path, project: str) -> Path:
    if _PROJECT.fullmatch(project) is None:
        raise BackupError("Invalid source project for restore verification.")
    return destination / f".restore-verified-{project}.json"


def record_restore_test(destination: Path, project: str, backup_id: str) -> None:
    path = _restore_record_path(destination, project)
    if _BACKUP_ID.fullmatch(backup_id) is None:
        raise BackupError("Invalid backup ID.")
    payload = {"schema_version": 1, "backup_id": backup_id, "tested_at": datetime.now(UTC).isoformat()}
    fd, filename = tempfile.mkstemp(dir=destination, prefix=".restore-")
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_restore_test(destination: Path, project: str) -> dict[str, str]:
    path = _restore_record_path(destination, project)
    try:
        _entry(path, expected_directory=False)
        with path.open("rb") as stream:
            raw = stream.read(1025)
        if len(raw) > 1024:
            return {}
        payload = json.loads(raw)
        if not isinstance(payload, dict) or set(payload) != {"schema_version", "backup_id", "tested_at"}:
            return {}
        backup_id = payload["backup_id"]
        if type(payload["schema_version"]) is not int or payload["schema_version"] != 1 or not _BACKUP_ID.fullmatch(backup_id):
            return {}
        tested = datetime.fromisoformat(payload["tested_at"])
        if tested.tzinfo is None or not _backup_timestamp(backup_id) <= tested <= datetime.now(UTC):
            return {}
    except (OSError, ValueError, TypeError):
        return {}
    return {"restore_test_at": tested.astimezone(UTC).isoformat(), "restore_test_backup_id": backup_id}


def apply_retention(root: Path, repository: Path, days: int, keep_min: int, *,
                    project: str, protected_backup: str | None) -> dict:
    """Run under the launcher's shared maintenance lock."""
    _entry(root, expected_directory=True)
    root = root.resolve(strict=True)
    if root.is_relative_to(repository.resolve()):
        raise BackupError("Choose a backup directory outside the repository.")
    plan = plan_retention(root, days, keep_min, project=project, protected_backup=protected_backup)
    removed = []
    interrupted = []
    failed = []
    # A renamed backup is no longer published even if the host stops during removal.
    # Report previous interruptions for operator review; they never reduce the retained minimum.
    for path in sorted(root.glob(f"{_PRUNING}*")):
        name = path.name.removeprefix(_PRUNING)
        if _BACKUP_ID.fullmatch(name):
            interrupted.append(name)
    for backup_id in plan["candidates"]:
        directory = root / backup_id
        staged = root / f"{_PRUNING}{backup_id}"
        try:
            try:
                staged.lstat()
            except FileNotFoundError:
                pass
            else:
                raise BackupError("A previous removal already uses this backup ID.")
            before = _entry(directory, expected_directory=True)
            manifest = _valid_manifest(directory, backup_id)
            if manifest.get("project") != project:
                raise BackupError("Backup project changed after planning.")
            _verify_artifacts(directory, _retention_artifacts(manifest, directory))
            directory.rename(staged)
            after = _entry(staged, expected_directory=True)
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                raise BackupError("Backup directory changed after verification.")
            for name in (*manifest["artifacts"], "manifest.json"):
                path = staged / name
                _entry(path, expected_directory=False)
                path.unlink()
            staged.rmdir()
        except (OSError, BackupError):
            failed.append(backup_id)
            # Keep the remaining files inside the private quarantine.
        else:
            removed.append(backup_id)
    return {**plan, "dry_run": False, "removed": removed, "failed": failed,
            "previously_interrupted": interrupted}
