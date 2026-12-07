import React from "react";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderApp } from "./test/render.jsx";
import ThemeToggle from "./components/ThemeToggle.jsx";
import StatCards from "./components/StatCards.jsx";

/** jsdom has no matchMedia: fake a device whose day/night setting we can flip. */
function fakeDevice(dark) {
  const listeners = new Set();
  const mq = { matches: dark, addEventListener: (_, f) => listeners.add(f), removeEventListener: (_, f) => listeners.delete(f) };
  window.matchMedia = vi.fn(() => mq);
  return { setDark(v) { mq.matches = v; listeners.forEach((f) => f()); } };
}
const theme = () => document.documentElement.dataset.theme;

beforeEach(() => { localStorage.clear(); delete document.documentElement.dataset.theme; });

describe("theme", () => {
  it("follows the device by default and changes live when day turns to night", () => {
    const device = fakeDevice(false);
    renderApp(<ThemeToggle />);
    expect(theme()).toBe("light");
    expect(screen.getByRole("radio", { name: /auto/i })).toBeChecked();
    device.setDark(true);
    expect(theme()).toBe("dark");
  });

  it("lets the user override the device and remembers the choice", async () => {
    const device = fakeDevice(false);
    const { unmount } = renderApp(<ThemeToggle />);
    await userEvent.click(screen.getByRole("radio", { name: "Dark" }));
    expect(theme()).toBe("dark");
    expect(localStorage.getItem("theme")).toBe("dark");
    device.setDark(false);            // device goes to day, but the user chose dark
    expect(theme()).toBe("dark");
    unmount();
    renderApp(<ThemeToggle />);       // "reload": the saved choice is restored
    expect(screen.getByRole("radio", { name: "Dark" })).toBeChecked();
  });

  it("returns to Auto and forgets the override", async () => {
    fakeDevice(true);
    renderApp(<ThemeToggle />);
    await userEvent.click(screen.getByRole("radio", { name: "Light" }));
    expect(theme()).toBe("light");
    await userEvent.click(screen.getByRole("radio", { name: /auto/i }));
    expect(theme()).toBe("dark");
    expect(localStorage.getItem("theme")).toBeNull();
  });
});

describe("summary cards", () => {
  const stats = { total: 7, by: { completed: 4, needs_review: 2, queued: 1, processing: 0, failed: 0 } };
  it("show counts and filter the list when clicked; clicking again clears", async () => {
    const onPick = vi.fn();
    const { rerender } = renderApp(<StatCards stats={stats} active="" onPick={onPick} />);
    expect(screen.getByRole("button", { name: /needs review/i })).toHaveTextContent("2");
    expect(screen.getByRole("button", { name: /processing/i })).toHaveTextContent("1");
    await userEvent.click(screen.getByRole("button", { name: /needs review/i }));
    expect(onPick).toHaveBeenCalledWith("needs_review");
    rerender(<StatCards stats={stats} active="needs_review" onPick={onPick} />);
    await userEvent.click(screen.getByRole("button", { name: /needs review/i }));
    expect(onPick).toHaveBeenLastCalledWith("");
  });
});
