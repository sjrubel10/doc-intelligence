import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useAction, useDebounced } from "../hooks.js";
import { Icon } from "../icons.jsx";
import { Empty, StatusBadge, money, useToast } from "../ui.jsx";
import ConfirmDialog from "./ConfirmDialog.jsx";
import ExportMenu from "./ExportMenu.jsx";

const PAGE = 20;
const MAX_SHOWN = 2000;  // the list API's per-request limit
const MAX_SEMANTIC = 50; // the search API's per-request limit
const STATUS_LABEL = { completed: "Completed", needs_review: "Needs review", processing: "Processing", queued: "Queued", failed: "Failed" };
const NO_FILTERS = { supplier: "", date_from: "", date_to: "", min_total: "", max_total: "" };
const FILTER_FIELDS = [
  ["supplier", "Supplier", "text"], ["date_from", "From", "date"], ["date_to", "To", "date"],
  ["min_total", "Min total", "number"], ["max_total", "Max total", "number"],
];

function SkeletonRows() {
  return Array.from({ length: 4 }, (_, i) => (
    <tr key={i} className="skeleton-row" aria-hidden>{Array.from({ length: 6 }, (_, j) => <td key={j}><span className="skeleton" /></td>)}</tr>
  ));
}

/**
 * `status` is controlled by the parent so the summary cards above can drive it.
 * `totalAll` = documents in the whole system (for "Clear all"); `onDeleted(ids|null)` tells the parent what vanished.
 */
