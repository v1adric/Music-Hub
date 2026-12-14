# 🎵 Music Hub

A personal service for expanding your music library: paste a YouTube / YouTube Music link into the web browser (even from your phone), and get a tagged FLAC file with square album art that appears directly in your [Navidrome](https://www.navidrome.org/) player.

This is a learning project. The goal was to understand how `yt-dlp`, Docker, task queues, and private access to a home server fit together.

## How it works

```mermaid
flowchart LR
    B["Browser / phone"] -->|"HTTPS inside tailnet"| TS["Tailscale Serve"]
    TS --> H["hub :8000<br/>FastAPI + yt-dlp + ffmpeg + Deno"]
    TS --> N["Navidrome :4533"]
    H -->|"writes FLAC"| V[("./music")]
    V -->|"read-only, :ro"| N
```

1. The page submits a link to `POST /download`.
2. The task is added to a queue, and a background worker runs `yt-dlp` with the configuration from `config/yt-dlp.conf`.
3. `yt-dlp` downloads the best available audio stream; `ffmpeg` converts it to FLAC, crops the cover art to a square, and writes the tags.
4. The file is placed in the shared `music/` directory. Navidrome scans it on a schedule and displays the new track.

## Features

- Download tracks, albums, and playlists from YouTube and YouTube Music as FLAC
- Clean up titles by removing `(Official Video)` and similar text, as well as the `- Topic` suffix from artist names
- Tags, track numbers, `album_artist` (so Navidrome does not split albums because of featured artists), and square cover art
- Task queue with `queued → running → done / failed` statuses and a log tail
- Download archive: submitting the same link again does not download it a second time
- Web page that requires no build step and works on phones
- Start the entire stack with a single command

## Tech stack

| Component | Technologies |
|---|---|
| Downloading | yt-dlp, ffmpeg, Deno (JavaScript runtime used for YouTube checks) |
| Backend | Python 3.12, FastAPI, Uvicorn |
| Frontend | HTML + a little JavaScript (no frameworks) |
| Player | Navidrome (Subsonic API) |
| Infrastructure | Docker, Docker Compose, Tailscale Serve |

## Repository structure

```text
music-hub/
├── app/
│   ├── static/
│   │   ├── index.html      # page
│   │   └── app.js          # page logic
│   ├── downloader.py       # yt-dlp wrapper
│   ├── jobs.py             # queue and worker
│   └── main.py             # FastAPI: API and static file serving
├── config/
│   └── yt-dlp.conf         # yt-dlp settings (tags, filenames, cover art)
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## Quick start

Docker is required (Docker Desktop on Windows / macOS or Docker Engine on Linux).

```bash
git clone <repository-url>
cd music-hub
docker compose up --build -d
```

| Service | URL |
|---|---|
| Music Hub | http://127.0.0.1:8000/ |
| API documentation (Swagger) | http://127.0.0.1:8000/docs |
| Navidrome | http://127.0.0.1:4533/ |

When you first open Navidrome, create an administrator account. Then paste a link into Music Hub: the track should appear in your library within a minute.

Useful commands:

```bash
docker compose logs -f hub       # download logs
docker compose down              # stop the services
```

### Run locally without Docker

You need Python 3.9+, `yt-dlp`, `ffmpeg`, and `deno` available in your `PATH`.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Music is saved to `./music`, and the download archive is stored in `./data/archive.txt`.

## Configuration

Paths are configured through environment variables (these are already set in Docker):

| Variable | Default value | Purpose |
|---|---|---|
| `MUSIC_DIR` | `./music` | Where files are saved |
| `DATA_DIR` | `./data` | Where `archive.txt` is stored |

The behavior of yt-dlp (format, filenames, tags, cover art, and delays between downloads) is configured in `config/yt-dlp.conf`. The configuration is copied into the image, so after making changes, run:

```bash
docker compose up --build -d
```

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/download` | Add a link to the queue; request body: `{"url": "..."}`; response: `202` |
| `GET` | `/jobs` | List tasks with the latest log lines |
| `GET` | `/jobs/{id}` | Get a single task with its full log |
| `GET` | `/health` | Health check (used by `HEALTHCHECK`) |

## Security

- **Ports are bound to `127.0.0.1`.** The web interface has no authentication, so it is not exposed publicly.
- **URL validation.** Only YouTube hosts are accepted. The `yt-dlp` command is built as an argument list (without a shell), and `--` before the URL prevents it from being interpreted as an option.
- **Page output uses `textContent`,** not `innerHTML`: titles and logs come from external sources, and inserting them as HTML could create an XSS vulnerability.
- **The container does not run as root.** Navidrome receives read-only access to the music directory (`:ro`).

## Phone access (Tailscale)

No ports are forwarded on the router. Devices are connected through a private Tailscale network, and local ports are exposed within that network using the `tailscale serve` command.

```bash
tailscale serve --bg --https=443 http://127.0.0.1:4533    # Navidrome
tailscale serve --bg --https=8443 http://127.0.0.1:8000   # Music Hub
tailscale serve status
```

Addresses in the form `https://<pc-name>.<tailnet>.ts.net` can be opened only from devices on your tailnet. For listening on Android, any Subsonic client will work (for example, Symfonium or Tempo).

## Maintenance

YouTube changes regularly, so `yt-dlp` needs to be updated from time to time. With Docker, rebuild the image without using the cache:

```bash
docker compose build --no-cache hub
docker compose up -d
```

## Troubleshooting

| Symptom | What to check |
|---|---|
| Download fails or no formats are available | Rebuild the image (see “Maintenance”); run `docker compose logs hub` |
| Track does not appear in Navidrome | Wait a minute or click Scan in the interface; run `docker compose logs navidrome` |
| The page opens, but the button does not work | Check the Console and Network tabs in DevTools (`F12`); clear the cache with `Ctrl+F5` |
| No access from the phone | Make sure Tailscale is enabled on both devices, `tailscale serve status` shows the addresses, and the PC is not asleep |

## Limitations and future plans

- Tasks are stored in memory and disappear when the service restarts → move them to SQLite
- The web interface has no authentication → add login before expanding access
- Images are built and published manually → use GitHub Actions for linting, building, and pushing to GHCR
- `yt-dlp` is updated manually → automate scheduled rebuilds
- Ideas: a Telegram bot instead of the web page, Prometheus metrics

## Legal notice

This project is intended for personal use. Download only content you have the right to save, and comply with the services’ terms and the laws of your country.
