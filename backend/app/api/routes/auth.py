"""API routes for candidate authentication and demo login."""

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.database.session import get_db
from backend.app.schemas.auth import (
    AuthTokenResponse,
    AuthUserView,
    LoginRequest,
    RegisterRequest,
)
from backend.app.services.auth_service import (
    get_user_from_token,
    login_user,
    register_user,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_endpoint(
    request: RegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    return register_user(db=db, settings=settings, request=request)


@router.post("/login", response_model=AuthTokenResponse)
def login_endpoint(
    request: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    return login_user(db=db, settings=settings, request=request)


@router.get("/me", response_model=AuthUserView)
def me_endpoint(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthUserView:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise MockSarthiError("Missing Bearer token.", status_code=401)
    token = authorization.split(" ", 1)[1].strip()
    return get_user_from_token(db=db, settings=settings, token=token)
