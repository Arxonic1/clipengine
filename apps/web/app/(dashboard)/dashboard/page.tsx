import Link from "next/link";
import { listProjects } from "@/lib/db";
import { ProjectCard } from "@/components/project-card";
import { Upload, Video, Scissors, Sparkles } from "lucide-react";
import type { Project } from "@/lib/types";

const btnClass =
  "inline-flex h-9 items-center justify-center gap-2 rounded-lg bg-primary px-5 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/80";

export const dynamic = "force-dynamic";

export default function DashboardPage() {
  const projects = listProjects() as Project[];
  const completedCount = projects?.filter((p) => p.status === "completed").length || 0;
  const processingCount = projects?.filter(
    (p) => p.status !== "completed" && p.status !== "failed" && p.status !== "pending"
  ).length || 0;

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Projects</h1>
          <p className="text-muted-foreground text-sm">
            Upload a video to generate short-form clips
          </p>
        </div>
        <Link href="/dashboard/new" className={btnClass}>
          <Upload className="h-4 w-4" />
          New Project
        </Link>
      </div>

      {!projects || projects.length === 0 ? (
        <div className="space-y-8">
          {/* Hero empty state */}
          <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border/60 bg-card p-16 text-center">
            <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-primary/10 mb-6">
              <Sparkles className="h-8 w-8 text-primary" />
            </div>
            <h3 className="text-xl font-semibold mb-2">Get started with ClipEngine</h3>
            <p className="text-sm text-muted-foreground max-w-md mb-6">
              Upload a long-form video and AI will find the best moments, reframe them to vertical, and add captions automatically.
            </p>
            <Link href="/dashboard/new" className={btnClass}>
              <Upload className="h-4 w-4" />
              Upload Your First Video
            </Link>
          </div>

          {/* Feature highlights */}
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border bg-card p-5">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-500/10 mb-3">
                <Scissors className="h-5 w-5 text-blue-500" />
              </div>
              <h4 className="text-sm font-semibold mb-1">Smart Clipping</h4>
              <p className="text-xs text-muted-foreground">
                AI analyzes your transcript to find the most engaging, viral-worthy moments.
              </p>
            </div>
            <div className="rounded-xl border bg-card p-5">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-purple-500/10 mb-3">
                <Video className="h-5 w-5 text-purple-500" />
              </div>
              <h4 className="text-sm font-semibold mb-1">Auto Reframe</h4>
              <p className="text-xs text-muted-foreground">
                Converts horizontal video to 9:16 vertical with smart speaker tracking.
              </p>
            </div>
            <div className="rounded-xl border bg-card p-5">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-amber-500/10 mb-3">
                <Sparkles className="h-5 w-5 text-amber-500" />
              </div>
              <h4 className="text-sm font-semibold mb-1">Styled Captions</h4>
              <p className="text-xs text-muted-foreground">
                Choose from multiple caption styles to match your brand and platform.
              </p>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-6">
          {/* Stats bar */}
          {projects.length > 0 && (
            <div className="flex gap-6 text-sm">
              <span className="text-muted-foreground">
                <span className="font-semibold text-foreground">{projects.length}</span> project{projects.length !== 1 ? "s" : ""}
              </span>
              {completedCount > 0 && (
                <span className="text-muted-foreground">
                  <span className="font-semibold text-green-500">{completedCount}</span> completed
                </span>
              )}
              {processingCount > 0 && (
                <span className="text-muted-foreground">
                  <span className="font-semibold text-blue-500">{processingCount}</span> processing
                </span>
              )}
            </div>
          )}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((project) => (
              <ProjectCard key={project.id} project={project} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
