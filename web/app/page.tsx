"use client";
import { ChangeEvent, DragEvent, useCallback, useEffect, useMemo, useState } from "react";
import { createProject, createRevision, getDefaultTemplate, getHealth, postDiff, postTemplate, postDeliverable } from "@/lib/api";
import type { Health, Tag, TagDiff } from "@/lib/types";
type Slot = "old" | "new";
function isPdf(file: File) { return file.name.toLowerCase().endsWith(".pdf"); }
function tagName(tag: Tag) { return String(tag.tag ?? tag.text ?? "—"); }

function FileDrop({ title, file, onFile }: { title: string; file: File | null; onFile: (file: File | null) => void }) {
  const [dragging, setDragging] = useState(false);
  const handleDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault(); setDragging(false);
    const selected = event.dataTransfer.files[0]; if (selected) onFile(isPdf(selected) ? selected : null);
  };
  return <label className={`drop-zone ${dragging ? "border-accent bg-cyan-50" : ""}`}
    onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
    onDragLeave={() => setDragging(false)} onDrop={handleDrop}>
    <input type="file" accept=".pdf,application/pdf" className="sr-only"
      onChange={(event: ChangeEvent<HTMLInputElement>) => { const f = event.target.files?.[0]; onFile(f ? (isPdf(f) ? f : null) : null); }} />
    <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-cyan-100 text-xl text-accent">↑</span>
    <span className="font-semibold text-ink">{title}</span>
    <span className="mt-1 text-sm text-muted">فایل PDF را رها کنید یا برای انتخاب کلیک کنید</span>
    <span className="mt-3 max-w-full truncate text-sm font-medium text-accent">{file?.name ?? "No file selected"}</span>
  </label>;
}
function TagTable({ rows }: { rows: Tag[] }) {
  if (!rows.length) return <p className="px-4 py-5 text-sm text-muted">موردی در این دسته پیدا نشد.</p>;
  return <div className="table-wrap"><table className="data-table">
    <thead><tr><th>Tag</th><th>Variable</th><th>IO Type</th></tr></thead>
    <tbody>{rows.map((row, i) => <tr key={`${tagName(row)}-${i}`}>
      <td className="font-semibold text-ink">{tagName(row)}</td><td>{String(row.variable ?? "—")}</td><td>{String(row.io_type ?? "—")}</td>
    </tr>)}</tbody>
  </table></div>;
}

