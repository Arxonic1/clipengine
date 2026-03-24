import { NextResponse } from "next/server";
import { getProject, getClipsByProject } from "@/lib/db";
import type { Clip } from "@/lib/types";

// GET /api/projects/:id/export — return all clip download URLs for batch export
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const project = getProject(id);

  if (!project) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const clips = getClipsByProject(id, "completed") as Pick<Clip, "id" | "title" | "rank" | "storage_path">[];

  if (!clips || clips.length === 0) {
    return NextResponse.json({ error: "No clips to export" }, { status: 404 });
  }

  const downloads = clips.map((clip) => ({
    filename: `${clip.rank}-${clip.title.replace(/[^a-zA-Z0-9 -]/g, "").trim()}.mp4`,
    url: clip.storage_path ? `/api/files/${clip.storage_path}` : null,
  }));

  return NextResponse.json({
    project_title: project.title,
    clips: downloads.filter((d) => d.url),
  });
}
