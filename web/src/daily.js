// A month's spending as it built up day by day, split by group. Works from the month's charges as
// the server lists them: a charge counts when it has a group, and money out is a negative amount.
import { BLOCK_ORDER } from "./blockColours.js";

const pad = (n) => String(n).padStart(2, "0");

export function daysIn(ym) {
  return new Date(Date.UTC(+ym.slice(0, 4), +ym.slice(5, 7), 0)).getUTCDate();
}

// One row per day: {day, date, total, <group>: cents so far}. `through` (a date) ends the rows
// early for a month still under way. A refund lowers its group's running figure, never below zero.
// A share of a bill can count in a month other than the one it arrived in (`counts_in`); there it
// is shown on the 1st, which is when that month's bill falls due.
const countsIn = (t, ym) => (t.counts_in ? t.counts_in.includes(ym) : t.date.slice(0, 7) === ym);
const when = (t, ym) => (t.date.slice(0, 7) === ym ? t.date : `${ym}-01`);

export function dailyByGroup(transactions, ym, through = null) {
  const spent = transactions.filter((t) => t.block && countsIn(t, ym));
  const seen = new Set(spent.map((t) => t.block));
  const groups = [...BLOCK_ORDER.filter((g) => seen.has(g)), ...[...seen].filter((g) => !BLOCK_ORDER.includes(g)).sort()];
  const last = through && through.slice(0, 7) === ym ? +through.slice(8, 10) : daysIn(ym);
  const running = Object.fromEntries(groups.map((g) => [g, 0]));
  const days = [];
  for (let day = 1; day <= last; day += 1) {
    const date = `${ym}-${pad(day)}`;
    for (const t of spent) if (when(t, ym) === date) running[t.block] -= t.amount_cents;
    const row = { day, date, total: 0 };
    for (const g of groups) {
      row[g] = Math.max(0, running[g]);
      row.total += row[g];
    }
    days.push(row);
  }
  return { groups, days };
}
