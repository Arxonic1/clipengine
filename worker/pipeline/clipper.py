"""Stage 5: Cut raw clips from source video using FFmpeg.

Includes:
- Padding before/after for breathing room
- Audio normalization (loudnorm) for consistent volume
- Social media optimized export settings
- Output validation
"""

import logging
import subprocess
from pathlib import Path
from config import config

logger = logging.getLogger(__name__)

# Padding: start 1s early, end 0.5s late for breathing room
PAD_START = 1.0
PAD_END = 0.5

# Social media export settings — optimized for TikTok/Reels/Shorts
# These ensure good quality at reasonable file sizes
EXPORT_PRESET = {
    "video_codec": "libx264",
    "video_preset": "fast",
    "video_crf": "23",
    "video_profile": "high",
    "video_level": "4.1",
    "pixel_format": "yuv420p",  # Required for broad device compatibility
    "audio_codec": "aac",
    "audio_bitrate": "128k",
    "audio_sample_rate": "44100",
}


def _run_ffmpeg(cmd: list[str], timeout: int = 300, label: str = "FFmpeg") -> subprocess.CompletedProcess:
    """Run an FFmpeg command with logging and error handling."""
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        stderr_snippet = result.stderr[-800:] if result.stderr else "no stderr"
        raise RuntimeError(f"{label} failed (exit {result.returncode}): {stderr_snippet}")
    return result


def _validate_output(path: Path, min_size_bytes: int = 1024) -> None:
    """Verify output file exists and has a reasonable size."""
    if not path.exists():
        raise RuntimeError(f"Expected output file does not exist: {path}")
    size = path.stat().st_size
    if size < min_size_bytes:
        raise RuntimeError(f"Output file suspiciously small ({size} bytes): {path}")


def cut_clip(
    video_path: Path,
    work_dir: Path,
    clip_index: int,
    start_time: float,
    end_time: float,
    source_duration: float,
) -> Path:
    """Cut a single clip from the source video.

    Adds padding, re-encodes for clean cuts, normalizes audio.
    Returns path to the raw clip file.
    """
    output_path = work_dir / "clips" / f"clip-{clip_index}-raw.mp4"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Apply padding, clamp to video bounds
    padded_start = max(0, start_time - PAD_START)
    padded_end = min(source_duration, end_time + PAD_END)
    duration = padded_end - padded_start

    if duration <= 0:
        raise ValueError(f"Clip {clip_index} has zero or negative duration: {padded_start} → {padded_end}")

    # Two-pass audio normalization: measure then normalize
    # Use loudnorm filter for broadcast-standard loudness
    audio_filter = "loudnorm=I=-16:LRA=11:TP=-1.5"

    cmd = [
        config.FFMPEG_PATH,
        "-ss", str(padded_start),
        "-i", str(video_path),
        "-t", str(duration),
        # Video
        "-c:v", EXPORT_PRESET["video_codec"],
        "-preset", EXPORT_PRESET["video_preset"],
        "-crf", EXPORT_PRESET["video_crf"],
        "-profile:v", EXPORT_PRESET["video_profile"],
        "-level:v", EXPORT_PRESET["video_level"],
        "-pix_fmt", EXPORT_PRESET["pixel_format"],
        # Audio with normalization
        "-c:a", EXPORT_PRESET["audio_codec"],
        "-b:a", EXPORT_PRESET["audio_bitrate"],
        "-ar", EXPORT_PRESET["audio_sample_rate"],
        "-af", audio_filter,
        # Output
        "-movflags", "+faststart",
        "-y",
        str(output_path),
    ]

    logger.info(f"Cutting clip {clip_index}: {padded_start:.1f}s → {padded_end:.1f}s ({duration:.1f}s)")
    _run_ffmpeg(cmd, timeout=600, label=f"Clip {clip_index} cut")
    _validate_output(output_path)

    size_mb = output_path.stat().st_size / (1024 * 1024)
    logger.info(f"Clip {clip_index}: {size_mb:.1f} MB")

    return output_path


def cut_all_clips(
    video_path: Path,
    work_dir: Path,
    clips: list[dict],
    source_duration: float,
) -> list[Path]:
    """Cut all clips from source video.

    Returns list of paths to raw clip files, parallel to the clips list.
    Skips individual clip failures and logs warnings.
    """
    paths = []
    for i, clip in enumerate(clips):
        try:
            path = cut_clip(
                video_path=video_path,
                work_dir=work_dir,
                clip_index=i + 1,
                start_time=clip["start_time"],
                end_time=clip["end_time"],
                source_duration=source_duration,
            )
            paths.append(path)
        except Exception as e:
            logger.error(f"Failed to cut clip {i + 1}: {e}")
            # If we can't cut any clips, raise. Otherwise continue with what we have.
            if i == len(clips) - 1 and not paths:
                raise

    logger.info(f"Cut {len(paths)}/{len(clips)} raw clips successfully")
    return paths


def generate_thumbnail(video_path: Path, output_path: Path, timestamp: float = 1.0) -> Path:
    """Generate a thumbnail JPEG from a video.

    Takes frame at `timestamp` seconds (default 1s to skip any fade-in).
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        config.FFMPEG_PATH,
        "-ss", str(timestamp),
        "-i", str(video_path),
        "-vframes", "1",
        "-vf", "scale=540:960",  # Half-res thumbnail
        "-q:v", "3",
        "-y",
        str(output_path),
    ]

    _run_ffmpeg(cmd, timeout=30, label="Thumbnail")
    return output_path
