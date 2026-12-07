import { useCallback, useEffect, useState } from "react";
import { applyTheme, getMode, saveMode } from "./theme.js";
import { useToast } from "./ui.jsx";

/** Runs an async API call, tracks busy state and reports failures as a toast. */
export function useAction() {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const run = useCallback(
    async (fn, successMsg) => {
      setBusy(true);
      try {
        const r = await fn();
        if (successMsg) toast.success(successMsg);
        return r;
      } catch (e) {
        toast.error(e.message);
      } finally {
        setBusy(false);
      }
    },
    [toast]
  );
  return [run, busy];
}

/** Debounces a fast-changing value (search box, filters). */
export function useDebounced(value, ms = 250) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/** Current theme mode + setter. In "system" mode it re-applies whenever the device switches day/night. */
export function useTheme() {
  const [mode, setModeState] = useState(getMode);
  useEffect(() => {
    applyTheme(mode);
    saveMode(mode);
    if (mode !== "system") return;
    const mq = window.matchMedia?.("(prefers-color-scheme: dark)");
    if (!mq) return;
    const onChange = () => applyTheme("system");
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [mode]);
  return [mode, setModeState];
}
