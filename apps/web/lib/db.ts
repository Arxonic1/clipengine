/**
 * SQLite database layer for ClipEngine (local mode).
 *
 * Uses better-sqlite3 for synchronous, fast access.
 * Database file lives at PROJECT_ROOT/data/clipengine.db
 */

import Database from "better-sqlite3";
import path from "path";
import { randomUUID } from "crypto";

const DB_PATH =
  process.env.DATABASE_PATH ||
  path.join(process.cwd(), "..", "..", "data", "clipengine.db");

// Fixed local user for single-user mode
export const LOCAL_USER_ID = "local-user";

let _db: Database.Database | null = null;

export function getDb(): Database.Database {
  if (_db) return _db;

  // Ensure directory exists
  const dir = path.dirname(DB_PATH);
  const fs = require("fs");
  fs.mkdirSync(dir, { recursive: true });

  _db = new Database(DB_PATH);
  _db.pragma("journal_mode = WAL");
  _db.pragma("foreign_keys = ON");

  // Initialize schema if needed
  initSchema(_db);

  return _db;
}

function initSchema(db: Database.Database) {
  db.exec(`
    CREATE TABLE IF NOT EXISTS projects (
      id TEXT PRIMARY KEY,
      user_id TEXT NOT NULL DEFAULT '${LOCAL_USER_ID}',
      title TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'pending',
      error_message TEXT,
      source_filename TEXT NOT NULL,
      source_storage_path TEXT NOT NULL,
      source_duration_seconds REAL,
      source_width INTEGER,
      source_height INTEGER,
      source_size_bytes INTEGER,
      clip_length TEXT NOT NULL DEFAULT 'auto',
      caption_style TEXT NOT NULL DEFAULT 'default',
      progress INTEGER NOT NULL DEFAULT 0,
      progress_detail TEXT,
      started_at TEXT,
      completed_at TEXT,
      created_at TEXT DEFAULT (datetime('now')),
      updated_at TEXT DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS transcripts (
      id TEXT PRIMARY KEY,
      project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
      full_text TEXT NOT NULL,
      segments TEXT NOT NULL,
      language TEXT,
      duration_seconds REAL,
      word_count INTEGER,
      created_at TEXT DEFAULT (datetime('now'))
    );

    CREATE TABLE IF NOT EXISTS clips (
      id TEXT PRIMARY KEY,
      project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
      title TEXT NOT NULL,
      rank INTEGER NOT NULL,
      score REAL NOT NULL,
      start_time REAL NOT NULL,
      end_time REAL NOT NULL,
      duration REAL NOT NULL,
      transcript_text TEXT NOT NULL,
      hook_text TEXT,
      tags TEXT,
      ai_reasoning TEXT,
      storage_path TEXT,
      thumbnail_path TEXT,
      width INTEGER DEFAULT 1080,
      height INTEGER DEFAULT 1920,
      file_size_bytes INTEGER,
      crop_x REAL,
      status TEXT NOT NULL DEFAULT 'pending',
      created_at TEXT DEFAULT (datetime('now'))
    );

    CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
    CREATE INDEX IF NOT EXISTS idx_clips_project_id ON clips(project_id);
    CREATE INDEX IF NOT EXISTS idx_transcripts_project_id ON transcripts(project_id);
  `);

  // Migrations: add columns if missing (for existing databases)
  try {
    db.exec("ALTER TABLE projects ADD COLUMN progress INTEGER NOT NULL DEFAULT 0");
  } catch {
    // Column already exists
  }
  try {
    db.exec("ALTER TABLE projects ADD COLUMN progress_detail TEXT");
  } catch {
    // Column already exists
  }
}

// ── Helper functions ──

export function generateId(): string {
  return randomUUID();
}

// ── Project queries ──

export function listProjects(userId: string = LOCAL_USER_ID) {
  const db = getDb();
  return db
    .prepare("SELECT * FROM projects WHERE user_id = ? ORDER BY created_at DESC")
    .all(userId);
}

export function getProject(id: string) {
  const db = getDb();
  return db.prepare("SELECT * FROM projects WHERE id = ?").get(id) as Record<string, unknown> | undefined;
}

export function createProject(data: {
  title: string;
  source_filename: string;
  source_storage_path: string;
  clip_length?: string;
  caption_style?: string;
  user_id?: string;
}) {
  const db = getDb();
  const id = generateId();
  const stmt = db.prepare(`
    INSERT INTO projects (id, user_id, title, status, source_filename, source_storage_path, clip_length, caption_style)
    VALUES (?, ?, ?, 'pending', ?, ?, ?, ?)
  `);
  stmt.run(
    id,
    data.user_id || LOCAL_USER_ID,
    data.title,
    data.source_filename,
    data.source_storage_path,
    data.clip_length || "auto",
    data.caption_style || "default"
  );
  return getProject(id);
}

export function updateProject(id: string, fields: Record<string, unknown>) {
  const db = getDb();
  const keys = Object.keys(fields);
  if (keys.length === 0) return;
  const setClause = keys.map((k) => `${k} = ?`).join(", ");
  const values = keys.map((k) => fields[k]);
  db.prepare(`UPDATE projects SET ${setClause}, updated_at = datetime('now') WHERE id = ?`).run(
    ...values,
    id
  );
}

export function deleteProject(id: string) {
  const db = getDb();
  db.prepare("DELETE FROM projects WHERE id = ?").run(id);
}

export function countPendingProjects(userId: string = LOCAL_USER_ID): number {
  const db = getDb();
  const row = db
    .prepare("SELECT COUNT(*) as count FROM projects WHERE user_id = ? AND status = 'pending'")
    .get(userId) as { count: number };
  return row.count;
}

// ── Clip queries ──

export function getClipsByProject(projectId: string, statusFilter?: string) {
  const db = getDb();
  if (statusFilter) {
    return db
      .prepare("SELECT * FROM clips WHERE project_id = ? AND status = ? ORDER BY rank ASC")
      .all(projectId, statusFilter);
  }
  return db
    .prepare("SELECT * FROM clips WHERE project_id = ? ORDER BY rank ASC")
    .all(projectId);
}

export function getClip(id: string, projectId: string) {
  const db = getDb();
  return db
    .prepare("SELECT * FROM clips WHERE id = ? AND project_id = ?")
    .get(id, projectId) as Record<string, unknown> | undefined;
}

export function updateClip(id: string, fields: Record<string, unknown>) {
  const db = getDb();
  const keys = Object.keys(fields);
  if (keys.length === 0) return;
  const setClause = keys.map((k) => `${k} = ?`).join(", ");
  const values = keys.map((k) => fields[k]);
  db.prepare(`UPDATE clips SET ${setClause} WHERE id = ?`).run(...values, id);
  return db.prepare("SELECT * FROM clips WHERE id = ?").get(id);
}

// ── Transcript queries ──

export function getTranscriptByProject(projectId: string) {
  const db = getDb();
  return db
    .prepare("SELECT * FROM transcripts WHERE project_id = ? LIMIT 1")
    .get(projectId) as Record<string, unknown> | undefined;
}
