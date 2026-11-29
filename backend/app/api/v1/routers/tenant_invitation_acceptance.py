from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.invitation_tokens import hash_invitation_token
from app.database import get_db
from app.models.tenant import Tenant
from app.models.tenant_invitation import TenantInvitation
from app.models.user import User
from app.schemas.tenant_invitation import TenantInvitationAccept
from app.security import hash_password
from app.services.identity_service import (
    WORK_EMAIL_DOMAIN, build_work_email, is_work_email_available,
    prepare_work_identity, suggest_available_username
)

from app.services.email.activation import (
    notify_account_activation,
)

router = APIRouter(
    prefix="/tenant-invitations",
    tags=["Tenant Onboarding"],
)

class TenantInvitationAcceptanceResponse(BaseModel):
    message: str
    user_id: int
    tenant_id: int
    organization_name: str
    organization_slug: str
    full_name: str
    personal_email: str
    work_email: str 
    role: str

class InvitationInspectionRequest(BaseModel):
    invitation_token: str = Field(
        min_length=1, max_length=512
    )

class UsernameAvailabilityRequest(InvitationInspectionRequest):
    username: str = Field(
        min_length=3, max_length=64
    )

class WorkAccountActivationRequest(TenantInvitationAccept):
    username: str | None = Field(
        default=None, min_length=3, max_length=64
    )

class InvitationInspectionResponse(BaseModel):
    tenant_id: int
    organization_name: str
    organization_slug: str
    work_email_domain: str
    full_name: str
    personal_email: str
    role: str
    suggested_username: str
    suggested_work_email: str
    expires_at: datetime

class UsernameAvailabilityResponse(BaseModel):
    username: str
    work_email: str
    available: bool
    message: str

def get_valid_invitation(
    db: Session, invitation_token: str, lock: bool = False
) -> tuple[TenantInvitation, Tenant]:

    token_hash = hash_invitation_token(invitation_token)
    invitation_tenant_id = db.scalar(
        select(TenantInvitation.tenant_id).where(TenantInvitation.token_hash == token_hash)
    )
    if invitation_tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired invitation",
        )

    tenant_statement = (select(Tenant).where(Tenant.id == invitation_tenant_id))

    if lock:
        tenant_statement = tenant_statement.with_for_update()

    tenant = db.scalar(tenant_statement)

    invitation_statement = (
        select(TenantInvitation).where(
            TenantInvitation.token_hash == token_hash,
            TenantInvitation.tenant_id == invitation_tenant_id,
        ))

    if lock:
        invitation_statement = (invitation_statement.with_for_update())

    invitation = db.scalar(invitation_statement)

    now = datetime.now(timezone.utc)
    if (invitation is None or invitation.status != "pending" or invitation.expires_at <= now):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired invitation",
        )

    if tenant is None or tenant.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization is not active",
        )

    if not tenant.slug:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization identity has not been configured. Contact support for assistance.",
        )

    if invitation.role not in ("tenant_admin", "fleet_manager", "driver"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid organization account role",
        )

    return invitation, tenant

@router.post("/inspect", response_model=InvitationInspectionResponse)
def inspect_tenant_invitation(
    payload: InvitationInspectionRequest, db: Session = Depends(get_db)
):
    invitation, tenant = get_valid_invitation(db, payload.invitation_token)
    suggested_username = suggest_available_username(db, invitation.full_name, tenant.slug)
    suggested_work_email = build_work_email(suggested_username, tenant.slug)

    return InvitationInspectionResponse(
        tenant_id=tenant.id,
        organization_name=tenant.name,
        organization_slug=tenant.slug,
        work_email_domain=f"{tenant.slug}.{WORK_EMAIL_DOMAIN}",
        full_name=invitation.full_name,
        personal_email=invitation.email,
        role=invitation.role,
        suggested_username=suggested_username,
        suggested_work_email=suggested_work_email,
        expires_at=invitation.expires_at
    )

@router.post("/check-username", response_model=UsernameAvailabilityResponse)
def check_work_username(
    payload: UsernameAvailabilityRequest, db: Session = Depends(get_db)
):
    _, tenant = get_valid_invitation(db, payload.invitation_token)
    work_email = build_work_email(payload.username, tenant.slug)
    available = is_work_email_available(db, work_email)

    return UsernameAvailabilityResponse(
        username=payload.username.strip().lower(),
        work_email=work_email,
        available=available,
        message=("This work username is available." if available else "This work username is already taken. Choose another username.")
    )

@router.post("/accept", response_model=TenantInvitationAcceptanceResponse, status_code=status.HTTP_201_CREATED)
def accept_tenant_invitation(
    background_tasks: BackgroundTasks, payload: WorkAccountActivationRequest, db: Session = Depends(get_db),
):
    try:
        invitation, tenant = get_valid_invitation(db, payload.invitation_token, lock=True)
        normalized_email = invitation.email.strip().lower()

        existing_user = db.scalar(
            select(User.id).where(User.tenant_id == tenant.id, func.lower(User.email) == normalized_email)
        )

        if existing_user is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this personal email already exists within the organization.",
            )

        username = payload.username
        if username is None:
            username = suggest_available_username(db, invitation.full_name, tenant.slug)

        work_email = prepare_work_identity(db=db, tenant_id=tenant.id, username=username)

        user = User(
            tenant_id=tenant.id,
            full_name=invitation.full_name,
            email=normalized_email,
            work_email=work_email,
            role=invitation.role,
            password_hash=hash_password(payload.password),
            is_active=True,
        )

        db.add(user)
        db.flush()

        invitation.status = "accepted"
        invitation.accepted_at = datetime.now(timezone.utc)

        response = TenantInvitationAcceptanceResponse(
            message="Your VoltRoute work account has been successfully created.",
            user_id=user.id,
            tenant_id=tenant.id,
            organization_name=tenant.name,
            organization_slug=tenant.slug,
            full_name=user.full_name,
            personal_email=user.email,
            work_email=user.work_email,
            role=user.role,
        )
        db.commit()
        background_tasks.add_task(
            notify_account_activation,
            user_id=user.id,
            recipient_email=response.personal_email,
            recipient_name=response.full_name,
            organization_name=response.organization_name,
            work_email=response.work_email,
            role=response.role,
        )
        return response

    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The work identity or personal account already exists. Please try again with a different username or contact support for assistance.",
        ) from exc

    except Exception:
        db.rollback()
        raise