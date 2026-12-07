import React, { useState } from "react";
import { api, setToken } from "../api.js";
import { Icon } from "../icons.jsx";
import { useAction } from "../hooks.js";
import { useToast } from "../ui.jsx";
import ThemeToggle from "./ThemeToggle.jsx";
import { FEATURES } from "./Welcome.jsx";

/** Full-page sign-in shown when the server requires the admin to log in. */
export default function Login({ onSignedIn, expired }) {
  const toast = useToast();
  const [run, busy] = useAction();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    setError("");
    try {
      const r = await api.login(username.trim(), password);
      setToken(r.token);
      toast.success(`Welcome, ${r.username}`);
      onSignedIn(r.username);
    } catch (err) {
      setError(err.message.replace(/^\d+:\s*/, ""));
      setPassword("");
    }
  }

  return (
    <main className="login-page">
      <div className="login-theme"><ThemeToggle /></div>
      <section className="landing" aria-label="About">
        <span className="logo big"><Icon name="doc" size={26} /></span>
        <span className="eyebrow">Document Intelligence</span>
        <p className="landing-title">Invoices in. Clean, checked data out.</p>
        <p className="landing-sub">Read invoices from PDFs, scans and spreadsheets, check the numbers, and keep only what you can trust.</p>
        <ul className="features">
          {FEATURES.map(([icon, title, text]) => (
            <li key={title}>
              <span className="feat-icon"><Icon name={icon} size={18} /></span>
              <div><b>{title}</b><span>{text}</span></div>
            </li>
          ))}
        </ul>
      </section>
      <div className="login-side">
        <form className="login-card" onSubmit={submit} aria-labelledby="login-title">
          <h1 id="login-title">Welcome back</h1>
          <p className="muted">Sign in to continue</p>
          {expired && !error && <div className="hint">Your session has ended. Please sign in again.</div>}
          {error && <div className="hint bad" role="alert">{error}</div>}
          <label className="fld">
            <span>Username</span>
            <input autoFocus autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label className="fld">
            <span>Password</span>
            <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <button className="btn wide" disabled={busy || !username.trim() || !password}>Sign in</button>
        </form>
      </div>
    </main>
  );
}
