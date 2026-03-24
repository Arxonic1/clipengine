import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { FileVideo, Clock, CheckCircle, XCircle, Loader2, ArrowRight } from "lucide-react";
import type { Project } from "@/lib/types";
import { PROJECT_STATUS_LABELS } from "@/lib/types";

function StatusIcon({ status }: { status: Project["status"] }) {
  switch (status) {
    case "completed":
      return <CheckCircle className="h-4 w-4 text-green-500" />;
    case "failed":
      return <XCircle className="h-4 w-4 text-destructive" />;
    case "pending":
      return <Clock className="h-4 w-4 text-muted-foreground" />;
    default:
      return <Loader2 className="h-4 w-4 animate-spin text-blue-500" />;
  }
}

export function ProjectCard({ project }: { project: Project }) {
  return (
    <Link href={`/projects/${project.id}`}>
      <Card className="transition-all hover:shadow-md hover:border-primary/30 cursor-pointer group">
        <CardHeader className="pb-4">
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-muted">
                <FileVideo className="h-4 w-4 text-muted-foreground" />
              </div>
              <CardTitle className="text-sm leading-tight truncate">{project.title}</CardTitle>
            </div>
            <Badge
              variant={
                project.status === "failed"
                  ? "destructive"
                  : project.status === "completed"
                  ? "default"
                  : "secondary"
              }
              className="flex items-center gap-1 shrink-0"
            >
              <StatusIcon status={project.status} />
              {PROJECT_STATUS_LABELS[project.status]}
            </Badge>
          </div>
          <div className="flex items-center justify-between mt-2">
            <CardDescription className="text-xs">
              {project.source_filename}
              {project.source_duration_seconds &&
                ` \u00b7 ${Math.round(project.source_duration_seconds / 60)} min`}
              {" \u00b7 "}
              {new Date(project.created_at).toLocaleDateString()}
            </CardDescription>
            <ArrowRight className="h-3.5 w-3.5 text-muted-foreground opacity-0 group-hover:opacity-100 transition-opacity" />
          </div>
        </CardHeader>
      </Card>
    </Link>
  );
}
