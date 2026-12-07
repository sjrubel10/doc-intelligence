// Theme = the user's choice ("light" | "dark" | "system"); the page itself only ever sees the resolved
// value in <html data-theme>. "system" follows the device's day/night setting live.
const KEY = "theme";
export const MODES = ["light", "system", "dark"];

export const getMode = () => {
  const m = localStorage.getItem(KEY);
  return MODES.includes(m) ? m : "system";
};
const prefersDark = () => window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
export const resolveTheme = (mode) => (mode === "system" ? (prefersDark() ? "dark" : "light") : mode);

export function applyTheme(mode) {
  document.documentElement.dataset.theme = resolveTheme(mode);
}
export function saveMode(mode) {
  if (mode === "system") localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, mode);
}
