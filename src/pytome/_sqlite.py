"""SQLite transactions that also close owned connections deterministically."""
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def database_connection(path: str | Path, existing: sqlite3.Connection | None = None):
    if existing is not None:
        # The caller owns both the transaction and the lifetime of this connection.
        yield existing
    else:
        with closing(sqlite3.connect(path)) as connection, connection:
            yield connection
