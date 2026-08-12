import { NextRequest, NextResponse } from 'next/server';
import fs from 'fs';
import { DatabaseSync } from 'node:sqlite';
import path from 'path';

function getDbPath(): string {
  const envPath = process.env.RAKSHAK_DB_PATH;
  if (envPath && fs.existsSync(envPath)) {
    return envPath;
  }
  const rootDbPath = path.resolve(process.cwd(), '..', 'backend', 'data', 'rakshak.db');
  if (fs.existsSync(rootDbPath)) {
    return rootDbPath;
  }
  const fallbackPath = path.resolve(process.cwd(), 'data', 'rakshak.db');
  return fallbackPath;
}

function ensureSchema(db: DatabaseSync) {
  db.exec(`
    CREATE TABLE IF NOT EXISTS escalation_requests (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        reference_id        TEXT UNIQUE NOT NULL,
        user_id             TEXT NOT NULL,
        caller_name         TEXT,
        caller_location     TEXT,
        contact_number      TEXT,
        reason              TEXT NOT NULL,
        summary             TEXT NOT NULL,
        checked_actions     TEXT,
        urgency             TEXT NOT NULL DEFAULT 'medium',
        status              TEXT NOT NULL DEFAULT 'open',
        language            TEXT NOT NULL DEFAULT 'Hindi',
        preferred_followup  TEXT NOT NULL DEFAULT 'Phone Call',
        created_at          TEXT NOT NULL,
        updated_at          TEXT NOT NULL
    );
  `);
}

export async function GET(req: NextRequest) {
  try {
    const dbPath = getDbPath();
    const dbDir = path.dirname(dbPath);
    if (!fs.existsSync(dbDir)) {
      fs.mkdirSync(dbDir, { recursive: true });
    }

    const db = new DatabaseSync(dbPath);
    ensureSchema(db);

    const { searchParams } = new URL(req.url);
    const statusFilter = searchParams.get('status');

    let stmt;
    let rows;
    if (statusFilter && statusFilter !== 'all') {
      stmt = db.prepare('SELECT * FROM escalation_requests WHERE status = ? ORDER BY id DESC');
      rows = stmt.all(statusFilter);
    } else {
      stmt = db.prepare('SELECT * FROM escalation_requests ORDER BY id DESC');
      rows = stmt.all();
    }

    return NextResponse.json({ success: true, escalations: rows });
  } catch (error: any) {
    console.error('API GET /api/escalations error:', error);
    return NextResponse.json(
      { success: false, error: error.message || 'Failed to fetch escalations' },
      { status: 500 }
    );
  }
}

export async function PATCH(req: NextRequest) {
  try {
    const body = await req.json();
    const { reference_id, status } = body;

    if (!reference_id || !status) {
      return NextResponse.json(
        { success: false, error: 'reference_id and status are required' },
        { status: 400 }
      );
    }

    const dbPath = getDbPath();
    const db = new DatabaseSync(dbPath);
    ensureSchema(db);

    const now = new Date().toISOString();
    const stmt = db.prepare(
      'UPDATE escalation_requests SET status = ?, updated_at = ? WHERE reference_id = ?'
    );
    const result = stmt.run(status, now, reference_id);

    return NextResponse.json({
      success: true,
      updated: result.changes > 0,
      reference_id,
      status,
    });
  } catch (error: any) {
    console.error('API PATCH /api/escalations error:', error);
    return NextResponse.json(
      { success: false, error: error.message || 'Failed to update escalation status' },
      { status: 500 }
    );
  }
}
