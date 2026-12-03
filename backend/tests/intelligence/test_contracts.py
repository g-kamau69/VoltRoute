from datetime import datetime, timezone, timedelta
import pytest
from pydantic import ValidationError
from intelligence.contracts import (Point, Vehicle, Telemetry, Rider, Delivery, RouteSegment, Journey, Candidate, EvaluationRequest, CandidateEvaluation)
from intelligence.policies import AllocationPolicy, EXPERIMENTAL_V1

NOW = datetime(2026, 11, 28, tzinfo=timezone.utc)
POINT = Point(latitude=-1.28, longitude=36.82)

def rider(**updates):
    return Rider(**(dict(rider_id='r1', affiliation='independent', verified=True, availability='available', eligible_wait_seconds=300, eligible_online_seconds=3600, completed_deliveries=0, rating_count=0) | updates))

def vehicle(**updates):
    return Vehicle(**(dict(vehicle_id='v1', powertrain='electric_swap', operational=True, max_payload_kg=20, usable_battery_wh=3200, baseline_wh_per_km=45) | updates))

def delivery(**updates):
    return Delivery(**(dict(delivery_id='d1', pickup=POINT, destination=POINT, payload_kg=2, requested_at=NOW) | updates))

def telemetry(**updates):
    return Telemetry(**(dict(vehicle_id='v1', observed_at=NOW, location=POINT, soc_fraction=.6, source='simulated') | updates))

@pytest.mark.parametrize('lat,lon', [(91,0),(0,181),(float('nan'),0)])
def test_invalid_coordinate(lat,lon):
    with pytest.raises(ValidationError): Point(latitude=lat, longitude=lon)

@pytest.mark.parametrize('soc', [-.1,1.1,float('inf')])
def test_invalid_soc(soc):
    with pytest.raises(ValidationError): telemetry(soc_fraction=soc)

@pytest.mark.parametrize('updates',[{'eligible_wait_seconds':4000},{'affiliation':'fleet'},{'fleet_id':'f1'},{'rating_count':1},{'average_rating':5},{'rider_id':'  '}])
def test_rider_consistency(updates):
    with pytest.raises(ValidationError): rider(**updates)

def test_unknown_energy_retained():
    assert vehicle(usable_battery_wh=None).usable_battery_wh is None
    assert telemetry(soc_fraction=None).soc_fraction is None

def test_negative_payload():
    with pytest.raises(ValidationError): delivery(payload_kg=-1)

def test_naive_time():
    with pytest.raises(ValidationError): telemetry(observed_at=NOW.replace(tzinfo=None))

def test_deadline():
    with pytest.raises(ValidationError): delivery(deadline=NOW-timedelta(seconds=1))

def test_invalid_segment():
    with pytest.raises(ValidationError): RouteSegment(distance_km=1,duration_seconds=0)

def test_unknown_recovery():
    segment=RouteSegment(distance_km=1,duration_seconds=120)
    assert Journey(pickup=(segment,),delivery=(segment,)).recovery is None

def test_mismatched_telemetry():
    with pytest.raises(ValidationError): Candidate(rider=rider(),vehicle=vehicle(),telemetry=telemetry(vehicle_id='other'))

def test_round_trip_and_immutable():
    req=EvaluationRequest(request_id='req1',as_of=NOW,delivery=delivery(),candidates=(Candidate(rider=rider(),vehicle=vehicle(),telemetry=telemetry()),))
    assert EvaluationRequest.model_validate_json(req.model_dump_json()) == req
    with pytest.raises(ValidationError): req.request_id='other'

def test_duplicate_candidate():
    c=Candidate(rider=rider(),vehicle=vehicle())
    with pytest.raises(ValidationError): EvaluationRequest(request_id='req1',as_of=NOW,delivery=delivery(),candidates=(c,c))

def test_future_telemetry():
    c=Candidate(rider=rider(),vehicle=vehicle(),telemetry=telemetry(observed_at=NOW+timedelta(seconds=1)))
    with pytest.raises(ValidationError): EvaluationRequest(request_id='req1',as_of=NOW,delivery=delivery(),candidates=(c,))

def test_excluded_cannot_score():
    with pytest.raises(ValidationError): CandidateEvaluation(rider_id='r1',vehicle_id='v1',eligible=False,reason_codes=('OFFLINE',),score=.9)

def test_policy():
    assert EXPERIMENTAL_V1.version == 'experimental-v1'
    with pytest.raises(ValidationError): AllocationPolicy(version='invalid',pickup_eta=.9)
