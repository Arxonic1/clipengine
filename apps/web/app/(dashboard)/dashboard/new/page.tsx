"use client";

import { useState, useRef } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";
import { UploadZone } from "@/components/upload-zone";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  MAX_FILE_SIZE_BYTES,
  MAX_FILE_SIZE_LABEL,
  ALLOWED_VIDEO_TYPES,
} from "@/lib/constants";

const CLIP_LENGTH_OPTIONS = [
  { value: "short", label: "Short (15–30s)", description: "TikTok, Reels" },
  { value: "medium", label: "Medium (30–60s)", description: "YouTube Shorts" },
  { value: "long", label: "Long (60–90s)", description: "In-depth clips" },
  { value: "auto", label: "Auto", description: "AI decides best length" },
];

const CAPTION_STYLE_OPTIONS = [
  { value: "default", label: "Default", description: "White text, yellow highlight" },
  { value: "bold_white", label: "Bold", description: "Large bold, orange highlight" },
  { value: "neon", label: "Neon", description: "Green text, magenta highlight" },
  { value: "minimal", label: "Minimal", description: "Clean, no highlight" },
  { value: "none", label: "No Captions", description: "Skip caption overlay" },
];

export default function NewProjectPage() {
  const [mode, setMode] = useState<"upload" | "youtube">("upload");
  const [file, setFile] = useState<File | null>(null);
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [title, setTitle] = useState("");
  const [clipLength, setClipLength] = useState("auto");
  const [captionStyle, setCaptionStyle] = useState("default");
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [stage, setStage] = useState<string>("");
  const abortRef = useRef<AbortController | null>(null);
  const router = useRouter();
  const supabase = createClient();

  function handleFileSelect(selectedFile: File) {
    setError(null);

    if (!ALLOWED_VIDEO_TYPES.includes(selectedFile.type)) {
      setError(
        "Unsupported file type. Please upload MP4, MOV, WebM, AVI, or MKV."
      );
      return;
    }

    if (selectedFile.size > MAX_FILE_SIZE_BYTES) {
      setError(`File too large. Maximum size is ${MAX_FILE_SIZE_LABEL}.`);
      return;
    }

    setFile(selectedFile);
    if (!title) {
      const name = selectedFile.name.replace(/\.[^/.]+$/, "");
      setTitle(name);
    }
  }

  async function handleYoutubeSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!youtubeUrl.trim()) return;

    setUploading(true);
    setError(null);
    setStage("Fetching video info...");

    try {
      const res = await fetch("/api/import-youtube", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: youtubeUrl.trim(),
          title: title.trim() || undefined,
          clip_length: clipLength,
          caption_style: captionStyle,
        }),
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.error || "Failed to import video");
      }

      setStage("Download started — redirecting...");
      router.push(`/projects/${data.project.id}`);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Something went wrong";
      setError(message);
      setUploading(false);
      setStage("");
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;

    setUploading(true);
    setError(null);
    setProgress(0);

    let projectId: string | null = null;

    try {
      // 1. Create the project via API
      setStage("Creating project...");
      const res = await fetch("/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: title.trim(),
          filename: file.name,
          clip_length: clipLength,
          caption_style: captionStyle,
        }),
      });

      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.error || "Failed to create project");
      }

      const { project, storage_path } = await res.json();
      projectId = project.id;

      // 2. Upload file to local disk via upload server with XHR for progress
      setStage("Uploading video...");
      setProgress(5);

      await uploadWithProgress(storage_path, file, (pct) => {
        setProgress(5 + Math.round(pct * 0.8));
      });

      // 3. Confirm upload
      setStage("Starting processing...");
      setProgress(90);

      const confirmRes = await fetch(`/api/projects/${project.id}/upload`, {
        method: "POST",
      });

      if (!confirmRes.ok) {
        const data = await confirmRes.json().catch(() => ({}));
        throw new Error(
          data.error || "Failed to confirm upload. Please try again."
        );
      }

      setProgress(100);
      router.push(`/projects/${project.id}`);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Something went wrong";

      // If project was created but upload failed, clean up the orphan
      if (projectId && !message.includes("confirm")) {
        fetch(`/api/projects/${projectId}`, { method: "DELETE" }).catch(
          () => {}
        );
      }

      setError(message);
      setUploading(false);
      setProgress(0);
      setStage("");
    }
  }

  async function uploadWithProgress(
    storagePath: string,
    file: File,
    onProgress: (pct: number) => void
  ): Promise<void> {
    // Get the current session token for auth
    const { data: { session } } = await supabase.auth.getSession();
    if (!session?.access_token) {
      throw new Error("Not authenticated");
    }

    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();

      xhr.upload.addEventListener("progress", (e) => {
        if (e.lengthComputable) {
          onProgress((e.loaded / e.total) * 100);
        }
      });

      xhr.addEventListener("load", () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          onProgress(100);
          resolve();
        } else {
          let msg = "Upload failed";
          try {
            const data = JSON.parse(xhr.responseText);
            msg = data.error || msg;
          } catch {}
          reject(new Error(msg));
        }
      });

      xhr.addEventListener("error", () => reject(new Error("Upload failed — network error")));
      xhr.addEventListener("abort", () => reject(new Error("Upload cancelled")));

      // Send raw file body to standalone upload server on port 3001
      xhr.open("POST", "http://localhost:3001/upload");
      xhr.setRequestHeader("Authorization", `Bearer ${session.access_token}`);
      xhr.setRequestHeader("X-Storage-Path", storagePath);
      xhr.send(file);
    });
  }

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>New Project</CardTitle>
          <CardDescription>
            Upload a video or paste a YouTube URL to generate short-form clips
          </CardDescription>
        </CardHeader>
        <form onSubmit={mode === "youtube" ? handleYoutubeSubmit : handleSubmit}>
          <CardContent className="space-y-6">
            {error && (
              <Alert variant="destructive">
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}

            {/* Source toggle */}
            <div className="flex rounded-lg border overflow-hidden">
              <button
                type="button"
                onClick={() => setMode("upload")}
                className={`flex-1 py-2 px-4 text-sm font-medium transition-colors ${
                  mode === "upload"
                    ? "bg-primary text-primary-foreground"
                    : "hover:bg-muted"
                }`}
              >
                Upload File
              </button>
              <button
                type="button"
                onClick={() => setMode("youtube")}
                className={`flex-1 py-2 px-4 text-sm font-medium transition-colors ${
                  mode === "youtube"
                    ? "bg-primary text-primary-foreground"
                    : "hover:bg-muted"
                }`}
              >
                YouTube URL
              </button>
            </div>

            {mode === "upload" ? (
              <UploadZone
                onFileSelect={handleFileSelect}
                selectedFile={file}
                uploading={uploading}
                progress={progress}
              />
            ) : (
              <div className="space-y-2">
                <Label htmlFor="youtube-url">YouTube URL</Label>
                <Input
                  id="youtube-url"
                  value={youtubeUrl}
                  onChange={(e) => setYoutubeUrl(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                  disabled={uploading}
                />
                <p className="text-xs text-muted-foreground">
                  Supports regular videos and Shorts
                </p>
              </div>
            )}

            {uploading && stage && (
              <p className="text-sm text-muted-foreground text-center">
                {stage}
              </p>
            )}

            <div className="space-y-2">
              <Label htmlFor="title">Project Title</Label>
              <Input
                id="title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="My Podcast Episode"
                maxLength={200}
                required
              />
            </div>

            {/* Clip length preference */}
            <div className="space-y-2">
              <Label>Clip Length</Label>
              <div className="grid grid-cols-2 gap-2">
                {CLIP_LENGTH_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setClipLength(opt.value)}
                    className={`text-left p-3 rounded-lg border transition-colors ${
                      clipLength === opt.value
                        ? "border-primary bg-primary/5"
                        : "border-border hover:border-primary/50"
                    }`}
                  >
                    <span className="text-sm font-medium">{opt.label}</span>
                    <span className="text-xs text-muted-foreground block mt-0.5">
                      {opt.description}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            {/* Caption style */}
            <div className="space-y-2">
              <Label>Caption Style</Label>
              <div className="grid grid-cols-3 gap-2">
                {CAPTION_STYLE_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    onClick={() => setCaptionStyle(opt.value)}
                    className={`text-left p-3 rounded-lg border transition-colors ${
                      captionStyle === opt.value
                        ? "border-primary bg-primary/5"
                        : "border-border hover:border-primary/50"
                    }`}
                  >
                    <span className="text-sm font-medium">{opt.label}</span>
                    <span className="text-xs text-muted-foreground block mt-0.5">
                      {opt.description}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <Button
              type="submit"
              className="w-full"
              disabled={
                (mode === "upload" ? !file : !youtubeUrl.trim()) ||
                !title.trim() ||
                uploading
              }
            >
              {uploading
                ? mode === "youtube"
                  ? "Importing..."
                  : "Uploading..."
                : mode === "youtube"
                  ? "Import & Process"
                  : "Upload & Process"}
            </Button>
          </CardContent>
        </form>
      </Card>
    </div>
  );
}
