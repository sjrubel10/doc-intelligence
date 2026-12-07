import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useAction } from "../hooks.js";
import { Empty, useToast } from "../ui.jsx";

const label = (f) => f.replace(/_/g, " ");

function Missing({ title, items }) {
  if (!items.length) return null;
  return (
    <div className="mismatch">
      <b>{title} ({items.length})</b>
      <ul className="plain">
        {items.slice(0, 100).map((x) => <li key={x.document_id}>{x.invoice_number}<span className="muted"> · total {x.total ?? "—"}</span></li>)}
      </ul>
      {items.length > 100 && <span className="muted">…and {items.length - 100} more</span>}
    </div>
  );
}

/** Compare two whole files (e.g. a PDF bundle against an Excel register), matched by invoice number. */
export default function FileCompare() {
  const toast = useToast();
  const [run, busy] = useAction();
  const [files, setFiles] = useState([]);
  const [left, setLeft] = useState("");
  const [right, setRight] = useState("");
  const [result, setResult] = useState(null);

  useEffect(() => { api.files().then((r) => setFiles(r.items)).catch((e) => toast.error(e.message)); }, [toast]);

  const picker = (title, value, set) => (
    <label className="fld">
      <span>{title}</span>
      <select value={value} onChange={(e) => { set(e.target.value); setResult(null); }}>
        <option value="">Choose a file…</option>
        {files.map((f) => <option key={f.id} value={f.id}>{f.filename} ({f.invoices} invoice{f.invoices > 1 ? "s" : ""})</option>)}
      </select>
    </label>
  );

  return (
    <main className="split">
      <div className="card">
        <h2>Compare two files</h2>
        <p className="muted">Every invoice in the first file is matched with the same invoice number in the second: PDF against PDF, or PDF against Excel/CSV.</p>
        {picker("First file", left, setLeft)}
        {picker("Second file", right, setRight)}
        <button className="btn" disabled={!left || !right || left === right || busy} onClick={async () => setResult(await run(() => api.crossVerifyFiles(left, right)))}>
          {busy ? "Comparing…" : "Compare files"}
        </button>
      </div>

      <div className="card">
        {!result ? <Empty icon="⚖️" title="No comparison yet" hint="Results will appear here." /> : (
          <>
            <h2>{result.consistent ? "✓ Both files agree" : "Differences found"}</h2>
            <p className="muted">
              {result.matched} matching · {result.different.length} different · {result.only_left.length} only in first · {result.only_right.length} only in second
            </p>
            {result.different.map((d) => (
              <div className="mismatch" key={d.invoice_number}>
                <b>{d.invoice_number}</b>
                <ul className="plain">
                  {d.fields.map((f) => <li key={f.field}><span className="muted">{label(f.field)}:</span> <b>{f.left ?? "—"}</b> → <b>{f.right ?? "—"}</b></li>)}
                </ul>
              </div>
            ))}
            <Missing title="Only in the first file" items={result.only_left} />
            <Missing title="Only in the second file" items={result.only_right} />
            {result.unnumbered.left + result.unnumbered.right > 0 && (
              <div className="hint">Without an invoice number (not compared): {result.unnumbered.left} in first, {result.unnumbered.right} in second.</div>
            )}
            {[...result.repeated.left, ...result.repeated.right].length > 0 && (
              <div className="hint">Repeated invoice numbers: {[...result.repeated.left, ...result.repeated.right].slice(0, 20).join(", ")}</div>
            )}
          </>
        )}
      </div>
    </main>
  );
}
