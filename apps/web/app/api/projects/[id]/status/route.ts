import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";

// GET /api/projects/:id/status — lightweight status poll endpoint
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

  const { data, error } = await supabase
    .from("projects")
    .select("status, error_message, started_at, completed_at, created_at")
    .eq("id", id)
    .single();

  if (error || !data) {
    return NextResponse.json({ error: "Project not found" }, { status: 404 });
  }

  // Calculate queue position for pending projects
  let queue_position: number | undefined;
  if (data.status === "pending") {
    const { count } = await supabase
      .from("projects")
      .select("id", { count: "exact", head: true })
      .eq("status", "pending")
      .not("started_at", "is", null)
      .lt("created_at", data.created_at);
    queue_position = (count ?? 0) + 1;
  }

  return NextResponse.json({ ...data, queue_position });
}
