from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.invitation_tokens import (
    generate_invitation_token,
    hash_invitation_token,
)
from app.auth.tenant_dependencies import require_tenant_admin
from app.database import get_db
from app.models.tenant import Tenant
from app.models.tenant_invitation import TenantInvitation
from app.models.user import User
from app.schemas.tenant_invitation import (
    TenantInvitationCreatedResponse,
    TenantInvitationResponse,
)
from app.services.email.invitations import (send_tenant_invitation_email)
from app.services.email.sender import EmailDeliveryError
router  =APIRouter(
    prefix="/tenant/invitations",
    tags=["Tenant Staff Invitations"],
)

class TenantStaffInvitationCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    role: Literal["driver", "fleet_manager"]

@router.post(
    "/",
    response_model=TenantInvitationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_tenant_staff_invitation(
    payload: TenantStaffInvitationCreate,
    admin: User = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)

    normalized_email = str(payload.email).strip().lower()
    normalized_name = payload.full_name.strip()

    if len(normalized_name) < 2:
        raise HTTPException(
            status_code=422,
            detail="Full name must contain at least two characters",
        )

    tenant = db.scalar(
        select(Tenant)
        .where(Tenant.id == admin.tenant_id)
        .with_for_update()
    )

    if tenant is None or tenant.status != "active":
        raise HTTPException(
            status_code=409,
            detail="Tenant is not active or does not exist",
        )

    existing_user = db.scalar(
        select(User.id).where(
            User.tenant_id == admin.tenant_id,
            func.lower(User.email) == normalized_email
        )
    )

    if existing_user is not None:
        raise HTTPException(
            status_code=409,
            detail="A user with this email already exists in the tenant",
        )

    existing_invitation = db.scalar(
        select(TenantInvitation.id).where(
            TenantInvitation.tenant_id == admin.tenant_id,
            func.lower(TenantInvitation.email) == normalized_email,
            TenantInvitation.status == "pending",
            TenantInvitation.expires_at > now
        )
    )

    if existing_invitation is not None:
        raise HTTPException(
            status_code=409,
            detail="A pending invitation for this email already exists",
        )

    raw_token = generate_invitation_token()

    invitation = TenantInvitation(
        tenant_id=admin.tenant_id,
        email=normalized_email,
        full_name=normalized_name,
        role=payload.role,
        token_hash=hash_invitation_token(raw_token),
        status="pending",
        created_by_admin_id=None,
        created_by_tenant_user_id=admin.id,
        expires_at=now + timedelta(hours=24),
    )

    try:
        db.add(invitation)
        db.flush()

        send_tenant_invitation_email(
            recipient_email=invitation.email,
            recipient_name=invitation.full_name,
            organization_name=tenant.name,
            tenant_id=tenant.id,
            role=invitation.role,
            invitation_token=raw_token,
            expires_at=invitation.expires_at,
        )

        db.commit()
        db.refresh(invitation)
    except EmailDeliveryError as exc:
        db.rollback()
        cause = exc.__cause__
        print("Invitation emaiil failed:", str(exc), "| cause:", type(cause).__name__ if cause else "none", "| SMTP code:", getattr(cause, "smtp_code", None), flush=True)

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Invitation email could not be sent. "
                "Please try again."
            ),
        ) from exc
    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Could not create staff invitation.",
        ) from exc
    except Exception:
        db.rollback()
        raise

    return TenantInvitationCreatedResponse(
        id=invitation.id,
        tenant_id=invitation.tenant_id,
        email=invitation.email,
        full_name=invitation.full_name,
        role=invitation.role,
        status=invitation.status,
        expires_at=invitation.expires_at,
        created_at=invitation.created_at,
        invitation_token=raw_token
    )

@router.get(
    "/drivers",
    response_model=list[TenantInvitationResponse],
)
def list_driver_invitations(
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    admin: User = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    statement = (
        select(TenantInvitation)
        .where(
            TenantInvitation.tenant_id == admin.tenant_id,
            TenantInvitation.role == "driver",
        )
        .order_by(
            TenantInvitation.created_at.desc(),
            TenantInvitation.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())

@router.post(
    "/{invitation_id}/resend",
    response_model=TenantInvitationResponse,
)
def resend_driver_invitation(
    invitation_id: int,
    admin: User = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    invitation = db.scalar(
        select(TenantInvitation)
        .where(
            TenantInvitation.id == invitation_id,
            TenantInvitation.tenant_id == admin.tenant_id,
            TenantInvitation.role == "driver",
        )
        .with_for_update()
    )
    if invitation is None:
        raise HTTPException(
            status_code=404,
            detail="Driver invitation not found.",
        )

    if invitation.status != "pending":
        raise HTTPException(
            status_code=409,
            detail="Only pending invitations can be resent.",
        )

    tenant = db.scalar(
        select(Tenant)
        .where(Tenant.id == admin.tenant_id)
        .with_for_update()
    )

    if tenant is None or tenant.status != "active":
        raise HTTPException(
            status_code=409,
            detail="Tenant organization is not active.",
        )

    existing_user = db.scalar(
        select(User.id).where(
            User.tenant_id == admin.tenant_id,
            func.lower(User.email) == invitation.email.lower(),
        )
    )

    if existing_user is not None:
        raise HTTPException(
            status_code=409,
            detail="An account already exists for this email.",
        )

    last_issued_at = invitation.expires_at - timedelta(hours=24)

    if now < last_issued_at + timedelta(minutes=1):
        raise HTTPException(
            status_code=429,
            detail="Please wait at least one minute before resending the invitation.",
        )

    raw_token = generate_invitation_token()

    invitation.token_hash = hash_invitation_token(raw_token)
    invitation.expires_at = now + timedelta(hours=24)

    try:
        db.flush()

        send_tenant_invitation_email(
            recipient_email=invitation.email,
            recipient_name=invitation.full_name,
            organization_name=tenant.name,
            tenant_id=tenant.id,
            role=invitation.role,
            invitation_token=raw_token,
            expires_at=invitation.expires_at,
        )
        db.commit()
        db.refresh(invitation)

        return invitation
    except EmailDeliveryError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Activation email could not be resent. Please try again."
            ),
        ) from exc
    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Unable to renew the invitation.",
        ) from exc
    except Exception:
        db.rollback()
        raise