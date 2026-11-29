from datetime import datetime, timezone
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.tenant import Tenant
from app.models.tenant_registration_request import (
    TenantRegistrationRequest,
)
from app.schemas.tenant_registration import (
    TenantRegistrationCreate,
    TenantRegistrationResponse,
)
router = APIRouter(
    prefix="/tenant-registration",
    tags=["Tenant Registration"],
)
@router.post(
    "/requests",
    response_model=TenantRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_tenant_registration(
    payload: TenantRegistrationCreate,
    db: Session = Depends(get_db),
):
    organization_name = payload.organization_name.strip()
    contact_name = payload.contact_name.strip()
    contact_email = str(
        payload.contact_email
    ).strip().lower()

    now = datetime.now(timezone.utc)
    try:

        # ==========================================
        # SERIALIZE REQUESTS FOR THE SAME COMPANY
        # ==========================================

        # PostgreSQL transaction-level advisory lock.
        # Prevents simultaneous public submissions
        # for the same organization name.
        db.execute(
            select(
                func.pg_advisory_xact_lock(
                    func.hashtext(
                        "voltroute:registration:"
                        + organization_name.lower()
                    )
                )
            )
        )
        # ==========================================
        # CHECK EXISTING ORGANIZATIONS
        # ==========================================

        existing_tenant = db.scalar(
            select(Tenant.id)
            .where(
                func.lower(Tenant.name)
                == organization_name.lower()
            )
            .limit(1)
        )

        if existing_tenant is not None:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "An organization with this name "
                    "is already registered."
                ),
            )

        # ==========================================
        # CHECK PENDING REGISTRATION REQUESTS
        # ==========================================

        existing_request = db.scalar(
            select(TenantRegistrationRequest.id)
            .where(
                func.lower(
                    TenantRegistrationRequest.organization_name
                ) == organization_name.lower(),

                TenantRegistrationRequest.status
                == "pending",
            )
            .limit(1)
        )

        if existing_request is not None:

            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "A pending registration request "
                    "for this organization already exists."
                ),
            )

        # ==========================================
        # CREATE REGISTRATION REQUEST
        # ==========================================

        registration = TenantRegistrationRequest(

            # Organization

            organization_name=organization_name,

            organization_type=payload.organization_type,

            registration_number=payload.registration_number,

            country=payload.country,

            city=payload.city,

            # Contact

            contact_name=contact_name,

            contact_email=contact_email,

            contact_phone=payload.contact_phone,

            contact_role=payload.contact_role,

            # Fleet requirements

            vehicle_types=payload.vehicle_types,

            fleet_size=payload.fleet_size,

            capabilities=payload.capabilities,

            message=payload.message,

            # Contact consent

            consent=payload.consent,

            consented_at=now,

            # Application status

            status="pending",

            created_at=now,
        )

        db.add(registration)

        db.flush()

        response = TenantRegistrationResponse.model_validate(
            registration
        )

        db.commit()

        return response

    except HTTPException:

        db.rollback()

        raise

    except IntegrityError as exc:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "The registration request conflicts "
                "with an existing record."
            ),
        ) from exc

    except SQLAlchemyError as exc:

        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Registration is temporarily unavailable. "
                "Please try again later."
            ),
        ) from exc
