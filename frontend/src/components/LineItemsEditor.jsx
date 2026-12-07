import React from "react";

const COLS = [["description", "Description", "text"], ["quantity", "Qty", "num"], ["unit_price", "Unit price", "num"], ["amount", "Amount", "num"]];
export const blankItem = () => ({ description: "", quantity: "", unit_price: "", amount: "" });

/** Editable line-item table. Values are kept as strings while typing; see toPayload(). */
export default function LineItemsEditor({ items, onChange }) {
  const set = (i, key, value) => onChange(items.map((it, n) => (n === i ? { ...it, [key]: value } : it)));
  return (
    <>
      {items.length > 0 && (
        <table className="table compact editor">
          <thead>
            <tr>{COLS.map(([k, label, kind]) => <th key={k} className={kind === "num" ? "num" : ""}>{label}</th>)}<th aria-label="Remove" /></tr>
          </thead>
          <tbody>
            {items.map((it, i) => (
              <tr key={i}>
                {COLS.map(([k, label, kind]) => (
                  <td key={k}>
                    <input aria-label={`${label} (line ${i + 1})`} className={kind === "num" ? "num" : ""} inputMode={kind === "num" ? "decimal" : undefined} value={it[k]} onChange={(e) => set(i, k, e.target.value)} />
                  </td>
                ))}
                <td><button className="icon-btn" aria-label={`Remove line ${i + 1}`} title="Remove line" onClick={() => onChange(items.filter((_, n) => n !== i))}>×</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <button className="btn small ghost" onClick={() => onChange([...items, blankItem()])}>+ Add line</button>
    </>
  );
}

/** String form values -> API payload. Returns {error} for a non-numeric cell. Fully blank rows are dropped. */
export function toPayload(items) {
  const out = [];
  for (const [n, it] of items.entries()) {
    if (COLS.every(([k]) => !String(it[k]).trim())) continue;
    const row = { description: String(it.description).trim() || null };
    for (const k of ["quantity", "unit_price", "amount"]) {
      const v = String(it[k]).trim();
      if (!v) row[k] = null;
      else if (Number.isNaN(Number(v))) return { error: `Line ${n + 1}: '${k.replace("_", " ")}' must be a number` };
      else row[k] = Number(v);
    }
    out.push(row);
  }
  return { items: out };
}

export const toForm = (items) => items.map((it) => ({ description: it.description ?? "", quantity: it.quantity ?? "", unit_price: it.unit_price ?? "", amount: it.amount ?? "" }));
