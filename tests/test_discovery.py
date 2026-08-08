import requests

from app.market.discovery import discover_trending_movers


def _fake_screen_response(symbol, pct, name):
    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {
                "finance": {
                    "result": [
                        {
                            "quotes": [
                                {
                                    "symbol": symbol,
                                    "regularMarketPrice": 100.0,
                                    "regularMarketChangePercent": pct,
                                    "regularMarketChange": 1.0,
                                    "regularMarketPreviousClose": 99.0,
                                    "regularMarketOpen": 99.5,
                                    "regularMarketDayHigh": 101.0,
                                    "regularMarketDayLow": 98.0,
                                    "regularMarketVolume": 5_000_000,
                                    "averageDailyVolume3Month": 2_000_000,
                                    "shortName": name,
                                }
                            ]
                        }
                    ]
                }
            }

    return FakeResponse()


def test_discover_trending_movers_dedupes_across_screens(monkeypatch):
    def fake_get(url, params, headers, timeout):
        # Every screen returns the same surprise ticker "MU" - should be deduped.
        return _fake_screen_response("MU", 8.4, "Micron Technology")

    monkeypatch.setattr("app.market.discovery.requests.get", fake_get)

    result = discover_trending_movers(count=10)
    assert set(result.keys()) == {"MU"}
    assert result["MU"].quote.percent_change == 8.4
    assert result["MU"].company_name == "Micron Technology"


def test_discover_trending_movers_returns_empty_on_network_failure(monkeypatch):
    def fake_get(url, params, headers, timeout):
        raise requests.exceptions.ConnectionError("boom")

    monkeypatch.setattr("app.market.discovery.requests.get", fake_get)

    result = discover_trending_movers(count=10)
    assert result == {}


def test_discover_trending_movers_skips_incomplete_quotes(monkeypatch):
    class FakeResponse:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"finance": {"result": [{"quotes": [{"symbol": "XYZ"}]}]}}  # missing price/pct

    monkeypatch.setattr("app.market.discovery.requests.get", lambda *a, **k: FakeResponse())

    result = discover_trending_movers(count=10)
    assert result == {}
