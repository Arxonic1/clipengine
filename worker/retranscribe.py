"""Re-transcribe a project with the fixed Venice timestamp parser.

The original transcript was parsed before the `timestamps.segment` fix and
has no usable timing. This extracts audio from the saved source, re-runs
transcription (now producing fine-grained segments + synthesized word
timings), and replaces the transcript row in the DB.

Usage: python retranscribe.py [project_id]
"""

import sys
import sqlite3
from pathlib import Path

from pipeline.audio import extract_audio
from pipeline.transcriber import transcribe_audio
from db import save_transcript

DEFAULT_PROJECT = "3d0a15ff-67e3-442d-80c3-96841a54e4a0"
ROOT = Path("/Users/daniel./Projects/clipengine")
SOURCE = ROOT / "uploads/local-user/3a91a97c-871c-4a4c-93d3-3b82d5a473d9/source/ngBraLDqzdI.mp4"
WORK = Path("/tmp/clipengine-retranscribe")
DB = ROOT / "data/clipengine.db"


def main() -> None:
    project_id = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PROJECT
    WORK.mkdir(parents=True, exist_ok=True)

    print("Extracting audio...")
    audio = extract_audio(SOURCE, WORK)

    print("Transcribing (fixed parser)...")
    data = transcribe_audio(audio)
    seg_words = sum(len(s.get("words", [])) for s in data["segments"])
    print(
        f"Transcript: {len(data['segments'])} segments, "
        f"{seg_words} word entries, {data['word_count']} words"
    )

    conn = sqlite3.connect(str(DB))
    conn.execute("DELETE FROM transcripts WHERE project_id = ?", [project_id])
    conn.commit()
    save_transcript(project_id, data)
    print(f"Transcript replaced for project {project_id}")


if __name__ == "__main__":
    main()
