from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession, RequestInfoDep, enforce_rate_limit
from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.security import create_access_token
from app.models.enums import SecurityEventType
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    PasswordChange,
    RefreshRequest,
    RegisterRequest,
    SessionInfo,
    SessionList,
)
from app.schemas.common import Message
from app.schemas.user import UserPublic
from app.services import auth_service, token_service
from app.services.security_audit import log_security_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_session(db, user, info) -> LoginResponse:
    """Mint an access token plus a fresh refresh-token family."""
    access = create_access_token(user.id, user.role.value)
    _, raw_refresh = token_service.issue_refresh_token(
        db, user=user, ip=info.ip, user_agent=info.user_agent
    )
    return LoginResponse(
        access_token=access,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_token=raw_refresh,
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        user=UserPublic.model_validate(user),
    )


@router.post("/register", response_model=LoginResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: DbSession, info: RequestInfoDep):
    """Register a user. The first user of a new workspace becomes its administrator."""
    enforce_rate_limit("register", f"{info.ip}:{payload.email.lower()}")
    user, token = auth_service.register(db, payload)
    refresh = token_service.issue_refresh_token(db, user=user, ip=info.ip, user_agent=info.user_agent)
    log_security_event(
        db,
        SecurityEventType.REGISTERED,
        f"New account created for {user.email} ({user.role.value})",
        actor=user,
        ip_address=info.ip,
        user_agent=info.user_agent,
    )
    db.commit()
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_token=refresh[1],
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        user=UserPublic.model_validate(user),
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: DbSession, info: RequestInfoDep):
    """Exchange credentials for an access token + rotating refresh token."""
    enforce_rate_limit("login", f"{info.ip}:{payload.email.lower()}")
    try:
        user, token = auth_service.login(db, payload)
    except AuthenticationError as exc:
        from app.models.user import User

        attempted = db.query(User).filter(User.email == payload.email.lower()).first()
        log_security_event(
            db,
            SecurityEventType.LOGIN_FAILED,
            f"Failed sign-in attempt for {payload.email.lower()}",
            actor_email=payload.email.lower(),
            organization_id=attempted.organization_id if attempted else None,
            ip_address=info.ip,
            user_agent=info.user_agent,
            metadata={"reason": exc.message},
        )
        db.commit()
        raise
    refresh = token_service.issue_refresh_token(db, user=user, ip=info.ip, user_agent=info.user_agent)
    log_security_event(
        db,
        SecurityEventType.LOGIN_SUCCEEDED,
        f"{user.email} signed in",
        actor=user,
        ip_address=info.ip,
        user_agent=info.user_agent,
    )
    db.commit()
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_token=refresh[1],
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        user=UserPublic.model_validate(user),
    )


@router.post("/refresh", response_model=LoginResponse)
def refresh(payload: RefreshRequest, db: DbSession, info: RequestInfoDep):
    """Rotate a refresh token. Presenting a used/revoked token revokes the whole session family."""
    enforce_rate_limit("refresh", f"{info.ip}")
    try:
        user, _record, raw_refresh = token_service.rotate(
            db, raw_token=payload.refresh_token, ip=info.ip, user_agent=info.user_agent
        )
    except AuthenticationError:
        db.commit()  # persist the family revocation / audit row before failing
        raise
    access = create_access_token(user.id, user.role.value)
    log_security_event(
        db,
        SecurityEventType.TOKEN_REFRESHED,
        f"Refresh token rotated for {user.email}",
        actor=user,
        ip_address=info.ip,
        user_agent=info.user_agent,
    )
    db.commit()
    return LoginResponse(
        access_token=access,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_token=raw_refresh,
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        user=UserPublic.model_validate(user),
    )


@router.get("/sessions", response_model=SessionList)
def sessions(db: DbSession, user: CurrentUser):
    """Active refresh-token families for the calling user (one row per login)."""
    rows = token_service.active_sessions(db, user.id)
    items = [
        SessionInfo(
            id=str(row.id),
            ip_address=row.ip_address,
            user_agent=row.user_agent,
            issued_at=row.issued_at.isoformat(),
            expires_at=row.expires_at.isoformat(),
            last_used_at=row.last_used_at.isoformat() if row.last_used_at else None,
            current=False,
        )
        for row in rows
    ]
    return SessionList(items=items, total=len(items))


@router.delete("/sessions/{session_id}", response_model=Message)
def revoke_session(session_id: uuid.UUID, db: DbSession, user: CurrentUser, info: RequestInfoDep):
    """Revoke one session family (sign out a specific device)."""
    if not token_service.revoke_session(db, user_id=user.id, session_id=session_id):
        raise AuthenticationError("Session not found")
    log_security_event(
        db,
        SecurityEventType.SESSION_REVOKED,
        f"{user.email} revoked session {session_id}",
        actor=user,
        ip_address=info.ip,
        user_agent=info.user_agent,
    )
    db.commit()
    return Message(detail="Session revoked")


@router.delete("/sessions", response_model=Message)
def revoke_all_sessions(db: DbSession, user: CurrentUser, info: RequestInfoDep):
    """Sign out everywhere."""
    count = token_service.revoke_all_for_user(db, user.id, reason="logout_all")
    log_security_event(
        db,
        SecurityEventType.SESSION_REVOKED,
        f"{user.email} revoked all {count} session(s)",
        actor=user,
        ip_address=info.ip,
        user_agent=info.user_agent,
    )
    db.commit()
    return Message(detail=f"{count} session(s) revoked")


@router.get("/me", response_model=UserPublic)
def me(user: CurrentUser):
    return UserPublic.model_validate(user)


@router.post("/logout", response_model=Message)
def logout(
    db: DbSession,
    user: CurrentUser,
    info: RequestInfoDep,
    payload: LogoutRequest | None = None,
):
    """Revoke the presented refresh-token family (or every session when `all_sessions` is set)."""
    revoked = 0
    if payload and payload.all_sessions:
        revoked = token_service.revoke_all_for_user(db, user.id, reason="logout_all")
    elif payload and payload.refresh_token:
        revoked = 1 if token_service.revoke_by_raw_token(db, payload.refresh_token, "logout") else 0
    else:
        revoked = token_service.revoke_all_for_user(db, user.id, reason="logout")

    from app.services.activity_service import log_activity

    log_activity(
        db,
        actor=user,
        action="USER_LOGOUT",
        entity_type="user",
        entity_id=user.id,
        summary=f"{user.full_name} signed out",
    )
    log_security_event(
        db,
        SecurityEventType.LOGOUT,
        f"{user.email} signed out ({revoked} session(s) revoked)",
        actor=user,
        ip_address=info.ip,
        user_agent=info.user_agent,
    )
    db.commit()
    return Message(detail="Signed out successfully")


@router.post("/change-password", response_model=Message)
def change_password(
    payload: PasswordChange, user: CurrentUser, db: DbSession, info: RequestInfoDep
):
    enforce_rate_limit("change_password", f"{info.ip}:{user.id}")
    auth_service.change_password(db, user, payload.current_password, payload.new_password)
    # changing a password invalidates every other session: standard defensive behaviour
    revoked = token_service.revoke_all_for_user(db, user.id, reason="password_changed")
    log_security_event(
        db,
        SecurityEventType.PASSWORD_CHANGED,
        f"{user.email} changed their password ({revoked} session(s) revoked)",
        actor=user,
        ip_address=info.ip,
        user_agent=info.user_agent,
    )
    db.commit()
    return Message(detail="Password updated successfully. Other sessions were signed out.")
