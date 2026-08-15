"""Shared helpers for integration tests (also imported by conftest)."""
from __future__ import annotations

import asyncio
import csv
import io

from httpx import AsyncClient


def make_csv(rows: list[dict[str, str]]) -> bytes:
    if not rows:
        return b""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


async def register_user(
    client: AsyncClient,
    email: str,
    password: str = "password123",
    full_name: str = "Test User",
    org_name: str = "Test Org",
) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "organization_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    orgs = await client.get(
        "/api/v1/auth/organizations", headers={"Authorization": f"Bearer {token}"}
    )
    assert orgs.status_code == 200
    org = orgs.json()[0]
    headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": org["id"]}
    return {"token": token, "org": org, "headers": headers, "user_email": email}


async def wait_for_job(client: AsyncClient, headers: dict, job_id: str, timeout: float = 120.0):
    """Poll a job until it reaches a terminal state."""
    import time

    start = time.monotonic()
    while time.monotonic() - start < timeout:
        resp = await client.get(f"/api/v1/jobs/{job_id}", headers=headers)
        assert resp.status_code == 200, resp.text
        job = resp.json()
        if job["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            return job
        await asyncio.sleep(0.2)
    raise TimeoutError(f"Job {job_id} did not finish within {timeout}s")


async def create_project(client: AsyncClient, headers: dict, name: str = "Test Project") -> dict:
    resp = await client.post(
        "/api/v1/projects",
        headers=headers,
        json={
            "name": name,
            "project_type": "bpo_qualification",
            "enrichment_settings": {
                "website_validation": False,
                "dedupe_enabled": True,
                "dedupe_keys": ["email", "website", "company_name", "phone"],
            },
            "ai_settings": {"enabled": True},
            "processing_rules": {
                "exclusion": {
                    "logic": "OR",
                    "rules": [
                        {"name": "exclude_high_risk", "field": "risk_level", "operator": "equals", "value": "HIGH_RISK"},
                    ],
                },
                "qualification": {
                    "logic": "AND",
                    "rules": [
                        {"name": "has_email", "field": "email", "operator": "exists"},
                        {"name": "business_ok", "field": "classifications.business_type", "operator": "in", "value": ["business", "marketplace", "nonprofit", "government", "educational"]},
                    ],
                },
                "review": {
                    "logic": "OR",
                    "rules": [
                        {"name": "low_conf", "field": "confidence", "operator": "less_than", "value": 0.3},
                    ],
                },
                "min_confidence": 0.0,
                "risk_threshold": "HIGH_RISK",
            },
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def upload_csv(
    client: AsyncClient,
    headers: dict,
    project_id: str,
    rows: list[dict[str, str]],
    name: str = "data.csv",
) -> dict:
    content = make_csv(rows)
    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=headers,
        data={"project_id": project_id, "name": name},
        files={"file": (name, content, "text/csv")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def start_processing(client: AsyncClient, headers: dict, dataset_id: str) -> dict:
    resp = await client.post("/api/v1/jobs", headers=headers, json={"dataset_id": dataset_id})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def await_import_job(
    client: AsyncClient, headers: dict, project_id: str, dataset_id: str, timeout: float = 60.0
) -> dict:
    jobs = await client.get(f"/api/v1/jobs?project_id={project_id}", headers=headers)
    import_job = [
        j
        for j in jobs.json()
        if j["job_type"] == "IMPORT" and j["dataset_id"] == dataset_id
    ]
    assert import_job, "import job not created"
    return await wait_for_job(client, headers, import_job[0]["id"], timeout=timeout)
