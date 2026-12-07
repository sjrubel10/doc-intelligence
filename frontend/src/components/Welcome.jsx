import React from "react";
import { Icon } from "../icons.jsx";

export const FEATURES = [
  ["doc", "Any file", "PDF, scans, photos, Excel and CSV, including Bangla invoices."],
  ["check", "Checked, not guessed", "A missing value stays empty. Doubtful ones are flagged for you."],
  ["alert", "Catches mistakes", "Wrong totals, line-item maths and duplicate invoices are found automatically."],
  ["download", "Ready to use", "Search, review, then export clean data as CSV or Excel."],
];

const STEPS = [
  ["upload", "Upload", "Drop files in the box above. Many at once is fine."],
  ["review", "Review", "Fields are read automatically; confirm anything highlighted."],
  ["download", "Export", "Download the checked invoices as CSV or Excel."],
];

/** Shown while there are no documents: a short pitch and the three-step flow. */
export default function Welcome() {
  return (
    <section className="welcome" aria-label="Getting started">
      <span className="eyebrow">Getting started</span>
      <h2>Turn invoices into clean, checked data</h2>
      <p className="muted">Upload your first invoice to begin. Nothing is guessed: if a value is not on the document it stays empty, and anything uncertain is flagged for review.</p>
      <ol className="steps">
        {STEPS.map(([icon, title, text], i) => (
          <li key={title}>
            <span className="step-icon"><Icon name={icon} size={20} /></span>
            <div><b>{i + 1}. {title}</b><div className="muted">{text}</div></div>
          </li>
        ))}
      </ol>
      <p className="muted small">No files at hand? Use the examples in the <code>sample-invoices</code> folder.</p>
    </section>
  );
}
