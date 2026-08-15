"""Integration tests: dataset upload and import (CSV, XLSX, JSON, JSONL)."""
import io

from tests.helpers import await_import_job, create_project, upload_csv


async def test_csv_upload_and_import(client, org_a):
    project = await create_project(client, org_a["headers"])
    dataset = await upload_csv(
        client,
        org_a["headers"],
        project["id"],
        [
            {"company_name": "Alpha Corp", "email": "alpha@corp.com"},
            {"company_name": "Beta LLC", "email": "beta@llc.com"},
        ],
    )
    assert dataset["status"] in ("UPLOADING", "UPLOADED", "READY")

    job = await await_import_job(client, org_a["headers"], project["id"], dataset["id"])
    assert job["status"] == "COMPLETED"
    assert job["total_rows"] == 2

    summary = await client.get(
        f"/api/v1/records/summary?dataset_id={dataset['id']}", headers=org_a["headers"]
    )
    assert summary.status_code == 200
    assert summary.json()["total"] == 2


async def test_xlsx_upload(client, org_a):
    import openpyxl

    project = await create_project(client, org_a["headers"])
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["email", "company_name"])
    ws.append(["x@example.com", "X Corp"])
    ws.append(["y@example.com", "Y Corp"])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=org_a["headers"],
        data={"project_id": project["id"], "name": "x.xlsx"},
        files={"file": ("x.xlsx", buf.read(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp.status_code == 201, resp.text
    dataset = resp.json()
    job = await await_import_job(client, org_a["headers"], project["id"], dataset["id"])
    assert job["status"] == "COMPLETED"
    assert job["total_rows"] == 2


async def test_json_and_jsonl_upload(client, org_a):
    project = await create_project(client, org_a["headers"])

    json_bytes = b'[{"email": "a@example.com"}, {"email": "b@example.com"}]'
    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=org_a["headers"],
        data={"project_id": project["id"], "name": "d.json"},
        files={"file": ("d.json", json_bytes, "application/json")},
    )
    assert resp.status_code == 201, resp.text
    job = await await_import_job(client, org_a["headers"], project["id"], resp.json()["id"])
    assert job["total_rows"] == 2

    jsonl_bytes = b'{"email": "c@example.com"}\n{"email": "d@example.com"}\n'
    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=org_a["headers"],
        data={"project_id": project["id"], "name": "d.jsonl"},
        files={"file": ("d.jsonl", jsonl_bytes, "application/x-ndjson")},
    )
    assert resp.status_code == 201, resp.text
    job = await await_import_job(client, org_a["headers"], project["id"], resp.json()["id"])
    assert job["total_rows"] == 2


async def test_malformed_csv_does_not_break_import(client, org_a):
    """Blank lines, ragged rows, and odd quotes are tolerated."""
    project = await create_project(client, org_a["headers"])
    content = (
        b"email,company_name\n"
        b"a@example.com,Alpha\n"
        b"\n"
        b"b@example.com,Beta,EXTRA\n"
        b" , \n"
    )
    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=org_a["headers"],
        data={"project_id": project["id"], "name": "messy.csv"},
        files={"file": ("messy.csv", content, "text/csv")},
    )
    assert resp.status_code == 201, resp.text
    job = await await_import_job(client, org_a["headers"], project["id"], resp.json()["id"])
    assert job["status"] == "COMPLETED"
    assert job["total_rows"] >= 2


async def test_rejects_bad_format(client, org_a):
    project = await create_project(client, org_a["headers"])
    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=org_a["headers"],
        data={"project_id": project["id"], "name": "x.exe"},
        files={"file": ("x.exe", b"hello", "application/octet-stream")},
    )
    assert resp.status_code == 422


async def test_empty_file_rejected(client, org_a):
    project = await create_project(client, org_a["headers"])
    resp = await client.post(
        "/api/v1/datasets/upload",
        headers=org_a["headers"],
        data={"project_id": project["id"], "name": "empty.csv"},
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert resp.status_code == 422
