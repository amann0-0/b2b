"""Integration tests: rules CRUD, webhooks, API keys, usage."""
from tests.helpers import (
    await_import_job,
    create_project,
    start_processing,
    upload_csv,
    wait_for_job,
)


async def test_rule_crud_and_versioning(client, org_a):
    project = await create_project(client, org_a["headers"])
    rule_json = {
        "logic": "AND",
        "rules": [
            {"name": "active", "field": "website_status", "operator": "equals", "value": "ACTIVE"},
        ],
    }
    resp = await client.post(
        f"/api/v1/rules?project_id={project['id']}",
        headers=org_a["headers"],
        json={"name": "Site Active", "description": "Website must be active", "rule_json": rule_json},
    )
    assert resp.status_code == 201, resp.text
    rule = resp.json()
    assert rule["version"] == 1

    # update creates a new version
    resp = await client.patch(
        f"/api/v1/rules/{rule['id']}",
        headers=org_a["headers"],
        json={"rule_json": {"logic": "AND", "rules": [{"name": "active", "field": "website_status", "operator": "equals", "value": "ACTIVE"}, {"name": "email", "field": "email", "operator": "exists"}]}},
    )
    assert resp.status_code == 200
    assert resp.json()["version"] == 2

    versions = await client.get(f"/api/v1/rules/{rule['id']}/versions", headers=org_a["headers"])
    assert versions.status_code == 200
    assert len(versions.json()) == 2


async def test_rule_validation_rejects_bad_operator(client, org_a):
    project = await create_project(client, org_a["headers"])
    resp = await client.post(
        f"/api/v1/rules?project_id={project['id']}",
        headers=org_a["headers"],
        json={
            "name": "Bad",
            "rule_json": {"logic": "AND", "rules": [{"field": "x", "operator": "frobnicate", "value": 1}]},
        },
    )
    assert resp.status_code == 422


async def test_webhook_crud_and_delivery(client, org_a):
    resp = await client.post(
        "/api/v1/webhooks",
        headers=org_a["headers"],
        json={"name": "proj events", "url": "https://example.invalid/hook", "events": ["processing.completed"]},
    )
    assert resp.status_code == 201, resp.text
    webhook = resp.json()
    assert webhook["is_active"]

    listed = await client.get("/api/v1/webhooks", headers=org_a["headers"])
    assert len(listed.json()) == 1

    updated = await client.patch(
        f"/api/v1/webhooks/{webhook['id']}",
        headers=org_a["headers"],
        json={"is_active": False},
    )
    assert updated.json()["is_active"] is False

    deleted = await client.delete(f"/api/v1/webhooks/{webhook['id']}", headers=org_a["headers"])
    assert deleted.status_code == 204


async def test_api_key_lifecycle(client, org_a):
    resp = await client.post(
        "/api/v1/api-keys", headers=org_a["headers"], json={"name": "CI", "scopes": ["records:read"]}
    )
    assert resp.status_code == 201, resp.text
    key = resp.json()
    assert key["full_key"].startswith("dq_")
    assert key["key_prefix"] == key["full_key"][3:13]

    listed = await client.get("/api/v1/api-keys", headers=org_a["headers"])
    assert len(listed.json()) == 1

    revoke = await client.delete(f"/api/v1/api-keys/{key['id']}", headers=org_a["headers"])
    assert revoke.status_code == 204

    listed = await client.get("/api/v1/api-keys", headers=org_a["headers"])
    assert listed.json()[0]["is_active"] is False


async def test_usage_tracking(client, org_a):
    await create_project(client, org_a["headers"])
    usage = await client.get("/api/v1/usage", headers=org_a["headers"])
    assert usage.status_code == 200
    assert "records_processed" in usage.json()

    plan = await client.get("/api/v1/usage/plan", headers=org_a["headers"])
    assert plan.status_code == 200
    assert plan.json()["plan"] == "FREE"
    assert "limits" in plan.json()


async def test_rules_affect_decisions(client, org_a):
    """A qualification rule change should change outcomes for the same data."""
    project = await create_project(client, org_a["headers"], name="Strict Project")
    # Override with strict rules: only email domains ending .com qualify
    resp = await client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=org_a["headers"],
        json={
            "processing_rules": {
                "exclusion": {"logic": "OR", "rules": []},
                "qualification": {
                    "logic": "AND",
                    "rules": [
                        {"name": "com_email", "field": "email", "operator": "ends_with", "value": ".com"},
                    ],
                },
            },
            "status": "READY",
        },
    )
    assert resp.status_code == 200

    rows = [
        {"email": "ok@domain.com", "company_name": "A"},
        {"email": "ok@domain.org", "company_name": "B"},
    ]
    dataset = await upload_csv(client, org_a["headers"], project["id"], rows)
    await await_import_job(client, org_a["headers"], project["id"], dataset["id"])

    job = await start_processing(client, org_a["headers"], dataset["id"])
    done = await wait_for_job(client, org_a["headers"], job["id"])
    assert done["status"] == "COMPLETED"
    assert done["qualified_count"] == 1
    assert done["review_count"] == 1
