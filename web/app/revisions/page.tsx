"use client";
import { useCallback, useEffect, useState } from "react";
import { getProjectRevisions, getRevisionChanges, postRevisionStatus } from "@/lib/api";
import type { Revision, RevisionChange } from "@/lib/types";
const statusStyle: Record<string,string> = {
  pending:"bg-slate-100 text-slate-700", approved:"bg-emerald-100 text-emerald-700",
  rejected:"bg-rose-100 text-rose-700", draft:"bg-slate-100 text-slate-700",
};
export default function RevisionsPage() {
  const [projectId,setProjectId]=useState("");
  const [rows,setRows]=useState<Revision[]>([]);
  const [changes,setChanges]=useState<Record<string,RevisionChange[]>>({});
  const [expanded,setExpanded]=useState<Record<string,boolean>>({});
  const [busy,setBusy]=useState("");
  const [error,setError]=useState("");
  const load=useCallback(async()=>{
    if(!projectId.trim()) return;
    try { setError(""); setRows(await getProjectRevisions(projectId.trim())); }
    catch(err){setError(err instanceof Error?err.message:"دریافت بازنگری‌ها ناموفق بود.");}
  },[projectId]);
  useEffect(()=>{void load();},[load]);
  const toggleChanges=async(id:string)=>{
    const next=!expanded[id]; setExpanded(current=>({...current,[id]:next}));
    if(next && !changes[id]){
      try { const data=await getRevisionChanges(id); setChanges(current=>({...current,[id]:data})); }
      catch(err){setError(err instanceof Error?err.message:"دریافت تغییرات ناموفق بود.");}
    }
  };
  const decide=async(id:string,action:"approve"|"reject")=>{
    setBusy(id);
    try { await postRevisionStatus(id,action); await load(); }
    catch(err){setError(err instanceof Error?err.message:"ثبت تصمیم ناموفق بود.");}
    finally{setBusy("");}
  };
  return <section className="space-y-6">
    <div><p className="text-sm font-semibold uppercase tracking-widest text-accent">Revision control</p>
      <h1 className="mt-2 text-3xl font-bold text-ink">Revision approvals</h1>
      <p className="mt-2 text-sm text-muted">شناسه پروژه را وارد کنید تا بازنگری‌های آن نمایش داده شوند.</p></div>
    <div className="panel flex flex-col gap-3 p-5 sm:flex-row">
      <input className="min-w-0 flex-1 rounded-xl border border-line px-3 py-2" value={projectId}
        onChange={event=>setProjectId(event.target.value)} placeholder="Project ID" />
      <button className="primary-button" onClick={()=>void load()}>Load revisions</button>
    </div>
    {error && <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
    {!rows.length ? <div className="panel p-6 text-sm text-muted">بازنگری‌ای برای این پروژه پیدا نشد.</div> :
      <div className="space-y-4">{rows.map(row=><article className="panel space-y-4 p-5" key={row.id}>
        <div className="flex flex-wrap items-start justify-between gap-3"><div>
          <h2 className="font-bold text-ink">{row.project_name} · Rev {row.rev}</h2>
          <p className="mt-1 break-all text-xs text-muted">{row.id}</p>
          <p className="mt-1 text-xs text-muted">{new Date(row.created_at).toLocaleString()}</p>
        </div><span className={"rounded-full px-3 py-1 text-xs font-bold "+(statusStyle[row.status]||statusStyle.pending)}>{row.status}</span></div>
        <p className="break-all text-xs text-muted">PDF SHA-256: {row.pdf_sha256}</p>
        <div className="flex flex-wrap gap-2">
          <button className="secondary-button" onClick={()=>void toggleChanges(row.id)}>{expanded[row.id]?"Hide changes":"Show changes"}</button>
          {row.status==="pending" && <>
            <button className="primary-button" disabled={busy===row.id} onClick={()=>void decide(row.id,"approve")}>Approve</button>
            <button className="secondary-button" disabled={busy===row.id} onClick={()=>void decide(row.id,"reject")}>Reject</button>
          </>}
        </div>
        {expanded[row.id] && <div className="overflow-x-auto border-t border-line pt-3">
          {!changes[row.id]?.length ? <p className="text-sm text-muted">تغییری ثبت نشده است.</p> :
          <table className="data-table"><thead><tr><th>Tag</th><th>Type</th><th>Field</th><th>Old value</th><th>New value</th></tr></thead>
            <tbody>{changes[row.id].map(item=><tr key={item.id}><td className="font-semibold">{item.tag}</td>
              <td>{item.change_type}</td><td>{item.field}</td><td>{item.old_value??"—"}</td><td>{item.new_value??"—"}</td></tr>)}</tbody></table>}
        </div>}
      </article>)}</div>}
  </section>;
}
