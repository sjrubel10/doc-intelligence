import React from "react";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderApp } from "../test/render.jsx";
import ExtractionForm from "./ExtractionForm.jsx";
import { api } from "../api.js";

vi.mock("../api.js", () => ({ api: { correct: vi.fn().mockResolvedValue({}) } }));

const data = { invoice_number: "INV-1", invoice_date: "2024-03-15", supplier_name: "ACME", customer_name: "Globex", subtotal: 10, tax: 1, total: 11, currency: "USD", line_items: [{ description: "Pen", quantity: 1, unit_price: 10, amount: 10 }] };
const setup = (props = {}) => renderApp(<ExtractionForm docId="d1" data={data} uncertain={new Set()} errorFields={new Set()} onSaved={vi.fn()} {...props} />);

beforeEach(() => api.correct.mockClear());

it("keeps Save disabled until something changes", () => {
  setup();
  expect(screen.getByRole("button", { name: /save correction/i })).toBeDisabled();
});

it("sends only the changed fields, numbers as numbers", async () => {
  const onSaved = vi.fn();
  setup({ onSaved });
  const total = screen.getByDisplayValue("11");
  await userEvent.clear(total);
  await userEvent.type(total, "12.5");
  await userEvent.click(screen.getByRole("button", { name: /save correction/i }));
  await waitFor(() => expect(api.correct).toHaveBeenCalledWith("d1", { total: 12.5 }));
  expect(onSaved).toHaveBeenCalled();
});

it("edits, adds and removes line items", async () => {
  setup();
  await userEvent.click(screen.getByRole("button", { name: /add line/i }));
  await userEvent.type(screen.getByLabelText("Description (line 2)"), "Ink");
  await userEvent.type(screen.getByLabelText("Amount (line 2)"), "4");
  await userEvent.click(screen.getByRole("button", { name: "Remove line 1" }));
  await userEvent.click(screen.getByRole("button", { name: /save correction/i }));
  await waitFor(() => expect(api.correct).toHaveBeenCalledWith("d1", { line_items: [{ description: "Ink", quantity: null, unit_price: null, amount: 4 }] }));
});

it("refuses a non-numeric amount and shows why", async () => {
  setup();
  const tax = screen.getByLabelText(/^Tax/);
  await userEvent.clear(tax);
  await userEvent.type(tax, "abc");
  await userEvent.click(screen.getByRole("button", { name: /save correction/i }));
  expect(await screen.findByText(/must be a number/i)).toBeInTheDocument();
  expect(api.correct).not.toHaveBeenCalled();
});

it("marks uncertain fields for verification", () => {
  setup({ uncertain: new Set(["supplier_name"]) });
  expect(screen.getByText(/please verify/i)).toBeInTheDocument();
});
