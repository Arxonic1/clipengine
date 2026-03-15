import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { FileVideo, Clock, CheckCircle, XCircle, Loader2 } from "lucide-react";
import type { Project } from "@/lib/types";
import { PROJECT_STATUS_LABELS } from "@/lib/types";

function StatusIcon({ status }: { status: Project["status"] }) {
  switch (status) {
    case "completed":
      return <CheckCircle className="h-4 w-4 text-green-600" />;
    case "failed":
      return <XCircle className="h-4 w-4 text-destructive" />;
    case "pending":
      return <Clock className="h-4 w-4 text-muted-foreground" />;
    default:
      return <Loader2 className="h-4 w-4 animate-spin text-primary" />;
  }
}

export function ProjectCard({ project }: { project: Project }) {
  return (
    <Link href={`/projects/${project.id}`}>
      <Card className="transition-shadow hover:shadow-md cursor-pointer">
        <CardHeader>
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-2">
              <FileVideo className="h-5 w-5 text-muted-foreground" />
              <CardTitle className="text-base">{project.title}</CardTitle>
            </div>
            <Badge
              variant={
                project.status === "failed"
                  ? "destructive"
                  : project.status === "completed"
                  ? "default"
                  : "secondary"
              }
              className="flex items-center gap-1"
            >
              <StatusIcon status={project.status} />
              {PROJECT_STATUS_LABELS[project.status]}
            </Badge>
          </div>
          <CardDescription className="text-xs">
            {project.source_filename}
            {project.source_duration_seconds &&
              ` · ${Math.round(project.source_duration_seconds / 60)} min`}
            {" · "}
            {new Date(project.created_at).toLocaleDateString()}
          </CardDescription>
        </CardHeader>
      </Card>
    </Link>
  );
}
