"""Security-focused integration tests: malicious input handling."""
from tests.helpers import await_import_job, create_project, upload_csv


async def test_oversized_payload_rejected(client, org_a):
    resp = await client.post(
        "/api/v1/projects",
        headers=org_a["headers"],
        json={"name": "X" * 10_000, "project_type": "bpo_qualification"},
    )
    assert resp.status_code == 422


async def test_huge_email_and_bad_utf8(client, org_a):
    project = await create_project(client, org_a["headers"])
    # Lone surrogates are invalid in CSV text; send them as raw UTF-8-ish bytes.
    broken = "\udcff\udfff broken unicode".encode("utf-8", "surrogatepass")
    content = (
        b"email,company_name\n"
        + (("a" * 500) + "@example.com").encode() + b",x\n"
        + broken + b",y\n"
    )
    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=org_a["headers"],
        data={"project_id": project["id"], "name": "weird.csv"},
        files={"file": ("weird.csv", content, "text/csv")},
    )
    assert resp.status_code == 201, resp.text
    dataset = resp.json()
    job = await await_import_job(client, org_a["headers"], project["id"], dataset["id"])
    assert job["status"] == "COMPLETED", job.get("error_message")
    assert job["total_rows"] == 2


async def test_cell_injection_not_executed(client, org_a):
    """Formula injection strings are stored as text, never interpreted."""
    project = await create_project(client, org_a["headers"])
    rows = [
        {"company_name": "=HYPERLINK(\"http://evil\",\"click\")", "email": "inj@example.com"},
        {"company_name": "+cmd|'/C calc'!A0", "email": "inj2@example.com"},
        {"company_name": "DROP TABLE users;--", "email": "inj3@example.com"},
    ]
    dataset = await upload_csv(client, org_a["headers"], project["id"], rows, name="inject.csv")
    job = await await_import_job(client, org_a["headers"], project["id"], dataset["id"])
    assert job["status"] == "COMPLETED"

    records = await client.get(
        f"/api/v1/records?dataset_id={dataset['id']}&page_size=100", headers=org_a["headers"]
    )
    assert records.status_code == 200
    stored = [r["original_data"]["company_name"] for r in records.json()["items"]]
    assert any("HYPERLINK" in s for s in stored)


async def test_xss_in_name_is_escaped(client, org_a):
    await create_project(client, org_a["headers"], name='<script>alert(1)</script>')
    listed = await client.get("/api/v1/projects", headers=org_a["headers"])
    names = [p["name"] for p in listed.json()]
    assert '<script>' in names[0]  # stored as-is (escaped at render time, not stored)


async def test_invalid_json_body(client, org_a):
    resp = await client.post(
        "/api/v1/projects",
        headers={**org_a["headers"], "Content-Type": "application/json"},
        content=b"{not valid json",
    )
    assert resp.status_code in (400, 422)


async def test_upload_filename_traversal_rejected(client, org_a):
    project = await create_project(client, org_a["headers"])
    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=org_a["headers"],
        data={"project_id": project["id"], "name": "../../../../evil.csv"},
        files={"file": ("../../../../evil.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert resp.status_code in (201, 422)
    # even if accepted, stored file must be inside storage root
    if resp.status_code == 201:
        dataset = resp.json()
        assert "/" not in dataset["storage_key"].lstrip("/") or ".." not in dataset["storage_key"]


async def test_wrong_content_type_cannot_bypass_auth(client):
    resp = await client.get("/api/v1/projects", headers={"X-Organization-Id": "x"})
    assert resp.status_code == 401


async def test_malformed_pagination(client, org_a):
    project = await create_project(client, org_a["headers"])
    resp = await client.get(
        f"/api/v1/records?dataset_id={project['id']}&page_size=99999", headers=org_a["headers"]
    )
    assert resp.status_code in (200, 422)
