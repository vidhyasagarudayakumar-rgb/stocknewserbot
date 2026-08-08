"""Long-polling listener: message the bot any time and get a fresh report
back immediately, instead of only receiving it at the scheduled time.

Uses Telegram's getUpdates long-poll API - no public webhook/HTTPS endpoint
needed, so this works from an ordinary home/office machine. For safety and
to avoid burning API quota, only messages from the configured
TELEGRAM_CHAT_ID are honored; anything else is logged and ignored.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

import requests

from app.config import Config
from app.main import run_report
from app.notifications.telegram import BASE_URL
from app.storage.database import Database

logger = logging.getLogger(__name__)

GREETING = (
    "👋 Send me any message (or /report) any time and I'll generate and send "
    "you a fresh market + tech intelligence report on demand, in addition to "
    "your regular scheduled one."
)
ACK = "⏳ Generating your report now, one moment..."
LONG_POLL_TIMEOUT = 30
RETRY_DELAY_SECONDS = 10


def _get_updates(bot_token: str, offset: Optional[int]) -> list:
    url = f"{BASE_URL}/bot{bot_token}/getUpdates"
    params = {"timeout": LONG_POLL_TIMEOUT}
    if offset is not None:
        params["offset"] = offset
    resp = requests.get(url, params=params, timeout=LONG_POLL_TIMEOUT + 10)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram API error"))
    return data.get("result", [])


def _send(bot_token: str, chat_id, text: str) -> None:
    url = f"{BASE_URL}/bot{bot_token}/sendMessage"
    try:
        requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=15)
    except requests.RequestException as exc:
        logger.warning("Failed to send Telegram reply: %s", exc)


def listen_for_requests(config: Config, db: Optional[Database] = None, stop_after: Optional[int] = None) -> None:
    """Blocks forever (or after `stop_after` poll cycles, used by tests)."""
    if not config.telegram_bot_token:
        logger.error("TELEGRAM_BOT_TOKEN not set - cannot listen for on-demand requests.")
        return
    if not config.telegram_chat_id:
        logger.error(
            "TELEGRAM_CHAT_ID not set - refusing to start the on-demand listener, since without it "
            "anyone who finds your bot could trigger report generation. Run "
            "`python -m app.run --telegram-setup <token>` first, then set TELEGRAM_CHAT_ID in .env."
        )
        return

    db = db or Database(config.database_path)
    allowed_chat_id = str(config.telegram_chat_id)
    offset: Optional[int] = None

    logger.info("Listening for on-demand Telegram requests (long polling)...")
    cycles = 0
    while stop_after is None or cycles < stop_after:
        cycles += 1
        try:
            updates = _get_updates(config.telegram_bot_token, offset)
        except (requests.RequestException, RuntimeError) as exc:
            logger.warning("Telegram getUpdates failed, retrying in %ds: %s", RETRY_DELAY_SECONDS, exc)
            time.sleep(RETRY_DELAY_SECONDS)
            continue

        for update in updates:
            offset = update["update_id"] + 1
            message = update.get("message") or update.get("channel_post")
            if not message or "text" not in message:
                continue

            chat_id = str(message["chat"]["id"])
            text = message["text"].strip()

            if chat_id != allowed_chat_id:
                logger.warning("Ignoring message from unrecognized chat_id=%s (not TELEGRAM_CHAT_ID)", chat_id)
                continue

            if text.lower() in ("/start", "/help"):
                _send(config.telegram_bot_token, chat_id, GREETING)
                continue

            logger.info("On-demand report requested via Telegram: %r", text)
            _send(config.telegram_bot_token, chat_id, ACK)
            try:
                result = run_report(send=True, config=config, db=db)
                if not result.delivery.success:
                    _send(config.telegram_bot_token, chat_id, f"⚠️ Report generation failed: {result.delivery.detail}")
            except Exception as exc:  # noqa: BLE001 - one bad request must never kill the listener
                logger.error("On-demand report generation failed: %s", exc, exc_info=True)
                _send(config.telegram_bot_token, chat_id, f"⚠️ Something went wrong generating your report: {exc}")
