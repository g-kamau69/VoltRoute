from datetime import date, datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.auth.tenant_dependencies import require_fleet_manager
from app.database import get_db
from app.models.user import User
from app.models.vehicle import Vehicle
from app.models.vehicle_maintenance import VehicleMaintenance

router = APIRouter(prefix="/tenant/maintenance", tags=["Tenant Maintenance"])
ServiceType = Literal['preventive', 'repair', 'inspection', 'battery', 'other']
ServiceStatus = Literal['scheduled', 'in_progress', 'completed', 'cancelled']

class MaintenanceCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    vehicle_id: int = Field(gt=0)
    service_type: ServiceType
    title: str = Field(min_length=2, max_length=150)
    notes: str | None = Field(default=None, max_length=2000)
    scheduled_date: date

class MaintenanceEdit(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')
    service_type: ServiceType
    title: str = Field(min_length=2, max_length=150)
    notes: str | None = Field(default=None, max_length=2000)
    scheduled_date: date

class MaintenanceTransition(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['in_progress', 'completed', 'cancelled']

class MaintenanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    vehicle_id: int
    service_type: ServiceType
    title: str
    notes: str | None
    scheduled_date: date
    status: ServiceStatus
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None


def get_record(db: Session, user: User, record_id: int, lock: bool = False):
    query = select(VehicleMaintenance).where(VehicleMaintenance.id == record_id, VehicleMaintenance.tenant_id == user.tenant_id)
    record = db.scalar(query.with_for_update() if lock else query)
    if record is None:
        raise HTTPException(404, 'Maintenance record not found.')
    return record


def save(db: Session, record: VehicleMaintenance):
    try:
        db.flush()
        result = MaintenanceResponse.model_validate(record)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, 'The maintenance record conflicts with an existing record or vehicle.') from exc
    except Exception:
        db.rollback()
        raise


@router.get('', response_model=list[MaintenanceResponse])
def list_maintenance(user: User = Depends(require_fleet_manager), db: Session = Depends(get_db)):
    return db.scalars(select(VehicleMaintenance).where(VehicleMaintenance.tenant_id == user.tenant_id).order_by(VehicleMaintenance.scheduled_date.desc(), VehicleMaintenance.id.desc())).all()


@router.post('', response_model=MaintenanceResponse, status_code=201)
def create_maintenance(payload: MaintenanceCreate, user: User = Depends(require_fleet_manager), db: Session = Depends(get_db)):
    vehicle = db.scalar(select(Vehicle).where(Vehicle.id == payload.vehicle_id, Vehicle.tenant_id == user.tenant_id).with_for_update())
    if vehicle is None:
        raise HTTPException(404, 'Vehicle not found.')
    record = VehicleMaintenance(tenant_id=user.tenant_id, **payload.model_dump())
    db.add(record)
    return save(db, record)


@router.put('/{record_id}', response_model=MaintenanceResponse)
def edit_maintenance(record_id: int, payload: MaintenanceEdit, user: User = Depends(require_fleet_manager), db: Session = Depends(get_db)):
    record = get_record(db, user, record_id, lock=True)
    if record.status != 'scheduled':
        raise HTTPException(409, 'Only scheduled services can be edited.')
    for name, value in payload.model_dump().items():
        setattr(record, name, value)
    return save(db, record)


@router.post('/{record_id}/transition', response_model=MaintenanceResponse)
def transition_maintenance(record_id: int, payload: MaintenanceTransition, user: User = Depends(require_fleet_manager), db: Session = Depends(get_db)):
    record = get_record(db, user, record_id, lock=True)
    allowed = {'scheduled': {'in_progress', 'cancelled'}, 'in_progress': {'completed', 'cancelled'}}
    if payload.status not in allowed.get(record.status, set()):
        raise HTTPException(409, 'This service status change is not permitted.')
    now = datetime.now(timezone.utc)
    record.status = payload.status
    if payload.status == 'in_progress':
        record.started_at = now
    elif payload.status == 'completed':
        record.completed_at = now
    else:
        record.cancelled_at = now
    return save(db, record)
