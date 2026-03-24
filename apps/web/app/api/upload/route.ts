import { NextRequest, NextResponse } from "next/server";
import { writeFile, mkdir } from "fs/promises";
import path from "path";

const UPLOAD_DIR = process.env.UPLOAD_DIR || path.join(process.cwd(), "..", "..", "uploads");

// POST /api/upload — receive file upload and save to local disk
export async function POST(request: NextRequest) {
  const formData = await request.formData();
  const file = formData.get("file") as File | null;
  const storagePath = formData.get("storage_path") as string | null;

  if (!file || !storagePath) {
    return NextResponse.json(
      { error: "file and storage_path are required" },
      { status: 400 }
    );
  }

  const fullPath = path.join(UPLOAD_DIR, storagePath);

  // Create directory structure
  await mkdir(path.dirname(fullPath), { recursive: true });

  // Write file to disk
  const bytes = await file.arrayBuffer();
  await writeFile(fullPath, Buffer.from(bytes));

  return NextResponse.json({ success: true, path: storagePath });
}
