"""Authentication service using PBKDF2 password hashing and HMAC-SHA256 tokens."""

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.models.auth import UserAccountRecord
from backend.app.schemas.auth import (
    AuthTokenResponse,
    AuthUserView,
    LoginRequest,
    RegisterRequest,
)

DEMO_EMAIL = "demo@mocksarthi.ai"
DEMO_PASSWORD = "Demo@1234"
DEMO_FULL_NAME = "Demo Candidate"
DEMO_SESSION_ID = "streamlit-local-session"


def _hash_password(password: str, salt: str | None = None) -> str:
    used_salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), used_salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${used_salt}${dk.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        _, salt, expected_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    actual = _hash_password(password, salt=salt)
    return hmac.compare_digest(actual, stored_hash)


def _token_secret(settings: Settings) -> bytes:
    secret = (
        settings.recording_token_secret
        or settings.postgres_password
        or "mocksarthi-local-dev-auth-secret"
    )
    return secret.encode("utf-8")


def _issue_token(user: UserAccountRecord, settings: Settings, ttl_seconds: int = 86400 * 7) -> str:
    payload = {
        "sub": user.id,
        "email": user.email,
        "sid": user.candidate_session_id,
        "exp": int(time.time()) + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_token_secret(settings), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_access_token(token: str, settings: Settings) -> dict:
    try:
        b64, sig = token.split(".", 1)
    except ValueError as exc:
        raise MockSarthiError("Invalid authentication token.", status_code=401) from exc

    expected_sig = hmac.new(_token_secret(settings), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise MockSarthiError("Invalid authentication signature.", status_code=401)

    padded = b64 + "=" * (-len(b64) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception as exc:
        raise MockSarthiError("Malformed authentication token.", status_code=401) from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise MockSarthiError("Session expired. Please sign in again.", status_code=401)
    return payload


def _to_user_view(user: UserAccountRecord) -> AuthUserView:
    return AuthUserView(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        candidate_session_id=user.candidate_session_id,
        is_demo=user.is_demo,
    )


def ensure_demo_user(db: Session) -> UserAccountRecord:
    existing = db.execute(
        select(UserAccountRecord).where(UserAccountRecord.email == DEMO_EMAIL)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    demo = UserAccountRecord(
        id=str(uuid.uuid4()),
        email=DEMO_EMAIL,
        full_name=DEMO_FULL_NAME,
        password_hash=_hash_password(DEMO_PASSWORD),
        candidate_session_id=DEMO_SESSION_ID,
        is_demo=True,
    )
    db.add(demo)
    db.commit()
    db.refresh(demo)
    return demo


def register_user(db: Session, settings: Settings, request: RegisterRequest) -> AuthTokenResponse:
    email = request.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise MockSarthiError("Please enter a valid email address.", status_code=422)

    existing = db.execute(
        select(UserAccountRecord).where(UserAccountRecord.email == email)
    ).scalar_one_or_none()
    if existing is not None:
        raise MockSarthiError("An account with this email already exists.", status_code=409)

    user = UserAccountRecord(
        id=str(uuid.uuid4()),
        email=email,
        full_name=request.full_name.strip(),
        password_hash=_hash_password(request.password),
        candidate_session_id=f"user-{uuid.uuid4().hex[:12]}",
        is_demo=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return AuthTokenResponse(
        access_token=_issue_token(user, settings),
        user=_to_user_view(user),
    )


def login_user(db: Session, settings: Settings, request: LoginRequest) -> AuthTokenResponse:
    email = request.email.strip().lower()
    if email == DEMO_EMAIL:
        ensure_demo_user(db)

    user = db.execute(
        select(UserAccountRecord).where(UserAccountRecord.email == email)
    ).scalar_one_or_none()
    if user is None or not _verify_password(request.password, user.password_hash):
        raise MockSarthiError("Invalid email or password.", status_code=401)

    return AuthTokenResponse(
        access_token=_issue_token(user, settings),
        user=_to_user_view(user),
    )


def get_user_from_token(db: Session, settings: Settings, token: str) -> AuthUserView:
    payload = verify_access_token(token, settings)
    user = db.get(UserAccountRecord, payload.get("sub"))
    if user is None:
        raise MockSarthiError("Account not found.", status_code=401)
    return _to_user_view(user)
