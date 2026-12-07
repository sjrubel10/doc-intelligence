import React from "react";
import { useTheme } from "../hooks.js";
import { Icon } from "../icons.jsx";

const OPTIONS = [
  ["light", "sun", "Light"],
  ["system", "auto", "Auto (follows your device)"],
  ["dark", "moon", "Dark"],
];

/** Three-way switch: Light / Auto / Dark. Auto follows the device's day-night setting. */
export default function ThemeToggle() {
  const [mode, setMode] = useTheme();
  return (
    <div className="theme-toggle" role="radiogroup" aria-label="Colour theme">
      {OPTIONS.map(([value, icon, label]) => (
        <button key={value} role="radio" aria-checked={mode === value} aria-label={label} title={label} className={mode === value ? "on" : ""} onClick={() => setMode(value)}>
          <Icon name={icon} size={16} />
        </button>
      ))}
    </div>
  );
}
