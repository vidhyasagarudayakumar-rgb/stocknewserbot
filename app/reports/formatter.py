"""Render a ReportData object into the WhatsApp-ready text message."""
from __future__ import annotations

from datetime import date

from app.models import Confidence, ReportData

DIVIDER = "━━━━━━━━━━━━━━━━━━"

IMPACT_EMOJI = {"bullish": "🟢 Bullish", "bearish": "🔴 Bearish", "mixed": "🟡 Mixed/uncertain"}
CONFIDENCE_EMOJI = {Confidence.CONFIRMED: "🟢", Confidence.LIKELY: "🟡", Confidence.NONE: "🔴"}


def _fmt_pct(value: float) -> str:
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.2f}%"


def _tag(ticker: str, report: ReportData) -> str:
    """🆕 marks a ticker discovered from today's whole-market movers that
    isn't on your configured WATCHLIST."""
    return " 🆕" if ticker in report.discovered_tickers else ""


def _section_top_stocks(report: ReportData) -> str:
    lines = ["🔥 TOP STOCKS TO WATCH", ""]
    for i, s in enumerate(report.top_stocks, start=1):
        lines.append(f"{i}. {s.ticker}{_tag(s.ticker, report)} — {s.company}")
        lines.append(f"Move: {_fmt_pct(s.quote.percent_change)}")
        lines.append(f"Why it matters ({CONFIDENCE_EMOJI[s.catalyst.confidence]} {s.catalyst.confidence.value}):")
        for b in s.bullets:
            lines.append(f"• {b}")
        lines.append("")
        lines.append("🎯 Watch:")
        lines.append(s.watch_note)
        lines.append("")
    return "\n".join(lines).rstrip()


def _section_movers(report: ReportData) -> str:
    lines = ["📈 BIGGEST MOVERS", "", "🟢 Top Gainers"]
    if report.gainers:
        for q in report.gainers:
            reason = report.mover_reasons.get(q.ticker, "No clear catalyst identified.")
            lines.append(f"• {q.ticker} {_fmt_pct(q.percent_change)} — {reason}")
    else:
        lines.append("• No significant gainers in the watched universe today.")
    lines.append("")
    lines.append("🔴 Top Losers")
    if report.losers:
        for q in report.losers:
            reason = report.mover_reasons.get(q.ticker, "No clear catalyst identified.")
            lines.append(f"• {q.ticker} {_fmt_pct(q.percent_change)} — {reason}")
    else:
        lines.append("• No significant losers in the watched universe today.")

    if report.discovered_movers:
        lines.append("")
        lines.append("🆕 Also worth noting today (not on your watchlist)")
        for q in report.discovered_movers:
            reason = report.mover_reasons.get(q.ticker, "No clear catalyst identified.")
            lines.append(f"• {q.ticker} {_fmt_pct(q.percent_change)} — {reason}")

    return "\n".join(lines)


