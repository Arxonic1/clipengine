import { NextRequest, NextResponse } from "next/server";
import { createProject, updateProject, LOCAL_USER_ID } from "@/lib/db";
import { spawn } from "child_process";
import { mkdir } from "fs/promises";
import path from "path";
import { randomUUID } from "crypto";

const UPLOAD_DIR = process.env.UPLOAD_DIR || path.join(process.cwd(), "..", "..", "uploads");

// POST /api/import-youtube — import a video from YouTube URL
export async function POST(request: NextRequest) {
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

  // Validate caption_style upfront — an invalid value otherwise fails only at
  // the final captioning stage, after a full (paid) transcription run.
  const CAPTION_STYLES = ["default", "bold_white", "neon", "minimal", "none"];
  if (caption_style && !CAPTION_STYLES.includes(caption_style)) {
    return NextResponse.json(
      { error: `Invalid caption_style. Choose from: ${CAPTION_STYLES.join(", ")}` },
      { status: 400 }
    );
  }

  try {
    const info = await getVideoInfo(url.trim());

    if (!info.title) {
      return NextResponse.json(
        { error: "Could not fetch video info. Check the URL and try again." },
        { status: 400 }
      );
    }

    const projectTitle = title?.trim() || info.title;
    const filename = `${info.id || "video"}.mp4`;
    const storagePath = `${LOCAL_USER_ID}/${randomUUID()}/source/${filename}`;
    const fullPath = path.join(UPLOAD_DIR, storagePath);

    await mkdir(path.dirname(fullPath), { recursive: true });

    const project = createProject({
      title: projectTitle.slice(0, 200),
      source_filename: filename,
      source_storage_path: storagePath,
      clip_length,
      caption_style,
    });

    if (!project) {
      return NextResponse.json(
        { error: "Failed to create project" },
        { status: 500 }
      );
    }

    // Download video in background
    downloadVideo(url.trim(), fullPath, project.id as string);

    return NextResponse.json({
      project,
      message: `Downloading "${info.title}" \u2014 this may take a few minutes.`,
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
) {
  try {
    await new Promise<void>((resolve, reject) => {
      const proc = spawn("yt-dlp", [
        // Cap at 1080p — 4K sources make per-clip reframe re-encode prohibitively
        // slow (300s+ ffmpeg timeouts) and memory-heavy enough to crash the worker.
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best[ext=mp4]/best",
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

      setTimeout(() => {
        proc.kill();
        reject(new Error("Download timed out after 30 minutes"));
      }, 30 * 60 * 1000);
    });

    // Mark as ready for processing
    updateProject(projectId, { started_at: new Date().toISOString() });
  } catch (err) {
    const msg = err instanceof Error ? err.message : "Download failed";
    updateProject(projectId, { status: "failed", error_message: msg });
  }
}
