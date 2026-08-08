"""Core pipeline: build providers, generate a report, optionally deliver it,
and persist it to history. Shared by the CLI (app/run.py) and the scheduler
(app/scheduler/scheduler.py) so there is exactly one code path for
"produce and send today's report".
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone

from app.config import Config, load_config
from app.market.provider import get_market_data_provider
from app.news.aggregator import NewsAggregator
from app.news.provider import get_news_providers
from app.notifications.base import DeliveryResult
from app.notifications.factory import get_notification_provider, resolve_recipient
from app.reports.formatter import format_whatsapp
from app.reports.generator import ReportGenerator
from app.storage.database import Database

logger = logging.getLogger(__name__)

RETRY_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 5


@dataclass
class RunResult:
    report_date: str
    report_text: str
    delivery: DeliveryResult
    saved_report_id: int


def build_generator(config: Config) -> ReportGenerator:
    market_provider = get_market_data_provider(config)
    news_providers = get_news_providers(config)
    logger.info("Active news providers: %s", [p.name for p in news_providers])
    aggregator = NewsAggregator(news_providers)
    return ReportGenerator(market_provider, aggregator, config)


def run_report(send: bool, config: Config | None = None, db: Database | None = None) -> RunResult:
    """Generate today's report. If send=True, deliver it via the configured
    notification provider and retry transient failures; otherwise
    print/log only (test mode)."""
    config = config or load_config()
    db = db or Database(config.database_path)

    logger.info("=== Report run starting (send=%s) ===", send)

    generator = build_generator(config)
    report = generator.generate()
    report_text = format_whatsapp(report)

    logger.info(
        "Report assembled: %d top stocks, %d gainers, %d losers, %d macro events, "
        "%d tech stories, %d ai developments, %d watch candidates",
        len(report.top_stocks), len(report.gainers), len(report.losers),
        len(report.macro_events), len(report.tech_stories),
        len(report.ai_developments), len(report.watch_candidates),
    )

    headlines = [m.headline for m in report.macro_events] + [t.headline for t in report.tech_stories]
    sources = [m.url for m in report.macro_events if m.url] + [t.url for t in report.tech_stories if t.url]
    watch_scores = {c.ticker: c.score.overall for c in report.watch_candidates}
    stocks_selected = [c.ticker for c in report.watch_candidates]

    notifier = get_notification_provider(config, test_mode=not send)
    recipient = resolve_recipient(config)

    delivery = DeliveryResult(success=True, provider=notifier.name, detail="not sent (test mode)")
    if send:
        delivery = _send_with_retry(notifier, recipient, report_text)
    else:
        notifier.send_report(recipient, report_text)

    status = "sent" if (send and delivery.success) else ("failed" if send else "test")
    report_id = db.save_report(
        report_date=report.report_date,
        generated_at=datetime.now(timezone.utc),
        stocks_selected=stocks_selected,
        headlines=headlines,
        sources=sources,
        watch_scores=watch_scores,
        report_text=report_text,
        delivery_status=status,
        delivery_provider=notifier.name,
        error_message=None if delivery.success else delivery.detail,
    )

    logger.info("Report saved (id=%s), delivery_status=%s", report_id, status)
    logger.info("=== Report run finished ===")

    return RunResult(report_date=report.report_date, report_text=report_text, delivery=delivery, saved_report_id=report_id)


def _send_with_retry(notifier, recipient: str, report_text: str) -> DeliveryResult:
    last_result = None
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        logger.info("Delivery attempt %d/%d via %s", attempt, RETRY_ATTEMPTS, notifier.name)
        last_result = notifier.send_report(recipient, report_text)
        if last_result.success:
            logger.info("Delivery succeeded on attempt %d", attempt)
            return last_result
        logger.warning("Delivery attempt %d failed: %s", attempt, last_result.detail)
        if attempt < RETRY_ATTEMPTS:
            time.sleep(RETRY_BACKOFF_SECONDS * attempt)
    logger.error("Delivery failed after %d attempts: %s", RETRY_ATTEMPTS, last_result.detail if last_result else "unknown error")
    return last_result
