import { NextResponse } from "next/server";
import { getProject, updateProject } from "@/lib/db";
import { existsSync } from "fs";
import path from "path";

const UPLOAD_DIR = process.env.UPLOAD_DIR || path.join(process.cwd(), "..", "..", "uploads");

// POST /api/projects/:id/upload — confirm upload completed, mark as ready for worker
export async function POST(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const project = getProject(id);

  if (!project) {
    return NextResponse.json({ error: "Project not found" }, { status: 404 });
  }

  if (project.status !== "pending") {
    return NextResponse.json(
      { error: "Project already processing" },
      { status: 409 }
    );
  }

  // Verify the file exists on local disk
  const filePath = path.join(UPLOAD_DIR, project.source_storage_path as string);
  if (!existsSync(filePath)) {
    return NextResponse.json(
      { error: "Upload not found on disk" },
      { status: 400 }
    );
  }

  // Set started_at to signal the worker it's ready
  updateProject(id, { started_at: new Date().toISOString() });

  return NextResponse.json({ success: true });
}
