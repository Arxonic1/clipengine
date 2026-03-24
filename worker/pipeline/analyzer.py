"""Stage 4: AI analysis of transcript to find best clip candidates.

Uses Venice API (OpenAI-compatible) with a two-pass approach:
1. Fast/cheap model: classify chunks as interesting or not
2. Stronger model: rank and title the top candidates

Includes:
- Robust JSON extraction from LLM responses
- Retry with backoff on API failures
- Token-aware batching to avoid context limits
- Overlap deduplication
"""

import json
import logging
import re
import time
import httpx
from config import config

logger = logging.getLogger(__name__)

# Venice models — adjust based on availability
FAST_MODEL = "llama-3.3-70b"
STRONG_MODEL = "hermes-3-llama-3.1-405b"

# Target clip duration range (defaults, overridden by clip_length preference)
MIN_CLIP_SECONDS = 15
MAX_CLIP_SECONDS = 90

# Clip length presets: (min_seconds, max_seconds)
CLIP_LENGTH_RANGES = {
    "short": (15, 30),
    "medium": (30, 60),
    "long": (60, 90),
    "auto": (15, 90),
}

# API settings
MAX_RETRIES = 3
RETRY_BASE_DELAY = 5
# Rough token budget: ~4 chars per token. Keep user prompt under ~6000 tokens.
MAX_CHARS_PER_BATCH = 20000