export default function DashboardPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState("");
  const [oldFile, setOldFile] = useState<File | null>(null);
  const [newFile, setNewFile] = useState<File | null>(null);
  const [templateFile, setTemplateFile] = useState<File | null>(null);
  const [result, setResult] = useState<TagDiff | null>(null);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [downloadingDefault, setDownloadingDefault] = useState(false);
  const [downloadingCompany, setDownloadingCompany] = useState(false);
  const [author, setAuthor] = useState("");
  const [error, setError] = useState("");
  const [showSave, setShowSave] = useState(false);
  const [projectName, setProjectName] = useState("");
  const [revision, setRevision] = useState("");
  const [savingRevision, setSavingRevision] = useState(false);
  const [savedRevisionId, setSavedRevisionId] = useState("");
  const [savedProjectId, setSavedProjectId] = useState("");
  useEffect(() => { getHealth().then(setHealth).catch((err: Error) => setHealthError(err.message)); }, []);

  const exportRows = useMemo(() => {
    if (!result) return [];
    return [
      ...result.added.map((tag) => ({ Category: "Added", Tag: tagName(tag), Variable: tag.variable ?? "", "IO Type": tag.io_type ?? "", Changes: "" })),
      ...result.removed.map((tag) => ({ Category: "Removed", Tag: tagName(tag), Variable: tag.variable ?? "", "IO Type": tag.io_type ?? "", Changes: "" })),
      ...result.modified.map((tag) => ({ Category: "Modified", Tag: tag.tag, Variable: tag.changes.variable ? tag.changes.variable.map(String).join(" → ") : "", "IO Type": tag.changes.io_type ? tag.changes.io_type.map(String).join(" → ") : "", Changes: Object.entries(tag.changes).map(([field, values]) => `${field}: ${String(values[0])} → ${String(values[1])}`).join("; ") }))
    ];
  }, [result]);

  const compare = useCallback(async () => {
    if (!oldFile || !newFile) return;
    setLoading(true); setError(""); setResult(null);
    try { setResult(await postDiff(oldFile, newFile)); }
    catch (err) { setError(err instanceof Error ? err.message : "مقایسه فایل‌ها ناموفق بود."); }
    finally { setLoading(false); }
  }, [oldFile, newFile]);

  const downloadExcel = useCallback(async () => {
    if (!result || !templateFile) return;
    setDownloading(true); setError("");
    try {
      const blob = await postTemplate(templateFile, { ROWS: exportRows });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a"); anchor.href = url; anchor.download = "pid-revision-diff.xlsx";
      document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url);
    } catch (err) { setError(err instanceof Error ? err.message : "دانلود فایل اکسل ناموفق بود."); }
    finally { setDownloading(false); }
  }, [result, templateFile, exportRows]);

  const saveRevision = useCallback(async () => {
    if (!oldFile || !newFile || !projectName.trim() || !revision.trim()) return;
    setSavingRevision(true); setError(""); setSavedRevisionId("");
    try {
      const project = await createProject(projectName.trim());
      const saved = await createRevision(oldFile, newFile, project.project_id, revision.trim());
      setSavedRevisionId(saved.revision_id);
      setSavedProjectId(project.project_id);
      setShowSave(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "ثبت بازنگری ناموفق بود.");
    } finally { setSavingRevision(false); }
  }, [oldFile, newFile, projectName, revision]);

  const downloadBlob = (blob: Blob, filename: string) => {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a"); anchor.href = url; anchor.download = filename;
    document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url);
  };

  const downloadCompanyReport = useCallback(async () => {
    if (!oldFile || !newFile || !templateFile) return;
    setDownloadingCompany(true); setError("");
    try {
      const blob = await postDeliverable(oldFile, newFile, templateFile, projectName, revision, author);
      downloadBlob(blob, "deliverable.xlsx");
    } catch (err) { setError(err instanceof Error ? err.message : "دانلود گزارش شرکت ناموفق بود."); }
    finally { setDownloadingCompany(false); }
  }, [oldFile, newFile, templateFile, projectName, revision, author]);

  const downloadDefaultExcel = useCallback(async () => {
    setDownloadingDefault(true); setError("");
    try { downloadBlob(await getDefaultTemplate(), "pid_template.xlsx"); }
    catch (err) { setError(err instanceof Error ? err.message : "دریافت قالب پیش‌فرض ناموفق بود."); }
    finally { setDownloadingDefault(false); }
  }, []);

  const setSlotFile = (slot: Slot, file: File | null) => slot === "old" ? setOldFile(file) : setNewFile(file);

  return <div className="space-y-8">
    <section className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
      <div><p className="text-sm font-semibold uppercase tracking-widest text-accent">Revision workspace</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-ink">P&amp;ID Intelligence</h1>
        <p className="mt-2 text-muted">مقایسه نسخه‌های نقشه و شناسایی تغییرات تگ‌های ابزار دقیق</p></div>
      <div className="flex items-center gap-2 self-start rounded-full border border-line bg-white px-4 py-2 text-sm">
        <span className={`h-2.5 w-2.5 rounded-full ${health ? "bg-emerald-500" : "bg-rose-500"}`} />
        <span className="font-semibold">{health ? `API Online · v${health.version}` : "API Offline"}</span>
        {healthError && <span className="max-w-40 truncate text-xs text-rose-600" title={healthError}>({healthError})</span>}
      </div>
    </section>
    <section className="panel p-6">
      <div className="mb-5"><h2 className="text-lg font-bold">Compare revisions</h2><p className="mt-1 text-sm text-muted">دو نسخه PDF از یک نقشه را انتخاب کنید.</p></div>
      <div className="grid gap-4 md:grid-cols-2">
        <FileDrop title="Old revision" file={oldFile} onFile={(f) => setSlotFile("old", f)} />
        <FileDrop title="New revision" file={newFile} onFile={(f) => setSlotFile("new", f)} />
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button className="primary-button min-w-40" disabled={!oldFile || !newFile || loading} onClick={compare}>
          {loading ? <><span className="spinner mr-2" />Comparing…</> : "Compare"}
        </button><span className="text-xs text-muted">حداکثر حجم هر فایل: 50 MB</span>
      </div>
      {error && <p role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
    </section>
    {result && <section className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-3">
        {([["Added", result.summary.added, "text-emerald-700", "bg-emerald-50"], ["Removed", result.summary.removed, "text-rose-700", "bg-rose-50"], ["Modified", result.summary.modified, "text-amber-700", "bg-amber-50"]] as const).map(([label, count, color, background]) =>
          <div className="panel p-5" key={label}><p className="text-sm font-semibold text-muted">{label}</p>
            <p className={`mt-2 text-3xl font-bold ${color}`}>{count}</p>
            <span className={`mt-2 inline-block rounded-full px-2.5 py-1 text-xs font-semibold ${color} ${background}`}>Detected changes</span></div>)}
      </div>
      <div className="panel space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div><h2 className="font-bold">Revision workflow</h2><p className="mt-1 text-sm text-muted">نتیجه مقایسه را برای بررسی و تأیید ثبت کنید.</p></div>
          <button className="primary-button" onClick={() => setShowSave((value) => !value)}>Save as pending revision</button>
        </div>
        {savedRevisionId && <div className="space-y-1 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">
          <p>Saved as pending · Revision ID: <span className="break-all font-mono">{savedRevisionId}</span></p>
          <p>Project ID for the Revisions page: <span className="break-all font-mono">{savedProjectId}</span></p>
        </div>}
        {showSave && <div className="grid gap-3 border-t border-line pt-4 sm:grid-cols-2">
          <label className="text-sm font-semibold">Project name
            <input className="mt-1 w-full rounded-lg border border-line px-3 py-2 font-normal" value={projectName} onChange={(event) => setProjectName(event.target.value)} placeholder="e.g. Methanol Unit" />
          </label>
          <label className="text-sm font-semibold">Revision
            <input className="mt-1 w-full rounded-lg border border-line px-3 py-2 font-normal" value={revision} onChange={(event) => setRevision(event.target.value)} placeholder="e.g. B" />
          </label>
          <div className="flex gap-2 sm:col-span-2">
            <button className="primary-button" disabled={savingRevision || !projectName.trim() || !revision.trim()} onClick={() => void saveRevision()}>{savingRevision ? "Saving…" : "Create pending revision"}</button>
            <button className="secondary-button" onClick={() => setShowSave(false)}>Cancel</button>
          </div>
        </div>}
      </div>
      <div className="panel overflow-hidden"><div className="border-b border-line px-5 py-4"><h2 className="font-bold">Added tags</h2></div><TagTable rows={result.added} /></div>
      <div className="panel overflow-hidden"><div className="border-b border-line px-5 py-4"><h2 className="font-bold">Removed tags</h2></div><TagTable rows={result.removed} /></div>
      <div className="panel overflow-hidden"><div className="border-b border-line px-5 py-4"><h2 className="font-bold">Modified tags</h2></div>
        {!result.modified.length ? <p className="px-4 py-5 text-sm text-muted">موردی در این دسته پیدا نشد.</p> :
          <div className="table-wrap"><table className="data-table"><thead><tr><th>Tag</th><th>Variable</th><th>IO Type</th><th>Field changes · old → new</th></tr></thead>
            <tbody>{result.modified.map((item) => <tr key={item.tag}><td className="font-semibold text-ink">{item.tag}</td>
              <td>{item.changes.variable ? item.changes.variable.map(String).join(" → ") : "—"}</td>
              <td>{item.changes.io_type ? item.changes.io_type.map(String).join(" → ") : "—"}</td>
              <td>{Object.entries(item.changes).map(([field, values]) => <div key={field}><span className="font-semibold">{field}:</span> {String(values[0])} <span className="text-accent">→</span> {String(values[1])}</div>)}</td>
            </tr>)}</tbody></table></div>}
      </div>
      <div className="panel space-y-5 p-5">
        <div><h2 className="font-bold">Export comparison to Excel</h2>
          <p className="mt-1 text-sm text-muted">قالب پیش‌فرض سامانه را دریافت کنید یا فایل قالب اختصاصی خودتان را تکمیل کنید.</p></div>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="min-w-0 flex-1"><h3 className="text-sm font-semibold">Your own template</h3>
            <input type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              className="mt-3 block max-w-full text-sm text-muted file:mr-3 file:rounded-lg file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:font-semibold file:text-ink"
              onChange={(event) => { const f = event.target.files?.[0] ?? null; setTemplateFile(f && f.name.toLowerCase().endsWith(".xlsx") ? f : null); }} />
            {templateFile && <p className="mt-1 text-xs text-accent">{templateFile.name}</p>}
          </div>
          <button className="primary-button shrink-0" disabled={!templateFile || downloading} onClick={downloadExcel}>
            {downloading ? <><span className="spinner mr-2" />Preparing…</> : "Download with my template"}
          </button>
        </div>
        <div className="grid gap-3 border-t border-line pt-4 sm:grid-cols-3">
          <label className="text-sm font-semibold">Project
            <input className="mt-1 w-full rounded-lg border border-line px-3 py-2 font-normal" value={projectName} onChange={(event) => setProjectName(event.target.value)} placeholder="Project name" />
          </label>
          <label className="text-sm font-semibold">Revision
            <input className="mt-1 w-full rounded-lg border border-line px-3 py-2 font-normal" value={revision} onChange={(event) => setRevision(event.target.value)} placeholder="Revision" />
          </label>
          <label className="text-sm font-semibold">Author
            <input className="mt-1 w-full rounded-lg border border-line px-3 py-2 font-normal" value={author} onChange={(event) => setAuthor(event.target.value)} placeholder="Author" />
          </label>
          <div className="sm:col-span-3">
            <button className="primary-button" disabled={!oldFile || !newFile || !templateFile || downloadingCompany}
              onClick={() => void downloadCompanyReport()}>
              {downloadingCompany ? "Preparing company report…" : "Download company report"}
            </button>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
          <div><h3 className="text-sm font-semibold">Default Excel template</h3><p className="mt-1 text-xs text-muted">قالب آماده شامل Cover و Instruments</p></div>
          <button className="secondary-button" disabled={downloadingDefault} onClick={downloadDefaultExcel}>
            {downloadingDefault ? <><span className="mr-2 inline-block h-4 w-4 animate-spin rounded-full border-2 border-slate-300 border-t-accent" />Downloading…</> : "Download default Excel"}
          </button>
        </div>
      </div>
    </section>}
  </div>;
}
