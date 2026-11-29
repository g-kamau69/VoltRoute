from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base

class EnergyStation(Base):
    __tablename__ = 'energy_stations'
    __table_args__ = (
        UniqueConstraint('osm_type', 'osm_id', name='uq_energy_station_osm'),
        CheckConstraint('latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180', name='ck_energy_station_coordinates'),
        CheckConstraint("station_type IN ('charging','swap','both')", name='ck_energy_station_type'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    osm_type: Mapped[str] = mapped_column(String(10))
    osm_id: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(Text)
    station_type: Mapped[str] = mapped_column(String(15))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    opening_hours: Mapped[str | None] = mapped_column(Text)
    access: Mapped[str | None] = mapped_column(Text)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    present_in_source: Mapped[bool] = mapped_column(Boolean, default=True)

class InfrastructureSyncRun(Base):
    __tablename__ = 'infrastructure_sync_runs'
    id: Mapped[int] = mapped_column(primary_key=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    station_count: Mapped[int] = mapped_column()
