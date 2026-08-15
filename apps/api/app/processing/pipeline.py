"""Processing pipeline orchestration.

Deterministic-first pipeline with AI only for ambiguous classification, cost
tracking, caching, and per-record error isolation.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.factory import ai_provider_is_mock, get_ai_cache, get_ai_provider
from app.config import settings
from app.models.dataset import Record, RecordDecision
from app.models.enums import Decision, JobStatus, RecordStatus, WebsiteStatus
from app.models.job import ProcessingJob
from app.models.misc import UsageEvent
from app.processing.classify import (
    CLASSIFICATION_SCHEMA,
    build_classification_prompt,
    classify_business,
    classify_industry,
    classify_paid,
    classify_risk,
)
from app.processing.decision import (
    DecisionResult,
    build_context,
    decide,
    default_project_config,
)
from app.processing.dedupe import DedupIndex
from app.processing.normalize import normalize_record
from app.processing.website import (
    WebsiteCheckResult,
    WebsiteValidator,
    fetch_page_for_classification,
)

log = logging.getLogger(__name__)

PROCESSING_VERSION = "1.0.0"

# Classification fields referenced by rules
_CLASS_FIELDS = ["business_type", "industry", "paid_status", "risk_level", "confidence"]


def _field(data: dict[str, Any], names: list[str]) -> Any:
    for name in names:
        if name in data and data[name] not in (None, ""):
            return data[name]
    return None


def _website_field(data: dict[str, Any]) -> Any:
    for key in ("website", "website_url", "site", "url", "domain", "domain_name"):
        val = data.get(key)
        if val and str(val).strip():
            return str(val).strip()
    return None


async def process_one_record(
    *,
    original: dict[str, Any],
    columns: list[str],
    project_config: dict[str, Any],
    ai_enabled: bool,
    dedup: DedupIndex | None,
    row_number: int,
    website_validation: bool,
    sem: asyncio.Semaphore | None = None,
) -> dict[str, Any]:
    """Process a single record. Returns a structured result dict (never raises
    for data problems — errors are captured and isolated per record)."""
    try:
        normalized = normalize_record(original, columns)
        result: dict[str, Any] = {
            "normalized": normalized,
            "error": None,
            "error_message": None,
        }

        # Website validation (SSRF-guarded)
        website_status = WebsiteStatus.UNKNOWN.value
        site: WebsiteCheckResult | None = None
        page_text: str = ""
        web_value = _website_field(original)
        if website_validation and web_value:
            from urllib.parse import urlparse

            candidate = web_value if "://" in web_value else "https://" + web_value
            parsed = urlparse(candidate)
            if parsed.scheme not in ("http", "https"):
                candidate = "https://" + web_value
            validator = WebsiteValidator()
            if sem:
                async with sem:
                    site = await validator.check(candidate)
            else:
                site = await validator.check(candidate)
            if site.reachable and site.final_url:
                website_status = WebsiteStatus.ACTIVE.value
            elif site.error in ("invalid_or_unsafe_url", "dns_blocked_or_unresolvable"):
                website_status = WebsiteStatus.INVALID.value
            else:
                website_status = WebsiteStatus.INACTIVE.value
            if site.crawlable and site.final_url:
                page_text = await fetch_page_for_classification(site.final_url)
        result["website_status"] = website_status
        result["site_check"] = site.to_dict() if site else None

        # Deduplication
        is_duplicate = False
        duplicate_reason = None
        duplicate_of = None
        if dedup is not None:
            dup_key, reason, conf = dedup.check(original, normalized, row_number)
            if dup_key:
                is_duplicate = True
                duplicate_reason = reason or "duplicate"
                duplicate_of = dup_key
        result["is_duplicate"] = is_duplicate
        result["duplicate_reason"] = duplicate_reason
        result["duplicate_of"] = duplicate_of

        # Classification (deterministic-first; AI only when enabled/ambiguous)
        classifications: dict[str, Any] = {}
        ai_result: dict[str, Any] | None = None
        if ai_enabled:
            prompt = build_classification_prompt(page_text or " ".join(str(v) for v in original.values()), None)
            try:
                provider = get_ai_provider()
                cache = get_ai_cache()
                ai_response = await cache.cache_classify(
                    provider,
                    prompt=prompt,
                    system=(
                        "You are a data-qualification classifier. Classify businesses from website text. "
                        "Return JSON only. Never claim legal status."
                    ),
                    json_schema=CLASSIFICATION_SCHEMA,
                    prompt_version=PROCESSING_VERSION,
                    max_retries=settings.ai_max_retries,
                    timeout=settings.ai_timeout_seconds,
                )
                ai_result = ai_response.content
                result["ai_model"] = ai_response.model
                result["ai_cost"] = ai_response.estimated_cost_usd
                result["ai_cached"] = ai_response.cached
            except Exception as exc:  # noqa: BLE001
                log.warning("AI classification failed for row %s: %s", row_number, exc)
                ai_result = None

        biz = classify_business(site, page_text, ai_result)
        ind = classify_industry(page_text, ai_result, project_config.get("industry_taxonomy"))
        paid = classify_paid(page_text, site, ai_result)
        risk = classify_risk(page_text, site, ai_result, project_config.get("risk_categories"))

        classifications.update(biz)
        classifications.update(ind)
        classifications.update(paid)
        classifications.update(risk)
        result["classifications"] = classifications

        # Confidence: average of available classification confidences
        confidences = [
            float(v)
            for v in (biz.get("confidence"), ind.get("confidence"), paid.get("confidence"), risk.get("confidence"))
            if v is not None
        ]
        confidence = round(sum(confidences) / len(confidences), 3) if confidences else 0.0
        if ai_result and isinstance(ai_result.get("confidence"), (int, float)):
            confidence = round((confidence + float(ai_result["confidence"])) / 2, 3)
        result["confidence"] = confidence

        # Rule + decision engine
        ctx = build_context(
            normalized_data=normalized,
            website_status=website_status,
            classifications=classifications,
            confidence=confidence,
            is_duplicate=is_duplicate,
            duplicate_reason=duplicate_reason,
        )
        decision_result: DecisionResult = decide(
            ctx=ctx,
            project_config=project_config,
            classifications=classifications,
            confidence=confidence,
        )
        result["ctx"] = ctx
        result["decision"] = decision_result
        return result
    except Exception as exc:  # noqa: BLE001
        log.exception("Record processing failed (row %s)", row_number)
        return {
            "normalized": {},
            "error": True,
            "error_message": f"{type(exc).__name__}: {exc}",
            "decision": None,
        }


async def _load_job(db: AsyncSession, job_id: str) -> ProcessingJob | None:
    return await db.get(ProcessingJob, job_id)


async def run_processing_job(db: AsyncSession, job: ProcessingJob, storage) -> None:
    """Execute a PROCESS job: stream records in batches, apply pipeline, persist."""
    from app.models.dataset import Dataset
    from app.models.project import Project

    job.status = JobStatus.RUNNING.value
    job.started_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    await db.flush()

    dataset = await db.get(Dataset, job.dataset_id)
    if not dataset:
        job.status = JobStatus.FAILED.value
        job.error_message = "Dataset not found."
        await db.flush()
        return

    project = await db.get(Project, job.project_id)
    if not project:
        job.status = JobStatus.FAILED.value
        job.error_message = "Project not found."
        await db.flush()
        return

    project_config = (
        project.processing_rules
        or {
            "exclusion": {},
            "qualification": {},
            "review": {},
        }
    )
    if not project_config.get("qualification") and not project_config.get("exclusion"):
        project_config = default_project_config()

    ai_enabled = bool(project.ai_settings.get("enabled", True))
    website_validation = bool(project.enrichment_settings.get("website_validation", True))
    dedupe_enabled = bool(project.enrichment_settings.get("dedupe_enabled", True))
    dedupe_keys = project.enrichment_settings.get("dedupe_keys", ["email", "domain", "company_name", "phone"])

    columns = [c["name"] for c in dataset.columns] if dataset.columns else list(dataset.column_mappings.keys())

    dedup = DedupIndex(dedupe_keys) if dedupe_enabled else None
    sem = asyncio.Semaphore(8)

    total = job.total_rows or dataset.row_count or 0
    batch_size = settings.max_chunk_rows
    offset = 0
    processed = 0
    ai_cost = 0.0

    try:
        while True:
            if job.cancelled:
                job.status = JobStatus.CANCELLED.value
                job.completed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
                await db.flush()
                return

            result = await db.execute(
                select(Record)
                .where(Record.dataset_id == dataset.id, Record.status == RecordStatus.PENDING.value)
                .order_by(Record.row_number)
                .limit(batch_size)
                .offset(offset)
            )
            records = list(result.scalars().all())
            if not records:
                break
            offset += len(records)

            for record in records:
                if job.cancelled:
                    break
                outcome = await process_one_record(
                    original=record.original_data,
                    columns=columns,
                    project_config=project_config,
                    ai_enabled=ai_enabled,
                    dedup=dedup,
                    row_number=record.row_number,
                    website_validation=website_validation,
                    sem=sem,
                )
                await _persist_record(db, job, record, dataset.id, project.id, outcome)
                processed += 1
                ai_cost += float(outcome.get("ai_cost") or 0.0)
                if processed % 100 == 0:
                    await _update_job_progress(db, job, processed, total)
            await _update_job_progress(db, job, processed, total)

        # Final state
        remaining = (
            await db.execute(
                select(Record.id).where(
                    Record.dataset_id == dataset.id, Record.status == RecordStatus.PENDING.value
                )
            )
        ).first()
        job.status = JobStatus.COMPLETED.value
        if remaining is None:
            dataset.status = "PROCESSED"
        job.completed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        await _update_job_progress(db, job, processed, total)

        # Materialize the human review queue from REVIEW_REQUIRED decisions
        from app.services.review_service import create_review_items_for_dataset

        await create_review_items_for_dataset(
            db,
            dataset_id=dataset.id,
            project_id=project.id,
            organization_id=job.organization_id,
        )
        await db.flush()

        # Track AI usage + processed records
        db.add(
            UsageEvent(
                organization_id=job.organization_id,
                project_id=job.project_id,
                event_type="records.processed",
                quantity=processed,
                unit="records",
                meta_data={"job_id": str(job.id), "dataset_id": str(dataset.id)},
            )
        )
        if ai_cost > 0 and not ai_provider_is_mock():
            db.add(
                UsageEvent(
                    organization_id=job.organization_id,
                    project_id=job.project_id,
                    event_type="ai.estimated_cost",
                    quantity=round(ai_cost, 6),
                    unit="usd",
                    meta_data={"job_id": str(job.id)},
                )
            )
        await db.flush()
    except Exception as exc:  # noqa: BLE001
        log.exception("Processing job %s failed", job.id)
        job.status = JobStatus.FAILED.value
        job.error_message = f"{type(exc).__name__}: {exc}"
        job.completed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
        await db.flush()


async def _persist_record(
    db: AsyncSession,
    job: ProcessingJob,
    record: Record,
    dataset_id: str,
    project_id: str,
    outcome: dict[str, Any],
) -> None:
    if outcome.get("error"):
        record.status = RecordStatus.ERROR.value
        record.error_message = outcome["error_message"]
        await db.flush()
        return

    record.normalized_data = outcome["normalized"]
    decision = outcome.get("decision")
    if not decision:
        record.status = RecordStatus.SKIPPED.value
        record.error_message = outcome.get("error_message")
        await db.flush()
        return

    record.status = RecordStatus.PROCESSED.value
    if outcome.get("is_duplicate") and outcome.get("duplicate_of"):
        record.duplicate_reason = outcome.get("duplicate_reason")
        record.duplicate_confidence = 0.9

    d = decision.to_dict()
    existing = await db.execute(
        select(RecordDecision).where(RecordDecision.record_id == record.id)
    )
    rd = existing.scalar_one_or_none()
    if rd is None:
        rd = RecordDecision(
            organization_id=job.organization_id,
            record_id=record.id,
            dataset_id=dataset_id,
            project_id=project_id,
            decision=d["decision"],
            decision_reason=d["decision_reason"],
            failed_rules=d["failed_rules"],
            passed_rules=d["passed_rules"],
            evidence={
                **d["evidence"],
                "classifications": outcome.get("classifications"),
                "site_check": outcome.get("site_check"),
                "ai_model": outcome.get("ai_model"),
                "ai_cached": outcome.get("ai_cached", False),
            },
            confidence=d["confidence"],
            processing_version=PROCESSING_VERSION,
            ai_model=outcome.get("ai_model"),
        )
        db.add(rd)
    else:
        rd.decision = d["decision"]
        rd.decision_reason = d["decision_reason"]
        rd.failed_rules = d["failed_rules"]
        rd.passed_rules = d["passed_rules"]
        rd.evidence = d["evidence"]
        rd.confidence = d["confidence"]
        rd.ai_model = outcome.get("ai_model")
    await db.flush()


async def _update_job_progress(db: AsyncSession, job: ProcessingJob, processed: int, total: int) -> None:
    job.processed_rows = processed
    if total:
        job.progress_percent = round((processed / total) * 100, 1)
    # Recompute outcome counts
    qualified, rejected, review, errors = await _count_outcomes(db, job)
    job.qualified_count = qualified
    job.rejected_count = rejected
    job.review_count = review
    job.error_count = errors
    await db.flush()


async def _count_outcomes(db: AsyncSession, job: ProcessingJob) -> tuple[int, int, int, int]:
    from sqlalchemy import func

    counts = {}
    for decision in (Decision.QUALIFIED.value, Decision.REJECTED.value, Decision.REVIEW_REQUIRED.value):
        counts[decision] = (
            await db.execute(
                select(func.count(RecordDecision.id)).where(
                    RecordDecision.dataset_id == job.dataset_id,
                    RecordDecision.decision == decision,
                )
            )
        ).scalar_one()
    error_count = (
        await db.execute(
            select(func.count(Record.id)).where(
                Record.dataset_id == job.dataset_id,
                Record.status == RecordStatus.ERROR.value,
            )
        )
    ).scalar_one()
    return counts[Decision.QUALIFIED.value], counts[Decision.REJECTED.value], counts[Decision.REVIEW_REQUIRED.value], error_count
