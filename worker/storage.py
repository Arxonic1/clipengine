"""Local filesystem storage helpers for uploading/copying files.

Replaces Supabase Storage — files are stored in the same uploads directory
used by the Next.js frontend, served via /api/files/[...path].
"""

import logging
import shutil
from pathlib import Path

from config import config

logger = logging.getLogger(__name__)


def _output_path(storage_path: str) -> Path:
    """Get the full local path for a storage path."""
    return Path(config.OUTPUT_DIR) / storage_path


def upload_file(local_path: Path, storage_path: str, content_type: str = "video/mp4") -> str:
    """Copy a local file to the output directory. Returns the storage path."""
    dest = _output_path(storage_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    shutil.copy2(local_path, dest)
    logger.info(f"Copied {local_path.name} → {dest}")

    return storage_path
