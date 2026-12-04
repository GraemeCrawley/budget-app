"""A housemate's share of a monthly bill counts toward the month it pays for, not the day it arrived."""
import pytest

from connectors.batch import FORMAT_VERSION, StatementBatch, Txn, make_uids
from tests.tracker.test_classify import CHQ, SEED
from tracker.classify import classify
from tracker.months import month_facts
from tracker.rules import seed_rules
from tracker.store import accept_batch, open_db

RENT, SHARE = -200000, 80000


@pytest.fixture
def conn(tmp_path):
    c = open_db(str(tmp_path / "t.db"))
    seed_rules(c, 1, SEED)
    yield c
    c.close()


def put(conn, rows):
    uids = make_uids(CHQ.key, rows)
    txns = tuple(Txn(d, a, s, u) for (d, a, s), u in zip(rows, uids))
    accept_batch(conn, 1, StatementBatch(FORMAT_VERSION, "t", 1, CHQ, "activity", rows[0][0], rows[-1][0], None, None, txns),
                 repr(rows).encode(), "f")


def rent_rows(*shares):
    rows = [(f"2026-{m:02d}-01", RENT, "LANDLORD") for m in range(6, 12)] + list(shares)
    return sorted(rows)


def counted(conn):
    return {c.date: c.month for c in classify(conn, 1) if c.kind == "offset"}


def test_a_share_counts_in_its_own_month_when_that_month_has_none(conn):
    put(conn, rent_rows(("2026-07-02", SHARE, "HOUSEMATE"), ("2026-11-30", SHARE, "HOUSEMATE")))
    assert counted(conn) == {"2026-07-02": "2026-07", "2026-11-30": "2026-11"}


def test_a_share_arriving_in_a_month_that_has_one_counts_toward_the_next(conn):
    put(conn, rent_rows(("2026-09-02", SHARE, "HOUSEMATE"), ("2026-09-29", SHARE, "HOUSEMATE")))
    assert counted(conn) == {"2026-09-02": "2026-09", "2026-09-29": "2026-10"}


def test_a_double_payment_covers_two_months_and_pushes_the_next_share_on(conn):
    put(conn, rent_rows(("2026-07-02", SHARE, "HOUSEMATE"), ("2026-08-25", 2 * SHARE, "HOUSEMATE"),
                        ("2026-09-29", SHARE, "HOUSEMATE"), ("2026-11-30", SHARE, "HOUSEMATE")))
    months = {m.month: m.categories["Bills"]["Rent"] for m in month_facts(conn, 1)}
    assert months == {"2026-06": 200000, "2026-07": 120000, "2026-08": 120000, "2026-09": 120000,
                      "2026-10": 120000, "2026-11": 120000}
    double = next(c for c in classify(conn, 1) if c.date == "2026-08-25")
    assert double.parts == (("2026-08", SHARE), ("2026-09", SHARE))


def test_small_repayments_stay_in_the_month_they_arrive(conn):
    put(conn, rent_rows(("2026-10-05", SHARE, "HOUSEMATE"), ("2026-10-19", 4000, "HOUSEMATE"), ("2026-10-26", 5000, "HOUSEMATE")))
    assert counted(conn) == {"2026-10-05": "2026-10", "2026-10-19": "2026-10", "2026-10-26": "2026-10"}


def test_a_share_is_never_pushed_more_than_two_months_on(conn):
    put(conn, rent_rows(*[(f"2026-09-{d:02d}", SHARE, "HOUSEMATE") for d in (2, 9, 16, 23)]))
    assert sorted(counted(conn).values()) == ["2026-09", "2026-09", "2026-10", "2026-11"]


def test_only_monthly_bills_are_spread_this_way(conn):
    put(conn, sorted([("2026-09-03", -50000, "INVENTED GROCER"), ("2026-10-03", -50000, "INVENTED GROCER"),
                      ("2026-09-10", 20000, "HOUSEMATE"), ("2026-09-20", 20000, "HOUSEMATE")]))
    for c in classify(conn, 1):
        if c.amount_cents > 0:
            conn.execute("INSERT INTO overrides (transaction_id, user_id, kind, category, set_at) VALUES (?, 1, 'offset', 'Groceries', 'x')", (c.id,))
    conn.commit()
    assert counted(conn) == {"2026-09-10": "2026-09", "2026-09-20": "2026-09"}


def test_a_months_list_holds_each_share_where_it_counts_for_the_amount_that_counts(conn, make_client, token, tmp_path, monkeypatch):
    from tests.tracker.conftest import OWNER_EMAIL
    conn.close()
    client = make_client()
    client.headers["Cf-Access-Jwt-Assertion"] = token(OWNER_EMAIL)
    c = open_db(str(tmp_path / "tracker.db"))
    seed_rules(c, 1, SEED)
    put(c, rent_rows(("2026-08-25", 2 * SHARE, "HOUSEMATE"), ("2026-09-29", SHARE, "HOUSEMATE")))
    c.close()

    def shares(month):
        rows = client.get("/api/v1/transactions", params={"month": month}).json()["transactions"]
        return [(t["date"], t["amount_cents"], t.get("whole_cents"), t["counts_in"]) for t in rows if t["kind"] == "offset"]
    assert shares("2026-08") == [("2026-08-25", SHARE, 2 * SHARE, ["2026-08", "2026-09"])]
    assert shares("2026-09") == [("2026-08-25", SHARE, 2 * SHARE, ["2026-08", "2026-09"])]
    assert shares("2026-10") == [("2026-09-29", SHARE, None, ["2026-10"])]
    october = client.get("/api/v1/months/2026-10").json()
    assert next(r["cents"] for r in october["categories"] if r["category"] == "Rent") == 120000
