from app.notifications.base import ConsoleProvider, split_message
from app.notifications.telegram import TelegramProvider


def test_split_message_returns_single_part_when_short():
    assert split_message("short message", max_chars=100) == ["short message"]


def test_split_message_splits_on_section_dividers_when_long():
    divider = "━━━━━━━━━━━━━━━━━━"
    long_section = "x" * 50
    message = f"{divider}\n{long_section}\n{divider}\n{long_section}\n{divider}\n{long_section}"
    parts = split_message(message, max_chars=80)
    assert len(parts) > 1
    assert all(len(p) <= 80 or divider not in p for p in parts)


def test_console_provider_always_succeeds():
    result = ConsoleProvider().send_message("some-recipient", "hello")
    assert result.success is True
    assert result.provider == "console"


def test_telegram_provider_send_message_success(monkeypatch):
    class FakeResponse:
        status_code = 200

        def json(self):
            return {"ok": True, "result": {"message_id": 42}}

    def fake_post(url, json, timeout):
        assert "sendMessage" in url
        assert json["chat_id"] == "12345"
        return FakeResponse()

    monkeypatch.setattr("app.notifications.telegram.requests.post", fake_post)

    provider = TelegramProvider(bot_token="fake-token", chat_id="12345")
    result = provider.send_message("12345", "hello")
    assert result.success is True
    assert "message_id=42" in result.detail


def test_telegram_provider_missing_token_fails_without_network_call():
    provider = TelegramProvider(bot_token="", chat_id="12345")
    result = provider.send_message("12345", "hello")
    assert result.success is False
    assert "TELEGRAM_BOT_TOKEN" in result.detail


def test_telegram_provider_handles_api_error(monkeypatch):
    class FakeResponse:
        status_code = 400
        text = '{"ok": false, "description": "chat not found"}'

        def json(self):
            return {"ok": False, "description": "chat not found"}

    monkeypatch.setattr("app.notifications.telegram.requests.post", lambda url, json, timeout: FakeResponse())

    provider = TelegramProvider(bot_token="fake-token", chat_id="12345")
    result = provider.send_message("12345", "hello")
    assert result.success is False
    assert "chat not found" in result.detail
