"""Canonical, immutable input contracts. All timestamps are timezone-aware."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator

NonNegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Fraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Identifier = Annotated[str, Field(min_length=1)]

class Contract(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid', str_strip_whitespace=True, allow_inf_nan=False)

class Point(Contract):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

class Vehicle(Contract):
    vehicle_id: Identifier
    powertrain: Literal['electric_swap', 'electric_charge', 'petrol', 'pedal_assist']
    operational: bool
    max_payload_kg: NonNegative
    usable_battery_wh: Positive | None = None
    baseline_wh_per_km: Positive | None = None

class Telemetry(Contract):
    vehicle_id: Identifier
    observed_at: AwareDatetime
    location: Point
    soc_fraction: Fraction | None = None
    source: Literal['simulated', 'manual', 'estimated', 'device']

class Rider(Contract):
    rider_id: Identifier
    affiliation: Literal['independent', 'fleet']
    fleet_id: Identifier | None = None
    verified: bool
    availability: Literal['available', 'busy', 'offline', 'break', 'charging', 'interrupted']
    eligible_wait_seconds: int = Field(ge=0)
    eligible_online_seconds: int = Field(ge=0)
    completed_deliveries: int = Field(ge=0)
    rating_count: int = Field(ge=0)
    average_rating: float | None = Field(default=None, ge=1, le=5)

    @model_validator(mode='after')
    def check_consistency(self):
        if (self.affiliation == 'fleet') != (self.fleet_id is not None):
            raise ValueError('Fleet affiliation requires fleet_id; independent riders must not have one')
        if self.eligible_wait_seconds > self.eligible_online_seconds:
            raise ValueError('Waiting cannot exceed eligible online time')
        if (self.rating_count > 0) != (self.average_rating is not None):
            raise ValueError('Rating count and average must agree')
        return self

class Delivery(Contract):
    delivery_id: Identifier
    pickup: Point
    destination: Point
    payload_kg: NonNegative
    requested_at: AwareDatetime
    deadline: AwareDatetime | None = None

    @model_validator(mode='after')
    def check_deadline(self):
        if self.deadline is not None and self.deadline < self.requested_at:
            raise ValueError('Deadline precedes request')
        return self

class RouteSegment(Contract):
    distance_km: NonNegative
    duration_seconds: NonNegative
    grade_fraction: float | None = None

    @model_validator(mode='after')
    def check_duration(self):
        if self.distance_km > 0 and self.duration_seconds == 0:
            raise ValueError('Moving segment requires positive duration')
        return self

class Journey(Contract):
    pickup: tuple[RouteSegment, ...] = Field(min_length=1)
    delivery: tuple[RouteSegment, ...] = Field(min_length=1)
    recovery: tuple[RouteSegment, ...] | None = None
    # None means unknown recovery route, never zero distance by assumption.

class Candidate(Contract):
    rider: Rider
    vehicle: Vehicle
    telemetry: Telemetry | None = None
    journey: Journey | None = None

    @model_validator(mode='after')
    def check_vehicle(self):
        if self.telemetry and self.telemetry.vehicle_id != self.vehicle.vehicle_id:
            raise ValueError('Telemetry belongs to another vehicle')
        return self

class EvaluationRequest(Contract):
    request_id: Identifier
    as_of: AwareDatetime
    delivery: Delivery
    candidates: tuple[Candidate, ...]

    @model_validator(mode='after')
    def check_snapshot(self):
        pairs = [(c.rider.rider_id, c.vehicle.vehicle_id) for c in self.candidates]
        if len(pairs) != len(set(pairs)):
            raise ValueError('Duplicate candidate pair')
        if self.delivery.requested_at > self.as_of:
            raise ValueError('Request is in the future')
        if any(c.telemetry and c.telemetry.observed_at > self.as_of for c in self.candidates):
            raise ValueError('Telemetry is in the future')
        return self

class CandidateEvaluation(Contract):
    rider_id: Identifier
    vehicle_id: Identifier
    eligible: bool
    reason_codes: tuple[str, ...]
    score: Fraction | None = None

    @model_validator(mode='after')
    def check_result(self):
        if not self.eligible and (self.score is not None or not self.reason_codes):
            raise ValueError('Excluded candidates require reasons and cannot have a score')
        return self
