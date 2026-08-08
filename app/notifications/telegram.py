"""Telegram Bot API delivery - completely free, no per-message cost, no
paid tier, and needs nothing beyond the `requests` library already used
elsewhere in this project.

Setup (see README for the full walkthrough):
  1. Message @BotFather on Telegram, send /newbot, get a bot token.
  2. Send any message to your new bot from your own Telegram account.
  3. Run `python -m app.run --telegram-setup <token>` to discover your
     chat_id, or call fetch_chat_ids() directly.
  4. Put TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env.
"""
from __future__ import annotations

import logging
from typing import List

import requests

from app.notifications.base import DeliveryResult, NotificationProvider

logger = logging.getLogger(__name__)

BASE_URL = "https://api.telegram.org"


class TelegramProvider(NotificationProvider):
    name = "telegram"
    # Telegram's hard limit is 4096 chars; leave headroom for the "(n/m)" prefix.
    max_message_chars = 3900

    def __init__(self, bot_token: str, chat_id: str, timeout: int = 15):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.timeout = timeout

    def send_message(self, recipient: str, message: str) -> DeliveryResult:
        if not self.bot_token:
            return DeliveryResult(success=False, provider=self.name, detail="Missing TELEGRAM_BOT_TOKEN")
        chat_id = recipient or self.chat_id
        if not chat_id:
            return DeliveryResult(success=False, provider=self.name, detail="Missing TELEGRAM_CHAT_ID")
        url = f"{BASE_URL}/bot{self.bot_token}/sendMessage"
        try:
            resp = requests.post(url, json={"chat_id": chat_id, "text": message}, timeout=self.timeout)
            data = resp.json()
        except requests.RequestException as exc:
            logger.error("Telegram send failed: %s", exc)
            return DeliveryResult(success=False, provider=self.name, detail=str(exc))

        if resp.status_code == 200 and data.get("ok"):
            return DeliveryResult(success=True, provider=self.name, detail=f"message_id={data['result']['message_id']}")
        return DeliveryResult(
            success=False, provider=self.name,
            detail=f"HTTP {resp.status_code}: {data.get('description', resp.text)}",
        )


def fetch_chat_ids(bot_token: str) -> List[dict]:
    """Poll getUpdates to discover chat_ids that have messaged the bot.
    Used by `python -m app.run --telegram-setup` to make setup a one-liner:
    the user messages their own bot, then this reads it back - never
    requires anyone's credentials but the user's own bot token."""
    url = f"{BASE_URL}/bot{bot_token}/getUpdates"
    resp = requests.get(url, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram API error"))

    seen = {}
    for update in data.get("result", []):
        message = update.get("message") or update.get("channel_post")
        if not message:
            continue
        chat = message["chat"]
        label = chat.get("title") or " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")])) or chat.get("username") or "unknown"
        seen[chat["id"]] = label
    return [{"chat_id": cid, "label": label} for cid, label in seen.items()]
