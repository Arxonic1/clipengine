"""One-off: regenerate the 13 project clips in ORIGINAL 16:9 landscape.

Cut stage only — no reframe to vertical, no captions, no transcription,
no analysis. Reuses the saved source video + saved per-clip cut times.
Zero Venice cost. Output is source-resolution (1920x1080).
"""

import sqlite3
import shutil
from pathlib import Path

from pipeline.clipper import cut_clip
from pipeline.audio import get_video_metadata

PROJECT = "3d0a15ff-67e3-442d-80c3-96841a54e4a0"
ROOT = Path("/Users/daniel./Projects/clipengine")
SOURCE = ROOT / "uploads/local-user/3a91a97c-871c-4a4c-93d3-3b82d5a473d9/source/ngBraLDqzdI.mp4"
OUT = ROOT / "uploads/local-user" / PROJECT / "clips-landscape"
WORK = Path("/tmp/clipengine-landscape")
DB = ROOT / "data/clipengine.db"


def main() -> None:
    conn = sqlite3.connect(str(DB))
    rows = conn.execute(
        "SELECT rank, start_time, end_time FROM clips "
        "WHERE project_id = ? ORDER BY rank",
        [PROJECT],
    ).fetchall()
    print(f"{len(rows)} clips to regenerate (16:9 landscape)")

    meta = get_video_metadata(SOURCE)
    duration = meta["duration"]

    WORK.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    for rank, start, end in rows:
        print(f"Cutting clip {rank}: {start:.0f}s -> {end:.0f}s")
        raw = cut_clip(SOURCE, WORK, rank, start, end, duration)
        dest = OUT / f"clip-{rank}-landscape.mp4"
        shutil.copy2(raw, dest)
        print(f"  -> {dest}")

    shutil.rmtree(WORK, ignore_errors=True)
    print(f"\nDone: {len(rows)} landscape clips in {OUT}")


if __name__ == "__main__":
    main()
