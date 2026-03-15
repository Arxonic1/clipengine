"use client";

import { useEffect, useState } from "react";
import { Progress } from "@/components/ui/progress";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Loader2, Clock } from "lucide-react";
import type { Project } from "@/lib/types";
import { PROJECT_STATUS_LABELS, PROJECT_STATUS_PROGRESS } from "@/lib/types";

const STAGE_DESCRIPTIONS: Record<string, string> = {
  pending: "Your video is in the queue. Processing will start shortly.",
  downloading: "Fetching the source video file...",
  extracting_audio: "Separating the audio track for transcription...",
  transcribing: "Converting speech to text with word-level timestamps. This is the longest step.",
  analyzing: "AI is finding the best clip-worthy moments in your transcript...",
  clipping: "Cutting raw clip segments from the source video...",
  reframing: "Converting clips to vertical format (9:16) with smart speaker tracking...",
  captioning: "Burning styled captions onto each clip...",
  uploading: "Uploading final clips. Almost done!",
};

export function ProcessingStatus({ project }: { project: Project }) {
  const progress = PROJECT_STATUS_PROGRESS[project.status];
  const label = PROJECT_STATUS_LABELS[project.status];
  const description = STAGE_DESCRIPTIONS[project.status] || "";
  const [queuePosition, setQueuePosition] = useState<number | null>(null);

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

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base flex items-center gap-2">
          <Loader2 className="h-4 w-4 animate-spin" />
          Processing your video
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <Progress value={progress} />
        <div className="space-y-1">
          <p className="text-sm font-medium">{label}...</p>
          {description && (
            <p className="text-xs text-muted-foreground">{description}</p>
          )}
        </div>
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