def _section_macro(report: ReportData) -> str:
    lines = ["🚨 MARKET-MOVING NEWS", ""]
    if not report.macro_events:
        lines.append("No major macro/market-moving events identified in the last 36 hours.")
        return "\n".join(lines)
    for m in report.macro_events:
        lines.append(f"EVENT: {m.headline}")
        lines.append(f"WHY IT MATTERS: {m.why_it_matters}")
        lines.append(f"MARKET IMPACT: {IMPACT_EMOJI.get(m.impact, '🟡 Mixed/uncertain')}")
        lines.append(f"Source: {m.source}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _section_tech(report: ReportData) -> str:
    lines = ["💻 TOP 5 TECH NEWS", ""]
    if not report.tech_stories:
        lines.append("No qualifying tech stories found today.")
        return "\n".join(lines)
    for i, t in enumerate(report.tech_stories, start=1):
        lines.append(f"💻 #{i} — {t.headline}")
        lines.append(f"What happened: {t.what_happened}")
        lines.append(f"Why the tech industry should care: {t.why_it_matters}")
        lines.append(f"Companies affected: {', '.join(t.companies)}")
        lines.append(f"Stock relevance: {t.stock_relevance}")
        lines.append(f"Source: {t.url or t.source}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _section_ai(report: ReportData) -> str:
    lines = ["🧠 AI WATCH", ""]
    if not report.ai_developments:
        lines.append("No major AI developments identified today.")
        return "\n".join(lines)
    for a in report.ai_developments:
        lines.append(f"• {a.headline}")
        lines.append(f"  What happened: {a.what_happened}")
        lines.append(f"  Who is involved: {a.who_is_involved or 'Not specified'}")
        lines.append(f"  Why it matters: {a.why_it_matters}")
        lines.append(f"  Could benefit: {', '.join(a.beneficiaries) or 'Not specified'}")
        lines.append(f"  Could be at risk: {', '.join(a.at_risk) or 'Not specified'}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _section_watchlist(report: ReportData) -> str:
    lines = ["🎯 STOCKS WORTH WATCHING TODAY", "", "(Not buy recommendations - deserve attention today.)", ""]
    if not report.watch_candidates:
        lines.append("No standout candidates identified today.")
        return "\n".join(lines)
    for i, c in enumerate(report.watch_candidates, start=1):
        lines.append(f"{i}. {c.ticker}{_tag(c.ticker, report)} — {c.company}")
        lines.append(f"🔥 Catalyst: {CONFIDENCE_EMOJI[c.catalyst.confidence]} {c.catalyst.label}")
        lines.append(f"📊 Current move: {_fmt_pct(c.quote.percent_change)}")
        lines.append(f"📰 News: {c.news_summary}")
        lines.append(f"🎯 Why watch: score {c.score.overall}/10 "
                      f"(catalyst {c.score.catalyst_strength}, volume {c.score.volume_strength}, "
                      f"news {c.score.news_importance})")
        lines.append(f"⚠️ Risk: {c.risk}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _section_upcoming(report: ReportData) -> str:
    lines = ["📅 UPCOMING CATALYSTS", ""]
    if not report.upcoming_catalysts:
        lines.append("No known scheduled catalysts in the next 7 days for the watched universe.")
        return "\n".join(lines)
    for u in report.upcoming_catalysts:
        est = " (estimated)" if u.is_estimated else ""
        lines.append(f"{u.date} — {u.event}{est}")
        lines.append(f"Potentially affected: {', '.join(u.affected_tickers)}")
        lines.append(f"Why it matters: {u.why_it_matters}")
        lines.append("")
    return "\n".join(lines).rstrip()


def _section_summary(report: ReportData) -> str:
    s = report.summary
    lines = [
        "🧩 THE ONE-MINUTE SUMMARY", "",
        "TODAY'S MARKET IN ONE MINUTE",
        f"📈 Market bias: {s.market_bias}",
        f"🔥 Biggest stock to watch: {s.biggest_stock}",
        f"💻 Biggest tech story: {s.biggest_tech_story}",
        f"🚨 Biggest risk: {s.biggest_risk}",
        f"🎯 Most important catalyst: {s.most_important_catalyst}",
        "👀 My watchlist:",
    ]
    for i, t in enumerate(s.watchlist, start=1):
        lines.append(f"{i}. {t}")
    return "\n".join(lines)


def format_whatsapp(report: ReportData) -> str:
    try:
        d = date.fromisoformat(report.report_date)
        display_date = f"{d.strftime('%B')} {d.day}, {d.year}"
    except ValueError:
        display_date = report.report_date

    header = (
        f"{DIVIDER}\n"
        f"📊 DAILY MARKET INTELLIGENCE\n"
        f"📅 {display_date}\n"
        f"Good morning. Here are today's most important market + technology developments."
    )

    sections = [
        header,
        _section_top_stocks(report),
        _section_movers(report),
        _section_macro(report),
        _section_tech(report),
        _section_ai(report),
        _section_watchlist(report),
        _section_upcoming(report),
        _section_summary(report),
    ]

    return f"\n{DIVIDER}\n".join(s for s in sections if s).strip()
