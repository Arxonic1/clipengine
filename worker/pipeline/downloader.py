"""Stage 1: Download source video — reads from local upload dir."""

import logging
import shutil
from pathlib import Path
from config import config

logger = logging.getLogger(__name__)

# Local upload directory (same as UPLOAD_DIR in Next.js .env.local)
UPLOAD_DIR = Path(config.UPLOAD_DIR)


def download_source(project: dict, work_dir: Path) -> Path:
    """Copy the source video from the uploads directory to the work directory.

    Returns the path to the local copy.
    """
    storage_path = project["source_storage_path"]
    filename = storage_path.split("/")[-1]
    local_path = work_dir / "source" / filename
    local_path.parent.mkdir(parents=True, exist_ok=True)

    # Source file lives on local disk at UPLOAD_DIR/<storage_path>
    source_file = UPLOAD_DIR / storage_path

    if not source_file.exists():
        raise FileNotFoundError(f"Source file not found at {source_file}")

    logger.info(f"Copying {source_file} → {local_path}")
    shutil.copy2(source_file, local_path)

    size_mb = local_path.stat().st_size / (1024 * 1024)
    logger.info(f"Source file: {size_mb:.1f} MB")

    return local_path
