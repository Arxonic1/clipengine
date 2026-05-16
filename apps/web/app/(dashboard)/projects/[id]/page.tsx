"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams, useRouter } from "next/navigation";
import { ProcessingStatus } from "@/components/processing-status";
import { ClipCard } from "@/components/clip-card";
import { ThreadView } from "@/components/thread-view";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { STATUS_POLL_INTERVAL_MS } from "@/lib/constants";
import { humanizeError } from "@/lib/errors";
import type { Project, ClipWithUrl, ThreadData } from "@/lib/types";
import { PROJECT_STATUS_LABELS } from "@/lib/types";
import { RefreshCw, Trash2, ArrowLeft, Download } from "lucide-react";
import Link from "next/link";

export default function ProjectDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [project, setProject] = useState<Project | null>(null);
  const [clips, setClips] = useState<ClipWithUrl[]>([]);
  const [thread, setThread] = useState<ThreadData | null>(null);
  const [loading, setLoading] = useState(true);
  const [retrying, setRetrying] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const fetchProject = useCallback(async () => {
    const res = await fetch(`/api/projects/${id}`);
    if (res.ok) {
      const data = await res.json();
      setProject(data.project);
      return data.project;
    }
    return null;
  }, [id]);

  const fetchClips = useCallback(async () => {
    const res = await fetch(`/api/projects/${id}/clips`);
    if (res.ok) {
      const data = await res.json();
      setClips(data.clips);
    }
  }, [id]);

  const fetchThread = useCallback(async () => {
    const res = await fetch(`/api/projects/${id}/thread`);
    if (res.ok) {
      const data = await res.json();
      setThread(data.thread);
    }
  }, [id]);

  useEffect(() => {
    let interval: ReturnType<typeof setInterval>;

    async function init() {
      const proj = await fetchProject();
      setLoading(false);

      if (proj && proj.status !== "completed" && proj.status !== "failed") {
        interval = setInterval(async () => {
          const updated = await fetchProject();
          if (updated?.status === "completed") {
            clearInterval(interval);
            await fetchClips();
            await fetchThread();
          } else if (updated?.status === "failed") {
            clearInterval(interval);
          }
        }, STATUS_POLL_INTERVAL_MS);
      } else if (proj?.status === "completed") {
        await fetchClips();
        await fetchThread();
      }
    }

    init();
    return () => clearInterval(interval);
  }, [fetchProject, fetchClips, fetchThread]);

  async function handleRetry() {
    setRetrying(true);
    try {
      const res = await fetch(`/api/projects/${id}`, { method: "PATCH" });
      if (res.ok) {
        await fetchProject();
        window.location.reload();
      }
    } finally {
      setRetrying(false);
    }
  }

  async function handleDelete() {
    if (!confirm("Delete this project and all its clips? This cannot be undone.")) return;
    setDeleting(true);
    try {
      const res = await fetch(`/api/projects/${id}`, { method: "DELETE" });
      if (res.ok) {
        router.push("/dashboard");
      }
    } finally {
      setDeleting(false);
    }
  }

  async function handleDownloadAll() {
    setDownloading(true);
    try {
      const res = await fetch(`/api/projects/${id}/export`);
      if (!res.ok) return;
      const data = await res.json();
      for (const clip of data.clips) {
        if (clip.url) {
          const a = document.createElement("a");
          a.href = clip.url;
          a.download = clip.filename;
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          await new Promise((r) => setTimeout(r, 500));
        }
      }
    } finally {
      setDownloading(false);
    }
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-96" />
        <Skeleton className="h-48 w-full" />
      </div>
    );
  }

  if (!project) {
    return <p className="text-muted-foreground">Project not found.</p>;
  }

  const isProcessing =
    project.status !== "completed" && project.status !== "failed";

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <Link
          href="/dashboard"
          className="text-sm text-muted-foreground hover:text-foreground mb-2 inline-flex items-center gap-1"
        >
          <ArrowLeft className="h-3 w-3" />
          Back to projects
        </Link>
        <div className="flex items-center justify-between gap-3 mt-2">
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold tracking-tight">
              {project.title}
            </h1>
            <Badge variant={project.status === "failed" ? "destructive" : "secondary"}>
              {PROJECT_STATUS_LABELS[project.status]}
            </Badge>
          </div>
          <div className="flex gap-2">
            {project.status === "failed" && (
              <Button
                variant="outline"
                size="sm"
                onClick={handleRetry}
                disabled={retrying}
              >
                <RefreshCw className={`mr-2 h-3 w-3 ${retrying ? "animate-spin" : ""}`} />
                {retrying ? "Retrying..." : "Retry"}
              </Button>
            )}
            {(project.status === "failed" || project.status === "completed" || project.status === "pending") && (
              <Button
                variant="ghost"
                size="sm"
                onClick={handleDelete}
                disabled={deleting}
                className="text-destructive hover:text-destructive"
              >
                <Trash2 className="mr-2 h-3 w-3" />
                {deleting ? "Deleting..." : "Delete"}
              </Button>
            )}
          </div>
        </div>
        <p className="text-sm text-muted-foreground mt-1">
          {project.source_filename}
          {project.source_duration_seconds &&
            ` \u00b7 ${Math.round(project.source_duration_seconds / 60)} min`}
        </p>
      </div>

      {isProcessing && <ProcessingStatus project={project} />}

      {/* Failed state */}
      {project.status === "failed" && project.error_message && (
        <div className="rounded-lg border border-destructive/50 bg-destructive/10 p-4 space-y-3">
          <p className="text-sm font-medium text-destructive">
            Processing failed
          </p>
          <p className="text-sm text-foreground">
            {humanizeError(project.error_message)}
          </p>
          <details className="text-xs text-muted-foreground">
            <summary className="cursor-pointer hover:text-foreground">
              Technical details
            </summary>
            <pre className="mt-2 whitespace-pre-wrap break-all bg-muted p-2 rounded text-xs">
              {project.error_message}
            </pre>
          </details>
        </div>
      )}

      {/* Completed clips */}
      {project.status === "completed" && clips.length > 0 && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-semibold">
              Generated Clips ({clips.length})
            </h2>
            <Button
              variant="outline"
              size="sm"
              onClick={handleDownloadAll}
              disabled={downloading}
            >
              <Download className="mr-2 h-3 w-3" />
              {downloading ? "Downloading..." : "Download All"}
            </Button>
          </div>
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {clips.map((clip) => (
              <ClipCard key={clip.id} clip={clip} />
            ))}
          </div>
        </div>
      )}

      {project.status === "completed" && clips.length === 0 && (
        <p className="text-muted-foreground">
          No clips were generated for this video. The AI couldn&apos;t find
          strong standalone moments.
        </p>
      )}

      {/* Generated X thread */}
      {project.status === "completed" && thread && thread.posts.length > 0 && (
        <ThreadView thread={thread} />
      )}
    </div>
  );
}
