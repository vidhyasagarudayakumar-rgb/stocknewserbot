"""CLI entrypoint.

Usage:
    python -m app.run --test                     generate report, print to terminal, never sends anything
    python -m app.run --send                      generate report and actually deliver it (manual trigger / RUN_NOW equivalent)
    python -m app.run --serve                      start the persistent weekday scheduler (blocks forever;
                                                     also starts the on-demand Telegram listener if configured)
    python -m app.run --telegram-listen            only listen for on-demand Telegram requests, no scheduled sends
    python -m app.run --telegram-setup <bot_token>   discover your Telegram chat_id for .env
"""
from __future__ import annotations

import argparse
import logging
import sys

from app.config import load_config
from app.logging_config import configure_logging
from app.main import run_report
from app.notifications.factory import resolve_recipient
from app.notifications.telegram import fetch_chat_ids
from app.notifications.telegram_listener import listen_for_requests
from app.scheduler.scheduler import start_scheduler

logger = logging.getLogger(__name__)


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily Market & Tech Intelligence Agent")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--test", action="store_true", help="Generate the report and print it to the terminal. Never sends anything.")
    mode.add_argument("--send", action="store_true", help="Generate the report and deliver it now (manual trigger).")
    mode.add_argument("--serve", action="store_true", help="Start the persistent weekday scheduler (+ on-demand Telegram listener).")
    mode.add_argument("--telegram-listen", action="store_true", help="Only listen for on-demand Telegram requests, no scheduled sends.")
    mode.add_argument("--telegram-setup", metavar="BOT_TOKEN", help="Discover your Telegram chat_id: message your bot first, then run this.")
    args = parser.parse_args()

    if args.telegram_setup:
        return _telegram_setup(args.telegram_setup)

    config = load_config()
    configure_logging(config)

    if args.serve:
        start_scheduler(config)
        return 0

    if args.telegram_listen:
        listen_for_requests(config)
        return 0

    if args.test:
        result = run_report(send=False, config=config)
        print(result.report_text)
        return 0

    if args.send:
        recipient = resolve_recipient(config)
        if not recipient:
            logger.error(
                "No recipient configured for NOTIFICATION_PROVIDER=%s "
                "(set TELEGRAM_CHAT_ID or WHATSAPP_NUMBER in .env). Use --test instead in the meantime.",
                config.notification_provider,
            )
            return 1
        result = run_report(send=True, config=config)
        if not result.delivery.success:
            logger.error("Send failed: %s", result.delivery.detail)
            return 1
        logger.info("Report sent successfully via %s.", result.delivery.provider)
        return 0

    return 1


def _telegram_setup(bot_token: str) -> int:
    print("Looking up chats that have messaged your bot...")
    try:
        chats = fetch_chat_ids(bot_token)
    except Exception as exc:  # noqa: BLE001
        print(f"Could not reach Telegram with that bot token: {exc}")
        return 1

    if not chats:
        print(
            "No messages found yet. Open Telegram, find your bot, and send it any "
            "message (e.g. 'hi'), then re-run this command."
        )
        return 1

    print("Found the following chat_id(s) - copy the one that's you into TELEGRAM_CHAT_ID in .env:\n")
    for c in chats:
        print(f"  chat_id={c['chat_id']}   ({c['label']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
