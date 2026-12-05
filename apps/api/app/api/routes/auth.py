import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.deps import get_current_user
from app.core.rate_limit import limiter
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.db import get_db
from app.models.enums import AuthProvider, Role
from app.models.organization import Organization
from app.models.user import RefreshSession, RoleGrant, User
from app.schemas.auth import LoginRequest, LoginResponse, SetupRequest, SetupStatus
from app.services.audit import record_event
from app.services.oidc import OIDCError, build_authorization_url, exchange_code_for_claims, generate_pkce_pair
from app.services.users import serialize_user

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()

COOKIE_KW = dict(httponly=True, samesite="lax", secure=settings.app_env == "production")


@router.get("/setup-status", response_model=SetupStatus)
async def setup_status(db: AsyncSession = Depends(get_db)) -> SetupStatus:
    org = (await db.execute(select(Organization))).scalars().first()
    return SetupStatus(
        is_configured=org is not None,
        organization_name=org.display_name if org else None,
        oidc_available=settings.oidc_configured,
    )


@router.post("/setup", response_model=LoginResponse)
@limiter.limit("3/hour")
async def setup(request: Request, payload: SetupRequest, response: Response, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    existing = (await db.execute(select(Organization))).scalars().first()
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "WorkLoom is already configured for this instance.")

    org = Organization(name=payload.organization_name, display_name=payload.organization_name)
    db.add(org)
    await db.flush()

    admin = User(
        org_id=org.id,
        email=payload.admin_email.lower(),
        full_name=payload.admin_full_name,
        password_hash=hash_password(payload.admin_password),
        auth_provider=AuthProvider.LOCAL,
    )
    db.add(admin)
    await db.flush()
    db.add(RoleGrant(user_id=admin.id, role=Role.ADMIN))
    await db.flush()

    await record_event(
        db,
        org_id=org.id,
        actor_user_id=admin.id,
        action="org.setup_completed",
        object_type="organization",
        object_id=str(org.id),
    )

    await _issue_session(response, db, admin)
    await db.commit()
    return LoginResponse(user=await serialize_user(db, admin))


