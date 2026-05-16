# ClipEngine — Known Issues

## RESOLVED 2026-05-16: Transcript had no usable timestamps

**Was:** burned-in captions rendered as a wall of text; clip↔post matching
was unreliable.

**Root cause:** `worker/pipeline/transcriber.py` → `_parse_venice_response()`
read timestamps from `data["timestamps"]["segments"]` (plural) and
`["words"]`. Venice (`openai/whisper-large-v3`, `response_format=json`,
`timestamps=true`) actually returns `data["timestamps"]["segment"]`
(**singular**) with no `words` array. The parser found nothing and fell
through to a text-only fallback — one ~600s segment per audio chunk with
`words: []`.

**Fix applied:** `_parse_venice_response()` now reads `timestamps.segment`
(with `segments` / top-level fallbacks) and synthesises per-word timings by
splitting each segment's text evenly across its span (`_synthesize_words()`).
Re-transcription confirmed: 191 segments + 13,715 word entries with timing.

**Note on precision:** Venice's segments are ~29s for long audio (finer for
short clips). Synthesised word timings are therefore approximate — good
enough for clip selection and phrase-level captions, not frame-perfect.
True word-level timing would need a different ASR path.

---

## OPEN: Caption renderer not re-verified

The transcriber fix unblocks `captioner.py` (it now receives word timings),
but a full captioned run has **not** been re-tested since the fix — the
last delivery used uncaptioned landscape clips. Before relying on burned-in
captions, verify the `bold_white` style (fontsize 80, center MarginV 600)
wraps within 1080px and sits in the lower-middle third; add a vertical
safe-zone if it overflows.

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
  Venice transcription call. NOTE: delete the transcript row first if you
  need a genuine re-transcription (see `retranscribe.py`).
- **Transcript timestamp parsing** → `worker/pipeline/transcriber.py`: see
  RESOLVED section above.
- **Caption word boundary** → `worker/pipeline/captioner.py`
  `_collect_words_for_clip()`: containment test changed to an overlap test so
  words straddling a clip boundary are not dropped.

## Helper scripts (worker/)

- `retranscribe.py` — re-transcribe a project with the fixed parser and
  replace its transcript row.
- `generate_thread.py` — summary-first X thread generator: one Venice call
  writes the thread + per-post timestamps, then cuts a landscape clip per
  post from those timestamps. Output: `x-thread.md` + `clips-thread/`.
- `recut_landscape.py` / `recut_nocaption.py` — regenerate a project's clips
  in 16:9 landscape, or vertical-without-captions, from saved cut times.

## Operational note

Run the worker as a foreground/tracked process, not a bare `&` background job
— bare background jobs share the launching shell's process group and get
reaped (worker died twice mid-run this way).
