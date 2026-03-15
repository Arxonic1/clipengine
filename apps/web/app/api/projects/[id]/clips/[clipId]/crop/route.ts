import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";

// PATCH /api/projects/:id/clips/:clipId/crop — set manual crop position for vertical reframe
export async function PATCH(
  request: NextRequest,
  { params }: { params: Promise<{ id: string; clipId: string }> }
) {
  const { id, clipId } = await params;
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  // Verify project ownership
  const { data: project } = await supabase
    .from("projects")
    .select("id, user_id")
    .eq("id", id)
    .single();

  if (!project || project.user_id !== user.id) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  // Parse and validate request body
  const body = await request.json();
  const { crop_x } = body;

  if (typeof crop_x !== "number") {
    return NextResponse.json(
      { error: "crop_x must be a number" },
      { status: 400 }
    );
  }

  if (crop_x < 0 || crop_x > 1) {
    return NextResponse.json(
      { error: "crop_x must be between 0.0 and 1.0" },
      { status: 400 }
    );
  }

  // Verify clip belongs to this project
  const { data: clip } = await supabase
    .from("clips")
    .select("id, project_id")
    .eq("id", clipId)
    .eq("project_id", id)
    .single();

  if (!clip) {
    return NextResponse.json({ error: "Clip not found" }, { status: 404 });
  }

  // Update clip with new crop position and reset status to pending for re-processing
  const { data: updatedClip, error } = await supabase
    .from("clips")
    .update({
      crop_x,
      status: "pending",
    })
    .eq("id", clipId)
    .select("*")
    .single();

  if (error) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }

  return NextResponse.json({ clip: updatedClip });
}
