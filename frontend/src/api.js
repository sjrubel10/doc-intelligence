// VITE_API_URL: full URL in dev; empty string = same origin (UI and API behind one server).
const RAW = import.meta.env.VITE_API_URL;
const BASE = (RAW === undefined ? "http://localhost:8001" : RAW).replace(/\/$/, "");

export const getKey = () => localStorage.getItem("apiKey") || import.meta.env.VITE_API_KEY || "";
export const setKey = (k) => (k ? localStorage.setItem("apiKey", k) : localStorage.removeItem("apiKey"));

// Admin sign-in token (kept in this browser only). Cleared automatically when the server says it is no longer valid.
export const getToken = () => localStorage.getItem("token") || "";
export const setToken = (t) => (t ? localStorage.setItem("token", t) : localStorage.removeItem("token"));
export const SESSION_EXPIRED = "auth:expired";

async function send(path, { method = "GET", body, params, form } = {}) {
  const url = new URL(BASE + path, window.location.origin);
  Object.entries(params || {}).forEach(([k, v]) => v !== "" && v != null && url.searchParams.set(k, v));
  const headers = {};
  if (getKey()) headers["X-API-Key"] = getKey();
  if (getToken()) headers["Authorization"] = `Bearer ${getToken()}`;
  if (body) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(url, { method, headers, body: form || (body ? JSON.stringify(body) : undefined) });
  } catch {
    throw new Error(`Cannot reach the backend at ${BASE || window.location.origin}. Is it running?`);
  }
  if (res.status === 401 && getToken() && path !== "/api/auth/login") {
    setToken("");
    window.dispatchEvent(new Event(SESSION_EXPIRED));
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch { /* body was not JSON */ }
    throw new Error(`${res.status}: ${msg}`);
  }
  return res;
}

const json = async (path, opts) => {
  const res = await send(path, opts);
  return res.status === 204 ? null : res.json();
};

/** Fetch a protected file (the API key travels in a header, so a plain <a href> would not work). */
async function blobUrl(path, params) {
  return URL.createObjectURL(await (await send(path, { params })).blob());
}

export const api = {
  health: () => json("/health"),
  login: (username, password) => json("/api/auth/login", { method: "POST", body: { username, password } }),
  me: () => json("/api/auth/me"),
  changePassword: (current_password, new_password) => json("/api/auth/change-password", { method: "POST", body: { current_password, new_password } }),
  stats: () => json("/api/stats"),
  list: (params) => json("/api/documents", { params }),
  get: (id) => json(`/api/documents/${id}`),
  upload: (files) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return json("/api/documents", { method: "POST", form });
  },
  correct: (id, fields) => json(`/api/documents/${id}/extraction`, { method: "PATCH", body: { fields } }),
  reprocess: (id) => json(`/api/documents/${id}/reprocess`, { method: "POST" }),
  reprocessFailed: () => json("/api/documents/reprocess-failed", { method: "POST" }),
  remove: (id) => json(`/api/documents/${id}`, { method: "DELETE" }),
  removeAll: () => json("/api/documents", { method: "DELETE", params: { confirm: "true" } }),
  search: (q, mode, limit) => json("/api/search", { params: { q, mode, limit } }),
  files: () => json("/api/files"),
  crossVerifyFiles: (left, right) => json("/api/cross-verify/files", { method: "POST", body: { left, right } }),
  crossVerify: (ids) => json("/api/cross-verify", { method: "POST", body: { document_ids: ids } }),

  /** Open the original upload in a new tab. */
  async openOriginal(id) {
    const url = await blobUrl(`/api/documents/${id}/file`);
    window.open(url, "_blank", "noopener");
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  },
  /** Download the filtered list as csv or xlsx. */
  async exportList(format, params) {
    const url = await blobUrl("/api/export", { ...params, format });
    const a = Object.assign(document.createElement("a"), { href: url, download: `invoices.${format}` });
    a.click();
    URL.revokeObjectURL(url);
  },
};
