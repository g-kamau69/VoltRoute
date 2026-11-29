from datetime import timedelta
import pytest
from intelligence.baselines import nearest_rider, minimum_cost_matching
from intelligence.contracts import RouteSegment, EvaluationRequest
from test_operational import candidate, request, NOW


def edge(r, seconds, **kw):
    return candidate(rider={'rider_id':r}, vehicle={'vehicle_id':r+'v'}, telemetry={'vehicle_id':r+'v'}, journey={'pickup':(RouteSegment(distance_km=seconds/100, duration_seconds=seconds),)}, **kw)


def job(d,*cs):
    return request(*cs, delivery_id=d)


@pytest.mark.parametrize('solve',[nearest_rider,minimum_cost_matching])
def test_empty(solve):
    r=solve(()); assert r.fulfillment_fraction is None and r.mean_pickup_seconds is None


@pytest.mark.parametrize('solve',[nearest_rider,minimum_cost_matching])
def test_excluded(solve):
    r=solve((job('a',edge('r',901)),)); assert not r.assignments and r.unassigned_delivery_ids==('a',) and r.fulfillment_fraction==0
    assert r.screening[0].candidates[0].reason_codes==('PICKUP_ETA_EXCEEDS_LIMIT',)


@pytest.mark.parametrize('solve',[nearest_rider,minimum_cost_matching])
def test_no_double_assignment(solve):
    r=solve((job('a',edge('r',100)),job('b',edge('r',200)))); assert len(r.assignments)==1 and len(r.unassigned_delivery_ids)==1 and not r.dispatch_authorized


def test_matching_beats_greedy():
    qs=(job('a',edge('r1',100),edge('r2',200)),job('b',edge('r1',150),edge('r2',800)))
    a,b=nearest_rider(qs),minimum_cost_matching(qs)
    assert a.mean_pickup_seconds==450 and b.mean_pickup_seconds==175
    assert b.total_pickup_km==3.5 and b.fulfillment_fraction==1


def test_cardinality_before_cost():
    qs=(job('a',edge('r1',1),edge('r2',900)),job('b',edge('r1',900)))
    assert nearest_rider(qs).fulfillment_fraction==.5
    assert minimum_cost_matching(qs).fulfillment_fraction==1


def test_nearest_eta_not_distance():
    a=edge('a',200); b=edge('b',100)
    assert nearest_rider((job('a',a,b),)).assignments[0].rider_id=='b'


@pytest.mark.parametrize('solve',[nearest_rider,minimum_cost_matching])
def test_duplicate_delivery(solve):
    q=job('a',edge('r',100))
    with pytest.raises(ValueError,match='Duplicate delivery'): solve((q,q))


@pytest.mark.parametrize('solve',[nearest_rider,minimum_cost_matching])
def test_overlap(solve):
    a=edge('r',100); b=candidate(rider={'rider_id':'r'})
    with pytest.raises(ValueError,match='Overlapping'): solve((job('a',a),job('b',b)))


@pytest.mark.parametrize('solve',[nearest_rider,minimum_cost_matching])
def test_snapshot(solve):
    a=job('a',edge('r',100)); b=job('b',edge('r',100))
    b=EvaluationRequest.model_validate(b.model_dump()|{'as_of':NOW+timedelta(seconds=1)})
    with pytest.raises(ValueError,match='common snapshot'): solve((a,b))


@pytest.mark.parametrize('solve',[nearest_rider,minimum_cost_matching])
def test_replay(solve):
    qs=(job('a',edge('a',100),edge('b',100)),job('b',edge('a',100),edge('b',100)))
    assert solve(qs)==solve(qs)
    assert solve(qs).assignments==solve(tuple(reversed(qs))).assignments
