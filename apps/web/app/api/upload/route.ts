import { NextRequest, NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { createWriteStream } from "fs";
import { mkdir, stat } from "fs/promises";
import path from "path";

const UPLOAD_DIR = process.env.UPLOAD_DIR || "/tmp/clipengine-uploads";
const CHUNK_DIR = path.join(UPLOAD_DIR, ".chunks");

// POST /api/upload — receive a single chunk of the file
// Query params: storage_path, chunk_index, total_chunks
export async function POST(request: NextRequest) {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const formData = await request.formData();
  const chunk = formData.get("chunk") as File | null;
  const storagePath = formData.get("storage_path") as string | null;
  const chunkIndex = parseInt(formData.get("chunk_index") as string, 10);
  const totalChunks = parseInt(formData.get("total_chunks") as string, 10);

  if (!chunk || !storagePath || isNaN(chunkIndex) || isNaN(totalChunks)) {
    return NextResponse.json(
      { error: "chunk, storage_path, chunk_index, and total_chunks are required" },
      { status: 400 }
    );
  }

  // Security: ensure the storage path starts with the user's ID
  if (!storagePath.startsWith(user.id)) {
    return NextResponse.json({ error: "Invalid storage path" }, { status: 403 });
  }

  // Save this chunk to a temp location
  const chunkId = Buffer.from(storagePath).toString("base64url");
  const chunkDir = path.join(CHUNK_DIR, chunkId);
  await mkdir(chunkDir, { recursive: true });

  const chunkPath = path.join(chunkDir, `chunk_${String(chunkIndex).padStart(5, "0")}`);
  const bytes = await chunk.arrayBuffer();
  const fs = await import("fs/promises");
  await fs.writeFile(chunkPath, Buffer.from(bytes));

  // Check if all chunks are received
  const files = await fs.readdir(chunkDir);
  if (files.length < totalChunks) {
    return NextResponse.json({
      success: true,
      received: files.length,
      total: totalChunks,
      complete: false,
    });
  }

  // All chunks received — assemble the final file
  const fullPath = path.join(UPLOAD_DIR, storagePath);
  await mkdir(path.dirname(fullPath), { recursive: true });

  const writeStream = createWriteStream(fullPath);

  try {
    for (let i = 0; i < totalChunks; i++) {
      const cp = path.join(chunkDir, `chunk_${String(i).padStart(5, "0")}`);
      const data = await fs.readFile(cp);
      await new Promise<void>((resolve, reject) => {
        writeStream.write(data, (err) => (err ? reject(err) : resolve()));
      });
    }
    await new Promise<void>((resolve, reject) => {
      writeStream.end((err: Error | null) => (err ? reject(err) : resolve()));
    });

    // Clean up chunks
    for (const f of files) {
      await fs.unlink(path.join(chunkDir, f)).catch(() => {});
    }
    await fs.rmdir(chunkDir).catch(() => {});
  } catch (err) {
    writeStream.destroy();
    await fs.unlink(fullPath).catch(() => {});
    const message = err instanceof Error ? err.message : "Assembly failed";
    return NextResponse.json({ error: message }, { status: 500 });
  }

  const fileStat = await stat(fullPath);

  return NextResponse.json({
    success: true,
    received: totalChunks,
    total: totalChunks,
    complete: true,
    size: fileStat.size,
  });
}
