import React, { useEffect, useState } from 'react';
import { Plus, Upload, Download, Trash2, CheckCircle2 } from 'lucide-react';
import { apiFetch } from '../api/client';
import { CareerProfile, MasterProject, MasterSkill, ResumeItem } from '../types';

export default function ResumeStudioPage() {
  const [profiles, setProfiles] = useState<CareerProfile[]>([]);
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [skills, setSkills] = useState<MasterSkill[]>([]);
  const [projects, setProjects] = useState<MasterProject[]>([]);
  const [subTab, setSubTab] = useState<'resumes' | 'profiles' | 'master'>('resumes');
  const [newProfileName, setNewProfileName] = useState('');
  const [newProfileRoles, setNewProfileRoles] = useState('');
  const [newSkillName, setNewSkillName] = useState('');
  const [newProjectTitle, setNewProjectTitle] = useState('');
  const [newProjectDesc, setNewProjectDesc] = useState('');
  const [newProjectStack, setNewProjectStack] = useState('');
  const [uploadName, setUploadName] = useState('');
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadProfileId, setUploadProfileId] = useState('');
  const [msg, setMsg] = useState('');

  const load = async () => {
    const [p, r, s, pr] = await Promise.all([
      apiFetch<CareerProfile[]>('/api/v1/career-profiles'),
      apiFetch<ResumeItem[]>('/api/v1/resumes'),
      apiFetch<MasterSkill[]>('/api/v1/master/skills'),
      apiFetch<MasterProject[]>('/api/v1/master/projects'),
    ]);
    setProfiles(p);
    setResumes(r);
    setSkills(s);
    setProjects(pr);
  };

  useEffect(() => {
    load().catch(console.error);
  }, []);

  const addProfile = async () => {
    if (!newProfileName.trim()) return;
    await apiFetch('/api/v1/career-profiles', {
      method: 'POST',
      body: JSON.stringify({
        name: newProfileName.trim(),
        target_roles: newProfileRoles.split(',').map((x) => x.trim()).filter(Boolean),
        keywords: newProfileRoles.split(',').map((x) => x.trim().toLowerCase()).filter(Boolean),
      }),
    });
    setNewProfileName('');
    setNewProfileRoles('');
    setMsg('New career profile created.');
    await load();
  };

  const deleteProfile = async (id: string) => {
    await apiFetch(`/api/v1/career-profiles/${id}`, { method: 'DELETE' });
    await load();
  };

  const addSkill = async () => {
    if (!newSkillName.trim()) return;
    await apiFetch('/api/v1/master/skills', {
      method: 'POST',
      body: JSON.stringify({ name: newSkillName.trim(), category: 'Technical', verification_status: 'VERIFIED' }),
    });
    setNewSkillName('');
    await load();
  };

  const addProject = async () => {
    if (!newProjectTitle.trim() || !newProjectDesc.trim()) return;
    await apiFetch('/api/v1/master/projects', {
      method: 'POST',
      body: JSON.stringify({
        title: newProjectTitle.trim(),
        description: newProjectDesc.trim(),
        tech_stack: newProjectStack.split(',').map((x) => x.trim()).filter(Boolean),
        verification_status: 'VERIFIED',
      }),
    });
    setNewProjectTitle('');
    setNewProjectDesc('');
    setNewProjectStack('');
    setMsg('Verified project added to Master Career Profile.');
    await load();
  };

  const uploadResume = async () => {
    if (!uploadFile || !uploadName.trim()) return;
    const fd = new FormData();
    fd.append('file', uploadFile);
    fd.append('name', uploadName.trim());
    fd.append('career_profile_id', uploadProfileId);
    await apiFetch('/api/v1/resumes/upload', { method: 'POST', body: fd });
    setUploadName('');
    setUploadFile(null);
    setMsg('Original resume uploaded and preserved immutably. Skills extracted for review.');
    await load();
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Resume Studio & Master Profile</h1>
          <p className="text-sm text-slate-400">Unlimited career profiles, unlimited resume versions, and centralized verified facts.</p>
        </div>
        <div className="flex gap-2 bg-slate-900 p-1 rounded-lg border border-slate-800">
          {(['resumes', 'profiles', 'master'] as const).map((t) => (
            <button
              key={t}
              onClick={() => setSubTab(t)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium capitalize ${
                subTab === t ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'
              }`}
            >
              {t === 'master' ? 'Master Profile' : t}
            </button>
          ))}
        </div>
      </div>

      {msg && <div className="p-3 rounded-lg bg-slate-900 border border-emerald-500/40 text-xs text-emerald-200">{msg}</div>}

      {subTab === 'resumes' && (
        <div className="space-y-5">
          <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
            <h2 className="text-sm font-semibold text-white">Upload Original Resume (PDF / DOCX / LaTeX / TXT)</h2>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
              <input value={uploadName} onChange={(e) => setUploadName(e.target.value)} placeholder="Resume name (e.g. Edge AI v1)" className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white" />
              <select value={uploadProfileId} onChange={(e) => setUploadProfileId(e.target.value)} className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200">
                <option value="">Link career profile (optional)</option>
                {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              <input type="file" accept=".pdf,.docx,.tex,.txt" onChange={(e) => setUploadFile(e.target.files?.[0] || null)} className="text-xs text-slate-300 file:mr-2 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-slate-800 file:text-white" />
              <button onClick={uploadResume} className="flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white">
                <Upload size={15} /> Upload & Parse
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {resumes.length === 0 ? (
              <div className="col-span-2 p-8 text-center rounded-xl bg-slate-900 border border-slate-800 text-sm text-slate-400">
                No resumes uploaded yet. Upload your original PDF, DOCX, or LaTeX resumes above — originals are never overwritten.
              </div>
            ) : (
              resumes.map((r) => (
                <div key={r.id} className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
                  <div className="flex items-start justify-between">
                    <div>
                      <h3 className="font-semibold text-white">{r.name}</h3>
                      <p className="text-xs text-slate-400">
                        {r.is_original ? 'Original preserved' : 'Custom / Tailored'} · {r.version_count} version(s) · {r.matched_jobs_count} matched jobs · {r.applications_count} apps
                      </p>
                    </div>
                    {r.latest_version?.is_approved && <CheckCircle2 size={16} className="text-emerald-400" />}
                  </div>
                  {r.latest_version && (
                    <div className="text-xs text-slate-300 space-y-1.5">
                      <div>Latest: <strong>{r.latest_version.label}</strong> · Skills: {r.latest_version.skills.length} · Projects: {r.latest_version.projects.length}</div>
                      <div className="flex gap-2 pt-1">
                        {(['pdf', 'docx', 'tex'] as const).map((fmt) => (
                          <a
                            key={fmt}
                            href={`/api/v1/resumes/versions/${r.latest_version!.id}/download/${fmt}`}
                            className="flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-[11px] uppercase text-slate-200"
                          >
                            <Download size={12} /> {fmt}
                          </a>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {subTab === 'profiles' && (
        <div className="space-y-4">
          <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 grid grid-cols-1 md:grid-cols-3 gap-3">
            <input value={newProfileName} onChange={(e) => setNewProfileName(e.target.value)} placeholder="New career profile name" className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white" />
            <input value={newProfileRoles} onChange={(e) => setNewProfileRoles(e.target.value)} placeholder="Target roles (comma-separated)" className="bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-white" />
            <button onClick={addProfile} className="flex items-center justify-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-sm font-medium text-white">
              <Plus size={15} /> Create Profile
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {profiles.map((p) => (
              <div key={p.id} className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-2">
                <div className="flex items-start justify-between">
                  <h3 className="font-semibold text-white">{p.name}</h3>
                  <button onClick={() => deleteProfile(p.id)} className="text-slate-500 hover:text-rose-400"><Trash2 size={14} /></button>
                </div>
                <p className="text-xs text-slate-400">{p.description}</p>
                <div className="flex flex-wrap gap-1 pt-1">
                  {p.target_roles.map((r) => (
                    <span key={r} className="px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 text-[11px]">{r}</span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {subTab === 'master' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
            <h2 className="text-sm font-semibold text-white">Verified Master Skills ({skills.length})</h2>
            <div className="flex gap-2">
              <input value={newSkillName} onChange={(e) => setNewSkillName(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && addSkill()} placeholder="Add skill (e.g. C++, PyTorch, FastAPI)" className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-sm text-white" />
              <button onClick={addSkill} className="px-3 py-1.5 rounded-lg bg-indigo-600 text-xs font-medium text-white">Add</button>
            </div>
            <div className="flex flex-wrap gap-2">
              {skills.map((s) => (
                <span key={s.id} className="px-2.5 py-1 rounded-full bg-slate-800 text-xs text-slate-200 border border-slate-700">
                  {s.name} <span className="text-[10px] text-slate-400">({s.verification_status === 'VERIFIED' ? 'verified' : 'review'})</span>
                </span>
              ))}
            </div>
          </div>

          <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3">
            <h2 className="text-sm font-semibold text-white">Verified Master Projects ({projects.length})</h2>
            <input value={newProjectTitle} onChange={(e) => setNewProjectTitle(e.target.value)} placeholder="Project title" className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-sm text-white" />
            <input value={newProjectStack} onChange={(e) => setNewProjectStack(e.target.value)} placeholder="Tech stack (comma-separated)" className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-sm text-white" />
            <textarea value={newProjectDesc} onChange={(e) => setNewProjectDesc(e.target.value)} placeholder="Verified project description & real metrics" rows={2} className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-1.5 text-sm text-white" />
            <button onClick={addProject} className="px-3 py-1.5 rounded-lg bg-indigo-600 text-xs font-medium text-white">Add Verified Project</button>
            <div className="space-y-2 pt-2">
              {projects.map((p) => (
                <div key={p.id} className="p-3 rounded-lg bg-slate-950 border border-slate-800 text-xs">
                  <div className="font-semibold text-white">{p.title}</div>
                  <div className="text-slate-400 mt-0.5">{p.tech_stack.join(', ')}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
