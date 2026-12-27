"""Registration, login and token issuance."""
from __future__ import annotations

import re

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError, ValidationError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.enums import UserRole
from app.models.organization import Organization
from app.models.user import User
from app.repositories.user_repo import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest
from app.services.activity_service import log_activity

AVATAR_COLORS = ["#4F46E5", "#0EA5E9", "#059669", "#D97706", "#DB2777", "#7C3AED", "#DC2626", "#0891B2"]


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "org"


def register(db: Session, payload: RegisterRequest) -> tuple[User, str]:
    repo = UserRepository(db)
    if repo.by_email(payload.email):
        raise ConflictError("An account with this email already exists")

    if payload.org_slug:
        org = db.query(Organization).filter(Organization.slug == payload.org_slug).first()
        if not org:
            raise NotFoundError("Organization not found. Check the workspace slug or create a new workspace.")
    else:
        org_name = payload.organization_name or f"{payload.full_name.split()[0]}'s Workspace"
        base_slug = _slugify(org_name)
        slug = base_slug
        index = 1
        while db.query(Organization).filter(Organization.slug == slug).first():
            index += 1
            slug = f"{base_slug}-{index}"
        org = Organization(name=org_name, slug=slug)
        db.add(org)
        db.flush()

    # the first user of a brand-new organization becomes its administrator
    is_first_user = db.query(User).filter(User.organization_id == org.id).count() == 0
    role = UserRole.ADMIN if is_first_user else payload.role

    user = User(
        organization_id=org.id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=role,
        job_title=payload.job_title,
        avatar_color=AVATAR_COLORS[hash(payload.email) % len(AVATAR_COLORS)],
    )
    db.add(user)
    db.flush()
    log_activity(
        db,
        actor=user,
        action="USER_REGISTERED",
        entity_type="user",
        entity_id=user.id,
        organization_id=org.id,
        summary=f"{user.full_name} joined as {role.value}",
    )
    token = create_access_token(user.id, role.value)
    return user, token


def login(db: Session, payload: LoginRequest) -> tuple[User, str]:
    user = UserRepository(db).by_email(payload.email)
    if not user or not verify_password(payload.password, user.hashed_password):
        raise AuthenticationError("Incorrect email or password")
    if not user.is_active:
        raise AuthenticationError("This account has been deactivated. Contact your administrator.")
    token = create_access_token(user.id, user.role.value)
    return user, token


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    if not verify_password(current_password, user.hashed_password):
        raise ValidationError("Current password is incorrect")
    if current_password == new_password:
        raise ValidationError("New password must be different from the current password")
    if len(new_password) < settings.PASSWORD_MIN_LENGTH:
        raise ValidationError(f"Password must be at least {settings.PASSWORD_MIN_LENGTH} characters")
    user.hashed_password = hash_password(new_password)
    db.flush()
