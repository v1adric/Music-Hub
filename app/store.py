"""Хранилище задач в SQLite (только стандартная библиотека).

Хранилище работает с обычными словарями, а не с классом Job: так модули
не импортируют друг друга по кругу, и store легко тестировать отдельно.
"""
import json
import os
import sqlite3
import threading
from pathlib import Path

from app.downloader import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id          TEXT PRIMARY KEY,
    url         TEXT NOT NULL,
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    returncode  INTEGER,
    log         TEXT NOT NULL DEFAULT '[]'
)
"""


def default_db_path() -> Path:
    """В Docker путь задаёт DB_PATH (именованный том), локально это ./data/jobs.db."""
    return Path(os.environ.get("DB_PATH", ROOT / "data" / "jobs.db"))


class JobStore:
    def __init__(self, path: Path | str) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # Соединение используют и воркер, и потоки FastAPI, поэтому свой замок
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.execute(SCHEMA)

    def save(self, job: dict) -> None:
        """Вставляет задачу или обновляет, если она уже есть (upsert)."""
        with self._lock, self._conn:  # `with conn` = транзакция: commit или rollback
            self._conn.execute(
                """
                INSERT INTO jobs (id, url, status, created_at, returncode, log)
                VALUES (:id, :url, :status, :created_at, :returncode, :log)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    returncode = excluded.returncode,
                    log = excluded.log
                """,
                {**job, "log": json.dumps(job["log"], ensure_ascii=False)},
            )

    def load_all(self) -> list[dict]:
        """Все задачи от старых к новым."""
        with self._lock:
            rows = self._conn.execute("SELECT * FROM jobs ORDER BY created_at, rowid").fetchall()
        return [{**dict(row), "log": json.loads(row["log"])} for row in rows]

    def prune(self, keep: int = 500) -> None:
        """Оставляет только последние `keep` завершённых задач, чтобы база не росла вечно."""
        with self._lock, self._conn:
            self._conn.execute(
                """
                DELETE FROM jobs
                WHERE status IN ('done', 'failed')
                  AND id NOT IN (
                      SELECT id FROM jobs
                      WHERE status IN ('done', 'failed')
                      ORDER BY created_at DESC, rowid DESC
                      LIMIT :keep
                  )
                """,
                {"keep": keep},
            )