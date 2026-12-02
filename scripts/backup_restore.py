"""Verify and restore a native backup into a new isolated Docker Compose project."""
from __future__ import annotations

import os
import re
import subprocess
import tarfile
from pathlib import Path, PurePosixPath

from backup_integrity import BackupError, read_backup_manifest, verify_backup

_TARGET = re.compile(r"seo-restore-[a-z0-9][a-z0-9_-]{0,40}")
_IMAGE = re.compile(r"sha256:[a-f0-9]{64}")
_PASSWORD = re.compile(r"[A-Za-z0-9_-]{24,128}")

# Runs only in the networkless extractor, against the new project volume.
_EXTRACT = """import os, sys, tarfile
from pathlib import Path

root = Path('/data')
if any(root.iterdir()):
    raise SystemExit('Target app volume is not empty')
with tarfile.open(fileobj=sys.stdin.buffer, mode='r|gz') as archive:
    archive.extractall(root, filter='data')
for current, directories, files in os.walk(root):
    for name in directories + files:
        os.chown(Path(current) / name, 1000, 1000, follow_symlinks=False)
os.chown(root, 1000, 1000)
"""


def _validate_archive(path: Path, *, require_local_key: bool) -> None:
    seen = set()
    has_local_key = False
    try:
        with tarfile.open(path, "r:gz") as archive:
            for entry in archive:
                relative = PurePosixPath(entry.name)
                if (relative.is_absolute() or ".." in relative.parts or "\\" in entry.name or ":" in entry.name
                        or relative in seen or not (entry.isfile() or entry.isdir())
                        or (relative == PurePosixPath(".") and not entry.isdir())):
                    raise BackupError("App archive contains an unsafe or duplicate entry.")
                seen.add(relative)
                if relative == PurePosixPath(".integration_master_key") and entry.isfile() and entry.size > 0:
                    has_local_key = True
    except (OSError, EOFError, tarfile.TarError) as exc:
        raise BackupError("App archive is unreadable.") from exc
    if not seen:
        raise BackupError("App archive is empty.")
    if require_local_key and not has_local_key:
        raise BackupError("App archive is missing the local integration master-key file.")


def restore_backup(repository: Path, destination: Path, backup_id: str, target: str, secrets: dict[str, str]) -> str | None:
    if _TARGET.fullmatch(target) is None:
        raise BackupError("Use a new project name starting with seo-restore-.")
    verify_backup(destination, backup_id)
    directory = destination / backup_id
    manifest = read_backup_manifest(destination, backup_id)
    project = manifest.get("project")
    if project == target:
        raise BackupError("Restore project must differ from the source project.")
    app_image, pg_image = manifest.get("app_image_id"), manifest.get("postgres_image_id")
    if not all(isinstance(image, str) and _IMAGE.fullmatch(image) for image in (app_image, pg_image)):
        raise BackupError("Restore requires the original local application and PostgreSQL image IDs.")
    password = secrets.get("POSTGRES_PASSWORD", "")
    master_key = secrets.get("SEO_MASTER_KEY", "")
    external_key = manifest.get("external_master_key_configured")
    if _PASSWORD.fullmatch(password) is None:
        raise BackupError("Supply an explicit restore PostgreSQL password of 24–128 safe characters.")
    if type(external_key) is not bool or external_key != bool(master_key):
        raise BackupError("The restore key configuration must match the source backup.")

    archive = directory / "app-data.tar.gz"
    _validate_archive(archive, require_local_key=not external_key)
    env = {key: value for key, value in os.environ.items() if not key.startswith("COMPOSE_")}
    env.update(SEO_RESTORE_APP_IMAGE=app_image, SEO_RESTORE_POSTGRES_IMAGE=pg_image,
               SEO_RESTORE_DB_PASSWORD=password, SEO_RESTORE_MASTER_KEY=master_key,
               COMPOSE_DISABLE_ENV_FILE="1")
    compose = ["docker", "compose", "-f", "docker-compose.restore.yml", "-p", target]

    def run(argv: list[str], phase: str, *, stdin=None) -> bytes:
        try:
            return subprocess.run(argv, cwd=repository, env=env, stdin=stdin, capture_output=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError) as exc:
            raise BackupError(f"{phase} failed. Inspect only the isolated project {target}.") from exc

    label = f"label=com.docker.compose.project={target}"
    for args in (["ps", "-aq"], ["volume", "ls", "-q"], ["network", "ls", "-q"]):
        if run(["docker", *args, "--filter", label], "Check isolated target").strip():
            raise BackupError("Restore target already contains Docker resources.")
    for resource, names in (("volume", (f"{target}_postgres-data", f"{target}_app-data")),
                            ("network", (f"{target}_restore",))):
        for name in names:
            if run(["docker", resource, "ls", "-q", "--filter", f"name=^{name}$"], "Check target resource names").strip():
                raise BackupError("Restore target resource name is already in use.")
    run(["docker", "image", "inspect", app_image, pg_image], "Verify original images")
    run([*compose, "up", "-d", "--wait", "--wait-timeout", "90", "postgres"], "Start isolated PostgreSQL")
    with (directory / "database.dump").open("rb") as stream:
        run([*compose, "exec", "-T", "postgres", "pg_restore", "--exit-on-error", "--single-transaction",
             "--no-owner", "--no-privileges", "-U", "seotoolkit", "-d", "seotoolkit"], "Restore PostgreSQL", stdin=stream)
    with archive.open("rb") as stream:
        run([*compose, "run", "--rm", "--no-deps", "-T", "--entrypoint", "python", "extract", "-c", _EXTRACT],
            "Restore app data", stdin=stream)
    run([*compose, "up", "-d", "--wait", "--wait-timeout", "120", "app"], "Start and verify isolated app")
    return project if isinstance(project, str) else None
