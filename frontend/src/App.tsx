import React, { useEffect, useState } from 'react';
import { LayoutDashboard, Briefcase, FileText, GitPullRequest, Mail, Bot, Shield } from 'lucide-react';
import { apiFetch } from './api/client';
import { DashboardOverview } from './types';
import OverviewPage from './pages/OverviewPage';
import JobFeedPage from './pages/JobFeedPage';
import ResumeStudioPage from './pages/ResumeStudioPage';
import PipelinePage from './pages/PipelinePage';
import OutreachPage from './pages/OutreachPage';
import AgentsPage from './pages/AgentsPage';

const NAV = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'jobs', label: 'Job Feed', icon: Briefcase },
  { id: 'resumes', label: 'Resume Studio', icon: FileText },
  { id: 'pipeline', label: 'Pipeline', icon: GitPullRequest },
  { id: 'outreach', label: 'Outreach', icon: Mail },
  { id: 'agents', label: 'Agents & Ops', icon: Bot },
];

export default function App() {
  const [tab, setTab] = useState('overview');
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [busy, setBusy] = useState(false);

  const loadOverview = async () => {
    try {
      setOverview(await apiFetch<DashboardOverview>('/api/v1/dashboard/overview'));
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    loadOverview();
  }, [tab]);

  const runPipeline = async () => {
    setBusy(true);
    try {
      await apiFetch('/api/v1/workflows/run?workflow_type=job_discovery', { method: 'POST' });
      await loadOverview();
    } finally {
      setBusy(false);
    }
  };

  const togglePause = async () => {
    if (!overview) return;
    await apiFetch(`/api/v1/user/automation-pause?paused=${!overview.automation_paused}`, { method: 'POST' });
    await loadOverview();
  };

  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      <aside className="w-60 shrink-0 border-r border-slate-800 bg-slate-950 flex flex-col">
        <div className="p-5 border-b border-slate-800">
          <div className="flex items-center gap-2 text-indigo-400 font-bold text-lg">
            <Shield size={20} /> CareerPilot AI
          </div>
          <p className="text-[11px] text-slate-500 mt-1">Autonomous Career Platform</p>
        </div>
        <nav className="flex-1 p-3 space-y-1">
          {NAV.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition ${
                  active ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:bg-slate-900 hover:text-white'
                }`}
              >
                <Icon size={17} />
                {item.label}
              </button>
            );
          })}
        </nav>
        <div className="p-4 border-t border-slate-800 text-[11px] text-slate-500">
          Truth-first · Quota-enforced<br />Draft-by-default outreach
        </div>
      </aside>

      <main className="flex-1 p-6 overflow-y-auto">
        {tab === 'overview' && (
          <OverviewPage data={overview} onRunPipeline={runPipeline} onTogglePause={togglePause} onNavigate={setTab} busy={busy} />
        )}
        {tab === 'jobs' && <JobFeedPage />}
        {tab === 'resumes' && <ResumeStudioPage />}
        {tab === 'pipeline' && <PipelinePage />}
        {tab === 'outreach' && <OutreachPage />}
        {tab === 'agents' && <AgentsPage />}
      </main>
    </div>
  );
}
