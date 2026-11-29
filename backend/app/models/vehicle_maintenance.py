from datetime import date, datetime, timezone
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base


class VehicleMaintenance(Base):
    __tablename__ = "vehicle_maintenance"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "vehicle_id"], ["vehicles.tenant_id", "vehicles.id"], name="fk_maintenance_tenant_vehicle"),
        CheckConstraint("status IN ('scheduled', 'in_progress', 'completed', 'cancelled')", name="ck_maintenance_status"),
        CheckConstraint("service_type IN ('preventive', 'repair', 'inspection', 'battery', 'other')", name="ck_maintenance_type"),
        Index("ix_maintenance_tenant_status_due", "tenant_id", "status", "scheduled_date"),
        Index("uq_maintenance_vehicle_in_progress", "tenant_id", "vehicle_id", unique=True, postgresql_where=text("status = 'in_progress'")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    vehicle_id: Mapped[int] = mapped_column(nullable=False)
    service_type: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="scheduled", server_default="scheduled")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
