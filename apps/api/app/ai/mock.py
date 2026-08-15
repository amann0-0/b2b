"""Deterministic mock AI provider for local development & the demo.

CLEARLY LABELED: this is NOT real AI. It applies keyword heuristics to the
prompt text so local demos behave sensibly without any external API. Swap to
OpenAI/Anthropic via AI_PROVIDER env to use real models.
"""
from __future__ import annotations

import json
from typing import Any

from app.ai.base import AIProvider, AIResult

_RISK_KEYWORDS = {
    "HIGH_RISK": ["gambling", "casino", "betting", "adult", "porn", "xxx", "illegal drug",
                  "pharmacy", "phishing", "malware", "crack", "hack", "counterfeit", "escort"],
    "MEDIUM_RISK": ["crypto", "bitcoin", "vape", "tobacco", "payday", "loan", "proxy",
                    "vpn", "sportsbook"],
}

_RISK_CATEGORY_MAP = {
    "gambling": "gambling", "casino": "gambling", "betting": "gambling", "sportsbook": "gambling",
    "adult": "adult_content", "porn": "adult_content", "xxx": "adult_content", "escort": "adult_content",
    "illegal drug": "illegal_drugs", "pharmacy": "illegal_drugs",
    "malware": "malware", "crack": "malware", "hack": "malware",
    "phishing": "phishing", "counterfeit": "fraud_scam",
}

_PAID_KEYWORDS = {
    "PAID_CONFIRMED": ["checkout", "cart", "purchase", "buy now", "add to cart", "price $",
                       "subscription", "subscribe", "monthly", "annually", "plans & pricing",
                       "pricing", "order now", "$19", "$29", "$49", "$99", "per month"],
    "PAID_LIKELY": ["pricing page", "packages", "services", "book a call", "get a quote",
                    "quote", "consultation", "estimate"],
    "FREEMIUM": ["free trial", "free plan", "freemium", "free tier"],
    "FREE": ["free", "no charge", "open source", "free to use"],
}

_BUSINESS_KEYWORDS = {
    "business": ["company", "inc", "llc", "corp", "ltd", "we provide", "our services",
                 "our clients", "solutions", "b2b", "enterprise"],
    "nonprofit": ["nonprofit", "non-profit", "charity", "foundation", "donate", "501c3"],
    "government": ["government", "municipal", "state of", "department of", "official"],
    "educational": ["university", "college", "school", "academy", "education"],
    "marketplace": ["marketplace", "shop", "store", "e-commerce", "shop now", "products"],
    "blog_media": ["blog", "news", "magazine", "articles", "journal"],
    "directory": ["directory", "listings", "yellow pages", "find a"],
}


def _score(text: str, keywords: list[str]) -> int:
    low = text.lower()
    return sum(1 for k in keywords if k in low)


def _classify(content: str) -> dict[str, Any]:
    out: dict[str, Any] = {"mock": True, "source": "deterministic-mock"}

    best = "UNKNOWN"
    best_score = 0
    for label, keywords in _BUSINESS_KEYWORDS.items():
        s = _score(content, keywords)
        if s > best_score:
            best, best_score = label, s
    out["business_type"] = best if best_score > 0 else "UNKNOWN"

    best_paid = "UNKNOWN"
    best_score = 0
    for label, keywords in _PAID_KEYWORDS.items():
        s = _score(content, keywords)
        if s > best_score:
            best_paid, best_score = label, s
    out["paid_status"] = best_paid

    best_risk = "LOW_RISK"
    risk_category = "none"
    for label, keywords in _RISK_KEYWORDS.items():
        for keyword in keywords:
            if keyword in (content or "").lower():
                best_risk = label
                risk_category = _RISK_CATEGORY_MAP.get(keyword, "unspecified")
                break
        if best_risk != "LOW_RISK":
            break
    out["risk_level"] = best_risk
    out["risk_category"] = risk_category

    industry_hints = {
        "SaaS": ["software", "saas", "cloud", "platform", "app", "api"],
        "IT Services": ["it services", "managed it", "it consulting", "cyber security", "security"],
        "E-commerce": ["shop", "store", "products", "e-commerce", "cart"],
        "Healthcare": ["clinic", "medical", "health", "care", "hospital", "dentist"],
        "Finance": ["finance", "bank", "insurance", "accounting", "tax", "invest"],
        "Marketing": ["marketing", "advertising", "seo", "digital agency"],
        "Real Estate": ["real estate", "property", "realtor", "apartments"],
        "Education": ["tutoring", "course", "training", "learn", "education"],
    }
    for ind, keywords in industry_hints.items():
        if _score(content, keywords) > 0:
            out["industry"] = ind
            break
    else:
        out["industry"] = "UNKNOWN"

    # Confidence heuristics
    signals = sum(
        1
        for keywords in list(_BUSINESS_KEYWORDS.values()) + list(_PAID_KEYWORDS.values()) + list(_RISK_KEYWORDS.values())
        if any(k in content.lower() for k in keywords)
    )
    out["confidence"] = min(0.95, 0.3 + signals * 0.12)
    out["evidence_snippet"] = _find_evidence(content)
    out["explanation"] = "Deterministic mock classification based on keyword signals (local demo only)."
    return out


def _find_evidence(content: str) -> str:
    low = content.lower()
    for marker in ("pricing", "checkout", "subscribe", "buy now", "donate", "gambling",
                   "company", "services", "cart"):
        idx = low.find(marker)
        if idx >= 0:
            start = max(0, idx - 60)
            return content[start : idx + 90].strip()
    return content[:200].strip()


class DeterministicMockProvider(AIProvider):
    name = "mock"
    model = "deterministic-mock-v1"

    async def classify(
        self,
        *,
        prompt: str,
        system: str,
        json_schema: dict[str, Any],
        prompt_version: str,
        temperature: float = 0.0,
    ) -> AIResult:
        parsed = _classify(prompt)
        return AIResult(
            content=parsed,
            raw=json.dumps(parsed),
            provider=self.name,
            model=self.model,
            prompt_version=prompt_version,
            confidence=parsed.get("confidence", 0.0),
            tokens_in=0,
            tokens_out=0,
            estimated_cost_usd=0.0,
        )


def _cached_provider() -> AIProvider:
    return DeterministicMockProvider()
