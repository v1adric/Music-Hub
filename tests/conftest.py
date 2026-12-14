"""Выполняется до тестов: направляет базу в временную папку, а не в ./data."""
import os
import tempfile
from pathlib import Path

os.environ.setdefault("DB_PATH", str(Path(tempfile.mkdtemp()) / "jobs.db"))