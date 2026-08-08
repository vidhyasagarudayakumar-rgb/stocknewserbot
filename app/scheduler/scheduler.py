"""Reliable weekday scheduler for the daily report.

Reads DAILY_REPORT_TIME / TIMEZONE / WEEKDAYS_ONLY / DAILY_REPORT_ENABLED
from the environment (via Config) so the schedule can be changed without
touching code - just edit .env and restart the process.

Duplicate-send protection: before running, checks storage for an already
-successful run today (covers the case of a process restart on the same
day). Retries for transient WhatsApp failures are handled inside
app.main.run_report; if all retries are exhausted the failure is logged as
a CRITICAL alert and recorded in the database.
"""
from __future__ import annotations

import logging
import threading
from datetime import date

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import Config, load_config
from app.logging_config import configure_logging
from app.main import run_report
from app.notifications.telegram_listener import listen_for_requests
from app.storage.database import Database

logger = logging.getLogger(__name__)


def _run_scheduled_job(config: Config, db: Database) -> None:
    today = date.today().isoformat()

    if db.has_run_today(today):
        logger.info("Report already sent successfully today (%s) - skipping duplicate run.", today)
        return

    try:
        result = run_report(send=True, config=config, db=db)
        if result.delivery.success:
            db.record_scheduler_run(today, "success", attempts=1, message="Delivered")
            logger.info("Scheduled report delivered successfully for %s.", today)
        else:
            db.record_scheduler_run(today, "failed", attempts=1, message=result.delivery.detail)
            logger.critical(
                "ALERT: Scheduled WhatsApp report FAILED to send for %s after retries: %s",
                today, result.delivery.detail,
            )
    except Exception as exc:  # noqa: BLE001 - a bad run must never crash the scheduler process
        db.record_scheduler_run(today, "failed", attempts=1, message=str(exc))
        logger.critical("ALERT: Scheduled report run raised an unhandled exception: %s", exc, exc_info=True)


def start_scheduler(config: Config | None = None) -> None:
    config = config or load_config()
    configure_logging(config)

    db = Database(config.database_path)

    listener_thread = None
    if config.notification_provider == "telegram" and config.telegram_bot_token and config.telegram_chat_id:
        listener_thread = threading.Thread(
            target=listen_for_requests, args=(config, db), daemon=True, name="telegram-listener",
        )
        listener_thread.start()
        logger.info("On-demand Telegram listener started - message your bot any time for a fresh report.")

    if not config.daily_report_enabled:
        logger.info("DAILY_REPORT_ENABLED is false - automatic daily report will not run.")
        if listener_thread is None:
            logger.info("No on-demand listener configured either - nothing to do, exiting.")
            return
        try:
            listener_thread.join()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Stopped.")
        return

    hour, minute = config.daily_report_time.split(":")
    day_of_week = "mon-fri" if config.weekdays_only else "*"

    scheduler = BlockingScheduler(timezone=config.timezone)
    scheduler.add_job(
        _run_scheduled_job,
        trigger=CronTrigger(day_of_week=day_of_week, hour=int(hour), minute=int(minute), timezone=config.timezone),
        args=[config, db],
        id="daily_market_report",
        misfire_grace_time=3600,  # if the machine was asleep, still run within 1h of the scheduled time
        coalesce=True,
        max_instances=1,
    )

    logger.info(
        "Scheduler started. Daily report will run at %s %s (%s), weekdays_only=%s.",
        config.daily_report_time, config.timezone, day_of_week, config.weekdays_only,
    )
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Scheduler stopped.")
