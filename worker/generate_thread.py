"""Generate a ready-to-post X thread that SUMMARISES a podcast — summary-first.

Pipeline:
  1. Load the fine-grained transcript (segments with timestamps) from the DB.
  2. One Venice call writes the X thread AND, for each insight post, returns
     the start/end timestamp of the moment that post is about.
  3. A landscape clip is cut for each post from those exact timestamps, so
     the attached video genuinely matches the post's content.

Each post is a standalone insight in Daniel's brand voice — the clip is a
bonus, the post stands on its own. One Venice chat call.

Usage: python generate_thread.py [project_id]
"""

import json
import re
import sys
import shutil
import sqlite3
from datetime import date
from pathlib import Path

import httpx
from config import config
from pipeline.audio import get_video_metadata
from pipeline.clipper import cut_clip

DEFAULT_PROJECT = "3d0a15ff-67e3-442d-80c3-96841a54e4a0"
ROOT = Path("/Users/daniel./Projects/clipengine")
SOURCE = ROOT / "uploads/local-user/3a91a97c-871c-4a4c-93d3-3b82d5a473d9/source/ngBraLDqzdI.mp4"
DB = ROOT / "data/clipengine.db"
WORK = Path("/tmp/clipengine-thread")
MODEL = "hermes-3-llama-3.1-405b"

# Clip length guard rails (seconds)
MIN_CLIP, MAX_CLIP, TARGET_CLIP = 20.0, 75.0, 45.0

# Condensed brand voice (source: agentic-os brand-context/voice.md)
VOICE = """\
VOICE: Bold, practical, direct. Mentor/coach teaching from analysis.
Conversational — sounds like talking, not writing. Short, punchy sentences.
Lead with the point. Anchor claims in specifics. Dry, occasional humour.
Mix "I" and "you" — direct address. Normal case, no ALL CAPS. Minimal emoji.
NEVER use: corporate jargon (synergy, leverage, stakeholder, circle back);
hype/clickbait (INSANE, mind-blowing, game-changer, 10x, to the moon);
formal filler (furthermore, in conclusion, it is worth noting); AI slang
(delve, dive into, unleash, harness the power of); crypto-bro talk
(WAGMI, ser, fren, LFG)."""

SYSTEM = f"""You are a ghostwriter drafting an X (Twitter) thread for Daniel.

{VOICE}

You will be given a podcast transcript. Each line is prefixed with its
start time in seconds, like "[123] some spoken text".

Write an X thread that SUMMARISES the podcast:
- Post 1 is the HOOK: a sharp, curiosity-driving opener framing the payoff.
  It is Daniel's own thread — never "in this video", "I watched", "the
  episode", "the podcast".
- Then 5 to 8 INSIGHT posts. Each captures one key idea as a STANDALONE
  claim — never reference "the video", "he says", "the clip". The reader
  gets full value from the text alone. Order them so the thread flows.
- For each insight post, set "start" and "end" to the timestamps (seconds)
  of the passage in the transcript where that idea is discussed. The span
  should be roughly 30-60 seconds and must actually contain that idea.
- Final post is a soft close: a takeaway or reply-inviting question, with
  "start" and "end" set to null. The hook's timestamps are null too.
- Every post must be <= 280 characters. No hashtags. Minimal emoji.

Return ONLY valid JSON, no prose, no code fences:
{{"posts": [{{"text": "...", "start": null, "end": null}},
            {{"text": "...", "start": 123, "end": 168}}, ...]}}"""


def _lenient_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON object in response: {text[:300]}")
    return json.loads(text[start : end + 1])


