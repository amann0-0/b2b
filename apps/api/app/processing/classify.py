"""Business / industry / paid / risk classification (deterministic-first, AI-assisted)."""
from __future__ import annotations

import logging
from typing import Any

from app.models.enums import BusinessType, PaidStatus, RiskLevel
from app.processing.website import WebsiteCheckResult

log = logging.getLogger(__name__)

# Default configurable industry taxonomy
DEFAULT_INDUSTRY_TAXONOMY: dict[str, list[str]] = {
    "Technology": ["SaaS", "Cybersecurity", "AI", "Cloud", "IT Services", "Software Development"],
    "Healthcare": ["Clinics", "Medical Devices", "Healthcare Software", "Pharmaceuticals"],
    "Finance": ["Banking", "Insurance", "Accounting", "Investments", "Fintech"],
    "E-commerce": ["Retail", "Marketplaces", "Online Stores"],
    "Marketing": ["Digital Agency", "SEO", "Advertising", "Content Marketing"],
    "Education": ["Schools", "Online Courses", "Tutoring", "Corporate Training"],
    "Real Estate": ["Brokerage", "Property Management", "Construction"],
    "Professional Services": ["Legal", "Consulting", "Recruiting", "Accounting"],
    "Manufacturing": ["Industrial", "Consumer Goods", "Electronics"],
    "Logistics": ["Freight", "Shipping", "Warehousing"],
    "Hospitality": ["Hotels", "Restaurants", "Travel"],
    "Other": ["General"],
}

_RISK_CATEGORY_KEYWORDS = {
    "gambling": ["gambling", "casino", "betting", "sportsbook", "slot", "poker"],
    "adult_content": ["adult", "porn", "xxx", "escort", "cam site", "nude"],
    "illegal_drugs": ["buy drugs", "illegal drug", "pharmacy without prescription", "steroids"],
    "malware": ["malware", "exploit", "shell", "ransomware", "crack", "keygen"],
    "phishing": ["phishing", "verify your account", "unusual login", "claim your prize"],
    "fraud_scam": ["make money fast", "get rich quick", "pyramid", "ponzi", "guaranteed returns"],
    "prohibited_finance": ["money laundering", "offshore accounts", "unlicensed lending"],
}

DEFAULT_RISK_CATEGORIES: dict[str, dict[str, Any]] = {
    name: {"keywords": keywords, "default_level": "HIGH_RISK"}
    for name, keywords in _RISK_CATEGORY_KEYWORDS.items()
}


def _contains(text: str, keywords: list[str]) -> bool:
    low = (text or "").lower()
    return any(k in low for k in keywords)


def classify_business(
    site: WebsiteCheckResult | None,
    page_text: str,
    ai: dict[str, Any] | None,
) -> dict[str, Any]:
    """Deterministic signals first; AI used when provided by the pipeline."""
    if site is not None and not site.reachable and site.error:
        return {
            "business_type": BusinessType.INACTIVE.value,
            "confidence": 0.9,
            "method": "site_unreachable",
            "evidence": f"website unreachable: {site.error}",
        }
    if site is not None and (site.status_code or 0) >= 400:
        return {
            "business_type": BusinessType.INACTIVE.value,
            "confidence": 0.85,
            "method": "http_status",
            "evidence": f"HTTP status {site.status_code}",
        }

    text = (page_text or "").lower()

    deterministic_rules = [
        ("government", ["government", "municipal", "department of", ".gov"]),
        ("educational", [".edu", "university", "college", "school.ac", "edu."]),
        ("nonprofit", ["nonprofit", "non-profit", "charity", "foundation", "donate"]),
        ("marketplace", ["marketplace", "shop", "store", "e-commerce", "cart", "checkout"]),
        ("blog_media", ["blog", "news", "magazine", "journal", "articles"]),
        ("directory", ["directory", "listings", "find a ", "yellow pages"]),
        ("business", ["company", "inc.", "llc", "ltd", "corp", "we provide", "our clients", "b2b"]),
    ]
    for btype, keywords in deterministic_rules:
        if _contains(text, keywords):
            return {
                "business_type": btype,
                "confidence": 0.8,
                "method": "deterministic_keywords",
                "evidence": f"matched signals: {keywords[:3]}",
            }

    if ai and "business_type" in ai:
        return {
            "business_type": ai["business_type"],
            "confidence": float(ai.get("confidence", 0.5)),
            "method": "ai",
            "evidence": ai.get("explanation", "AI classification"),
        }

    if not page_text and site is not None and site.reachable:
        return {
            "business_type": BusinessType.UNKNOWN.value,
            "confidence": 0.3,
            "method": "insufficient_evidence",
            "evidence": "page reachable but no text extracted",
        }

    return {
        "business_type": BusinessType.UNKNOWN.value,
        "confidence": 0.3,
        "method": "insufficient_evidence",
        "evidence": "no classification signals found",
    }


