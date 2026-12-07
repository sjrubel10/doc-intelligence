import React from "react";
import { api } from "../api.js";
import { useAction } from "../hooks.js";

/** Downloads the currently filtered documents as CSV or Excel. */
export default function ExportMenu({ params }) {
  const [run, busy] = useAction();
  return (
    <span className="seg" role="group" aria-label="Export">
      {["csv", "xlsx"].map((f) => (
        <button key={f} className="btn small ghost" disabled={busy} onClick={() => run(() => api.exportList(f, params), `Exported ${f.toUpperCase()}`)}>
          {f === "csv" ? "CSV" : "Excel"}
        </button>
      ))}
    </span>
  );
}
