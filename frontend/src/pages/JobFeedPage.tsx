import React, { useEffect, useState } from 'react';
import { RefreshCw, ExternalLink, Sparkles, FileCheck2, Search } from 'lucide-react';
import { apiFetch } from '../api/client';
import { CareerProfile, JobDetail, JobItem } from '../types';

export default function JobFeedPage() {
  const [jobs, setJobs] = useState<JobItem[]>([]);
  const [profiles, setProfiles] = useState<CareerProfile[]>([]);
  const [selected, setSelected] = useState<JobDetail | null>(null);
  const [q, setQ] = useState('');
  const [profileFilter, setProfileFilter] = useState('');
  const [fresherOnly, setFresherOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [atsReport, setAtsReport] = useState<any | null>(null);

  const load = async () => {
    const params = new URLSearchParams();
    if (q) params.set('q', q);
    if (profileFilter) params.set('career_profile_id', profileFilter);
    if (fresherOnly) params.set('fresher_only', 'true');
    const [jData, pData] = await Promise.all([
      apiFetch<JobItem[]>(`/api/v1/jobs?${params.toString()}`),
      apiFetch<CareerProfile[]>('/api/v1/career-profiles'),
    ]);
    setJobs(jData);
    setProfiles(pData);
  };

  useEffect(() => {
    load().catch(console.error);
  }, [profileFilter, fresherOnly]);

  const discoverNow = async () => {
    setBusy(true);
    setMsg('Discovering live jobs from enabled permitted sources…');
    try {
      const res = await apiFetch<any>('/api/v1/jobs/discover?limit_per_source=15', { method: 'POST' });
      setMsg(`Fetched ${res.discovery.total_fetched} jobs (${res.discovery.total_inserted} new). Matched ${res.matching.total} active jobs.`);
      await load();
    } catch (e: any) {
      setMsg(`Discovery error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const openDetail = async (id: string) => {
    setAtsReport(null);
    const d = await apiFetch<JobDetail>(`/api/v1/jobs/${id}`);
    setSelected(d);
  };

  const atsOptimizeJob = async (jobId: string, baseVersionId?: string) => {
    setBusy(true);
    setMsg('Running Advanced ATS Optimization (#5.1): analyzing JD, comparing resume, exporting single-column PDF/DOCX/LaTeX…');
    try {
      const qs = baseVersionId ? `?base_version_id=${encodeURIComponent(baseVersionId)}&fetch_web=false` : '?fetch_web=false';
      const rep = await apiFetch<any>(`/api/v1/resumes/ats-optimize/${jobId}${qs}`, { method: 'POST' });
      setAtsReport(rep);
      setMsg(`ATS Optimization complete: ${rep.compatibility_report.original_estimate.total_score} → ${rep.compatibility_report.modified_estimate.total_score}/100 (internal estimate).`);
    } catch (e: any) {
      setMsg(`ATS Optimize error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const tailorForJob = async (jobId: string) => {
    setBusy(true);
    try {
      await apiFetch(`/api/v1/resumes/tailor/${jobId}`, { method: 'POST' });
      setMsg('Tailored resume version created (PDF/DOCX/LaTeX). Check Resume Studio to review & approve.');
    } catch (e: any) {
      setMsg(`Tailor error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const prepareApp = async (jobId: string) => {
    setBusy(true);
    try {
      await apiFetch('/api/v1/applications/prepare', {
        method: 'POST',
        body: JSON.stringify({ job_id: jobId }),
      });
      setMsg('Application prepared and queued for approval in Pipeline.');
    } catch (e: any) {
      setMsg(`Prepare error: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const scoreBadge = (score?: number) => {
    if (score == null) return 'bg-slate-800 text-slate-400';
    if (score >= 85) return 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40';
    if (score >= 70) return 'bg-indigo-500/20 text-indigo-300 border border-indigo-500/40';
    if (score >= 55) return 'bg-amber-500/20 text-amber-300 border border-amber-500/40';
    return 'bg-slate-800 text-slate-400';
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Job Feed & Dynamic Match Explorer</h1>
          <p className="text-sm text-slate-400">Live roles evaluated against every career profile and resume version.</p>
        </div>
        <button
          onClick={discoverNow}
          disabled={busy}
          className="flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-sm font-medium text-white"
        >
          <RefreshCw size={15} className={busy ? 'animate-spin' : ''} />
          Sync Job Sources
        </button>
      </div>

      {msg && <div className="p-3 rounded-lg bg-slate-900 border border-indigo-500/40 text-xs text-indigo-200">{msg}</div>}

      <div className="flex flex-wrap items-center gap-3 p-3 rounded-xl bg-slate-900 border border-slate-800">
        <div className="flex items-center gap-2 flex-1 min-w-[200px] bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5">
          <Search size={15} className="text-slate-500" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
            placeholder="Search title, company, or skill…"
            className="bg-transparent text-sm text-white outline-none w-full"
          />
        </div>
        <select
          value={profileFilter}
          onChange={(e) => setProfileFilter(e.target.value)}
          className="bg-slate-950 border border-slate-800 text-sm text-slate-200 rounded-lg px-3 py-1.5"
        >
          <option value="">All Career Profiles</option>
          {profiles.map((p) => (
            <option key={p.id} value={p.id}>{p.name}</option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
          <input type="checkbox" checked={fresherOnly} onChange={(e) => setFresherOnly(e.target.checked)} />
          Fresher Eligible Only
        </label>
        <button onClick={load} className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-white">Apply</button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-6 space-y-3 max-h-[68vh] overflow-y-auto pr-1">
          {jobs.length === 0 ? (
            <div className="p-8 text-center rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-400">
              No jobs discovered yet. Click <strong>Sync Job Sources</strong> to pull real listings from permitted public APIs.
            </div>
          ) : (
            jobs.map((job) => (
              <div
                key={job.id}
                onClick={() => openDetail(job.id)}
                className={`p-4 rounded-xl border cursor-pointer transition ${
                  selected?.id === job.id ? 'bg-slate-900 border-indigo-500' : 'bg-slate-900/70 border-slate-800 hover:border-slate-700'
                }`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h3 className="font-semibold text-white">{job.title}</h3>
                    <div className="text-xs text-slate-400 mt-0.5">
                      {job.company} · {job.location || 'Unspecified'} · {job.source_name}
                    </div>
                  </div>
                  <span className={`px-2.5 py-1 rounded-full text-xs font-semibold ${scoreBadge(job.match_summary?.overall_score)}`}>
                    {job.match_summary ? `${job.match_summary.overall_score}/100` : 'Unscored'}
                  </span>
                </div>
                {job.match_summary && (
                  <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
                    <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                      {job.match_summary.eligibility_status}
                    </span>
                    {job.match_summary.best_career_profile_name && (
                      <span className="px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300">
                        {job.match_summary.best_career_profile_name}
                      </span>
                    )}
                    {job.match_summary.in_review_queue && (
                      <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-300">Review Queue</span>
                    )}
                  </div>
                )}
              </div>
            ))
          )}
        </div>

        <div className="lg:col-span-6">
          {selected ? (
            <div className="p-5 rounded-xl bg-slate-900 border border-slate-800 space-y-4 max-h-[68vh] overflow-y-auto">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-white">{selected.title}</h2>
                  <p className="text-sm text-slate-400">
                    {selected.company} · {selected.location || 'Unspecified'} · {selected.experience_raw || 'Exp unspecified'}
                  </p>
                </div>
                <a href={selected.application_url} target="_blank" rel="noreferrer" className="text-indigo-400 hover:text-indigo-300">
                  <ExternalLink size={18} />
                </a>
              </div>

              <div className="flex flex-wrap gap-2">
                <button onClick={() => atsOptimizeJob(selected.id, selected.match_summary?.best_resume_version_id)} disabled={busy} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-medium text-white">
                  <Sparkles size={14} /> ATS Optimize (#5.1)
                </button>
                <button onClick={() => tailorForJob(selected.id)} disabled={busy} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-medium text-white">
                  <Sparkles size={14} /> Quick Tailor
                </button>
                <button onClick={() => prepareApp(selected.id)} disabled={busy} className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white">
                  <FileCheck2 size={14} /> Prepare Application
                </button>
              </div>

              {atsReport && (
                <div className="p-3.5 rounded-lg bg-slate-950 border border-violet-500/40 space-y-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-violet-300">Before / After Internal ATS Compatibility Estimate</span>
                    <span className="font-bold text-white">
                      {atsReport.compatibility_report.original_estimate.total_score} → {atsReport.compatibility_report.modified_estimate.total_score}/100
                      {' '}({atsReport.compatibility_report.score_delta >= 0 ? '+' : ''}{atsReport.compatibility_report.score_delta})
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400 italic">{atsReport.compatibility_report.disclaimer}</p>
                  <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                    {Object.entries(atsReport.compatibility_report.modified_estimate.breakdown).map(([k, v]: [string, any]) => (
                      <div key={k} className="flex justify-between px-2 py-1 rounded bg-slate-900 text-slate-300">
                        <span className="capitalize">{k.replace(/_/g, ' ')}</span>
                        <span className="text-white font-medium">{v.score}/{v.max}</span>
                      </div>
                    ))}
                  </div>
                  <div className="text-emerald-300">Newly Matched: {atsReport.compatibility_report.newly_matched_keywords.join(', ') || 'None'}</div>
                  <div className="text-amber-300">Transferable: {atsReport.missing_skills_report.partially_matched_transferable.join(', ') || 'None'}</div>
                  <div className="text-rose-300">Missing (NOT fabricated): {atsReport.missing_skills_report.mandatory_missing.join(', ') || 'None'}</div>
                  <div className="flex gap-2 pt-1">
                    <a href={atsReport.exports.pdf} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-white uppercase text-[11px]">PDF</a>
                    <a href={atsReport.exports.docx} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-white uppercase text-[11px]">DOCX</a>
                    <a href={atsReport.exports.tex} className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-white uppercase text-[11px]">LaTeX</a>
                  </div>
                </div>
              )}

              {selected.match_summary && (
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800 space-y-2 text-xs">
                  <div className="font-semibold text-white">Match Summary: {selected.match_summary.overall_score}/100 ({selected.match_summary.classification})</div>
                  <p className="text-slate-300">{selected.match_summary.explanation}</p>
                  <div className="text-emerald-300">Matched: {selected.match_summary.matched_skills.join(', ') || 'None yet'}</div>
                  <div className="text-amber-300">Transferable: {selected.match_summary.transferable_skills.join(', ') || 'None'}</div>
                  <div className="text-rose-300">Missing: {selected.match_summary.missing_skills.join(', ') || 'None'}</div>
                </div>
              )}

              {selected.resume_matches.length > 0 && (
                <div>
                  <h3 className="text-xs font-semibold text-slate-400 uppercase mb-2">Resume Ranking</h3>
                  <div className="space-y-2">
                    {selected.resume_matches.map((rm) => (
                      <div key={rm.id} className={`p-2.5 rounded-lg border text-xs ${rm.is_selected ? 'border-emerald-500/40 bg-emerald-500/10' : 'border-slate-800 bg-slate-950'}`}>
                        <div className="flex justify-between font-medium text-white">
                          <span>#{rm.rank} {rm.resume_name} ({rm.version_label})</span>
                          <span>{rm.total_score}/100</span>
                        </div>
                        <div className="text-slate-400 mt-1">
                          Skills {rm.skill_score}/30 · Projects {rm.project_score}/20 · Exp {rm.experience_score}/20 · Edu {rm.education_score}/10 · Role {rm.role_score}/10 · Loc {rm.location_score}/5
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <h3 className="text-xs font-semibold text-slate-400 uppercase mb-1">Description</h3>
                <pre className="whitespace-pre-wrap font-sans text-xs text-slate-300 leading-relaxed">{selected.description.slice(0, 3000)}</pre>
              </div>
            </div>
          ) : (
            <div className="p-8 text-center rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-500">
              Select a job to inspect per-profile scores, resume ranking, matched/transferable/missing skills, and actions.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
