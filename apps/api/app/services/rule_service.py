"""Rule service — versioned project rules."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, ValidationFailedError
from app.models.project import Project, Rule, RuleVersion
from app.processing.rules_engine import OPERATORS


def validate_rule_tree(tree: dict[str, Any]) -> None:
    """Basic structural validation of a rule tree before persistence."""
    rules = tree.get("rules")
    if not isinstance(rules, list):
        raise ValidationFailedError("Rule set must contain a 'rules' list.")
    for rule in rules:
        if "logic" in rule:
            validate_rule_tree(rule)
            continue
        if "field" not in rule or "operator" not in rule:
            raise ValidationFailedError("Each rule needs a 'field' and 'operator'.")
        if rule["operator"] not in OPERATORS:
            raise ValidationFailedError(f"Unknown operator: {rule['operator']}")


async def get_rule(db: AsyncSession, organization_id: uuid.UUID, rule_id: uuid.UUID) -> Rule:
    rule = await db.get(Rule, rule_id)
    if not rule or rule.organization_id != organization_id:
        raise NotFoundError("Rule not found.")
    return rule


async def list_rules(
    db: AsyncSession, organization_id: uuid.UUID, project_id: uuid.UUID
) -> list[Rule]:
    result = await db.execute(
        select(Rule)
        .where(Rule.organization_id == organization_id, Rule.project_id == project_id)
        .order_by(Rule.created_at.desc())
    )
    return list(result.scalars().all())


async def create_rule(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str,
    description: str | None,
    rule_json: dict[str, Any],
) -> Rule:
    validate_rule_tree(rule_json)
    rule = Rule(
        organization_id=organization_id,
        project_id=project_id,
        name=name,
        description=description,
        rule_json=rule_json,
        version=1,
        created_by=user_id,
    )
    db.add(rule)
    await db.flush()
    db.add(
        RuleVersion(
            rule_id=rule.id,
            version=1,
            rule_json=rule_json,
        )
    )
    await db.flush()
    return rule


async def update_rule(
    db: AsyncSession,
    *,
    organization_id: uuid.UUID,
    rule_id: uuid.UUID,
    user_id: uuid.UUID,
    name: str | None,
    description: str | None,
    rule_json: dict[str, Any] | None,
    is_active: bool | None,
) -> Rule:
    rule = await get_rule(db, organization_id, rule_id)
    if rule_json is not None:
        validate_rule_tree(rule_json)
        rule.rule_json = rule_json
        rule.version += 1
        db.add(
            RuleVersion(
                rule_id=rule.id,
                version=rule.version,
                rule_json=rule_json,
            )
        )
    if name is not None:
        rule.name = name
    if description is not None:
        rule.description = description
    if is_active is not None:
        rule.is_active = is_active
    await db.flush()
    return rule


async def delete_rule(
    db: AsyncSession, *, organization_id: uuid.UUID, rule_id: uuid.UUID
) -> None:
    rule = await get_rule(db, organization_id, rule_id)
    await db.delete(rule)
    await db.flush()


async def get_rule_versions(
    db: AsyncSession, *, organization_id: uuid.UUID, rule_id: uuid.UUID
) -> list[RuleVersion]:
    rule = await get_rule(db, organization_id, rule_id)
    result = await db.execute(
        select(RuleVersion).where(RuleVersion.rule_id == rule.id).order_by(RuleVersion.version.desc())
    )
    return list(result.scalars().all())


async def apply_rule_to_project(
    db: AsyncSession, *, project: Project, rule: Rule
) -> Project:
    """Attach a saved rule set to a project's processing configuration."""
    config = dict(project.processing_rules or {})
    config[rule.name] = rule.rule_json
    project.processing_rules = config
    await db.flush()
    return project
