"""Experimental steady-speed longitudinal motorcycle model; no field calibration.

All profiles must be supplied explicitly. No regeneration or station routing.
"""
from math import atan, cos, sin, fsum
from typing import Literal
from pydantic import Field
from .contracts import (Contract, Candidate, Delivery, Identifier, Positive,
                        NonNegative, RouteSegment)


class MotorcycleProfile(Contract):
    vehicle_id: Identifier
    curb_mass_kg: Positive  # Includes installed battery, excludes rider and cargo.
    rider_mass_kg: Positive
    rolling_coefficient: float = Field(gt=0, le=1)
    drag_area_m2: Positive
    air_density_kg_m3: Positive
    drivetrain_efficiency: float = Field(gt=0, le=1)
    auxiliary_power_w: NonNegative


class PhysicsEstimate(Contract):
    rider_id: Identifier
    vehicle_id: Identifier
    model: Literal['steady-speed-physics-v1'] = 'steady-speed-physics-v1'
    status: Literal['complete', 'incomplete', 'unsupported']
    reason_codes: tuple[str, ...] = ()
    pickup_wh: NonNegative | None = None
    delivery_wh: NonNegative | None = None
    service_journey_wh: NonNegative | None = None
    available_wh: NonNegative | None = None
    nominal_post_delivery_wh: float | None = None
    nominal_post_delivery_soc: float | None = None
    dispatch_authorized: Literal[False] = False


def segment_energy(segment: RouteSegment, profile: MotorcycleProfile,
                   payload_kg: NonNegative) -> float | None:
    """Battery Wh at mean segment speed; unknown moving grade stays unknown."""
    if not 0 <= payload_kg < float('inf'):
        raise ValueError('Payload must be finite and nonnegative')
    seconds = segment.duration_seconds
    if segment.distance_km == 0:
        return profile.auxiliary_power_w * seconds / 3600
    if segment.grade_fraction is None:
        return None
    speed = segment.distance_km * 1000 / seconds
    angle = atan(segment.grade_fraction)
    mass = profile.curb_mass_kg + profile.rider_mass_kg + payload_kg
    rolling = profile.rolling_coefficient * mass * 9.81 * cos(angle)
    drag = .5 * profile.air_density_kg_m3 * profile.drag_area_m2 * speed**2
    gravity = mass * 9.81 * sin(angle)
    traction = max(0., (rolling + drag + gravity) * speed)
    return (traction / profile.drivetrain_efficiency + profile.auxiliary_power_w) * seconds / 3600


def estimate_physics(candidate: Candidate, delivery: Delivery,
                     profile: MotorcycleProfile | None) -> PhysicsEstimate:
    """Estimate service legs only. Cargo is loaded at pickup, no other cargo assumed."""
    v, t, j = candidate.vehicle, candidate.telemetry, candidate.journey
    identity = dict(rider_id=candidate.rider.rider_id, vehicle_id=v.vehicle_id)
    if v.powertrain not in ('electric_swap', 'electric_charge'):
        return PhysicsEstimate(**identity, status='unsupported', reason_codes=('POWERTRAIN_UNSUPPORTED',))
    if profile is not None and profile.vehicle_id != v.vehicle_id:
        raise ValueError('Physics profile belongs to another vehicle')
    reasons = []
    if profile is None:
        reasons.append('PHYSICS_PROFILE_UNKNOWN')
    if v.usable_battery_wh is None:
        reasons.append('BATTERY_CAPACITY_UNKNOWN')
    if t is None:
        reasons.append('TELEMETRY_MISSING')
    elif t.soc_fraction is None:
        reasons.append('SOC_UNKNOWN')
    if j is None:
        reasons.append('JOURNEY_MISSING')
    available = (v.usable_battery_wh * t.soc_fraction
                 if v.usable_battery_wh is not None and t is not None and t.soc_fraction is not None else None)
    pickup = loaded = service = None
    if j is not None and profile is not None:
        def leg(segments, payload):
            values = [segment_energy(s, profile, payload) for s in segments]
            return None if any(x is None for x in values) else fsum(values)
        pickup = leg(j.pickup, 0.)
        loaded = leg(j.delivery, delivery.payload_kg)
        if pickup is None or loaded is None:
            reasons.append('ROUTE_GRADE_UNKNOWN')
        else:
            service = fsum((pickup, loaded))
    balance = available - service if available is not None and service is not None else None
    return PhysicsEstimate(**identity, status='incomplete' if reasons else 'complete',
                           reason_codes=tuple(reasons), pickup_wh=pickup, delivery_wh=loaded,
                           service_journey_wh=service, available_wh=available,
                           nominal_post_delivery_wh=balance,
                           nominal_post_delivery_soc=balance/v.usable_battery_wh if balance is not None else None)
