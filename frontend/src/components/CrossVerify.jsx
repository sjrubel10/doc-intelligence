import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useAction } from "../hooks.js";
import { Empty, Spinner, StatusBadge, useToast } from "../ui.jsx";

export default function CrossVerify() {
  const toast = useToast();
  const [run, busy] = useAction();
  const [docs, setDocs] = useState(null);
  const [picked, setPicked] = useState([]);
  const [result, setResult] = useState(null);

  useEffect(() => {
    api.list({ limit: 200 }).then((r) => setDocs(r.items.filter((d) => d.invoice_number || d.total != null))).catch((e) => toast.error(e.message));
  }, [toast]);

  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const nameOf = (id) => docs?.find((d) => d.id === id)?.filename ?? id.slice(0, 8);
  const compare = async () => setResult(await run(() => api.crossVerify(picked)));

  return (
    <main className="split">
      <div className="card">
        <h2>Choose documents to compare</h2>
        <p className="muted">Select two or more processed files — for example the same invoice as PDF and Excel.</p>
        {!docs ? <div className="center"><Spinner /></div> : !docs.length ? (
          <Empty title="Nothing to compare yet" hint="Upload and process some invoices first." />
        ) : (
          <ul className="plain picklist">
            {docs.map((d) => (
              <li key={d.id}>
                <label>
                  <input type="checkbox" checked={picked.includes(d.id)} onChange={() => toggle(d.id)} />
                  <span className="ellipsis">{d.filename}<span className="muted"> · {d.invoice_number || "no number"}</span></span>
                  <StatusBadge status={d.status} />
                </label>
              </li>
            ))}
          </ul>
        )}
        <button className="btn" disabled={picked.length < 2 || busy} onClick={compare}>{busy ? "Comparing…" : `Compare ${picked.length || ""} documents`}</button>
      </div>

      <div className="card">
        {!result ? <Empty icon="⚖️" title="No comparison yet" hint="Results will appear here." /> : (
          <>
            <h2>{result.consistent ? "✓ Everything matches" : `${result.mismatches.length} mismatch(es) found`}</h2>
            {result.matched_fields.length > 0 && <p className="muted">Matching fields: {result.matched_fields.join(", ")}</p>}
            {result.mismatches.map((m) => (
              <div className="mismatch" key={m.field}>
                <b>{m.field.replace(/_/g, " ")}</b>
                <ul className="plain">
                  {m.values.map((v) => <li key={v.document_id}><span className="muted">{nameOf(v.document_id)}</span> → <b>{v.value ?? "—"}</b></li>)}
                </ul>
              </div>
            ))}
          </>
        )}
      </div>
    </main>
  );
}
