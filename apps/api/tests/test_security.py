"""Security unit tests: SSRF guard, URL validation, webhook signing."""
from app.core.security import hash_token
from app.processing.website import is_private_ip, validate_url
from app.services.webhook_service import sign_payload


def test_private_ip_blocklist():
    assert is_private_ip("127.0.0.1")
    assert is_private_ip("::1")
    assert is_private_ip("10.0.0.1")
    assert is_private_ip("172.16.0.1")
    assert is_private_ip("192.168.1.1")
    assert is_private_ip("169.254.169.254")  # cloud metadata
    assert is_private_ip("100.100.100.200")  # alibaba metadata
    assert is_private_ip("fe80::1")
    assert not is_private_ip("8.8.8.8")
    assert not is_private_ip("1.1.1.1")
    assert not is_private_ip("142.250.72.14")


def test_validate_url_blocks_dangerous():
    assert validate_url("http://localhost:8080/admin") is None
    assert validate_url("https://localhost") is None
    assert validate_url("http://10.0.0.5/") is None
    assert validate_url("http://169.254.169.254/latest/meta-data") is None
    assert validate_url("http://192.168.1.1/x") is None
    assert validate_url("http://evil.local/") is None
    assert validate_url("http://dev.internal/") is None
    assert validate_url("ftp://example.com") is None
    assert validate_url("file:///etc/passwd") is None
    assert validate_url("http://user:pass@example.com/") is None
    assert validate_url("http://sub.example.internal/") is None


def test_validate_url_allows_public():
    assert validate_url("https://example.com") == "https://example.com"
    assert validate_url("https://example.com/path?q=1") == "https://example.com/path?q=1"
    assert validate_url("http://8.8.8.8/") == "http://8.8.8.8/"


def test_hash_token_is_sha256():
    h = hash_token("secret-token")
    assert len(h) == 64
    assert hash_token("secret-token") == h
    assert hash_token("other") != h


def test_webhook_signing_hmac():
    secret = "super-secret"
    body = b'{"event":"test"}'
    sig1 = sign_payload(secret, body)
    sig2 = sign_payload(secret, body)
    assert sig1 == sig2
    assert len(sig1) == 64
    assert sign_payload(secret, b'{"event":"other"}') != sig1
    assert sign_payload("different-secret", body) != sig1
