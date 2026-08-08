"""Twilio WhatsApp delivery - kept as an optional alternative to the free
default (Telegram). Twilio's WhatsApp API is billed per-message beyond a
small trial credit, so this is not used unless NOTIFICATION_PROVIDER=twilio
is explicitly set.
"""
from __future__ import annotations

import logging

from app.notifications.base import DeliveryResult, NotificationProvider

logger = logging.getLogger(__name__)


class TwilioWhatsAppProvider(NotificationProvider):
    name = "twilio"
    # Twilio hard-caps a single WhatsApp message body around 1600 characters.
    max_message_chars = 1550

    def __init__(self, account_sid: str, auth_token: str, from_number: str):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number
        self._client = None

    def _get_client(self):
        if self._client is None:
            from twilio.rest import Client  # imported lazily so this dependency is optional
            self._client = Client(self.account_sid, self.auth_token)
        return self._client

    def send_message(self, recipient: str, message: str) -> DeliveryResult:
        if not self.account_sid or not self.auth_token:
            return DeliveryResult(success=False, provider=self.name, detail="Missing TWILIO_ACCOUNT_SID/TWILIO_AUTH_TOKEN")
        if not recipient:
            return DeliveryResult(success=False, provider=self.name, detail="Missing WHATSAPP_NUMBER")
        try:
            client = self._get_client()
            to_addr = recipient if recipient.startswith("whatsapp:") else f"whatsapp:{recipient}"
            from_addr = self.from_number if self.from_number.startswith("whatsapp:") else f"whatsapp:{self.from_number}"
            msg = client.messages.create(from_=from_addr, to=to_addr, body=message)
            return DeliveryResult(success=True, provider=self.name, detail=f"sid={msg.sid}")
        except Exception as exc:  # noqa: BLE001
            logger.error("Twilio send failed: %s", exc)
            return DeliveryResult(success=False, provider=self.name, detail=str(exc))
