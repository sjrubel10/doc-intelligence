import React, { useCallback, useEffect, useState } from "react";
import { SESSION_EXPIRED, api, getToken } from "./api.js";
import { Icon } from "./icons.jsx";
import { Spinner, useToast } from "./ui.jsx";
import AccountMenu from "./components/AccountMenu.jsx";
import ApiKeyMenu from "./components/ApiKeyMenu.jsx";
import CrossVerify from "./components/CrossVerify.jsx";
import DocDetail from "./components/DocDetail.jsx";
import DocList from "./components/DocList.jsx";
import FileCompare from "./components/FileCompare.jsx";
import Login from "./components/Login.jsx";
import StatCards from "./components/StatCards.jsx";
import ThemeToggle from "./components/ThemeToggle.jsx";
import Upload from "./components/Upload.jsx";
import Welcome from "./components/Welcome.jsx";

const POLL_MS = 2000;
const VIEWS = [["documents", "Documents"], ["files", "Compare files"], ["verify", "Compare documents"]];

export default function App() {
  const toast = useToast();
  const [view, setView] = useState("documents");
  const [selected, setSelected] = useState(null);
  const [status, setStatus] = useState("");
  const [health, setHealth] = useState(undefined); // undefined = checking, null = offline
  const [stats, setStats] = useState({ total: 0, by: {} });
  const [tick, setTick] = useState(0);
  const [user, setUser] = useState(null);        // signed-in admin (only when the server requires login)
  const [expired, setExpired] = useState(false);
  const [restored, setRestored] = useState(false); // saved token checked? (avoids flashing the login page)

  const refresh = useCallback(() => setTick((n) => n + 1), []);

  useEffect(() => {
    api.health().then(setHealth).catch((e) => { setHealth(null); toast.error(e.message); });
  }, [toast]);

  // Server wants a login: restore the session from the saved token, and react when it stops being valid.
  const needsLogin = health?.auth === "login";
  useEffect(() => {
    if (!needsLogin) return;
    if (!getToken()) return setRestored(true);
    api.me().then((r) => setUser(r.username)).catch(() => {}).finally(() => setRestored(true));
  }, [needsLogin]);
  useEffect(() => {
    const onExpired = () => { setUser(null); setExpired(true); };
    window.addEventListener(SESSION_EXPIRED, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED, onExpired);
  }, []);

  const signedOut = needsLogin && !user;
  useEffect(() => {
    if (!health || signedOut) return; // wait until we know whether a login is needed
    api.stats().then((s) => setStats({ total: s.total, by: s.by_status })).catch(() => {});
  }, [tick, signedOut, health]);

  // Keep refreshing while anything is still being processed.
  const busyCount = (stats.by.queued || 0) + (stats.by.processing || 0);
  useEffect(() => {
    if (!busyCount || signedOut) return;
    const t = setInterval(refresh, POLL_MS);
    return () => clearInterval(t);
  }, [busyCount, refresh, signedOut]);

  /** ids = the documents that were deleted, or null when everything was cleared. */
  const onDeleted = useCallback((ids) => {
    setSelected((cur) => (ids === null || ids.includes(cur) ? null : cur));
    refresh();
  }, [refresh]);

  const mode = health === undefined ? "Connecting…" : health ? (health.llm === "claude" ? "AI: Claude" : "Rules-only mode") : "Backend offline";

  if (health === undefined || (needsLogin && !restored)) return <div className="login-page"><Spinner /></div>;
  if (signedOut && health) return <Login expired={expired} onSignedIn={(name) => { setUser(name); setExpired(false); refresh(); }} />;

  return (
    <>
      <header className="top">
        <div className="top-in">
          <div className="brand">
            <span className="logo"><Icon name="doc" size={20} /></span>
            <div>
              <h1>Document Intelligence</h1>
              <span className={`pill ${health ? "pill-ok" : health === null ? "pill-off" : ""}`}>{mode}</span>
            </div>
          </div>
          <nav aria-label="Main">
            {VIEWS.map(([id, label]) => (
              <button key={id} className={`tab ${view === id ? "active" : ""}`} aria-current={view === id ? "page" : undefined} onClick={() => setView(id)}>{label}</button>
            ))}
          </nav>
          <div className="top-tools">
            {user ? <AccountMenu username={user} onSignedOut={() => { setUser(null); setSelected(null); }} /> : health?.auth === "key" && <ApiKeyMenu onSaved={refresh} />}
            <ThemeToggle />
          </div>
        </div>
      </header>

      <div className="app">
        {view === "documents" ? (
          <>
            <StatCards stats={stats} active={status} onPick={setStatus} />
            <main className="split">
              <div className="col">
                <Upload onUploaded={refresh} />
                {stats.total === 0 && health ? <Welcome /> : (
                  <DocList tick={tick} status={status} onStatus={setStatus} selectedId={selected} onSelect={setSelected} onChanged={refresh} onDeleted={onDeleted} failedCount={stats.by.failed || 0} totalAll={stats.total} />
                )}
              </div>
              <DocDetail id={selected} tick={tick} onChanged={refresh} onDeleted={onDeleted} />
            </main>
          </>
        ) : view === "files" ? (
          <FileCompare />
        ) : (
          <CrossVerify />
        )}
      </div>
    </>
  );
}
