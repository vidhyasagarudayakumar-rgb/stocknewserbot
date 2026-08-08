from dataclasses import dataclass

import pytest

from app.config import load_config
from app.notifications.base import DeliveryResult
from app.notifications import telegram_listener as listener_mod


@pytest.fixture()
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("NOTIFICATION_PROVIDER", "telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-bot-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "111")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "reports.db"))
    return load_config()


@dataclass
class FakeRunResult:
    delivery: DeliveryResult


def _update(update_id, chat_id, text):
    return {"update_id": update_id, "message": {"chat": {"id": chat_id}, "text": text}}


def test_listen_requires_chat_id(monkeypatch, tmp_path):
    monkeypatch.setenv("NOTIFICATION_PROVIDER", "telegram")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-bot-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "reports.db"))
    cfg = load_config()

    def fail_if_called(*a, **k):
        raise AssertionError("should never poll Telegram without a configured chat_id")

    monkeypatch.setattr(listener_mod, "_get_updates", fail_if_called)
    listener_mod.listen_for_requests(cfg, stop_after=1)  # should return immediately, no error


def test_listen_ignores_unauthorized_sender(config, monkeypatch):
    monkeypatch.setattr(listener_mod, "_get_updates", lambda token, offset: [_update(1, 999, "/report")])

    calls = []
    monkeypatch.setattr(listener_mod, "run_report", lambda **kw: calls.append(kw) or FakeRunResult(DeliveryResult(True, "telegram")))
    sends = []
    monkeypatch.setattr(listener_mod, "_send", lambda token, chat_id, text: sends.append((chat_id, text)))

    listener_mod.listen_for_requests(config, stop_after=1)

    assert calls == []
    assert sends == []


def test_listen_handles_report_request_from_authorized_chat(config, monkeypatch):
    monkeypatch.setattr(listener_mod, "_get_updates", lambda token, offset: [_update(1, 111, "/report")])

    calls = []
    monkeypatch.setattr(
        listener_mod, "run_report",
        lambda **kw: calls.append(kw) or FakeRunResult(DeliveryResult(True, "telegram")),
    )
    sends = []
    monkeypatch.setattr(listener_mod, "_send", lambda token, chat_id, text: sends.append((chat_id, text)))

    listener_mod.listen_for_requests(config, stop_after=1)

    assert len(calls) == 1
    assert calls[0]["send"] is True
    assert sends[0] == ("111", listener_mod.ACK)


def test_listen_handles_start_without_triggering_report(config, monkeypatch):
    monkeypatch.setattr(listener_mod, "_get_updates", lambda token, offset: [_update(1, 111, "/start")])

    calls = []
    monkeypatch.setattr(listener_mod, "run_report", lambda **kw: calls.append(kw))
    sends = []
    monkeypatch.setattr(listener_mod, "_send", lambda token, chat_id, text: sends.append((chat_id, text)))

    listener_mod.listen_for_requests(config, stop_after=1)

    assert calls == []
    assert sends == [("111", listener_mod.GREETING)]
