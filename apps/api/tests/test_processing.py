"""Integration tests: processing pipeline, rules, decisions, review, export.

This mirrors the core user journey:
register -> project -> rules -> upload -> process -> review -> export.
"""
from tests.helpers import (
    await_import_job,
    create_project,
    start_processing,
    upload_csv,
    wait_for_job,
)


async def _full_journey(client, org, rows, project_name="Journey Project"):
    project = await create_project(client, org["headers"], name=project_name)
    dataset = await upload_csv(client, org["headers"], project["id"], rows)
    await await_import_job(client, org["headers"], project["id"], dataset["id"])

    job = await start_processing(client, org["headers"], dataset["id"])
    done = await wait_for_job(client, org["headers"], job["id"])
    assert done["status"] == "COMPLETED", done
    return project, dataset, done


def _rows():
    return [
        {
            "company_name": "Acme Cloud Services",
            "website": "https://acmecloud.example",
            "email": "sales@acmecloud.example",
            "country": "USA",
            "description": "Enterprise cloud hosting with subscription plans, monthly pricing, checkout. Our clients include banks.",
        },
        {
            "company_name": "LuckySpin Casino",
            "website": "https://casino.example",
            "email": "support@casino.example",
            "country": "USA",
            "description": "Online gambling and betting. Casino games, sportsbook, slots. Sign up and play now.",
        },
        {
            "company_name": "Acme Cloud Services",
            "website": "https://acmecloud.example",
            "email": "sales@acmecloud.example",
            "country": "USA",
            "description": "Duplicate entry.",
        },
        {
            "company_name": "Uncertain Startup",
            "website": "https://mystery.example",
            "email": "info@mystery.example",
            "country": "India",
            "description": "Welcome to our site. More details coming soon.",
        },
        {
            "company_name": "Mystery Consulting",
            "website": "https://mystery2.example",
            "email": "info@mystery2.example",
            "country": "UK",
            "description": "Website under construction.",
        },
        {
            "company_name": "",
            "website": "",
            "email": "",
            "country": "",
            "description": "",
        },
    ]


async def test_full_processing_journey(client, org_a):
    project, dataset, job = await _full_journey(client, org_a, _rows())

    # The all-blank row is dropped by the importer (noise), so 5 rows remain.
    assert job["total_rows"] == 5
    summary = await client.get(
        f"/api/v1/records/summary?dataset_id={dataset['id']}", headers=org_a["headers"]
    )
    s = summary.json()
    assert s["processed"] == 5
    assert s["qualified"] >= 1
    assert s["rejected"] >= 2  # casino + duplicate
    assert s["review"] >= 2  # both uncertain rows


async def test_decisions_are_explainable(client, org_a):
    project, dataset, job = await _full_journey(client, org_a, _rows())

    records = await client.get(
        f"/api/v1/records?dataset_id={dataset['id']}&page_size=100", headers=org_a["headers"]
    )
    assert records.status_code == 200
    data = records.json()
    assert data["total"] == 5

    decided = [r for r in data["items"] if r["decision"]]
    assert len(decided) == 5
    for item in decided:
        assert item["decision"] in ("QUALIFIED", "REJECTED", "REVIEW_REQUIRED")
        assert item["decision_reason"]  # always explainable
        assert "confidence" in item


async def test_rejected_casino_has_evidence(client, org_a):
    project, dataset, job = await _full_journey(client, org_a, _rows())
    records = await client.get(
        f"/api/v1/records?dataset_id={dataset['id']}&page_size=100", headers=org_a["headers"]
    )
    casino = next(r for r in records.json()["items"] if "casino" in r["original_data"]["website"])
    assert casino["decision"] == "REJECTED"
    assert "exclude_high_risk" in casino["decision_reason"].lower()
    assert casino["failed_rules"] == ["exclude_high_risk"]
    evidence = str(casino["evidence"]).lower()
    assert "gambling" in evidence
    assert "high_risk" in evidence


