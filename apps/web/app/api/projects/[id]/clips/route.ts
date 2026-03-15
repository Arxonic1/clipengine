import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import type { Clip, ClipWithUrl } from "@/lib/types";

// GET /api/projects/:id/clips — get clips with signed download URLs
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
    .select("id, user_id")
    .eq("id", id)
    .single();

  if (!project || project.user_id !== user.id) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const { data: clips, error } = await supabase
    .from("clips")
    .select("*")
    .eq("project_id", id)
    .eq("status", "completed")
    .order("rank", { ascending: true })
    .returns<Clip[]>();

  if (error) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }

  // Generate signed URLs for each clip (valid for 1 hour)
  const clipsWithUrls: ClipWithUrl[] = await Promise.all(
    (clips || []).map(async (clip) => {
      let video_url: string | null = null;
      let thumbnail_url: string | null = null;

      if (clip.storage_path) {
        const { data } = await supabase.storage
          .from("clipengine")
          .createSignedUrl(clip.storage_path, 3600);
        video_url = data?.signedUrl ?? null;
      }

      if (clip.thumbnail_path) {
        const { data } = await supabase.storage
          .from("clipengine")
          .createSignedUrl(clip.thumbnail_path, 3600);
        thumbnail_url = data?.signedUrl ?? null;
      }

      return { ...clip, video_url, thumbnail_url };
    })
  );

  return NextResponse.json({ clips: clipsWithUrls });
}
