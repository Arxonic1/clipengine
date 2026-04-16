# ClipEngine

A local-first **video-to-shorts pipeline**: upload a long video (or paste a YouTube URL), and ClipEngine transcribes it, uses an LLM to pick the best moments, cuts them out, reframes each clip to vertical 9:16 with a smart speaker-tracking crop, burns in word-by-word captions, and writes the results back to disk. A Next.js dashboard shows live per-stage progress.

Despite the monorepo layout, this isn't a generic ETL pipeline — it's a purpose-built clip-generation system that chains ffmpeg, MediaPipe face detection, and Venice AI models end-to-end.

## Pipeline

```
source video (upload / YouTube)
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ Next.js (apps/web) — port 3002                              │
│  • /api/upload          multipart upload to UPLOAD_DIR      │
│  • /api/import-youtube  spawns yt-dlp to fetch              │
│  • /api/projects        CRUD + status polling               │
│  • upload-server.mjs    sibling server for large files (3001)│
│  creates a row in  projects (status='pending')              │
└─────────────────┬───────────────────────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────────────────────┐
│ Python worker (worker/main.py) — polls SQLite every 2s      │
│                                                             │
│  1. downloading     copy source → work_dir                  │
│  2. extracting_audio  ffmpeg -vn → wav/mp3                  │
│  3. transcribing    Venice API (chunked if large)           │
│  4. analyzing       two-pass LLM: fast model classifies,    │
│                     stronger model ranks + titles top N     │
│  5. clipping        ffmpeg -ss/-to cuts per candidate       │
│  6. reframing       MediaPipe face landmarks → speaker-     │
│                     tracked 9:16 crop (fallback: center)    │
│  7. captioning      ASS subtitles, word-level highlight,    │
│                     5 preset styles                         │
│  8. uploading       write to OUTPUT_DIR + update `clips`    │
│                                                             │
│  Heartbeat thread pings updated_at every 30s                │
│  ProgressReporter parses log lines → projects.progress_detail│
└─────────────────────────────────────────────────────────────┘
```

Progress is surfaced by a tiny log-parsing side channel: the worker has a `ProgressReporter` logging handler that regex-matches lines like `Ranking batch 3/6` or `Uploaded clip 2/5` and writes a human-readable string into `projects.progress_detail`, which the dashboard polls.

## Project Structure

```
clipengine/
├── dev.sh                        # One-shot local orchestrator: Next.js (3002) + worker
├── data/
│   └── clipengine.db             # SQLite DB (WAL mode) — shared by worker & web
├── apps/
│   └── web/                      # Next.js 16 dashboard
│       ├── app/
│       │   ├── (auth)/           # Bypassed in local mode (see middleware.ts)
│       │   ├── (dashboard)/      # Project list, per-project view, clip previews
│       │   ├── api/
│       │   │   ├── projects/[id] # CRUD + status polling
│       │   │   ├── upload/       # Small-file multipart
│       │   │   ├── import-youtube # yt-dlp spawn
│       │   │   └── files/[...path] # Serve clips from UPLOAD_DIR
│       │   ├── auth/
│       │   ├── layout.tsx
│       │   └── page.tsx
│       ├── middleware.ts         # Local-mode: redirect / + /sign-in → /dashboard
│       ├── upload-server.mjs     # Standalone Node HTTP upload server (port 3001)
│       ├── lib/                  # DB helpers (better-sqlite3) + Supabase client
│       ├── components/           # shadcn/ui + Base UI components
│       └── package.json
├── worker/                       # Python 3 processing service
│   ├── main.py                   # Poll loop, ProgressReporter, Heartbeat, pipeline orchestrator
│   ├── config.py                 # Env-driven Config dataclass
│   ├── db.py                     # SQLite access (WAL, same DB as web)
│   ├── storage.py
│   ├── pipeline/
│   │   ├── downloader.py         # Stage 1: copy source into work_dir
│   │   ├── audio.py              # Stage 2: ffmpeg audio extraction + ffprobe meta
│   │   ├── transcriber.py        # Stage 3: Venice Whisper-style transcription
│   │   ├── analyzer.py           # Stage 4: two-pass LLM clip selection
│   │   ├── clipper.py            # Stage 5: ffmpeg cuts
│   │   ├── reframer.py           # Stage 6: MediaPipe-based 9:16 smart crop
│   │   ├── captioner.py          # Stage 7: ASS subtitle generation + burn-in
│   │   └── uploader.py           # Stage 8: move finals into OUTPUT_DIR
│   ├── models/
│   ├── utils/                    # ffmpeg/ffprobe detection helpers
│   ├── requirements.txt          # fastapi, httpx, ffmpeg-python, mediapipe, pydantic, dotenv
│   └── Dockerfile
└── supabase/
    └── migrations/
        ├── 001_initial_schema.sql  # profiles, projects, transcripts, clips, RLS
        └── 002_clip_options.sql    # clip_length, caption_style, clip crop_x override
```

