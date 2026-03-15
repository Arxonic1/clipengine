// File upload constraints
export const MAX_FILE_SIZE_BYTES = 2 * 1024 * 1024 * 1024; // 2GB
export const MAX_FILE_SIZE_LABEL = "2GB";
export const ALLOWED_VIDEO_TYPES = [
  "video/mp4",
  "video/quicktime",
  "video/webm",
  "video/x-msvideo",
  "video/x-matroska",
];
export const ALLOWED_EXTENSIONS = [".mp4", ".mov", ".webm", ".avi", ".mkv"];

// Polling
export const STATUS_POLL_INTERVAL_MS = 3000;

// Storage
export const STORAGE_BUCKET = "clipengine";
