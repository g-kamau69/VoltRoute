from datetime import datetime
from typing import Annotated, Literal
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)
SelectionValue = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=100,
    ),
]

class TenantRegistrationCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )
    # Organization information
    organization_name: str = Field(
        min_length=2,
        max_length=150,
    )
    organization_type: str = Field(
        min_length=2,
        max_length=100,
    )
    registration_number: str | None = Field(
        default=None,
        max_length=100,
    )
    country: str = Field(
        min_length=2,
        max_length=100,
    )
    city: str | None = Field(
        default=None,
        max_length=100,
    )
    # Contact information
    contact_name: str = Field(
        min_length=2,
        max_length=150,
    )
    contact_email: EmailStr
    contact_phone: str | None = Field(
        default=None,
        max_length=30,
    )
    contact_role: str | None = Field(
        default=None,
        max_length=100,
    )
    # Fleet information
    vehicle_types: list[SelectionValue] = Field(
        default_factory=list,
        max_length=10,
    )
    fleet_size: str | None = Field(
        default=None,
        max_length=30,
    )
    capabilities: list[SelectionValue] = Field(
        default_factory=list,
        max_length=20,
    )
    message: str = Field(
        min_length=5,
        max_length=3000,
    )

    # Contact permission must be explicitly granted.

    consent: Literal[True]
    @field_validator(
        "contact_phone",
        "contact_role",
        "registration_number",
        "city",
        "fleet_size",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator(
        "vehicle_types",
        "capabilities",
    )
    @classmethod
    def remove_duplicate_selections(cls, values):
        return list(dict.fromkeys(values))
    @field_validator("contact_email")
    @classmethod
    def normalize_email(cls, value):
        return str(value).strip().lower()
class TenantRegistrationResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )
    id: int
    organization_name: str
    contact_name: str
    contact_email: EmailStr
    contact_phone: str | None
    status: str
    created_at: datetime
class TenantRegistrationReview(BaseModel):
    review_notes: str | None = Field(
        default=None,
        max_length=2000,
    )
class TenantRegistrationAdminResponse(
    TenantRegistrationResponse
):
    organization_type: str | None
    registration_number: str | None
    country: str | None
    city: str | None
    contact_role: str | None
    vehicle_types: list[str] | None
    fleet_size: str | None
    capabilities: list[str] | None
    message: str | None
    consent: bool
    consented_at: datetime | None
    reviewed_by: int | None
    reviewed_at: datetime | None
    review_notes: str | None