@router.post("/login", response_model=LoginResponse)
@limiter.limit("10/minute")
async def login(request: Request, payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    user = (await db.execute(select(User).where(User.email == payload.email.lower()))).scalar_one_or_none()

    if not user or user.auth_provider != AuthProvider.LOCAL or not user.password_hash:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password.")

    if not verify_password(payload.password, user.password_hash):
        await record_event(
            db,
            org_id=user.org_id,
            actor_user_id=user.id,
            action="auth.login",
            object_type="user",
            object_id=str(user.id),
            outcome="denied",
        )
        await db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password.")

    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated.")

    await _issue_session(response, db, user)
    await record_event(
        db, org_id=user.org_id, actor_user_id=user.id, action="auth.login", object_type="user", object_id=str(user.id)
    )
    await db.commit()
    return LoginResponse(user=await serialize_user(db, user))


@router.post("/refresh", response_model=LoginResponse)
@limiter.limit("30/minute")
async def refresh(
    request: Request,
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    if not refresh_token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No session to refresh.")

    token_hash = hash_refresh_token(refresh_token)
    session = (
        await db.execute(select(RefreshSession).where(RefreshSession.token_hash == token_hash))
    ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    if not session or session.revoked_at is not None or session.expires_at < now:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired. Please sign in again.")

    user = (await db.execute(select(User).where(User.id == session.user_id))).scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account no longer available.")

    session.revoked_at = now  # rotate refresh token on every use
    await _issue_session(response, db, user)
    await db.commit()
    return LoginResponse(user=await serialize_user(db, user))


@router.get("/me", response_model=LoginResponse)
async def me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> LoginResponse:
    return LoginResponse(user=await serialize_user(db, user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
) -> None:
    if refresh_token:
        token_hash = hash_refresh_token(refresh_token)
        session = (
            await db.execute(select(RefreshSession).where(RefreshSession.token_hash == token_hash))
        ).scalar_one_or_none()
        if session and session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
            await db.commit()
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")


_OIDC_FLOW_COOKIE_KW = dict(httponly=True, samesite="lax", secure=settings.app_env == "production", max_age=600)


@router.get("/oidc/login")
@limiter.limit("20/minute")
async def oidc_login(request: Request, response: Response) -> RedirectResponse:
    if not settings.oidc_configured:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Single sign-on is not configured.")

    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    verifier, challenge = generate_pkce_pair()

    try:
        auth_url = await build_authorization_url(settings, state=state, nonce=nonce, code_challenge=challenge)
    except OIDCError as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc)) from exc

    redirect = RedirectResponse(auth_url, status_code=status.HTTP_302_FOUND)
    redirect.set_cookie("oidc_state", state, **_OIDC_FLOW_COOKIE_KW)
    redirect.set_cookie("oidc_nonce", nonce, **_OIDC_FLOW_COOKIE_KW)
    redirect.set_cookie("oidc_verifier", verifier, **_OIDC_FLOW_COOKIE_KW)
    return redirect


@router.get("/oidc/callback")
async def oidc_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    oidc_state: str | None = Cookie(default=None),
    oidc_nonce: str | None = Cookie(default=None),
    oidc_verifier: str | None = Cookie(default=None),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    failure_redirect = RedirectResponse(f"{settings.frontend_base_url}/login?sso_error=1", status_code=status.HTTP_302_FOUND)

    if error or not code or not state or not oidc_state or state != oidc_state or not oidc_nonce or not oidc_verifier:
        return failure_redirect

    try:
        claims = await exchange_code_for_claims(settings, code=code, code_verifier=oidc_verifier, nonce=oidc_nonce)
    except OIDCError:
        return failure_redirect

    # Single organization per deployment (see README) — OIDC users join the one org that exists.
    org = (await db.execute(select(Organization))).scalars().first()
    if org is None:
        return failure_redirect

    user = (await db.execute(select(User).where(User.email == claims.email))).scalar_one_or_none()
    if user is None:
        user = User(
            org_id=org.id,
            email=claims.email,
            full_name=claims.full_name,
            auth_provider=AuthProvider.OIDC,
            oidc_subject=claims.subject,
        )
        db.add(user)
        await db.flush()
        db.add(RoleGrant(user_id=user.id, role=Role.EMPLOYEE))
        await record_event(
            db, org_id=org.id, actor_user_id=user.id, action="user.provisioned_via_oidc",
            object_type="user", object_id=str(user.id), metadata={"email": claims.email},
        )
    elif not user.is_active:
        return failure_redirect
    elif user.auth_provider != AuthProvider.OIDC:
        # An existing local account with this email — link it rather than creating a duplicate.
        user.auth_provider = AuthProvider.OIDC
        user.oidc_subject = claims.subject

    redirect = RedirectResponse(f"{settings.frontend_base_url}/overview", status_code=status.HTTP_302_FOUND)
    await _issue_session(redirect, db, user)
    await record_event(
        db, org_id=user.org_id, actor_user_id=user.id, action="auth.login", object_type="user",
        object_id=str(user.id), metadata={"provider": "oidc"},
    )
    await db.commit()

    redirect.delete_cookie("oidc_state")
    redirect.delete_cookie("oidc_nonce")
    redirect.delete_cookie("oidc_verifier")
    return redirect


async def _issue_session(response: Response, db: AsyncSession, user: User) -> None:
    access_token = create_access_token(user.id, user.org_id)
    raw_refresh, refresh_hash, expires_at = generate_refresh_token()
    db.add(RefreshSession(user_id=user.id, token_hash=refresh_hash, expires_at=expires_at))
    response.set_cookie("access_token", access_token, max_age=settings.access_token_minutes * 60, **COOKIE_KW)
    response.set_cookie("refresh_token", raw_refresh, max_age=settings.refresh_token_days * 86400, **COOKIE_KW)
