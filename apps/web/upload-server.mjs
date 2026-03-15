/**
 * Standalone upload server for large video files.
 * Runs alongside Next.js on port 3001.
 *
 * Usage: node upload-server.mjs
 */

import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { createClient } from "@supabase/supabase-js";

const PORT = 3001;
const UPLOAD_DIR = process.env.UPLOAD_DIR || "/tmp/clipengine-uploads";
const SUPABASE_URL = process.env.NEXT_PUBLIC_SUPABASE_URL;
const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

if (!SUPABASE_URL || !SUPABASE_ANON_KEY) {
  console.error("Missing NEXT_PUBLIC_SUPABASE_URL or NEXT_PUBLIC_SUPABASE_ANON_KEY");
  process.exit(1);
}

// Verify user's auth token via Supabase
async function getUser(authHeader) {
  if (!authHeader?.startsWith("Bearer ")) return null;
  const token = authHeader.slice(7);
  const supabase = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
    global: { headers: { Authorization: `Bearer ${token}` } },
  });
  const { data: { user } } = await supabase.auth.getUser();
  return user;
}

const server = http.createServer(async (req, res) => {
  // CORS headers for localhost
  res.setHeader("Access-Control-Allow-Origin", "http://localhost:3000");
  res.setHeader("Access-Control-Allow-Methods", "POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Storage-Path");
  res.setHeader("Access-Control-Expose-Headers", "Content-Length");

  if (req.method === "OPTIONS") {
    res.writeHead(204);
    res.end();
    return;
  }

  if (req.method !== "POST" || req.url !== "/upload") {
    res.writeHead(404, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ error: "Not found" }));
    return;
  }

  try {
    // Auth check
    const user = await getUser(req.headers.authorization);
    if (!user) {
      res.writeHead(401, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: "Unauthorized" }));
      return;
    }

    const storagePath = req.headers["x-storage-path"];
    if (!storagePath || !storagePath.startsWith(user.id)) {
      res.writeHead(403, { "Content-Type": "application/json" });
      res.end(JSON.stringify({ error: "Invalid storage path" }));
      return;
    }

    // Stream the raw body directly to disk — no size limit
    const fullPath = path.join(UPLOAD_DIR, storagePath);
    fs.mkdirSync(path.dirname(fullPath), { recursive: true });

    const writeStream = fs.createWriteStream(fullPath);

    let bytesReceived = 0;
    req.on("data", (chunk) => {
      bytesReceived += chunk.length;
      writeStream.write(chunk);
    });

    await new Promise((resolve, reject) => {
      req.on("end", () => {
        writeStream.end(() => resolve());
      });
      req.on("error", reject);
      writeStream.on("error", reject);
    });

    console.log(`✓ Uploaded ${(bytesReceived / 1024 / 1024).toFixed(1)} MB → ${storagePath}`);

    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ success: true, size: bytesReceived }));
  } catch (err) {
    console.error("Upload error:", err);
    res.writeHead(500, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ error: err.message || "Upload failed" }));
  }
});

server.requestTimeout = 0;     // No timeout for large uploads
server.headersTimeout = 0;
server.keepAliveTimeout = 0;

server.listen(PORT, () => {
  console.log(`Upload server listening on http://localhost:${PORT}`);
});
