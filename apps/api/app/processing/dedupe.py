"""Deduplication: exact and normalized duplicate detection."""
from __future__ import annotations

import re


def _norm_email(value: str) -> str | None:
    value = value.strip().lower().replace("mailto:", "")
    if not value or "@" not in value:
        return None
    local, domain = value.rsplit("@", 1)
    # Gmail dot/plus normalization is a common BPO dedupe rule
    if domain in ("gmail.com", "googlemail.com"):
        local = local.split("+")[0].replace(".", "")
    return f"{local}@{domain}"


def _norm_domain(value: str) -> str | None:
    value = value.strip().lower()
    value = re.sub(r"^https?://", "", value)
    value = value.split("/")[0].split("?")[0].split("#")[0]
    value = value.lstrip("www.")  # noqa: B005
    if "." not in value:
        return None
    return value


def _norm_phone(value: str) -> str | None:
    digits = re.sub(r"\D", "", value)
    return digits if len(digits) >= 7 else None


def _norm_company(value: str) -> str:
    text = re.sub(r"\s+", " ", value.strip().lower())
    text = re.sub(r"(inc|llc|ltd|corp|corporation|gmbh|pvt|private limited|co|company)\.?$", "", text)
    return text.strip().strip(".,")


def _extract_keys(record: dict, keys: list[str], normalized: dict) -> list[str | None]:
    out: list[str | None] = []
    for key in keys:
        raw = record.get(key)
        if raw is None and key in normalized:
            raw = normalized[key]
        if raw is None or not str(raw).strip():
            out.append(None)
            continue
        low_key = key.lower()
        if "email" in low_key:
            out.append(_norm_email(str(raw)))
        elif "domain" in low_key or "website" in low_key or "url" in low_key:
            out.append(_norm_domain(str(raw)))
        elif "phone" in low_key or "tel" in low_key:
            out.append(_norm_phone(str(raw)))
        elif "company" in low_key or "name" in low_key:
            out.append(_norm_company(str(raw)))
        else:
            out.append(str(raw).strip().lower())
    return out


def composite_key(parts: list[str | None]) -> str | None:
    if not parts or any(p is None or p == "" for p in parts):
        return None
    return "|".join(parts)


class DedupIndex:
    """Builds an in-memory index of seen keys for a dataset batch."""

    def __init__(self, keys: list[str]) -> None:
        self.keys = keys
        self.seen: dict[str, tuple[str, str]] = {}
        self.sample_original: dict[str, str] = {}

    def check(
        self, record: dict, normalized: dict, row_number: int
    ) -> tuple[str | None, str | None, float]:
        """Return (duplicate_key, reason, confidence) or (None, None, 0)."""
        key_values = _extract_keys(record, self.keys, normalized)
        key = composite_key(key_values)

        # Exact match on normalized composite key
        if key is not None:
            if key in self.seen:
                orig_id, orig_row = self.seen[key]
                confidence = 0.98 if self._is_exact(key_values) else 0.90
                return orig_id, f"duplicate on key {self.keys}", confidence
            self.seen[key] = (key, str(row_number))

        # Normalized match on a single email/domain/phone key (fuzzy-ish).
        # Component keys are indexed even when the composite is incomplete.
        for i, k in enumerate(key_values):
            if k is None:
                continue
            lookup = f"{self.keys[i]}::{k}"
            if lookup in self.seen:
                orig_id, orig_row = self.seen[lookup]
                return orig_id, f"normalized duplicate on {self.keys[i]}", 0.85

        for i, k in enumerate(key_values):
            if k is not None:
                self.seen.setdefault(f"{self.keys[i]}::{k}", (key or lookup, str(row_number)))
        return None, None, 0.0

    @staticmethod
    def _is_exact(key_values: list[str | None]) -> bool:
        return all(k is not None for k in key_values)


def normalize_for_dedupe(record: dict, normalized: dict, keys: list[str]) -> dict:
    """Expose normalized keys for reporting (returns the extraction result)."""
    vals = _extract_keys(record, keys, normalized)
    return {k: v for k, v in zip(keys, vals, strict=True)}
