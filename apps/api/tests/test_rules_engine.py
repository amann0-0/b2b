"""Unit tests: rules engine."""

from app.processing.rules_engine import evaluate_rule, evaluate_rule_set, evaluate_tree

CTX = {
    "email": "sales@acme.com",
    "country": "India",
    "website_status": "ACTIVE",
    "classifications": {
        "business_type": "business",
        "paid_status": "PAID_CONFIRMED",
        "risk_level": "LOW_RISK",
        "industry": "SaaS",
    },
    "confidence": 0.82,
}


def test_equals():
    assert evaluate_rule({"field": "website_status", "operator": "equals", "value": "ACTIVE"}, CTX)
    assert not evaluate_rule({"field": "website_status", "operator": "equals", "value": "INACTIVE"}, CTX)


def test_case_insensitive_equals():
    assert evaluate_rule({"field": "country", "operator": "equals", "value": "india"}, CTX)


def test_in_and_not_in():
    assert evaluate_rule({"field": "country", "operator": "in", "value": ["India", "USA"]}, CTX)
    assert not evaluate_rule({"field": "country", "operator": "in", "value": ["USA"]}, CTX)
    assert evaluate_rule({"field": "country", "operator": "not_in", "value": ["USA"]}, CTX)


def test_nested_path():
    assert evaluate_rule(
        {"field": "classifications.business_type", "operator": "equals", "value": "business"}, CTX
    )
    assert not evaluate_rule(
        {"field": "classifications.business_type", "operator": "equals", "value": "nonprofit"}, CTX
    )


def test_exists_not_exists():
    assert evaluate_rule({"field": "email", "operator": "exists"}, CTX)
    assert not evaluate_rule({"field": "missing_field", "operator": "exists"}, CTX)
    assert evaluate_rule({"field": "missing_field", "operator": "not_exists"}, CTX)


def test_contains_starts_ends():
    assert evaluate_rule({"field": "email", "operator": "contains", "value": "acme"}, CTX)
    assert evaluate_rule({"field": "email", "operator": "starts_with", "value": "sales"}, CTX)
    assert evaluate_rule({"field": "email", "operator": "ends_with", "value": ".com"}, CTX)


def test_comparisons():
    assert evaluate_rule({"field": "confidence", "operator": "greater_than", "value": 0.5}, CTX)
    assert evaluate_rule({"field": "confidence", "operator": "less_than", "value": 0.9}, CTX)
    assert evaluate_rule({"field": "confidence", "operator": "confidence_gt", "value": 0.5}, CTX)


def test_and_group():
    tree = {
        "logic": "AND",
        "rules": [
            {"field": "website_status", "operator": "equals", "value": "ACTIVE"},
            {"field": "country", "operator": "in", "value": ["India", "USA"]},
        ],
    }
    assert evaluate_tree(tree, CTX)
    tree["rules"][1]["value"] = ["China"]
    assert not evaluate_tree(tree, CTX)


def test_or_group():
    tree = {
        "logic": "OR",
        "rules": [
            {"field": "website_status", "operator": "equals", "value": "INACTIVE"},
            {"field": "country", "operator": "equals", "value": "India"},
        ],
    }
    assert evaluate_tree(tree, CTX)


def test_nested_groups():
    tree = {
        "logic": "AND",
        "rules": [
            {"field": "website_status", "operator": "equals", "value": "ACTIVE"},
            {
                "logic": "OR",
                "rules": [
                    {"field": "classifications.paid_status", "operator": "equals", "value": "PAID_CONFIRMED"},
                    {"field": "classifications.paid_status", "operator": "equals", "value": "PAID_LIKELY"},
                ],
            },
        ],
    }
    assert evaluate_tree(tree, CTX)


def test_rule_set_reporting():
    tree = {
        "logic": "AND",
        "rules": [
            {"name": "active_site", "field": "website_status", "operator": "equals", "value": "ACTIVE"},
            {"name": "bad_country", "field": "country", "operator": "equals", "value": "China"},
        ],
    }
    result = evaluate_rule_set(tree, CTX)
    assert result["passed"] == ["active_site"]
    assert result["failed"] == ["bad_country"]
    assert not result["passed_all"]


def test_missing_field_evaluates_false():
    assert not evaluate_rule({"field": "nope", "operator": "equals", "value": "x"}, CTX)
