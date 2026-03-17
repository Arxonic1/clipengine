import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";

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

  // Verify the file exists in Supabase Storage
  const { data: fileList, error: listError } = await supabase.storage
    .from("videos")
    .list(project.source_storage_path.split("/").slice(0, -1).join("/"));

  const filename = project.source_storage_path.split("/").pop();
  const fileExists = fileList?.some((f: { name: string }) => f.name === filename);

  if (listError || !fileExists) {
    return NextResponse.json(
      { error: "Upload not found in storage" },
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
