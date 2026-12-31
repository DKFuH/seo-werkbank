"""Background job runner.

Jobs are asyncio tasks inside the API process with their state persisted in the ``jobs`` table. This
keeps the default installation free of Redis/Celery (which is not supported on Windows) while still
running long crawls off the request path. See ARCHITECTURE_DECISIONS.md (ADR-003).
"""
from __future__ import annotations

import asyncio
import logging
import time
import traceback
from collections.abc import Awaitable, Callable

from .config import get_settings
from .db import session_scope
from .models import Job, utcnow

log = logging.getLogger("seo.jobs")


class JobLimitError(RuntimeError):
    """The account already has the maximum number of queued or running background jobs."""


class JobContext:
    def __init__(self, job_id: int) -> None:
        self.job_id = job_id
        self._last_write = 0.0
        # Result to keep when the job is cancelled or fails (e.g. a partial AI answer marked incomplete).
        self.result_on_stop: dict | None = None

    def update(self, progress: float | None = None, message: str | None = None, force: bool = False,
               partial_output: str | None = None) -> None:
        now = time.monotonic()
        if not force and now - self._last_write < 1.0:
            return
        self._last_write = now
        with session_scope() as db:
            job = db.get(Job, self.job_id)
            if job is None:
                return
            if progress is not None:
                job.progress = round(max(0.0, min(1.0, progress)), 4)
            if message is not None:
                job.message = message[:500]
            if partial_output is not None:
                job.result = {"partial_output": partial_output}


JobFunc = Callable[[JobContext], Awaitable[dict | None]]


class JobManager:
    def __init__(self) -> None:
        self._tasks: dict[int, asyncio.Task] = {}
        self._owners: dict[int, int | None] = {}
        self._active_keys: dict[tuple[int | None, str, str], int] = {}
        self._sem: asyncio.Semaphore | None = None

    def _semaphore(self) -> asyncio.Semaphore:
        if self._sem is None:
            self._sem = asyncio.Semaphore(get_settings().max_concurrent_jobs)
        return self._sem

    def start(self, kind: str, func: JobFunc, owner_id: int | None = None, site_id: int | None = None,
              dedupe_key: str | None = None) -> int:
        """Create a job row and schedule ``func``. Must be called from the event loop thread."""
        key = (owner_id, kind, dedupe_key) if dedupe_key is not None else None
        if key is not None and (active_id := self._active_keys.get(key)) is not None and self.is_active(active_id):
            return active_id
        if owner_id is not None:
            limit = get_settings().max_jobs_per_user
            active = sum(1 for jid, owner in self._owners.items() if owner == owner_id and jid in self._tasks)
            if active >= limit:
                raise JobLimitError(f"Es laufen oder warten bereits {active} Hintergrundaufgaben (Limit {limit}). "
                                    "Warten, bis einige fertig sind, oder zuerst abbrechen.")
        with session_scope() as db:
            job = Job(kind=kind, owner_id=owner_id, site_id=site_id, status="queued", message="Wartet auf einen freien Arbeitsplatz")
            db.add(job)
            db.flush()
            job_id = job.id
        task = asyncio.get_running_loop().create_task(self._run(job_id, func), name=f"job-{job_id}")
        self._tasks[job_id] = task
        self._owners[job_id] = owner_id
        if key is not None:
            self._active_keys[key] = job_id

        def finish(done: asyncio.Task) -> None:
            self._tasks.pop(job_id, None)
            self._owners.pop(job_id, None)
            if key is not None and self._active_keys.get(key) == job_id:
                self._active_keys.pop(key, None)
            # Cancellation before the coroutine first runs bypasses its exception handler.
            if done.cancelled():
                self._set(job_id, status="cancelled", finished_at=utcnow())

        task.add_done_callback(finish)
        return job_id

    async def _run(self, job_id: int, func: JobFunc) -> None:
        ctx = JobContext(job_id)
        status, error, result = "completed", None, {}
        try:
            async with self._semaphore():
                self._set(job_id, status="running", message="Startet")
                result = await func(ctx) or {}
        except asyncio.CancelledError:
            status, result = "cancelled", ctx.result_on_stop or {}
        except Exception as exc:  # noqa: BLE001 - job failures are recorded, never crash the server
            status, error, result = "failed", f"{type(exc).__name__}: {exc}", ctx.result_on_stop or {}
            log.error("job %s failed: %s\n%s", job_id, error, traceback.format_exc())
        fields = {"status": status, "error": error, "result": result, "finished_at": utcnow()}
        if status == "completed":
            fields["progress"] = 1.0
        self._set(job_id, **fields)

    @staticmethod
    def _set(job_id: int, **fields) -> None:
        with session_scope() as db:
            job = db.get(Job, job_id)
            if job:
                for k, v in fields.items():
                    setattr(job, k, v)

    def cancel(self, job_id: int) -> bool:
        task = self._tasks.get(job_id)
        if task and not task.done():
            task.cancel()
            return True
        return False

    def is_active(self, job_id: int) -> bool:
        t = self._tasks.get(job_id)
        return bool(t and not t.done())

    async def shutdown(self) -> None:
        for t in list(self._tasks.values()):
            t.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)


jobs = JobManager()


def mark_interrupted_jobs() -> None:
    """On startup, anything still marked queued/running belonged to a previous process."""
    import tempfile
    from pathlib import Path

    from .models import Crawl, CroRun, LogImport, UrlPortfolioRun  # local import to avoid a cycle

    interrupted_imports: set[int] = set()
    with session_scope() as db:
        for job in db.query(Job).filter(Job.status.in_(("queued", "running"))):
            job.status, job.error, job.finished_at = "failed", "Durch Serverneustart unterbrochen", utcnow()
            if job.kind == "ai":
                partial = (job.result or {}).get("partial_output")
                # Keep what the provider had already streamed, clearly marked as incomplete.
                job.result = {"partial_output": partial, "incomplete": True, "stop_reason": "interrupted"} if partial else {}
        for crawl in db.query(Crawl).filter(Crawl.status.in_(("queued", "running"))):
            crawl.status, crawl.error, crawl.finished_at = "failed", "Durch Serverneustart unterbrochen", utcnow()
        for run in db.query(UrlPortfolioRun).filter(UrlPortfolioRun.status.in_(("queued", "running"))):
            run.status, run.error, run.finished_at = "failed", "Durch Serverneustart unterbrochen", utcnow()
        for cro_run in db.query(CroRun).filter(CroRun.status.in_(("queued", "running"))):
            cro_run.status, cro_run.error, cro_run.finished_at = "failed", "Durch Serverneustart unterbrochen", utcnow()
        for record in db.query(LogImport).filter(LogImport.state == "processing"):
            interrupted_imports.add(record.id)
            record.state = "failed"  # failed imports can be deleted or uploaded again
    # Only remove files linked to imports this startup marked interrupted;
    # never remove arbitrary temporary uploads from other jobs.
    temp_dir = Path(tempfile.gettempdir())
    for import_id in interrupted_imports:
        for path in temp_dir.glob(f"seo-log-import-{import_id}-*.tmp"):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                log.warning("Could not remove interrupted log temp file: %s", path.name)
