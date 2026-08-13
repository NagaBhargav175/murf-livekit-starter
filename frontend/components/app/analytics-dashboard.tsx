'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  ArrowLeft,
  CheckCircle2,
  Clock,
  CloudSun,
  Gauge,
  LifeBuoy,
  Lock,
  Monitor,
  PhoneCall,
  Radio,
  RefreshCw,
  Repeat2,
  ShieldAlert,
  Timer,
  XCircle,
} from 'lucide-react';

/**
 * Day 8 — what the helpline actually did, counted.
 *
 * Every number here is read from `call_records`, one row per finished call,
 * written by the Python worker. Nothing on this page is derived from what a
 * caller said, because none of it is stored — see the note at the foot of the
 * call history.
 */

const POLL_INTERVAL_MS = 5000;

interface CallSignals {
  guidance: boolean;
  helpline: boolean;
  lookup: boolean;
  escalation: boolean;
}

interface RecentCall {
  id: number;
  callerRef: string;
  channel: string;
  startedAt: string;
  durationSeconds: number;
  outcome: string;
  failureType: string | null;
  responseMs: number | null;
  callerTurns: number;
  returning: boolean;
  signals: CallSignals;
}

interface AnalyticsPayload {
  ready: boolean;
  stats: {
    total: number;
    successful: number;
    failed: number;
    live: number;
    successRate: number;
    escalations: number;
    verifiedLookups: number;
    returningCallers: number;
    medianDurationSeconds: number | null;
    medianResponseMs: number | null;
  };
  failures: { type: string; count: number }[];
  channels: { channel: string; total: number; successful: number }[];
  trend: { date: string; successful: number; failed: number }[];
  recent: RecentCall[];
}

/** Plain English for the classifier's labels. The agent log uses the slugs. */
const FAILURE_LABELS: Record<string, string> = {
  no_response: 'Caller never spoke',
  caller_hung_up: 'Hung up early',
  caller_silent: 'Went quiet mid-call',
  caller_declined: 'Declined to be escalated',
  incomplete_task: 'Left before the report was finished',
  tool_failure: 'A lookup failed',
  agent_error: 'Pipeline error',
  abandoned: 'Worker stopped mid-call',
};

/** `capitalize` would render the SIP trunk as "Sip". */
const CHANNEL_LABELS: Record<string, string> = {
  browser: 'Browser',
  sip: 'SIP',
  unknown: 'Unknown',
};

const SIGNAL_LABELS: { key: keyof CallSignals; label: string }[] = [
  { key: 'guidance', label: 'safety steps' },
  { key: 'helpline', label: 'helpline' },
  { key: 'lookup', label: 'live data' },
  { key: 'escalation', label: 'escalated' },
];

function formatDuration(seconds: number): string {
  if (!seconds || seconds < 1) return '—';
  const mins = Math.floor(seconds / 60);
  const secs = Math.round(seconds % 60);
  return mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;
}

