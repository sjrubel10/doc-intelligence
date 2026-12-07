import React, { useEffect, useRef, useState } from "react";

/**
 * Modal confirmation for destructive actions. With `phrase`, the user must type it before the button works
 * (used for "delete everything"). Esc or a click outside cancels.
 */
export default function ConfirmDialog({ title, children, confirmLabel = "Delete", phrase, busy, onConfirm, onCancel }) {
  const [typed, setTyped] = useState("");
  const first = useRef(null);
  const ready = !phrase || typed.trim() === phrase;

  useEffect(() => {
    first.current?.focus();
    const onKey = (e) => e.key === "Escape" && onCancel();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onCancel]);

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onCancel()}>
      <form className="modal" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title" onSubmit={(e) => { e.preventDefault(); ready && !busy && onConfirm(); }}>
        <h2 id="confirm-title">{title}</h2>
        <div className="modal-body">{children}</div>
        {phrase && (
          <label className="fld">
            <span>Type <b>{phrase}</b> to confirm</span>
            <input ref={first} value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
          </label>
        )}
        <div className="modal-actions">
          <button type="button" className="btn ghost" ref={phrase ? undefined : first} onClick={onCancel}>Cancel</button>
          <button type="submit" className="btn danger solid" disabled={!ready || busy}>{busy ? "Deleting…" : confirmLabel}</button>
        </div>
      </form>
    </div>
  );
}
