from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.tenant_dependencies import require_fleet_manager
from app.database import get_db
from app.models.energy_station import EnergyStation, InfrastructureSyncRun
from app.models.user import User


router = APIRouter(
    prefix="/tenant/infrastructure",
    tags=["Tenant Infrastructure"],
)


class StationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    osm_type: str
    osm_id: str
    name: str
    provider: str | None
    station_type: str
    latitude: float
    longitude: float
    opening_hours: str | None
    access: str | None
    last_seen_at: datetime
    present_in_source: bool


class RegistryResponse(BaseModel):
    last_sync_at: datetime | None
    stations: list[StationResponse]


@router.get("", response_model=RegistryResponse)
def list_infrastructure(
    db: Session = Depends(get_db),
    user: User = Depends(require_fleet_manager),
):
    latest = db.scalar(
        select(InfrastructureSyncRun)
        .order_by(InfrastructureSyncRun.id.desc())
        .limit(1)
    )
    stations = db.scalars(
        select(EnergyStation)
        .where(EnergyStation.present_in_source.is_(True))
        .order_by(EnergyStation.name, EnergyStation.id)
    ).all()

    return RegistryResponse(
        last_sync_at=latest.completed_at if latest else None,
        stations=[StationResponse.model_validate(station) for station in stations],
    )