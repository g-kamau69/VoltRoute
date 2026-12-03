"""Experimental distance-based battery energy prediction, not a dispatch gate.

No terrain, payload, auxiliary loads, charging, or field calibration is assumed.
"""
from math import fsum
from typing import Literal

from .contracts import Candidate, Contract, Identifier, NonNegative


class EnergyEstimate(Contract):
    rider_id: Identifier
    vehicle_id: Identifier
    model: Literal['distance-baseline-v2'] = 'distance-baseline-v2'
    status: Literal['complete', 'incomplete', 'unsupported']
    reason_codes: tuple[str, ...] = ()
    recovery_estimate_status: Literal['not_supplied', 'estimated', 'unavailable', 'unsupported'] = 'not_supplied'
    nominal_post_delivery_wh: float | None = None
    nominal_post_delivery_soc: float | None = None
    pickup_wh: NonNegative | None = None
    delivery_wh: NonNegative | None = None
    recovery_wh: NonNegative | None = None
    service_journey_wh: NonNegative | None = None
    total_journey_wh: NonNegative | None = None
    available_wh: NonNegative | None = None
    dispatch_authorized: Literal[False] = False


def estimate_baseline(candidate: Candidate) -> EnergyEstimate:
    """Calculate nominal Wh for each known leg, preserving unknown inputs.

    'complete' means service and battery inputs are present, independent of recovery.
    Negative nominal balances indicate an energy shortfall, not physical negative SoC.
    No reserve, uncertainty, reachability or freshness assessment is performed.
    Empty recovery tuple is an explicitly supplied zero-distance recovery leg.
    Petrol and pedal-assist are unsupported in this motorcycle battery model.
    """
    identity = dict(rider_id=candidate.rider.rider_id,
                    vehicle_id=candidate.vehicle.vehicle_id)
    v, t, j = candidate.vehicle, candidate.telemetry, candidate.journey
    if v.powertrain not in ('electric_swap', 'electric_charge'):
        return EnergyEstimate(**identity, status='unsupported',
                              reason_codes=('POWERTRAIN_UNSUPPORTED',),
                              recovery_estimate_status='unsupported')
    reasons = []
    if v.baseline_wh_per_km is None:
        reasons.append('BASELINE_CONSUMPTION_UNKNOWN')
    if v.usable_battery_wh is None:
        reasons.append('BATTERY_CAPACITY_UNKNOWN')
    if t is None:
        reasons.append('TELEMETRY_MISSING')
    elif t.soc_fraction is None:
        reasons.append('SOC_UNKNOWN')
    if j is None:
        reasons.append('JOURNEY_MISSING')
    available = None
    if v.usable_battery_wh is not None and t is not None and t.soc_fraction is not None:
        available = v.usable_battery_wh * t.soc_fraction
    pickup = delivery = recovery = service = total = None
    if j is not None and v.baseline_wh_per_km is not None:
        def leg_energy(segments):
            return fsum(s.distance_km for s in segments) * v.baseline_wh_per_km
        pickup = leg_energy(j.pickup)
        delivery = leg_energy(j.delivery)
        service = fsum((pickup, delivery))
        if j.recovery is not None:
            recovery = leg_energy(j.recovery)
            total = fsum((service, recovery))
    recovery_status = ('not_supplied' if j is None or j.recovery is None
                       else 'estimated' if recovery is not None else 'unavailable')
    balance = available - service if available is not None and service is not None else None
    post_soc = balance / v.usable_battery_wh if balance is not None else None
    return EnergyEstimate(**identity, status='incomplete' if reasons else 'complete',
                          recovery_estimate_status=recovery_status,
                          nominal_post_delivery_wh=balance,
                          nominal_post_delivery_soc=post_soc,
                          reason_codes=tuple(reasons), pickup_wh=pickup,
                          delivery_wh=delivery, recovery_wh=recovery,
                          service_journey_wh=service, total_journey_wh=total,
                          available_wh=available)
