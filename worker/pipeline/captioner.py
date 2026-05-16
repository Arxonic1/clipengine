"""Stage 7: Burn captions into clips using ASS subtitles + FFmpeg.

Caption style: centered, word-by-word phrase display with active-word highlighting.
Subtitle timing accounts for clip padding (PAD_START from clipper).

Hardened:
- Per-word color highlight (active word in yellow)
- Safe ASS filter path escaping via fontconfig workaround
- Zero-duration / missing-timestamp word handling
- Clip padding offset properly accounted for
- Graceful fallback: segment-level captions → uncaptioned clip
- Multiple caption style presets (default, bold_white, neon, minimal, none)
"""

import logging
import subprocess
import tempfile
from pathlib import Path
from config import config
from pipeline.clipper import PAD_START

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Caption style presets
# ---------------------------------------------------------------------------
CAPTION_STYLES = {
    "default": {
        "fontname": "Arial",
        "fontsize": 72,
        "primary_color": "&H00FFFFFF",  # white
        "highlight_color": "&H0000FFFF",  # yellow
        "outline_color": "&H00000000",  # black
        "outline_width": 4,
        "bold": True,
        "position": "bottom",  # MarginV 200
    },
    "bold_white": {
        "fontname": "Arial Black",
        "fontsize": 80,
        "primary_color": "&H00FFFFFF",
        "highlight_color": "&H0000BFFF",  # orange
        "outline_color": "&H00000000",
        "outline_width": 5,
        "bold": True,
        "position": "center",  # MarginV 600
    },
    "neon": {
        "fontname": "Arial",
        "fontsize": 72,
        "primary_color": "&H0000FF00",  # green
        "highlight_color": "&H00FF00FF",  # magenta
        "outline_color": "&H00000000",
        "outline_width": 3,
        "bold": True,
        "position": "bottom",
    },
    "minimal": {
        "fontname": "Helvetica",
        "fontsize": 60,
        "primary_color": "&H00FFFFFF",
        "highlight_color": "&H00FFFFFF",  # no highlight (same as primary)
        "outline_color": "&H80000000",  # semi-transparent black
        "outline_width": 2,
        "bold": False,
        "position": "bottom",
    },
    "none": None,  # No captions
}

# Words per caption phrase — balances readability vs screen clutter
PHRASE_SIZE = 4
# Minimum duration for any subtitle event (prevents flash frames)
MIN_EVENT_DURATION = 0.3


