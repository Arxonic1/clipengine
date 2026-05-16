"""Re-verify the caption renderer after the transcript timestamp fix.

Re-captions a couple of clips from project 3d0a15ff using the now-fixed
transcript (synthesised per-word timings) and the bold_white style.
Cut + reframe + caption are all local ffmpeg — zero Venice cost.

Usage: python verify_captioner.py [rank ...]   (default: 1 10)
"""

import json
import shutil
import sqlite3
import sys
from pathlib import Path

from pipeline.clipper import cut_clip
from pipeline.reframer import reframe_clip
from pipeline.audio import get_video_metadata
from pipeline.captioner import generate_subtitles, burn_captions

PROJECT = "3d0a15ff-67e3-442d-80c3-96841a54e4a0"
ROOT = Path("/Users/daniel./Projects/clipengine")
SOURCE = ROOT / "uploads/local-user/3a91a97c-871c-4a4c-93d3-3b82d5a473d9/source/ngBraLDqzdI.mp4"
OUT = ROOT / "uploads/local-user" / PROJECT / "clips-verify"
WORK = Path("/tmp/clipengine-verify")
DB = ROOT / "data/clipengine.db"
STYLE = "bold_white"


def main() -> None:
    ranks = [int(a) for a in sys.argv[1:]] or [1, 10]
    conn = sqlite3.connect(str(DB))

    segments = json.loads(
        conn.execute(
            "SELECT segments FROM transcripts WHERE project_id = ?", [PROJECT]
        ).fetchone()[0]
    )
    print(f"Transcript: {len(segments)} segments")

    clips = {
        rank: (start, end)
        for rank, start, end in conn.execute(
            "SELECT rank, start_time, end_time FROM clips "
            "WHERE project_id = ? ORDER BY rank",
            [PROJECT],
        ).fetchall()
    }

    meta = get_video_metadata(SOURCE)
    duration, width, height = meta["duration"], meta["width"], meta["height"]

    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    for rank in ranks:
        start, end = clips[rank]
        print(f"\n--- clip {rank}: {start:.0f}s -> {end:.0f}s ---")

        raw = cut_clip(SOURCE, WORK, rank, start, end, duration)
        reframed = reframe_clip(
            raw, WORK / "reframed" / f"clip-{rank}.mp4", width, height
        )
        sub = generate_subtitles(
            transcript_segments=segments,
            clip_start=start,
            clip_end=end,
            output_path=WORK / "subs" / f"clip-{rank}.ass",
            highlight=True,
            style=STYLE,
        )
        final = burn_captions(reframed, sub, OUT / f"clip-{rank}-{STYLE}.mp4")
        print(f"  -> {final}")

    shutil.rmtree(WORK, ignore_errors=True)
    print(f"\nDone: captioned clips ({STYLE}) in {OUT}")


if __name__ == "__main__":
    main()
