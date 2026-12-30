import React, { useEffect, useState } from 'react';
import { Check, X, Play } from 'lucide-react';
import { apiFetch } from '../api/client';
import { ApprovalItem, ScheduledJobItem, WorkflowRunItem } from '../types';

export default function AgentsPage() {
  const [runs, setRuns] = useState<WorkflowRunItem[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [schedules, setSchedules] = useState<ScheduledJobItem[]>([]);
  const [integrations, setIntegrations] = useState<Record<string, any> | null>(null);
  const [msg, setMsg] = useState('');

  const load = async () => {
    const [r, a, s, i] = await Promise.all([
      apiFetch<WorkflowRunItem[]>('/api/v1/workflows'),
      apiFetch<ApprovalItem[]>('/api/v1/approvals'),
      apiFetch<ScheduledJobItem[]>('/api/v1/schedules'),
      apiFetch<Record<string, any>>('/api/v1/integrations/status'),
    ]);
    setRuns(r);
    setApprovals(a);
    setSchedules(s);
    setIntegrations(i);
  };

  useEffect(() => {
    load().catch(console.error);
  }, []);

  const decide = async (id: string, decision: 'APPROVED' | 'REJECTED') => {
    await apiFetch(`/api/v1/approvals/${id}/decide`, {
      method: 'POST',
      body: JSON.stringify({ decision }),
    });
    await load();
  };

  const triggerWorkflow = async (workflowType: string) => {
    const run = await apiFetch<WorkflowRunItem>(`/api/v1/workflows/run?workflow_type=${workflowType}`, { method: 'POST' });
    setMsg(`Workflow ${workflowType} finished with status ${run.status}.`);
    await load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Agents, Approvals & Integrations</h1>
          <p className="text-sm text-slate-400">LangGraph orchestrator runs, human-in-the-loop approvals, schedules, and honest integration health.</p>
        </div>
        <button onClick={() => triggerWorkflow('full_pipeline')} className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white">
          <Play size={15} /> Run Full Pipeline
        </button>
      </div>
      {msg && <div className="p-3 rounded-lg bg-slate-900 border border-indigo-500/40 text-xs text-indigo-200">{msg}</div>}

      {integrations && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
          {Object.entries(integrations).map(([k, v]) => (
            <div key={k} className="p-3 rounded-xl bg-slate-900 border border-slate-800 text-xs">
              <div className="uppercase text-slate-400 font-semibold">{k.replace('_', ' ')}</div>
              <div className="mt-1 text-white font-medium">
                {v.connected === true || v.configured === true || v.url_set === true
                  ? 'Configured'
                  : v.dialect || v.active_provider || 'Not connected'}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
          <h2 className="text-sm font-semibold text-white">Pending Approvals ({approvals.filter((a) => a.status === 'PENDING').length})</h2>
          {approvals.length === 0 ? (
            <p className="text-xs text-slate-500">No approval requests yet.</p>
          ) : (
            approvals.map((a) => (
              <div key={a.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs space-y-2">
                <div className="flex justify-between font-semibold text-white">
                  <span>{a.title}</span>
                  <span className="text-slate-400">{a.status}</span>
                </div>
                {a.description && <p className="text-slate-400">{a.description}</p>}
                {a.status === 'PENDING' && (
                  <div className="flex gap-2">
                    <button onClick={() => decide(a.id, 'APPROVED')} className="flex items-center gap-1 px-2.5 py-1 rounded bg-emerald-600 text-white"><Check size={12} /> Approve</button>
                    <button onClick={() => decide(a.id, 'REJECTED')} className="flex items-center gap-1 px-2.5 py-1 rounded bg-rose-600 text-white"><X size={12} /> Reject</button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>

        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
          <h2 className="text-sm font-semibold text-white">Scheduled Workflows ({schedules.length})</h2>
          {schedules.map((s) => (
            <div key={s.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex justify-between items-center text-xs">
              <div>
                <div className="font-semibold text-white">{s.name}</div>
                <div className="text-slate-400">{s.cron_expression} · {s.workflow_type} · {s.last_status || 'Never run'}</div>
              </div>
              <button onClick={() => triggerWorkflow(s.workflow_type)} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-white">Run Now</button>
            </div>
          ))}
        </div>
      </div>

      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
        <h2 className="text-sm font-semibold text-white">Recent LangGraph Workflow Runs</h2>
        {runs.length === 0 ? (
          <p className="text-xs text-slate-500">No workflow runs recorded yet.</p>
        ) : (
          <div className="space-y-2">
            {runs.map((r) => (
              <div key={r.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex flex-wrap justify-between gap-2 text-xs">
                <div>
                  <span className="font-semibold text-white">{r.workflow_type}</span>
                  <span className="text-slate-400 ml-2">via {r.trigger_source}</span>
                </div>
                <div className="text-slate-300">{r.status} · {new Date(r.created_at).toLocaleString()}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