def _build_ass_header(style_name: str) -> str:
    """Generate an ASS header dynamically from a caption style preset.

    The MarginV is 200 for "bottom" position and 600 for "center".
    """
    style = CAPTION_STYLES.get(style_name)
    if style is None:
        raise ValueError(f"Cannot build ASS header for style '{style_name}'")

    margin_v = 600 if style["position"] == "center" else 200
    bold_flag = -1 if style["bold"] else 0

    return f"""\
[Script Info]
Title: ClipEngine Captions
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{style["fontname"]},{style["fontsize"]},{style["primary_color"]},&H000000FF,{style["outline_color"]},&H80000000,{bold_flag},0,0,0,100,100,0,0,1,{style["outline_width"]},0,2,40,40,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _format_ass_time(seconds: float) -> str:
    """Convert seconds to ASS time format: H:MM:SS.cc (centiseconds)."""
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _escape_ass_text(text: str) -> str:
    """Escape characters that have special meaning in ASS subtitles."""
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _collect_words_for_clip(
    transcript_segments: list[dict],
    clip_start: float,
    clip_end: float,
) -> list[dict]:
    """Extract words that fall within the clip's time range.

    Uses a small margin (0.5s) to catch words at boundaries.
    Filters out zero-duration or malformed word entries.
    """
    words = []
    for seg in transcript_segments:
        for word in seg.get("words", []):
            w_start = word.get("start")
            w_end = word.get("end")
            w_text = word.get("word", "").strip()

            # Skip malformed entries
            if w_start is None or w_end is None or not w_text:
                continue

            # Fix zero-duration words: give them a small duration
            if w_end <= w_start:
                w_end = w_start + 0.15
                word = {**word, "end": w_end}

            # Check if word overlaps with clip range (with margin).
            # Overlap test, not containment: a word starting inside the clip
            # but ending slightly past it must still be kept.
            if w_end >= clip_start - 0.5 and w_start <= clip_end + 0.5:
                words.append(word)

    return words


def _build_highlighted_phrase_events(
    words: list[dict],
    clip_start: float,
    pad_start: float,
    highlight_color: str,
    default_color: str,
) -> list[str]:
    """Build ASS events with per-word highlight for each active word.

    For each phrase of PHRASE_SIZE words, emits one event per word where
    that word is highlighted and the rest use the default color. This creates
    a karaoke-like follow-along effect.

    Timing is adjusted for clip padding:
    - Local time 0 = (clip_start - pad_start) in source time
    - Word at source time T → local time T - clip_start + pad_start
    """
    events = []

    for phrase_idx in range(0, len(words), PHRASE_SIZE):
        phrase_words = words[phrase_idx: phrase_idx + PHRASE_SIZE]

        for active_idx, active_word in enumerate(phrase_words):
            # This event spans the active word's duration
            local_start = active_word["start"] - clip_start + pad_start
            local_end = active_word["end"] - clip_start + pad_start

            # Clamp to valid range
            local_start = max(0.0, local_start)
            local_end = max(local_start + MIN_EVENT_DURATION, local_end)

            # Build text with highlight on active word
            parts = []
            for i, w in enumerate(phrase_words):
                escaped = _escape_ass_text(w["word"].strip())
                if i == active_idx:
                    parts.append(f"{{\\c{highlight_color}}}{escaped}{{\\c{default_color}}}")
                else:
                    parts.append(escaped)

            text = " ".join(parts)
            ass_start = _format_ass_time(local_start)
            ass_end = _format_ass_time(local_end)

            events.append(f"Dialogue: 0,{ass_start},{ass_end},Default,,0,0,0,,{text}")

    return events


def _build_simple_phrase_events(
    words: list[dict],
    clip_start: float,
    pad_start: float,
) -> list[str]:
    """Build ASS events with plain phrase display (no highlighting).

    Fallback when highlight events would be too many or words lack timestamps.
    """
    events = []

    for phrase_idx in range(0, len(words), PHRASE_SIZE):
        phrase_words = words[phrase_idx: phrase_idx + PHRASE_SIZE]

        local_start = phrase_words[0]["start"] - clip_start + pad_start
        local_end = phrase_words[-1]["end"] - clip_start + pad_start

        local_start = max(0.0, local_start)
        local_end = max(local_start + MIN_EVENT_DURATION, local_end)

        phrase_text = " ".join(w["word"].strip() for w in phrase_words)
        safe_text = _escape_ass_text(phrase_text)

        ass_start = _format_ass_time(local_start)
        ass_end = _format_ass_time(local_end)

        events.append(f"Dialogue: 0,{ass_start},{ass_end},Default,,0,0,0,,{safe_text}")

    return events


def _build_segment_fallback_events(
    transcript_segments: list[dict],
    clip_start: float,
    clip_end: float,
    pad_start: float,
) -> list[str]:
    """Fallback: build events from segment-level text when no word timestamps exist."""
    events = []
    for seg in transcript_segments:
        seg_start = seg.get("start", 0)
        seg_end = seg.get("end", 0)
        seg_text = seg.get("text", "").strip()

        if not seg_text:
            continue

        # Check overlap with clip range
        if seg_end <= clip_start or seg_start >= clip_end:
            continue

        # Clamp segment to clip boundaries
        clamped_start = max(seg_start, clip_start)
        clamped_end = min(seg_end, clip_end)

        # Convert to local clip time
        local_start = clamped_start - clip_start + pad_start
        local_end = clamped_end - clip_start + pad_start

        local_start = max(0.0, local_start)
        local_end = max(local_start + MIN_EVENT_DURATION, local_end)

        safe_text = _escape_ass_text(seg_text)
        events.append(
            f"Dialogue: 0,{_format_ass_time(local_start)},{_format_ass_time(local_end)},Default,,0,0,0,,{safe_text}"
        )

    return events


def generate_subtitles(
    transcript_segments: list[dict],
    clip_start: float,
    clip_end: float,
    output_path: Path,
    highlight: bool = True,
    style: str = "default",
) -> Path:
    """Generate an ASS subtitle file for a clip.

    Extracts words within the clip time range, groups into phrases,
    and adjusts timing for clip padding. Uses word-level highlighting
    by default, with multiple fallback levels.

    Args:
        style: Name of a caption style preset from CAPTION_STYLES.
    """
    if style not in CAPTION_STYLES:
        raise ValueError(f"Unknown caption style '{style}'. Choose from: {list(CAPTION_STYLES.keys())}")

    style_dict = CAPTION_STYLES[style]
    if style_dict is None:
        raise ValueError("Cannot generate subtitles for style 'none'")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    words = _collect_words_for_clip(transcript_segments, clip_start, clip_end)

    if words and highlight:
        events = _build_highlighted_phrase_events(
            words,
            clip_start,
            PAD_START,
            highlight_color=style_dict["highlight_color"],
            default_color=style_dict["primary_color"],
        )
    elif words:
        events = _build_simple_phrase_events(words, clip_start, PAD_START)
    else:
        # No word-level timestamps — fall back to segment text
        events = _build_segment_fallback_events(
            transcript_segments, clip_start, clip_end, PAD_START
        )

    if not events:
        logger.warning(f"No subtitle events generated for clip {clip_start:.1f}–{clip_end:.1f}")

    header = _build_ass_header(style)
    content = header + "\n".join(events) + "\n"
    output_path.write_text(content, encoding="utf-8")

    logger.info(f"Generated subtitles ({style}): {len(events)} events → {output_path.name}")
    return output_path


def burn_captions(
    video_path: Path,
    subtitle_path: Path,
    output_path: Path,
) -> Path:
    """Burn ASS subtitles into a video using FFmpeg.

    Uses a temporary symlink/copy approach to avoid ASS filter path escaping
    issues. The FFmpeg `ass` filter has complex escaping rules for colons,
    backslashes, and special characters in paths. Instead of trying to escape
    correctly, we copy the subtitle file to a simple temp path.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Avoid path escaping issues: copy subtitle to a clean temp path
    # This sidesteps the ass filter's colon/backslash escaping entirely
    with tempfile.NamedTemporaryFile(suffix=".ass", delete=False, dir=output_path.parent) as tmp:
        tmp_sub_path = Path(tmp.name)
        tmp_sub_path.write_text(subtitle_path.read_text(encoding="utf-8"), encoding="utf-8")

    try:
        # Use the clean temp path (no colons, no spaces issues)
        sub_filter_path = str(tmp_sub_path).replace("\\", "/")

        cmd = [
            config.FFMPEG_PATH,
            "-i", str(video_path),
            "-vf", f"ass={sub_filter_path}",
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-movflags", "+faststart",
            "-y",
            str(output_path),
        ]

        logger.info(f"Burning captions: {video_path.name} → {output_path.name}")
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

        if result.returncode != 0:
            stderr = result.stderr[-800:] if result.stderr else "no stderr"
            raise RuntimeError(f"FFmpeg caption burn failed: {stderr}")

        # Validate output
        if not output_path.exists() or output_path.stat().st_size < 1024:
            raise RuntimeError(f"Caption burn produced invalid output: {output_path}")

    finally:
        # Clean up temp subtitle file
        try:
            tmp_sub_path.unlink(missing_ok=True)
        except Exception:
            pass

    return output_path


