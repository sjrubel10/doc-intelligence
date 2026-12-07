import React from "react";
import { Icon } from "../icons.jsx";

const CARDS = [
  { key: "total", label: "All documents", icon: "doc", tone: "", status: "", value: (s) => s.total },
  { key: "completed", label: "Completed", icon: "check", tone: "ok", status: "completed", value: (s) => s.by.completed || 0 },
  { key: "needs_review", label: "Needs review", icon: "alert", tone: "warn", status: "needs_review", value: (s) => s.by.needs_review || 0 },
  { key: "processing", label: "Processing", icon: "clock", tone: "info", status: "processing", value: (s) => (s.by.queued || 0) + (s.by.processing || 0) },
  { key: "failed", label: "Failed", icon: "x", tone: "bad", status: "failed", value: (s) => s.by.failed || 0 },
];

/** Summary cards; clicking one filters the document list to that status. */
export default function StatCards({ stats, active, onPick }) {
  return (
    <section className="stats" aria-label="Summary">
      {CARDS.map((c) => (
        <button key={c.key} className={`stat ${c.tone} ${active === c.status ? "active" : ""}`} aria-pressed={active === c.status} onClick={() => onPick(active === c.status ? "" : c.status)}>
          <span className="stat-icon"><Icon name={c.icon} size={20} /></span>
          <span>
            <span className="stat-n">{c.value(stats)}</span>
            <span className="stat-k">{c.label}</span>
          </span>
        </button>
      ))}
    </section>
  );
}
