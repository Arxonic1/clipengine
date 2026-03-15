import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


class Config:
    # Supabase
    SUPABASE_URL: str = os.environ["SUPABASE_URL"]
    SUPABASE_SERVICE_ROLE_KEY: str = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    STORAGE_BUCKET: str = "clipengine"

    # Venice AI (transcription + analysis)
    VENICE_API_KEY: str = os.environ["VENICE_API_KEY"]
    VENICE_BASE_URL: str = os.getenv("VENICE_BASE_URL", "https://api.venice.ai/api/v1")

    # Uploads (local disk — shared with Next.js)
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "/tmp/clipengine-uploads")

    # Processing
    TEMP_DIR: Path = Path(os.getenv("TEMP_DIR", "/tmp/clipengine"))
    MAX_VIDEO_DURATION_SECONDS: int = int(os.getenv("MAX_VIDEO_DURATION_SECONDS", "7200"))
    MAX_CLIPS_PER_PROJECT: int = int(os.getenv("MAX_CLIPS_PER_PROJECT", "15"))
    POLL_INTERVAL_SECONDS: int = int(os.getenv("POLL_INTERVAL_SECONDS", "2"))

    # FFmpeg
    FFMPEG_PATH: str = os.getenv("FFMPEG_PATH", "ffmpeg")
    FFPROBE_PATH: str = os.getenv("FFPROBE_PATH", "ffprobe")


config = Config()