def classify_industry(
    text: str,
    ai: dict[str, Any] | None,
    taxonomy: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    tax = taxonomy or DEFAULT_INDUSTRY_TAXONOMY
    low = text.lower()
    # Deterministic: check leaf labels + category keywords
    hits: list[tuple] = []
    for category, leaves in tax.items():
        for leaf in leaves:
            if leaf.lower() in low:
                hits.append((category, leaf, 3))
        for keyword in _category_keywords(category):
            if keyword in low:
                hits.append((category, None, 2))
    if hits:
        category, leaf, score = max(hits, key=lambda h: h[2])
        return {
            "industry": leaf or category,
            "category": category,
            "confidence": min(0.9, 0.5 + score * 0.1),
            "method": "deterministic_taxonomy",
            "evidence": f"matched: {category}/{leaf}",
        }

    if ai and "industry" in ai and ai.get("industry") != "UNKNOWN":
        category = ai.get("industry_category", "Other")
        return {
            "industry": ai["industry"],
            "category": category,
            "confidence": float(ai.get("confidence", 0.5)),
            "method": "ai",
            "evidence": ai.get("explanation", "AI industry classification"),
        }
    return {
        "industry": "UNKNOWN",
        "category": "Other",
        "confidence": 0.2,
        "method": "insufficient_evidence",
        "evidence": "no industry signals",
    }


def _category_keywords(category: str) -> list[str]:
    mapping = {
        "Technology": ["software", "saas", "cloud", "cyber", "tech", "api", "platform"],
        "Healthcare": ["health", "clinic", "medical", "care"],
        "Finance": ["finance", "bank", "insurance", "invest", "accounting"],
        "E-commerce": ["shop", "store", "product", "cart"],
        "Marketing": ["marketing", "advertising", "seo"],
        "Education": ["learn", "course", "training", "education"],
        "Real Estate": ["real estate", "property", "realty"],
        "Professional Services": ["consult", "legal", "law", "services"],
        "Manufacturing": ["manufacturing", "factory", "industrial"],
        "Logistics": ["logistics", "shipping", "freight"],
        "Hospitality": ["hotel", "restaurant", "travel", "stay"],
    }
    return mapping.get(category, [])


def classify_paid(
    page_text: str,
    site: WebsiteCheckResult | None,
    ai: dict[str, Any] | None,
) -> dict[str, Any]:
    text = (page_text or "").lower()
    paid_signals = {
        PaidStatus.PAID_CONFIRMED.value: [
            "checkout", "add to cart", "purchase", "buy now", "subscription", "subscribe",
            "plans & pricing", "pricing", "order now", "pay now", "per month", "annual",
            "price", "shop now", "cart",
        ],
        PaidStatus.PAID_LIKELY.value: [
            "packages", "book a call", "get a quote", "quote", "consultation", "request a demo",
            "services", "our work", "portfolio",
        ],
        PaidStatus.FREEMIUM.value: ["free trial", "free plan", "freemium", "free tier", "start free"],
        PaidStatus.FREE.value: ["open source", "free to use", "no charge", "free forever"],
    }
    for status, keywords in paid_signals.items():
        if _contains(text, keywords):
            return {
                "paid_status": status,
                "confidence": 0.8 if status == PaidStatus.PAID_CONFIRMED.value else 0.65,
                "method": "deterministic_keywords",
                "evidence": f"matched: {keywords[:4]}",
            }

    if ai and "paid_status" in ai and ai.get("paid_status") != "UNKNOWN":
        return {
            "paid_status": ai["paid_status"],
            "confidence": float(ai.get("confidence", 0.5)),
            "method": "ai",
            "evidence": ai.get("explanation", "AI paid-status classification"),
        }
    return {
        "paid_status": PaidStatus.UNKNOWN.value,
        "confidence": 0.2,
        "method": "insufficient_evidence",
        "evidence": "no paid/commercial signals found",
    }


def classify_risk(
    page_text: str,
    site: WebsiteCheckResult | None,
    ai: dict[str, Any] | None,
    categories: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cats = categories or DEFAULT_RISK_CATEGORIES
    text = (page_text or "").lower()
    for name, config in cats.items():
        keywords = config.get("keywords", [])
        if _contains(text, keywords):
            level = config.get("default_level", RiskLevel.HIGH_RISK.value)
            return {
                "risk_level": level,
                "risk_category": name,
                "confidence": 0.85,
                "method": "deterministic_keywords",
                "evidence": f"matched risk category: {name}",
            }
    if ai and "risk_level" in ai:
        return {
            "risk_level": ai["risk_level"],
            "risk_category": ai.get("risk_category", "none"),
            "confidence": float(ai.get("confidence", 0.5)),
            "method": "ai",
            "evidence": ai.get("explanation", "AI risk classification"),
        }
    return {
        "risk_level": RiskLevel.LOW_RISK.value,
        "risk_category": "none",
        "confidence": 0.5,
        "method": "no_signals",
        "evidence": "no risk signals detected",
    }


def build_classification_prompt(record_text: str, domain: str | None) -> str:
    return (
        f"Analyze the following business website content and classify it.\n\n"
        f"Domain: {domain or 'unknown'}\n\n"
        f"Website text sample:\n{record_text[:3500]}\n\n"
        "Provide a JSON object with keys: business_type, industry, industry_category, "
        "paid_status, risk_level, risk_category, confidence, explanation."
    )


CLASSIFICATION_SCHEMA = {
    "type": "object",
    "properties": {
        "business_type": {"type": "string"},
        "industry": {"type": "string"},
        "industry_category": {"type": "string"},
        "paid_status": {"type": "string"},
        "risk_level": {"type": "string"},
        "risk_category": {"type": "string"},
        "confidence": {"type": "number"},
        "explanation": {"type": "string"},
    },
    "required": [
        "business_type", "industry", "industry_category", "paid_status",
        "risk_level", "risk_category", "confidence", "explanation",
    ],
}