## Tech Stack

| Layer              | Choice                                                     |
|--------------------|------------------------------------------------------------|
| Frontend           | Next.js 16, React 19, TypeScript                           |
| UI kit             | shadcn/ui, Base UI React, Tailwind CSS v4, Lucide          |
| Local DB (current) | SQLite via `better-sqlite3` (Node) and stdlib `sqlite3` (Py), both in WAL mode on `data/clipengine.db` |
| Remote DB (schema) | Supabase (PostgreSQL) — `supabase/migrations/` defines the equivalent schema for a hosted deployment with RLS |
| Auth (remote mode) | `@supabase/ssr` — bypassed locally by `middleware.ts`      |
| Worker             | Python 3 (stdlib, `httpx`, `ffmpeg-python`, `mediapipe`, `pydantic`, `python-dotenv`) |
| LLM / ASR          | Venice AI API (OpenAI-compatible) — `llama-3.3-70b` (fast pass), `hermes-3-llama-3.1-405b` (strong pass) |
| Media              | FFmpeg + FFprobe (must be on `PATH`)                       |
| Face detection     | MediaPipe Tasks API (`FaceLandmarker`) for mouth/lip tracking across sampled frames |
| Upload path        | Next.js `/api/upload` for small files, `upload-server.mjs` on port 3001 for large ones |
| YouTube ingest     | `yt-dlp` spawned as a child process from `/api/import-youtube` |

Note: despite the name, there is no Cloudflare Worker. "Worker" here refers to the Python background processor in `worker/`.

## Setup

### Prerequisites

- Node.js 20+
- Python 3.10+
- FFmpeg + FFprobe on `PATH`
- `yt-dlp` on `PATH` (only if using YouTube import)
- A Venice AI API key

### Install

```bash
# Web
cd apps/web && npm install && cd -

# Worker
cd worker && python3 -m venv venv && source venv/bin/activate \
  && pip install -r requirements.txt && cd -
```

### Configure

Create `apps/web/.env.local` and `worker/.env`. The worker reads its `.env` via `python-dotenv`; the web app reads `NEXT_PUBLIC_*` at build time.

### Run everything

```bash
./dev.sh          # start Next.js (3002) + worker (polling)
./dev.sh logs     # tail both logs
./dev.sh stop     # stop both
```

Dashboard: <http://localhost:3002>

## Environment Variables

### Worker (`worker/.env`)

| Var | Required | Default | Purpose |
|-----|----------|---------|---------|
| `VENICE_API_KEY`              | yes | — | Venice AI key — transcription + analysis |
| `VENICE_BASE_URL`             | no  | `https://api.venice.ai/api/v1` | Override for self-hosted gateway |
| `UPLOAD_DIR`                  | no  | `<repo>/uploads` | Where the web app drops source files |
| `OUTPUT_DIR`                  | no  | `UPLOAD_DIR` | Where final clips are written |
| `TEMP_DIR`                    | no  | `/tmp/clipengine` | Per-project working directory |
| `DATABASE_PATH`               | no  | `<repo>/data/clipengine.db` | Shared SQLite path (must match web) |
| `MAX_VIDEO_DURATION_SECONDS`  | no  | `7200` (2 h) | Hard cap on source length |
| `MAX_CLIPS_PER_PROJECT`       | no  | `15` | Upper bound on clips produced |
| `POLL_INTERVAL_SECONDS`       | no  | `2` | How often the worker checks for new jobs |
| `FFMPEG_PATH` / `FFPROBE_PATH`| no  | `ffmpeg` / `ffprobe` | Override if not on PATH |

