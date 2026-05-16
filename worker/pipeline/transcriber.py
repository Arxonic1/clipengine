"""Stage 3: Transcribe audio using Venice AI transcription API.

Handles:
- Files under 25MB: single API call
- Files over 25MB: split into chunks, transcribe each, merge results
- Retry with exponential backoff on transient errors
"""

import logging
import subprocess
import time
from pathlib import Path

import httpx
from config import config

logger = logging.getLogger(__name__)

WHISPER_MAX_FILE_SIZE = 24 * 1024 * 1024  # 24MB (leave margin under 25MB limit)
MAX_RETRIES = 3
RETRY_BASE_DELAY = 5  # seconds

VENICE_TRANSCRIPTION_URL = f"{config.VENICE_BASE_URL}/audio/transcriptions"
VENICE_TRANSCRIPTION_MODEL = "openai/whisper-large-v3"


def _transcribe_file(audio_path: Path) -> dict:
    """Transcribe a single audio file via Venice API with retry."""
    for attempt in range(MAX_RETRIES + 1):
        try:
            with open(audio_path, "rb") as f:
                response = httpx.post(
                    VENICE_TRANSCRIPTION_URL,
                    headers={"Authorization": f"Bearer {config.VENICE_API_KEY}"},
                    files={"file": (audio_path.name, f, "audio/wav")},
                    data={
                        "model": VENICE_TRANSCRIPTION_MODEL,
                        "response_format": "json",
                        "timestamps": "true",
                    },
                    timeout=300,
                )

            if response.status_code == 200:
                return response.json()

            # Retry on transient errors
            if response.status_code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(
                    f"Venice API error {response.status_code} (attempt {attempt + 1}): "
                    f"{response.text[:200]}. Retrying in {delay}s"
                )
                time.sleep(delay)
                continue

            # Non-retryable error
            raise RuntimeError(
                f"Venice transcription failed ({response.status_code}): {response.text[:500]}"
            )

        except httpx.TimeoutException:
            if attempt < MAX_RETRIES:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(f"Venice API timeout (attempt {attempt + 1}). Retrying in {delay}s")
                time.sleep(delay)
            else:
                raise RuntimeError("Venice transcription timed out after all retries")

        except httpx.ConnectError:
            if attempt < MAX_RETRIES:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(f"Venice API connection error (attempt {attempt + 1}). Retrying in {delay}s")
                time.sleep(delay)
            else:
                raise RuntimeError("Venice transcription connection failed after all retries")

    raise RuntimeError("Venice transcription failed after all retries")


def _split_audio(audio_path: Path, chunk_duration: int = 600) -> list[Path]:
    """Split audio into chunks of chunk_duration seconds (default 10 min).

    Returns list of chunk file paths.
    """
    work_dir = audio_path.parent / "audio_chunks"
    work_dir.mkdir(parents=True, exist_ok=True)

    # Get total duration
    probe_cmd = [
        config.FFPROBE_PATH, "-v", "quiet",
        "-show_entries", "format=duration",
        "-of", "csv=p=0", str(audio_path),
    ]
    result = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=30)
    total_duration = float(result.stdout.strip())

    chunks = []
    offset = 0
    idx = 0

    while offset < total_duration:
        chunk_path = work_dir / f"chunk_{idx:03d}.wav"
        cmd = [
            config.FFMPEG_PATH,
            "-ss", str(offset),
            "-i", str(audio_path),
            "-t", str(chunk_duration),
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            "-y", str(chunk_path),
        ]
        subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if chunk_path.exists() and chunk_path.stat().st_size > 0:
            chunks.append(chunk_path)
        offset += chunk_duration
        idx += 1

    logger.info(f"Split audio into {len(chunks)} chunks of ~{chunk_duration}s")
    return chunks


def _synthesize_words(seg_start: float, seg_end: float, seg_text: str) -> list[dict]:
    """Venice returns short (~1s) segments but no per-word timestamps.
    Split a segment's text into words and distribute timing evenly across
    the segment span — accurate enough for caption highlighting at this
    granularity (segments are only 1-3 words long).
    """
    words = seg_text.split()
    if not words:
        return []
    span = max(seg_end - seg_start, 0.01)
    per = span / len(words)
    return [
        {
            "word": w,
            "start": round(seg_start + i * per, 3),
            "end": round(seg_start + (i + 1) * per, 3),
        }
        for i, w in enumerate(words)
    ]


