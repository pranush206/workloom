"""Covers acceptance criteria #8 (request reaches proper approver), #9 (rejection prevents
fulfillment), #10 (retrying a mutation does not create duplicates) — and the specific product
requirement that approval routing is deterministic and self-approval is impossible.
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


async def _make_department_with_manager_and_employee(admin_client: AsyncClient):
    dept_resp = await admin_client.post("/api/departments", json={"name": f"Dept-{uuid.uuid4().hex[:8]}"})
    assert dept_resp.status_code == 201, dept_resp.text
    dept = dept_resp.json()

    manager_password = "manager-password-1"
    manager_email = unique_email("manager")
    manager_resp = await admin_client.post(
        "/api/users",
        json={
            "full_name": "Test Manager", "email": manager_email, "temporary_password": manager_password,
            "roles": [{"role": "employee"}], "department_ids": [dept["id"]],
        },
    )
    assert manager_resp.status_code == 201, manager_resp.text
    manager = manager_resp.json()

    set_manager = await admin_client.patch(
        f"/api/departments/{dept['id']}/members/{manager['id']}", json={"is_manager": True}
    )
    assert set_manager.status_code == 200, set_manager.text

    employee_password = "employee-password-1"
    employee_email = unique_email("employee")
    employee_resp = await admin_client.post(
        "/api/users",
        json={
            "full_name": "Test Employee", "email": employee_email, "temporary_password": employee_password,
            "roles": [{"role": "employee"}], "department_ids": [dept["id"]],
        },
    )
    assert employee_resp.status_code == 201, employee_resp.text
    employee = employee_resp.json()

    return dept, (manager_email, manager_password, manager), (employee_email, employee_password, employee)


async def test_request_routes_to_department_manager(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    dept, (mgr_email, mgr_pw, manager), (emp_email, emp_pw, employee) = await _make_department_with_manager_and_employee(admin)

    employee_client = await _login(emp_email, emp_pw)
    create = await employee_client.post(
        "/api/requests",
        json={"request_type": "equipment", "title": "Test monitor", "idempotency_key": str(uuid.uuid4())},
    )
    assert create.status_code == 201, create.text
    body = create.json()
    assert body["approver_id"] == manager["id"]
    assert body["status"] == "pending_approval"


async def test_requester_cannot_approve_own_request(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    dept, _, (emp_email, emp_pw, employee) = await _make_department_with_manager_and_employee(admin)

    employee_client = await _login(emp_email, emp_pw)
    create = await employee_client.post(
        "/api/requests",
        json={"request_type": "equipment", "title": "Self-approval attempt", "idempotency_key": str(uuid.uuid4())},
    )
    request_id = create.json()["id"]

    approve = await employee_client.post(f"/api/requests/{request_id}/approve", json={})
    assert approve.status_code == 403


async def test_non_approver_cannot_approve(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    dept, _, (emp_email, emp_pw, employee) = await _make_department_with_manager_and_employee(admin)
    _, _, (other_email, other_pw, _) = await _make_department_with_manager_and_employee(admin)

    employee_client = await _login(emp_email, emp_pw)
    create = await employee_client.post(
        "/api/requests",
        json={"request_type": "equipment", "title": "Needs real approver", "idempotency_key": str(uuid.uuid4())},
    )
    request_id = create.json()["id"]

    unrelated_client = await _login(other_email, other_pw)
    approve = await unrelated_client.post(f"/api/requests/{request_id}/approve", json={})
    assert approve.status_code == 403


async def test_rejected_request_cannot_be_fulfilled(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    dept, (mgr_email, mgr_pw, manager), (emp_email, emp_pw, employee) = await _make_department_with_manager_and_employee(admin)

    employee_client = await _login(emp_email, emp_pw)
    create = await employee_client.post(
        "/api/requests",
        json={"request_type": "access", "title": "Denied access", "idempotency_key": str(uuid.uuid4())},
    )
    request_id = create.json()["id"]

    manager_client = await _login(mgr_email, mgr_pw)
    reject = await manager_client.post(f"/api/requests/{request_id}/reject", json={"note": "no"})
    assert reject.status_code == 200
    assert reject.json()["status"] == "rejected"

    fulfill = await admin.post(f"/api/requests/{request_id}/fulfill", json={})
    assert fulfill.status_code == 403


async def test_duplicate_submission_with_same_idempotency_key_does_not_duplicate(setup_org):
    admin = await _login(setup_org["admin_email"], setup_org["admin_password"])
    dept, _, (emp_email, emp_pw, employee) = await _make_department_with_manager_and_employee(admin)

    employee_client = await _login(emp_email, emp_pw)
    key = str(uuid.uuid4())
    payload = {"request_type": "equipment", "title": "Retry-safe request", "idempotency_key": key}

    first = await employee_client.post("/api/requests", json=payload)
    second = await employee_client.post("/api/requests", json=payload)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]

    listing = await employee_client.get("/api/requests")
    matching = [r for r in listing.json() if r["title"] == "Retry-safe request"]
    assert len(matching) == 1
