import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import type { Clip } from "@/lib/types";

// GET /api/projects/:id/export — return all clip download URLs for batch export
export async function GET(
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

  // Verify project ownership
  const { data: project } = await supabase
    .from("projects")
    .select("id, user_id, title")
    .eq("id", id)
    .single();

  if (!project || project.user_id !== user.id) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const { data: clips } = await supabase
    .from("clips")
    .select("id, title, rank, storage_path")
    .eq("project_id", id)
    .eq("status", "completed")
    .order("rank", { ascending: true })
    .returns<Pick<Clip, "id" | "title" | "rank" | "storage_path">[]>();

  if (!clips || clips.length === 0) {
    return NextResponse.json({ error: "No clips to export" }, { status: 404 });
  }

  // Generate signed URLs (valid for 1 hour)
  const downloads = await Promise.all(
    clips.map(async (clip) => {
      let url: string | null = null;
      if (clip.storage_path) {
        const { data } = await supabase.storage
          .from("clipengine")
          .createSignedUrl(clip.storage_path, 3600);
        url = data?.signedUrl ?? null;
      }
      return {
        filename: `${clip.rank}-${clip.title.replace(/[^a-zA-Z0-9 -]/g, "").trim()}.mp4`,
        url,
      };
    })
  );

  return NextResponse.json({
    project_title: project.title,
    clips: downloads.filter((d) => d.url),
  });
}
