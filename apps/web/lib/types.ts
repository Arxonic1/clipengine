// ============================================================
// ClipEngine – shared types used across frontend and API routes
// ============================================================

export type ProjectStatus =
  | "pending"
  | "downloading"
  | "extracting_audio"
  | "transcribing"
  | "analyzing"
  | "clipping"
  | "reframing"
  | "captioning"
  | "uploading"
  | "completed"
  | "failed";

export type ClipStatus = "pending" | "processing" | "completed" | "failed";

// ---- Database row types ----

export interface Profile {
  id: string;
  email: string | null;
  display_name: string | null;
  created_at: string;
}

export interface Project {
  id: string;
  user_id: string;
  title: string;
  status: ProjectStatus;
  error_message: string | null;
  source_filename: string;
  source_storage_path: string;
  source_duration_seconds: number | null;
  source_width: number | null;
  source_height: number | null;
  source_size_bytes: number | null;
  clip_length: "short" | "medium" | "long" | "auto";
  caption_style: "default" | "bold_white" | "neon" | "minimal" | "none";
  progress: number;
  progress_detail: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TranscriptWord {
  word: string;
  start: number;
  end: number;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
  words: TranscriptWord[];
}

export interface Transcript {
  id: string;
  project_id: string;
  full_text: string;
  segments: TranscriptSegment[];
  language: string | null;
  duration_seconds: number | null;
  word_count: number | null;
  created_at: string;
}

export interface Clip {
  id: string;
  project_id: string;
  title: string;
  rank: number;
  score: number;
  start_time: number;
  end_time: number;
  duration: number;
  transcript_text: string;
  hook_text: string | null;
  tags: string[];
  ai_reasoning: string | null;
  storage_path: string | null;
  thumbnail_path: string | null;
  width: number;
  height: number;
  file_size_bytes: number | null;
  crop_x: number | null;
  status: ClipStatus;
  created_at: string;
}

// ---- API request/response types ----

export interface CreateProjectRequest {
  title: string;
  filename: string;
}

export interface CreateProjectResponse {
  project: Project;
  upload_url: string; // Signed URL for direct upload to Supabase Storage
}

export interface ProjectStatusResponse {
  status: ProjectStatus;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface ClipWithUrl extends Clip {
  video_url: string | null;
  thumbnail_url: string | null;
}

// ---- X thread (parsed from worker-generated x-thread.md) ----

export interface ThreadPost {
  number: number | null;
  label: string | null;
  body: string;
  charCount: number | null;
  over: boolean;
  clip: { src: string; timespan: string } | null;
}

export interface ThreadData {
  title: string;
  generated: string | null;
  posts: ThreadPost[];
}

// ---- Processing pipeline types (used by worker, defined here for reference) ----

export interface CandidateClip {
  start_time: number;
  end_time: number;
  score: number;
  title: string;
  hook_text: string;
  transcript_text: string;
  tags: string[];
  reasoning: string;
}

// Labels for the UI status display
export const PROJECT_STATUS_LABELS: Record<ProjectStatus, string> = {
  pending: "Queued",
  downloading: "Downloading video",
  extracting_audio: "Extracting audio",
  transcribing: "Transcribing",
  analyzing: "Finding best moments",
  clipping: "Cutting clips",
  reframing: "Reframing to vertical",
  captioning: "Adding captions",
  uploading: "Finalizing",
  completed: "Complete",
  failed: "Failed",
};

// Rough progress percentage for each stage (for progress bar)
export const PROJECT_STATUS_PROGRESS: Record<ProjectStatus, number> = {
  pending: 0,
  downloading: 5,
  extracting_audio: 10,
  transcribing: 25,
  analyzing: 45,
  clipping: 60,
  reframing: 75,
  captioning: 85,
  uploading: 95,
  completed: 100,
  failed: 0,
};
