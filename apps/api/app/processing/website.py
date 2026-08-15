"""SSRF-safe website/domain validation with redirect re-checking."""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import httpx

log = logging.getLogger(__name__)

# ---- SSRF guard -----------------------------------------------------------

CLOUD_METADATA_IPS = {"169.254.169.254", "169.254.170.2", "100.100.100.200"}


def is_private_ip(ip: str) -> bool:
    """Block loopback, private, link-local, multicast, reserved, and metadata IPs."""
    if ip in CLOUD_METADATA_IPS:
        return True
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    )


def validate_url(url: str) -> str | None:
    """Return a canonical URL or None if the URL is not a safe external URL."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    host = parsed.hostname
    if not host:
        return None
    if host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
        return None
    if host.endswith(".local") or host.endswith(".internal") or host.endswith(".localdomain"):
        return None
    if _is_numeric_ip(host) and is_private_ip(host):
        return None
    # Reject URLs with credentials (user:pass@host)
    if "@" in (parsed.netloc or ""):
        return None
    return url


def _is_numeric_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


async def _resolve_and_check(host: str) -> tuple[str, list[str]] | None:
    """Resolve hostname; return (host, [ips]) if ALL IPs are public, else None."""
    try:
        infos = await asyncio.get_event_loop().getaddrinfo(host, None)
    except Exception:  # noqa: BLE001 (socket.gaierror etc.)
        return None
    ips: list[str] = []
    for info in infos:
        ip = info[4][0]
        if ip not in ips:
            ips.append(ip)
    if not ips:
        return None
    if any(is_private_ip(ip) for ip in ips):
        log.warning("SSRF guard: blocked private/reserved IP for host=%s ips=%s", host, ips)
        return None
    return host, ips


@dataclass
class WebsiteCheckResult:
    url: str
    valid_url: bool = False
    dns_resolves: bool = False
    resolved_ips: list[str] = field(default_factory=list)
    reachable: bool = False
    final_url: str | None = None
    status_code: int | None = None
    tls_valid: bool = False
    title: str | None = None
    description: str | None = None
    detected_tech: list[str] = field(default_factory=list)
    robots_allowed: bool = True
    crawlable: bool = False
    error: str | None = None
    duration_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "valid_url": self.valid_url,
            "dns_resolves": self.dns_resolves,
            "resolved_ips": self.resolved_ips,
            "reachable": self.reachable,
            "final_url": self.final_url,
            "status_code": self.status_code,
            "tls_valid": self.tls_valid,
            "title": self.title,
            "description": self.description,
            "detected_tech": self.detected_tech,
            "robots_allowed": self.robots_allowed,
            "crawlable": self.crawlable,
            "error": self.error,
            "duration_ms": self.duration_ms,
        }


_TECH_PATTERNS = [
    ("wordpress", r"wp-content|wp-includes"),
    ("shopify", r"cdn\.shopify\.com|myshopify"),
    ("react", r"__NEXT_DATA__|react\.development\.js|_next/"),
    ("next.js", r"_next/|__NEXT_DATA__"),
    ("wix", r"static\.wixstatic\.com|wix\.com"),
    ("squarespace", r"squarespace\.com"),
    ("stripe", r"js\.stripe\.com|payments\.stripe"),
    ("paypal", r"paypal\.com"),
    ("cloudflare", r"cloudflare"),
    ("google-analytics", r"googletagmanager\.com|google-analytics"),
    ("shopify-payments", r"shopifypayments"),
]


def _detect_tech(html: str) -> list[str]:
    found: list[str] = []
    for name, pattern in _TECH_PATTERNS:
        if re.search(pattern, html, re.IGNORECASE):
            found.append(name)
    return found


_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_DESC_RE = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']', re.IGNORECASE | re.DOTALL
)
_STOP_TAGS_RE = re.compile(r"<[^>]+>")


class WebsiteValidator:
    def __init__(
        self,
        timeout: float = 10.0,
        max_redirects: int = 5,
        max_bytes: int = 2 * 1024 * 1024,
    ) -> None:
        self.timeout = timeout
        self.max_redirects = max_redirects
        self.max_bytes = max_bytes

    async def check(self, url: str) -> WebsiteCheckResult:
        import time

        start = time.monotonic()
        result = WebsiteCheckResult(url=url)
        canonical = validate_url(url)
        if not canonical:
            result.error = "invalid_or_unsafe_url"
            result.duration_ms = int((time.monotonic() - start) * 1000)
            return result
        result.valid_url = True

        current = canonical
        status = None
        final = None
        final_html = ""
        redirects = 0

        while redirects <= self.max_redirects:
            parsed = urlparse(current)
            host = parsed.hostname
            if not host:
                result.error = "no_host"
                break
            resolved = await _resolve_and_check(host)
            if not resolved:
                result.error = "dns_blocked_or_unresolvable"
                break
            result.dns_resolves = True
            result.resolved_ips = resolved[1]

            headers = {
                "User-Agent": "DataQualify/0.1 (+https://dataqualify.local; safe-crawler)",
                "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
            }
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout, follow_redirects=False, headers=headers
                ) as client:
                    resp = await client.get(current)
            except httpx.HTTPError as exc:
                result.error = f"http_error: {exc.__class__.__name__}"
                break

            status = resp.status_code
            if status in (301, 302, 303, 307, 308):
                location = resp.headers.get("location")
                if not location:
                    break
                next_url = str(httpx.URL(current).join(location))
                validated = validate_url(next_url)
                if not validated:
                    result.error = "redirect_to_unsafe_url"
                    break
                # TLS validity check on the hop we just received
                if redirects == 0 and resp.url.scheme == "https":
                    result.tls_valid = True
                current = validated
                redirects += 1
                continue

            final = current
            result.status_code = status
            result.final_url = final
            result.reachable = True
            if resp.url.scheme == "https":
                result.tls_valid = True
            if status < 400:
                body = await resp.aread()
                html = body[: self.max_bytes].decode("utf-8", errors="ignore")
                final_html = html
                result.crawlable = True
            break

        if final and final_html:
            m = _TITLE_RE.search(final_html)
            if m:
                result.title = _clean_text(m.group(1))
            d = _DESC_RE.search(final_html)
            if d:
                result.description = _clean_text(d.group(1))
            result.detected_tech = _detect_tech(final_html)

        result.duration_ms = int((time.monotonic() - start) * 1000)
        return result


def _clean_text(value: str) -> str:
    value = _STOP_TAGS_RE.sub("", value)
    return re.sub(r"\s+", " ", value).strip()[:500]


async def fetch_page_for_classification(url: str, timeout: float = 10.0) -> str | None:
    """Fetch a safe, crawlable page and return cleaned text (capped) for AI classification."""
    validator = WebsiteValidator(timeout=timeout)
    result = await validator.check(url)
    if not result.crawlable:
        return None
    if result.final_url is None:
        return None
    # Fetch body text (capped) for semantic classification
    try:
        parsed = urlparse(result.final_url)
        host = parsed.hostname
        if not host or not await _resolve_and_check(host):
            return None
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.get(
                result.final_url,
                headers={"User-Agent": "DataQualify/0.1 safe-crawler"},
            )
        if resp.status_code >= 400:
            return None
        body = resp.content[: 512 * 1024].decode("utf-8", errors="ignore")
        text = _STOP_TAGS_RE.sub(" ", body)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:4000]
    except Exception as exc:  # noqa: BLE001
        log.info("fetch_page_for_classification failed: %s", exc)
        return None
