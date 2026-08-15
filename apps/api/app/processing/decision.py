"""Decision engine — maps pipeline results to QUALIFIED/REJECTED/REVIEW_REQUIRED."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.models.enums import Decision
from app.processing.rules_engine import evaluate_rule_set


@dataclass
class DecisionResult:
    decision: str = Decision.REVIEW_REQUIRED.value
    decision_reason: str = ""
    failed_rules: list[str] = field(default_factory=list)
    passed_rules: list[str] = field(default_factory=list)
    confidence: float = 0.0
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "decision_reason": self.decision_reason,
            "failed_rules": self.failed_rules,
            "passed_rules": self.passed_rules,
            "confidence": self.confidence,
            "evidence": self.evidence,
        }


def build_context(
    *,
    normalized_data: dict[str, Any],
    website_status: str,
    classifications: dict[str, Any],
    confidence: float,
    is_duplicate: bool,
    duplicate_reason: str | None = None,
) -> dict[str, Any]:
    ctx: dict[str, Any] = dict(normalized_data)
    ctx["website_status"] = website_status
    ctx["classifications"] = classifications
    ctx["confidence"] = confidence
    ctx["is_duplicate"] = is_duplicate
    ctx["duplicate_reason"] = duplicate_reason
    # convenience flattening for rules referencing top-level classification fields
    for key, value in classifications.items():
        ctx.setdefault(key, value)
    return ctx


def _merge_rule_results(exclusion: dict[str, Any], qualification: dict[str, Any]) -> dict[str, Any]:
    return {
        "passed": list(set(exclusion["passed"] + qualification["passed"])),
        "failed": list(set(exclusion["failed"] + qualification["failed"])),
    }


def decide(
    *,
    ctx: dict[str, Any],
    project_config: dict[str, Any],
    classifications: dict[str, Any],
    confidence: float,
) -> DecisionResult:
    """Apply project rules to produce a decision with full explainability."""
    exclusion = project_config.get("exclusion", {})
    qualification = project_config.get("qualification", {})
    review_rules = project_config.get("review", {})
    min_confidence = float(project_config.get("min_confidence", 0.0) or 0.0)
    risk_threshold = project_config.get("risk_threshold", "HIGH_RISK")

    result = DecisionResult(confidence=confidence, evidence={})

    # 1. Exclusion rules — any match => REJECTED
    if exclusion:
        ex_result = evaluate_rule_set(exclusion, ctx)
        if ex_result["passed_all"]:
            result.decision = Decision.REJECTED.value
            result.decision_reason = f"Exclusion rule matched: {', '.join(ex_result['passed']) or 'unknown'}."
            result.failed_rules = ex_result["passed"]
            result.passed_rules = ex_result["failed"]
            result.evidence["stage"] = "exclusion"
            return result

    # 2. Validation-level signals (duplicates, missing required fields)
    if ctx.get("is_duplicate"):
        result.decision = Decision.REJECTED.value
        result.decision_reason = f"Duplicate record ({ctx.get('duplicate_reason')})."
        result.failed_rules = ["duplicate_check"]
        result.evidence["stage"] = "deduplication"
        return result

    # 3. Risk screening threshold
    risk_level = classifications.get("risk_level")
    if risk_level and risk_level in ("HIGH_RISK", "MEDIUM_RISK") and (
        risk_level == risk_threshold or (risk_threshold == "HIGH_RISK" and risk_level == "HIGH_RISK")
    ):
        result.decision = Decision.REJECTED.value
        result.decision_reason = f"Risk screening: {risk_level} detected ({classifications.get('risk_category', 'unknown')})."
        result.failed_rules = ["risk_screening"]
        result.evidence["stage"] = "risk_screening"
        result.evidence["risk_category"] = classifications.get("risk_category")
        return result

    # 4. Qualification rules — must all pass to be QUALIFIED
    if qualification:
        q_result = evaluate_rule_set(qualification, ctx)
        if q_result["passed_all"]:
            result.decision = Decision.QUALIFIED.value
            result.decision_reason = "All qualification rules passed."
            result.passed_rules = q_result["passed"]
            result.failed_rules = q_result["failed"]
            result.evidence["stage"] = "qualification"
        else:
            result.decision = Decision.REVIEW_REQUIRED.value
            result.decision_reason = "One or more qualification rules failed."
            result.failed_rules = q_result["failed"]
            result.passed_rules = q_result["passed"]
            result.evidence["stage"] = "qualification"
    else:
        result.decision = Decision.QUALIFIED.value
        result.decision_reason = "No qualification rules configured."
        result.evidence["stage"] = "default"

    # 5. Confidence threshold — if below, require review (unless already qualified high-confidence)
    if min_confidence and confidence < min_confidence:
        result.decision = Decision.REVIEW_REQUIRED.value
        result.decision_reason = f"Confidence ({confidence:.2f}) below required minimum ({min_confidence})."
        result.evidence["stage"] = "confidence_threshold"

    # 6. Explicit review rules — any match => require human review
    if review_rules:
        r_result = evaluate_rule_set(review_rules, ctx)
        if r_result["passed_all"]:
            if result.decision != Decision.REJECTED.value:
                result.decision = Decision.REVIEW_REQUIRED.value
                result.decision_reason = f"Review rule triggered: {', '.join(r_result['passed']) or 'unknown'}."
            result.failed_rules = list(set(result.failed_rules) | set(r_result["passed"]))

    result.confidence = confidence
    return result


def default_project_config() -> dict[str, Any]:
    """Sensible defaults used when a project has no explicit rules."""
    return {
        "exclusion": {
            "logic": "OR",
            "rules": [
                {
                    "name": "exclude_high_risk",
                    "field": "risk_level",
                    "operator": "equals",
                    "value": "HIGH_RISK",
                }
            ],
        },
        "qualification": {
            "logic": "AND",
            "rules": [
                {"name": "website_active", "field": "website_status", "operator": "equals", "value": "ACTIVE"},
                {"name": "business_type_valid", "field": "classifications.business_type", "operator": "in", "value": ["business", "marketplace", "nonprofit", "government", "educational"]},
            ],
        },
        "review": {
            "logic": "OR",
            "rules": [
                {"name": "review_low_confidence", "field": "confidence", "operator": "less_than", "value": 0.4},
                {"name": "review_unknown_paid", "field": "classifications.paid_status", "operator": "equals", "value": "UNKNOWN"},
            ],
        },
        "min_confidence": 0.0,
        "risk_threshold": "HIGH_RISK",
    }
