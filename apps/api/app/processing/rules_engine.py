"""Reusable rules engine — evaluates user-configured rule trees against records."""
from __future__ import annotations

from typing import Any

OPERATORS = {
    "equals", "not_equals", "contains", "starts_with", "ends_with",
    "greater_than", "less_than", "in", "not_in", "exists", "not_exists",
    "confidence_gt", "confidence_lt",
}


def _get_value(ctx: dict[str, Any], field: str) -> Any:
    """Resolve dotted paths like 'classifications.paid_status'."""
    if "." in field:
        parts = field.split(".")
        node: Any = ctx
        for part in parts:
            if isinstance(node, dict):
                node = node.get(part)
            else:
                return None
        return node
    return ctx.get(field)


def _to_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def evaluate_rule(rule: dict[str, Any], ctx: dict[str, Any]) -> bool:
    """Evaluate a single rule node. Returns True if the rule matches (passes)."""
    logic = rule.get("logic")
    if logic:
        return evaluate_tree(rule, ctx)

    field = rule.get("field")
    op = rule.get("operator")
    value = rule.get("value")
    if not field or op not in OPERATORS:
        return False

    actual = _get_value(ctx, field)

    if op == "exists":
        return actual is not None and str(actual).strip() != ""
    if op == "not_exists":
        return actual is None or str(actual).strip() == ""

    if actual is None:
        return False

    if op == "equals":
        return str(actual).strip().lower() == str(value).strip().lower()
    if op == "not_equals":
        return str(actual).strip().lower() != str(value).strip().lower()
    if op == "contains":
        return str(value).strip().lower() in str(actual).lower()
    if op == "starts_with":
        return str(actual).lower().startswith(str(value).strip().lower())
    if op == "ends_with":
        return str(actual).lower().endswith(str(value).strip().lower())
    if op in ("in", "not_in"):
        values = value if isinstance(value, list) else [value]
        norm_values = [str(v).strip().lower() for v in values]
        match = str(actual).strip().lower() in norm_values
        return match if op == "in" else not match
    if op == "greater_than":
        a, b = _to_float(actual), _to_float(value)
        return a is not None and b is not None and a > b
    if op == "less_than":
        a, b = _to_float(actual), _to_float(value)
        return a is not None and b is not None and a < b
    if op == "confidence_gt":
        a, b = _to_float(actual), _to_float(value)
        return a is not None and b is not None and a > b
    if op == "confidence_lt":
        a, b = _to_float(actual), _to_float(value)
        return a is not None and b is not None and a < b
    return False


def evaluate_tree(tree: dict[str, Any], ctx: dict[str, Any]) -> bool:
    """Evaluate a rule tree. Supports nested groups with logic AND/OR/NOT."""
    logic = tree.get("logic", "AND").upper()
    rules = tree.get("rules", [])
    if not rules:
        return False

    results = [evaluate_rule(r, ctx) for r in rules]
    if logic == "AND":
        return all(results)
    if logic == "OR":
        return any(results)
    if logic == "NOT":
        return not all(results)  # NOT group passes if NOT all inner rules pass
    return False


def evaluate_rule_set(
    rule_set: dict[str, Any],
    ctx: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate a named rule set, returning per-rule results."""
    tree = rule_set.get("tree", rule_set)
    passed: list[str] = []
    failed: list[str] = []
    rules = tree.get("rules", [])
    for idx, rule in enumerate(rules):
        name = rule.get("name", f"rule_{idx + 1}")
        ok = evaluate_rule(rule, ctx)
        if ok:
            passed.append(name)
        else:
            failed.append(name)
    overall = evaluate_tree(tree, ctx)
    return {"passed": passed, "failed": failed, "passed_all": overall}
