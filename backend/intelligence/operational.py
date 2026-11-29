"""Pure operational screening.

Passing this gate does not establish energy safety.
"""

from enum import Enum
from math import fsum

from pydantic import Field

from .contracts import (
    Contract,
    EvaluationRequest,
    CandidateEvaluation,
)


class Reason(str, Enum):

    UNVERIFIED = "RIDER_UNVERIFIED"

    UNAVAILABLE = "RIDER_UNAVAILABLE"

    VEHICLE_UNAVAILABLE = "VEHICLE_UNAVAILABLE"

    PAYLOAD = "PAYLOAD_EXCEEDS_CAPACITY"

    MISSING_TELEMETRY = "TELEMETRY_MISSING"

    STALE_TELEMETRY = "TELEMETRY_STALE"

    MISSING_JOURNEY = "JOURNEY_MISSING"

    PICKUP_ETA = "PICKUP_ETA_EXCEEDS_LIMIT"

    DEADLINE = "DELIVERY_DEADLINE_INFEASIBLE"


class OperationalPolicy(Contract):

    version: str = Field(
        default="operational-experimental-v1",
        min_length=1,
    )

    max_telemetry_age_seconds: int = Field(
        default=120,
        ge=0,
    )

    max_pickup_seconds: int = Field(
        default=900,
        gt=0,
    )

    pickup_service_seconds: int = Field(
        default=120,
        ge=0,
    )

    delivery_service_seconds: int = Field(
        default=60,
        ge=0,
    )


DEFAULT_OPERATIONAL_POLICY = OperationalPolicy()


def evaluate_operational(
    request: EvaluationRequest,
    policy: OperationalPolicy = DEFAULT_OPERATIONAL_POLICY,
) -> tuple[CandidateEvaluation, ...]:

    """
    Return one unscored operational result per candidate.

    All applicable exclusion reasons are reported.

    No assignments or resource reservations occur.
    Routes and availability are supplied by the caller.
    """

    results = []

    for candidate in request.candidates:

        rider = candidate.rider
        vehicle = candidate.vehicle

        reasons: list[str] = []

        def reject(reason: Reason) -> None:
            reasons.append(reason.value)

        # ==========================================
        # RIDER ELIGIBILITY
        # ==========================================

        if not rider.verified:
            reject(Reason.UNVERIFIED)

        if rider.availability != "available":
            reject(Reason.UNAVAILABLE)

        # ==========================================
        # VEHICLE ELIGIBILITY
        # ==========================================

        if not vehicle.operational:
            reject(Reason.VEHICLE_UNAVAILABLE)

        if request.delivery.payload_kg > vehicle.max_payload_kg:
            reject(Reason.PAYLOAD)

        # ==========================================
        # TELEMETRY VALIDATION
        # ==========================================

        if candidate.telemetry is None:

            reject(Reason.MISSING_TELEMETRY)

        elif (
            request.as_of
            - candidate.telemetry.observed_at
        ).total_seconds() > policy.max_telemetry_age_seconds:

            reject(Reason.STALE_TELEMETRY)

        # ==========================================
        # JOURNEY VALIDATION
        # ==========================================

        deadline = request.delivery.deadline

        if candidate.journey is None:

            reject(Reason.MISSING_JOURNEY)

            if (
                deadline is not None
                and deadline < request.as_of
            ):
                reject(Reason.DEADLINE)

        else:

            # Calculate actual pickup travel duration
            pickup_seconds = fsum(
                segment.duration_seconds
                for segment in candidate.journey.pickup
            )

            # Calculate delivery travel duration
            delivery_seconds = fsum(
                segment.duration_seconds
                for segment in candidate.journey.delivery
            )

            # Maximum permitted pickup travel time
            if pickup_seconds > policy.max_pickup_seconds:

                reject(Reason.PICKUP_ETA)

            # Total time until delivery completion
            completion_seconds = (
                pickup_seconds
                + delivery_seconds
                + policy.pickup_service_seconds
                + policy.delivery_service_seconds
            )

            # Check whether delivery can meet its deadline
            if deadline is not None:

                remaining_seconds = (
                    deadline - request.as_of
                ).total_seconds()

                if completion_seconds > remaining_seconds:

                    reject(Reason.DEADLINE)

        # ==========================================
        # EXPLAINABLE EVALUATION RESULT
        # ==========================================

        results.append(
            CandidateEvaluation(
                rider_id=rider.rider_id,
                vehicle_id=vehicle.vehicle_id,
                eligible=not reasons,
                reason_codes=tuple(reasons),
                score=None,
            )
        )

    return tuple(results)
