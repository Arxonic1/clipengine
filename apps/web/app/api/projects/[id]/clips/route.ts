import { NextResponse } from "next/server";
import { getProject, getClipsByProject } from "@/lib/db";
import type { ClipWithUrl } from "@/lib/types";

// GET /api/projects/:id/clips — get clips with local file URLs
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const project = getProject(id);

  if (!project) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const clips = getClipsByProject(id, "completed") as Array<Record<string, unknown>>;

  // Map storage paths to local file URLs
  const clipsWithUrls: ClipWithUrl[] = (clips || []).map((clip) => {
    let video_url: string | null = null;
    let thumbnail_url: string | null = null;

    if (clip.storage_path) {
      video_url = `/api/files/${clip.storage_path}`;
    }
    if (clip.thumbnail_path) {
      thumbnail_url = `/api/files/${clip.thumbnail_path}`;
    }

    // Parse tags from JSON string
    let tags: string[] = [];
    if (clip.tags) {
      try {
        tags = JSON.parse(clip.tags as string);
      } catch {
        tags = [];
      }
    }

    return { ...clip, video_url, thumbnail_url, tags } as unknown as ClipWithUrl;
  });

  return NextResponse.json({ clips: clipsWithUrls });
}
