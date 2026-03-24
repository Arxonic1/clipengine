"use client";

import { useEffect, useState, useRef } from "react";
import { Progress } from "@/components/ui/progress";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Loader2, Clock, CheckCircle, AlertTriangle } from "lucide-react";
import type { Project, ProjectStatus } from "@/lib/types";
import { PROJECT_STATUS_LABELS } from "@/lib/types";

const STAGE_DESCRIPTIONS: Record<string, string> = {
  pending: "Your video is in the queue. Processing will start shortly.",
  downloading: "Fetching the source video file...",
  extracting_audio: "Separating the audio track for transcription...",
  transcribing: "Converting speech to text with word-level timestamps. This is the longest step.",
  analyzing: "AI is finding the best clip-worthy moments in your transcript...",
  clipping: "Cutting raw clip segments from the source video...",
  reframing: "Converting clips to vertical format (9:16) with smart speaker tracking...",
  captioning: "Burning styled captions onto each clip...",
  uploading: "Saving final clips. Almost done!",
};

// Pipeline stages in order (for the step indicators)
const PIPELINE_STAGES: { key: ProjectStatus; label: string }[] = [
  { key: "downloading", label: "Download" },
  { key: "extracting_audio", label: "Audio" },
  { key: "transcribing", label: "Transcribe" },
  { key: "analyzing", label: "Analyze" },
  { key: "clipping", label: "Clip" },
  { key: "reframing", label: "Reframe" },
  { key: "captioning", label: "Caption" },
  { key: "uploading", label: "Save" },
];

// Stall thresholds in seconds
// Worker sends a heartbeat every 30s, so missing 3+ means something is wrong
const STALL_WARNING_SECONDS = 90;  // 1.5 min — show yellow warning
const STALL_CRITICAL_SECONDS = 180; // 3 min — show red alert (worker likely crashed)

function getStageIndex(status: ProjectStatus): number {
  return PIPELINE_STAGES.findIndex((s) => s.key === status);
}

/** Returns how many seconds since the project was last updated. */
function getSecondsSinceUpdate(updatedAt: string): number {
  const updated = new Date(updatedAt + "Z"); // SQLite stores UTC without Z
  const now = new Date();
  return Math.max(0, Math.floor((now.getTime() - updated.getTime()) / 1000));
}

type StallLevel = "none" | "warning" | "critical";

