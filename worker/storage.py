"""Supabase Storage helpers for uploading files.

Uses httpx directly to avoid Python supabase client's key format restrictions.
Downloads are handled by pipeline/downloader.py from local disk.
"""

import logging
from pathlib import Path
import httpx
from config import config

logger = logging.getLogger(__name__)


def _storage_url(path: str) -> str:
    """Build the Supabase Storage API URL."""
    return f"{config.SUPABASE_URL}/storage/v1/object/{config.STORAGE_BUCKET}/{path}"


def _auth_headers() -> dict:
    return {
        "apikey": config.SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {config.SUPABASE_SERVICE_ROLE_KEY}",
    }


def upload_file(local_path: Path, storage_path: str, content_type: str = "video/mp4") -> str:
    """Upload a local file to Supabase Storage. Returns the storage path."""
    with open(local_path, "rb") as f:
        r = httpx.post(
            _storage_url(storage_path),
            headers={
                **_auth_headers(),
                "Content-Type": content_type,
                "Cache-Control": "3600",
            },
            content=f.read(),
            timeout=300,
        )

    if r.status_code in (200, 201):
        logger.info(f"Uploaded {local_path.name} → {storage_path}")
        return storage_path

    # If file already exists, try upsert
    if r.status_code == 409:
        with open(local_path, "rb") as f:
            r = httpx.put(
                _storage_url(storage_path),
                headers={
                    **_auth_headers(),
                    "Content-Type": content_type,
                    "Cache-Control": "3600",
                    "x-upsert": "true",
                },
                content=f.read(),
                timeout=300,
            )
        r.raise_for_status()
        logger.info(f"Uploaded (upsert) {local_path.name} → {storage_path}")
        return storage_path

    r.raise_for_status()
    return storage_path
