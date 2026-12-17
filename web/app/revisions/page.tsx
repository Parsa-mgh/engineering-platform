"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { getProjects, getPendingRevisions, getProjectRevisions, getRevisionChanges, getRevisionOverlay, login, register, clearAuthToken, postRevisionStatus, createProject, createProjectRevision, createProjectBaseline, ApiError } from "@/lib/api";
import type { PendingRevision, Project, Revision, RevisionChange } from "@/lib/types";
const statusStyle: Record<string,string> = {
  pending:"bg-slate-100 text-slate-700", approved:"bg-emerald-100 text-emerald-700",
  rejected:"bg-rose-100 text-rose-700", draft:"bg-slate-100 text-slate-700",
};
export default function RevisionsPage() {
  const router = useRouter();
  const [projects,setProjects]=useState<Project[]>([]);
  const [pendingRows,setPendingRows]=useState<PendingRevision[]>([]);
  const [showPendingQueue,setShowPendingQueue]=useState(false);
  const [projectId,setProjectId]=useState("");
  const [projectName,setProjectName]=useState("");
  const [createdProjectId,setCreatedProjectId]=useState("");
  const [creatingProject,setCreatingProject]=useState(false);
  const [advanced,setAdvanced]=useState(false);
  const [rows,setRows]=useState<Revision[]>([]);
  const [changes,setChanges]=useState<Record<string,RevisionChange[]>>({});
  const [overlayUrls,setOverlayUrls]=useState<Record<string,string>>({});
  const overlayUrlsRef=useRef<Record<string,string>>({});
  const [expanded,setExpanded]=useState<Record<string,boolean>>({});
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const [authenticated,setAuthenticated]=useState(false);
  const [email,setEmail]=useState("");
  const [password,setPassword]=useState("");
  const [uploadFile,setUploadFile]=useState<File|null>(null);
  const [uploadRev,setUploadRev]=useState("");
  const [uploading,setUploading]=useState(false);
  const loadProjects=useCallback(async()=>{
    try { setError(""); const [nextProjects,nextPending]=await Promise.all([getProjects(),getPendingRevisions()]); setProjects(nextProjects); setPendingRows(nextPending); setAuthenticated(true); }
    catch(err){setAuthenticated(false);if(err instanceof ApiError && err.status===401){router.replace("/login");return;}setError(err instanceof Error?err.message:"دریافت پروژه‌ها ناموفق بود.");}
  },[router]);
  const signIn=async(create:boolean)=>{try{setError("");if(create)await register(email,password);await login(email,password);setPassword("");await loadProjects();}catch(err){setError(err instanceof Error?err.message:"ورود ناموفق بود.");}};
  const createNewProject=async()=>{
    if(!projectName.trim()) return;
    setCreatingProject(true); setError(""); setCreatedProjectId("");
    try {
      const result=await createProject(projectName.trim());
      setProjectName("");
      setProjectId(result.project_id);
      setCreatedProjectId(result.project_id);
      setRows(await getProjectRevisions(result.project_id));
      setExpanded({});
      await loadProjects();
    } catch(err){setError(err instanceof Error?err.message:"ساخت پروژه ناموفق بود.");}
    finally{setCreatingProject(false);}
  };
  const load=useCallback(async()=>{
    if(!projectId.trim()) return;
    try { setError(""); setRows(await getProjectRevisions(projectId.trim())); }
    catch(err){setError(err instanceof Error?err.message:"دریافت بازنگری‌ها ناموفق بود.");}
  },[projectId]);
  useEffect(()=>{void loadProjects();},[loadProjects]);
  useEffect(()=>()=>{Object.values(overlayUrlsRef.current).forEach(url=>URL.revokeObjectURL(url));},[]);
  const toggleChanges=async(id:string)=>{
    const next=!expanded[id]; setExpanded(current=>({...current,[id]:next}));
    if(next && !changes[id]){
      try { const data=await getRevisionChanges(id); setChanges(current=>({...current,[id]:data})); }
      catch(err){setError(err instanceof Error?err.message:"دریافت تغییرات ناموفق بود.");}
    }
    if(next && !overlayUrlsRef.current[id]){
      try {
        const blob=await getRevisionOverlay(id);
        const url=URL.createObjectURL(blob);
        overlayUrlsRef.current[id]=url;
        setOverlayUrls(current=>({...current,[id]:url}));
      } catch(err) {
        if(!(err instanceof ApiError && err.status===404))
          setError(err instanceof Error?err.message:"دریافت تصویر overlay ناموفق بود.");
      }
    }
  };
  const uploadNewRevision=async()=>{
    if(!projectId.trim() || !uploadFile || !uploadRev.trim()) return;
    setUploading(true); setError("");
    try { await createProjectRevision(projectId.trim(),uploadFile,uploadRev.trim()); setUploadFile(null); setUploadRev(""); await load(); await loadProjects(); }
    catch(err){setError(err instanceof Error?err.message:"ثبت بازنگری جدید ناموفق بود.");}
    finally{setUploading(false);}
  };
  const uploadBaseline=async()=>{
    if(!projectId.trim() || !uploadFile || !uploadRev.trim()) return;
    setUploading(true); setError("");
    try { await createProjectBaseline(projectId.trim(),uploadFile,uploadRev.trim()); setUploadFile(null); setUploadRev(""); await load(); await loadProjects(); }
    catch(err){setError(err instanceof Error?err.message:"ثبت نقشه مبنا ناموفق بود.");}
    finally{setUploading(false);}
  };
  const decide=async(id:string,action:"approve"|"reject")=>{
    setBusy(id);
    try { await postRevisionStatus(id,action); await Promise.all([load(),loadProjects()]); }
    catch(err){setError(err instanceof Error?err.message:"ثبت تصمیم ناموفق بود.");}
    finally{setBusy("");}
  };
  return <section className="space-y-6">
    <div><p className="text-sm font-semibold uppercase tracking-widest text-accent">Revision control</p>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <h1 className="text-3xl font-bold text-ink">Revision approvals</h1>
        {authenticated && <button type="button" onClick={()=>setShowPendingQueue(value=>!value)}
          className="rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800">
          Pending review ({pendingRows.length})
        </button>}
      </div>
      <p className="mt-2 text-sm text-muted">یک پروژه را انتخاب کنید تا بازنگری‌های آن نمایش داده شوند.</p></div>
    {authenticated && showPendingQueue && <div className="panel space-y-3 p-5">
      <h2 className="font-semibold text-ink">Pending review queue</h2>
      {!pendingRows.length ? <p className="text-sm text-muted">هیچ بازنگری در صف بررسی نیست.</p> :
        <div className="space-y-2">{pendingRows.map(item=><button key={item.id} type="button"
          className="flex w-full flex-wrap items-center justify-between gap-3 rounded-lg border border-line p-3 text-left hover:bg-slate-50"
          onClick={()=>{setProjectId(item.project_id);setExpanded({});void getProjectRevisions(item.project_id).then(setRows).catch(err=>setError(err.message));}}>
          <span><span className="block font-semibold text-ink">{item.project_name} · Rev {item.rev}</span>
            <span className="mt-1 block text-xs text-muted">{new Date(item.created_at).toLocaleString()}</span></span>
          <span className="text-xs text-muted">{item.change_count} changes</span>
        </button>)}</div>}
    </div>}
    {!authenticated && <div className="panel grid gap-3 p-5 sm:grid-cols-2">
      <input className="rounded-lg border border-line px-3 py-2" type="email" placeholder="Email" value={email} onChange={e=>setEmail(e.target.value)} />
      <input className="rounded-lg border border-line px-3 py-2" type="password" placeholder="Password (8+ characters)" value={password} onChange={e=>setPassword(e.target.value)} />
      <div className="flex gap-2 sm:col-span-2"><button className="primary-button" onClick={()=>void signIn(false)}>Login</button><button className="secondary-button" onClick={()=>void signIn(true)}>Register &amp; login</button></div>
    </div>}
    {authenticated && <div className="panel space-y-3 p-5">
      <h2 className="font-semibold text-ink">Create project</h2>
      <div className="flex flex-col gap-2 sm:flex-row">
        <input className="min-w-0 flex-1 rounded-xl border border-line px-3 py-2" value={projectName}
          onChange={event=>setProjectName(event.target.value)} placeholder="Project name" />
        <button className="primary-button" disabled={creatingProject || !projectName.trim()}
          onClick={()=>void createNewProject()}>{creatingProject?"Creating...":"Create project"}</button>
      </div>
      {createdProjectId && <div className="rounded-lg bg-slate-50 p-3">
        <p className="text-xs text-muted">Project ID · share this ID with collaborators</p>
        <p className="mt-1 break-all font-mono text-sm text-ink">{createdProjectId}</p>
      </div>}
    </div>}
    <div className="panel space-y-3 p-5">
      {!projects.length ? <p className="text-sm text-muted">هنوز پروژه‌ای برای این حساب ثبت نشده است.</p> :
        <div className="grid gap-2 sm:grid-cols-2">{projects.map(project=><button key={project.project_id}
          className={"rounded-xl border p-4 text-left transition "+(projectId===project.project_id?"border-accent bg-amber-50":"border-line hover:bg-slate-50")}
          onClick={()=>{setProjectId(project.project_id);setRows([]);setExpanded({});void getProjectRevisions(project.project_id).then(setRows).catch(err=>setError(err.message));}}>
          <span className="block font-semibold text-ink">{project.name}</span>
          <span className="mt-1 block text-xs text-muted">{project.revision_count} revisions</span>
        </button>)}</div>}
      <button className="text-sm text-muted underline" onClick={()=>setAdvanced(value=>!value)}>{advanced?"Hide":"Advanced: enter project ID manually"}</button>
      {advanced && <div className="flex flex-col gap-3 sm:flex-row">
        <input className="min-w-0 flex-1 rounded-xl border border-line px-3 py-2" value={projectId}
          onChange={event=>setProjectId(event.target.value)} placeholder="Project ID" />
        <button className="secondary-button" onClick={()=>void load()}>Load revisions</button>
      </div>}
    </div>
    {authenticated && <button className="text-xs text-muted underline" onClick={()=>{clearAuthToken();setAuthenticated(false);setProjects([]);setRows([]);}}>Logout</button>}
    {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
    {projectId && authenticated && <div className="panel space-y-3 p-5">
      {rows.some(row=>row.status==="approved") ? <>
        <h2 className="font-semibold text-ink">Upload new revision</h2>
        <p className="text-sm text-muted">فقط PDF جدید را انتخاب کنید؛ مقایسه با آخرین بازنگری تأییدشده انجام می‌شود.</p>
      </> : <>
        <h2 className="font-semibold text-ink">Upload baseline drawing</h2>
        <p className="text-sm text-muted">اولین نقشه پروژه به‌عنوان نسخه مبنای تأییدشده ثبت می‌شود و نیازی به مقایسه ندارد.</p>
      </>}
      <div className="grid gap-3 sm:grid-cols-2">
        <input className="rounded-lg border border-line px-3 py-2" value={uploadRev} onChange={event=>setUploadRev(event.target.value)} placeholder="Revision (e.g. A)" />
        <input className="rounded-lg border border-line px-3 py-2" type="file" accept="application/pdf,.pdf" onChange={event=>setUploadFile(event.target.files?.[0]??null)} />
      </div>
      <button className="primary-button" disabled={uploading || !uploadFile || !uploadRev.trim()}
        onClick={()=>void (rows.some(row=>row.status==="approved") ? uploadNewRevision() : uploadBaseline())}>
        {uploading?"Uploading...":rows.some(row=>row.status==="approved")?"Upload new revision":"Upload baseline drawing"}
      </button>
    </div>}
    {!rows.length ? <div className="panel p-6 text-sm text-muted">بازنگری‌ای برای این پروژه پیدا نشد.</div> :
      <div className="space-y-4">{rows.map(row=><article className="panel space-y-4 p-5" key={row.id}>
        <div className="flex flex-wrap items-start justify-between gap-3"><div>
          <h2 className="font-bold text-ink">{row.project_name} · Rev {row.rev}</h2>
          <p className="mt-1 break-all text-xs text-muted">{row.id}</p>
          <p className="mt-1 text-xs text-muted">{new Date(row.created_at).toLocaleString()}</p>
          {(row.status==="approved" || row.status==="rejected") && row.decided_at && <p className="mt-1 text-xs text-muted">
            {row.status} by {row.decided_by_email ?? row.decided_by ?? "unknown"} at {new Date(row.decided_at).toLocaleString()}
          </p>}
          {row.compared_to_rev && <p className="mt-1 text-xs font-medium text-accent">compared to rev {row.compared_to_rev}</p>}
        </div><span className={"rounded-full px-3 py-1 text-xs font-bold "+(statusStyle[row.status]||statusStyle.pending)}>{row.status}</span></div>
        <p className="break-all text-xs text-muted">PDF SHA-256: {row.pdf_sha256}</p>
        <div className="flex flex-wrap gap-2">
          <button className="secondary-button" onClick={()=>void toggleChanges(row.id)}>{expanded[row.id]?"Hide changes":"Show changes"}</button>
          {row.status==="pending" && <>
            <button className="primary-button" disabled={busy===row.id} onClick={()=>void decide(row.id,"approve")}>Approve</button>
            <button className="secondary-button" disabled={busy===row.id} onClick={()=>void decide(row.id,"reject")}>Reject</button>
          </>}
        </div>
        {expanded[row.id] && <>
          {overlayUrls[row.id] && <div className="border-t border-line pt-3">
            <h3 className="mb-2 text-sm font-semibold text-ink">Visual overlay</h3>
            <img src={overlayUrls[row.id]} alt={`Visual overlay for revision ${row.rev}`}
              className="max-h-[70vh] w-full rounded-lg border border-line bg-white object-contain" />
          </div>}
          <div className="overflow-x-auto border-t border-line pt-3">
            {!changes[row.id]?.length ? <p className="text-sm text-muted">تغییری ثبت نشده است.</p> :
            <table className="data-table"><thead><tr><th>Tag</th><th>Type</th><th>Field</th><th>Old value</th><th>New value</th></tr></thead>
              <tbody>{changes[row.id].map(item=><tr key={item.id}><td className="font-semibold">{item.tag}</td>
                <td>{item.change_type}</td><td>{item.field}</td><td>{item.old_value??"—"}</td><td>{item.new_value??"—"}</td></tr>)}</tbody></table>}
          </div>
        </>}
      </article>)}</div>}
  </section>;
}
