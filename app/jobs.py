"""Очередь задач: один фоновый воркер качает ссылки по одной.

Состояние хранится в памяти (быстро) и дублируется в SQLite (переживает перезапуск).
"""
import queue
import sqlite3
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app import metrics
from app.downloader import download
from app.store import JobStore

LOG_LIMIT = 500  # храним только последние N строк, чтобы память не росла бесконечно


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    id: str
    url: str
    status: str = "queued"  # queued -> running -> done | failed
    created_at: str = field(default_factory=_now)
    returncode: int | None = None
    log: deque[str] = field(default_factory=lambda: deque(maxlen=LOG_LIMIT))

    def to_dict(self, tail: int | None = None) -> dict:
        lines = list(self.log)
        if tail is not None:
            lines = lines[-tail:]
        return {
            "id": self.id,
            "url": self.url,
            "status": self.status,
            "created_at": self.created_at,
            "returncode": self.returncode,
            "log": lines,
        }

    @classmethod
    def from_dict(cls, row: dict) -> "Job":
        job = cls(
            id=row["id"],
            url=row["url"],
            status=row["status"],
            created_at=row["created_at"],
            returncode=row["returncode"],
        )
        job.log.extend(row["log"])
        return job


class JobManager:
    def __init__(self, store: JobStore) -> None:
        self._store = store
        self._jobs: dict[str, Job] = {}
        self._queue: queue.Queue[str] = queue.Queue()
        self._lock = threading.Lock()
        self._restore()
        # daemon=True: поток не мешает процессу завершиться
        threading.Thread(target=self._worker, daemon=True, name="download-worker").start()

    def _restore(self) -> None:
        """После перезапуска: прерванные задачи помечаем failed, ожидавшие ставим в очередь."""
        self._store.prune()
        for row in self._store.load_all():
            job = Job.from_dict(row)
            if job.status == "running":
                job.status = "failed"
                job.log.append("Прервано перезапуском сервиса")
                self._persist(job)
            self._jobs[job.id] = job
            if job.status == "queued":
                self._queue.put(job.id)

    def _persist(self, job: Job) -> None:
        try:
            self._store.save(job.to_dict())
        except sqlite3.Error as exc:  # сбой базы не должен убивать воркер
            print(f"[store] не удалось сохранить задачу {job.id}: {exc}", flush=True)

    def submit(self, url: str) -> Job:
        job = Job(id=uuid.uuid4().hex[:8], url=url)
        with self._lock:
            self._jobs[job.id] = job
        self._persist(job)
        self._queue.put(job.id)
        metrics.JOBS_SUBMITTED.inc()
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def count(self, status: str) -> int:
        """Сколько задач сейчас в этом статусе (для метрик)."""
        with self._lock:
            return sum(1 for job in self._jobs.values() if job.status == status)

    def list(self) -> list[Job]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)

    def _worker(self) -> None:
        while True:
            job_id = self._queue.get()  # блокируется, пока очередь пуста
            job = self._jobs[job_id]
            job.status = "running"
            self._persist(job)
            started = time.monotonic()
            status = "failed"
            try:
                job.returncode = download(job.url, on_line=job.log.append)
                status = "done" if job.returncode == 0 else "failed"
            except Exception as exc:  # воркер не должен умирать из-за одной плохой задачи
                job.log.append(f"ERROR: {exc}")
            finally:
                # Метрики пишем до смены статуса: кто увидел "done", увидит и счётчик
                metrics.JOB_DURATION.labels(status=status).observe(time.monotonic() - started)
                metrics.JOBS_FINISHED.labels(status=status).inc()
                job.status = status
                self._persist(job)
                self._queue.task_done()