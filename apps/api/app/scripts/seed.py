"""Development seed: admin user, demo org, demo project, demo dataset, demo job.

Runs automatically at startup in SQLite dev mode (guarded) or via
`python -m app.scripts.seed --demo`.
"""
from __future__ import annotations

import asyncio
import logging
import sys

from sqlalchemy import select

from app.config import settings
from app.core.security import generate_token, hash_password
from app.database import SessionLocal
from app.models.dataset import Dataset, Record
from app.models.enums import DatasetStatus, JobStatus, ProjectStatus, RecordStatus, Role
from app.models.organization import Organization, Subscription
from app.models.project import Project
from app.models.user import OrganizationMember, User
from app.scripts.demo_data import demo_dataset_columns, generate_demo_records

log = logging.getLogger("app.scripts.seed")

DEMO_PROJECT_NAME = "Demo Qualification Project"


async def seed_if_needed() -> None:
    """Create seed data only when the demo org is enabled and absent."""
    if not settings.seed_demo_org:
        return
    try:
        async with SessionLocal() as db:
            org = (
                await db.execute(select(Organization).where(Organization.slug == "dataqualify-demo"))
            ).scalar_one_or_none()
            if org:
                return
            await seed_all(db, records=10000, skip_job=False)
            await db.commit()
    except Exception:  # noqa: BLE001
        log.exception("Seed failed")


async def seed_all(db, records: int = 10000, skip_job: bool = False) -> dict:
    """Create the demo organization, project, dataset, records, and processing job."""
    admin_email = settings.seed_admin_email
    admin = (
        await db.execute(select(User).where(User.email == admin_email))
    ).scalar_one_or_none()
    if not admin:
        admin = User(
            email=admin_email,
            password_hash=hash_password(settings.seed_admin_password),
            full_name="DataQualify Admin",
            is_email_verified=True,
            is_platform_owner=True,
            email_verification_token=generate_token(),
        )
        db.add(admin)
        await db.flush()

    org = (
        await db.execute(select(Organization).where(Organization.slug == "dataqualify-demo"))
    ).scalar_one_or_none()
    if not org:
        org = Organization(name="DataQualify Demo Org", slug="dataqualify-demo", plan="BUSINESS")
        db.add(org)
        await db.flush()
        db.add(OrganizationMember(organization_id=org.id, user_id=admin.id, role=Role.ORG_ADMIN.value))
        db.add(Subscription(organization_id=org.id, plan="BUSINESS", status="ACTIVE"))

    project = (
        await db.execute(
            select(Project).where(Project.organization_id == org.id, Project.name == DEMO_PROJECT_NAME)
        )
    ).scalar_one_or_none()
    if not project:
        project = Project(
            organization_id=org.id,
            name=DEMO_PROJECT_NAME,
            description="Demo project demonstrating the full DataQualify workflow on 10,000 records.",
            client_name="Acme BPO Corp",
            project_type="bpo_qualification",
            status=ProjectStatus.READY.value,
            created_by=admin.id,
            enrichment_settings={
                "website_validation": True,
                "dedupe_enabled": True,
                "dedupe_keys": ["email", "website", "company_name", "phone"],
            },
            ai_settings={"enabled": True},
            processing_rules={
                "exclusion": {
                    "logic": "OR",
                    "rules": [
                        {"name": "exclude_high_risk", "field": "risk_level", "operator": "equals", "value": "HIGH_RISK"},
                        {"name": "exclude_inactive_site", "field": "website_status", "operator": "equals", "value": "INACTIVE"},
                    ],
                },
                "qualification": {
                    "logic": "AND",
                    "rules": [
                        {"name": "business_valid", "field": "classifications.business_type", "operator": "in", "value": ["business", "marketplace", "nonprofit", "government", "educational"]},
                        {"name": "country_ok", "field": "country", "operator": "in", "value": ["USA", "India", "United Kingdom", "Germany", "Singapore", "Canada", "Australia"]},
                        {"name": "email_present", "field": "email", "operator": "exists"},
                        {"name": "paid_or_unknown_ok", "field": "classifications.paid_status", "operator": "in", "value": ["PAID_CONFIRMED", "PAID_LIKELY", "UNKNOWN"]},
                    ],
                },
                "review": {
                    "logic": "OR",
                    "rules": [
                        {"name": "review_low_confidence", "field": "confidence", "operator": "less_than", "value": 0.35},
                        {"name": "review_uncertain_business", "field": "classifications.business_type", "operator": "equals", "value": "UNKNOWN"},
                    ],
                },
                "min_confidence": 0.3,
                "risk_threshold": "HIGH_RISK",
            },
        )
        db.add(project)
        await db.flush()

    dataset = (
        await db.execute(
            select(Dataset).where(Dataset.project_id == project.id, Dataset.name == "demo_dataset_10k")
        )
    ).scalar_one_or_none()
    if not dataset:
        dataset = Dataset(
            organization_id=org.id,
            project_id=project.id,
            name="demo_dataset_10k",
            filename="demo_10k.csv",
            file_format="csv",
            size_bytes=0,
            storage_key=f"datasets/{org.id}/demo/demo_10k.csv",
            columns=[{"name": c, "data_type": "string"} for c in demo_dataset_columns()],
            column_mappings={c: c for c in demo_dataset_columns()},
            row_count=records,
            status=DatasetStatus.READY.value,
            created_by=admin.id,
        )
        db.add(dataset)
        await db.flush()

        rows = generate_demo_records(records)
        for i, row in enumerate(rows):
            db.add(
                Record(
                    organization_id=org.id,
                    dataset_id=dataset.id,
                    project_id=project.id,
                    row_number=i + 1,
                    original_data=row,
                    normalized_data={},
                    status=RecordStatus.PENDING.value,
                )
            )
        await db.flush()

    # Kick off the demo processing job
    if not skip_job:
        from app.models.job import ProcessingJob

        running = (
            await db.execute(
                select(ProcessingJob.id).where(
                    ProcessingJob.dataset_id == dataset.id,
                    ProcessingJob.status.in_([JobStatus.QUEUED.value, JobStatus.RUNNING.value]),
                )
            )
        ).first()
        if not running:
            job = ProcessingJob(
                organization_id=org.id,
                project_id=project.id,
                dataset_id=dataset.id,
                job_type="PROCESS",
                status=JobStatus.QUEUED.value,
                total_rows=dataset.row_count,
                created_by=admin.id,
            )
            db.add(job)
            await db.flush()
            dataset.status = DatasetStatus.PROCESSING.value

            from app.queue.threadpool import get_runner

            await get_runner().submit(str(job.id), "PROCESS")

    return {"admin": admin_email, "org": str(org.id), "project": str(project.id), "dataset": str(dataset.id)}


async def _main() -> None:
    logging.basicConfig(level=logging.INFO)
    records = 10000
    for arg in sys.argv:
        if arg.startswith("--records="):
            records = int(arg.split("=")[1])
    async with SessionLocal() as db:
        info = await seed_all(db, records=records, skip_job="--no-job" in sys.argv)
        await db.commit()
    print(f"Seed complete. Admin: {info['admin']} / {settings.seed_admin_password}")


if __name__ == "__main__":
    asyncio.run(_main())
