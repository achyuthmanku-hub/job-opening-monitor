import sqlite3
from pathlib import Path

from .models import JobPosting


class JobStore:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seen_jobs (
                job_id TEXT PRIMARY KEY,
                company TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                source TEXT NOT NULL,
                first_seen TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        self._ensure_content_key_column()
        self.conn.commit()

    def _ensure_content_key_column(self) -> None:
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(seen_jobs)").fetchall()}
        if "content_key" not in columns:
            self.conn.execute("ALTER TABLE seen_jobs ADD COLUMN content_key TEXT")
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS ix_seen_jobs_content_key ON seen_jobs (content_key)"
        )

    def is_new(self, job: JobPosting) -> bool:
        by_url = self.conn.execute("SELECT 1 FROM seen_jobs WHERE job_id = ?", (job.id,)).fetchone()
        if by_url is not None:
            return False
        # Same company + title + location already emailed via another ATS.
        by_content = self.conn.execute(
            "SELECT 1 FROM seen_jobs WHERE content_key = ? AND content_key != ''",
            (job.content_key,),
        ).fetchone()
        return by_content is None

    def mark_seen(self, job: JobPosting) -> None:
        self.conn.execute(
            """
            INSERT OR IGNORE INTO seen_jobs (job_id, company, title, url, source, content_key)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (job.id, job.company, job.title, job.url, job.source, job.content_key),
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
