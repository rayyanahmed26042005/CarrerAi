import React, { useEffect, useState } from 'react';
import { Send, Ban } from 'lucide-react';
import { apiFetch } from '../api/client';
import { EmailMessageItem, RecruiterItem } from '../types';

export default function OutreachPage() {
  const [recruiters, setRecruiters] = useState<RecruiterItem[]>([]);
  const [emails, setEmails] = useState<EmailMessageItem[]>([]);
  const [toEmail, setToEmail] = useState('');
  const [purpose, setPurpose] = useState('recruiter_outreach');
  const [msg, setMsg] = useState('');

  const load = async () => {
    const [r, e] = await Promise.all([
      apiFetch<RecruiterItem[]>('/api/v1/recruiters'),
      apiFetch<EmailMessageItem[]>('/api/v1/emails'),
    ]);
    setRecruiters(r);
    setEmails(e);
  };

  useEffect(() => {
    load().catch(console.error);
  }, []);

  const draftEmail = async () => {
    if (!toEmail.trim()) return;
    await apiFetch('/api/v1/emails/draft', {
      method: 'POST',
      body: JSON.stringify({ to_email: toEmail.trim(), purpose }),
    });
    setToEmail('');
    setMsg('Draft created and queued for approval (draft-first safety mode).');
    await load();
  };

  const pushGmail = async (id: string) => {
    const res = await apiFetch<any>(`/api/v1/emails/${id}/push-gmail-draft`, { method: 'POST' });
    setMsg(res.ok ? `Synced to Gmail drafts (${res.mode}).` : `Gmail note: ${res.error}`);
    await load();
  };

  const suppress = async (id: string, val: boolean) => {
    await apiFetch(`/api/v1/recruiters/${id}/suppress?do_not_contact=${val}`, { method: 'POST' });
    await load();
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-white">Recruiter Outreach & Gmail</h1>
        <p className="text-sm text-slate-400">Evidence-verified contacts only. Draft-and-approval by default with suppression list enforcement.</p>
      </div>
      {msg && <div className="p-3 rounded-lg bg-slate-900 border border-indigo-500/40 text-xs text-indigo-200">{msg}</div>}

      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 flex flex-wrap gap-3">
        <input value={toEmail} onChange={(e) => setToEmail(e.target.value)} placeholder="Public recruiter email" className="flex-1 min-w-[220px] bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white" />
        <select value={purpose} onChange={(e) => setPurpose(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white">
          <option value="recruiter_outreach">Recruiter Outreach</option>
          <option value="referral">Referral Request</option>
          <option value="follow_up">Follow-Up</option>
        </select>
        <button onClick={draftEmail} className="px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white">Create Truthful Draft</button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
          <h2 className="text-sm font-semibold text-white">Discovered Recruiters ({recruiters.length})</h2>
          {recruiters.length === 0 ? (
            <p className="text-xs text-slate-500">No verified recruiter contacts added yet.</p>
          ) : (
            recruiters.map((r) => (
              <div key={r.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 flex justify-between items-start text-xs">
                <div>
                  <div className="font-semibold text-white">{r.full_name} · {r.company}</div>
                  <div className="text-slate-400">{r.email || 'No email'} · Confidence {Math.round(r.confidence_score * 100)}%</div>
                </div>
                <button onClick={() => suppress(r.id, !r.do_not_contact)} className={`flex items-center gap-1 px-2 py-1 rounded ${r.do_not_contact ? 'bg-rose-500/20 text-rose-300' : 'bg-slate-800 text-slate-300'}`}>
                  <Ban size={12} /> {r.do_not_contact ? 'Suppressed' : 'Suppress'}
                </button>
              </div>
            ))
          )}
        </div>

        <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
          <h2 className="text-sm font-semibold text-white">Email Drafts & Sent ({emails.length})</h2>
          {emails.length === 0 ? (
            <p className="text-xs text-slate-500">No email drafts yet.</p>
          ) : (
            emails.map((e) => (
              <div key={e.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-1.5 text-xs">
                <div className="flex justify-between font-semibold text-white">
                  <span>{e.subject}</span>
                  <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">{e.status}</span>
                </div>
                <div className="text-slate-400">To: {e.to_email}</div>
                <button onClick={() => pushGmail(e.id)} className="flex items-center gap-1 px-2.5 py-1 rounded bg-indigo-600/20 text-indigo-300 hover:bg-indigo-600/30">
                  <Send size={12} /> Push to Gmail Drafts
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
