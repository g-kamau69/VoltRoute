"""Experimental operational baselines only: no energy gate or dispatch side effects."""
from math import fsum
from typing import Literal
from pydantic import Field
from .contracts import Contract, EvaluationRequest, CandidateEvaluation, NonNegative
from .operational import evaluate_operational, OperationalPolicy, DEFAULT_OPERATIONAL_POLICY


class Assignment(Contract):
    delivery_id: str
    rider_id: str
    vehicle_id: str
    pickup_seconds: NonNegative
    pickup_km: NonNegative


class Screening(Contract):
    delivery_id: str
    candidates: tuple[CandidateEvaluation, ...]


class BaselineResult(Contract):
    algorithm: Literal['B0', 'B1']
    policy_version: str
    dispatch_authorized: Literal[False] = False
    assignments: tuple[Assignment, ...]
    unassigned_delivery_ids: tuple[str, ...]
    screening: tuple[Screening, ...]
    total_pickup_km: NonNegative
    mean_pickup_seconds: NonNegative | None
    fulfillment_fraction: float | None = Field(ge=0, le=1)


def _prepare(requests, policy):
    requests = tuple(sorted(requests, key=lambda q: q.delivery.delivery_id))
    if len({q.delivery.delivery_id for q in requests}) != len(requests):
        raise ValueError('Duplicate delivery ID')
    if len({q.as_of for q in requests}) > 1:
        raise ValueError('Batch requires a common snapshot timestamp')
    riders, vehicles = {}, {}
    edges, screening = {}, []
    for q in requests:
        evaluations = evaluate_operational(q, policy)
        screening.append(Screening(delivery_id=q.delivery.delivery_id, candidates=evaluations))
        for c, e in zip(q.candidates, evaluations, strict=True):
            r, v = c.rider.rider_id, c.vehicle.vehicle_id
            # Simple bipartite solver assumes fixed, disjoint rider-bike pairs.
            if r in riders and riders[r] != v or v in vehicles and vehicles[v] != r:
                raise ValueError('Overlapping rider-bike pairs require a constrained solver')
            riders[r], vehicles[v] = v, r
            if e.eligible:
                assert c.journey is not None
                edges[(q.delivery.delivery_id, (r, v))] = Assignment(
                    delivery_id=q.delivery.delivery_id, rider_id=r, vehicle_id=v,
                    pickup_seconds=fsum(s.duration_seconds for s in c.journey.pickup),
                    pickup_km=fsum(s.distance_km for s in c.journey.pickup))
    return requests, edges, tuple(screening)


def _result(algorithm, policy, requests, assignments, screening):
    assignments = tuple(sorted(assignments, key=lambda a: a.delivery_id))
    assigned = {a.delivery_id for a in assignments}
    n = len(assignments)
    return BaselineResult(algorithm=algorithm, policy_version=policy.version,
        assignments=assignments, screening=screening,
        unassigned_delivery_ids=tuple(q.delivery.delivery_id for q in requests if q.delivery.delivery_id not in assigned),
        total_pickup_km=fsum(a.pickup_km for a in assignments),
        mean_pickup_seconds=fsum(a.pickup_seconds for a in assignments)/n if n else None,
        fulfillment_fraction=n/len(requests) if requests else None)


def nearest_rider(requests: tuple[EvaluationRequest, ...], policy: OperationalPolicy = DEFAULT_OPERATIONAL_POLICY) -> BaselineResult:
    """B0: sequential nearest by pickup ETA, then distance, then IDs."""
    requests, edges, screening = _prepare(requests, policy)
    used, selected = set(), []
    for q in sorted(requests, key=lambda q: (q.delivery.requested_at, q.delivery.delivery_id)):
        options = [a for (d,p), a in edges.items() if d == q.delivery.delivery_id and p not in used]
        if options:
            a = min(options, key=lambda a: (a.pickup_seconds, a.pickup_km, a.rider_id, a.vehicle_id))
            selected.append(a)
            used.add((a.rider_id, a.vehicle_id))
    return _result('B0', policy, requests, selected, screening)


def minimum_cost_matching(requests: tuple[EvaluationRequest, ...], policy: OperationalPolicy = DEFAULT_OPERATIONAL_POLICY) -> BaselineResult:
    """B1: maximize fulfillment, then minimize total pickup ETA using SciPy.

    This is a matching baseline inspired by FoodMatch, not its full algorithm.
    Dummy columns allow unmatched deliveries; forbidden edges cost infinity.
    """
    from scipy.optimize import linear_sum_assignment
    import numpy as np
    requests, edges, screening = _prepare(requests, policy)
    if not requests or not edges:
        return _result('B1', policy, requests, (), screening)
    jobs = [q.delivery.delivery_id for q in requests]
    pairs = sorted({p for _, p in edges})
    n, m = len(jobs), len(pairs)
    # Every real edge costs <= 1, so one extra assignment outweighs any
    # possible aggregate real-edge cost difference (<= n).
    scale = max(1.0, max(a.pickup_seconds for a in edges.values()))
    matrix = np.full((n, m+n), np.inf)
    matrix[:, m:] = n+1
    for i,d in enumerate(jobs):
        for j,p in enumerate(pairs):
            if (d,p) in edges:
                matrix[i,j] = edges[d,p].pickup_seconds/scale
    rows, cols = linear_sum_assignment(matrix)
    selected = [edges[jobs[i], pairs[j]] for i,j in zip(rows,cols) if j < m]
    return _result('B1', policy, requests, selected, screening)
