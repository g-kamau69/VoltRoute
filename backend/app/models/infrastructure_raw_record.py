from datetime import datetime
from sqlalchemy import DateTime, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from .base import Base


class InfrastructureRawRecord(Base):
    __tablename__ = 'infrastructure_raw_records'
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(20), index=True)
    endpoint: Mapped[str] = mapped_column(Text)
    region: Mapped[str] = mapped_column(String(100))
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    license: Mapped[str] = mapped_column(String(30))
    attribution: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB)
