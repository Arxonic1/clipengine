import { NextRequest, NextResponse } from "next/server";
import { getProject, getClip, updateClip } from "@/lib/db";

// PATCH /api/projects/:id/clips/:clipId/trim — adjust clip start/end times
export async function PATCH(
  request: NextRequest,
  { params }: { params: Promise<{ id: string; clipId: string }> }
) {
  const { id, clipId } = await params;

  const project = getProject(id);
  if (!project) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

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

  const clip = getClip(clipId, id);
  if (!clip) {
    return NextResponse.json({ error: "Clip not found" }, { status: 404 });
  }

  const updatedClip = updateClip(clipId, {
    start_time,
    end_time,
    duration,
    status: "pending",
  });

  return NextResponse.json({ clip: updatedClip });
}
