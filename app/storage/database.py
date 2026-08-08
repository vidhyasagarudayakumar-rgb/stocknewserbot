"""SQLite-backed history of generated reports and scheduler runs.

Kept intentionally simple (stdlib sqlite3, no ORM) since the volume is one
row per day. Schema is designed to make future questions easy to answer,
e.g. "what stocks did the system flag last Monday?" or "which stocks
appeared repeatedly in the last 30 days?".
"""
from __future__ import annotations

import json
import logging
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, List, Optional

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_date TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    stocks_selected TEXT NOT NULL,   -- JSON list of tickers
    headlines TEXT NOT NULL,         -- JSON list of headline strings
    sources TEXT NOT NULL,           -- JSON list of source URLs
    watch_scores TEXT NOT NULL,      -- JSON {ticker: score}
    report_text TEXT NOT NULL,
    delivery_status TEXT NOT NULL DEFAULT 'pending',  -- pending|sent|failed|test
    delivery_provider TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_reports_date ON reports(report_date);

CREATE TABLE IF NOT EXISTS scheduler_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_date TEXT NOT NULL,
    status TEXT NOT NULL,   -- success|failed
    attempts INTEGER NOT NULL DEFAULT 1,
    message TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_scheduler_runs_date ON scheduler_runs(run_date);
"""


class Database:
    def __init__(self, db_path: str):
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def save_report(
        self,
        report_date: str,
        generated_at: datetime,
        stocks_selected: List[str],
        headlines: List[str],
        sources: List[str],
        watch_scores: dict,
        report_text: str,
        delivery_status: str = "pending",
        delivery_provider: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO reports (
                    report_date, generated_at, stocks_selected, headlines,
                    sources, watch_scores, report_text, delivery_status,
                    delivery_provider, error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_date,
                    generated_at.isoformat(),
                    json.dumps(stocks_selected),
                    json.dumps(headlines),
                    json.dumps(sources),
                    json.dumps(watch_scores),
                    report_text,
                    delivery_status,
                    delivery_provider,
                    error_message,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            return cur.lastrowid

    def update_delivery_status(self, report_id: int, status: str, error_message: Optional[str] = None) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE reports SET delivery_status = ?, error_message = ? WHERE id = ?",
                (status, error_message, report_id),
            )

    def get_report_by_date(self, report_date: str) -> Optional[sqlite3.Row]:
        with self._connect() as conn:
            cur = conn.execute("SELECT * FROM reports WHERE report_date = ? ORDER BY id DESC LIMIT 1", (report_date,))
            return cur.fetchone()

    def get_reports_since(self, days: int) -> List[sqlite3.Row]:
        since = (date.today() - timedelta(days=days)).isoformat()
        with self._connect() as conn:
            cur = conn.execute("SELECT * FROM reports WHERE report_date >= ? ORDER BY report_date DESC", (since,))
            return cur.fetchall()

    def get_recurring_tickers(self, days: int = 30) -> dict:
        """Count how often each ticker appeared in watch_scores over the window."""
        counts: dict = {}
        for row in self.get_reports_since(days):
            tickers = json.loads(row["stocks_selected"])
            for t in tickers:
                counts[t] = counts.get(t, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: kv[1], reverse=True))

    def has_run_today(self, report_date: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT COUNT(*) as c FROM scheduler_runs WHERE run_date = ? AND status = 'success'",
                (report_date,),
            )
            row = cur.fetchone()
            return bool(row and row["c"] > 0)

    def record_scheduler_run(self, run_date: str, status: str, attempts: int, message: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO scheduler_runs (run_date, status, attempts, message, created_at) VALUES (?, ?, ?, ?, ?)",
                (run_date, status, attempts, message, datetime.now(timezone.utc).isoformat()),
            )

    def get_last_scheduler_run(self) -> Optional[sqlite3.Row]:
        with self._connect() as conn:
            cur = conn.execute("SELECT * FROM scheduler_runs ORDER BY id DESC LIMIT 1")
            return cur.fetchone()
