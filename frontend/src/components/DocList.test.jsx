import React from "react";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderApp } from "../test/render.jsx";
import DocList from "./DocList.jsx";
import { api } from "../api.js";

vi.mock("../api.js", () => ({ api: { list: vi.fn(), search: vi.fn(), reprocessFailed: vi.fn(), exportList: vi.fn(), remove: vi.fn(), removeAll: vi.fn() } }));

const doc = (n) => ({ id: `id${n}`, filename: `file${n}.pdf`, supplier_name: "ACME", invoice_number: `INV-${n}`, total: 11, currency: "USD", status: "needs_review", issue_count: 2 });
const many = (n) => Array.from({ length: n }, (_, i) => doc(i + 1));
const setup = (props = {}) => {
  const p = { tick: 0, status: "", onStatus: vi.fn(), selectedId: null, onSelect: vi.fn(), onChanged: vi.fn(), onDeleted: vi.fn(), failedCount: 0, totalAll: 3, ...props };
  renderApp(<DocList {...p} />);
  return p;
};

beforeEach(() => vi.clearAllMocks());

describe("listing", () => {
  it("lists documents with status and issue count", async () => {
    api.list.mockResolvedValue({ total: 1, items: [doc(1)] });
    setup();
    expect(await screen.findByText("file1.pdf")).toBeInTheDocument();
    expect(screen.getByText("Needs review")).toBeInTheDocument();
    expect(screen.getByTitle("Validation issues")).toHaveTextContent("2");
  });

  it("shows a helpful empty state", async () => {
    api.list.mockResolvedValue({ total: 0, items: [] });
    setup({ totalAll: 0 });
    expect(await screen.findByText(/no documents yet/i)).toBeInTheDocument();
  });

  it("offers to retry failed documents", async () => {
    api.list.mockResolvedValue({ total: 0, items: [] });
    setup({ failedCount: 3 });
    expect(await screen.findByText(/3 document\(s\) failed/i)).toBeInTheDocument();
  });
});

describe("search goes through the API", () => {
  it("sends the typed text to the server as one debounced request", async () => {
    api.list.mockResolvedValue({ total: 0, items: [] });
    setup();
    await waitFor(() => expect(api.list).toHaveBeenCalled());
    api.list.mockClear();
    await userEvent.type(screen.getByLabelText("Search documents"), "acme");
    await waitFor(() => expect(api.list).toHaveBeenCalledWith(expect.objectContaining({ q: "acme" })));
    expect(api.list.mock.calls.every(([a]) => a.q === "acme" || a.q === "")).toBe(true);   // never a half-typed word
    expect(api.list.mock.calls.length).toBeLessThanOrEqual(2);                             // not one request per key
  });

  it("uses the semantic endpoint when asked to", async () => {
    api.list.mockResolvedValue({ total: 0, items: [] });
    api.search.mockResolvedValue({ items: [], note: null });
    setup();
    await userEvent.click(screen.getByLabelText(/semantic/i));
    await userEvent.type(screen.getByLabelText("Search documents"), "food supplier");
    await waitFor(() => expect(api.search).toHaveBeenCalledWith("food supplier", "semantic", 20));
  });
});

describe("load more", () => {
  it("asks the server for the next batch and hides the button when everything is shown", async () => {
    api.list.mockImplementation(async ({ limit }) => ({ total: 45, items: many(45).slice(0, limit) }));
    setup();
    expect(await screen.findByText("Showing 20 of 45")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /load more/i }));
    expect(await screen.findByText("Showing 40 of 45")).toBeInTheDocument();
    expect(api.list).toHaveBeenLastCalledWith(expect.objectContaining({ limit: 40, offset: 0 }));
    await userEvent.click(screen.getByRole("button", { name: /load more/i }));
    expect(await screen.findByText("Showing 45 of 45")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /load more/i })).not.toBeInTheDocument();
  });
});

describe("deleting", () => {
  beforeEach(() => api.list.mockResolvedValue({ total: 2, items: [doc(1), doc(2)] }));

  it("deletes one document only after confirmation, without selecting the row", async () => {
    api.remove.mockResolvedValue(null);
    const p = setup();
    await userEvent.click(await screen.findByRole("button", { name: "Delete file1.pdf" }));
    expect(p.onSelect).not.toHaveBeenCalled();                    // the click did not open the row
    expect(api.remove).not.toHaveBeenCalled();                    // nothing deleted yet
    const dialog = screen.getByRole("alertdialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(api.remove).toHaveBeenCalledWith("id1"));
    expect(p.onDeleted).toHaveBeenCalledWith(["id1"]);
  });

  it("can be cancelled", async () => {
    setup();
    await userEvent.click(await screen.findByRole("button", { name: "Delete file1.pdf" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(api.remove).not.toHaveBeenCalled();
  });

  it("clears everything only after typing DELETE", async () => {
    api.removeAll.mockResolvedValue({ deleted: 3 });
    const p = setup();
    await userEvent.click(await screen.findByRole("button", { name: /clear all/i }));
    const dialog = screen.getByRole("alertdialog");
    expect(within(dialog).getByText(/delete all 3 documents/i)).toBeInTheDocument();
    const go = within(dialog).getByRole("button", { name: "Delete" });
    expect(go).toBeDisabled();
    await userEvent.type(within(dialog).getByRole("textbox"), "delete");           // wrong case is not enough
    expect(go).toBeDisabled();
    await userEvent.clear(within(dialog).getByRole("textbox"));
    await userEvent.type(within(dialog).getByRole("textbox"), "DELETE");
    expect(go).toBeEnabled();
    await userEvent.click(go);
    await waitFor(() => expect(api.removeAll).toHaveBeenCalled());
    expect(p.onDeleted).toHaveBeenCalledWith(null);
  });

  it("hides Clear all when the system is empty", async () => {
    api.list.mockResolvedValue({ total: 0, items: [] });
    setup({ totalAll: 0 });
    await screen.findByText(/no documents yet/i);
    expect(screen.queryByRole("button", { name: /clear all/i })).not.toBeInTheDocument();
  });
});
