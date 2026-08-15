"""Unit tests: decision engine."""
from app.models.enums import Decision
from app.processing.decision import build_context, decide, default_project_config


def _config():
    return {
        "exclusion": {
            "logic": "OR",
            "rules": [
                {"name": "no_high_risk", "field": "risk_level", "operator": "equals", "value": "HIGH_RISK"}
            ],
        },
        "qualification": {
            "logic": "AND",
            "rules": [
                {"name": "active_website", "field": "website_status", "operator": "equals", "value": "ACTIVE"},
                {"name": "has_email", "field": "email", "operator": "exists"},
                {"name": "paid_ok", "field": "classifications.paid_status", "operator": "in", "value": ["PAID_CONFIRMED", "PAID_LIKELY"]},
            ],
        },
        "review": {
            "logic": "OR",
            "rules": [
                {"name": "low_conf", "field": "confidence", "operator": "less_than", "value": 0.3}
            ],
        },
        "min_confidence": 0.0,
        "risk_threshold": "HIGH_RISK",
    }


def _classifications(**overrides):
    base = {
        "business_type": "business",
        "industry": "SaaS",
        "paid_status": "PAID_CONFIRMED",
        "risk_level": "LOW_RISK",
        "confidence": 0.8,
    }
    base.update(overrides)
    return base


def test_qualified_record():
    ctx = build_context(
        normalized_data={"email": "sales@acme.com"},
        website_status="ACTIVE",
        classifications=_classifications(),
        confidence=0.8,
        is_duplicate=False,
    )
    result = decide(ctx=ctx, project_config=_config(), classifications=_classifications(), confidence=0.8)
    assert result.decision == Decision.QUALIFIED.value
    assert "active_website" in result.passed_rules


def test_rejected_on_exclusion():
    ctx = build_context(
        normalized_data={"email": "x@casino.com"},
        website_status="ACTIVE",
        classifications=_classifications(risk_level="HIGH_RISK", risk_category="gambling"),
        confidence=0.9,
        is_duplicate=False,
    )
    result = decide(ctx=ctx, project_config=_config(), classifications=_classifications(risk_level="HIGH_RISK"), confidence=0.9)
    assert result.decision == Decision.REJECTED.value
    assert "no_high_risk" in result.failed_rules


def test_rejected_on_duplicate():
    ctx = build_context(
        normalized_data={"email": "sales@acme.com"},
        website_status="ACTIVE",
        classifications=_classifications(),
        confidence=0.8,
        is_duplicate=True,
        duplicate_reason="duplicate on key email",
    )
    result = decide(ctx=ctx, project_config=_config(), classifications=_classifications(), confidence=0.8)
    assert result.decision == Decision.REJECTED.value
    assert "duplicate_check" in result.failed_rules


def test_review_required_when_rule_fails():
    ctx = build_context(
        normalized_data={"email": "x@example.com"},
        website_status="INACTIVE",
        classifications=_classifications(),
        confidence=0.8,
        is_duplicate=False,
    )
    result = decide(ctx=ctx, project_config=_config(), classifications=_classifications(), confidence=0.8)
    assert result.decision == Decision.REVIEW_REQUIRED.value
    assert "active_website" in result.failed_rules


def test_review_when_confidence_below_threshold():
    config = _config()
    config["min_confidence"] = 0.5
    ctx = build_context(
        normalized_data={"email": "sales@acme.com"},
        website_status="ACTIVE",
        classifications=_classifications(),
        confidence=0.2,
        is_duplicate=False,
    )
    result = decide(ctx=ctx, project_config=config, classifications=_classifications(), confidence=0.2)
    assert result.decision == Decision.REVIEW_REQUIRED.value


def test_explainability():
    ctx = build_context(
        normalized_data={"email": "sales@acme.com"},
        website_status="ACTIVE",
        classifications=_classifications(),
        confidence=0.8,
        is_duplicate=False,
    )
    result = decide(ctx=ctx, project_config=_config(), classifications=_classifications(), confidence=0.8)
    d = result.to_dict()
    assert d["decision"]
    assert d["decision_reason"]
    assert "passed_rules" in d
    assert "failed_rules" in d
    assert "evidence" in d


def test_default_config_works():
    ctx = build_context(
        normalized_data={"email": "sales@acme.com"},
        website_status="ACTIVE",
        classifications=_classifications(),
        confidence=0.8,
        is_duplicate=False,
    )
    result = decide(ctx=ctx, project_config=default_project_config(), classifications=_classifications(), confidence=0.8)
    assert result.decision == Decision.QUALIFIED.value
