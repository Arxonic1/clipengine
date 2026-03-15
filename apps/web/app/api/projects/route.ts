import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";

// GET /api/projects — list user's projects
export async function GET() {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const { data: projects, error } = await supabase
    .from("projects")
    .select("*")
    .order("created_at", { ascending: false });

  if (error) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }

  return NextResponse.json({ projects });
}

// POST /api/projects — create a new project (before upload)
export async function POST(request: NextRequest) {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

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

  // Rate limit: max 10 pending projects per user
  const { count } = await supabase
    .from("projects")
    .select("id", { count: "exact", head: true })
    .eq("status", "pending");

  if (count !== null && count >= 10) {
    return NextResponse.json(
      { error: "Too many pending projects. Please wait for current ones to finish." },
      { status: 429 }
    );
  }

  // Sanitise filename for storage path
  const safeName = filename.replace(/[^a-zA-Z0-9._-]/g, "_");
  const storagePath = `${user.id}/${crypto.randomUUID()}/source/${safeName}`;

  const validClipLengths = ["short", "medium", "long", "auto"];
  const validCaptionStyles = ["default", "bold_white", "neon", "minimal", "none"];

  const { data: project, error } = await supabase
    .from("projects")
    .insert({
      user_id: user.id,
      title: title.trim(),
      status: "pending",
      source_filename: filename,
      source_storage_path: storagePath,
      clip_length: validClipLengths.includes(clip_length || "") ? clip_length : "auto",
      caption_style: validCaptionStyles.includes(caption_style || "") ? caption_style : "default",
    })
    .select()
    .single();

  if (error) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }

  return NextResponse.json({ project, storage_path: storagePath });
}
