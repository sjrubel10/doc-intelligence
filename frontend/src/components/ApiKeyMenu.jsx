import React, { useEffect, useRef, useState } from "react";
import { getKey, setKey } from "../api.js";
import { Icon } from "../icons.jsx";
import { useToast } from "../ui.jsx";

/** The API key is only needed when the backend sets APP_API_KEY, so it lives in a small popover. */
export default function ApiKeyMenu({ onSaved }) {
  const toast = useToast();
  const box = useRef(null);
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState(getKey());

  useEffect(() => {
    if (!open) return;
    const close = (e) => (e.key === "Escape" || (e.type === "mousedown" && !box.current?.contains(e.target))) && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => { document.removeEventListener("mousedown", close); document.removeEventListener("keydown", close); };
  }, [open]);

  const save = (e) => {
    e.preventDefault();
    setKey(value.trim());
    toast.success(value.trim() ? "API key saved" : "API key removed");
    setOpen(false);
    onSaved();
  };

  return (
    <div className="popover-wrap" ref={box}>
      <button className="icon-btn boxed" aria-label="API key" aria-expanded={open} title="API key" onClick={() => setOpen((o) => !o)}>
        <Icon name="key" size={16} />
        {getKey() && <span className="dot" aria-hidden />}
      </button>
      {open && (
        <form className="popover" onSubmit={save}>
          <label className="fld">
            <span>API key</span>
            <input type="password" autoFocus placeholder="Only if the server requires one" value={value} onChange={(e) => setValue(e.target.value)} />
          </label>
          <div className="muted">Sent as the <code>X-API-Key</code> header. Stored only in this browser.</div>
          <button className="btn small">Save</button>
        </form>
      )}
    </div>
  );
}
