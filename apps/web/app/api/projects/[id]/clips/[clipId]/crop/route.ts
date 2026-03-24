import { NextRequest, NextResponse } from "next/server";
import { getProject, getClip, updateClip } from "@/lib/db";

// PATCH /api/projects/:id/clips/:clipId/crop — set manual crop position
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

  const clip = getClip(clipId, id);
  if (!clip) {
    return NextResponse.json({ error: "Clip not found" }, { status: 404 });
  }

  const updatedClip = updateClip(clipId, {
    crop_x,
    status: "pending",
  });

  return NextResponse.json({ clip: updatedClip });
}
