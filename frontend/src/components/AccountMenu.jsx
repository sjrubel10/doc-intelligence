import React, { useEffect, useRef, useState } from "react";
import { api, setToken } from "../api.js";
import { useAction } from "../hooks.js";
import { Icon } from "../icons.jsx";

/** Signed-in admin: name, change password, sign out. */
export default function AccountMenu({ username, onSignedOut }) {
  const box = useRef(null);
  const [run, busy] = useAction();
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ current: "", next: "", again: "" });
  const mismatch = form.again && form.next !== form.again;

  useEffect(() => {
    if (!open) return;
    const close = (e) => (e.key === "Escape" || (e.type === "mousedown" && !box.current?.contains(e.target))) && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);

  const signOut = () => { setToken(""); onSignedOut(); };
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  async function change(e) {
    e.preventDefault();
    if (await run(() => api.changePassword(form.current, form.next).then(() => true), "Password changed")) {
      setForm({ current: "", next: "", again: "" });
      setOpen(false);
    }
  }

  return (
    <div className="popover-wrap" ref={box}>
      <button className="account-btn" aria-expanded={open} aria-label={`Account: ${username}`} onClick={() => setOpen((o) => !o)}>
        <span className="avatar">{username.slice(0, 1).toUpperCase()}</span>
        <span className="account-name">{username}</span>
      </button>
      {open && (
        <div className="popover wide">
          <div className="popover-title">Signed in as <b>{username}</b></div>
          <form onSubmit={change} className="stack">
            <h3>Change password</h3>
            <label className="fld"><span>Current password</span><input type="password" autoComplete="current-password" required value={form.current} onChange={set("current")} /></label>
            <label className="fld"><span>New password (min. 8 characters)</span><input type="password" autoComplete="new-password" required minLength={8} value={form.next} onChange={set("next")} /></label>
            <label className="fld"><span>Repeat new password</span><input type="password" autoComplete="new-password" required value={form.again} onChange={set("again")} aria-invalid={!!mismatch} /></label>
            {mismatch && <div className="muted bad-text">Passwords do not match.</div>}
            <button className="btn small" disabled={busy || !form.current || form.next.length < 8 || !!mismatch || !form.again}>Update password</button>
          </form>
          <button className="btn small ghost signout" onClick={signOut}><Icon name="x" size={14} /> Sign out</button>
        </div>
      )}
    </div>
  );
}
