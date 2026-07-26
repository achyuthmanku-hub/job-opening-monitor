"""SQLite cache for fetched job descriptions.

JD fetches dominate run time after the cheap filters. Caching by canonical URL
means a posting seen yesterday is not re-downloaded when experience/location
enrichment runs again.
"""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

# Descriptions drift; refresh after a week so year requirements stay current.
DEFAULT_TTL_SECONDS = 7 * 24 * 3600


class JobDescriptionCache:
    def __init__(self, db_path: Path, *, ttl_seconds: int = DEFAULT_TTL_SECONDS):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS jd_cache (
                url TEXT PRIMARY KEY,
                body TEXT NOT NULL,
                fetched_at REAL NOT NULL
            )
            """
        )
        self.conn.commit()

    def get(self, url: str) -> Optional[str]:
        if not url:
            return None
        with self._lock:
            row = self.conn.execute(
                "SELECT body, fetched_at FROM jd_cache WHERE url = ?", (url,)
            ).fetchone()
        if row is None:
            return None
        body, fetched_at = row
        if time.time() - float(fetched_at) > self.ttl_seconds:
            return None
        return body

    def put(self, url: str, body: str) -> None:
        if not url or not body:
            return
        with self._lock:
            self.conn.execute(
                """
                INSERT INTO jd_cache (url, body, fetched_at) VALUES (?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    body = excluded.body,
                    fetched_at = excluded.fetched_at
                """,
                (url, body, time.time()),
            )
            self.conn.commit()

    def close(self) -> None:
        with self._lock:
            self.conn.close()
