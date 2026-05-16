"""One-off: regenerate the 13 project clips WITHOUT burned-in captions.

Reuses the saved source video + saved per-clip cut times from the DB.
Runs the cut + reframe stages only — no transcription, no analysis,
no captioning. Zero Venice cost.
"""

import sqlite3
import shutil
from pathlib import Path

from pipeline.clipper import cut_clip
from pipeline.reframer import reframe_all_clips
from pipeline.audio import get_video_metadata

PROJECT = "3d0a15ff-67e3-442d-80c3-96841a54e4a0"
ROOT = Path("/Users/daniel./Projects/clipengine")
SOURCE = ROOT / "uploads/local-user/3a91a97c-871c-4a4c-93d3-3b82d5a473d9/source/ngBraLDqzdI.mp4"
OUT = ROOT / "uploads/local-user" / PROJECT / "clips-nocaption"
WORK = Path("/tmp/clipengine-nocaption")
DB = ROOT / "data/clipengine.db"


def main() -> None:
    conn = sqlite3.connect(str(DB))
    rows = conn.execute(
        "SELECT rank, start_time, end_time FROM clips "
        "WHERE project_id = ? ORDER BY rank",
        [PROJECT],
    ).fetchall()
    print(f"{len(rows)} clips to regenerate")

    meta = get_video_metadata(SOURCE)
    duration, width, height = meta["duration"], meta["width"], meta["height"]

    WORK.mkdir(parents=True, exist_ok=True)
    ranks = [r[0] for r in rows]

    raw_clips = []
    for rank, start, end in rows:
        print(f"Cutting clip {rank}: {start:.0f}s -> {end:.0f}s")
        raw_clips.append(cut_clip(SOURCE, WORK, rank, start, end, duration))

    print("Reframing all clips to vertical (smart crop)...")
    reframed = reframe_all_clips(raw_clips, WORK, width, height)

    OUT.mkdir(parents=True, exist_ok=True)
    for rank, path in zip(ranks, reframed):
        dest = OUT / f"clip-{rank}-nocaption.mp4"
        shutil.copy2(path, dest)
        print(f"  -> {dest}")

    shutil.rmtree(WORK, ignore_errors=True)
    print(f"\nDone: {len(reframed)} uncaptioned clips in {OUT}")


if __name__ == "__main__":
    main()
