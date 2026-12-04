"""The files that were added: listing them, and taking the newest one of an account back out."""
import pytest

from tests.tracker.test_store import batch, conn, count  # noqa: F401  (conn is a fixture)
from tests.tracker.test_store_confirm import live
from tracker import files
from tracker.corrections import set_override
from tracker.store import accept_batch


def test_files_are_listed_newest_first_with_what_each_holds(conn):
    accept_batch(conn, 1, batch([("2026-01-05", -450, "SHOP"), ("2026-01-09", -100, "CAFE")]), b"one", "jan.csv")
    accept_batch(conn, 1, batch([("2026-02-03", -700, "SHOP")], start="2026-02-01", end="2026-02-28", opening=-550),
                 b"two", "feb.csv")
    newest, older = files.list_files(conn, 1)
    assert (newest["name"], newest["period_start"], newest["period_end"], newest["charges"]) == \
        ("feb.csv", "2026-02-01", "2026-02-28", 1)
    assert newest["kind"] == "statement" and newest["account_name"] and newest["received_at"]
    assert (older["name"], older["charges"]) == ("jan.csv", 2)
    assert (newest["removable"], older["removable"]) == (True, False)  # only an account's newest file


def test_removing_a_file_takes_its_charges_and_what_was_set_on_them(conn):
    accept_batch(conn, 1, batch([("2026-01-05", -450, "SHOP")]), b"one", "jan.csv")
    accept_batch(conn, 1, batch([("2026-02-03", -700, "SHOP")], start="2026-02-01", end="2026-02-28", opening=-450),
                 b"two", "feb.csv")
    feb = files.list_files(conn, 1)[0]
    charge = conn.execute("SELECT id FROM transactions WHERE date = '2026-02-03'").fetchone()[0]
    set_override(conn, 1, charge, category="Gifts")
    assert files.remove_file(conn, 1, feb["id"]) == 1
    assert [f["name"] for f in files.list_files(conn, 1)] == ["jan.csv"]
    assert live(conn) == [("2026-01-05", -450, 0)]
    assert count(conn, "overrides") == 0
    assert files.list_files(conn, 1)[0]["removable"] is True


def test_removing_a_statement_brings_back_the_earlier_charges_it_replaced(conn):
    accept_batch(conn, 1, batch([("2026-01-05", -450, "shop web")], kind="activity", start="2026-01-05", end="2026-01-05"),
                 b"act", "a.csv")
    accept_batch(conn, 1, batch([("2026-01-06", -450, "SHOP 123")]), b"st", "s.txt")
    assert live(conn) == [("2026-01-06", -450, 0)]
    files.remove_file(conn, 1, files.list_files(conn, 1)[0]["id"])
    assert live(conn) == [("2026-01-05", -450, 1)]
    assert conn.execute("SELECT COUNT(*) FROM transactions WHERE matched_id IS NOT NULL").fetchone()[0] == 0


def test_only_the_newest_file_of_an_account_can_be_removed(conn):
    accept_batch(conn, 1, batch([("2026-01-05", -450, "SHOP")]), b"one", "jan.csv")
    accept_batch(conn, 1, batch([("2026-02-03", -700, "SHOP")], start="2026-02-01", end="2026-02-28", opening=-450),
                 b"two", "feb.csv")
    older = files.list_files(conn, 1)[1]
    with pytest.raises(files.NotNewest):
        files.remove_file(conn, 1, older["id"])
    with pytest.raises(LookupError):
        files.remove_file(conn, 1, 9999)
    with pytest.raises(LookupError):
        files.remove_file(conn, 2, older["id"])  # someone else's file
    assert count(conn, "batches") == 2
