"""Shared notification-provider abstraction. Report generation only ever
talks to this interface, never to a specific delivery mechanism - so
Telegram, Twilio WhatsApp, or anything else can be swapped in via config
alone.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List

SECTION_DIVIDER = "━━━━━━━━━━━━━━━━━━"


@dataclass
class DeliveryResult:
    success: bool
    provider: str
    detail: str = ""
    parts_sent: int = 0


class NotificationProvider(ABC):
    name: str = "base"
    # Providers override this with their real hard limit; report text is
    # split on section boundaries and sent as multiple messages if needed
    # rather than ever being truncated.
    max_message_chars: int = 4000

    @abstractmethod
    def send_message(self, recipient: str, message: str) -> DeliveryResult:
        ...

    def send_report(self, recipient: str, message: str) -> DeliveryResult:
        parts = split_message(message, self.max_message_chars)
        sent = 0
        for idx, part in enumerate(parts, start=1):
            prefix = f"({idx}/{len(parts)})\n" if len(parts) > 1 else ""
            result = self.send_message(recipient, prefix + part)
            if not result.success:
                return DeliveryResult(
                    success=False, provider=self.name,
                    detail=f"Failed on part {idx}/{len(parts)}: {result.detail}",
                    parts_sent=sent,
                )
            sent += 1
        return DeliveryResult(success=True, provider=self.name, detail="Delivered", parts_sent=sent)


def split_message(message: str, max_chars: int) -> List[str]:
    if len(message) <= max_chars:
        return [message]

    sections = message.split(SECTION_DIVIDER)
    parts: List[str] = []
    current = ""
    for section in sections:
        candidate = f"{current}{SECTION_DIVIDER}{section}" if current else section
        if len(candidate) > max_chars and current:
            parts.append(current.strip())
            current = section
        else:
            current = candidate
    if current.strip():
        parts.append(current.strip())
    return parts or [message[:max_chars]]


class ConsoleProvider(NotificationProvider):
    """Used automatically in --test mode: prints instead of sending, and
    never requires any credentials."""

    name = "console"

    def send_message(self, recipient: str, message: str) -> DeliveryResult:
        print("\n" + "=" * 60)
        print(f"[TEST MODE] Would send message to {recipient or '<no recipient configured>'}:")
        print("=" * 60)
        print(message)
        print("=" * 60 + "\n")
        return DeliveryResult(success=True, provider=self.name, detail="printed to console")
