import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { access } from "fs/promises";
import path from "path";

const UPLOAD_DIR = process.env.UPLOAD_DIR || "/tmp/clipengine-uploads";

// POST /api/projects/:id/upload — confirm upload completed, mark as ready for worker
export async function POST(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  // Verify project belongs to user and is in expected state
  const { data: project, error: fetchError } = await supabase
    .from("projects")
    .select("*")
    .eq("id", id)
    .single();

  if (fetchError || !project) {
    return NextResponse.json({ error: "Project not found" }, { status: 404 });
  }

  if (project.user_id !== user.id) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 403 });
  }

  if (project.status !== "pending") {
    return NextResponse.json(
      { error: "Project already processing" },
      { status: 409 }
    );
  }

  // Verify the file actually exists on local disk
  const fullPath = path.join(UPLOAD_DIR, project.source_storage_path);
  try {
    await access(fullPath);
  } catch {
    return NextResponse.json(
      { error: "Upload not found on disk" },
      { status: 400 }
    );
  }

  // Set started_at to signal the worker it's ready
  const { error: updateError } = await supabase
    .from("projects")
    .update({ started_at: new Date().toISOString() })
    .eq("id", id);

  if (updateError) {
    return NextResponse.json({ error: updateError.message }, { status: 500 });
  }

  return NextResponse.json({ success: true });
}
