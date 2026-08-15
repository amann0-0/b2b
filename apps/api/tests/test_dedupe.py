"""Unit tests: deduplication."""
from app.processing.dedupe import DedupIndex


def test_exact_email_duplicate():
    index = DedupIndex(["email"])
    record = {"email": "Sales@Acme.com"}
    first = index.check(record, {}, 1)
    assert first == (None, None, 0.0)
    second = index.check({"email": "sales@acme.com"}, {}, 2)
    assert second[0] is not None
    assert "email" in second[1]


def test_gmail_normalization():
    index = DedupIndex(["email"])
    index.check({"email": "john.smith+spam@gmail.com"}, {}, 1)
    dup = index.check({"email": "johnsmith@gmail.com"}, {}, 2)
    assert dup[0] is not None


def test_phone_normalization():
    index = DedupIndex(["phone"])
    index.check({"phone": "+1 (415) 555-0134"}, {}, 1)
    dup = index.check({"phone": "14155550134"}, {}, 2)
    assert dup[0] is not None


def test_domain_normalization():
    index = DedupIndex(["website"])
    index.check({"website": "https://www.Example.com/page"}, {}, 1)
    dup = index.check({"website": "example.com"}, {}, 2)
    assert dup[0] is not None


def test_composite_key():
    index = DedupIndex(["email", "phone"])
    index.check({"email": "a@b.com", "phone": "1234567890"}, {}, 1)
    dup = index.check({"email": "c@d.com", "phone": "9999999999"}, {}, 2)
    assert dup[0] is None  # shares no key at all
    dup2 = index.check({"email": "a@b.com", "phone": "1234567890"}, {}, 3)
    assert dup2[0] is not None  # same composite


def test_single_key_match_even_when_composite_incomplete():
    index = DedupIndex(["email", "phone"])
    index.check({"email": "a@b.com", "phone": ""}, {}, 1)
    dup = index.check({"email": "a@b.com", "phone": "9999999999"}, {}, 2)
    assert dup[0] is not None  # composite incomplete (no phone on row 1), email still matches
    assert "email" in dup[1]


def test_missing_key_no_false_positive():
    index = DedupIndex(["email"])
    index.check({"email": ""}, {}, 1)
    assert index.check({"email": ""}, {}, 2) == (None, None, 0.0)
    index.check({"phone": "123"}, {}, 1)
    assert index.check({"phone": "123"}, {}, 2) == (None, None, 0.0)


def test_company_name_normalization():
    index = DedupIndex(["company_name"])
    index.check({"company_name": "Acme Inc."}, {}, 1)
    dup = index.check({"company_name": "Acme"}, {}, 2)
    assert dup[0] is not None
