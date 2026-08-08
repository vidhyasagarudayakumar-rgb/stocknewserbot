# Daily Market & Tech Intelligence Agent

A personal "morning intelligence desk": every morning (including weekends,
configurable via `WEEKDAYS_ONLY`) it generates one message covering the stock
moves, market-moving macro news, and top tech/AI developments worth knowing
about - with sources, catalyst confidence levels, and an internal "watch
score" (never a buy/sell signal).

Delivery defaults to **Telegram**, which is completely free (no per-message
cost, no paid tier). Twilio WhatsApp is still supported as an optional
alternative if you'd rather receive it on WhatsApp and don't mind the cost -
see [Delivery options](#delivery-options).

## What it does

1. Pulls quotes for a configurable watchlist of tickers, plus a free
   whole-market discovery pass to catch surprises outside that list.
2. Computes gainers/losers and tries to explain *why* each moved (or says
   "No clear catalyst identified" rather than guessing).
3. Aggregates and deduplicates news from multiple providers, split into
   market-moving macro news, tech news, and AI news - filtered to English
   only regardless of what language the underlying source published in.
4. Scores stocks worth watching today with a transparent, configurable
   weighted formula (`app/market/scoring.py`).
5. Formats everything into one message and sends it via Telegram (free) or
   Twilio WhatsApp (paid), on a configurable weekday schedule - and can
   also generate one on demand the moment you message the bot.
6. Saves every generated report (text, sources, scores, delivery status) to
   a local SQLite database for history/analysis later.

It intentionally does **not** place trades or give buy/sell advice - see
[NEWS vs ANALYSIS vs SPECULATION](#news-vs-analysis-vs-speculation) below.

## Project structure

```
app/
  main.py            - core pipeline: generate -> format -> (send) -> save
  run.py              - CLI entrypoint (python -m app.run --test/--send/--serve)
  config.py           - all environment-variable configuration
  models.py           - shared dataclasses (Quote, NewsArticle, ReportData, ...)
  logging_config.py
  market/
    provider.py        - MarketDataProvider abstraction + Finnhub implementation
    movers.py           - gainers/losers ranking logic (pure, unit-testable)
    scoring.py          - configurable "watch score" formula
  news/
    provider.py         - NewsProvider abstraction + Finnhub/NewsAPI implementations
    aggregator.py        - combines providers, filters by recency
    deduplicator.py      - fuzzy dedup across sources
    analyzer.py           - catalyst detection (confirmed/likely/none), macro impact tagging
  tech/
    analyzer.py          - classifies/ranks tech + AI stories
  reports/
    generator.py          - assembles all of the above into a ReportData
    formatter.py            - renders the WhatsApp text message
  notifications/
    base.py                  - NotificationProvider abstraction, console (test) implementation, message splitting
    telegram.py                - TelegramProvider (free, default) + chat_id discovery helper
    whatsapp.py                  - TwilioWhatsAppProvider (optional, paid)
    factory.py                     - picks a provider + recipient from config
  scheduler/
    scheduler.py             - APScheduler weekday cron, retry, duplicate-prevention, alerting
  storage/
    database.py               - SQLite report history
tests/                          - pytest unit tests (23+ tests, no network required)
.env.example                    - all configuration, copy to .env and fill in
```

## Setup

### 1. Install Python dependencies

Requires Python 3.11+ (Python 3.12 is installed and verified working on this
machine already).

```bash
python -m pip install -r requirements.txt
```

### 2. Create your `.env`

```bash
cp .env.example .env
```

Then edit `.env`. **Nothing is hardcoded** - your phone number, API keys and
schedule all come from this file (never commit it).

### 3. Credentials you need to provide

| Variable | Required for | Where to get it |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Sending via Telegram (default, free) | Message **@BotFather** on Telegram → `/newbot` → follow the prompts. It's free, instant, no approval process. |
| `TELEGRAM_CHAT_ID` | Sending via Telegram (default, free) | Send any message to your new bot, then run `python -m app.run --telegram-setup <bot_token>` (see step 4a below) - it prints the chat_id for you. |
| `FINNHUB_API_KEY` | Market quotes, volume, earnings calendar, general news | Free tier: https://finnhub.io/register |
| `NEWSAPI_API_KEY` | Broader tech/macro/AI news coverage (Reuters/Bloomberg/CNBC/WSJ/FT) | Optional, free tier: https://newsapi.org/register |
| `WHATSAPP_NUMBER`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` | Only if you set `NOTIFICATION_PROVIDER=twilio` instead | Optional, paid beyond trial credit: https://console.twilio.com |

The system runs and produces a (mostly empty, clearly-labeled) report even
with zero keys configured - it never crashes or fabricates data, it just has
nothing to report. Add `FINNHUB_API_KEY` first; that alone unlocks quotes,
movers, volume, earnings calendar, and general market news.

### 4. Set up Telegram delivery (free, ~2 minutes)

a. Open Telegram, search for **@BotFather**, send `/newbot`, name it whatever
   you like. It replies with a bot token like `123456789:AAH...` - put that
   in `TELEGRAM_BOT_TOKEN`.
b. Search for your new bot by the username you gave it, open a chat, and
   send it any message (e.g. "hi"). Telegram bots can't message you first,
   so this one-time step is required.
c. Run:
   ```bash
   python -m app.run --telegram-setup <your-bot-token>
   ```
   It prints the chat_id it found - copy that into `TELEGRAM_CHAT_ID` in `.env`.

### 5. Test it (nothing sent, no credentials required)

```bash
python -m app.run --test
```

This generates the full report and prints it to the terminal via a console
stub - use this to sanity-check formatting and content before sending
anything real.

### 6. Send a real message manually (this is your "RUN_NOW")

```bash
python -m app.run --send
```

Requires `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to be set (or the
Twilio equivalents if you switched `NOTIFICATION_PROVIDER=twilio`).

### 7. Message the bot any time for an on-demand report

If `NOTIFICATION_PROVIDER=telegram`, `--serve` and `--telegram-listen` also
start a long-polling listener: send your bot any message (or `/report`) and
it generates and delivers a fresh report immediately, independent of the
scheduled time. Only messages from your configured `TELEGRAM_CHAT_ID` are
honored - anyone else who finds your bot is ignored and logged, so it can't
be used to burn your API quota. Try it: run `python -m app.run --telegram-listen`,
then message your bot "hi" from Telegram.

### 8. Run it so it sends automatically every morning

```bash
python -m app.run --serve
```

This is the recommended way to run the project day-to-day: it blocks,
sends the scheduled report at `DAILY_REPORT_TIME` in `TIMEZONE` (weekdays
only if `WEEKDAYS_ONLY=true`), *and* starts the on-demand Telegram listener
from step 7 in the same process - so one running process gives you both.
It won't double-send if restarted the same day (checked against the SQLite
history), and retries transient delivery failures up to 3 times before
logging a `CRITICAL` alert.

**Keeping `--serve` running long-term on Windows:**

- **Easiest:** open a terminal, `cd` into the project folder, and run
  `python -m app.run --serve`. Leave the window open (minimize it). Works
  as long as the PC is on and not asleep. Simplest option if this runs on a
  desktop you leave on.
- **Survives reboots / logging out - Windows Task Scheduler running `--serve`:**
  1. Create `run_serve.bat` in the project folder:
     ```bat
     @echo off
     cd /d "G:\Trading App"
     python -m app.run --serve
     ```
  2. Open Task Scheduler → Create Task (not "Basic Task", so you get the
     restart option) → General tab: check **"Run whether user is logged on
     or not"**. Triggers tab: **New → At startup** (and/or **At log on**).
     Actions tab: **New → Start a program** → point it at `run_serve.bat`.
     Settings tab: check **"If the task fails, restart every"** → 1 minute,
     and *uncheck* "Stop the task if it runs longer than", since it's
     meant to run indefinitely.
  3. Start it once manually from Task Scheduler ("Run") to confirm it
     works, then it'll auto-start on every boot/logon from then on.
- **Don't want on-demand replies, just the daily push?** Skip `--serve`
  entirely and instead schedule `python -m app.run --send` (no `--serve`)
  as a one-shot Task Scheduler trigger at 07:30 on weekdays:
  ```powershell
  schtasks /create /tn "DailyMarketReport" /tr "python -m app.run --send" ^
    /sc weekly /d MON,TUE,WED,THU,FRI /st 07:30 /sd $(Get-Date -f MM/dd/yyyy)
  ```
  Lighter weight since nothing runs between sends, but you lose the
  message-the-bot-anytime feature from step 7.

### 9. Or: run it on GitHub Actions instead of your own PC (recommended if your PC sleeps)

Everything above needs your machine to be on at send time. `.github/workflows/daily-report.yml`
(already in this repo) runs the daily send on GitHub's free infrastructure
instead - no local machine required at all. One-time setup:

1. **Create a GitHub repo** (github.com → New repository). Private is
   recommended. Don't initialize it with a README/`.gitignore`/license -
   this project already has commits ready to push.
2. **Push this project:**
   ```bash
   git remote add origin https://github.com/<you>/<repo-name>.git
   git push -u origin main
   ```
   (`.env` is git-ignored and was never committed - your API keys stay
   local. Only `.env.example` - the template with no real values - is in
   the repo.)
3. **Add your secrets**: repo → Settings → Secrets and variables → Actions
   → New repository secret. Add these four (values from your local `.env`,
   typed directly into GitHub's UI - never share them anywhere else):
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
   - `FINNHUB_API_KEY`
   - `NEWSAPI_API_KEY`
4. **Test it**: repo → Actions tab → "Daily Market Intelligence Report" →
   "Run workflow" (this is the `workflow_dispatch` trigger, for on-demand
   manual runs) → confirm you get a Telegram message and the run succeeds.
5. From then on it fires automatically at 07:33 America/Los_Angeles (PDT)
   every day, including weekends - no PC, no open terminal, nothing to
   keep running.

**Known limitations** (see [Design notes](#design-notes--known-mvp-limitations)
below for details): scheduled runs aren't guaranteed to fire at the exact
minute (GitHub can delay under load), GitHub auto-disables scheduled
workflows after 60 days with no repo activity (re-enable from the Actions
tab, or push any small commit to reset the clock), and the cron time needs
a manual ±1 hour tweak around DST changes (mid-March, early November)
since GitHub cron is UTC-only. Report history (SQLite) persists across
runs via `actions/cache`, keyed off `data/reports.db`.

This workflow only powers the scheduled send - the on-demand Telegram
listener (step 7) still needs a long-running process, so it only works via
`--serve`/`--telegram-listen` on a machine you control, not via GitHub
Actions (which only runs on-demand for the duration of each job, not
continuously).

### 10. Run the tests

```bash
python -m pytest -q
```

All tests are pure/unit tests (no network calls, no credentials needed).

## Delivery options

| | Telegram (default) | Twilio WhatsApp |
|---|---|---|
| Cost | Free, unlimited | Free trial credit, then billed per message |
| Setup time | ~2 minutes, no approval | Requires a Twilio account; sandbox needs a one-time "join" message, production numbers need business approval |
| Message length | Up to ~4096 chars per message (your report will almost always fit in one message) | ~1600 chars per message (longer reports auto-split into multiple messages) |
| Config | `NOTIFICATION_PROVIDER=telegram`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | `NOTIFICATION_PROVIDER=twilio`, `WHATSAPP_NUMBER`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`; also `pip install twilio` |

To switch, just change `NOTIFICATION_PROVIDER` in `.env` - nothing else in
the codebase needs to change, since report generation only ever talks to the
`NotificationProvider` abstraction (`app/notifications/base.py`).

## Configuration reference (`.env`)

```env
DAILY_REPORT_ENABLED=true
DAILY_REPORT_TIME=07:30
TIMEZONE=America/Los_Angeles
WEEKDAYS_ONLY=true

NOTIFICATION_PROVIDER=telegram
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=

# Optional alternative (paid):
WHATSAPP_NUMBER=
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_WHATSAPP_FROM=whatsapp:+14155238886

MARKET_DATA_PROVIDER=finnhub
FINNHUB_API_KEY=
WATCHLIST=AAPL,MSFT,GOOGL,AMZN,NVDA,META,TSLA,AMD,AVGO,NFLX,...
MARKET_DISCOVERY_ENABLED=true
MARKET_DISCOVERY_COUNT=15
MARKET_DISCOVERY_MAX_WATCH_SLOTS=2

NEWS_PROVIDERS=finnhub,newsapi
NEWSAPI_API_KEY=

SCORE_WEIGHT_CATALYST=0.30
SCORE_WEIGHT_PRICE=0.15
SCORE_WEIGHT_VOLUME=0.15
SCORE_WEIGHT_NEWS=0.20
SCORE_WEIGHT_SECTOR=0.10
SCORE_WEIGHT_UPCOMING=0.10

DATABASE_PATH=data/reports.db
LOG_LEVEL=INFO
LOG_FILE=logs/app.log
```

To change the delivery time later, just edit `DAILY_REPORT_TIME`/`TIMEZONE`
in `.env` and restart the scheduler (or update the Task Scheduler trigger).

## Design notes / known MVP limitations

- **English-only:** every article, regardless of source or provider, is run
  through `app/news/language.py` (via `langdetect`) before it can appear in
  a report. NewsAPI is already queried with `language=en`, but Finnhub's
  general/company news isn't language-scoped, so this is a safety net
  applied to all providers rather than trusted per-provider. Very short
  text (under ~15 characters) is kept by default rather than guessed at,
  since detection is unreliable on a handful of words.
- **On-demand reports via Telegram:** with `NOTIFICATION_PROVIDER=telegram`,
  `--serve` (and standalone `--telegram-listen`) also run a long-polling
  listener (`app/notifications/telegram_listener.py`) - message the bot any
  time and it generates + delivers a fresh report immediately, independent
  of the schedule. Restricted to your configured `TELEGRAM_CHAT_ID` only;
  it refuses to start listening at all if that isn't set yet, so a stray
  bot token alone can't let a stranger trigger report generation.
- **Volume/unusual-volume detection:** Finnhub's free tier returns `403
  Forbidden` on `/stock/candle` (historical daily volume) - that endpoint is
  paid-plan-only. The app detects this on the first call, logs one warning
  explaining it, and stops retrying it for the rest of the run. Quotes,
  movers, earnings, and news are unaffected; only the `volume_strength`
  sub-score in "Stocks Worth Watching" falls back to a neutral default (3/10)
  instead of reflecting real volume. Swap in a provider that includes free
  volume data (e.g. Alpha Vantage, or a paid Finnhub plan) via
  `MarketDataProvider.get_volume()` if you want real volume signal.
- **Movers universe + whole-market discovery:** free-tier market data APIs
  (Finnhub included) don't expose a whole-market gainers/losers screener, so
  "Biggest Movers", "Top Stocks to Watch" and gainers/losers are always
  computed from your configured `WATCHLIST` - your tracked names (NVDA,
  TSLA, etc.) always show up there, regardless of what else moved that day.
  To still catch a stock that moves big *without* being on your list (e.g. a
  mid-cap spiking on a surprise catalyst), `app/market/discovery.py` queries
  Yahoo Finance's free, unauthenticated day-gainers/day-losers/most-active
  screeners each run. Discoveries get their own separate "🆕 Also worth
  noting today" callout in Biggest Movers rather than competing with your
  watchlist for the same slots. In "Stocks Worth Watching Today" they *can*
  win a slot on merit (a real 30% surprise mover is genuinely worth
  flagging), but `app/reports/selection.py` caps discovered names at
  `MARKET_DISCOVERY_MAX_WATCH_SLOTS` (default 2) out of 5, backfilling from
  extra discoveries only if there aren't enough watchlist candidates to fill
  the rest - so one huge outside mover can never fully crowd out your
  tracked names. This is an unofficial Yahoo endpoint (no API key, but not a
  guaranteed stable contract); if it ever breaks or gets rate-limited, the
  report just falls back to `WATCHLIST`-only movers (logged as a warning,
  never a crash). Disable discovery entirely with
  `MARKET_DISCOVERY_ENABLED=false` if you'd rather not rely on it.
- **Macro calendar:** the "Upcoming Catalysts" section includes real
  per-ticker earnings dates (from Finnhub) and the US jobs report (a fixed,
  always-correct rule: first Friday of the month). It deliberately does
  **not** guess at CPI/PPI/FOMC dates, since those require a dedicated
  economic-calendar API not included in this free-tier MVP - wire one in via
  a new method on `MarketDataProvider` when you're ready.
- **Modularity:** `MarketDataProvider`, `NewsProvider`, and
  `NotificationProvider` are all abstract interfaces (`app/market/provider.py`,
  `app/news/provider.py`, `app/notifications/base.py`). Add a new
  implementation (e.g. Slack, email, WhatsApp Cloud API) and register it in
  the relevant factory (`app/notifications/factory.py` for delivery) to swap
  providers later, without touching report generation, scoring, or scheduling.

## NEWS vs ANALYSIS vs SPECULATION

- **NEWS** - a fact from an article, always with a `Source:`.
- **ANALYSIS** - our interpretation connecting a news item to a price move
  (catalyst confidence: 🟢 confirmed / 🟡 likely / 🔴 none - see
  `app/news/analyzer.py`). Never fabricated: if nothing credible is found,
  the report explicitly says "No clear catalyst identified."
- **SPECULATION** - anything forward-looking (e.g. "🎯 Watch" notes) is
  phrased as something to monitor, never as a prediction.

The system never outputs "BUY X" / "SELL X". The "Stocks Worth Watching"
watch score is explicitly documented (in the message itself) as "how
interesting is this to monitor today" - not a return forecast.

## Future: paper trading

Not implemented yet, by design. The `WatchCandidate` model and
`ReportGenerator` already isolate "what to watch and why" from any
execution logic, so a `News -> Stock selection -> Signal -> Paper trade ->
Result` pipeline can be added later (e.g. an `app/trading/` package calling
a paper-trading broker API) without restructuring the intelligence layer.

## Querying report history

Everything is saved to `data/reports.db` via `app/storage/database.py`.
Useful starting points if you want to build a "what did it recommend last
Monday" query later:

```python
from app.storage.database import Database
db = Database("data/reports.db")
db.get_report_by_date("2026-08-03")
db.get_recurring_tickers(days=30)  # tickers that showed up repeatedly
```
