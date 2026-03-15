import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { spawn } from "child_process";
import { mkdir } from "fs/promises";
import path from "path";

const UPLOAD_DIR = process.env.UPLOAD_DIR || "/tmp/clipengine-uploads";

// POST /api/import-youtube — import a video from YouTube URL
export async function POST(request: NextRequest) {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  let body: { url?: string; title?: string; clip_length?: string; caption_style?: string };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  const { url, title, clip_length, caption_style } = body;

  if (!url?.trim()) {
    return NextResponse.json({ error: "URL is required" }, { status: 400 });
  }

  // Basic YouTube URL validation
  const ytRegex = /^(https?:\/\/)?(www\.)?(youtube\.com\/(watch\?v=|shorts\/)|youtu\.be\/)/;
  if (!ytRegex.test(url.trim())) {
    return NextResponse.json(
      { error: "Please provide a valid YouTube URL" },
      { status: 400 }
    );
  }

  try {
    // First, get video info without downloading
    const info = await getVideoInfo(url.trim());

    if (!info.title) {
      return NextResponse.json(
        { error: "Could not fetch video info. Check the URL and try again." },
        { status: 400 }
      );
    }

    const projectTitle = title?.trim() || info.title;
    const filename = `${info.id || "video"}.mp4`;
    const storagePath = `${user.id}/${crypto.randomUUID()}/source/${filename}`;
    const fullPath = path.join(UPLOAD_DIR, storagePath);

    // Create directory
    await mkdir(path.dirname(fullPath), { recursive: true });

    const validClipLengths = ["short", "medium", "long", "auto"];
    const validCaptionStyles = ["default", "bold_white", "neon", "minimal", "none"];

    // Create the project in DB
    const { data: project, error: dbError } = await supabase
      .from("projects")
      .insert({
        user_id: user.id,
        title: projectTitle.slice(0, 200),
        status: "pending",
        source_filename: filename,
        source_storage_path: storagePath,
        clip_length: validClipLengths.includes(clip_length || "") ? clip_length : "auto",
        caption_style: validCaptionStyles.includes(caption_style || "") ? caption_style : "default",
      })
      .select()
      .single();

    if (dbError || !project) {
      return NextResponse.json(
        { error: dbError?.message || "Failed to create project" },
        { status: 500 }
      );
    }

    // Download video in background (don't await — let it run)
    downloadVideo(url.trim(), fullPath, project.id, supabase);

    return NextResponse.json({
      project,
      message: `Downloading "${info.title}" — this may take a few minutes.`,
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Failed to import video";
    return NextResponse.json({ error: msg }, { status: 500 });
  }
}

async function getVideoInfo(url: string): Promise<{ title: string; id: string; duration: number }> {
  return new Promise((resolve, reject) => {
    const proc = spawn("yt-dlp", [
      "--print", "%(title)s\n%(id)s\n%(duration)s",
      "--no-download",
      url,
    ]);

    let stdout = "";
    let stderr = "";

    proc.stdout.on("data", (data) => { stdout += data.toString(); });
    proc.stderr.on("data", (data) => { stderr += data.toString(); });

    proc.on("close", (code) => {
      if (code !== 0) {
        reject(new Error(`yt-dlp failed: ${stderr.slice(0, 200)}`));
        return;
      }
      const lines = stdout.trim().split("\n");
      resolve({
        title: lines[0] || "Untitled",
        id: lines[1] || "unknown",
        duration: parseFloat(lines[2]) || 0,
      });
    });

    setTimeout(() => {
      proc.kill();
      reject(new Error("Video info fetch timed out"));
    }, 30000);
  });
}

async function downloadVideo(
  url: string,
  outputPath: string,
  projectId: string,
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  supabase: any
) {
  try {
    await new Promise<void>((resolve, reject) => {
      const proc = spawn("yt-dlp", [
        "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format", "mp4",
        "-o", outputPath,
        "--no-playlist",
        url,
      ]);

      let stderr = "";
      proc.stderr.on("data", (data) => { stderr += data.toString(); });

      proc.on("close", (code) => {
        if (code !== 0) {
          reject(new Error(`Download failed: ${stderr.slice(0, 300)}`));
        } else {
          resolve();
        }
      });

      // 30 minute timeout for large videos
      setTimeout(() => {
        proc.kill();
        reject(new Error("Download timed out after 30 minutes"));
      }, 30 * 60 * 1000);
    });

    // Mark as ready for processing
    await supabase
      .from("projects")
      .update({ started_at: new Date().toISOString() })
      .eq("id", projectId);

  } catch (err) {
    const msg = err instanceof Error ? err.message : "Download failed";
    await supabase
      .from("projects")
      .update({ status: "failed", error_message: msg })
      .eq("id", projectId);
  }
}