def caption_all_clips(
    reframed_clips: list[Path],
    clip_records: list[dict],
    transcript_segments: list[dict],
    work_dir: Path,
    style: str = "default",
) -> list[Path]:
    """Generate subtitles and burn captions into all reframed clips.

    Args:
        style: Name of a caption style preset from CAPTION_STYLES.
               If "none", skips captioning entirely and returns input clips unchanged.

    Returns list of paths to final captioned clips.
    Falls back to uncaptioned clip if caption burn fails for any individual clip.
    """
    if style not in CAPTION_STYLES:
        raise ValueError(f"Unknown caption style '{style}'. Choose from: {list(CAPTION_STYLES.keys())}")

    # "none" style — skip captioning entirely
    if style == "none":
        logger.info("Caption style is 'none' — skipping captioning, returning input clips unchanged")
        return list(reframed_clips)

    final_clips = []
    captioned_count = 0

    for i, (video_path, clip_data) in enumerate(zip(reframed_clips, clip_records)):
        clip_num = i + 1
        try:
            # Generate ASS subtitle file
            sub_path = work_dir / "subs" / f"clip-{clip_num}.ass"
            generate_subtitles(
                transcript_segments=transcript_segments,
                clip_start=clip_data["start_time"],
                clip_end=clip_data["end_time"],
                output_path=sub_path,
                highlight=True,
                style=style,
            )

            # Burn into video
            output_path = work_dir / "final" / f"clip-{clip_num}-final.mp4"
            burn_captions(video_path, sub_path, output_path)
            final_clips.append(output_path)
            captioned_count += 1

        except Exception as e:
            logger.error(f"Caption burn failed for clip {clip_num}: {e}")
            # Fallback: use the reframed (uncaptioned) clip
            logger.warning(f"Clip {clip_num}: using uncaptioned version as fallback")
            final_clips.append(video_path)

    logger.info(f"Captioned {captioned_count}/{len(final_clips)} clips successfully (style: {style})")
    return final_clips
