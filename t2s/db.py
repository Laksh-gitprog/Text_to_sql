"""Read-only query execution against the sample database."""

import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "chinook.db"
MAX_ROWS = 1000
TIMEOUT_S = 10


class QueryError(Exception):
    pass


def run_query(sql: str, db_path=DB_PATH) -> tuple[list[str], list[tuple]]:
    """Run one SELECT in a read-only connection. Returns (columns, rows)."""
    # mode=ro makes SQLite itself refuse writes, whatever the SQL says.
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    deadline = time.monotonic() + TIMEOUT_S
    conn.set_progress_handler(lambda: time.monotonic() > deadline, 10_000)
    try:
        cur = conn.execute(sql)
        if cur.description is None:
            raise QueryError("Query returned no result set; only SELECT queries are allowed.")
        columns = [d[0] for d in cur.description]
        return columns, cur.fetchmany(MAX_ROWS)
    except sqlite3.Error as e:
        raise QueryError(str(e)) from e
    finally:
        conn.close()
