import os
import tempfile
from datetime import datetime, timezone

import pytest

from app.storage.database import Database


@pytest.fixture()
def db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    database = Database(path)
    yield database
    os.remove(path)


def test_save_and_fetch_report(db):
    report_id = db.save_report(
        report_date="2026-08-08",
        generated_at=datetime.now(timezone.utc),
        stocks_selected=["NVDA", "AMD"],
        headlines=["NVDA beats earnings"],
        sources=["https://reuters.com/1"],
        watch_scores={"NVDA": 8.5, "AMD": 6.2},
        report_text="report body",
        delivery_status="sent",
        delivery_provider="twilio",
    )
    assert report_id > 0
    row = db.get_report_by_date("2026-08-08")
    assert row["delivery_status"] == "sent"
    assert row["report_text"] == "report body"


def test_has_run_today_prevents_duplicate(db):
    assert db.has_run_today("2026-08-08") is False
    db.record_scheduler_run("2026-08-08", "success", attempts=1, message="ok")
    assert db.has_run_today("2026-08-08") is True


def test_get_recurring_tickers_counts_across_reports(db):
    for d in ["2026-08-06", "2026-08-07", "2026-08-08"]:
        db.save_report(
            report_date=d, generated_at=datetime.now(timezone.utc),
            stocks_selected=["NVDA", "TSLA"], headlines=[], sources=[],
            watch_scores={}, report_text="x", delivery_status="test",
        )
    counts = db.get_recurring_tickers(days=30)
    assert counts["NVDA"] == 3
    assert counts["TSLA"] == 3
