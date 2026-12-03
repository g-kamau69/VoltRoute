"""Experimental profile resolution; no external data or dispatch authorization."""
from typing import Literal
from pydantic import model_validator
from .contracts import Contract, Candidate, Delivery, Identifier, Positive
from .physics import MotorcycleProfile, PhysicsEstimate, estimate_physics
from .energy import EnergyEstimate, estimate_baseline


class ReferenceProfile(Contract):
    """Reusable class-level assumptions, not a manufacturer's specification."""
    version: Identifier = 'reference-motorcycle-v1'
    source: Literal['engineering_assumption'] = 'engineering_assumption'
    curb_mass_kg: Positive = 110
    rider_mass_kg: Positive = 75
    rider_mass_lower_kg: Positive = 55
    rider_mass_upper_kg: Positive = 110
    rolling_coefficient: Positive = .015
    drag_area_m2: Positive = .65
    air_density_kg_m3: Positive = 1.1
    drivetrain_efficiency: Positive = .85
    auxiliary_power_w: float = 50

    @model_validator(mode='after')
    def validate_profile(self):
        if not self.rider_mass_lower_kg <= self.rider_mass_kg <= self.rider_mass_upper_kg:
            raise ValueError('Reference mass must lie within scenario interval')
        self.bind('validation')  # reuse physical constraints
        return self

    def bind(self, vehicle_id: str, *, mass_case: Literal['lower','reference','upper']='reference') -> MotorcycleProfile:
        masses = {'lower': self.rider_mass_lower_kg, 'reference': self.rider_mass_kg,
                  'upper': self.rider_mass_upper_kg}
        return MotorcycleProfile(vehicle_id=vehicle_id, rider_mass_kg=masses[mass_case],
            **self.model_dump(exclude={'version','source','rider_mass_kg','rider_mass_lower_kg','rider_mass_upper_kg'}))


class ResolutionPolicy(Contract):
    version: Identifier = 'experimental-resolution-v1'
    mode: Literal['baseline','physics','physics_with_baseline_fallback'] = 'physics'
    mass_case: Literal['lower','reference','upper'] = 'reference'


class ResolvedEnergy(Contract):
    policy_version: Identifier
    requested_mode: Literal['baseline','physics','physics_with_baseline_fallback']
    estimate: EnergyEstimate | PhysicsEstimate
    profile_version: str | None = None
    profile_source: str | None = None
    mass_case: str | None = None
    assumed_rider_mass_kg: Positive | None = None
    telemetry_source: str | None = None
    fallback_used: bool = False
    physics_reason_codes: tuple[str, ...] = ()
    dispatch_authorized: Literal[False] = False


def resolve_energy(candidate: Candidate, delivery: Delivery,
                   reference: ReferenceProfile | None = None,
                   policy: ResolutionPolicy = ResolutionPolicy()) -> ResolvedEnergy:
    """Explicit model choice. Fallback only for missing physical inputs.

    Never chooses by lowest consumption; missing battery data is not repaired.
    Profiles must be explicitly supplied by caller. No freshness or safety gate.
    """
    common = dict(policy_version=policy.version, requested_mode=policy.mode,
                  telemetry_source=candidate.telemetry.source if candidate.telemetry else None)
    if policy.mode == 'baseline':
        return ResolvedEnergy(**common, estimate=estimate_baseline(candidate))
    profile = reference.bind(candidate.vehicle.vehicle_id, mass_case=policy.mass_case) if reference else None
    physics = estimate_physics(candidate, delivery, profile)
    metadata = dict(profile_version=reference.version, profile_source=reference.source,
                    mass_case=policy.mass_case, assumed_rider_mass_kg=profile.rider_mass_kg) if reference else {}
    if (policy.mode == 'physics_with_baseline_fallback' and physics.status == 'incomplete'
            and physics.reason_codes and set(physics.reason_codes) <= {'PHYSICS_PROFILE_UNKNOWN','ROUTE_GRADE_UNKNOWN'}):
        baseline = estimate_baseline(candidate)
        if baseline.status == 'complete':
            return ResolvedEnergy(**common, **metadata, estimate=baseline, fallback_used=True,
                                  physics_reason_codes=physics.reason_codes)
    return ResolvedEnergy(**common, **metadata, estimate=physics, physics_reason_codes=physics.reason_codes)
