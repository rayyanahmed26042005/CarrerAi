import React from 'react';
import { Play, RefreshCw, ShieldAlert, CheckCircle2, AlertTriangle } from 'lucide-react';
import { DashboardOverview } from '../types';

interface Props {
  data: DashboardOverview | null;
  onRunPipeline: () => void;
  onTogglePause: () => void;
  onNavigate: (tab: string) => void;
  busy: boolean;
}

const STAT_CARDS = (d: DashboardOverview) => [
  { label: 'Jobs Discovered Today', value: d.jobs_discovered_today, sub: `${d.jobs_discovered_total} total` },
  { label: 'Eligible Jobs', value: d.eligible_jobs, sub: 'Fresher / 2027 grad' },
  { label: 'Excellent Matches (85+)', value: d.excellent_matches, sub: `${d.strong_matches} strong (70–84)` },
  { label: 'Applications Prepared', value: d.applications_prepared, sub: `${d.applications_pending} pending review` },
  { label: 'Applications Submitted', value: d.applications_submitted, sub: `${d.interviews} interviews` },
  { label: 'Offers / Rejections', value: `${d.offers} / ${d.rejections}`, sub: 'Lifecycle tracked' },
  { label: 'Recruiters Discovered', value: d.recruiters_discovered, sub: 'Source-verified' },
  { label: 'Emails Drafted / Sent', value: `${d.emails_drafted} / ${d.emails_sent}`, sub: `${d.recruiter_responses} responses` },
  { label: 'Follow-Ups Due', value: d.follow_ups_due, sub: '5–7 business day cadence' },
  { label: 'Pending Approvals', value: d.pending_approvals, sub: 'Human-in-the-loop' },
  { label: 'Career Profiles', value: d.career_profiles_count, sub: 'Unlimited & editable' },
  { label: 'Resumes / Versions', value: `${d.resumes_count} / ${d.resume_versions_count}`, sub: 'Originals preserved' },
];

export default function OverviewPage({ data, onRunPipeline, onTogglePause, onNavigate, busy }: Props) {
  if (!data) return <div className="text-slate-400 p-8">Loading live dashboard data…</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Career Command Center</h1>
          <p className="text-sm text-slate-400">
            Rayyan Mujtaba Musab · B.Tech IT (2027), KMIT Hyderabad · Multi-Profile Autonomous Job Search
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={onTogglePause}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border transition ${
              data.automation_paused
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40 hover:bg-emerald-500/25'
                : 'bg-amber-500/15 text-amber-300 border-amber-500/40 hover:bg-amber-500/25'
            }`}
          >
            {data.automation_paused ? <CheckCircle2 size={16} /> : <ShieldAlert size={16} />}
            {data.automation_paused ? 'Resume Automation' : 'Pause Automation'}
          </button>
          <button
            onClick={onRunPipeline}
            disabled={busy || data.automation_paused}
            className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white transition"
          >
            {busy ? <RefreshCw size={16} className="animate-spin" /> : <Play size={16} />}
            Run Discovery & Matching
          </button>
        </div>
      </div>

      {data.automation_paused && (
        <div className="flex items-center gap-3 p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-sm">
          <AlertTriangle size={18} />
          Global kill-switch is ON. Autonomous discovery, tailoring, and scheduled workflows are paused.
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {STAT_CARDS(data).map((card) => (
          <div key={card.label} className="p-4 rounded-xl bg-slate-900 border border-slate-800 hover:border-slate-700 transition">
            <div className="text-xs font-medium text-slate-400 uppercase tracking-wide">{card.label}</div>
            <div className="mt-2 text-2xl font-bold text-white">{card.value}</div>
            <div className="mt-1 text-xs text-slate-500">{card.sub}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800">
          <h2 className="text-sm font-semibold text-white uppercase tracking-wide mb-4">Daily Safety Quotas</h2>
          <div className="space-y-3">
            {data.quotas.map((q) => {
              const pct = Math.min(100, Math.round((q.used_count / Math.max(1, q.max_limit)) * 100));
              return (
                <div key={q.quota_type}>
                  <div className="flex justify-between text-xs text-slate-300 mb-1">
                    <span className="capitalize">{q.quota_type.replace(/_/g, ' ')}</span>
                    <span>
                      {q.used_count} / {q.max_limit}
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div className="h-full bg-indigo-500 rounded-full" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="p-5 rounded-xl bg-slate-900 border border-slate-800 flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-white uppercase tracking-wide mb-3">Quick Actions</h2>
            <p className="text-sm text-slate-400 mb-4">
              CareerPilot AI never fabricates skills, jobs, or recruiter contacts. Start by uploading your real resumes in
              Resume Studio, then run Discovery to pull live roles from permitted public APIs.
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <button onClick={() => onNavigate('resumes')} className="p-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-left text-sm font-medium text-white transition">
              Open Resume Studio →
            </button>
            <button onClick={() => onNavigate('jobs')} className="p-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-left text-sm font-medium text-white transition">
              Explore Job Feed →
            </button>
            <button onClick={() => onNavigate('pipeline')} className="p-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-left text-sm font-medium text-white transition">
              Application Pipeline →
            </button>
            <button onClick={() => onNavigate('agents')} className="p-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-left text-sm font-medium text-white transition">
              Approvals & Agents →
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
