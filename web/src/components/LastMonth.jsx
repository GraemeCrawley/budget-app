// One month's spending against the month before: how far the total moved, then the categories
// that moved it, biggest change first. Changes under $20 are left out as noise.
import { useState } from "react";
import { dollars, monthOnly } from "../money.js";
import { spentByCategory } from "../plan.js";

const SAME = 2000;
const FIRST = 5;

export function changes(month, before) {
  const now = spentByCategory(month);
  const was = spentByCategory(before);
  return [...new Set([...Object.keys(now), ...Object.keys(was)])]
    .map((name) => ({ name, cents: now[name] ?? 0, was: was[name] ?? 0, by: (now[name] ?? 0) - (was[name] ?? 0) }))
    .filter((c) => Math.abs(c.by) >= SAME)
    .sort((a, b) => Math.abs(b.by) - Math.abs(a.by) || a.name.localeCompare(b.name));
}

export default function LastMonth({ month, before }) {
  const [all, setAll] = useState(false);
  if (!before) return null;
  const name = monthOnly(before.month);
  const moved = changes(month, before);
  const total = month.spending_cents - before.spending_cents;
  const shown = all ? moved : moved.slice(0, FIRST);
  return (
    <section className="panel" role="region" aria-label={`Against ${name}`}>
      <h2>Against {name}</h2>
      <p className="lead">
        {Math.abs(total) < SAME ? `Spending is about the same as in ${name}.`
          : `Spending is ${dollars(Math.abs(total))} ${total < 0 ? "lower" : "higher"} than in ${name}.`}
      </p>
      {moved.length === 0 ? <p className="small muted">No category moved by more than $20.</p> : (
        <ul className="plain budgets">
          {shown.map((c) => (
            <li key={c.name} className="row">
              <span className="stack">
                {c.name}
                <span className="small muted num">{`${dollars(c.cents)}, was ${dollars(c.was)}`}</span>
              </span>
              <span className={`num nowrap ${c.by > 0 ? "bad" : "good"}`}>{`${dollars(Math.abs(c.by))} ${c.by > 0 ? "more" : "less"}`}</span>
            </li>
          ))}
        </ul>
      )}
      {moved.length > FIRST && (
        <button type="button" className="btn ghost" onClick={() => setAll(!all)}>{all ? "Fewer" : `${moved.length - FIRST} more`}</button>
      )}
    </section>
  );
}
