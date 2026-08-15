"""Unit tests: normalization."""
from app.processing.normalize import (
    extract_domain,
    normalize_country,
    normalize_email,
    normalize_phone,
    normalize_record,
    normalize_state,
    normalize_url,
)


def test_normalize_email():
    assert normalize_email("  JOHN.DOE@Gmail.COM ") == "john.doe@gmail.com"
    assert normalize_email("mailto:test@example.com") == "test@example.com"
    assert normalize_email("not-an-email") is None
    assert normalize_email(None) is None


def test_normalize_phone():
    assert normalize_phone("+1 (415) 555-0134") == "14155550134"
    assert normalize_phone("+44 20 5555 0111") == "442055550111"
    assert normalize_phone("abc") is None
    assert normalize_phone("123") is None


def test_normalize_url():
    assert normalize_url("example.com") == "https://example.com"
    assert normalize_url("https://example.com/path") == "https://example.com/path"
    assert normalize_url("  ") is None


def test_extract_domain():
    assert extract_domain("https://www.Example.com/path?q=1") == "example.com"
    assert extract_domain("sub.example.co.uk") == "sub.example.co.uk"
    assert extract_domain("not a domain") is None
    assert extract_domain(None) is None


def test_normalize_country():
    assert normalize_country("USA") == "USA"
    assert normalize_country("us") == "USA"
    assert normalize_country("india") == "India"
    assert normalize_country("United Kingdom") == "United Kingdom"


def test_normalize_state():
    assert normalize_state("NY") == "New York"
    assert normalize_state("california") == "California"
    assert normalize_state("Ohio") == "Ohio"


def test_normalize_record_preserves_structure():
    data = {"company_name": "  ACME Inc ", "email": " BOB@x.com ", "phone": "+1 555 0100"}
    columns = ["company_name", "email", "phone"]
    result = normalize_record(data, columns)
    assert result["company_name"] == "ACME Inc"
    assert result["email"] == "bob@x.com"
    assert result["phone"] == "15550100"
    # original untouched
    assert data["company_name"] == "  ACME Inc "


def test_unicode_normalization():
    data = {"company_name": "\ufeffFullWidth\u3000Company"}
    result = normalize_record(data, ["company_name"])
    assert result["company_name"] == "FullWidth Company"
