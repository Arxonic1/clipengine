# ClipEngine — Known Issues

## OPEN: Captions render as a wall of text (transcriber timestamp bug)

**Severity:** blocker for usable output — clips are otherwise fine.

**Symptom:** Burned-in captions show a huge block of text overflowing the top
of the frame instead of a few words at a time.

**Root cause:** `worker/pipeline/transcriber.py` → `_parse_venice_response()`
reads word/segment timestamps from `data["timestamps"]["segments"]` and
`data["timestamps"]["words"]`. The Venice `openai/whisper-large-v3`
transcription endpoint did **not** populate those keys. The parser found no
segments/words and fell through to the text-only fallback (transcriber.py
~line 184-191), producing **one ~600s segment per audio chunk with
`words: []`**. The captioner (`worker/pipeline/captioner.py`) then has no
word timings, so it falls back to dumping a whole 10-minute segment as a
single subtitle event.

Confirmed: saved transcripts have 9 segments of exactly 600s each, every one
with `words: []`.

**Fix required (needs ~$0.70 — re-transcription + full re-run):**
1. Make one short diagnostic transcription call and inspect the raw JSON to
   find the real key for word/segment timings. Likely **top-level**
   `segments` / `words` (OpenAI `verbose_json` convention), not nested under
   `timestamps`. May need `response_format: verbose_json` and/or
   `timestamp_granularities[]=word` instead of `timestamps=true`.
2. Update `_parse_venice_response()` to read the correct shape (handle both
   nested `timestamps.*` and top-level).
3. Delete the word-less transcript rows so the resume logic (see below)
   does not skip re-transcription.
4. Re-run; also verify `captioner.py` `bold_white` style (fontsize 80,
   center MarginV 600) wraps within 1080px and sits in the lower-middle
   third — add a vertical safe-zone.

---

## Fixes applied 2026-05-16 (in place, working)

- **4K downloads** → `apps/web/app/api/import-youtube/route.ts`: yt-dlp format
  capped at 1080p. 4K sources made per-clip reframe re-encode time out (300s+)
  and crashed the worker via memory exhaustion.
- **Reframe timeout** → `worker/pipeline/reframer.py`: ffmpeg reframe timeout
  raised 300s → 900s (both call sites).
- **caption_style validation** → `route.ts`: invalid styles now 400 immediately
  instead of failing only at the final captioning stage after a paid run.
  Valid: `default, bold_white, neon, minimal, none`.
- **Transcript resume** → `worker/db.py` (`get_transcript()`) +
  `worker/main.py`: a re-run reuses a saved transcript and skips the paid
  Venice transcription call. NOTE: this means a word-less transcript will be
  reused — delete the transcript row before re-transcribing (see fix step 3).
- **Caption word boundary** → `worker/pipeline/captioner.py`
  `_collect_words_for_clip()`: changed containment test to an overlap test so
  words straddling a clip boundary are not dropped.

## Operational note

Run the worker as a foreground/tracked process, not a bare `&` background job
— bare background jobs share the launching shell's process group and get
reaped (worker died twice mid-run this way).
