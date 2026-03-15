"""Stage 8: Upload final clips and thumbnails to Supabase Storage."""

import logging
from pathlib import Path
from storage import upload_file
from pipeline.clipper import generate_thumbnail

logger = logging.getLogger(__name__)


def upload_clip(
    clip_path: Path,
    work_dir: Path,
    user_id: str,
    project_id: str,
    clip_index: int,
) -> dict:
    """Upload a single clip and its thumbnail.

    Returns dict with storage_path, thumbnail_path, file_size_bytes.
    """
    base = f"{user_id}/{project_id}"

    # Upload clip video
    clip_storage_path = f"{base}/clips/clip-{clip_index}-final.mp4"
    upload_file(clip_path, clip_storage_path, content_type="video/mp4")

    # Generate and upload thumbnail
    thumb_local = work_dir / "thumbnails" / f"clip-{clip_index}-thumb.jpg"
    try:
        generate_thumbnail(clip_path, thumb_local)
        thumb_storage_path = f"{base}/thumbnails/clip-{clip_index}-thumb.jpg"
        upload_file(thumb_local, thumb_storage_path, content_type="image/jpeg")
    except Exception as e:
        logger.warning(f"Thumbnail generation failed for clip {clip_index}: {e}")
        thumb_storage_path = None

    return {
        "storage_path": clip_storage_path,
        "thumbnail_path": thumb_storage_path,
        "file_size_bytes": clip_path.stat().st_size,
    }


def upload_all_clips(
    final_clips: list[Path],
    work_dir: Path,
    user_id: str,
    project_id: str,
) -> list[dict]:
    """Upload all final clips and thumbnails.

    Returns list of dicts with storage info for each clip.
    """
    results = []
    for i, clip_path in enumerate(final_clips):
        result = upload_clip(clip_path, work_dir, user_id, project_id, i + 1)
        results.append(result)
        logger.info(f"Uploaded clip {i + 1}/{len(final_clips)}")

    return results
