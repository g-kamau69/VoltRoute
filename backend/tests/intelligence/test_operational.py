from datetime import datetime, timezone, timedelta
import pytest
from pydantic import ValidationError
from intelligence.contracts import Point, Rider, Vehicle, Telemetry, Delivery, Journey, RouteSegment, Candidate, EvaluationRequest
from intelligence.operational import evaluate_operational, OperationalPolicy, Reason

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)
P = Point(latitude=-1.28, longitude=36.82)

def candidate(rider=None, vehicle=None, telemetry=None, journey=None, **overrides):
    data = dict(rider=Rider(rider_id='r1', affiliation='independent', verified=True, availability='available', eligible_wait_seconds=60, eligible_online_seconds=120, completed_deliveries=0, rating_count=0), vehicle=Vehicle(vehicle_id='v1', powertrain='electric_swap', operational=True, max_payload_kg=20), telemetry=Telemetry(vehicle_id='v1', observed_at=NOW, location=P, source='simulated'), journey=Journey(pickup=(RouteSegment(distance_km=2,duration_seconds=300),), delivery=(RouteSegment(distance_km=4,duration_seconds=600),)))
    for key, updates in [('rider',rider),('vehicle',vehicle),('telemetry',telemetry),('journey',journey)]:
        if updates is not None:
            data[key] = type(data[key]).model_validate(data[key].model_dump() | updates)
    return Candidate(**(data | overrides))

def request(*candidates, **updates):
    delivery = Delivery(delivery_id='d1', pickup=P, destination=P, payload_kg=2, requested_at=NOW-timedelta(minutes=1))
    return EvaluationRequest(request_id='q1', as_of=NOW, delivery=Delivery.model_validate(delivery.model_dump() | updates), candidates=candidates)

def result(c, **delivery):
    return evaluate_operational(request(c, **delivery))[0]

def test_pass_is_unscored_even_when_energy_unknown():
    r=result(candidate()); assert r.eligible and r.score is None and not r.reason_codes

@pytest.mark.parametrize('state',['busy','offline','break','charging','interrupted'])
def test_unavailable(state):
    assert result(candidate(rider={'availability':state})).reason_codes == (Reason.UNAVAILABLE,)

def test_unverified():
    assert result(candidate(rider={'verified':False})).reason_codes == (Reason.UNVERIFIED,)

def test_vehicle():
    assert result(candidate(vehicle={'operational':False})).reason_codes == (Reason.VEHICLE_UNAVAILABLE,)

def test_payload_boundary():
    assert result(candidate(),payload_kg=20).eligible
    assert result(candidate(),payload_kg=20.01).reason_codes == (Reason.PAYLOAD,)

def test_freshness_boundary():
    assert result(candidate(telemetry={'observed_at':NOW-timedelta(seconds=120)})).eligible
    assert result(candidate(telemetry={'observed_at':NOW-timedelta(seconds=121)})).reason_codes == (Reason.STALE_TELEMETRY,)

def test_missing_telemetry():
    c=candidate(); c=Candidate.model_validate(c.model_dump() | {'telemetry':None}); assert result(c).reason_codes == (Reason.MISSING_TELEMETRY,)

def test_missing_journey():
    c=Candidate.model_validate(candidate().model_dump() | {'journey':None}); assert result(c).reason_codes == (Reason.MISSING_JOURNEY,)

@pytest.mark.parametrize('seconds,eligible',[(900,True),(901,False)])
def test_pickup_limit(seconds,eligible):
    c=candidate(journey={'pickup':(RouteSegment(distance_km=2,duration_seconds=seconds),)})
    assert result(c).eligible == eligible

def test_deadline_includes_service():
    assert result(candidate(),deadline=NOW+timedelta(seconds=1080)).eligible
    assert result(candidate(),deadline=NOW+timedelta(seconds=1079)).reason_codes == (Reason.DEADLINE,)

def test_elapsed_deadline():
    assert Reason.DEADLINE in result(candidate(),deadline=NOW-timedelta(seconds=1)).reason_codes

def test_multiple_reasons():
    r=result(candidate(rider={'verified':False,'availability':'offline'},vehicle={'operational':False}),payload_kg=30)
    assert r.reason_codes == (Reason.UNVERIFIED,Reason.UNAVAILABLE,Reason.VEHICLE_UNAVAILABLE,Reason.PAYLOAD)
    assert not r.eligible and r.score is None

def test_affiliation_and_reputation_neutral():
    a=candidate(); b=candidate(rider={'rider_id':'r2','affiliation':'fleet','fleet_id':'f1','completed_deliveries':100,'rating_count':10,'average_rating':5})
    results=evaluate_operational(request(a,b)); assert all(r.eligible for r in results)
    assert [r.rider_id for r in results]==['r1','r2']

def test_empty_pool():
    assert evaluate_operational(request()) == ()

def test_policy_override():
    assert not evaluate_operational(request(candidate()),OperationalPolicy(max_pickup_seconds=299))[0].eligible

def test_invalid_policy():
    with pytest.raises(ValidationError): OperationalPolicy(max_telemetry_age_seconds=-1)

def test_deterministic():
    q=request(candidate()); assert evaluate_operational(q)==evaluate_operational(q)
