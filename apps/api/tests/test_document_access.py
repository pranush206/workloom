"""Covers acceptance criteria #5 (unauthorized employee cannot retrieve or download a document) at
the document-metadata layer — upload, visibility, and listing/detail access control. Does not
require an AI provider: ingestion will sit in 'queued' status since no worker runs in-process during
tests, which is irrelevant here since these tests check metadata-level access, not retrieval.
"""

import uuid

from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.conftest import unique_email


async def _login(email: str, password: str) -> AsyncClient:
    transport = ASGITransport(app=app)
    ac = AsyncClient(transport=transport, base_url="http://test")
    response = await ac.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return ac


async def _make_employee(admin_client: AsyncClient, *, department_ids=None) -> tuple[str, str, dict]:
    email = unique_email("doc-employee")
    password = "employee-password-1"
    resp = await admin_client.post(
        "/api/users",
        json={
            "full_name": "Doc Employee", "email": email, "temporary_password": password,
            "roles": [{"role": "employee"}], "department_ids": department_ids or [],
        },
    )
    assert resp.status_code == 201, resp.text
    return email, password, resp.json()


async def _upload(client: AsyncClient, *, title: str, visibility: str, department_id: str | None = None):
    data = {"title": title, "visibility": visibility, "tags": "[]"}
    if department_id:
        data["department_id"] = department_id
    files = {"file": ("note.txt", b"Some confidential test content.", "text/plain")}
    return await client.post("/api/documents", data=data, files=files)


async def test_private_document_invisible_to_other_employees(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    owner_email, owner_pw, _ = await _make_employee(admin)
    other_email, other_pw, _ = await _make_employee(admin)

    owner_client = await _login(owner_email, owner_pw)
    upload = await _upload(owner_client, title=f"Private-{uuid.uuid4().hex[:8]}", visibility="private")
    assert upload.status_code == 201, upload.text
    document_id = upload.json()["id"]

    other_client = await _login(other_email, other_pw)
    listing = await other_client.get("/api/documents")
    assert all(d["id"] != document_id for d in listing.json())

    detail = await other_client.get(f"/api/documents/{document_id}")
    assert detail.status_code == 404  # not "403" — existence itself isn't revealed


async def test_private_document_visible_to_owner(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    owner_email, owner_pw, _ = await _make_employee(admin)

    owner_client = await _login(owner_email, owner_pw)
    upload = await _upload(owner_client, title=f"Private-{uuid.uuid4().hex[:8]}", visibility="private")
    document_id = upload.json()["id"]

    detail = await owner_client.get(f"/api/documents/{document_id}")
    assert detail.status_code == 200


async def test_department_document_visible_only_to_department_members(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])

    dept_resp = await admin.post("/api/departments", json={"name": f"DocDept-{uuid.uuid4().hex[:8]}"})
    dept_id = dept_resp.json()["id"]

    member_email, member_pw, _ = await _make_employee(admin, department_ids=[dept_id])
    outsider_email, outsider_pw, _ = await _make_employee(admin)

    member_client = await _login(member_email, member_pw)
    upload = await _upload(member_client, title=f"DeptDoc-{uuid.uuid4().hex[:8]}", visibility="department", department_id=dept_id)
    assert upload.status_code == 201, upload.text
    document_id = upload.json()["id"]

    outsider_client = await _login(outsider_email, outsider_pw)
    detail_denied = await outsider_client.get(f"/api/documents/{document_id}")
    assert detail_denied.status_code == 404

    detail_allowed = await member_client.get(f"/api/documents/{document_id}")
    assert detail_allowed.status_code == 200


async def test_admin_sees_all_documents_regardless_of_visibility(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    owner_email, owner_pw, _ = await _make_employee(admin)

    owner_client = await _login(owner_email, owner_pw)
    upload = await _upload(owner_client, title=f"Private-{uuid.uuid4().hex[:8]}", visibility="private")
    document_id = upload.json()["id"]

    detail = await admin.get(f"/api/documents/{document_id}")
    assert detail.status_code == 200


async def test_deleting_document_removes_it_from_access_immediately(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    owner_email, owner_pw, _ = await _make_employee(admin)

    owner_client = await _login(owner_email, owner_pw)
    upload = await _upload(owner_client, title=f"ToDelete-{uuid.uuid4().hex[:8]}", visibility="org")
    document_id = upload.json()["id"]

    delete = await owner_client.delete(f"/api/documents/{document_id}")
    assert delete.status_code == 204

    detail = await owner_client.get(f"/api/documents/{document_id}")
    assert detail.status_code == 404
