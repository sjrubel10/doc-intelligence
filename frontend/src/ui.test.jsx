import { money } from "./ui.jsx";
import { toForm, toPayload } from "./components/LineItemsEditor.jsx";

describe("money", () => {
  it("formats with two decimals and an optional currency", () => {
    expect(money(1234.5, "USD")).toMatch(/1,?234\.50 USD/);
    expect(money(null)).toBe("—");
  });
});

describe("line item payload", () => {
  it("converts strings to numbers and nulls", () => {
    const r = toPayload([{ description: " Pen ", quantity: "2", unit_price: "1.5", amount: "" }]);
    expect(r.items).toEqual([{ description: "Pen", quantity: 2, unit_price: 1.5, amount: null }]);
  });
  it("drops fully blank rows", () => {
    expect(toPayload([{ description: "", quantity: "", unit_price: "", amount: "" }]).items).toEqual([]);
  });
  it("reports a non-numeric cell instead of sending NaN", () => {
    expect(toPayload([{ description: "x", quantity: "abc", unit_price: "", amount: "" }]).error).toMatch(/Line 1.*quantity/);
  });
  it("round-trips API data into form strings", () => {
    expect(toForm([{ description: null, quantity: 3, unit_price: null, amount: 9 }])).toEqual([{ description: "", quantity: 3, unit_price: "", amount: 9 }]);
  });
});
