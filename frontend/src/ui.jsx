import React, { createContext, useCallback, useContext, useMemo, useState } from "react";

/* ---------- formatting ---------- */
export const money = (v, cur) =>
  v == null ? "—" : `${Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}${cur ? " " + cur : ""}`;
export const when = (s) => (s ? new Date(s).toLocaleString() : "");

/* ---------- small presentational pieces ---------- */
const STATUS = {
  queued: "Queued", processing: "Processing", completed: "Completed", needs_review: "Needs review", failed: "Failed",
};
export const StatusBadge = ({ status }) => <span className={`badge badge-${status}`}>{STATUS[status] || status}</span>;
export const Severity = ({ level }) => <span className={`sev sev-${level}`}>{level}</span>;
export const Spinner = () => <span className="spinner" role="status" aria-label="Loading" />;
export const Empty = ({ icon = "📄", title, hint }) => (
  <div className="empty">
    <div className="empty-icon" aria-hidden>{icon}</div>
    <div className="empty-title">{title}</div>
    {hint && <div className="muted">{hint}</div>}
  </div>
);

/* ---------- toast notifications (replaces prop-drilled error handlers) ---------- */
const ToastCtx = createContext(null);
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const dismiss = useCallback((id) => setItems((l) => l.filter((t) => t.id !== id)), []);
  const push = useCallback((kind, text) => {
    const id = Math.random().toString(36).slice(2);
    setItems((l) => [...l, { id, kind, text }]);
    setTimeout(() => dismiss(id), kind === "error" ? 8000 : 3500);
  }, [dismiss]);
  const api = useMemo(() => ({ error: (t) => push("error", t), success: (t) => push("success", t) }), [push]);

  return (
    <ToastCtx.Provider value={api}>
      {children}
      <div className="toasts" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast toast-${t.kind}`} role={t.kind === "error" ? "alert" : "status"}>
            <span>{t.text}</span>
            <button className="link" onClick={() => dismiss(t.id)} aria-label="Dismiss">×</button>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
