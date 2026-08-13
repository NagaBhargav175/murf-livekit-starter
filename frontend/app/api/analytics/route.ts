import { NextResponse } from 'next/server';
import { withDb } from '@/lib/rakshak-db';

/**
 * Day 8 — the numbers behind the call analytics dashboard.
 *
 * Everything served here comes out of `call_records`, which the Python worker
 * writes one row into as each call ends. Nothing is computed from anything the
 * caller said, because nothing the caller said is stored: the table has columns
 * for counts, timings and outcome flags, and no column that could hold a name, a
 * location, a phone number or a line of transcript.
 *
 * `caller_ref` is a truncated SHA-256 of the participant identity. It is here so
 * two calls from the same household can be told apart on the history list, and
 * it is a digest so that telling them apart is all it can ever do.
 */

export const dynamic = 'force-dynamic';

const RECENT_LIMIT = 25;
const TREND_DAYS = 7;

type CallRow = {
  id: number;
  caller_ref: string;
  channel: string;
  started_at: string;
  duration_seconds: number;
  outcome: string;
  failure_type: string | null;
  guidance_given: number;
  helpline_given: number;
  verified_lookup: number;
  escalation_created: number;
  returning_caller: number;
  caller_turns: number;
  response_ms: number | null;
};

/** Local calendar day, so an evening IST call does not land on yesterday. */
function dayKey(iso: string): string {
  const date = new Date(iso);
  const month = `${date.getMonth() + 1}`.padStart(2, '0');
  const day = `${date.getDate()}`.padStart(2, '0');
  return `${date.getFullYear()}-${month}-${day}`;
}

function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid];
}

/**
 * The last seven days including today, even the empty ones.
 *
 * A trend that only plots days with calls in them draws a straight line through
 * a quiet week and calls it steady traffic.
 */
function buildTrend(rows: CallRow[]) {
  const buckets = new Map<string, { successful: number; failed: number }>();
  const today = new Date();

  for (let back = TREND_DAYS - 1; back >= 0; back--) {
    const day = new Date(today);
    day.setDate(today.getDate() - back);
    buckets.set(dayKey(day.toISOString()), { successful: 0, failed: 0 });
  }

  for (const row of rows) {
    const bucket = buckets.get(dayKey(row.started_at));
    if (!bucket) continue; // older than the window
    if (row.outcome === 'success') bucket.successful += 1;
    else if (row.outcome === 'failed') bucket.failed += 1;
  }

  return [...buckets.entries()].map(([date, counts]) => ({ date, ...counts }));
}

export async function GET() {
  try {
    const rows = withDb((db) => {
      // The worker creates this table on its first call. Until then there is
      // nothing to report, and saying so beats inventing an empty table that
      // makes a stopped agent look like a quiet one.
      const exists = db
        .prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='call_records'")
        .get();
      if (!exists) return null;

      return db
        .prepare(
          `SELECT id, caller_ref, channel, started_at, duration_seconds, outcome,
                  failure_type, guidance_given, helpline_given, verified_lookup,
                  escalation_created, returning_caller, caller_turns, response_ms
             FROM call_records
            ORDER BY id DESC`
        )
        .all() as unknown as CallRow[];
    });

    if (rows === null) {
      return NextResponse.json({
        success: true,
        ready: false,
        stats: {
          total: 0,
          successful: 0,
          failed: 0,
          live: 0,
          successRate: 0,
          escalations: 0,
          verifiedLookups: 0,
          returningCallers: 0,
          medianDurationSeconds: null,
          medianResponseMs: null,
        },
        failures: [],
        channels: [],
        trend: buildTrend([]),
        recent: [],
      });
    }

    const finished = rows.filter((row) => row.outcome !== 'in_progress');
    const successful = finished.filter((row) => row.outcome === 'success');
    const failed = finished.filter((row) => row.outcome === 'failed');

    const failures = new Map<string, number>();
    for (const row of failed) {
      const type = row.failure_type ?? 'incomplete_task';
      failures.set(type, (failures.get(type) ?? 0) + 1);
    }

    const channels = new Map<string, { total: number; successful: number }>();
    for (const row of finished) {
      const entry = channels.get(row.channel) ?? { total: 0, successful: 0 };
      entry.total += 1;
      if (row.outcome === 'success') entry.successful += 1;
      channels.set(row.channel, entry);
    }

    return NextResponse.json({
      success: true,
      ready: true,
      stats: {
        total: finished.length,
        successful: successful.length,
        failed: failed.length,
        live: rows.length - finished.length,
        successRate: finished.length
          ? Math.round((successful.length / finished.length) * 1000) / 10
          : 0,
        escalations: finished.filter((row) => row.escalation_created === 1).length,
        verifiedLookups: finished.filter((row) => row.verified_lookup === 1).length,
        returningCallers: finished.filter((row) => row.returning_caller === 1).length,
        medianDurationSeconds: median(finished.map((row) => row.duration_seconds)),
        medianResponseMs: median(
          finished.map((row) => row.response_ms).filter((value): value is number => value !== null)
        ),
      },
      failures: [...failures.entries()]
        .map(([type, count]) => ({ type, count }))
        .sort((a, b) => b.count - a.count),
      channels: [...channels.entries()].map(([channel, counts]) => ({ channel, ...counts })),
      trend: buildTrend(finished),
      recent: rows.slice(0, RECENT_LIMIT).map((row) => ({
        id: row.id,
        callerRef: row.caller_ref.slice(0, 6),
        channel: row.channel,
        startedAt: row.started_at,
        durationSeconds: row.duration_seconds,
        outcome: row.outcome,
        failureType: row.failure_type,
        responseMs: row.response_ms,
        callerTurns: row.caller_turns,
        returning: row.returning_caller === 1,
        signals: {
          guidance: row.guidance_given === 1,
          helpline: row.helpline_given === 1,
          lookup: row.verified_lookup === 1,
          escalation: row.escalation_created === 1,
        },
      })),
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Failed to read call analytics';
    console.error('API GET /api/analytics error:', error);
    return NextResponse.json({ success: false, error: message }, { status: 500 });
  }
}
