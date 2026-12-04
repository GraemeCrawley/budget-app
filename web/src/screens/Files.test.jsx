import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { get, send } from "../api.js";
import Files from "./Files.jsx";

vi.mock("../api.js", () => ({ get: vi.fn(), send: vi.fn() }));

const file = (id, extra) => ({ id, account: "card", account_name: "Card", kind: "statement", period_start: "2026-01-01",
  period_end: "2026-01-31", name: "jan.csv", received_at: "2026-02-02T09:00:00-05:00", charges: 12, removable: false, ...extra });
const FILES = [file(3, { kind: "activity", period_start: "2026-02-01", period_end: "2026-02-14", name: "feb.csv", charges: 1, removable: true }),
  file(2), file(1, { account: "chq", account_name: "Chequing", removable: true })];

beforeEach(() => {
  get.mockReset();
  send.mockReset();
  get.mockResolvedValue({ files: FILES });
});

describe("Files", () => {
  it("lists every file with its account, what it covers, how much it holds and when it was added", async () => {
    render(<Files />);
    const rows = await screen.findAllByRole("listitem");
    expect(get).toHaveBeenCalledWith("files");
    expect(rows.map((li) => li.textContent.replace(/Remove$/, ""))).toEqual([
      "CardRecent activity, Feb 1 to Feb 141 charge · added Feb 2 · feb.csv",
      "CardStatement, Jan 1 to Jan 3112 charges · added Feb 2 · jan.csv",
      "ChequingStatement, Jan 1 to Jan 3112 charges · added Feb 2 · jan.csv"]);
    expect(screen.getByRole("link", { name: "‹ Settings" })).toHaveAttribute("href", "#/settings");
  });

  it("offers Remove only on an account's newest file", async () => {
    render(<Files />);
    const rows = await screen.findAllByRole("listitem");
    expect(rows.map((li) => within(li).queryByRole("button", { name: /^Remove/ }) !== null)).toEqual([true, false, true]);
  });

  it("asks before removing, then removes and shows what is left", async () => {
    send.mockResolvedValue({ removed: 1, files: FILES.slice(1) });
    render(<Files />);
    await userEvent.click(await screen.findByRole("button", { name: "Remove feb.csv from Card" }));
    expect(send).not.toHaveBeenCalled();
    expect(screen.getByText("Remove this file and its 1 charge? Categories you set on them go too. You can add the file again.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Yes, remove it" }));
    expect(send).toHaveBeenCalledWith("DELETE", "files/3");
    expect(await screen.findByRole("status")).toHaveTextContent("Removed feb.csv and its 1 charge.");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });

  it("keeps the file when the answer is no, and says so when removing fails", async () => {
    send.mockRejectedValue(Object.assign(new Error("x"), { detail: "the ledger is busy; try again in a moment" }));
    render(<Files />);
    await userEvent.click(await screen.findByRole("button", { name: "Remove feb.csv from Card" }));
    await userEvent.click(screen.getByRole("button", { name: "Keep it" }));
    expect(screen.queryByRole("button", { name: "Yes, remove it" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Remove feb.csv from Card" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, remove it" }));
    expect(await screen.findByRole("status")).toHaveTextContent("the ledger is busy");
    expect(screen.getAllByRole("listitem")).toHaveLength(3);
  });

  it("says so when nothing has been added", async () => {
    get.mockResolvedValue({ files: [] });
    render(<Files />);
    expect(await screen.findByText("No files yet.")).toBeInTheDocument();
  });
});
