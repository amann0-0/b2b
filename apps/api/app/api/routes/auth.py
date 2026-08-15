"""Auth routes: register, login, logout, me, password reset, email verify."""
from __future__ import annotations

from datetime import UTC

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import ACCESS_COOKIE, get_current_user
from app.core.rate_limit import check_rate_limit
from app.core.security import decode_access_token
from app.database import get_session
from app.models.organization import Organization
from app.models.user import OrganizationMember, User
from app.schemas import (
    LoginRequest,
    RegisterRequest,
    RequestPasswordReset,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
    VerifyEmailRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_info(request: Request) -> tuple[str, str]:
    ip = request.client.host if request.client else ""
    ua = request.headers.get("user-agent", "")
    return ip, ua


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(
    body: RegisterRequest,
    request: Request,
    db: AsyncSession = Depends(get_session),
):
    await check_rate_limit(f"auth:register:{request.client.host}", 5)
    ip, ua = _client_info(request)
    _, access_token, _, _ = await auth_service.register_user(
        db,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        org_name=body.organization_name,
        ip=ip,
        ua=ua,
    )
    await db.commit()
    return TokenResponse(access_token=access_token)


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_session),
):
    await check_rate_limit(f"auth:login:{request.client.host}", 10)
    ip, ua = _client_info(request)
    _, access_token = await auth_service.login(
        db, email=body.email, password=body.password, ip=ip, ua=ua
    )
    await db.commit()
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=30 * 24 * 3600,
        path="/",
    )
    return TokenResponse(access_token=access_token)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_session),
):
    token = request.cookies.get(ACCESS_COOKIE)
    session_id = None
    if token:
        payload = decode_access_token(token)
        session_id = payload.get("sid") if payload else None
    ip, ua = _client_info(request)
    await auth_service.logout(db, session_id, ip, ua)
    await db.commit()
    response.delete_cookie(ACCESS_COOKIE)


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return UserOut(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        is_email_verified=user.is_email_verified,
        is_platform_owner=user.is_platform_owner,
    )


@router.get("/organizations")
async def my_organizations(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session),
):
    memberships = (
        await db.execute(
            select(OrganizationMember, Organization)
            .join(Organization, Organization.id == OrganizationMember.organization_id)
            .where(OrganizationMember.user_id == user.id)
        )
    ).all()
    return [
        {
            "id": str(org.id),
            "name": org.name,
            "slug": org.slug,
            "plan": org.plan,
            "role": m.role,
        }
        for m, org in memberships
    ]


@router.post("/request-password-reset")
async def request_password_reset(
    body: RequestPasswordReset,
    db: AsyncSession = Depends(get_session),
):
    from datetime import datetime, timedelta

    from app.core.security import generate_token, hash_token

    user = (
        await db.execute(select(User).where(User.email == body.email.lower().strip()))
    ).scalar_one_or_none()
    if user:
        token = generate_token()
        user.password_reset_token = hash_token(token)
        user.password_reset_expires = datetime.now(UTC) + timedelta(hours=1)
        await db.commit()
        # In production an email would be sent with the token.
    return {"message": "If that email exists, a reset link has been sent."}


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_session),
):
    from datetime import datetime

    from app.core.errors import ValidationFailedError
    from app.core.security import hash_password, hash_token

    token_hash = hash_token(body.token)
    user = (
        await db.execute(
            select(User).where(
                User.password_reset_token == token_hash,
                User.password_reset_expires > datetime.now(UTC),
            )
        )
    ).scalar_one_or_none()
    if not user:
        raise ValidationFailedError("Invalid or expired reset token.")
    user.password_hash = hash_password(body.password)
    user.password_reset_token = None
    user.password_reset_expires = None
    await auth_service.revoke_all_sessions(db, user.id)
    await db.commit()
    return {"message": "Password has been reset."}


@router.post("/verify-email")
async def verify_email(
    body: VerifyEmailRequest,
    db: AsyncSession = Depends(get_session),
):
    from app.core.errors import ValidationFailedError

    user = (
        await db.execute(
            select(User).where(User.email_verification_token == body.token)
        )
    ).scalar_one_or_none()
    if not user:
        raise ValidationFailedError("Invalid verification token.")
    user.is_email_verified = True
    user.email_verification_token = None
    await db.commit()
    return {"message": "Email verified."}
