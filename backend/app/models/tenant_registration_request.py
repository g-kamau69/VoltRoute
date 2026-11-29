from datetime import datetime, timezone
from sqlalchemy import Boolean,DateTime, ForeignKey, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.dialects.postgresql import JSONB

from .base import Base


class TenantRegistrationRequest(Base):
    __tablename__ = "tenant_registration_requests"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    organization_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )
    organization_type: Mapped[str | None] = mapped_column( String(100), nullable=True )
    registration_number: Mapped[str | None] = mapped_column( String(100), nullable=True )
    country: Mapped[str | None] = mapped_column( String(100), nullable=True )
    city: Mapped[str | None] = mapped_column( String(100), nullable=True )  
    contact_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )
    contact_role: Mapped[str | None] = mapped_column( String(100), nullable=True )

    contact_email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True
    )

    contact_phone: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="pending"
    )

    review_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    reviewed_by: Mapped[int | None] = mapped_column(
        ForeignKey("platform_admins.id"),
        nullable=True
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
    vehicle_types: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    fleet_size: Mapped[str | None] = mapped_column(String(30), nullable=True)
    capabilities: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)

    consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false(),)
    consented_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), 
        nullable=True)

    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
