import { NextRequest, NextResponse } from 'next/server';
import { DatabaseSync } from 'node:sqlite';
import { withDb } from '@/lib/rakshak-db';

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
    const { searchParams } = new URL(req.url);
    const statusFilter = searchParams.get('status');

    const rows = withDb((db) => {
      ensureSchema(db);
      if (statusFilter && statusFilter !== 'all') {
        return db
          .prepare('SELECT * FROM escalation_requests WHERE status = ? ORDER BY id DESC')
          .all(statusFilter);
      }
      return db.prepare('SELECT * FROM escalation_requests ORDER BY id DESC').all();
    });

    return NextResponse.json({ success: true, escalations: rows });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Failed to fetch escalations';
    console.error('API GET /api/escalations error:', error);
    return NextResponse.json({ success: false, error: message }, { status: 500 });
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

    const now = new Date().toISOString();
    const result = withDb((db) => {
      ensureSchema(db);
      return db
        .prepare('UPDATE escalation_requests SET status = ?, updated_at = ? WHERE reference_id = ?')
        .run(status, now, reference_id);
    });

    return NextResponse.json({
      success: true,
      updated: result.changes > 0,
      reference_id,
      status,
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Failed to update escalation status';
    console.error('API PATCH /api/escalations error:', error);
    return NextResponse.json({ success: false, error: message }, { status: 500 });
  }
}
