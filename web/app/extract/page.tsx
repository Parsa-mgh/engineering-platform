"use client";
import { ChangeEvent, DragEvent, useState } from "react";
import { postExtract } from "@/lib/api";
import type { ExtractResult, Tag } from "@/lib/types";
function tagName(tag: Tag) { return String(tag.tag ?? tag.text ?? "—"); }

export default function ExtractPage() {
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<ExtractResult | null>(null);
  const acceptFile = (selected: File | null) => {
    setFile(selected && selected.name.toLowerCase().endsWith(".pdf") ? selected : null);
    setResult(null);
    setError(selected && !selected.name.toLowerCase().endsWith(".pdf") ? "فقط فایل PDF قابل قبول است." : "");
  };
  const onDrop = (event: DragEvent<HTMLLabelElement>) => { event.preventDefault(); setDragging(false); acceptFile(event.dataTransfer.files[0] ?? null); };
  const extract = async () => {
    if (!file) return;
    setLoading(true); setError(""); setResult(null);
    try { setResult(await postExtract(file)); }
    catch (err) { setError(err instanceof Error ? err.message : "استخراج تگ‌ها ناموفق بود."); }
    finally { setLoading(false); }
  };
  return <div className="mx-auto max-w-5xl space-y-7">
    <div><p className="text-sm font-semibold uppercase tracking-widest text-accent">Single drawing</p>
      <h1 className="mt-2 text-3xl font-bold tracking-tight">Instrument tag extraction</h1>
      <p className="mt-2 text-muted">استخراج تگ‌های ابزار دقیق از یک نقشه P&amp;ID با فرمت PDF</p></div>
    <section className="panel p-6">
      <label className={`drop-zone ${dragging ? "border-accent bg-cyan-50" : ""}`}
        onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)} onDrop={onDrop}>
        <input type="file" accept=".pdf,application/pdf" className="sr-only"
          onChange={(event: ChangeEvent<HTMLInputElement>) => acceptFile(event.target.files?.[0] ?? null)} />
        <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-cyan-100 text-xl text-accent">↑</span>
        <span className="font-semibold">Drop a PDF drawing here</span><span className="mt-1 text-sm text-muted">یا برای انتخاب فایل کلیک کنید</span>
        <span className="mt-3 max-w-full truncate text-sm font-medium text-accent">{file?.name ?? "No file selected"}</span>
      </label>
      <div className="mt-5 flex items-center gap-3"><button className="primary-button" disabled={!file || loading} onClick={extract}>
        {loading ? <><span className="spinner mr-2" />Extracting…</> : "Extract tags"}</button><span className="text-xs text-muted">PDF · حداکثر 50 MB</span></div>
      {error && <p role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}
    </section>
    {result && <section className="panel overflow-hidden">
      <div className="flex items-center justify-between border-b border-line px-5 py-4">
        <div><h2 className="font-bold">Extracted tags</h2><p className="mt-1 text-sm text-muted">نتیجه پردازش فایل انتخاب‌شده</p></div>
        <div className="rounded-xl bg-cyan-50 px-4 py-2 text-center"><p className="text-2xl font-bold text-accent">{result.tag_count}</p><p className="text-xs font-semibold text-muted">Tag count</p></div>
      </div>
      {!result.tags.length ? <p className="p-5 text-sm text-muted">هیچ تگی از این فایل استخراج نشد.</p> :
        <div className="table-wrap"><table className="data-table"><thead><tr><th>Tag</th><th>Variable</th><th>IO Type</th><th>Unit</th><th>Loop</th><th>Page</th></tr></thead>
          <tbody>{result.tags.map((tag, index) => <tr key={`${tagName(tag)}-${index}`}>
            <td className="font-semibold text-ink">{tagName(tag)}</td><td>{String(tag.variable ?? "—")}</td><td>{String(tag.io_type ?? "—")}</td>
            <td>{String(tag.unit ?? "—")}</td><td>{String(tag.loop ?? "—")}</td><td>{String(tag.page ?? "—")}</td>
          </tr>)}</tbody></table></div>}
    </section>}
    {result && <section className="panel overflow-hidden">
      <div className="border-b border-line px-5 py-4">
        <h2 className="font-bold">Other text</h2>
        <p className="mt-1 text-sm text-muted">متن‌های خارج از حباب ابزار دقیق</p>
      </div>
      {!result.free_text?.length ? <p className="p-5 text-sm text-muted">متن دیگری شناسایی نشد.</p> :
        <div className="table-wrap"><table className="data-table"><thead><tr><th>Text</th><th>Kind</th></tr></thead>
          <tbody>{result.free_text.map((item, index) => <tr key={`${item.text}-${index}`}>
            <td className="font-medium text-ink">{item.text}</td><td>{item.kind.replaceAll("_", " ")}</td>
          </tr>)}</tbody></table></div>}
    </section>}
  </div>;
}
