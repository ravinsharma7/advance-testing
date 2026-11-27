"""Concrete SQLite adapter. No test mode, superclass, or model dependency.

One transaction journals the operation ID and updates the key. An identical
retry returns APPLIED without applying the mutation again. Reusing an ID with
a different payload returns CONFLICT. This example does not prove filesystem
or power-loss durability.
"""

from contextlib import closing
from pathlib import Path
import sqlite3

from .core import Outcome, Write


class SQLiteStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        with closing(sqlite3.connect(self.path)) as connection:
            with connection:
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS operations "
                    "(operation_id TEXT PRIMARY KEY, key TEXT NOT NULL, value BLOB NOT NULL)"
                )
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS items "
                    "(key TEXT PRIMARY KEY, value BLOB NOT NULL)"
                )

    def apply(self, write: Write) -> Outcome:
        # Open the connection in the executing thread; do not share a connection
        # between the event-loop owner and a worker thread.
        try:
            with closing(sqlite3.connect(self.path, timeout=1.0)) as connection:
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    existing = connection.execute(
                        "SELECT key, value FROM operations WHERE operation_id = ?",
                        (write.operation_id,),
                    ).fetchone()
                    if existing is not None:
                        return (
                            Outcome.APPLIED
                            if existing == (write.key, write.value)
                            else Outcome.CONFLICT
                        )
                    connection.execute(
                        "INSERT INTO operations VALUES (?, ?, ?)",
                        (write.operation_id, write.key, write.value),
                    )
                    connection.execute(
                        "INSERT INTO items VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (write.key, write.value),
                    )
            return Outcome.APPLIED
        except sqlite3.Error:
            # Conservatively report uncertainty. This is not an automatic retry
            # or a claim that a failed observation proves the absence of a write.
            return Outcome.UNKNOWN

    def operation(self, operation_id: str) -> tuple[str, bytes] | None:
        with closing(sqlite3.connect(self.path)) as connection:
            return connection.execute(
                "SELECT key, value FROM operations WHERE operation_id = ?",
                (operation_id,),
            ).fetchone()

    def get(self, key: str) -> bytes | None:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute("SELECT value FROM items WHERE key = ?", (key,)).fetchone()
            return None if row is None else row[0]