def _parse_venice_response(data: dict) -> dict:
    """Parse Venice transcription response into our normalized format.

    Venice (whisper-large-v3, response_format=json, timestamps=true) returns:
    {
      "text": "...",
      "duration": 123.4,
      "timestamps": { "segment": [ {"text","start","end"}, ... ] }
    }
    Note the key is "segment" (singular) and there is no "words" array —
    per-word timings are synthesized from the short segments.
    """
    text = data.get("text", "").strip()
    duration = data.get("duration", 0)
    timestamps = data.get("timestamps", {})

    # Venice uses "segment" (singular); accept "segments" and top-level too.
    raw_segments = (
        timestamps.get("segment")
        or timestamps.get("segments")
        or data.get("segments")
        or []
    )

    segments = []
    for seg in raw_segments:
        seg_start = round(seg.get("start", 0), 3)
        seg_end = round(seg.get("end", 0), 3)
        seg_text = seg.get("text", "").strip()
        # Use explicit words if the API ever provides them, else synthesize.
        raw_words = seg.get("words", [])
        if raw_words:
            words = [
                {
                    "word": w.get("word", w.get("text", "")).strip(),
                    "start": round(w.get("start", seg_start), 3),
                    "end": round(w.get("end", seg_end), 3),
                }
                for w in raw_words
                if w.get("word", w.get("text", "")).strip()
            ]
        else:
            words = _synthesize_words(seg_start, seg_end, seg_text)
        segments.append({
            "start": seg_start,
            "end": seg_end,
            "text": seg_text,
            "words": words,
        })

    # If no segments at all but we have text, create a basic segment
    if not segments and text:
        segments = [{
            "start": 0,
            "end": duration,
            "text": text,
            "words": [],
        }]

    return {
        "full_text": text,
        "segments": segments,
        "language": data.get("language"),
        "duration_seconds": duration or (segments[-1]["end"] if segments else 0),
        "word_count": len(text.split()),
    }


def _merge_transcripts(chunk_results: list[tuple[dict, float]]) -> dict:
    """Merge transcript results from multiple chunks.

    Each item is (parsed_response_dict, time_offset_seconds).
    """
    all_segments = []
    all_words = []
    full_text_parts = []

    for data, offset in chunk_results:
        parsed = _parse_venice_response(data)
        full_text_parts.append(parsed["full_text"])

        for seg in parsed["segments"]:
            offset_seg = {
                "start": round(seg["start"] + offset, 3),
                "end": round(seg["end"] + offset, 3),
                "text": seg["text"],
                "words": [],
            }
            for w in seg.get("words", []):
                offset_word = {
                    "word": w["word"],
                    "start": round(w["start"] + offset, 3),
                    "end": round(w["end"] + offset, 3),
                }
                offset_seg["words"].append(offset_word)
                all_words.append(offset_word)
            all_segments.append(offset_seg)

    full_text = " ".join(full_text_parts)

    return {
        "full_text": full_text,
        "segments": all_segments,
        "language": None,
        "duration_seconds": all_segments[-1]["end"] if all_segments else 0,
        "word_count": len(full_text.split()),
    }


def transcribe_audio(audio_path: Path) -> dict:
    """Transcribe audio file. Automatically chunks large files.

    Returns dict ready for insertion into the transcripts table.
    """
    file_size = audio_path.stat().st_size

    if file_size <= WHISPER_MAX_FILE_SIZE:
        # Small enough for a single API call
        logger.info(f"Transcribing {audio_path.name} ({file_size / 1024 / 1024:.1f} MB) — single request")
        raw = _transcribe_file(audio_path)
        result = _parse_venice_response(raw)
    else:
        # Need to split into chunks
        logger.info(f"Audio file is {file_size / 1024 / 1024:.1f} MB — splitting into chunks")
        chunks = _split_audio(audio_path)

        chunk_results = []
        offset = 0.0
        for i, chunk_path in enumerate(chunks):
            logger.info(f"Transcribing chunk {i + 1}/{len(chunks)}")
            raw = _transcribe_file(chunk_path)
            chunk_results.append((raw, offset))

            # Calculate offset for next chunk from actual duration
            parsed = _parse_venice_response(raw)
            if parsed["segments"]:
                offset += parsed["segments"][-1]["end"]

        result = _merge_transcripts(chunk_results)

    if not result["segments"]:
        raise RuntimeError("Transcription produced no segments. The audio may be silent or corrupted.")

    logger.info(
        f"Transcription complete: {result['word_count']} words, "
        f"{len(result['segments'])} segments"
    )

    return result
