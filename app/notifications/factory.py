"""Picks a NotificationProvider from config, and resolves which recipient
identifier (Telegram chat_id vs. WhatsApp phone number) that provider needs.
"""
from __future__ import annotations

from app.config import Config
from app.notifications.base import ConsoleProvider, NotificationProvider
from app.notifications.telegram import TelegramProvider
from app.notifications.whatsapp import TwilioWhatsAppProvider


def get_notification_provider(config: Config, test_mode: bool = False) -> NotificationProvider:
    if test_mode:
        return ConsoleProvider()
    if config.notification_provider == "telegram":
        return TelegramProvider(bot_token=config.telegram_bot_token, chat_id=config.telegram_chat_id)
    if config.notification_provider == "twilio":
        return TwilioWhatsAppProvider(
            account_sid=config.twilio_account_sid,
            auth_token=config.twilio_auth_token,
            from_number=config.twilio_whatsapp_from,
        )
    if config.notification_provider == "console":
        return ConsoleProvider()
    raise ValueError(f"Unsupported NOTIFICATION_PROVIDER: {config.notification_provider}")


def resolve_recipient(config: Config) -> str:
    if config.notification_provider == "telegram":
        return config.telegram_chat_id
    if config.notification_provider == "twilio":
        return config.whatsapp_number
    return ""