export function ProcessingStatus({ project }: { project: Project }) {
  const progress = project.progress ?? 0;
  const label = PROJECT_STATUS_LABELS[project.status];
  const description = STAGE_DESCRIPTIONS[project.status] || "";
  const [queuePosition, setQueuePosition] = useState<number | null>(null);
  const [stallLevel, setStallLevel] = useState<StallLevel>("none");
  const [stallSeconds, setStallSeconds] = useState(0);
  const currentStageIdx = getStageIndex(project.status);

  // Track last-seen progress to detect stalls
  const lastProgressRef = useRef(progress);
  const lastChangeTimeRef = useRef(Date.now());

  useEffect(() => {
    // If progress or status changed, reset the stall timer
    if (progress !== lastProgressRef.current) {
      lastProgressRef.current = progress;
      lastChangeTimeRef.current = Date.now();
      setStallLevel("none");
      setStallSeconds(0);
    }
  }, [progress, project.status]);

  // Check for stalls every 10 seconds
  useEffect(() => {
    if (project.status === "pending" || project.status === "completed" || project.status === "failed") {
      setStallLevel("none");
      return;
    }

    const interval = setInterval(() => {
      // Use both updated_at from DB and local tracking
      const dbStaleness = getSecondsSinceUpdate(project.updated_at);
      const localStaleness = Math.floor((Date.now() - lastChangeTimeRef.current) / 1000);
      const staleSec = Math.max(dbStaleness, localStaleness);

      setStallSeconds(staleSec);

      if (staleSec >= STALL_CRITICAL_SECONDS) {
        setStallLevel("critical");
      } else if (staleSec >= STALL_WARNING_SECONDS) {
        setStallLevel("warning");
      } else {
        setStallLevel("none");
      }
    }, 10_000);

    return () => clearInterval(interval);
  }, [project.status, project.updated_at]);

  // Queue position polling for pending
  useEffect(() => {
    if (project.status !== "pending") {
      setQueuePosition(null);
      return;
    }

    async function fetchQueue() {
      try {
        const res = await fetch(`/api/projects/${project.id}/status`);
        if (res.ok) {
          const data = await res.json();
          if (data.queue_position !== undefined) {
            setQueuePosition(data.queue_position);
          }
        }
      } catch {}
    }

    fetchQueue();
    const interval = setInterval(fetchQueue, 5000);
    return () => clearInterval(interval);
  }, [project.id, project.status]);

  function formatStallTime(seconds: number): string {
    if (seconds < 60) return `${seconds}s`;
    const min = Math.floor(seconds / 60);
    const sec = seconds % 60;
    return sec > 0 ? `${min}m ${sec}s` : `${min}m`;
  }

  return (
    <Card className={stallLevel === "critical" ? "border-destructive/50" : stallLevel === "warning" ? "border-yellow-500/50" : ""}>
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-base flex items-center gap-2">
            {stallLevel !== "none" ? (
              <AlertTriangle className={`h-4 w-4 ${stallLevel === "critical" ? "text-destructive" : "text-yellow-500"}`} />
            ) : (
              <Loader2 className="h-4 w-4 animate-spin" />
            )}
            {stallLevel === "critical"
              ? "Processing appears stuck"
              : stallLevel === "warning"
                ? "Processing is taking longer than expected"
                : "Processing your video"}
          </CardTitle>
          <span className={`text-2xl font-bold tabular-nums ${stallLevel === "critical" ? "text-destructive" : stallLevel === "warning" ? "text-yellow-500" : "text-primary"}`}>
            {progress}%
          </span>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Stall warnings */}
        {stallLevel === "critical" && (
          <div className="rounded-lg bg-destructive/10 border border-destructive/30 p-3 space-y-1.5">
            <p className="text-sm font-medium text-destructive">
              No progress for {formatStallTime(stallSeconds)}
            </p>
            <p className="text-xs text-muted-foreground">
              The worker may have crashed or lost connection. Check that the worker process is running, or delete this project and try again.
            </p>
          </div>
        )}

        {stallLevel === "warning" && (
          <div className="rounded-lg bg-yellow-500/10 border border-yellow-500/30 p-3 space-y-1">
            <p className="text-sm font-medium text-yellow-600 dark:text-yellow-400">
              No progress for {formatStallTime(stallSeconds)}
            </p>
            <p className="text-xs text-muted-foreground">
              {project.status === "transcribing"
                ? "Transcription can be slow for long videos — this may be normal."
                : "This stage is taking longer than usual. It may still be working."}
            </p>
          </div>
        )}

        {/* Progress bar */}
        <Progress value={progress} className={stallLevel === "critical" ? "[&>div]:bg-destructive" : stallLevel === "warning" ? "[&>div]:bg-yellow-500" : ""} />

        {/* Current stage info */}
        <div className="space-y-1">
          <p className="text-sm font-medium">{label}...</p>
          {project.progress_detail && (
            <p className="text-xs font-medium text-primary/80">
              {project.progress_detail}
            </p>
          )}
          {stallLevel === "none" && description && (
            <p className="text-xs text-muted-foreground">{description}</p>
          )}
        </div>

        {/* Pipeline step indicators */}
        <div className="flex items-center gap-1 pt-1">
          {PIPELINE_STAGES.map((stage, idx) => {
            const isDone = idx < currentStageIdx;
            const isCurrent = idx === currentStageIdx;
            return (
              <div key={stage.key} className="flex-1 flex flex-col items-center gap-1">
                <div
                  className={`h-1.5 w-full rounded-full transition-colors ${
                    isDone
                      ? "bg-primary"
                      : isCurrent
                        ? stallLevel === "critical"
                          ? "bg-destructive/50"
                          : stallLevel === "warning"
                            ? "bg-yellow-500/50"
                            : "bg-primary/50"
                        : "bg-muted"
                  }`}
                />
                <span
                  className={`text-[10px] leading-none transition-colors ${
                    isDone
                      ? "text-primary font-medium"
                      : isCurrent
                        ? "text-foreground font-medium"
                        : "text-muted-foreground/60"
                  }`}
                >
                  {isDone ? (
                    <span className="flex items-center gap-0.5">
                      <CheckCircle className="h-2.5 w-2.5" />
                      {stage.label}
                    </span>
                  ) : (
                    stage.label
                  )}
                </span>
              </div>
            );
          })}
        </div>

        {/* Queue position */}
        {project.status === "pending" && queuePosition !== null && queuePosition > 0 && (
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <Clock className="h-3 w-3" />
            <span>
              {queuePosition === 1
                ? "You're next in the queue"
                : `Position ${queuePosition} in queue`}
            </span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
