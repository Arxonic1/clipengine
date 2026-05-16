"""SQLite database layer for the worker process.

Uses the same database file as the Next.js frontend.
"""

import json
import logging
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import config

logger = logging.getLogger(__name__)

_conn: sqlite3.Connection | None = None


def _get_conn() -> sqlite3.Connection:
    """Get or create a SQLite connection."""
    global _conn
    if _conn is None:
        db_path = Path(config.DATABASE_PATH)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(db_path), timeout=30)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA journal_mode = WAL")
        _conn.execute("PRAGMA foreign_keys = ON")
    return _conn


def _row_to_dict(row: sqlite3.Row | None) -> dict | None:
    """Convert a sqlite3.Row to a dict."""
    if row is None:
        return None
    return dict(row)


def pick_next_job() -> dict | None:
    """Pick the oldest pending project that has started_at set (upload confirmed)."""
    conn = _get_conn()
    row = conn.execute(
        "SELECT * FROM projects WHERE status = 'pending' AND started_at IS NOT NULL ORDER BY created_at ASC LIMIT 1"
    ).fetchone()
    return _row_to_dict(row)


def update_project_status(project_id: str, status: str, **extra_fields) -> None:
    """Update project status and any additional fields."""
    conn = _get_conn()
    fields = {"status": status, **extra_fields}
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values())
    conn.execute(
        f"UPDATE projects SET {set_clause}, updated_at = datetime('now') WHERE id = ?",
        [*values, project_id],
    )
    conn.commit()


def update_project_heartbeat(project_id: str) -> None:
    """Touch updated_at without changing status — keeps the frontend from showing stall warnings."""
    conn = _get_conn()
    conn.execute(
        "UPDATE projects SET updated_at = datetime('now') WHERE id = ?",
        [project_id],
    )
    conn.commit()


def fail_project(project_id: str, error_message: str) -> None:
    """Mark a project as failed with an error message."""
    update_project_status(
        project_id, "failed", error_message=error_message[:2000]
    )


def get_transcript(project_id: str) -> dict | None:
    """Return a previously-saved transcript in the shape transcribe_audio
    produces (so a re-run can skip the paid transcription step), or None."""
    conn = _get_conn()
    row = conn.execute(
        "SELECT full_text, segments, language, duration_seconds, word_count "
        "FROM transcripts WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
        [project_id],
    ).fetchone()
    if row is None:
        return None
    return {
        "full_text": row["full_text"],
        "segments": json.loads(row["segments"]),
        "language": row["language"],
        "duration_seconds": row["duration_seconds"],
        "word_count": row["word_count"],
    }


def save_transcript(project_id: str, transcript_data: dict) -> str:
    """Insert transcript record and return its ID."""
    conn = _get_conn()
    transcript_id = str(uuid.uuid4())
    segments_json = json.dumps(transcript_data.get("segments", []))
    conn.execute(
        "INSERT INTO transcripts (id, project_id, full_text, segments, language, duration_seconds, word_count) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            transcript_id,
            project_id,
            transcript_data.get("full_text", ""),
            segments_json,
            transcript_data.get("language"),
            transcript_data.get("duration_seconds"),
            transcript_data.get("word_count"),
        ],
    )
    conn.commit()
    return transcript_id


def save_clips(project_id: str, clips: list[dict]) -> list[dict]:
    """Insert clip records and return them with IDs."""
    conn = _get_conn()
    results = []
    for clip in clips:
        clip_id = str(uuid.uuid4())
        tags_json = json.dumps(clip.get("tags", []))
        conn.execute(
            """INSERT INTO clips (id, project_id, title, rank, score, start_time, end_time, duration,
               transcript_text, hook_text, tags, ai_reasoning, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')""",
            [
                clip_id,
                project_id,
                clip.get("title", "Untitled"),
                clip.get("rank", 0),
                clip.get("score", 0),
                clip.get("start_time", 0),
                clip.get("end_time", 0),
                clip.get("duration", clip.get("end_time", 0) - clip.get("start_time", 0)),
                clip.get("transcript_text", ""),
                clip.get("hook_text"),
                tags_json,
                clip.get("reasoning") or clip.get("ai_reasoning"),
            ],
        )
        results.append({"id": clip_id, "project_id": project_id, **clip})
    conn.commit()
    return results


def update_clip(clip_id: str, **fields) -> None:
    """Update a clip record."""
    conn = _get_conn()
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values())
    conn.execute(
        f"UPDATE clips SET {set_clause} WHERE id = ?",
        [*values, clip_id],
    )
    conn.commit()


def recover_stuck_jobs(timeout_minutes: int = 10) -> int:
    """Reset jobs stuck in non-terminal states for too long.

    Called on worker startup to recover from crashes.
    Returns number of jobs reset.
    """
    conn = _get_conn()
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=timeout_minutes)).isoformat()

    terminal_statuses = ("completed", "failed", "pending")

    rows = conn.execute(
        "SELECT id, status FROM projects WHERE updated_at < ?", [cutoff]
    ).fetchall()

    count = 0
    for row in rows:
        if row["status"] not in terminal_statuses:
            conn.execute(
                "UPDATE projects SET status = 'pending', error_message = 'Recovered after worker restart', updated_at = datetime('now') WHERE id = ?",
                [row["id"]],
            )
            count += 1

    if count:
        conn.commit()
    return count
