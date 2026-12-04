import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import LastMonth from "./LastMonth.jsx";

const m = (ym, spending_cents, categories) => ({ month: ym, spending_cents, categories });
const OCT = m("2026-10", 300000, { Food: { Groceries: 60000, Restaurants: 90000 }, Bills: { Rent: 100000, Phone: 5000 },
  "Everything else": { Gifts: 45000, Clothes: 1000 } });
const NOV = m("2026-11", 221000, { Food: { Groceries: 61000, Restaurants: 40000 }, Bills: { Rent: 100000, Phone: 5000 },
  "Everything else": { Clothes: 15000 } });

describe("LastMonth", () => {
  it("says how far spending moved and lists the categories that moved it, biggest change first", () => {
    render(<LastMonth month={NOV} before={OCT} />);
    const panel = screen.getByRole("region", { name: "Against October" });
    expect(within(panel).getByText("Spending is $790 lower than in October.")).toBeInTheDocument();
    expect(within(panel).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Restaurants$400, was $900$500 less", "Gifts$0, was $450$450 less", "Clothes$150, was $10$140 more"]);
  });

  it("keeps the list short, with a button for the rest", async () => {
    const many = Object.fromEntries(["A", "B", "C", "D", "E", "F", "G"].map((n, i) => [n, 10000 * (i + 1)]));
    render(<LastMonth month={m("2026-11", 280000, { Food: many })} before={m("2026-10", 0, {})} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(5);
    await userEvent.click(screen.getByRole("button", { name: "2 more" }));
    expect(screen.getAllByRole("listitem")).toHaveLength(7);
  });

  it("says so when nothing moved much", () => {
    render(<LastMonth month={OCT} before={{ ...OCT, month: "2026-09" }} />);
    expect(screen.getByText("Spending is about the same as in September.")).toBeInTheDocument();
    expect(screen.getByText("No category moved by more than $20.")).toBeInTheDocument();
  });

  it("shows nothing without a month before", () => {
    const { container } = render(<LastMonth month={NOV} before={undefined} />);
    expect(container).toBeEmptyDOMElement();
  });
});
