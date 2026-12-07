import React, { useRef, useState } from "react";
import { api } from "../api.js";
import { useAction } from "../hooks.js";
import { useToast } from "../ui.jsx";

const ACCEPT = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv";

export default function Upload({ onUploaded }) {
  const toast = useToast();
  const input = useRef(null);
  const [drag, setDrag] = useState(false);
  const [run, busy] = useAction();

  async function send(fileList) {
    const files = [...fileList];
    if (!files.length) return;
    const r = await run(() => api.upload(files));
    if (input.current) input.current.value = "";
    if (!r) return;
    const ok = r.documents.filter((d) => !d.error).length;
    r.documents.filter((d) => d.error).forEach((d) => toast.error(`${d.filename}: ${d.error}`));
    if (ok) toast.success(`${ok} file(s) uploaded — processing started`);
    onUploaded();
  }

  const open = () => input.current?.click();
  return (
    <div
      className={`drop ${drag ? "drag" : ""} ${busy ? "busy" : ""}`}
      role="button"
      tabIndex={0}
      onClick={open}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && open()}
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); send(e.dataTransfer.files); }}
    >
      <input ref={input} type="file" multiple hidden accept={ACCEPT} onChange={(e) => send(e.target.files)} />
      <div className="drop-icon" aria-hidden>⬆</div>
      <div className="drop-title">{busy ? "Uploading…" : "Drop invoices here, or click to browse"}</div>
      <div className="muted">PDF, JPG, PNG, TIFF, XLSX, XLS, CSV · up to 200 MB each</div>
    </div>
  );
}