function formatClock(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatDay(iso: string): string {
  return new Date(iso).toLocaleDateString([], { day: 'numeric', month: 'short' });
}

function weekdayOf(date: string): string {
  return new Date(`${date}T12:00:00`).toLocaleDateString([], { weekday: 'narrow' });
}

// ---------------------------------------------------------------- stat tiles

interface StatTileProps {
  label: string;
  value: string | number;
  hint: string;
  icon: React.ReactNode;
  tone?: 'neutral' | 'good' | 'critical';
}

const TONE_INK = {
  neutral: 'text-slate-900',
  good: 'text-[#0ca30c]',
  critical: 'text-[#b02525]',
} as const;

const TONE_CHIP = {
  neutral: 'bg-white/70 text-slate-500',
  good: 'bg-[#0ca30c]/10 text-[#0ca30c]',
  critical: 'bg-[#b02525]/10 text-[#b02525]',
} as const;

function StatTile({ label, value, hint, icon, tone = 'neutral' }: StatTileProps) {
  return (
    <div className="frost frost-hover rounded-2xl p-5">
      <div className="flex items-start justify-between gap-3">
        <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">{label}</p>
        <span className={`rounded-xl p-2 ${TONE_CHIP[tone]}`}>{icon}</span>
      </div>
      <p className={`mt-3 text-4xl font-semibold ${TONE_INK[tone]}`}>{value}</p>
      <p className="mt-1.5 text-xs text-slate-500">{hint}</p>
    </div>
  );
}

// ------------------------------------------------------------- daily trend

/**
 * Seven days of outcomes, stacked. Successful always sits on the baseline and
 * failed always on top, so the two segments are told apart by position as well
 * as by colour — green and red are the one pair that red-green colourblind
 * readers cannot separate by hue, whatever the shades.
 */
function TrendChart({ trend }: { trend: AnalyticsPayload['trend'] }) {
  const [hovered, setHovered] = useState<number | null>(null);
  const totals = trend.map((day) => day.successful + day.failed);
  const max = Math.max(1, ...totals);
  const peak = totals.indexOf(max);
  const anyCalls = totals.some((total) => total > 0);

  return (
    <div className="frost rounded-2xl p-5">
      <div className="mb-1 flex items-baseline justify-between gap-3">
        <h3 className="text-sm font-semibold text-slate-900">Last seven days</h3>
        <div className="flex items-center gap-3 text-[11px] font-medium text-slate-500">
          <span className="flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-[#0ca30c]" />
            Successful
          </span>
          <span className="flex items-center gap-1.5">
            <XCircle className="h-3.5 w-3.5 text-[#b02525]" />
            Failed
          </span>
        </div>
      </div>
      <p className="mb-4 text-xs text-slate-500">Calls per day, by outcome</p>

      <div className="frost-well relative rounded-xl px-4 pt-6 pb-2">
        <div className="flex gap-3">
          {/* y axis: two ticks, which is all a count this small needs */}
          <div className="flex h-40 w-6 shrink-0 flex-col justify-between text-right text-[10px] text-slate-400 tabular-nums">
            <span>{max}</span>
            <span>0</span>
          </div>

          <div className="relative flex-1">
            {/* hairline grid, solid, one step off the surface */}
            <div className="pointer-events-none absolute inset-x-0 top-0 h-40">
              {[0, 50, 100].map((pct) => (
                <div
                  key={pct}
                  className="absolute inset-x-0 border-t border-[#e2e8f0]"
                  style={{ top: `${pct}%` }}
                />
              ))}
            </div>

            <div className="relative flex h-40 items-end gap-1.5">
              {trend.map((day, index) => {
                const total = day.successful + day.failed;
                const isHovered = hovered === index;
                return (
                  <div
                    key={day.date}
                    className="group relative flex h-full flex-1 items-end justify-center"
                    onMouseEnter={() => setHovered(index)}
                    onMouseLeave={() => setHovered(null)}
                    onFocus={() => setHovered(index)}
                    onBlur={() => setHovered(null)}
                    tabIndex={0}
                    aria-label={`${formatDay(`${day.date}T12:00:00`)}: ${day.successful} successful, ${day.failed} failed`}
                  >
                    {/* direct label on the tallest column only */}
                    {index === peak && total > 0 && (
                      <span
                        className="absolute text-[11px] font-semibold text-slate-600 tabular-nums"
                        style={{ bottom: `calc(${(total / max) * 100}% + 6px)` }}
                      >
                        {total}
                      </span>
                    )}

                    <div className="flex h-full w-full max-w-[24px] flex-col justify-end">
                      {day.failed > 0 && (
                        <div
                          className="w-full rounded-t-[4px] bg-[#b02525]"
                          style={{
                            height: `${(day.failed / max) * 100}%`,
                            marginBottom: day.successful > 0 ? 2 : 0,
                          }}
                        />
                      )}
                      {day.successful > 0 && (
                        <div
                          className={`w-full bg-[#0ca30c] ${day.failed > 0 ? '' : 'rounded-t-[4px]'}`}
                          style={{ height: `${(day.successful / max) * 100}%` }}
                        />
                      )}
                    </div>

                    {isHovered && total > 0 && (
                      <div className="frost pointer-events-none absolute bottom-full left-1/2 z-10 mb-2 w-max -translate-x-1/2 rounded-lg px-2.5 py-1.5 text-[11px] whitespace-nowrap text-slate-700">
                        <span className="font-semibold">{formatDay(`${day.date}T12:00:00`)}</span>
                        <span className="mx-1.5 text-slate-300">·</span>
                        <span className="text-[#0ca30c]">{day.successful} ok</span>
                        <span className="mx-1 text-slate-300">/</span>
                        <span className="text-[#b02525]">{day.failed} failed</span>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            <div className="mt-2 flex gap-1.5 border-t border-[#c3c2b7]/50 pt-1.5">
              {trend.map((day) => (
                <span key={day.date} className="flex-1 text-center text-[10px] text-slate-400">
                  {weekdayOf(day.date)}
                </span>
              ))}
            </div>
          </div>
        </div>

        {!anyCalls && (
          <p className="absolute inset-0 flex items-center justify-center text-xs text-slate-400">
            No calls in the last seven days
          </p>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------- failure reasons

/**
 * A failed call is not a broken call, so these are reasons rather than errors:
 * mostly people who hung up, went quiet, or asked one thing and left.
 */
function FailureChart({
  failures,
  totalFailed,
  totalCalls,
}: {
  failures: AnalyticsPayload['failures'];
  totalFailed: number;
  totalCalls: number;
}) {
  const max = Math.max(1, ...failures.map((entry) => entry.count));

  return (
    <div className="frost flex flex-col rounded-2xl p-5">
      <h3 className="text-sm font-semibold text-slate-900">Why calls fell short</h3>
      <p className="mt-1 mb-4 text-xs text-slate-500">
        A failed call usually means the caller left, not that something broke
      </p>

      {failures.length === 0 ? (
        <div className="frost-well flex flex-1 items-center justify-center rounded-xl p-4">
          <p className="flex items-center gap-2 text-center text-xs text-slate-400">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#0ca30c]" />
            {totalCalls === 0
              ? 'No calls recorded yet'
              : 'Every call so far reached its success condition'}
          </p>
        </div>
      ) : (
        <div className="frost-well flex flex-1 flex-col justify-center gap-3.5 rounded-xl p-4">
          {failures.map((entry) => (
            <div key={entry.type} className="flex items-center gap-3">
              <span className="w-44 shrink-0 truncate text-xs text-slate-600">
                {FAILURE_LABELS[entry.type] ?? entry.type}
              </span>
              <div className="flex flex-1 items-center gap-2">
                <div className="min-w-0 flex-1">
                  <div
                    className="h-2.5 rounded-r-[4px] bg-[#b02525]"
                    style={{ width: `${Math.max(3, (entry.count / max) * 100)}%` }}
                  />
                </div>
                <span className="w-5 shrink-0 text-right text-xs font-semibold text-slate-700 tabular-nums">
                  {entry.count}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      {totalCalls > 0 && (
        <p className="mt-3 text-xs text-slate-500">
          {totalFailed} of {totalCalls} calls did not reach the success condition
        </p>
      )}
    </div>
  );
}

// ----------------------------------------------------------------- the page

export function AnalyticsDashboard() {
  const [data, setData] = useState<AnalyticsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [historyFilter, setHistoryFilter] = useState<'all' | 'success' | 'failed'>('all');

  const load = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true);
    try {
      const res = await fetch('/api/analytics');
      const payload = await res.json();
      if (payload.success) {
        setData(payload);
        setError(null);
      } else {
        setError(payload.error ?? 'Could not read the call records');
      }
    } catch {
      setError('Could not reach the call records');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(() => load(), POLL_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [load]);

  const stats = data?.stats;

  const history = useMemo(() => {
    if (!data) return [];
    if (historyFilter === 'all') return data.recent;
    return data.recent.filter((call) => call.outcome === historyFilter);
  }, [data, historyFilter]);

  const browserCalls = data?.channels.find((entry) => entry.channel === 'browser')?.total ?? 0;
  const sipCalls = data?.channels.find((entry) => entry.channel === 'sip')?.total ?? 0;

  return (
    <div className="viz min-h-screen p-4 font-sans text-slate-900 sm:p-6 md:p-8">
      <div aria-hidden className="scene-daylight" />

      <div className="mx-auto max-w-7xl space-y-5">
        {/* ------------------------------------------------------------ header */}
        <header className="frost flex flex-col justify-between gap-4 rounded-2xl p-5 md:flex-row md:items-center">
          <div className="flex items-center gap-4">
            <Link
              href="/"
              className="inline-flex items-center gap-2 rounded-xl bg-white/70 px-3 py-1.5 text-sm font-medium text-slate-600 transition-colors hover:bg-white"
            >
              <ArrowLeft className="h-4 w-4" /> Helpline
            </Link>
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#2a78d6] text-white shadow-md shadow-[#2a78d6]/25">
              <ShieldAlert className="h-5 w-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-bold text-slate-900">Call Analytics</h1>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-[#0ca30c]/25 bg-[#0ca30c]/10 px-2 py-0.5 text-[11px] font-medium text-[#0ca30c]">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#0ca30c]" />
                  Live
                </span>
                {(stats?.live ?? 0) > 0 && (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-[#2a78d6]/25 bg-[#2a78d6]/10 px-2 py-0.5 text-[11px] font-medium text-[#2a78d6]">
                    <Radio className="h-3 w-3" />
                    {stats?.live} on the line
                  </span>
                )}
              </div>
              <p className="mt-0.5 text-xs text-slate-500">
                रक्षक · Rakshak — every browser and SIP call, judged when it ends
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/escalations"
              className="inline-flex items-center gap-2 rounded-xl bg-white/70 px-3.5 py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-white"
            >
              <LifeBuoy className="h-4 w-4" /> Escalations
            </Link>
            <button
              onClick={() => load(true)}
              disabled={refreshing}
              className="frost-hover inline-flex items-center gap-2 rounded-xl bg-white/70 px-3.5 py-2 text-sm font-medium text-slate-700 disabled:opacity-50"
            >
              <RefreshCw
                className={`h-4 w-4 ${refreshing ? 'animate-spin text-[#2a78d6]' : 'text-slate-500'}`}
              />
              Refresh
            </button>
          </div>
        </header>

        {/* ------------------------------------------- what success means here */}
        <div className="frost rounded-2xl border-l-[3px] border-l-[#2a78d6] p-5">
          <p className="text-xs font-semibold tracking-wide text-[#2a78d6] uppercase">
            A successful call
          </p>
          <p className="mt-1.5 max-w-4xl text-sm leading-relaxed text-slate-700">
            The caller left with something they can act on — either a{' '}
            <strong className="font-semibold text-slate-900">human-help ticket</strong> was raised
            for them, or Rakshak gave them{' '}
            <strong className="font-semibold text-slate-900">verified information</strong> (live
            district data, or the safety steps for the disaster they are in){' '}
            <strong className="font-semibold text-slate-900">
              together with an emergency number
            </strong>
            . Everything else is counted as failed — usually a caller who hung up, not something
            that broke.
          </p>
        </div>

        {error && (
          <div className="frost rounded-2xl border-l-[3px] border-l-[#b02525] p-4 text-sm text-[#b02525]">
            {error}
          </div>
        )}

        {/* --------------------------------------------- the three numbers */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-4">
          <StatTile
            label="Total calls"
            value={stats?.total ?? 0}
            hint="Every finished call, browser and SIP"
            icon={<PhoneCall className="h-5 w-5" />}
          />
          <StatTile
            label="Successful"
            value={stats?.successful ?? 0}
            hint="Reached the success condition above"
            icon={<CheckCircle2 className="h-5 w-5" />}
            tone="good"
          />
          <StatTile
            label="Failed"
            value={stats?.failed ?? 0}
            hint="Ended before the caller was helped"
            icon={<XCircle className="h-5 w-5" />}
            tone="critical"
          />

          {/* success rate: one ratio against a limit, so a meter and not a pie */}
          <div className="frost rounded-2xl p-5">
            <div className="flex items-start justify-between gap-3">
              <p className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                Success rate
              </p>
              <span className="rounded-xl bg-white/70 p-2 text-slate-500">
                <Gauge className="h-5 w-5" />
              </span>
            </div>
            <p className="mt-3 text-4xl font-semibold text-slate-900">
              {stats?.successRate ?? 0}
              <span className="ml-0.5 text-2xl text-slate-400">%</span>
            </p>
            <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-[#cde2fb]">
              <div
                className="h-full rounded-full bg-[#0ca30c] transition-[width] duration-500"
                style={{ width: `${Math.min(100, stats?.successRate ?? 0)}%` }}
              />
            </div>
            <p className="mt-1.5 text-xs text-slate-500">
              {stats?.successful ?? 0} of {stats?.total ?? 0} calls
            </p>
          </div>
        </div>

        {/* ------------------------------------------------------------ charts */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <TrendChart trend={data?.trend ?? []} />
          <FailureChart
            failures={data?.failures ?? []}
            totalFailed={stats?.failed ?? 0}
            totalCalls={stats?.total ?? 0}
          />
        </div>

        {/* -------------------------------------------------- secondary signals */}
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-6">
          {[
            {
              label: 'Escalations raised',
              value: stats?.escalations ?? 0,
              icon: <LifeBuoy className="h-4 w-4" />,
            },
            {
              label: 'Live lookups used',
              value: stats?.verifiedLookups ?? 0,
              icon: <CloudSun className="h-4 w-4" />,
            },
            {
              label: 'Returning callers',
              value: stats?.returningCallers ?? 0,
              icon: <Repeat2 className="h-4 w-4" />,
            },
            {
              label: 'Median call',
              value: formatDuration(stats?.medianDurationSeconds ?? 0),
              icon: <Clock className="h-4 w-4" />,
            },
            {
              label: 'Median reply',
              value:
                stats?.medianResponseMs != null
                  ? `${(stats.medianResponseMs / 1000).toFixed(2)}s`
                  : '—',
              icon: <Timer className="h-4 w-4" />,
            },
            {
              label: 'Browser / SIP',
              value: `${browserCalls} / ${sipCalls}`,
              icon: <Monitor className="h-4 w-4" />,
            },
          ].map((tile) => (
            <div key={tile.label} className="frost frost-hover rounded-2xl p-4">
              <div className="flex items-center gap-2 text-slate-400">{tile.icon}</div>
              <p className="mt-2 text-xl font-semibold text-slate-900">{tile.value}</p>
              <p className="mt-0.5 text-[11px] leading-tight text-slate-500">{tile.label}</p>
            </div>
          ))}
        </div>

        {/* ----------------------------------------------------- call history */}
        <div className="frost overflow-hidden rounded-2xl">
          <div className="flex flex-col gap-3 p-5 pb-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">Recent calls</h3>
              <p className="mt-0.5 text-xs text-slate-500">
                The signals each verdict was based on, so a count can always be explained
              </p>
            </div>
            <div className="inline-flex rounded-xl bg-white/60 p-1 text-xs font-medium">
              {(['all', 'success', 'failed'] as const).map((value) => (
                <button
                  key={value}
                  onClick={() => setHistoryFilter(value)}
                  className={`rounded-lg px-3 py-1.5 capitalize transition-all ${
                    historyFilter === value
                      ? 'bg-white font-semibold text-slate-900 shadow-sm'
                      : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {value === 'success' ? 'successful' : value}
                </button>
              ))}
            </div>
          </div>

          {loading ? (
            <div className="p-12 text-center">
              <RefreshCw className="mx-auto mb-3 h-7 w-7 animate-spin text-[#2a78d6]" />
              <p className="text-sm text-slate-500">Reading call records…</p>
            </div>
          ) : history.length === 0 ? (
            <div className="p-12 text-center">
              <PhoneCall className="mx-auto mb-3 h-10 w-10 text-slate-300" />
              <h4 className="text-sm font-semibold text-slate-700">No calls recorded yet</h4>
              <p className="mx-auto mt-1 max-w-md text-xs text-slate-500">
                {data?.ready === false
                  ? 'The agent has not run since call recording was added. Start the worker and make a call.'
                  : 'Make a call from the helpline and it will appear here the moment it ends.'}
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-sm">
                <thead className="frost-well text-[11px] tracking-wide text-slate-500 uppercase">
                  <tr>
                    <th className="px-5 py-2.5 font-semibold">Time</th>
                    <th className="px-5 py-2.5 font-semibold">Caller</th>
                    <th className="px-5 py-2.5 font-semibold">Channel</th>
                    <th className="px-5 py-2.5 font-semibold">Length</th>
                    <th className="px-5 py-2.5 font-semibold">Reply</th>
                    <th className="px-5 py-2.5 font-semibold">Outcome</th>
                    <th className="px-5 py-2.5 font-semibold">What happened</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/70">
                  {history.map((call) => (
                    <tr key={call.id} className="transition-colors hover:bg-white/50">
                      <td className="px-5 py-3 whitespace-nowrap text-slate-600 tabular-nums">
                        {formatClock(call.startedAt)}
                        <span className="ml-2 text-[11px] text-slate-400">
                          {formatDay(call.startedAt)}
                        </span>
                      </td>
                      <td className="px-5 py-3 whitespace-nowrap">
                        <span className="rounded-md bg-white/70 px-2 py-0.5 font-mono text-[11px] text-slate-500">
                          {call.callerRef}
                        </span>
                        {call.returning && (
                          <span className="ml-1.5 text-[11px] text-[#2a78d6]">returning</span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-xs whitespace-nowrap text-slate-600">
                        {CHANNEL_LABELS[call.channel] ?? call.channel}
                      </td>
                      <td className="px-5 py-3 text-xs whitespace-nowrap text-slate-600 tabular-nums">
                        {formatDuration(call.durationSeconds)}
                      </td>
                      <td className="px-5 py-3 text-xs whitespace-nowrap text-slate-600 tabular-nums">
                        {call.responseMs != null ? `${(call.responseMs / 1000).toFixed(2)}s` : '—'}
                      </td>
                      <td className="px-5 py-3 whitespace-nowrap">
                        {call.outcome === 'success' ? (
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#0ca30c]/25 bg-[#0ca30c]/10 px-2.5 py-0.5 text-[11px] font-semibold text-[#0ca30c]">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Successful
                          </span>
                        ) : call.outcome === 'failed' ? (
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#b02525]/25 bg-[#b02525]/10 px-2.5 py-0.5 text-[11px] font-semibold text-[#b02525]">
                            <XCircle className="h-3.5 w-3.5" />
                            Failed
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#2a78d6]/25 bg-[#2a78d6]/10 px-2.5 py-0.5 text-[11px] font-semibold text-[#2a78d6]">
                            <Radio className="h-3.5 w-3.5" />
                            On the line
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {SIGNAL_LABELS.filter(({ key }) => call.signals[key]).map(
                            ({ key, label }) => (
                              <span
                                key={key}
                                className="rounded-md bg-white/70 px-1.5 py-0.5 text-[11px] text-slate-500"
                              >
                                {label}
                              </span>
                            )
                          )}
                          {call.outcome === 'failed' && call.failureType && (
                            <span className="text-[11px] text-slate-500">
                              {FAILURE_LABELS[call.failureType] ?? call.failureType}
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* ------------------------------------------------------- privacy */}
          <div className="frost-well flex items-start gap-2.5 px-5 py-3.5 text-[11px] leading-relaxed text-slate-500">
            <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" />
            <p>
              No caller detail is shown here because none is stored. The call record has columns for
              counts, timings and outcome flags and no column that could hold a name, a location, a
              phone number, a medical detail or a line of transcript. The caller handle above is a
              truncated SHA-256 of the participant identity — enough to tell two calls apart, and
              nothing else.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
