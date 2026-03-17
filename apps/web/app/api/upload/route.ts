import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";

// POST /api/upload — generate a signed upload URL for direct client-to-Supabase upload
// This bypasses Vercel's 4.5MB body limit and avoids CORS issues
export async function POST(request: NextRequest) {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const { storage_path } = await request.json();

  if (!storage_path) {
    return NextResponse.json(
      { error: "storage_path is required" },
      { status: 400 }
    );
  }

  // Security: ensure the storage path starts with the user's ID
  if (!storage_path.startsWith(user.id)) {
    return NextResponse.json({ error: "Invalid storage path" }, { status: 403 });
  }

  const { data, error } = await supabase.storage
    .from("videos")
    .createSignedUploadUrl(storage_path);

  if (error) {
    return NextResponse.json({ error: error.message }, { status: 500 });
  }

  return NextResponse.json({
    signed_url: data.signedUrl,
    token: data.token,
    path: data.path,
  });
}
