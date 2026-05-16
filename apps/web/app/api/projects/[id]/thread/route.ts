import { NextResponse } from "next/server";
import { readFile } from "fs/promises";
import path from "path";
import { getProject } from "@/lib/db";
import type { ThreadData, ThreadPost } from "@/lib/types";

const UPLOAD_DIR =
  process.env.UPLOAD_DIR || path.join(process.cwd(), "..", "..", "uploads");

// Parse the worker-generated x-thread.md into structured posts.
// Format is produced by worker/generate_thread.py.
function parseThread(
  md: string,
  fallbackTitle: string,
  clipBase: string
): ThreadData {
  const parts = md.split(/^## Post /m);
  const preamble = parts[0];

  const titleMatch = preamble.match(/^#\s*X Thread\s*[—-]\s*(.+)$/m);
  const title = titleMatch ? titleMatch[1].trim() : fallbackTitle;

  // The _Generated …_ line also restates the post count and clip dir;
  // keep only the date for a clean UI label.
  const genMatch = preamble.match(/^_Generated\s+([0-9-]+)/m);
  const generated = genMatch ? genMatch[1] : null;

  const posts: ThreadPost[] = parts.slice(1).map((block) => {
    const lines = block.split("\n");
    const headerMatch = lines[0].trim().match(/^(\d+)(?:\s*[—-]\s*(.+))?$/);
    const number = headerMatch ? parseInt(headerMatch[1], 10) : null;
    const label = headerMatch && headerMatch[2] ? headerMatch[2].trim() : null;

    let clip: ThreadPost["clip"] = null;
    const clipMatch = block.match(/📎\s*`([^`]+)`\s*\(([^)]+)\)/);
    if (clipMatch) {
      const filename = clipMatch[1].split("/").pop();
      clip = { src: `${clipBase}/${filename}`, timespan: clipMatch[2].trim() };
    }

    const charMatch = block.match(/^_(\d+) chars(.*)_\s*$/m);
    const charCount = charMatch ? parseInt(charMatch[1], 10) : null;
    const over = charMatch ? /OVER 280|⚠️/.test(charMatch[2]) : false;

    const body = lines
      .slice(1)
      .filter((l) => {
        const t = l.trim();
        return t !== "" && !t.startsWith("📎") && !/^_\d+ chars/.test(t);
      })
      .join("\n")
      .trim();

    return { number, label, body, charCount, over, clip };
  });

  return { title, generated, posts };
}

// GET /api/projects/:id/thread — parsed x-thread.md + matched clip URLs
export async function GET(
  _request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  const project = getProject(id) as { user_id?: string; title?: string } | null;

  if (!project) {
    return NextResponse.json({ error: "Not found" }, { status: 404 });
  }

  const userId = project.user_id || "local-user";
  const mdPath = path.join(UPLOAD_DIR, userId, id, "x-thread.md");

  let md: string;
  try {
    md = await readFile(mdPath, "utf-8");
  } catch {
    // No thread generated for this project — not an error.
    return NextResponse.json({ thread: null });
  }

  const clipBase = `/api/files/${userId}/${id}/clips-thread`;
  const thread = parseThread(md, project.title || "X Thread", clipBase);

  return NextResponse.json({ thread });
}
