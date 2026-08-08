"""Classify and rank technology/AI news into the report's Top-5 Tech News
and AI Watch sections."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Dict, List

from app.models import AIDevelopment, NewsArticle, TechStory
from app.news.provider import is_primary_source

CATEGORY_KEYWORDS: Dict[str, tuple] = {
    "Artificial Intelligence": ("artificial intelligence", " ai ", "openai", "chatgpt", "anthropic", "claude", "gemini", "deepmind", "llm"),
    "AI Agents": ("ai agent", "agentic", "autonomous agent", "copilot"),
    "Semiconductors": ("chip", "semiconductor", "foundry", "gpu", "tsmc", "nvidia", "amd", "intel", "asml"),
    "Cloud Computing": ("cloud", "aws", "azure", "google cloud", "data center", "datacenter"),
    "Cybersecurity": ("cybersecurity", "breach", "hack", "ransomware", "vulnerability", "zero-day"),
    "Big Tech": ("apple", "microsoft", "google", "amazon", "meta", "alphabet"),
    "Robotics": ("robot", "robotics", "humanoid"),
    "Autonomous Vehicles": ("self-driving", "autonomous vehicle", "robotaxi", "waymo", "fsd"),
    "Developer Tools": ("developer tool", "github", "ide", "coding assistant", "api platform"),
    "Databases": ("database", "sql", "vector database", "data warehouse"),
    "Enterprise Software": ("enterprise software", "saas", "erp", "crm platform"),
    "Consumer Technology": ("smartphone", "wearable", "consumer tech", "gadget"),
    "Startups": ("startup", "seed round", "series a", "series b", "series c", "funding round"),
    "M&A": ("acquisition", "acquire", "merger", "buyout"),
    "Product Launches": ("unveil", "launch", "announces new", "release"),
    "Regulation": ("antitrust", "regulatory", "regulation", "ban", "lawsuit", "fine"),
}

TICKER_HINTS: Dict[str, str] = {
    "apple": "AAPL", "microsoft": "MSFT", "google": "GOOGL", "alphabet": "GOOGL",
    "amazon": "AMZN", "nvidia": "NVDA", "meta": "META", "tesla": "TSLA",
    "amd": "AMD", "intel": "INTC", "qualcomm": "QCOM", "broadcom": "AVGO",
    "openai": "Private", "anthropic": "Private", "salesforce": "CRM",
    "oracle": "ORCL", "adobe": "ADBE", "palantir": "PLTR", "servicenow": "NOW",
    "crowdstrike": "CRWD", "palo alto networks": "PANW", "ibm": "IBM",
    "uber": "UBER", "arm": "ARM", "micron": "MU", "snowflake": "SNOW",
}


def classify_category(article: NewsArticle) -> str:
    haystack = f" {article.headline.lower()} {article.summary.lower()} "
    best_category, best_hits = "General", 0
    for category, keywords in CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in haystack)
        if hits > best_hits:
            best_category, best_hits = category, hits
    return best_category


def extract_companies(article: NewsArticle) -> List[str]:
    haystack = f" {article.headline.lower()} {article.summary.lower()} "
    found = []
    for name, ticker in TICKER_HINTS.items():
        if name in haystack:
            label = f"{name.title()} ({ticker})" if ticker != "Private" else f"{name.title()} (private)"
            found.append(label)
    return found or ["Not specified"]


def _recency_score(article: NewsArticle) -> float:
    age_hours = (datetime.now(timezone.utc) - article.published_at).total_seconds() / 3600
    return max(0.0, 24 - age_hours)


def _story_score(article: NewsArticle, keyword_hits: int) -> float:
    score = _recency_score(article) + keyword_hits * 5
    if is_primary_source(article.source):
        score += 10
    return score


def rank_tech_stories(articles: List[NewsArticle], limit: int = 5) -> List[TechStory]:
    scored = []
    for article in articles:
        category = classify_category(article)
        haystack = f" {article.headline.lower()} {article.summary.lower()} "
        hits = sum(
            1 for kws in CATEGORY_KEYWORDS.values() for kw in kws if kw in haystack
        )
        scored.append((_story_score(article, hits), article, category))

    scored.sort(key=lambda t: t[0], reverse=True)

    stories = []
    for _, article, category in scored[:limit]:
        companies = extract_companies(article)
        stories.append(
            TechStory(
                headline=article.headline,
                what_happened=article.summary or article.headline,
                why_it_matters=f"Relevant to the {category} space and its publicly traded players.",
                companies=companies,
                stock_relevance=(
                    "Directly affects publicly traded companies named above."
                    if companies != ["Not specified"]
                    else "No specific publicly traded company identified in this story."
                ),
                source=article.source,
                url=article.url,
                published_at=article.published_at,
                category=category,
            )
        )
    return stories


def extract_ai_developments(articles: List[NewsArticle], limit: int = 3) -> List[AIDevelopment]:
    ai_articles = [a for a in articles if classify_category(a) in ("Artificial Intelligence", "AI Agents")]
    pool = ai_articles or articles
    scored = sorted(pool, key=_recency_score, reverse=True)[:limit]

    developments = []
    for article in scored:
        companies = extract_companies(article)
        developments.append(
            AIDevelopment(
                headline=article.headline,
                what_happened=article.summary or article.headline,
                who_is_involved=", ".join(companies),
                why_it_matters="Signals a shift in AI capability, adoption, or competitive positioning worth tracking.",
                beneficiaries=companies if companies != ["Not specified"] else [],
                at_risk=[],
                source=article.source,
                url=article.url,
                published_at=article.published_at,
            )
        )
    return developments
