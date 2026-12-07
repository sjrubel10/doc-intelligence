import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useAction } from "../hooks.js";
import { Empty, Severity, Spinner, StatusBadge, useToast, when } from "../ui.jsx";
import ConfirmDialog from "./ConfirmDialog.jsx";
import ExtractionForm from "./ExtractionForm.jsx";

export default function DocDetail({ id, tick, onChanged, onDeleted }) {
  const toast = useToast();
  const [run, busy] = useAction();
  const [confirming, setConfirming] = useState(false);
  const [doc, setDoc] = useState(null);
  const [showText, setShowText] = useState(false);

  useEffect(() => { setDoc(null); setShowText(false); }, [id]);
  useEffect(() => {
    if (!id) return;
    let live = true;
    api.get(id).then((d) => live && setDoc(d)).catch((e) => live && toast.error(e.message));
    return () => { live = false; };
  }, [id, tick, toast]);

  if (!id) return <aside className="card detail"><Empty icon="🧾" title="No document selected" hint="Pick a document from the list to review its data." /></aside>;
  if (!doc) return <aside className="card detail center"><Spinner /></aside>;

  const inv = doc.invoice;
  const uncertain = new Set(inv?.uncertain_fields);
  const errorFields = new Set(doc.issues.filter((i) => i.severity === "error").map((i) => i.field));
  const inProgress = ["queued", "processing"].includes(doc.status);

  const reprocess = () => run(() => api.reprocess(doc.id).then(onChanged), "Reprocessing started");
  const remove = async () => {
    if (await run(() => api.remove(doc.id).then(() => true), "Document deleted")) onDeleted([doc.id]);
  };

  return (
    <aside className="card detail">
      <div className="detail-head">
        <div className="min0">
          <h2 className="ellipsis" title={doc.filename}>{doc.filename}</h2>
          <div className="muted">
            {doc.file_type?.toUpperCase()} · {doc.page_count ?? "?"} page(s){doc.part_label && ` · this invoice: ${doc.part_label}`}{doc.ocr_used && " · OCR"} · {doc.processing_ms != null ? `${doc.processing_ms} ms` : "—"}
            {inv && ` · ${inv.source}${inv.corrected ? " · corrected by you" : ""}`}
          </div>
        </div>
        <StatusBadge status={doc.status} />
      </div>

      {doc.error && <div className="hint bad">{doc.error}</div>}
      {inProgress && doc.pages_done != null && (
        <div className="hint">
          Reading page {doc.pages_done} of {doc.page_count}
          <progress max={doc.page_count} value={doc.pages_done} aria-label="Pages read" />
        </div>
      )}

      {inv && (
        <section>
          <h3>Extracted data</h3>
          <ExtractionForm key={doc.updated_at} docId={doc.id} data={inv.data} uncertain={uncertain} errorFields={errorFields} onSaved={onChanged} />
        </section>
      )}

      <section>
        <h3>Validation ({doc.issues.length})</h3>
        {doc.issues.length ? (
          <ul className="plain list">
            {doc.issues.map((i) => (
              <li key={i.id}><Severity level={i.severity} /> {i.message}{i.field && <span className="muted"> · {i.field}</span>}</li>
            ))}
          </ul>
        ) : <div className="muted">{inv ? "✓ No issues found." : "Waiting for extraction."}</div>}
      </section>

      <div className="row">
        <button className="btn ghost" onClick={() => run(() => api.openOriginal(doc.id))}>View original</button>
        <button className="btn ghost" onClick={reprocess} disabled={inProgress}>Reprocess</button>
        <button className="btn ghost" onClick={() => setShowText((s) => !s)}>{showText ? "Hide" : "Show"} extracted text</button>
        <button className="btn danger push" onClick={() => setConfirming(true)}>Delete</button>
      </div>
      {showText && <pre className="text">{doc.extracted_text || "(no text)"}</pre>}

      <section>
        <h3>History</h3>
        <ul className="plain list">
          {doc.history.map((h, i) => (
            <li key={i}><span className="muted">{when(h.at)}</span> · <b>{h.stage}</b>{h.message && <span className="muted"> — {h.message}</span>}</li>
          ))}
        </ul>
      </section>
      {confirming && (
        <ConfirmDialog title="Delete this document?" busy={busy} onConfirm={remove} onCancel={() => setConfirming(false)}>
          “{doc.filename}” and its extracted data will be removed. This cannot be undone.
        </ConfirmDialog>
      )}
    </aside>
  );
}
