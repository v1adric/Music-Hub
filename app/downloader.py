"""Этап 1: тонкая обёртка над yt-dlp.

Запуск:
    python app/downloader.py "https://music.youtube.com/playlist?list=OLAK5uy_..."
"""
import argparse
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "yt-dlp.conf"
# В Docker пути задаются переменными окружения; локально остаются ./music и ./data
DEFAULT_MUSIC_DIR = Path(os.environ.get("MUSIC_DIR", ROOT / "music"))
DEFAULT_ARCHIVE = Path(os.environ.get("DATA_DIR", ROOT / "data")) / "archive.txt"


def build_command(url: str, config: Path, music_dir: Path, archive: Path) -> list[str]:
    """Собирает команду списком, а не строкой: без shell и без проблем с кавычками."""
    return [
        "yt-dlp",
        "--config-locations", str(config),
        "-P", str(music_dir),
        "--download-archive", str(archive),
        # Всё после "--" считается ссылкой, а не опцией (важно, когда ссылки приходят из веба)
        "--",
        url,
    ]


def download(
    url: str,
    config: Path = DEFAULT_CONFIG,
    music_dir: Path = DEFAULT_MUSIC_DIR,
    archive: Path = DEFAULT_ARCHIVE,
    on_line: Callable[[str], None] | None = None,
) -> int:
    """Качает ссылку и возвращает код выхода.

    Каждая строка вывода yt-dlp передаётся в on_line (если задан), иначе печатается.
    """
    if shutil.which("yt-dlp") is None:
        raise RuntimeError("yt-dlp не найден в PATH")

    music_dir.mkdir(parents=True, exist_ok=True)
    archive.parent.mkdir(parents=True, exist_ok=True)

    cmd = build_command(url, config, music_dir, archive)
    print("$", " ".join(cmd), flush=True)

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,   # ошибки идут в тот же поток, что и обычный вывод
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        if on_line:
            on_line(line.rstrip("\n"))
        else:
            print(line, end="")
    return proc.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description="Скачать музыку по ссылке через yt-dlp")
    parser.add_argument("url")
    parser.add_argument("--music-dir", type=Path, default=DEFAULT_MUSIC_DIR)
    args = parser.parse_args()
    return download(args.url, music_dir=args.music_dir)


if __name__ == "__main__":
    sys.exit(main())