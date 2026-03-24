import { NextRequest, NextResponse } from "next/server";
import { createProject, listProjects, countPendingProjects, LOCAL_USER_ID } from "@/lib/db";
import { randomUUID } from "crypto";

// GET /api/projects — list projects
export async function GET() {
  const projects = listProjects();
  return NextResponse.json({ projects });
}

// POST /api/projects — create a new project (before upload)
export async function POST(request: NextRequest) {
  let body: { title?: string; filename?: string; clip_length?: string; caption_style?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  const { title, filename, clip_length, caption_style } = body;

  if (!title?.trim() || !filename?.trim()) {
    return NextResponse.json(
      { error: "Title and filename are required" },
      { status: 400 }
    );
  }

  if (title.trim().length > 200) {
    return NextResponse.json(
      { error: "Title must be 200 characters or less" },
      { status: 400 }
    );
  }

  // Validate extension
  const ext = filename.split(".").pop()?.toLowerCase();
  const allowedExts = ["mp4", "mov", "webm", "avi", "mkv"];
  if (!ext || !allowedExts.includes(ext)) {
    return NextResponse.json(
      { error: `Unsupported file type. Allowed: ${allowedExts.join(", ")}` },
      { status: 400 }
    );
  }

  // Rate limit: max 10 pending projects
  const pendingCount = countPendingProjects();
  if (pendingCount >= 10) {
    return NextResponse.json(
      { error: "Too many pending projects. Please wait for current ones to finish." },
      { status: 429 }
    );
  }

  // Sanitise filename for storage path
  const safeName = filename.replace(/[^a-zA-Z0-9._-]/g, "_");
  const storagePath = `${LOCAL_USER_ID}/${randomUUID()}/source/${safeName}`;

  const project = createProject({
    title: title.trim(),
    source_filename: filename,
    source_storage_path: storagePath,
    clip_length,
    caption_style,
  });

  return NextResponse.json({ project, storage_path: storagePath });
}
