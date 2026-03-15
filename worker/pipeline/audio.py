"""Stage 2: Extract audio from video for transcription."""

import logging
import subprocess
from pathlib import Path
from config import config

logger = logging.getLogger(__name__)


def extract_audio(video_path: Path, work_dir: Path) -> Path:
    """Extract audio as 16kHz mono WAV (optimal for Whisper).

    Returns path to the WAV file.
    """
    audio_path = work_dir / "audio.wav"

    cmd = [
        config.FFMPEG_PATH,
        "-i", str(video_path),
        "-vn",                  # No video
        "-acodec", "pcm_s16le", # PCM 16-bit
        "-ar", "16000",         # 16kHz sample rate
        "-ac", "1",             # Mono
        "-y",                   # Overwrite
        str(audio_path),
    ]

    logger.info(f"Extracting audio: {video_path.name} → audio.wav")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg audio extraction failed: {result.stderr[:500]}")

    size_mb = audio_path.stat().st_size / (1024 * 1024)
    logger.info(f"Audio extracted: {size_mb:.1f} MB")

    return audio_path


def get_video_metadata(video_path: Path) -> dict:
    """Extract video metadata using ffprobe.

    Returns dict with duration, width, height.
    """
    cmd = [
        config.FFPROBE_PATH,
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {result.stderr[:500]}")

    import json
    probe = json.loads(result.stdout)

    duration = float(probe["format"].get("duration", 0))

    # Find video stream
    width, height = 0, 0
    for stream in probe.get("streams", []):
        if stream["codec_type"] == "video":
            width = int(stream.get("width", 0))
            height = int(stream.get("height", 0))
            break

    return {
        "duration": duration,
        "width": width,
        "height": height,
        "size_bytes": int(probe["format"].get("size", 0)),
    }
