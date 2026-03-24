import { NextResponse } from "next/server";
import { getProject, getDb } from "@/lib/db";

// GET /api/projects/:id/status — lightweight status poll endpoint
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const project = getProject(id);

  if (!project) {
    return NextResponse.json({ error: "Project not found" }, { status: 404 });
  }

  // Calculate queue position for pending projects
  let queue_position: number | undefined;
  if (project.status === "pending") {
    const db = getDb();
    const row = db
      .prepare(
        "SELECT COUNT(*) as count FROM projects WHERE status = 'pending' AND started_at IS NOT NULL AND created_at < ?"
      )
      .get(project.created_at) as { count: number };
    queue_position = (row?.count ?? 0) + 1;
  }

  return NextResponse.json({
    status: project.status,
    error_message: project.error_message,
    started_at: project.started_at,
    completed_at: project.completed_at,
    queue_position,
  });
}
