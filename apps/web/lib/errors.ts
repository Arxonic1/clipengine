/**
 * Maps raw worker error messages to human-friendly descriptions.
 */

const ERROR_PATTERNS: [RegExp, string][] = [
  [/Source file not found/i, "The uploaded video file could not be found. Please try uploading again."],
  [/Video is \d+ minutes.*Maximum is/i, "This video is too long. Please upload a shorter video."],
  [/Transcription produced no segments/i, "Could not detect any speech in this video. Make sure the audio is clear and contains spoken content."],
  [/Venice transcription.*timed out/i, "Transcription took too long. Try uploading a shorter video or one with clearer audio."],
  [/Venice transcription failed/i, "Speech-to-text service encountered an error. Please try again in a few minutes."],
  [/No interesting chunks found/i, "The AI couldn't find strong clip-worthy moments. This can happen with very technical or repetitive content."],
  [/Could not extract JSON/i, "AI analysis returned an unexpected response. Please retry — this is usually a temporary issue."],
  [/FFmpeg.*failed/i, "Video processing failed. The file may be corrupted or in an unsupported format."],
  [/caption burn/i, "Caption rendering failed on one or more clips. Retrying usually fixes this."],
  [/chat\/completions/i, "AI analysis service is temporarily unavailable. Please retry in a few minutes."],
  [/connection.*refused|connect.*error/i, "Could not reach an external service. Please check your connection and retry."],
  [/rate limit|429/i, "Hit an API rate limit. Please wait a minute and retry."],
];

export function humanizeError(rawError: string): string {
  for (const [pattern, message] of ERROR_PATTERNS) {
    if (pattern.test(rawError)) {
      return message;
    }
  }
  // Default fallback
  return "Something went wrong during processing. You can retry or upload a new video.";
}
