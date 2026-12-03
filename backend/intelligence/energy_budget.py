"""Experimental conservative service-energy budgets, not dispatch decisions."""
from typing import Literal
from .contracts import Candidate, Delivery, Contract, Identifier, Fraction, NonNegative, Positive
from .energy_resolution import ReferenceProfile, ResolutionPolicy, ResolvedEnergy, resolve_energy


class EnergyBudgetPolicy(Contract):
    version: Identifier = 'experimental-energy-budget-v1'
    baseline_uncertainty_fraction: NonNegative = .20
    physics_uncertainty_fraction: NonNegative = .20
    reserve_fraction: Fraction = .10


class EnergyBudget(Contract):
    policy: EnergyBudgetPolicy
    resolution: ResolvedEnergy
    status: Literal['complete', 'incomplete', 'unsupported']
    reason_codes: tuple[str, ...] = ()
    usable_capacity_wh: Positive | None = None
    available_wh: NonNegative | None = None
    predicted_wh: NonNegative | None = None
    uncertainty_fraction: NonNegative | None = None
    uncertainty_wh: NonNegative | None = None
    conservative_wh: NonNegative | None = None
    reserve_wh: NonNegative | None = None
    post_delivery_wh: float | None = None
    post_delivery_soc: float | None = None
    margin_wh: float | None = None
    dispatch_authorized: Literal[False] = False


def evaluate_energy_budget(candidate: Candidate, delivery: Delivery,
                           reference: ReferenceProfile | None = None,
                           resolution_policy: ResolutionPolicy = ResolutionPolicy(),
                           budget_policy: EnergyBudgetPolicy = EnergyBudgetPolicy()) -> EnergyBudget:
    """Resolve the model from the same candidate and delivery used for budgeting.

    Apply the allowance for the actual selected model, including fallback.
    Unknown values stay unknown. No freshness, station or dispatch assessment.
    Signed balances represent deficits, not physically negative battery charge.
    Allowances are scenario assumptions, not statistical confidence bounds.
    """
    resolved = resolve_energy(candidate, delivery, reference, resolution_policy)
    estimate = resolved.estimate
    common = dict(policy=budget_policy, resolution=resolved, status=estimate.status,
                  reason_codes=estimate.reason_codes)
    if estimate.status == 'unsupported':
        return EnergyBudget(**common)
    capacity = candidate.vehicle.usable_battery_wh
    predicted = estimate.service_journey_wh
    available = estimate.available_wh
    allowance = (budget_policy.baseline_uncertainty_fraction
                 if estimate.model == 'distance-baseline-v2'
                 else budget_policy.physics_uncertainty_fraction)
    extra = predicted * allowance if predicted is not None else None
    conservative = predicted * (1 + allowance) if predicted is not None else None
    reserve = capacity * budget_policy.reserve_fraction if capacity is not None else None
    post = available - conservative if available is not None and conservative is not None else None
    margin = post - reserve if post is not None and reserve is not None else None
    return EnergyBudget(**common, usable_capacity_wh=capacity, available_wh=available,
                        predicted_wh=predicted, uncertainty_fraction=allowance,
                        uncertainty_wh=extra, conservative_wh=conservative,
                        reserve_wh=reserve, post_delivery_wh=post,
                        post_delivery_soc=post / capacity if post is not None and capacity is not None else None,
                        margin_wh=margin)
