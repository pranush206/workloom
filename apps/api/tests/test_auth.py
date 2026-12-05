"""Covers acceptance criteria #1 (real user signs in, correct role) and the setup/session lifecycle."""

import pytest


async def test_setup_status_reflects_real_state(client, setup_org):
    response = await client.get("/api/auth/setup-status")
    assert response.status_code == 200
    body = response.json()
    assert body["is_configured"] is True
    assert body["organization_name"] == "WorkLoom Test Co"


async def test_setup_cannot_run_twice(client, setup_org):
    response = await client.post(
        "/api/auth/setup",
        json={
            "organization_name": "Second Org",
            "admin_full_name": "Someone",
            "admin_email": "second@workloom-fixtures.com",
            "admin_password": "whatever-password-1",
        },
    )
    assert response.status_code == 409


async def test_login_wrong_password_rejected(client, setup_org):
    response = await client.post(
        "/api/auth/login", json={"email": setup_org["admin_email"], "password": "not-the-real-password"}
    )
    assert response.status_code == 401


async def test_login_success_sets_cookies_and_returns_correct_role(client, setup_org):
    response = await client.post(
        "/api/auth/login", json={"email": setup_org["admin_email"], "password": setup_org["admin_password"]}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == setup_org["admin_email"]
    assert "admin" in body["user"]["roles"]
    assert "access_token" in response.cookies
    assert "refresh_token" in response.cookies


async def test_me_requires_authentication(client, setup_org):
    response = await client.get("/api/auth/me")
    assert response.status_code == 401


async def test_logout_invalidates_session(client, setup_org):
    login = await client.post(
        "/api/auth/login", json={"email": setup_org["admin_email"], "password": setup_org["admin_password"]}
    )
    assert login.status_code == 200

    me_before = await client.get("/api/auth/me")
    assert me_before.status_code == 200

    logout = await client.post("/api/auth/logout")
    assert logout.status_code == 204

    me_after = await client.get("/api/auth/me")
    assert me_after.status_code == 401