def _extract_json(text: str) -> list | dict:
    """Extract JSON from an LLM response that may contain markdown fences or preamble.

    Tries multiple strategies:
    1. Direct parse
    2. Extract from ```json ... ``` fences
    3. Find first [ ... ] or { ... } block
    """
    text = text.strip()

    # Strategy 1: direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Strategy 2: markdown code fence
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)```", text, re.DOTALL)
    if fence_match:
        try:
            return json.loads(fence_match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Strategy 3: find the outermost [ ] or { } block
    for open_char, close_char in [("[", "]"), ("{", "}")]:
        start = text.find(open_char)
        if start == -1:
            continue
        # Find matching close by counting nesting
        depth = 0
        for i in range(start, len(text)):
            if text[i] == open_char:
                depth += 1
            elif text[i] == close_char:
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break

    raise json.JSONDecodeError("Could not extract JSON from LLM response", text, 0)


def _call_venice(model: str, system_prompt: str, user_prompt: str, max_tokens: int = 4096) -> str:
    """Call Venice API with retry on transient errors."""
    headers = {
        "Authorization": f"Bearer {config.VENICE_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "max_tokens": max_tokens,
        "temperature": 0.3,
    }

    for attempt in range(MAX_RETRIES):
        try:
            response = httpx.post(
                f"{config.VENICE_BASE_URL}/chat/completions",
                headers=headers,
                json=payload,
                timeout=120,
            )
            response.raise_for_status()
            data = response.json()
            return data["choices"][0]["message"]["content"]
        except (httpx.ConnectError, httpx.ReadTimeout, httpx.HTTPStatusError) as e:
            is_server_error = isinstance(e, httpx.HTTPStatusError) and e.response.status_code >= 500
            is_rate_limit = isinstance(e, httpx.HTTPStatusError) and e.response.status_code == 429
            is_transient = isinstance(e, (httpx.ConnectError, httpx.ReadTimeout))

            if is_server_error or is_rate_limit or is_transient:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(f"Venice API error (attempt {attempt + 1}): {e}. Retrying in {delay}s")
                time.sleep(delay)
            else:
                raise

    # Final attempt — let it raise
    response = httpx.post(
        f"{config.VENICE_BASE_URL}/chat/completions",
        headers=headers,
        json=payload,
        timeout=120,
    )
    response.raise_for_status()
    data = response.json()
    return data["choices"][0]["message"]["content"]


def _chunk_transcript(segments: list[dict], chunk_duration: float = 60.0) -> list[dict]:
    """Split transcript segments into ~60-second chunks for analysis."""
    chunks = []
    current_chunk: dict = {"start": 0, "end": 0, "text": "", "segment_indices": []}

    for i, seg in enumerate(segments):
        if current_chunk["text"] and (seg["end"] - current_chunk["start"]) > chunk_duration:
            chunks.append(current_chunk)
            current_chunk = {
                "start": seg["start"],
                "end": seg["end"],
                "text": seg["text"],
                "segment_indices": [i],
            }
        else:
            if not current_chunk["text"]:
                current_chunk["start"] = seg["start"]
            current_chunk["end"] = seg["end"]
            current_chunk["text"] += " " + seg["text"] if current_chunk["text"] else seg["text"]
            current_chunk["segment_indices"].append(i)

    if current_chunk["text"]:
        chunks.append(current_chunk)

    return chunks


def _batch_by_char_limit(items: list[dict], key: str, max_chars: int) -> list[list[dict]]:
    """Split a list into batches where the total char count of `key` stays under max_chars."""
    batches = []
    current_batch: list[dict] = []
    current_chars = 0

    for item in items:
        item_chars = len(item[key])
        if current_batch and current_chars + item_chars > max_chars:
            batches.append(current_batch)
            current_batch = [item]
            current_chars = item_chars
        else:
            current_batch.append(item)
            current_chars += item_chars

    if current_batch:
        batches.append(current_batch)

    return batches


def _classify_chunks(chunks: list[dict]) -> list[dict]:
    """First pass: classify each chunk as interesting or not."""
    system_prompt = """You are a veteran short-form video editor who has personally cut thousands of viral clips. You think like a viewer scrolling TikTok at 2am — what makes you STOP and watch?

You are identifying transcript moments that would make genuinely viral clips (TikTok, Reels, Shorts). NOT generic "interesting" content — specifically moments with real viral mechanics.

A moment is VIRAL when it has one or more of these:
- Genuine expertise or insider knowledge being dropped (someone who clearly knows their stuff)
- A contrarian or surprising take that challenges what most people believe
- Specific numbers, facts, predictions, or examples (not vague platitudes)
- Emotional authenticity — real frustration, excitement, disbelief, vulnerability
- A clean "sound bite" that stands completely alone with zero context needed
- A strong first sentence that works as a hook WITHOUT editing or reframing
- A natural punchline, revelation, or "mic drop" ending

A moment is NOT viral (reject these):
- Generic advice anyone could give ("just be consistent", "work hard")
- References to earlier conversation ("as I mentioned...", "going back to what you said...")
- Inside jokes, context-dependent meaning, or mid-thought starts
- Rambling, filler, repetitive content, or "um/uh" heavy delivery
- Manufactured drama or forced enthusiasm — viewers smell this instantly
- Weak openings that need a caption to make sense
- No clear takeaway, no emotional payoff, no shareability

Be SELECTIVE. It's better to mark only 2-3 chunks as interesting than to pass through mediocre content. If nothing is genuinely viral-worthy, say so.

For each chunk, respond with a JSON array. Each element:
{"chunk_index": number, "interesting": boolean, "reason": "brief explanation of the specific viral mechanic present, or why it fails"}

Return ONLY valid JSON, no other text."""

    interesting_chunks = []

    # Build indexed chunks for batching
    indexed = [{"idx": i, "text": f"[Chunk {i}] ({c['start']:.0f}s - {c['end']:.0f}s)\n{c['text']}"} for i, c in enumerate(chunks)]
    batches = _batch_by_char_limit(indexed, "text", MAX_CHARS_PER_BATCH)

    for batch_num, batch in enumerate(batches):
        chunk_texts = [item["text"] for item in batch]
        user_prompt = "Classify these transcript chunks:\n\n" + "\n\n---\n\n".join(chunk_texts)

        try:
            response_text = _call_venice(FAST_MODEL, system_prompt, user_prompt)
            results = _extract_json(response_text)

            if not isinstance(results, list):
                results = [results]

            for result in results:
                if result.get("interesting"):
                    idx = result.get("chunk_index", -1)
                    if 0 <= idx < len(chunks):
                        interesting_chunks.append(chunks[idx])

        except (json.JSONDecodeError, KeyError, IndexError) as e:
            logger.warning(
                f"Failed to parse classification batch {batch_num + 1}: {e}. "
                f"Including all {len(batch)} chunks from batch as fallback."
            )
            for item in batch:
                interesting_chunks.append(chunks[item["idx"]])

    # Deduplicate in case fallback added duplicates
    seen_starts = set()
    unique_chunks = []
    for chunk in interesting_chunks:
        key = chunk["start"]
        if key not in seen_starts:
            seen_starts.add(key)
            unique_chunks.append(chunk)
    interesting_chunks = unique_chunks

    logger.info(f"Classification: {len(interesting_chunks)} of {len(chunks)} chunks marked interesting")
    return interesting_chunks


def _rank_and_title(interesting_chunks: list[dict], max_clips: int, min_secs: int = MIN_CLIP_SECONDS, max_secs: int = MAX_CLIP_SECONDS) -> list[dict]:
    """Second pass: rank interesting chunks and generate titles.

    If there are too many interesting chunks for a single API call,
    processes in batches and then does a final ranking pass.
    """
    system_prompt = f"""You are a top-tier short-form video editor. You've built accounts to millions of followers. You know exactly what makes someone stop scrolling.

From the transcript segments below, identify up to {max_clips} best moments for short-form clips.

CLIP SELECTION RULES:
1. Define precise start_time and end_time (in seconds) — clips must be {min_secs}-{max_secs} seconds
2. Start at the EXACT moment the hook begins — first word must grab attention
3. End right after the payoff — punchline, insight, or complete thought. Don't let it trail off
4. Score 0.0-1.0 based on genuine viral potential (0.9+ = would bet money it goes viral)

TITLE RULES (max 60 chars):
- Reference the ACTUAL topic or claim from the clip. Be specific.
- Sound like a real person wrote it, not a marketing team
- Create genuine curiosity without clickbait or exaggeration
- NO generic slop like "Mind-Blowing Secret", "You Won't Believe", "Game-Changer Revealed"
- Good examples: "Why 90% of startups die at Series A", "The real reason Netflix killed passwords", "He called the 2024 crash in January"
- Bad examples: "Shocking Truth Revealed!", "This Changes Everything!", "Must-Watch Insight"

CAPTION TEXT RULES (the on-screen text overlay, max 8 words):
- ALL CAPS, punchy, like real viral TikTok text overlays
- Must make a scroller STOP — it's the first thing they read
- Reference something specific from the clip
- Good examples: "THIS IS WHY YOU'RE STILL BROKE", "HE JUST SAID THE QUIET PART", "NOBODY TALKS ABOUT THIS"
- Bad examples: "AMAZING INSIGHT REVEALED", "MUST WATCH THIS CLIP", "INCREDIBLE MOMENT"

Respond with a JSON array sorted by score (highest first). Each element:
{{
  "start_time": number,
  "end_time": number,
  "score": number,
  "title": "specific, human-sounding title (max 60 chars)",
  "caption_text": "ON-SCREEN TEXT HOOK IN ALL CAPS (max 8 words)",
  "hook_text": "the exact opening line/hook verbatim from transcript",
  "tags": ["tag1", "tag2"],
  "reasoning": "Why this clip works: what's the specific viral mechanic? What emotion does it trigger? Why would someone share it with a friend?",
  "virality_hook": "One sentence: why someone would send this to a friend or repost it"
}}

Return ONLY valid JSON, no other text."""

    # Prepare chunk texts
    chunk_items = [
        {"text": f"({c['start']:.0f}s - {c['end']:.0f}s)\n{c['text']}"}
        for c in interesting_chunks
    ]

    batches = _batch_by_char_limit(chunk_items, "text", MAX_CHARS_PER_BATCH)

    all_candidates = []

    for batch_num, batch in enumerate(batches):
        chunk_texts = [item["text"] for item in batch]
        user_prompt = (
            "Rank and title the best clip moments from these segments:\n\n"
            + "\n\n---\n\n".join(chunk_texts)
        )

        try:
            response_text = _call_venice(STRONG_MODEL, system_prompt, user_prompt, max_tokens=8192)
            candidates = _extract_json(response_text)

            if not isinstance(candidates, list):
                candidates = [candidates]

            all_candidates.extend(candidates)
            logger.info(f"Ranking batch {batch_num + 1}/{len(batches)}: got {len(candidates)} candidates")

        except (json.JSONDecodeError, KeyError) as e:
            logger.warning(f"Failed to parse ranking batch {batch_num + 1}: {e}. Skipping batch.")

    # Validate and clean all candidates
    valid = []
    for c in all_candidates:
        try:
            start = float(c["start_time"])
            end = float(c["end_time"])
            score = float(c["score"])
        except (KeyError, ValueError, TypeError):
            continue

        duration = end - start
        if duration < min_secs or duration > max_secs + 15:
            continue
        if score < 0.3:
            continue
        if start < 0 or end <= start:
            continue

        c["start_time"] = start
        c["end_time"] = end
        c["score"] = score
        valid.append(c)

    # Remove overlapping clips (keep higher score)
    valid.sort(key=lambda x: x["score"], reverse=True)
    final = []
    for candidate in valid:
        overlaps = False
        for selected in final:
            overlap_start = max(candidate["start_time"], selected["start_time"])
            overlap_end = min(candidate["end_time"], selected["end_time"])
            if overlap_end > overlap_start:
                overlap_duration = overlap_end - overlap_start
                candidate_duration = candidate["end_time"] - candidate["start_time"]
                if overlap_duration / candidate_duration > 0.5:
                    overlaps = True
                    break
        if not overlaps:
            final.append(candidate)
        if len(final) >= max_clips:
            break

    return final


def analyze_transcript(segments: list[dict], max_clips: int, clip_length: str = "auto") -> list[dict]:
    """Full analysis pipeline: chunk → classify → rank → return candidates.

    Returns list of candidate clip dicts ready for DB insertion.
    """
    if not segments:
        logger.warning("Empty transcript — no segments to analyze")
        return []

    min_secs, max_secs = CLIP_LENGTH_RANGES.get(clip_length, CLIP_LENGTH_RANGES["auto"])
    logger.info(f"Analyzing {len(segments)} segments for clip candidates (target: {min_secs}-{max_secs}s)")

    # Chunk the transcript
    chunks = _chunk_transcript(segments)
    logger.info(f"Created {len(chunks)} analysis chunks")

    # First pass: classify
    interesting = _classify_chunks(chunks)

    if not interesting:
        logger.warning("No interesting chunks found")
        return []

    # Second pass: rank and title
    candidates = _rank_and_title(interesting, max_clips, min_secs, max_secs)
    logger.info(f"Found {len(candidates)} clip candidates")

    # Build DB-ready clip records
    clip_records = []
    for rank, candidate in enumerate(candidates, start=1):
        # Extract transcript text for this clip's time range
        clip_text = ""
        for seg in segments:
            if seg["end"] > candidate["start_time"] and seg["start"] < candidate["end_time"]:
                clip_text += " " + seg["text"]
        clip_text = clip_text.strip()

        # caption_text is the on-screen text overlay — store in hook_text column
        # since that's what gets rendered on the video
        caption = str(candidate.get("caption_text", "")).strip()
        virality = str(candidate.get("virality_hook", "")).strip()
        reasoning = str(candidate.get("reasoning", "")).strip()

        # Build rich ai_reasoning that includes virality hook for user context
        ai_reasoning_parts = []
        if reasoning:
            ai_reasoning_parts.append(reasoning)
        if virality:
            ai_reasoning_parts.append(f"Shareability: {virality}")
        ai_reasoning = " | ".join(ai_reasoning_parts) if ai_reasoning_parts else ""

        clip_records.append({
            "title": str(candidate.get("title", f"Clip {rank}"))[:200],
            "rank": rank,
            "score": round(candidate["score"], 3),
            "start_time": round(candidate["start_time"], 3),
            "end_time": round(candidate["end_time"], 3),
            "duration": round(candidate["end_time"] - candidate["start_time"], 3),
            "transcript_text": clip_text[:5000],
            "hook_text": caption[:500] if caption else str(candidate.get("hook_text", ""))[:500],
            "tags": [str(t) for t in candidate.get("tags", [])][:5],
            "ai_reasoning": ai_reasoning[:1000],
            "status": "pending",
        })

    return clip_records