export default function DocList({ tick, status, onStatus, selectedId, onSelect, onChanged, onDeleted, failedCount, totalAll }) {
  const toast = useToast();
  const [run, busy] = useAction();
  const [q, setQ] = useState("");
  const [semantic, setSemantic] = useState(false);
  const [filters, setFilters] = useState(NO_FILTERS);
  const [showFilters, setShowFilters] = useState(false);
  const [shown, setShown] = useState(PAGE);          // how many rows "Load more" has revealed so far
  const [data, setData] = useState({ total: 0, items: [] });
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [confirm, setConfirm] = useState(null);      // {kind: "one", doc} | {kind: "all"}

  const dq = useDebounced(q.trim());
  const searching = semantic && dq;
  const activeFilters = Object.values(filters).filter(Boolean).length;
  const narrowed = Boolean(q || activeFilters || status);

  useEffect(() => { setShown(PAGE); }, [status]);

  useEffect(() => {
    let live = true;
    const load = searching
      ? api.search(dq, "semantic", Math.min(shown, MAX_SEMANTIC)).then((r) => ({ total: r.items.length, items: r.items, note: r.note || "" }))
      : api.list({ q: dq, status, ...filters, limit: Math.min(shown, MAX_SHOWN), offset: 0 }).then((r) => ({ ...r, note: "" }));
    load
      .then((r) => { if (live) { setData(r); setNote(r.note); } })
      .catch((e) => live && toast.error(e.message))
      .finally(() => live && setLoading(false));
    return () => { live = false; };
  }, [dq, semantic, status, filters, shown, tick, searching, toast]);

  const update = (setter) => (value) => { setter(value); setShown(PAGE); };
  const setFilter = (k) => (e) => update(setFilters)({ ...filters, [k]: e.target.value });
  const clearAll = () => { setQ(""); setFilters(NO_FILTERS); onStatus(""); setShown(PAGE); };

  async function confirmDelete() {
    const one = confirm.kind === "one";
    const ok = await run(() => (one ? api.remove(confirm.doc.id) : api.removeAll()).then((r) => r ?? true),
      one ? "Document deleted" : "All documents deleted");
    if (ok) { setConfirm(null); onDeleted(one ? [confirm.doc.id] : null); }
  }

  // Semantic search does not know a total: if a full page came back there may be more.
  const hasMore = searching ? data.items.length >= shown && shown < MAX_SEMANTIC : data.items.length < data.total && shown < MAX_SHOWN;

  return (
    <div className="card">
      <div className="toolbar">
        <div className="search">
          <Icon name="search" size={16} />
          <input type="search" aria-label="Search documents" placeholder="Search file, supplier, invoice number…" value={q} onChange={(e) => update(setQ)(e.target.value)} />
        </div>
        <label className="check" title="Search by meaning instead of exact words">
          <input type="checkbox" checked={semantic} onChange={(e) => update(setSemantic)(e.target.checked)} /> Semantic
        </label>
        <button className="btn small ghost" onClick={() => setShowFilters((s) => !s)} aria-expanded={showFilters}>
          Filters{activeFilters ? ` (${activeFilters})` : ""}
        </button>
        <ExportMenu params={{ q: dq, status, ...filters }} />
      </div>

      {status && (
        <div className="chips">
          <span className="chip">Status: {STATUS_LABEL[status] || status}<button aria-label="Remove status filter" onClick={() => onStatus("")}>×</button></span>
        </div>
      )}

      {showFilters && (
        <div className="filters">
          {FILTER_FIELDS.map(([k, label, type]) => (
            <label key={k}>{label}<input type={type} value={filters[k]} onChange={setFilter(k)} disabled={!!searching} /></label>
          ))}
          <button className="link" onClick={() => update(setFilters)(NO_FILTERS)}>Clear filters</button>
        </div>
      )}

      {note && <div className="hint">{note}</div>}
      {failedCount > 0 && (
        <div className="hint bad">
          {failedCount} document(s) failed. <button className="link" onClick={() => run(() => api.reprocessFailed().then(onChanged), "Retrying failed documents")}>Retry all</button>
        </div>
      )}

      {!loading && !data.items.length ? (
        <Empty icon="🔎" title={narrowed ? "No matching documents" : "No documents yet"} hint={narrowed ? "Try different words or clear the filters." : "Upload an invoice above to get started."} />
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>File</th><th>Supplier</th><th>Invoice #</th><th className="num">Total</th><th>Status</th><th aria-label="Actions" /></tr>
            </thead>
            <tbody>
              {loading ? <SkeletonRows /> : data.items.map((d) => (
                <tr key={d.id} className={d.id === selectedId ? "sel" : ""} tabIndex={0} aria-selected={d.id === selectedId} onClick={() => onSelect(d.id)} onKeyDown={(e) => e.key === "Enter" && onSelect(d.id)}>
                  <td className="ellipsis" title={d.part_label ? `${d.filename} (${d.part_label})` : d.filename}>{d.filename}{d.part_label && <span className="muted"> · {d.part_label}</span>}{d.score != null && <span className="muted"> · {Math.round(d.score * 100)}%</span>}</td>
                  <td className="ellipsis">{d.supplier_name || "—"}</td>
                  <td className="ellipsis">{d.invoice_number || "—"}</td>
                  <td className="num">{money(d.total, d.currency)}</td>
                  <td><StatusBadge status={d.status} />{d.status === "processing" && d.pages_done != null && <span className="muted"> {d.pages_done}/{d.page_count}</span>}{d.issue_count > 0 && <span className="count" title="Validation issues">{d.issue_count}</span>}</td>
                  <td className="act">
                    <button className="row-del" aria-label={`Delete ${d.filename}`} title="Delete" onClick={(e) => { e.stopPropagation(); setConfirm({ kind: "one", doc: d }); }}>
                      <Icon name="trash" size={16} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {!loading && data.items.length > 0 && (
        <div className="list-foot">
          <span className="muted">Showing {data.items.length} of {data.total}</span>
          {hasMore && <button className="btn small ghost" onClick={() => setShown((n) => n + PAGE)}>Load more</button>}
          <span className="foot-actions">
            {narrowed && <button className="link" onClick={clearAll}>Clear search and filters</button>}
            {totalAll > 0 && (
              <button className="btn small danger" onClick={() => setConfirm({ kind: "all" })}>
                <Icon name="trash" size={14} /> Clear all
              </button>
            )}
          </span>
        </div>
      )}

      {confirm && (
        <ConfirmDialog
          title={confirm.kind === "one" ? "Delete this document?" : `Delete all ${totalAll} documents?`}
          phrase={confirm.kind === "all" ? "DELETE" : undefined}
          busy={busy}
          onConfirm={confirmDelete}
          onCancel={() => setConfirm(null)}
        >
          {confirm.kind === "one"
            ? <>“{confirm.doc.filename}” and its extracted data will be removed. This cannot be undone.</>
            : <>Every uploaded file, extracted value, validation result and search entry will be permanently removed. This cannot be undone.</>}
        </ConfirmDialog>
      )}
    </div>
  );
}
