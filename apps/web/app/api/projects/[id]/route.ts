import { NextResponse } from "next/server";
import { getProject, deleteProject, updateProject, getDb } from "@/lib/db";

// GET /api/projects/:id — get project detail
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const project = getProject(id);

  if (!project) {
    return NextResponse.json({ error: "Project not found" }, { status: 404 });
  }

  return NextResponse.json({ project });
}

// DELETE /api/projects/:id — delete a project
export async function DELETE(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const project = getProject(id);

  if (!project) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const deletableStatuses = ["pending", "failed", "completed"];
  if (!deletableStatuses.includes(project.status as string)) {
    return NextResponse.json(
      { error: "Cannot delete a project that is currently processing" },
      { status: 409 }
    );
  }

  deleteProject(id);
  return NextResponse.json({ success: true });
}

// PATCH /api/projects/:id — retry a failed project
export async function PATCH(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const project = getProject(id);

  if (!project) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  if (project.status !== "failed") {
    return NextResponse.json(
      { error: "Only failed projects can be retried" },
      { status: 409 }
    );
  }

  // Delete old transcripts and clips for a clean retry
  const db = getDb();
  db.prepare("DELETE FROM clips WHERE project_id = ?").run(id);
  db.prepare("DELETE FROM transcripts WHERE project_id = ?").run(id);

  // Reset to pending with started_at set so worker picks it up
  updateProject(id, {
    status: "pending",
    error_message: null,
    started_at: new Date().toISOString(),
    completed_at: null,
  });

  return NextResponse.json({ success: true });
}
