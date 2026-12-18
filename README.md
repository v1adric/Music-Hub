# 🎵 Music Hub
 
A personal service for growing a music library: paste a YouTube / YouTube Music link in the browser (even from your phone) and get a FLAC file with tags and square cover art, which shows up in the [Navidrome](https://www.navidrome.org/) player right away.
 
This is a learning project. The goal was to understand how `yt-dlp`, Docker, job queues and private access to a home server fit together.
 
## How it works
 
```mermaid
flowchart LR
    B["Browser / phone"] -->|"HTTPS inside the tailnet"| TS["Tailscale Serve"]
    TS --> H["hub :8000<br/>FastAPI + yt-dlp + ffmpeg + Deno"]
    TS --> N["Navidrome :4533"]
    H -->|"writes FLAC"| V[("./music")]
    V -->|"reads, :ro"| N
```
 
1. The web page sends the link to `POST /download`.
2. The job goes into a queue, and a background worker runs `yt-dlp` with the config from `config/yt-dlp.conf`.
3. `yt-dlp` downloads the best audio stream, `ffmpeg` converts it to FLAC, crops the cover and writes the tags.
4. The file lands in the shared `music/` folder, Navidrome rescans it on a schedule and shows the new track.
 
## Features
 
- Download tracks, albums and playlists from YouTube and YouTube Music as FLAC
- Title cleanup: strips `(Official Video)` and similar, and the `- Topic` suffix from artist names
- Tags, track numbers, `album_artist` (so Navidrome doesn't split albums because of featured artists) and square cover art
- Job queue with `queued → running → done / failed` statuses and a log tail
- Job history is stored in SQLite and survives restarts: interrupted jobs are marked `failed`, waiting ones keep running
- Download archive: submitting the same link again downloads nothing twice
- Build-free web page that works from a phone
- The whole stack starts with one command
 
## Stack
 
| Part | What is used |
|---|---|
| Downloading | yt-dlp, ffmpeg, Deno (JS runtime for YouTube challenges) |
| Backend | Python 3.12, FastAPI, Uvicorn, SQLite |
| Frontend | HTML + a little JS (no frameworks) |
| Player | Navidrome (Subsonic API) |
| Infrastructure | Docker, Docker Compose, Tailscale Serve |
| CI/CD | GitHub Actions, GHCR, Dependabot, ruff, pytest |
 
## Repository layout
 
```
music-hub/
├── .github/
│   ├── workflows/ci.yml    # CI/CD pipeline
│   └── dependabot.yml
├── app/
│   ├── static/
│   │   ├── index.html      # web page
│   │   └── app.js          # page logic
│   ├── downloader.py       # yt-dlp wrapper
│   ├── jobs.py             # queue and worker
│   ├── store.py            # job storage in SQLite
│   └── main.py             # FastAPI: API and static files
├── config/
│   └── yt-dlp.conf         # yt-dlp settings (tags, file names, cover art)
├── tests/                  # pytest
├── .env.example            # template for local settings
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml          # ruff and pytest settings
├── requirements.txt
├── requirements-dev.txt
└── README.md
```
 
## Quick start
 
Requires Docker (Docker Desktop on Windows / macOS, or Docker Engine on Linux).
 
```bash
git clone <repository-url>
cd music-hub
docker compose up --build -d
```
 
| Service | Address |
|---|---|
| Music Hub | http://127.0.0.1:8000/ |
| API docs (Swagger) | http://127.0.0.1:8000/docs |
| Navidrome | http://127.0.0.1:4533/ |
 
On the first visit to Navidrome, create an admin account. Then paste a link into Music Hub, and the track appears in the library within a minute.
 
Useful commands:
 
```bash
docker compose logs -f hub       # download logs
docker compose down              # stop everything
```
 
### Running locally without Docker
 
Requires Python 3.10+, plus `yt-dlp`, `ffmpeg` and `deno` in `PATH`.
 
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
 
Music is saved to `./music`, the download archive to `./data/archive.txt`.
 
## Configuration
 
Paths are set through environment variables (already set in Docker):
 
| Variable | Default | Purpose |
|---|---|---|
| `MUSIC_DIR` | `./music` | where downloaded files are saved |
| `DATA_DIR` | `./data` | where `archive.txt` lives |
| `DB_PATH` | `./data/jobs.db` | SQLite file with the job history |
| `HUB_IMAGE` | `ghcr.io/CHANGE-ME/music-hub:latest` | image name used by `docker-compose.yml` (set in `.env`) |
 
yt-dlp behavior (format, file names, tags, cover art, pauses between downloads) is configured in `config/yt-dlp.conf`. The config is copied into the image, so after editing it:
 
```bash
docker compose up --build -d
```
 
### Where the data lives
 
| What | Where | Why |
|---|---|---|
| Music | `./music` (host folder) | needed by Hub, Navidrome and you |
| Download archive | `./data/archive.txt` | a plain text file, easy to inspect and edit |
| Job history | named volume `hub-state` (`/state/jobs.db`) | SQLite needs reliable file locking, which can be flaky on Windows bind mounts |
 
## API
 
| Method | Path | Description |
|---|---|---|
| `POST` | `/download` | queue a link, body `{"url": "..."}`, responds `202` |
| `GET` | `/jobs` | list of jobs with the last log lines |
| `GET` | `/jobs/{id}` | a single job with its full log |
| `GET` | `/health` | liveness check (used by `HEALTHCHECK`) |
 
## Security
 
- **Ports are bound to `127.0.0.1`.** The web UI has no authentication, so it is not exposed to the network.
- **Link validation.** Only YouTube hosts are accepted; the `yt-dlp` command is built as a list (no shell), and `--` before the link stops it from being interpreted as an option.
- **The page renders data via `textContent`**, not `innerHTML`: titles and logs come from outside, and inserting them as HTML would open the door to XSS.
- **The container runs as a non-root user.** Navidrome gets the music folder read-only (`:ro`).
 
## Access from a phone (Tailscale)
 
No ports are forwarded on the router: devices join a private Tailscale network, and local ports are published inside it with `tailscale serve`.
 
```bash
tailscale serve --bg --https=443 http://127.0.0.1:4533    # Navidrome
tailscale serve --bg --https=8443 http://127.0.0.1:8000   # Music Hub
tailscale serve status
```
 
Addresses like `https://<pc-name>.<tailnet>.ts.net` open only from devices in your tailnet. For listening on Android, any Subsonic client works (for example Symfonium or Tempo).

## Monitoring

The hub exposes Prometheus metrics at `/metrics`. Prometheus scrapes them every 15 seconds and keeps 30 days of history; Grafana comes with a provisioned **Music Hub** dashboard (folder *Music Hub*).

| Metric | Type | Meaning |
|---|---|---|
| `musichub_jobs_submitted_total` | counter | jobs accepted into the queue |
| `musichub_jobs_finished_total{status}` | counter | finished jobs, `done` or `failed` |
| `musichub_job_duration_seconds{status}` | histogram | how long downloads take |
| `musichub_jobs_active{state}` | gauge | jobs currently `queued` or `running` |
| `musichub_urls_rejected_total` | counter | links rejected by validation |
| `musichub_http_requests_total{method,path,status}` | counter | HTTP requests (path is the route template) |
| `musichub_http_request_duration_seconds{method,path}` | histogram | HTTP latency |

Example queries to try in Prometheus (`http://127.0.0.1:9090/`):

```promql
sum by (status) (increase(musichub_jobs_finished_total[1h]))
histogram_quantile(0.95, sum by (le) (rate(musichub_job_duration_seconds_bucket[1h])))
```

Notes: the Grafana admin password is only applied the first time Grafana creates its database; to change it later, use Grafana's UI or `grafana cli admin reset-admin-password`. `/metrics` is reachable on the hub port, so keep that port private (it is bound to `127.0.0.1` and published only inside the tailnet).

## CI/CD
 
The pipeline is defined in `.github/workflows/ci.yml` (GitHub Actions):
 
| Job | When | What it does |
|---|---|---|
| `test` | push to `main`, pull request, weekly | `ruff check`, then `pytest` |
| `docker` | after `test` | builds the image; in a pull request it only verifies the build, on push and on schedule it publishes to GHCR (`latest` and a commit-SHA tag) |
 
The image is rebuilt automatically once a week: the `YTDLP_REFRESH` build argument invalidates only the `yt-dlp` layer cache, so a fresh image always contains a current downloader. Dependabot tracks dependencies (Actions, pip, Docker).
 
The same checks locally:
 
```bash
pip install -r requirements-dev.txt
ruff check .
pytest -q
```
 
## Deploying from GHCR
 
CI publishes the image to GitHub Container Registry, and `docker-compose.yml` pulls it from there:
 
```bash
cp .env.example .env              # set your image: HUB_IMAGE=ghcr.io/<login>/music-hub:latest
docker login ghcr.io              # needed if the package is private (token with read:packages)
docker compose pull hub
docker compose up -d
```
 
Update: `docker compose pull hub && docker compose up -d`. Roll back: set the previous commit's tag in `.env` (`...:sha-abc1234`). For development you can build the image locally instead: `docker compose up --build`.
 
## Maintenance
 
YouTube changes regularly, so `yt-dlp` needs frequent updates. In Docker that means rebuilding the image without cache:
 
```bash
docker compose build --no-cache hub
docker compose up -d
```
 
## Troubleshooting
 
| Symptom | What to check |
|---|---|
| Download fails or no formats found | rebuild the image (see "Maintenance"); `docker compose logs hub` |
| Track doesn't appear in Navidrome | wait a minute or press Scan in its UI; `docker compose logs navidrome` |
| Page loads but the button does nothing | DevTools (`F12`), Console and Network tabs; hard refresh with `Ctrl+F5` |
| No access from the phone | Tailscale is on on both devices, `tailscale serve status` shows the addresses, the PC is not asleep |
 
## Limitations and plans
 
- No authentication in the web UI → add a login before exposing it more widely
- Updating the running stack is manual (`docker compose pull && up -d`) → could be automated
- Ideas: a Telegram bot instead of the web page, Prometheus metrics
 
## Legal notice
 
This project is intended for personal use. Download only what you have the right to save, and follow the terms of the services you use and the laws of your country.
 