def _call_venice(system_prompt: str, user_prompt: str) -> str:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": 4096,
        "temperature": 0.6,
    }
    resp = httpx.post(
        f"{config.VENICE_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {config.VENICE_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=240,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def _fmt_ts(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"


def _build_timestamped_transcript(segments: list[dict], block_secs: float = 20.0) -> str:
    """Group fine-grained segments into ~block_secs lines, each prefixed
    with its start time in whole seconds."""
    lines = []
    buf, buf_start, buf_end = [], None, None
    for seg in segments:
        if buf_start is None:
            buf_start = seg["start"]
        buf.append(seg["text"])
        buf_end = seg["end"]
        if buf_end - buf_start >= block_secs:
            lines.append(f"[{int(buf_start)}] {' '.join(buf)}")
            buf, buf_start, buf_end = [], None, None
    if buf:
        lines.append(f"[{int(buf_start)}] {' '.join(buf)}")
    return "\n".join(lines)


def _clamp_span(start: float, end: float, duration: float) -> tuple[float, float]:
    """Keep the clip span sane: between MIN_CLIP and MAX_CLIP seconds."""
    start = max(0.0, float(start))
    end = float(end)
    span = end - start
    if span < MIN_CLIP:
        pad = (TARGET_CLIP - span) / 2
        start, end = max(0.0, start - pad), end + pad
    elif span > MAX_CLIP:
        end = start + MAX_CLIP
    return round(start, 1), round(min(end, duration), 1)


def generate_thread(project_id: str, source_path: Path) -> Path:
    """Generate the X thread + matched clips for a project.

    Reads the project's transcript from the DB, asks Venice for a
    summary thread with per-post timestamps, cuts a landscape clip per
    post from `source_path`, and writes `x-thread.md` + `clips-thread/`.
    Returns the path to the written thread markdown.
    """
    conn = sqlite3.connect(str(DB))
    title = conn.execute(
        "SELECT title FROM projects WHERE id = ?", [project_id]
    ).fetchone()[0]
    row = conn.execute(
        "SELECT segments, word_count FROM transcripts WHERE project_id = ?",
        [project_id],
    ).fetchone()
    if row is None:
        sys.exit(f"No transcript for project {project_id} — run retranscribe.py first")
    segments = json.loads(row[0])
    print(f"Project: {title} — {len(segments)} transcript segments, {row[1]} words")

    transcript = _build_timestamped_transcript(segments)
    user_prompt = f"Podcast: {title}\n\nTranscript (timestamped):\n\n{transcript}"

    print("Calling Venice to draft the summary thread...")
    posts = _lenient_json(_call_venice(SYSTEM, user_prompt))["posts"]
    print(f"Got {len(posts)} posts")

    meta = get_video_metadata(source_path)
    duration = meta["duration"]
    WORK.mkdir(parents=True, exist_ok=True)
    OUT = ROOT / "uploads/local-user" / project_id / "clips-thread"
    OUT.mkdir(parents=True, exist_ok=True)

    lines = [
        f"# X Thread — {title}",
        f"_Generated {date.today().isoformat()} · {len(posts)} posts · "
        f"clips in `clips-thread/`_",
        "",
        "---",
        "",
    ]
    clip_n = 0
    for i, post in enumerate(posts):
        text = post.get("text", "").strip()
        start, end = post.get("start"), post.get("end")
        header = f"## Post {i + 1}"
        if i == 0:
            header += " — Hook"
        elif i == len(posts) - 1 and start is None:
            header += " — Close"
        lines += [header, ""]

        if start is not None and end is not None:
            clip_n += 1
            cs, ce = _clamp_span(start, end, duration)
            raw = cut_clip(source_path, WORK, clip_n, cs, ce, duration)
            dest = OUT / f"post-{i + 1}-clip.mp4"
            shutil.copy2(raw, dest)
            lines += [
                f"📎 `clips-thread/{dest.name}`  ({_fmt_ts(cs)}–{_fmt_ts(ce)})",
                "",
            ]
            print(f"  Post {i + 1}: cut clip {_fmt_ts(cs)}–{_fmt_ts(ce)}")

        flag = "  ⚠️ OVER 280" if len(text) > 280 else ""
        lines += [text, f"_{len(text)} chars{flag}_", ""]

    shutil.rmtree(WORK, ignore_errors=True)
    out_md = ROOT / "uploads/local-user" / project_id / "x-thread.md"
    out_md.write_text("\n".join(lines))
    print(f"\nThread: {out_md}\nClips:  {OUT}  ({clip_n} clips)")
    return out_md


def _source_path_for(project_id: str) -> Path:
    """Resolve a project's source video path from its DB record."""
    conn = sqlite3.connect(str(DB))
    row = conn.execute(
        "SELECT source_storage_path FROM projects WHERE id = ?", [project_id]
    ).fetchone()
    if row is None:
        sys.exit(f"No project {project_id}")
    return Path(config.UPLOAD_DIR) / row[0]


def main() -> None:
    project_id = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PROJECT
    generate_thread(project_id, _source_path_for(project_id))


if __name__ == "__main__":
    main()
