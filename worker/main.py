"""ClipEngine Worker — main entry point.

Polls the database for pending projects and runs the full processing pipeline.
"""

import logging
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from config import config
from db import (
    pick_next_job,
    update_project_status,
    fail_project,
    save_transcript,
    save_clips,
    update_clip,
    recover_stuck_jobs,
)
from utils.ffmpeg import check_ffmpeg, check_ffprobe
from pipeline.downloader import download_source
from pipeline.audio import extract_audio, get_video_metadata
from pipeline.transcriber import transcribe_audio
from pipeline.analyzer import analyze_transcript
from pipeline.clipper import cut_all_clips
from pipeline.reframer import reframe_all_clips
from pipeline.captioner import caption_all_clips
from pipeline.uploader import upload_all_clips

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("clipengine.worker")


def process_project(project: dict) -> None:
    """Run the full pipeline for a single project."""
    project_id = project["id"]
    user_id = project["user_id"]
    clip_length = project.get("clip_length", "auto")
    caption_style = project.get("caption_style", "default")
    work_dir = config.TEMP_DIR / project_id

    try:
        work_dir.mkdir(parents=True, exist_ok=True)

        # Stage 1: Download source video
        update_project_status(project_id, "downloading")
        video_path = download_source(project, work_dir)

        # Get video metadata
        metadata = get_video_metadata(video_path)
        update_project_status(
            project_id,
            "extracting_audio",
            source_duration_seconds=metadata["duration"],
            source_width=metadata["width"],
            source_height=metadata["height"],
            source_size_bytes=metadata["size_bytes"],
        )

        # Check duration limit
        if metadata["duration"] > config.MAX_VIDEO_DURATION_SECONDS:
            raise ValueError(
                f"Video is {metadata['duration'] / 60:.0f} minutes. "
                f"Maximum is {config.MAX_VIDEO_DURATION_SECONDS / 60:.0f} minutes."
            )

        # Stage 2: Extract audio
        audio_path = extract_audio(video_path, work_dir)

        # Stage 3: Transcribe
        update_project_status(project_id, "transcribing")
        transcript_data = transcribe_audio(audio_path)
        save_transcript(project_id, transcript_data)

        # Stage 4: AI analysis
        update_project_status(project_id, "analyzing")
        clip_candidates = analyze_transcript(
            transcript_data["segments"], config.MAX_CLIPS_PER_PROJECT,
            clip_length=clip_length,
        )

        if not clip_candidates:
            logger.warning(f"No clip candidates found for project {project_id}")
            update_project_status(
                project_id,
                "completed",
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
            return

        # Save clip records to DB
        db_clips = save_clips(project_id, clip_candidates)

        # Stage 5: Cut raw clips
        update_project_status(project_id, "clipping")
        raw_clips = cut_all_clips(
            video_path, work_dir, clip_candidates, metadata["duration"]
        )

        # Stage 6: Reframe to vertical
        update_project_status(project_id, "reframing")
        reframed_clips = reframe_all_clips(
            raw_clips, work_dir, metadata["width"], metadata["height"]
        )

        # Stage 7: Burn captions
        update_project_status(project_id, "captioning")
        final_clips = caption_all_clips(
            reframed_clips, clip_candidates, transcript_data["segments"], work_dir,
            style=caption_style,
        )

        # Stage 8: Upload results
        update_project_status(project_id, "uploading")
        upload_results = upload_all_clips(final_clips, work_dir, user_id, project_id)

        # Update clip records with storage info
        for db_clip, upload_info in zip(db_clips, upload_results):
            update_clip(
                db_clip["id"],
                storage_path=upload_info["storage_path"],
                thumbnail_path=upload_info["thumbnail_path"],
                file_size_bytes=upload_info["file_size_bytes"],
                status="completed",
            )

        # Done
        update_project_status(
            project_id,
            "completed",
            completed_at=datetime.now(timezone.utc).isoformat(),
        )
        logger.info(f"Project {project_id} completed: {len(final_clips)} clips generated")

    except Exception as e:
        logger.exception(f"Project {project_id} failed: {e}")
        fail_project(project_id, str(e))

    finally:
        # Clean up temp files
        if work_dir.exists():
            try:
                shutil.rmtree(work_dir)
                logger.info(f"Cleaned up {work_dir}")
            except Exception as e:
                logger.warning(f"Failed to clean up {work_dir}: {e}")


def main() -> None:
    """Main polling loop."""
    logger.info("ClipEngine worker starting")

    # Preflight checks
    if not check_ffmpeg():
        logger.error("FFmpeg not found. Install FFmpeg and ensure it's on PATH.")
        sys.exit(1)
    if not check_ffprobe():
        logger.error("ffprobe not found. Install FFmpeg (includes ffprobe) and ensure it's on PATH.")
        sys.exit(1)

    logger.info("FFmpeg and ffprobe OK")

    # Recover any stuck jobs from previous crashes
    recovered = recover_stuck_jobs()
    if recovered:
        logger.info(f"Recovered {recovered} stuck job(s)")

    # Ensure temp directory exists
    config.TEMP_DIR.mkdir(parents=True, exist_ok=True)

    logger.info(f"Polling for jobs every {config.POLL_INTERVAL_SECONDS}s")

    while True:
        try:
            project = pick_next_job()
            if project:
                logger.info(f"Processing project: {project['id']} ({project['title']})")
                process_project(project)
            else:
                time.sleep(config.POLL_INTERVAL_SECONDS)
        except KeyboardInterrupt:
            logger.info("Worker shutting down")
            break
        except Exception as e:
            logger.exception(f"Unexpected error in poll loop: {e}")
            time.sleep(config.POLL_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
