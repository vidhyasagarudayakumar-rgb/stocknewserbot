"""Central configuration loaded from environment variables / .env.

Nothing in this module hardcodes secrets or personal data (like a phone
number) - everything is read from the environment so the same code can be
deployed for any user just by changing .env.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEFAULT_WATCHLIST = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "TSLA", "AMD", "AVGO",
    "NFLX", "CRM", "ORCL", "ADBE", "INTC", "QCOM", "PLTR", "SMCI", "MU",
    "ARM", "SNOW", "PANW", "CRWD", "NOW", "IBM", "UBER",
]

INDEX_PROXIES: Dict[str, str] = {
    "S&P 500": "SPY",
    "Nasdaq 100": "QQQ",
    "Dow Jones": "DIA",
    "Russell 2000": "IWM",
}

SECTOR_ETFS: Dict[str, str] = {
    "Technology": "XLK",
    "Financials": "XLF",
    "Energy": "XLE",
    "Health Care": "XLV",
    "Consumer Discretionary": "XLY",
    "Consumer Staples": "XLP",
    "Industrials": "XLI",
    "Utilities": "XLU",
    "Materials": "XLB",
    "Real Estate": "XLRE",
    "Communication Services": "XLC",
}


def _bool_env(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _float_env(name: str, default: float) -> float:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    try:
        return float(val)
    except ValueError:
        return default


def _int_env(name: str, default: int) -> int:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    try:
        return int(val)
    except ValueError:
        return default


def _list_env(name: str, default: List[str]) -> List[str]:
    val = os.getenv(name)
    if not val:
        return list(default)
    return [x.strip().upper() for x in val.split(",") if x.strip()]


@dataclass(frozen=True)
class ScoringWeights:
    catalyst_strength: float
    price_movement: float
    volume_strength: float
    news_importance: float
    sector_relevance: float
    upcoming_catalyst: float


@dataclass(frozen=True)
class Config:
    # Scheduler
    daily_report_enabled: bool
    daily_report_time: str
    timezone: str
    weekdays_only: bool

    # Delivery (notification provider)
    notification_provider: str
    telegram_bot_token: str
    telegram_chat_id: str
    whatsapp_number: str
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_whatsapp_from: str

    # Market data
    market_data_provider: str
    finnhub_api_key: str
    watchlist: List[str]
    market_discovery_enabled: bool
    market_discovery_count: int
    market_discovery_max_watch_slots: int

    # News
    news_providers: List[str]
    newsapi_api_key: str

    # Scoring
    scoring_weights: ScoringWeights

    # Storage
    database_path: str

    # Logging
    log_level: str
    log_file: str


def load_config() -> Config:
    """Read the current environment and build a Config.

    Called fresh (not cached) so tests can mutate os.environ and reload.
    """
    return Config(
        daily_report_enabled=_bool_env("DAILY_REPORT_ENABLED", True),
        daily_report_time=os.getenv("DAILY_REPORT_TIME", "07:30"),
        timezone=os.getenv("TIMEZONE", "America/Los_Angeles"),
        weekdays_only=_bool_env("WEEKDAYS_ONLY", True),
        notification_provider=os.getenv("NOTIFICATION_PROVIDER", os.getenv("WHATSAPP_PROVIDER", "telegram")).lower(),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
        whatsapp_number=os.getenv("WHATSAPP_NUMBER", ""),
        twilio_account_sid=os.getenv("TWILIO_ACCOUNT_SID", ""),
        twilio_auth_token=os.getenv("TWILIO_AUTH_TOKEN", ""),
        twilio_whatsapp_from=os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886"),
        market_data_provider=os.getenv("MARKET_DATA_PROVIDER", "finnhub").lower(),
        finnhub_api_key=os.getenv("FINNHUB_API_KEY", ""),
        watchlist=_list_env("WATCHLIST", DEFAULT_WATCHLIST),
        market_discovery_enabled=_bool_env("MARKET_DISCOVERY_ENABLED", True),
        market_discovery_count=_int_env("MARKET_DISCOVERY_COUNT", 15),
        market_discovery_max_watch_slots=_int_env("MARKET_DISCOVERY_MAX_WATCH_SLOTS", 2),
        news_providers=[p.strip().lower() for p in os.getenv("NEWS_PROVIDERS", "finnhub,newsapi").split(",") if p.strip()],
        newsapi_api_key=os.getenv("NEWSAPI_API_KEY", ""),
        scoring_weights=ScoringWeights(
            catalyst_strength=_float_env("SCORE_WEIGHT_CATALYST", 0.30),
            price_movement=_float_env("SCORE_WEIGHT_PRICE", 0.15),
            volume_strength=_float_env("SCORE_WEIGHT_VOLUME", 0.15),
            news_importance=_float_env("SCORE_WEIGHT_NEWS", 0.20),
            sector_relevance=_float_env("SCORE_WEIGHT_SECTOR", 0.10),
            upcoming_catalyst=_float_env("SCORE_WEIGHT_UPCOMING", 0.10),
        ),
        database_path=os.getenv("DATABASE_PATH", "data/reports.db"),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        log_file=os.getenv("LOG_FILE", "logs/app.log"),
    )
