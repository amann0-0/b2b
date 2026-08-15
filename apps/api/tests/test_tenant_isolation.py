"""Integration tests: tenant isolation between two organizations."""
from tests.helpers import (
    await_import_job,
    create_project,
    start_processing,
    upload_csv,
    wait_for_job,
)


async def test_org_a_cannot_see_org_b_projects(client, org_a, org_b):
    pa = await create_project(client, org_a["headers"], name="Org A Secret")
    await create_project(client, org_b["headers"], name="Org B Secret")

    list_a = await client.get("/api/v1/projects", headers=org_a["headers"])
    names_a = [p["name"] for p in list_a.json()]
    assert "Org A Secret" in names_a
    assert "Org B Secret" not in names_a

    # Direct access to B's project id must 404
    resp = await client.get(f"/api/v1/projects/{pa['id']}", headers=org_b["headers"])
    assert resp.status_code == 404


async def test_org_a_cannot_read_org_b_datasets(client, org_a, org_b):
    pa = await create_project(client, org_a["headers"])
    pb = await create_project(client, org_b["headers"])
    da = await upload_csv(
        client, org_a["headers"], pa["id"],
        [{"email": "a@secret.com", "company_name": "Secret A"}],
    )
    db_ = await upload_csv(
        client, org_b["headers"], pb["id"],
        [{"email": "b@secret.com", "company_name": "Secret B"}],
    )

    resp = await client.get(f"/api/v1/datasets/{da['id']}", headers=org_b["headers"])
    assert resp.status_code == 404

    resp = await client.get(f"/api/v1/datasets/{db_['id']}", headers=org_a["headers"])
    assert resp.status_code == 404


async def test_org_b_cannot_process_org_a_dataset(client, org_a, org_b):
    pa = await create_project(client, org_a["headers"])
    da = await upload_csv(
        client, org_a["headers"], pa["id"],
        [{"email": "x@example.com", "company_name": "X"}],
    )
    resp = await client.post(
        "/api/v1/jobs", headers=org_b["headers"], json={"dataset_id": da["id"]}
    )
    assert resp.status_code == 404


async def test_org_a_cannot_see_org_b_reviews(client, org_a, org_b):
    pa = await create_project(client, org_a["headers"])
    da = await upload_csv(
        client, org_a["headers"], pa["id"],
        [
            {"email": "c@example.com", "company_name": "Uncertain", "website": "broken-url", "description": "Welcome to our site. More details coming soon."},
        ],
    )
    await await_import_job(client, org_a["headers"], pa["id"], da["id"])

    await start_processing(client, org_a["headers"], da["id"])
    jobs = await client.get(f"/api/v1/jobs?project_id={pa['id']}", headers=org_a["headers"])
    proc_job = [j for j in jobs.json() if j["job_type"] == "PROCESS" and j["dataset_id"] == da["id"]]
    assert proc_job, "processing job not created"
    await wait_for_job(client, org_a["headers"], proc_job[0]["id"])

    reviews_a = await client.get(f"/api/v1/reviews?project_id={pa['id']}", headers=org_a["headers"])
    assert reviews_a.status_code == 200
    assert reviews_a.json()["total"] >= 1
    # Org B can call the same endpoint but sees nothing (no cross-tenant leak)
    reviews_b = await client.get(f"/api/v1/reviews?project_id={pa['id']}", headers=org_b["headers"])
    assert reviews_b.status_code == 200
    assert reviews_b.json()["total"] == 0
    assert reviews_b.json()["items"] == []


async def test_wrong_org_header_rejected(client, org_a):
    await create_project(client, org_a["headers"])
    resp = await client.get(
        "/api/v1/projects", headers={"Authorization": org_a["headers"]["Authorization"], "X-Organization-Id": "00000000-0000-0000-0000-000000000000"}
    )
    assert resp.status_code == 403
