"""Give every live transaction a kind, a category and a plain reason. Derived on read; stores nothing."""
import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from statistics import median, median_low

from tracker.matching import rule_matches
from tracker.merchant import merchant_key
from tracker.rules import Rule, load_rules

PAIR_WINDOW_DAYS = 5
SPENDING_LIKE = ("spending", "bucket", "offset")
SHARED_BLOCK = "Bills"   # someone's share of a bill is spread by month only for monthly bills
SHARE_FLOOR = 0.25       # money in this large against the usual monthly bill is a share of it, not a small repayment
SHARE_REACH = 2          # a share counts at most this many months after the one it arrived in


@dataclass
class Classified:
    id: int
    account_key: str
    account_kind: str
    date: str
    amount_cents: int
    description: str
    provisional: bool
    kind: str
    category: str
    one_off: bool
    why: str
    guessed: bool  # true when no rule, override or card-payment pairing decided the row: the fallback did
    merchant_key: str = ""
    account_name: str = ""
    # Where the amount counts when that is not simply the month it arrived in: ((month, cents), ...).
    # Only someone's share of a monthly bill is ever moved or split (see _spread_shares).
    parts: tuple = ()

    @property
    def month(self) -> str:
        """The month this row counts in (the first, for a payment covering more than one)."""
        return self.parts[0][0] if self.parts else self.date[:7]

    def counted(self) -> tuple:
        """((month, cents), ...): every month this row counts in and how much of it."""
        return self.parts or ((self.date[:7], self.amount_cents),)


def _overridden(row) -> bool:
    return row["o_kind"] is not None or row["o_category"] is not None or row["o_one_off"] is not None


def _pair_card_payments(rows: list, results: list, candidates: set) -> None:
    """Mark chequing money-out rows that paid a card payment.

    A card payment is a card money-in row whose final kind (after any override) is transfer.
    Each takes the nearest-dated unclaimed candidate of the same amount within PAIR_WINDOW_DAYS;
    rows are in date order, so the earlier one wins a tie.
    """
    available = sorted(candidates)
    for p, row in enumerate(rows):
        if row["account_kind"] != "card" or row["amount_cents"] <= 0:
            continue
        kind = row["o_kind"] if row["o_kind"] is not None else (results[p] or {}).get("kind")
        if kind != "transfer":
            continue
        day = date.fromisoformat(row["date"])
        best = None
        for i in available:
            if rows[i]["amount_cents"] != -row["amount_cents"]:
                continue
            gap = abs((date.fromisoformat(rows[i]["date"]) - day).days)
            if gap <= PAIR_WINDOW_DAYS and (best is None or gap < best[0]):
                best = (gap, i)
        if best:
            available.remove(best[1])
            results[best[1]] = dict(kind="transfer", category="", one_off=False, why="paid the card",
                                    guessed=False)


def _next_month(ym: str) -> str:
    year, month = int(ym[:4]), int(ym[5:])
    return f"{year + 1}-01" if month == 12 else f"{year}-{month + 1:02d}"


def _spread_shares(out: list) -> None:
    """Count someone's share of a monthly bill toward the month it pays for.

    A share is money in, filed against a bill's category, that is large against the usual monthly bill.
    Shares rarely arrive one a month: one lands days before the month it is for, another pays two
    months at once. In date order, each share takes the month it arrived in if that month has none
    yet, otherwise the next month without one, up to SHARE_REACH months on; a payment of about two
    shares takes two months. Small repayments stay where they arrived.
    """
    from tracker.blocks import CATEGORY_BLOCK  # blocks imports this module

    by_category: dict[str, list] = {}
    for c in out:
        if c.kind in ("spending", "offset") and CATEGORY_BLOCK.get(c.category) == SHARED_BLOCK:
            by_category.setdefault(c.category, []).append(c)
    for rows in by_category.values():
        billed: dict[str, int] = {}
        for c in rows:
            if c.kind == "spending" and c.amount_cents < 0:
                billed[c.date[:7]] = billed.get(c.date[:7], 0) - c.amount_cents
        if not billed:
            continue
        usual = median(billed.values())
        shares = [c for c in rows if c.kind == "offset" and c.amount_cents >= SHARE_FLOOR * usual]
        if not shares:
            continue
        unit = median_low(c.amount_cents for c in shares)
        covered: set[str] = set()
        for c in shares:  # rows are in date order
            units = max(1, round(c.amount_cents / unit))
            months, month = [], c.date[:7]
            for _ in range(SHARE_REACH + 1):
                if len(months) < units and month not in covered:
                    months.append(month)
                month = _next_month(month)
            covered.update(months)
            if not months or months == [c.date[:7]]:
                continue  # nowhere free within reach, or simply its own month
            each = c.amount_cents // len(months)
            c.parts = tuple((m, each + (c.amount_cents - each * len(months) if i == 0 else 0))
                            for i, m in enumerate(months))


def classify(conn: sqlite3.Connection, user_id: int) -> list[Classified]:
    compiled = [(r, re.compile(r.pattern, re.IGNORECASE)) for r in load_rules(conn, user_id)]
    rows = conn.execute(
        "SELECT t.id, a.key AS account_key, a.kind AS account_kind, a.name AS account_name, t.date, t.amount_cents, t.description,"
        " t.provisional, o.kind AS o_kind, o.category AS o_category, o.one_off AS o_one_off"
        " FROM transactions t JOIN accounts a ON a.id = t.account_id"
        " LEFT JOIN overrides o ON o.transaction_id = t.id"
        " WHERE t.user_id = ? AND t.superseded_by IS NULL ORDER BY t.date, t.id", (user_id,)).fetchall()

    keys = [merchant_key(row["description"]) for row in rows]
    results = [next(({"kind": r.kind, "category": r.category, "one_off": bool(r.one_off),
                      "why": f"rule: {r.label}", "guessed": False}
                     for r, p in compiled if rule_matches(r, p, row, key)), None)
               for row, key in zip(rows, keys)]
    candidates = {i for i, row in enumerate(rows) if results[i] is None and not _overridden(row)
                  and row["account_kind"] == "chequing" and row["amount_cents"] < 0}
    _pair_card_payments(rows, results, candidates)

    out = []
    for row, result, key in zip(rows, results, keys):
        if result is None:
            if row["amount_cents"] > 0 and row["account_kind"] == "chequing":
                result = dict(kind="income", category="", one_off=False, why="no rule matched", guessed=True)
            elif row["amount_cents"] > 0 and row["account_kind"] == "savings":
                # money arriving in a savings account was moved there; it is not a refund of spending
                result = dict(kind="transfer", category="", one_off=False, why="moved into savings", guessed=True)
            else:
                result = dict(kind="spending", category="Uncategorised", one_off=False, why="no rule matched",
                              guessed=True)
        if _overridden(row):
            if row["o_kind"] is not None:
                result["kind"] = row["o_kind"]
            if row["o_category"] is not None:
                result["category"] = row["o_category"]
            if row["o_one_off"] is not None:
                result["one_off"] = bool(row["o_one_off"])
            result["why"] = "you set this"
            result["guessed"] = False
        if result["kind"] in SPENDING_LIKE and result["category"] == "":
            result["category"] = "Uncategorised"  # spending is never shown without a category
        out.append(Classified(row["id"], row["account_key"], row["account_kind"], row["date"],
                              row["amount_cents"], row["description"], bool(row["provisional"]), merchant_key=key, account_name=row["account_name"], **result))
    _spread_shares(out)
    return out
