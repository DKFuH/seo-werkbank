"""Capture a stopped app volume and its running PostgreSQL database."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from backup_integrity import BackupError, verify_backup

_CONTAINER = re.compile(r"[a-f0-9]{12,64}")
_IMAGE = re.compile(r"sha256:[a-f0-9]{64}")
_VOLUME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*")
_DUMP = 'exec pg_dump --format=custom -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
_DB_SIZE = ('exec psql -X -A -t -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" '
            "-c 'SELECT pg_database_size(current_database())'")
_CHECK_KEY = 'test -f "$1" && test -s "$1" && test ! -L "$1"'


def _environment(container: dict) -> dict[str, str]:
    return dict(item.split("=", 1) for item in container["Config"]["Env"] if "=" in item)


def _lifecycle(container: dict) -> tuple:
    state = container["State"]
    return container["Id"], container["RestartCount"], state["Status"], state["StartedAt"], state["FinishedAt"]


def capture_backup(repository: Path, destination: Path, compose_argv: list[str], env: dict[str, str]) -> str:
    destination = destination.resolve(strict=True)
    if not destination.is_dir() or destination.is_relative_to(repository.resolve()):
        raise BackupError("Choose an existing backup directory outside the repository.")

    def run(argv: list[str], phase: str, *, stdout=subprocess.PIPE, stdin=None) -> bytes:
        try:
            result = subprocess.run(argv, cwd=repository, env=env, stdout=stdout, stdin=stdin,
                                    stderr=subprocess.PIPE, check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise BackupError(f"{phase} failed. Check Docker and the selected Compose project.") from exc
        return result.stdout or b""

    def inspect_service(service: str) -> dict:
        ids = run([*compose_argv, "ps", "-a", "-q", service], f"Find {service}").decode().split()
        if len(ids) != 1 or _CONTAINER.fullmatch(ids[0]) is None:
            raise BackupError(f"Expected one existing {service} container in the selected Compose project.")
        return json.loads(run(["docker", "inspect", "--type", "container", ids[0]], f"Inspect {service}"))[0]

    def capture_file(path: Path, argv: list[str], phase: str) -> None:
        with path.open("xb") as stream:
            run(argv, phase, stdout=stream)
            stream.flush()
            os.fsync(stream.fileno())

    try:
        app = inspect_service("app")
        db = inspect_service("postgres")
        if app["State"]["Status"] != "exited" or db["State"]["Status"] != "running":
            raise BackupError("Stop the app cleanly first and keep PostgreSQL running. Backup does not stop or start services.")
        project = app["Config"]["Labels"]["com.docker.compose.project"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project) or db["Config"]["Labels"]["com.docker.compose.project"] != project:
            raise BackupError("App and PostgreSQL must belong to the same Compose project.")
        app_env, db_env = _environment(app), _environment(db)
        dsn = urlsplit(app_env["SEO_DATABASE_URL"])
        if (app_env.get("SEO_DATA_DIR") != "/data" or dsn.scheme not in {"postgresql", "postgresql+psycopg"}
                or dsn.hostname != "postgres" or dsn.port not in (None, 5432) or dsn.query
                or unquote(dsn.username or "") != db_env["POSTGRES_USER"]
                or unquote(dsn.path) != "/" + db_env["POSTGRES_DB"]):
            raise BackupError("App must use the selected Compose PostgreSQL database and /data.")
        mounts = [mount for mount in app["Mounts"] if mount["Destination"] == "/data"]
        if len(mounts) != 1 or mounts[0]["Type"] != "volume" or _VOLUME.fullmatch(mounts[0]["Name"]) is None:
            raise BackupError("App /data must be an existing named Docker volume.")
        if any(mount["Destination"].startswith("/data/") for mount in app["Mounts"]):
            raise BackupError("Nested mounts under /data require separate backup handling.")
        if any(_IMAGE.fullmatch(container["Image"]) is None for container in (app, db)):
            raise BackupError("Expected immutable local image IDs.")
        volume = mounts[0]["Name"]
        run(["docker", "volume", "inspect", volume], "Check existing app volume", stdout=subprocess.DEVNULL)
        helper = ["docker", "run", "--rm", "--pull", "never", "--network", "none", "--read-only",
                  "--log-driver", "none", "--security-opt", "no-new-privileges:true",
                  "--mount", f"type=volume,source={volume},target=/data,readonly"]
        external_key = bool(app_env.get("SEO_MASTER_KEY", "").strip())
        if not external_key:
            run([*helper, "--entrypoint", "sh", db["Image"], "-c", _CHECK_KEY, "backup",
                 "/data/.integration_master_key"], "Check local integration master-key file")
        pg = [*compose_argv, "exec", "-T", "postgres"]
        db_size = int(run([*pg, "sh", "-c", _DB_SIZE], "Measure PostgreSQL database"))
        app_size = int(run([*helper, "--entrypoint", "du", db["Image"], "-sk", "/data"], "Measure app volume").split()[0]) * 1024
        if shutil.disk_usage(destination).free < (db_size + app_size) * 11 // 10 + 16 * 1024**2:
            raise BackupError("Not enough free space for the estimated backup size.")
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, BackupError):
            raise
        raise BackupError("Unsupported or incomplete Docker container metadata.") from exc

    backup_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}"
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=destination) as staging:
        directory = Path(staging) / backup_id
        directory.mkdir(mode=0o700)
        dump = directory / "database.dump"
        capture_file(dump, [*pg, "sh", "-c", _DUMP], "Create PostgreSQL dump")
        with dump.open("rb") as stream:
            run([*pg, "pg_restore", "--list"], "Check PostgreSQL dump catalog", stdin=stream, stdout=subprocess.DEVNULL)
        archive = directory / "app-data.tar.gz"
        capture_file(archive, [*helper, "--entrypoint", "tar", db["Image"], "-C", "/data", "-czf", "-", "."],
                     "Archive app volume")

        latest_app = inspect_service("app")
        latest_db = inspect_service("postgres")
        # A recreation or restart invalidates the operator's maintenance window.
        for original, latest in ((app, latest_app), (db, latest_db)):
            if _lifecycle(latest) != _lifecycle(original):
                raise BackupError("Container state changed during capture. Backup was not published.")

        artifacts = {}
        for path in (dump, archive):
            with path.open("rb") as stream:
                artifacts[path.name] = {"size_bytes": path.stat().st_size, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}
        manifest = {"schema_version": 1, "backup_id": backup_id, "project": project,
                    "app_image_id": app["Image"], "postgres_image_id": db["Image"],
                    "contains_sensitive_app_data": True,
                    "external_master_key_configured": external_key, "artifacts": artifacts}
        with (directory / "manifest.json").open("x", encoding="utf-8") as stream:
            json.dump(manifest, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        verify_backup(Path(staging), backup_id)
        directory.rename(destination / backup_id)
    return backup_id
