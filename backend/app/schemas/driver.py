from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class DriverResponse(BaseModel):
    id: int
    tenant_id: int
    full_name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DriverSummaryResponse(BaseModel):
    total_drivers: int
    active_drivers: int
    inactive_drivers: int


class DriverUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(
        min_length=2,
        max_length=150,
    )

    is_active: bool

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_full_name(cls, value):
        if isinstance(value, str):
            return " ".join(value.split())

        return value