async def test_review_queue_and_human_decisions(client, org_a):
    project, dataset, job = await _full_journey(client, org_a, _rows())

    reviews = await client.get(
        f"/api/v1/reviews?project_id={project['id']}&dataset_id={dataset['id']}",
        headers=org_a["headers"],
    )
    assert reviews.status_code == 200
    items = reviews.json()["items"]
    assert items, "review queue should be populated from REVIEW_REQUIRED records"

    review = items[0]
    assert review["status"] == "PENDING"

    # approve one review
    resp = await client.post(
        f"/api/v1/reviews/{review['id']}/decide",
        headers=org_a["headers"],
        json={"action": "approve", "note": "Looks good after manual check"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "APPROVED"
    assert resp.json()["final_decision"] == "QUALIFIED"

    # audit log contains the decision
    audit = await client.get("/api/v1/audit-logs", headers=org_a["headers"])
    assert audit.status_code == 200
    actions = [a["action"] for a in audit.json()["items"]]
    assert any("review.approve" in a for a in actions)


async def test_review_reject_and_escalate(client, org_a):
    project, dataset, job = await _full_journey(client, org_a, _rows())
    reviews = await client.get(
        f"/api/v1/reviews?project_id={project['id']}&dataset_id={dataset['id']}",
        headers=org_a["headers"],
    )
    items = reviews.json()["items"]
    reject = await client.post(
        f"/api/v1/reviews/{items[0]['id']}/decide",
        headers=org_a["headers"],
        json={"action": "reject", "note": "No business website found"},
    )
    assert reject.json()["status"] == "REJECTED"
    escalate = await client.post(
        f"/api/v1/reviews/{items[1]['id']}/decide",
        headers=org_a["headers"],
        json={"action": "escalate", "note": "Needs senior review"},
    )
    assert escalate.json()["status"] == "ESCALATED"


async def test_export_qualified_records(client, org_a):
    project, dataset, job = await _full_journey(client, org_a, _rows())

    resp = await client.post(
        "/api/v1/exports",
        headers=org_a["headers"],
        json={"dataset_id": dataset["id"], "file_format": "csv", "filters": {"decision": "QUALIFIED"}},
    )
    assert resp.status_code == 201, resp.text
    export = resp.json()

    import time

    for _ in range(50):
        resp = await client.get(f"/api/v1/exports/{export['id']}", headers=org_a["headers"])
        assert resp.status_code == 200
        if resp.json()["status"] == "COMPLETED":
            break
        time.sleep(0.2)

    export = resp.json()
    assert export["status"] == "COMPLETED"
    assert export["row_count"] >= 1
    assert export["download_url"]

    # fetch the exported content via the local storage signed URL
    content_resp = await client.get(export["download_url"])
    assert content_resp.status_code == 200
    text = content_resp.text
    assert "dq_decision" in text
    assert "QUALIFIED" in text


async def test_export_formats(client, org_a):
    project, dataset, job = await _full_journey(client, org_a, _rows())
    for fmt in ("json", "jsonl", "xlsx"):
        resp = await client.post(
            "/api/v1/exports",
            headers=org_a["headers"],
            json={"dataset_id": dataset["id"], "file_format": fmt},
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["status"] == "QUEUED"


async def test_processing_job_cancel_and_retry(client, org_a):
    project = await create_project(client, org_a["headers"], name="Cancel Project")
    dataset = await upload_csv(client, org_a["headers"], project["id"], _rows())
    await await_import_job(client, org_a["headers"], project["id"], dataset["id"])

    job = await start_processing(client, org_a["headers"], dataset["id"])
    await wait_for_job(client, org_a["headers"], job["id"])

    # retry should be rejected for completed jobs
    retry = await client.post(f"/api/v1/jobs/{job['id']}/retry", headers=org_a["headers"])
    assert retry.status_code == 409
