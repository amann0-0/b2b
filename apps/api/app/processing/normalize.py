"""Deterministic normalization utilities. Original values are always preserved."""
from __future__ import annotations

import re
import unicodedata
from typing import Any

URL_RE = re.compile(r"^https?://", re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_DIGITS = re.compile(r"\d")


def normalize_text(value: Any) -> str | None:
    """Trim whitespace and collapse internal whitespace."""
    if value is None:
        return None
    text = unicodedata.normalize("NFKC", str(value).strip()).lstrip("\ufeff")
    if not text:
        return None
    return WHITESPACE_RE.sub(" ", text)


def normalize_title_case(value: Any) -> str | None:
    text = normalize_text(value)
    if text is None:
        return None
    if text.isupper():
        return text.capitalize()
    return text.title() if text.islower() else text


def normalize_email(value: Any) -> str | None:
    text = normalize_text(value)
    if text is None:
        return None
    email = text.lower().replace("mailto:", "").strip()
    if not EMAIL_RE.match(email):
        return None
    local, domain = email.rsplit("@", 1)
    # Gmail-style dot handling for dedupe is done at dedupe layer; keep local intact here
    return f"{local}@{domain}"


def normalize_phone(value: Any) -> str | None:
    text = normalize_text(value)
    if text is None:
        return None
    digits = "".join(PHONE_DIGITS.findall(text))
    if len(digits) < 7 or len(digits) > 15:
        return None
    return digits


def normalize_url(value: Any) -> str | None:
    text = normalize_text(value)
    if text is None:
        return None
    url = text.strip().strip(".,;")
    if not url:
        return None
    if not URL_RE.match(url):
        url = "https://" + url
    return url


def extract_domain(url_or_domain: Any) -> str | None:
    text = normalize_text(url_or_domain)
    if text is None:
        return None
    if URL_RE.match(text):
        text = re.sub(r"^https?://", "", text)
    text = text.split("/")[0].split("?")[0].split("#")[0].strip()
    text = text.lstrip("www.")  # noqa: B005
    if not re.match(r"^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", text):
        return None
    return text.lower()


_COUNTRY_ALIASES = {
    "us": "USA", "usa": "USA", "united states": "USA", "united states of america": "USA",
    "america": "USA", "u.s.a.": "USA",
    "india": "India", "bharat": "India",
    "uk": "United Kingdom", "gb": "United Kingdom", "great britain": "United Kingdom",
    "united kingdom": "United Kingdom", "england": "United Kingdom",
    "uae": "United Arab Emirates", "united arab emirates": "United Arab Emirates",
    "de": "Germany", "germany": "Germany",
    "fr": "France", "france": "France",
    "ca": "Canada", "canada": "Canada",
    "au": "Australia", "australia": "Australia",
    "jp": "Japan", "japan": "Japan",
    "sg": "Singapore", "singapore": "Singapore",
    "nl": "Netherlands", "netherlands": "Netherlands",
}


def normalize_country(value: Any) -> str | None:
    text = normalize_text(value)
    if text is None:
        return None
    low = text.lower().strip().strip(".,")
    return _COUNTRY_ALIASES.get(low, text)


_STATE_ALIASES = {
    "ny": "New York", "new york": "New York", "ny state": "New York",
    "ca": "California", "california": "California", "calif": "California",
    "tx": "Texas", "texas": "Texas",
    "fl": "Florida", "florida": "Florida",
    "il": "Illinois", "illinois": "Illinois",
    "wa": "Washington", "washington": "Washington",
    "ma": "Massachusetts", "massachusetts": "Massachusetts",
    "nj": "New Jersey", "new jersey": "New Jersey",
    "oh": "Ohio", "ohio": "Ohio",
    "ga": "Georgia", "georgia": "Georgia",
    "pa": "Pennsylvania", "pennsylvania": "Pennsylvania",
    "mi": "Michigan", "michigan": "Michigan",
    "nc": "North Carolina", "north carolina": "North Carolina",
    "az": "Arizona", "arizona": "Arizona",
    "co": "Colorado", "colorado": "Colorado",
}


def normalize_state(value: Any) -> str | None:
    text = normalize_text(value)
    if text is None:
        return None
    low = text.lower().strip().strip(".,")
    return _STATE_ALIASES.get(low, text)


def normalize_date(value: Any) -> str | None:
    text = normalize_text(value)
    if text is None:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%Y/%m/%d", "%b %d, %Y", "%B %d, %Y"):
        try:
            from datetime import datetime

            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return text


def normalize_currency(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = normalize_text(value)
    if text is None:
        return None
    cleaned = re.sub(r"[^0-9.\-]", "", text)
    if not cleaned or cleaned in (".", "-"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def normalize_domain(value: Any) -> str | None:
    return extract_domain(value)


def normalize_field(field: str, value: Any) -> Any:
    """Apply field-aware normalization based on the schema field name."""
    low = field.lower()
    if "email" in low:
        return normalize_email(value)
    if "phone" in low or low in ("mobile", "tel", "telephone"):
        return normalize_phone(value)
    if "url" in low or "website" in low or "site" in low:
        return normalize_url(value)
    if "domain" in low:
        return normalize_domain(value)
    if "country" in low:
        return normalize_country(value)
    if "state" in low or "province" in low:
        return normalize_state(value)
    if "date" in low:
        return normalize_date(value)
    if "price" in low or "amount" in low or "revenue" in low or "budget" in low or "cost" in low:
        return normalize_currency(value)
    if isinstance(value, str):
        return normalize_text(value)
    return value


def normalize_record(data: dict[str, Any], columns: list[str]) -> dict[str, Any]:
    """Return {field: normalized_value} while keeping original values intact."""
    result: dict[str, Any] = {}
    for field in columns:
        raw = data.get(field)
        normalized = normalize_field(field, raw)
        result[field] = normalized
    return result


def field_is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return len(value) > 0
    return True
