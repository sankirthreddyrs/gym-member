"""SQLite database configuration, connection management, and schema setup."""

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH: Path = PROJECT_ROOT / "gym.db"

CREATE_MEMBERS_TABLE_SQL: str = """
CREATE TABLE IF NOT EXISTS members (
    member_id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_name TEXT NOT NULL CHECK(length(trim(member_name)) > 0),
    plan_type TEXT NOT NULL CHECK(plan_type IN ('Monthly', 'Quarterly', 'Half-Yearly', 'Annual')),
    join_date TEXT NOT NULL,
    membership_status TEXT NOT NULL CHECK(membership_status IN ('Active', 'Expired', 'Frozen'))
);
"""


def get_db_path() -> Path:
    """Return the configured SQLite database path.

    Reads the ``DB_PATH`` environment variable on each call so tests can
    override the database location dynamically. Defaults to ``gym.db`` in
    the project root.
    """
    env_path = os.getenv("DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


@contextmanager
def get_db_connection() -> Iterator[sqlite3.Connection]:
    """Provide a SQLite connection configured with ``sqlite3.Row``.

    Commits the transaction when the context exits cleanly, rolls back on
    any exception, and always closes the connection.
    """
    db_path = get_db_path()
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize the database schema by creating the ``members`` table if missing."""
    with get_db_connection() as conn:
        conn.execute(CREATE_MEMBERS_TABLE_SQL)
