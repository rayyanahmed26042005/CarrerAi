import React, { useEffect, useState } from 'react';
import { apiFetch } from '../api/client';
import { ApplicationItem } from '../types';

const STATUSES = ['PREPARED', 'APPROVAL_PENDING', 'SUBMITTED', 'SCREENING', 'INTERVIEW', 'OFFER', 'REJECTED'];

export default function PipelinePage() {
  const [apps, setApps] = useState<ApplicationItem[]>([]);

  const load = async () => {
    setApps(await apiFetch<ApplicationItem[]>('/api/v1/applications'));
  };

  useEffect(() => {
    load().catch(console.error);
  }, []);

  const updateStatus = async (id: string, status: string) => {
    await apiFetch(`/api/v1/applications/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    });
    await load();
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white">Application Pipeline</h1>
        <p className="text-sm text-slate-400">Discovered → Matched → Prepared → Approval Pending → Submitted → Screening → Interview → Offer / Rejected</p>
      </div>

      {apps.length === 0 ? (
        <div className="p-8 text-center rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-400">
          No applications prepared yet. Open a job in the Job Feed and click <strong>Prepare Application</strong>.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-950 text-xs uppercase text-slate-400 border-b border-slate-800">
              <tr>
                <th className="p-3">Role</th>
                <th className="p-3">Company</th>
                <th className="p-3">Profile / Resume</th>
                <th className="p-3">Status</th>
                <th className="p-3">Updated</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {apps.map((a) => (
                <tr key={a.id} className="hover:bg-slate-800/40">
                  <td className="p-3 font-medium text-white">{a.job_title}</td>
                  <td className="p-3 text-slate-300">{a.company}</td>
                  <td className="p-3 text-xs text-slate-400">{a.career_profile_name || '—'} · {a.resume_label || 'Master'}</td>
                  <td className="p-3">
                    <select
                      value={a.status}
                      onChange={(e) => updateStatus(a.id, e.target.value)}
                      className="bg-slate-950 border border-slate-700 rounded px-2 py-1 text-xs text-white"
                    >
                      {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </td>
                  <td className="p-3 text-xs text-slate-500">{new Date(a.updated_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
