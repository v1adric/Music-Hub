"""Очередь задач: один фоновый воркер качает ссылки по одной."""
import queue
import threading
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.downloader import download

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


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._queue: queue.Queue[str] = queue.Queue()
        self._lock = threading.Lock()
        # daemon=True: поток не мешает процессу завершиться
        threading.Thread(target=self._worker, daemon=True, name="download-worker").start()

    def submit(self, url: str) -> Job:
        job = Job(id=uuid.uuid4().hex[:8], url=url)
        with self._lock:
            self._jobs[job.id] = job
        self._queue.put(job.id)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)

    def _worker(self) -> None:
        while True:
            job_id = self._queue.get()  # блокируется, пока очередь пуста
            job = self._jobs[job_id]
            job.status = "running"
            try:
                job.returncode = download(job.url, on_line=job.log.append)
                job.status = "done" if job.returncode == 0 else "failed"
            except Exception as exc:  # воркер не должен умирать из-за одной плохой задачи
                job.log.append(f"ERROR: {exc}")
                job.status = "failed"
            finally:
                self._queue.task_done()