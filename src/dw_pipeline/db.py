from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from dw_pipeline.config import Settings


def get_sqlite_connection(settings: Settings) -> sqlite3.Connection:
    """إنشاء اتصال SQLite آمن مع تفعيل المفاتيح الأجنبية ومهلة القفل."""
    if settings.db_engine != "sqlite":
        raise ValueError(f"Unsupported DB_ENGINE for local prototype: {settings.db_engine}")

    settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(settings.sqlite_path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


@contextmanager
def db_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """إدارة معاملة ACID: COMMIT عند النجاح وROLLBACK عند أي خطأ."""
    try:
        conn.execute("BEGIN IMMEDIATE;")
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        conn.execute("ROLLBACK;")
        raise