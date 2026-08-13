'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  ChevronRight,
  Clock,
  FileText,
  Filter,
  MapPin,
  PhoneCall,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  User,
  X,
} from 'lucide-react';

export interface EscalationRequest {
  id: number;
  reference_id: string;
  user_id: string;
  caller_name?: string | null;
  caller_location?: string | null;
  contact_number?: string | null;
  reason: string;
  summary: string;
  checked_actions?: string | null;
  urgency: 'low' | 'medium' | 'high' | 'emergency';
  status: 'open' | 'in_progress' | 'resolved';
  language: string;
  preferred_followup: string;
  created_at: string;
  updated_at: string;
}

export function EscalationDashboard({ embedded = false }: { embedded?: boolean }) {
  const [requests, setRequests] = useState<EscalationRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'open' | 'in_progress' | 'resolved'>(
    'all'
  );
  const [urgencyFilter, setUrgencyFilter] = useState<string>('all');
  const [selectedTicket, setSelectedTicket] = useState<EscalationRequest | null>(null);
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  const fetchEscalations = async (isManual = false) => {
    if (isManual) setRefreshing(true);
    try {
      const res = await fetch('/api/escalations');
      const data = await res.json();
      if (data.success && Array.isArray(data.escalations)) {
        setRequests(data.escalations);
      }
    } catch (err) {
      console.error('Failed to fetch escalation requests:', err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchEscalations();
    const interval = setInterval(() => fetchEscalations(), 5000);
    return () => clearInterval(interval);
  }, []);

  const handleUpdateStatus = async (
    reference_id: string,
    newStatus: 'open' | 'in_progress' | 'resolved'
  ) => {
    setUpdatingId(reference_id);
    try {
      const res = await fetch('/api/escalations', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reference_id, status: newStatus }),
      });
      const data = await res.json();
      if (data.success) {
        setRequests((prev) =>
          prev.map((item) =>
            item.reference_id === reference_id ? { ...item, status: newStatus } : item
          )
        );
        if (selectedTicket?.reference_id === reference_id) {
          setSelectedTicket((prev) => (prev ? { ...prev, status: newStatus } : null));
        }
      }
    } catch (err) {
      console.error('Failed to update status:', err);
    } finally {
      setUpdatingId(null);
    }
  };

  const filteredRequests = useMemo(() => {
    return requests.filter((req) => {
      const matchesStatus = statusFilter === 'all' || req.status === statusFilter;
      const matchesUrgency =
        urgencyFilter === 'all' || req.urgency.toLowerCase() === urgencyFilter.toLowerCase();
      const q = searchQuery.toLowerCase().trim();
      const matchesSearch =
        !q ||
        req.reference_id.toLowerCase().includes(q) ||
        (req.caller_name && req.caller_name.toLowerCase().includes(q)) ||
        (req.caller_location && req.caller_location.toLowerCase().includes(q)) ||
        req.reason.toLowerCase().includes(q) ||
        req.summary.toLowerCase().includes(q);

      return matchesStatus && matchesUrgency && matchesSearch;
    });
  }, [requests, statusFilter, urgencyFilter, searchQuery]);

  const stats = useMemo(() => {
    const total = requests.length;
    const open = requests.filter((r) => r.status === 'open').length;
    const inProgress = requests.filter((r) => r.status === 'in_progress').length;
    const resolved = requests.filter((r) => r.status === 'resolved').length;
    const emergency = requests.filter(
      (r) => r.urgency === 'emergency' && r.status !== 'resolved'
    ).length;
    return { total, open, inProgress, resolved, emergency };
  }, [requests]);

  const getUrgencyBadge = (urgency: string) => {
    switch (urgency.toLowerCase()) {
      case 'emergency':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-red-200 bg-red-100 px-2.5 py-0.5 text-xs font-semibold text-red-800">
            <AlertTriangle className="h-3.5 w-3.5 animate-pulse text-red-600" />
            EMERGENCY
          </span>
        );
      case 'high':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-orange-200 bg-orange-100 px-2.5 py-0.5 text-xs font-semibold text-orange-800">
            <AlertCircle className="h-3.5 w-3.5 text-orange-600" />
            HIGH
          </span>
        );
      case 'medium':
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800">
            <Clock className="h-3.5 w-3.5 text-amber-600" />
            MEDIUM
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-100 px-2.5 py-0.5 text-xs font-semibold text-blue-800">
            LOW
          </span>
        );
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'open':
        return (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-200 bg-rose-50 px-3 py-1 text-xs font-semibold text-rose-700">
            <span className="h-2 w-2 animate-ping rounded-full bg-rose-500" />
            Open
          </span>
        );
      case 'in_progress':
        return (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-700">
            <span className="h-2 w-2 rounded-full bg-amber-500" />
            In Progress
          </span>
        );
      case 'resolved':
        return (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
            Resolved
          </span>
        );
      default:
        return null;
    }
  };

  return (
    <div className="min-h-screen p-4 font-sans text-slate-900 sm:p-6 md:p-8">
      <div aria-hidden className="scene-daylight" />

      <div className="mx-auto max-w-7xl space-y-6">
        {/* Header Bar */}
        <header className="frost flex flex-col justify-between gap-4 rounded-2xl p-6 md:flex-row md:items-center">
          <div className="flex items-center gap-4">
            {!embedded && (
              <Link
                href="/"
                className="inline-flex items-center gap-2 rounded-xl bg-white/70 px-3 py-1.5 text-sm font-medium text-slate-600 transition-colors hover:bg-white"
              >
                <ArrowLeft className="h-4 w-4" /> Voice Assistant
              </Link>
            )}
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-red-600 text-white shadow-md shadow-red-200">
              <ShieldAlert className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-bold text-slate-900">Human Escalation Dashboard</h1>
                <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
                  Live Sync
                </span>
              </div>
              <p className="mt-0.5 text-xs text-slate-500">
                Rakshak Voice AI • Emergency Dispatch & Human Intervention Operations Center
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {!embedded && (
              <Link
                href="/dashboard"
                className="inline-flex items-center gap-2 rounded-xl bg-white/70 px-3.5 py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-white"
              >
                <BarChart3 className="h-4 w-4" /> Call Analytics
              </Link>
            )}
            <button
              onClick={() => fetchEscalations(true)}
              disabled={refreshing}
              className="frost-hover inline-flex items-center gap-2 rounded-xl bg-white/70 px-3.5 py-2 text-sm font-medium text-slate-700 disabled:opacity-50"
            >
              <RefreshCw
                className={`h-4 w-4 ${refreshing ? 'animate-spin text-red-600' : 'text-slate-500'}`}
              />
              Refresh
            </button>
          </div>
        </header>

        {/* Stats Metrics Grid */}
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <div className="frost frost-hover relative overflow-hidden rounded-2xl p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-semibold tracking-wider text-slate-500 uppercase">
                  Total Escalations
                </p>
                <h3 className="mt-1 text-2xl font-bold text-slate-900">{stats.total}</h3>
              </div>
              <div className="rounded-xl bg-slate-100 p-2.5 text-slate-600">
                <FileText className="h-5 w-5" />
              </div>
            </div>
            <div className="mt-3 text-xs text-slate-400">All recorded human help requests</div>
          </div>

          <div className="frost frost-hover relative overflow-hidden rounded-2xl p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-semibold tracking-wider text-rose-600 uppercase">
                  Open Requests
                </p>
                <h3 className="mt-1 text-2xl font-bold text-rose-600">{stats.open}</h3>
              </div>
              <div className="rounded-xl border border-rose-100 bg-rose-50 p-2.5 text-rose-600">
                <AlertTriangle className="h-5 w-5" />
              </div>
            </div>
            <div className="mt-3 text-xs font-medium text-rose-600">
              Requires immediate officer attention
            </div>
          </div>

          <div className="frost frost-hover relative overflow-hidden rounded-2xl p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-semibold tracking-wider text-amber-600 uppercase">
                  In Progress
                </p>
                <h3 className="mt-1 text-2xl font-bold text-amber-600">{stats.inProgress}</h3>
              </div>
              <div className="rounded-xl border border-amber-100 bg-amber-50 p-2.5 text-amber-600">
                <Activity className="h-5 w-5" />
              </div>
            </div>
            <div className="mt-3 text-xs text-amber-600">Under active human review</div>
          </div>

          <div className="frost frost-hover relative overflow-hidden rounded-2xl p-5">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-xs font-semibold tracking-wider text-emerald-600 uppercase">
                  Resolved
                </p>
                <h3 className="mt-1 text-2xl font-bold text-emerald-600">{stats.resolved}</h3>
              </div>
              <div className="rounded-xl border border-emerald-100 bg-emerald-50 p-2.5 text-emerald-600">
                <CheckCircle2 className="h-5 w-5" />
              </div>
            </div>
            <div className="mt-3 text-xs text-emerald-600">Successfully handled & closed</div>
          </div>
        </div>

        {/* Filter Controls Bar */}
        <div className="frost flex flex-col items-center justify-between gap-4 rounded-2xl p-4 md:flex-row">
          <div className="relative w-full md:w-80">
            <Search className="absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              placeholder="Search by ID, caller, location, or issue..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 pr-4 pl-10 text-sm text-slate-900 placeholder-slate-400 focus:border-red-500 focus:ring-2 focus:ring-red-500/20 focus:outline-none"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="absolute top-1/2 right-3 -translate-y-1/2 text-slate-400 hover:text-slate-600"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>

          <div className="flex w-full flex-wrap items-center justify-between gap-3 md:w-auto md:justify-end">
            {/* Status Filter Tabs */}
            <div className="inline-flex rounded-xl bg-white/60 p-1 text-xs font-medium">
              {(['all', 'open', 'in_progress', 'resolved'] as const).map((status) => (
                <button
                  key={status}
                  onClick={() => setStatusFilter(status)}
                  className={`rounded-lg px-3 py-1.5 capitalize transition-all ${
                    statusFilter === status
                      ? 'bg-white font-semibold text-slate-900 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {status.replace('_', ' ')}
                </button>
              ))}
            </div>

            {/* Urgency Filter */}
            <div className="flex items-center gap-2">
              <Filter className="h-4 w-4 text-slate-400" />
              <select
                value={urgencyFilter}
                onChange={(e) => setUrgencyFilter(e.target.value)}
                className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 focus:ring-2 focus:ring-red-500/20 focus:outline-none"
              >
                <option value="all">All Urgencies</option>
                <option value="emergency">Emergency</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
          </div>
        </div>

        {/* Requests List Grid */}
        {loading ? (
          <div className="frost rounded-2xl p-12 text-center">
            <RefreshCw className="mx-auto mb-3 h-8 w-8 animate-spin text-red-600" />
            <p className="text-sm font-medium text-slate-600">Loading escalation records...</p>
          </div>
        ) : filteredRequests.length === 0 ? (
          <div className="frost rounded-2xl p-12 text-center">
            <ShieldCheck className="mx-auto mb-3 h-12 w-12 text-slate-300" />
            <h4 className="text-base font-semibold text-slate-800">No Escalation Requests Found</h4>
            <p className="mt-1 text-xs text-slate-500">
              {searchQuery || statusFilter !== 'all' || urgencyFilter !== 'all'
                ? 'Try adjusting your search or filters.'
                : 'No calls currently require human escalation.'}
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2 lg:grid-cols-3">
            {filteredRequests.map((req) => (
              <div
                key={req.reference_id}
                className="frost frost-hover flex flex-col justify-between rounded-2xl p-5"
              >
                <div>
                  {/* Top Badges */}
                  <div className="mb-3 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="rounded-md border border-slate-200 bg-slate-100 px-2.5 py-1 font-mono text-xs font-bold text-slate-800">
                        {req.reference_id}
                      </span>
                      {getUrgencyBadge(req.urgency)}
                    </div>
                    {getStatusBadge(req.status)}
                  </div>

                  {/* Caller Details */}
                  <div className="mb-4 space-y-1.5">
                    <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                      <User className="h-4 w-4 shrink-0 text-slate-400" />
                      <span>{req.caller_name || 'Anonymous Caller'}</span>
                    </div>

                    <div className="flex items-center gap-2 text-xs text-slate-600">
                      <MapPin className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <span>{req.caller_location || 'Location Not Specified'}</span>
                    </div>

                    <div className="flex items-center gap-2 text-xs text-slate-600">
                      <PhoneCall className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                      <span>
                        {req.preferred_followup} • {req.contact_number || 'On Call'}
                      </span>
                    </div>
                  </div>

                  {/* Reason Box */}
                  <div className="mb-3 rounded-xl border border-rose-100 bg-rose-50/70 p-3">
                    <p className="line-clamp-2 text-xs font-semibold text-rose-900">{req.reason}</p>
                  </div>

                  {/* Short Summary */}
                  <p className="mb-4 line-clamp-3 rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">
                    {req.summary}
                  </p>
                </div>

                {/* Footer Controls */}
                <div className="flex items-center justify-between gap-2 border-t border-slate-100 pt-3">
                  <span className="text-[11px] text-slate-400">
                    {new Date(req.created_at).toLocaleTimeString([], {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>

                  <div className="flex items-center gap-1.5">
                    {req.status === 'open' && (
                      <button
                        onClick={() => handleUpdateStatus(req.reference_id, 'in_progress')}
                        disabled={updatingId === req.reference_id}
                        className="rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-semibold text-amber-700 transition-colors hover:bg-amber-100"
                      >
                        In Progress
                      </button>
                    )}
                    {req.status !== 'resolved' && (
                      <button
                        onClick={() => handleUpdateStatus(req.reference_id, 'resolved')}
                        disabled={updatingId === req.reference_id}
                        className="rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700 transition-colors hover:bg-emerald-100"
                      >
                        Resolve
                      </button>
                    )}
                    <button
                      onClick={() => setSelectedTicket(req)}
                      className="rounded-lg bg-slate-100 p-1.5 text-slate-500 transition-colors hover:bg-slate-200 hover:text-slate-800"
                      title="Inspect Ticket Details"
                    >
                      <ChevronRight className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Detail Inspection Modal */}
        {selectedTicket && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm">
            <div className="frost max-h-[90vh] w-full max-w-2xl space-y-6 overflow-y-auto rounded-3xl bg-white/90 p-6 shadow-2xl sm:p-8">
              <div className="flex items-start justify-between gap-4 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex items-center gap-3">
                    <span className="rounded-lg border border-slate-200 bg-slate-100 px-3 py-1 font-mono text-base font-bold text-slate-800">
                      {selectedTicket.reference_id}
                    </span>
                    {getUrgencyBadge(selectedTicket.urgency)}
                    {getStatusBadge(selectedTicket.status)}
                  </div>
                  <h3 className="mt-2 text-lg font-bold text-slate-900">
                    Human Escalation Incident Report
                  </h3>
                </div>
                <button
                  onClick={() => setSelectedTicket(null)}
                  className="rounded-full p-2 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              {/* Grid Information */}
              <div className="grid grid-cols-1 gap-4 text-xs sm:grid-cols-2">
                <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                  <span className="mb-1 block font-semibold text-slate-500">WHO NEEDS HELP</span>
                  <p className="text-sm font-semibold text-slate-900">
                    {selectedTicket.caller_name || 'Anonymous Caller'}
                  </p>
                  <p className="mt-0.5 text-slate-500">Caller ID: {selectedTicket.user_id}</p>
                </div>

                <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                  <span className="mb-1 block font-semibold text-slate-500">LOCATION</span>
                  <p className="text-sm font-semibold text-slate-900">
                    {selectedTicket.caller_location || 'Not specified'}
                  </p>
                </div>

                <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                  <span className="mb-1 block font-semibold text-slate-500">FOLLOW-UP METHOD</span>
                  <p className="text-sm font-semibold text-slate-900">
                    {selectedTicket.preferred_followup}
                  </p>
                  <p className="mt-0.5 text-slate-500">
                    Contact: {selectedTicket.contact_number || 'On Line'}
                  </p>
                </div>

                <div className="rounded-xl border border-slate-100 bg-slate-50 p-3.5">
                  <span className="mb-1 block font-semibold text-slate-500">LANGUAGE</span>
                  <p className="text-sm font-semibold text-slate-900">{selectedTicket.language}</p>
                </div>
              </div>

              {/* Reason */}
              <div>
                <h4 className="mb-2 text-xs font-semibold tracking-wider text-slate-500 uppercase">
                  ESCALATION REASON
                </h4>
                <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm font-medium text-rose-900">
                  {selectedTicket.reason}
                </div>
              </div>

              {/* Situation Summary */}
              <div>
                <h4 className="mb-2 text-xs font-semibold tracking-wider text-slate-500 uppercase">
                  SITUATION SUMMARY FOR HUMAN OFFICERS
                </h4>
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs leading-relaxed whitespace-pre-wrap text-slate-800">
                  {selectedTicket.summary}
                </div>
              </div>

              {/* Checked Actions */}
              {selectedTicket.checked_actions && (
                <div>
                  <h4 className="mb-2 text-xs font-semibold tracking-wider text-slate-500 uppercase">
                    SAFETY INSTRUCTIONS & ACTIONS ALREADY CHECKED BY RAKSHAK
                  </h4>
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs leading-relaxed text-emerald-900">
                    {selectedTicket.checked_actions}
                  </div>
                </div>
              )}

              {/* Status Update Actions */}
              <div className="flex items-center justify-between gap-4 border-t border-slate-100 pt-4">
                <span className="text-xs text-slate-400">
                  Created: {new Date(selectedTicket.created_at).toLocaleString()}
                </span>

                <div className="flex items-center gap-2">
                  {selectedTicket.status !== 'open' && (
                    <button
                      onClick={() => handleUpdateStatus(selectedTicket.reference_id, 'open')}
                      className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 transition-colors hover:bg-rose-100"
                    >
                      Reopen
                    </button>
                  )}
                  {selectedTicket.status !== 'in_progress' && (
                    <button
                      onClick={() => handleUpdateStatus(selectedTicket.reference_id, 'in_progress')}
                      className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-700 transition-colors hover:bg-amber-100"
                    >
                      Mark In Progress
                    </button>
                  )}
                  {selectedTicket.status !== 'resolved' && (
                    <button
                      onClick={() => handleUpdateStatus(selectedTicket.reference_id, 'resolved')}
                      className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700 transition-colors hover:bg-emerald-100"
                    >
                      Mark Resolved
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
