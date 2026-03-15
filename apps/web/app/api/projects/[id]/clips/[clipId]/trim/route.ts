import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";

// PATCH /api/projects/:id/clips/:clipId/trim — adjust clip start/end times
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
  const { start_time, end_time } = body;

  if (typeof start_time !== "number" || typeof end_time !== "number") {
    return NextResponse.json(
      { error: "start_time and end_time must be numbers" },
      { status: 400 }
    );
  }

  if (end_time <= start_time) {
    return NextResponse.json(
      { error: "end_time must be greater than start_time" },
      { status: 400 }
    );
  }

  const duration = end_time - start_time;

  if (duration < 5 || duration > 120) {
    return NextResponse.json(
      { error: "Clip duration must be between 5 and 120 seconds" },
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

  // Update clip with new times and reset status to pending for re-processing
  const { data: updatedClip, error } = await supabase
    .from("clips")
    .update({
      start_time,
      end_time,
      duration,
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
