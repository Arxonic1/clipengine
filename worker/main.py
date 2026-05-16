"""ClipEngine Worker — main entry point.

Polls the database for pending projects and runs the full processing pipeline.
"""

import logging
import shutil
import sys
import time
import threading
from datetime import datetime, timezone
from pathlib import Path

from config import config
from db import (
    pick_next_job,
    update_project_status,
    update_project_heartbeat,
    fail_project,
    save_transcript,
    get_transcript,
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
from generate_thread import generate_thread

# Logging setup
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("clipengine.worker")


class ProgressReporter(logging.Handler):
    """Logging handler that watches for progress-relevant log messages and
    updates the project's progress_detail field in the database.

    Parses patterns like:
      - "Transcribing chunk 4/8"
      - "Ranking batch 3/6"
      - "Uploaded clip 2/5"
    """

    # Patterns to capture: (regex, detail_format)
    PATTERNS = [
        (r"Transcribing chunk (\d+)/(\d+)", "Transcribing chunk {0}/{1}"),
        (r"Audio file is .+ — splitting into (\d+) chunks?", "Splitting audio into {0} chunks"),
        (r"Created (\d+) analysis chunks", "Analyzing {0} transcript chunks"),
        (r"Classification: (\d+) of (\d+) chunks? marked interesting", "{0} of {1} chunks marked interesting"),
        (r"Ranking batch (\d+)/(\d+)", "Ranking clips — batch {0}/{1}"),
        (r"Found (\d+) clip candidates", "Found {0} clip candidates"),
        (r"Cutting clip (\d+):", "Cutting clip {0}"),
        (r"Clip (\d+): .+ MB", "Clip {0} cut"),
        (r"Reframing clip-(\d+)", "Reframing clip {0}"),
        (r"Speaker detected:.+slot (\d+) at x=([0-9.]+)", "Speaker found at {1}"),
        (r"Smart crop center: ([0-9.]+)", "Cropping to speaker at {0}"),
        (r"No speaker found", "No speaker found — center crop"),
        (r"Burning captions: clip-(\d+)", "Captioning clip {0}"),
        (r"Uploaded clip (\d+)/(\d+)", "Saving clip {0}/{1}"),
        (r"Copied .+ → .+clip-(\d+)", "Saving clip {0}"),
    ]

    def __init__(self, project_id: str):
        super().__init__()
        self.project_id = project_id

    def emit(self, record: logging.LogRecord) -> None:
        import re
        msg = record.getMessage()
        for pattern, fmt in self.PATTERNS:
            m = re.search(pattern, msg)
            if m:
                detail = fmt.format(*m.groups())
                try:
                    from db import _get_conn
                    conn = _get_conn()
                    conn.execute(
                        "UPDATE projects SET progress_detail = ?, updated_at = datetime('now') WHERE id = ?",
                        [detail, self.project_id],
                    )
                    conn.commit()
                except Exception:
                    pass
                return


class Heartbeat:
    """Background thread that touches updated_at every N seconds while a project is processing.

    This prevents the frontend from showing false 'stuck' warnings during
    long-running operations like transcription and LLM analysis.
    """

    def __init__(self, project_id: str, interval: int = 30):
        self.project_id = project_id
        self.interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                update_project_heartbeat(self.project_id)
            except Exception:
                pass  # Don't crash the heartbeat thread


def process_project(project: dict) -> None:
    """Run the full pipeline for a single project."""
    project_id = project["id"]
    user_id = project["user_id"]
    clip_length = project.get("clip_length", "auto")
    caption_style = project.get("caption_style", "default")
    work_dir = config.TEMP_DIR / project_id

    heartbeat = Heartbeat(project_id, interval=30)
    heartbeat.start()

    # Attach progress reporter to all pipeline loggers
    progress_handler = ProgressReporter(project_id)
    logging.getLogger().addHandler(progress_handler)

    try:
        work_dir.mkdir(parents=True, exist_ok=True)

        # Stage 1: Download source video (0–8%)
        update_project_status(project_id, "downloading", progress=2, progress_detail="Copying source file")
        video_path = download_source(project, work_dir)
        update_project_status(project_id, "downloading", progress=8, progress_detail=None)

        # Get video metadata
        metadata = get_video_metadata(video_path)
        update_project_status(
            project_id,
            "extracting_audio",
            progress=10,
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

        # Stage 2: Extract audio (10–18%)
        audio_path = extract_audio(video_path, work_dir)
        update_project_status(project_id, "extracting_audio", progress=18)

        # Stage 3: Transcribe (18–40%) — longest step.
        # Resume: if a transcript was already saved for this project (e.g. a
        # prior run crashed in a later stage), reuse it and skip the paid
        # Venice transcription call.
        update_project_status(project_id, "transcribing", progress=20, progress_detail="Starting transcription")
        transcript_data = get_transcript(project_id)
        if transcript_data is not None:
            logger.info(
                f"Reusing saved transcript for {project_id} "
                f"({transcript_data.get('word_count')} words) — skipping transcription"
            )
        else:
            transcript_data = transcribe_audio(audio_path)
            update_project_status(project_id, "transcribing", progress=38, progress_detail="Saving transcript")
            save_transcript(project_id, transcript_data)
        update_project_status(project_id, "transcribing", progress=40, progress_detail=None)

        # Stage 4: AI analysis (40–55%)
        update_project_status(project_id, "analyzing", progress=42, progress_detail="Classifying chunks")
        clip_candidates = analyze_transcript(
            transcript_data["segments"], config.MAX_CLIPS_PER_PROJECT,
            clip_length=clip_length,
        )
        update_project_status(project_id, "analyzing", progress=55, progress_detail=None)

        if not clip_candidates:
            logger.warning(f"No clip candidates found for project {project_id}")
            update_project_status(
                project_id,
                "completed",
                progress=100,
                completed_at=datetime.now(timezone.utc).isoformat(),
            )
            return

        # Save clip records to DB
        db_clips = save_clips(project_id, clip_candidates)

        # Stage 5: Cut raw clips (55–68%) — per-clip progress
        update_project_status(project_id, "clipping", progress=56)
        raw_clips = cut_all_clips(
            video_path, work_dir, clip_candidates, metadata["duration"]
        )
        num_clips = len(raw_clips)
        # Report progress after cutting
        update_project_status(project_id, "clipping", progress=68)

        # Stage 6: Reframe to vertical (68–82%) — per-clip progress
        update_project_status(project_id, "reframing", progress=69)
        reframed_clips = reframe_all_clips(
            raw_clips, work_dir, metadata["width"], metadata["height"]
        )
        update_project_status(project_id, "reframing", progress=82)

        # Stage 7: Burn captions (82–92%) — per-clip progress
        update_project_status(project_id, "captioning", progress=83)
        final_clips = caption_all_clips(
            reframed_clips, clip_candidates, transcript_data["segments"], work_dir,
            style=caption_style,
        )
        update_project_status(project_id, "captioning", progress=92)

        # Stage 8: Upload results (92–99%) — per-clip progress
        update_project_status(project_id, "uploading", progress=93)
        upload_results = upload_all_clips(final_clips, work_dir, user_id, project_id)

        # Update clip records with storage info (report per-clip progress)
        for i, (db_clip, upload_info) in enumerate(zip(db_clips, upload_results)):
            update_clip(
                db_clip["id"],
                storage_path=upload_info["storage_path"],
                thumbnail_path=upload_info["thumbnail_path"],
                file_size_bytes=upload_info["file_size_bytes"],
                status="completed",
            )
            clip_progress = 93 + int((i + 1) / num_clips * 6)  # 93–99
            update_project_status(project_id, "uploading", progress=clip_progress)

        # Stage 9: Generate the X thread summary + matched clips.
        # Best-effort — the clips are already saved, so a thread failure
        # must not fail the project.
        update_project_status(
            project_id, "uploading", progress=99,
            progress_detail="Generating X thread",
        )
        try:
            generate_thread(project_id, video_path)
            logger.info(f"X thread generated for project {project_id}")
        except Exception as e:
            logger.warning(
                f"Thread generation failed for {project_id} "
                f"(clips unaffected): {e}"
            )

        # Done
        update_project_status(
            project_id,
            "completed",
            progress=100,
            progress_detail=None,
            completed_at=datetime.now(timezone.utc).isoformat(),
        )
        logger.info(f"Project {project_id} completed: {len(final_clips)} clips generated")

    except Exception as e:
        logger.exception(f"Project {project_id} failed: {e}")
        fail_project(project_id, str(e))

    finally:
        heartbeat.stop()
        logging.getLogger().removeHandler(progress_handler)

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
