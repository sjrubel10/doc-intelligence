import React from "react";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { renderApp } from "../test/render.jsx";
import FileCompare from "./FileCompare.jsx";
import { api } from "../api.js";

vi.mock("../api.js", () => ({ api: { files: vi.fn(), crossVerifyFiles: vi.fn() } }));

it("compares two files and shows differences and missing invoices", async () => {
  api.files.mockResolvedValue({ items: [{ id: "a", filename: "bundle.pdf", invoices: 3 }, { id: "b", filename: "register.xlsx", invoices: 3 }] });
  api.crossVerifyFiles.mockResolvedValue({
    consistent: false, matched: 1, unnumbered: { left: 0, right: 0 }, repeated: { left: [], right: [] },
    different: [{ invoice_number: "XV-2", fields: [{ field: "total", left: 137.5, right: 140 }] }],
    only_left: [{ invoice_number: "XV-3", document_id: "d3", total: 1 }], only_right: [],
  });
  renderApp(<FileCompare />);
  await screen.findAllByRole("option", { name: /bundle\.pdf \(3 invoices\)/ });
  const button = screen.getByRole("button", { name: "Compare files" });
  expect(button).toBeDisabled();
  await userEvent.selectOptions(screen.getByLabelText("First file"), "a");
  await userEvent.selectOptions(screen.getByLabelText("Second file"), "b");
  await userEvent.click(button);
  expect(api.crossVerifyFiles).toHaveBeenCalledWith("a", "b");
  expect(await screen.findByText("XV-2")).toBeInTheDocument();
  expect(screen.getByText(/Only in the first file \(1\)/)).toBeInTheDocument();
});