### Web (`apps/web/.env.local`)

| Var | Required | Purpose |
|-----|----------|---------|
| `NEXT_PUBLIC_SUPABASE_URL`      | only in Supabase mode | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | only in Supabase mode | Anon key |
| `SUPABASE_SERVICE_ROLE_KEY`     | only in Supabase mode | Service-role key for server-side routes |
| `UPLOAD_DIR`                    | recommended | Must match the worker's `UPLOAD_DIR` |
| `DATABASE_PATH`                 | recommended | Must match the worker's `DATABASE_PATH` |

In local mode `middleware.ts` redirects `/`, `/sign-in`, `/sign-up` straight to `/dashboard`, so Supabase env vars aren't needed for day-to-day use.

## Database Schema

`supabase/migrations/001_initial_schema.sql` defines the canonical shape (mirrored in the local SQLite DB):

- **`profiles`** — mirrors `auth.users`, auto-populated by trigger
- **`projects`** — one row per ingested video; status enum covers every pipeline stage (`pending`, `downloading`, `extracting_audio`, `transcribing`, `analyzing`, `clipping`, `reframing`, `captioning`, `uploading`, `completed`, `failed`)
- **`transcripts`** — full text + per-segment JSONB, language, word count
- **`clips`** — one row per selected moment: rank, score, start/end, hook text, tags, AI reasoning, storage path, thumbnail, dimensions (default 1080×1920)
- RLS enabled on every user-scoped table; Storage bucket policy notes included as SQL comments

`002_clip_options.sql` adds per-project `clip_length` (`short`/`medium`/`long`/`auto`) and `caption_style` (`default`/`bold_white`/`neon`/`minimal`/`none`), plus an optional `clip.crop_x` to manually override the reframer's chosen speaker column.

## Deployment

- **Local (default)** — `./dev.sh` is the happy path. SQLite + local disk, no cloud dependencies apart from Venice for LLM calls.
- **Hosted** — the `supabase/migrations/` files and `@supabase/ssr` wiring are already in place for a Supabase-backed deployment. The web app deploys to Vercel/Node; the worker is containerizable via `worker/Dockerfile`. Both must share the database and a mounted volume for `UPLOAD_DIR`/`OUTPUT_DIR`.

## Distinctive Features

- **Two-pass LLM clip selection** — `pipeline/analyzer.py` uses a fast model (`llama-3.3-70b`) to classify which transcript chunks are "interesting", then a stronger model (`hermes-3-llama-3.1-405b`) to rank and title the survivors. Overlap deduplication and retry-with-backoff on API failures.
- **Speaker-tracking 9:16 crop** — `pipeline/reframer.py` samples frames, runs MediaPipe FaceLandmarker, tracks mouth/lip motion across frames to identify the *active* speaker, then crops the vertical frame around them. Falls back to center crop if no face is confidently detected. All crop dimensions are rounded to even numbers (FFmpeg requirement).
- **Word-by-word captions** — `pipeline/captioner.py` generates ASS subtitles with per-word color highlighting timed to transcript word offsets. 5 preset styles; graceful fallback to segment-level captions then to uncaptioned clip if ASS rendering fails.
- **Heartbeat + progress detail** — `Heartbeat` thread bumps `updated_at` every 30s so the UI doesn't flag long LLM calls as stuck; `ProgressReporter` regex-matches log lines to feed `progress_detail` strings back to the dashboard.
- **Stuck-job recovery** — on startup, `recover_stuck_jobs` re-queues anything left in an intermediate state by a previous crash.
- **Dual upload paths** — small files through Next.js; large files through `upload-server.mjs` on port 3001 (streams to disk, verifies the Supabase JWT before accepting).
- **Local-first Supabase-ready** — identical shape between SQLite (local) and PostgreSQL (hosted), so you can develop offline and later flip to a managed backend by pointing at the Supabase env vars.
