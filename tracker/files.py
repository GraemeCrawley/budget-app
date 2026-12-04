"""The files that were added to the ledger: a list of them, and taking the newest one of an account back out.

Only an account's newest file can be removed, because nothing added later can depend on it. Removing it
deletes its charges and anything set on them, and brings back the earlier charges it had replaced.
"""
import sqlite3

from tracker.store import write_tx


class NotNewest(Exception):
    """A newer file of the same account is held; that one has to go first."""


def _newest(conn: sqlite3.Connection, user_id: int) -> set[int]:
    return {r[0] for r in conn.execute("SELECT MAX(id) FROM batches WHERE user_id = ? GROUP BY account_id", (user_id,))}


def list_files(conn: sqlite3.Connection, user_id: int) -> list[dict]:
    """Every file held, newest first. `charges` counts the file's rows that are still in use."""
    newest = _newest(conn, user_id)
    rows = conn.execute(
        "SELECT b.id, a.key AS account, a.name AS account_name, b.kind, b.period_start, b.period_end,"
        " b.source_name AS name, b.received_at,"
        " (SELECT COUNT(*) FROM transactions t WHERE t.batch_id = b.id AND t.superseded_by IS NULL) AS charges"
        " FROM batches b JOIN accounts a ON a.id = b.account_id AND a.user_id = b.user_id"
        " WHERE b.user_id = ? ORDER BY b.id DESC", (user_id,)).fetchall()
    return [{**dict(r), "removable": r["id"] in newest} for r in rows]


def remove_file(conn: sqlite3.Connection, user_id: int, batch_id: int) -> int:
    """Take a file back out; returns how many of its charges were in use."""
    with write_tx(conn):
        if conn.execute("SELECT 1 FROM batches WHERE user_id = ? AND id = ?", (user_id, batch_id)).fetchone() is None:
            raise LookupError("no such file")
        if batch_id not in _newest(conn, user_id):
            raise NotNewest()
        mine = "SELECT id FROM transactions WHERE user_id = ? AND batch_id = ?"
        used = conn.execute(f"SELECT COUNT(*) FROM ({mine} AND superseded_by IS NULL)", (user_id, batch_id)).fetchone()[0]
        # earlier charges this file had replaced come back as they were
        conn.execute("UPDATE transactions SET superseded_by = NULL WHERE user_id = ? AND superseded_by = ?"
                     " AND batch_id != ?", (user_id, batch_id, batch_id))
        conn.execute(f"UPDATE transactions SET matched_id = NULL WHERE user_id = ? AND matched_id IN ({mine})",
                     (user_id, user_id, batch_id))
        conn.execute(f"DELETE FROM overrides WHERE user_id = ? AND transaction_id IN ({mine})", (user_id, user_id, batch_id))
        conn.execute("DELETE FROM transactions WHERE user_id = ? AND batch_id = ?", (user_id, batch_id))
        conn.execute("DELETE FROM batches WHERE user_id = ? AND id = ?", (user_id, batch_id))
    return used
