"""Supabase client for the worker process.

Uses the service_role key which bypasses RLS — this is intentional.
The worker needs to read/write all projects regardless of user.

Uses httpx directly to avoid Python supabase client's key format restrictions.
"""

import logging
from datetime import datetime, timedelta, timezone
import httpx
from config import config

logger = logging.getLogger(__name__)

_headers: dict | None = None


def _get_headers() -> dict:
    """Build auth headers for Supabase REST API."""
    global _headers
    if _headers is None:
        _headers = {
            "apikey": config.SUPABASE_SERVICE_ROLE_KEY,
            "Authorization": f"Bearer {config.SUPABASE_SERVICE_ROLE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
    return _headers


def _rest_url(table: str) -> str:
    """Build the PostgREST URL for a table."""
    return f"{config.SUPABASE_URL}/rest/v1/{table}"


def _get(table: str, params: dict) -> list[dict]:
    """GET request to PostgREST."""
    r = httpx.get(_rest_url(table), headers=_get_headers(), params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def _post(table: str, data: dict | list) -> list[dict]:
    """POST (insert) to PostgREST."""
    r = httpx.post(_rest_url(table), headers=_get_headers(), json=data, timeout=30)
    r.raise_for_status()
    return r.json()


def _patch(table: str, data: dict, params: dict) -> list[dict]:
    """PATCH (update) to PostgREST."""
    r = httpx.patch(_rest_url(table), headers=_get_headers(), json=data, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def pick_next_job() -> dict | None:
    """Pick the oldest pending project that has started_at set (upload confirmed)."""
    result = _get("projects", {
        "select": "*",
        "status": "eq.pending",
        "started_at": "not.is.null",
        "order": "created_at.asc",
        "limit": "1",
    })
    return result[0] if result else None


def update_project_status(project_id: str, status: str, **extra_fields) -> None:
    """Update project status and any additional fields."""
    data = {"status": status, **extra_fields}
    _patch("projects", data, {"id": f"eq.{project_id}"})


def fail_project(project_id: str, error_message: str) -> None:
    """Mark a project as failed with an error message."""
    update_project_status(
        project_id, "failed", error_message=error_message[:2000]
    )


def save_transcript(project_id: str, transcript_data: dict) -> str:
    """Insert transcript record and return its ID."""
    result = _post("transcripts", {"project_id": project_id, **transcript_data})
    return result[0]["id"]


def save_clips(project_id: str, clips: list[dict]) -> list[dict]:
    """Insert clip records and return them with IDs."""
    rows = [{"project_id": project_id, **clip} for clip in clips]
    result = _post("clips", rows)
    return result


def update_clip(clip_id: str, **fields) -> None:
    """Update a clip record."""
    _patch("clips", fields, {"id": f"eq.{clip_id}"})


def recover_stuck_jobs(timeout_minutes: int = 10) -> int:
    """Reset jobs stuck in non-terminal states for too long.

    Called on worker startup to recover from crashes.
    Returns number of jobs reset.
    """
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=timeout_minutes)).isoformat()

    terminal_statuses = ("completed", "failed", "pending")

    # Find jobs updated before cutoff
    result = _get("projects", {
        "select": "id,status",
        "updated_at": f"lt.{cutoff}",
    })

    count = 0
    for project in result:
        if project["status"] not in terminal_statuses:
            _patch("projects", {
                "status": "pending",
                "error_message": "Recovered after worker restart",
            }, {"id": f"eq.{project['id']}"})
            count += 1

    return count
