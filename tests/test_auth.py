"""Tests for authentication, demo credentials login, and token verification."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.auth import UserAccountRecord
from backend.app.services.auth_service import DEMO_EMAIL, DEMO_PASSWORD, DEMO_SESSION_ID


def test_demo_login_register_and_me_verification(client: TestClient) -> None:
    init_db()
    test_email = f"cand-{uuid.uuid4().hex[:8]}@example.com"
    try:
        # 1. Demo credentials login
        demo_resp = client.post(
            "/api/v1/auth/login",
            json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD},
        )
        assert demo_resp.status_code == 200, demo_resp.text
        demo_data = demo_resp.json()
        assert demo_data["user"]["email"] == DEMO_EMAIL
        assert demo_data["user"]["candidate_session_id"] == DEMO_SESSION_ID
        assert demo_data["user"]["is_demo"] is True

        # 2. Register new account with isolated candidate_session_id
        reg_resp = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Test Candidate",
                "email": test_email,
                "password": "Password123",
            },
        )
        assert reg_resp.status_code == 201, reg_resp.text
        reg_data = reg_resp.json()
        assert reg_data["user"]["candidate_session_id"].startswith("user-")
        token = reg_data["access_token"]

        # 3. Duplicate email rejected (409)
        dup_resp = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Dup",
                "email": test_email,
                "password": "Password123",
            },
        )
        assert dup_resp.status_code == 409

        # 4. Wrong password rejected (401)
        bad_resp = client.post(
            "/api/v1/auth/login",
            json={"email": test_email, "password": "wrong-password"},
        )
        assert bad_resp.status_code == 401

        # 5. /me validates Bearer token
        me_resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["email"] == test_email
    finally:
        db = get_session_factory()()
        try:
            db.execute(delete(UserAccountRecord).where(UserAccountRecord.email == test_email))
            db.commit()
        finally:
            db.close()
