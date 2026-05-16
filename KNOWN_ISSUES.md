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

## RESOLVED 2026-05-16: Caption renderer re-verified

The transcriber fix unblocked `captioner.py`. Re-captioned two clips from
project `3d0a15ff` with the `bold_white` style using the fixed transcript
(`worker/verify_captioner.py`, zero Venice cost — cut + reframe + caption
are all local ffmpeg). Burned-in captions render correctly: 4 words per
phrase, active-word highlight, lower-middle third, within the 1080px frame,
no overflow, no wall of text. No font-size or safe-zone change needed.

NOTE: the clips already on disk in `uploads/.../3d0a15ff/clips/`
(`clip-N-final.mp4`) were rendered **before** the transcript fix and still
show the wall-of-text bug. Re-run the project (or re-caption from the saved
transcript + cut times) to refresh them. The verified samples are in
`uploads/.../3d0a15ff/clips-verify/`.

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
