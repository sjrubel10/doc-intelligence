import React, { useState } from "react";
import { api } from "../api.js";
import { useAction } from "../hooks.js";
import { useToast } from "../ui.jsx";
import LineItemsEditor, { toForm, toPayload } from "./LineItemsEditor.jsx";

const FIELDS = [
  ["invoice_number", "Invoice number"], ["invoice_date", "Invoice date (YYYY-MM-DD)"],
  ["supplier_name", "Supplier"], ["customer_name", "Customer"],
  ["subtotal", "Subtotal", true], ["tax", "Tax", true], ["total", "Total", true], ["currency", "Currency (ISO code)"],
];
const initial = (data) => ({ ...Object.fromEntries(FIELDS.map(([k]) => [k, data[k] ?? ""])), line_items: toForm(data.line_items || []) });

/** Editable extraction result. Remount (via `key`) whenever the server data changes. */
export default function ExtractionForm({ docId, data, uncertain, errorFields, onSaved }) {
  const toast = useToast();
  const [run, busy] = useAction();
  const [form, setForm] = useState(() => initial(data));
  const base = initial(data);
  const changedFields = FIELDS.filter(([k]) => String(form[k]) !== String(base[k]));
  const itemsChanged = JSON.stringify(form.line_items) !== JSON.stringify(base.line_items);
  const dirty = changedFields.length > 0 || itemsChanged;

  async function save() {
    const fields = {};
    for (const [k, , numeric] of changedFields) {
      const v = String(form[k]).trim();
      if (!numeric) fields[k] = v || null;
      else if (!v) fields[k] = null;
      else if (Number.isNaN(Number(v))) return toast.error(`${k.replace("_", " ")} must be a number`);
      else fields[k] = Number(v);
    }
    if (itemsChanged) {
      const r = toPayload(form.line_items);
      if (r.error) return toast.error(r.error);
      fields.line_items = r.items;
    }
    if (await run(() => api.correct(docId, fields), "Correction saved and re-validated")) onSaved();
  }

  return (
    <>
      <div className="grid">
        {FIELDS.map(([k, label, numeric]) => (
          <label key={k} className={`fld ${uncertain.has(k) ? "uncertain" : ""} ${errorFields.has(k) ? "bad" : ""}`}>
            <span>{label}{uncertain.has(k) && <em> · please verify</em>}</span>
            <input value={form[k]} inputMode={numeric ? "decimal" : undefined} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
          </label>
        ))}
      </div>

      <h3>Line items ({form.line_items.length})</h3>
      <LineItemsEditor items={form.line_items} onChange={(line_items) => setForm({ ...form, line_items })} />

      <div className="row">
        <button className="btn" disabled={!dirty || busy} onClick={save}>{busy ? "Saving…" : "Save correction"}</button>
        {dirty && <button className="btn ghost" onClick={() => setForm(base)}>Discard changes</button>}
      </div>
    </>
  );
}
