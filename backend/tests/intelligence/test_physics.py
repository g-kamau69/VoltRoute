from datetime import datetime, timezone
import pytest
from pydantic import ValidationError
from intelligence.contracts import Delivery, Point, Journey, RouteSegment
from intelligence.physics import MotorcycleProfile, segment_energy, estimate_physics
from test_energy import candidate

P = MotorcycleProfile(vehicle_id='v1', curb_mass_kg=110, rider_mass_kg=70,
    rolling_coefficient=.015, drag_area_m2=.65, air_density_kg_m3=1.1,
    drivetrain_efficiency=.85, auxiliary_power_w=50)
D = Delivery(delivery_id='d1', pickup=Point(latitude=-1.28,longitude=36.82),
    destination=Point(latitude=-1.29,longitude=36.83), payload_kg=10,
    requested_at=datetime(2026,11,29,tzinfo=timezone.utc))

def seg(grade=0, seconds=100, km=1):
    return RouteSegment(distance_km=km, duration_seconds=seconds, grade_fraction=grade)

def c(**updates):
    return candidate(**({'journey':Journey(pickup=(seg(),),delivery=(seg(),))} | updates))

def test_flat_hand_calculation():
    # 26.487 N rolling, 35.75 N drag, 10 m/s, 100 s.
    assert segment_energy(seg(), P, 0) == pytest.approx(((26.487+35.75)*1000/.85+5000)/3600)

def test_payload():
    assert segment_energy(seg(),P,10)>segment_energy(seg(),P,0)

def test_grade():
    assert segment_energy(seg(.05),P,0)>segment_energy(seg(),P,0)>segment_energy(seg(-.05),P,0)

def test_no_regeneration():
    assert segment_energy(seg(-.2),P,0)==pytest.approx(50*100/3600)

def test_speed():
    assert segment_energy(seg(seconds=50),P,0)>segment_energy(seg(),P,0)

def test_idle():
    assert segment_energy(seg(None,360,0),P,0)==5

def test_zero():
    assert segment_energy(seg(None,0,0),P,0)==0

def test_unknown_grade():
    assert segment_energy(seg(None),P,0) is None

def test_complete():
    r=estimate_physics(c(),D,P)
    assert r.status=='complete' and not r.dispatch_authorized
    assert r.pickup_wh==segment_energy(seg(),P,0)
    assert r.delivery_wh==segment_energy(seg(),P,10)
    assert r.service_journey_wh==pytest.approx(r.pickup_wh+r.delivery_wh)
    assert r.nominal_post_delivery_wh==pytest.approx(1920-r.service_journey_wh)
    assert r.nominal_post_delivery_soc==pytest.approx(r.nominal_post_delivery_wh/3200)

def test_recovery_irrelevant():
    assert estimate_physics(c(),D,P)==estimate_physics(c(journey=Journey(pickup=(seg(),),delivery=(seg(),),recovery=(seg(None),))),D,P)

def test_missing_profile():
    assert estimate_physics(c(),D,None).reason_codes==('PHYSICS_PROFILE_UNKNOWN',)

def test_partial_grade():
    r=estimate_physics(c(journey=Journey(pickup=(seg(),),delivery=(seg(None),))),D,P)
    assert r.status=='incomplete' and r.pickup_wh is not None and r.service_journey_wh is None
    assert r.reason_codes==('ROUTE_GRADE_UNKNOWN',)

def test_missing_soc():
    r=estimate_physics(c(telemetry={'soc_fraction':None}),D,P)
    assert r.service_journey_wh is not None and r.nominal_post_delivery_wh is None
    assert r.reason_codes==('SOC_UNKNOWN',)

def test_depleted():
    assert estimate_physics(c(telemetry={'soc_fraction':0}),D,P).nominal_post_delivery_soc<0

def test_profile_identity():
    with pytest.raises(ValueError):
        estimate_physics(c(),D,P.model_copy(update={'vehicle_id':'other'}))

@pytest.mark.parametrize('powertrain',['petrol','pedal_assist'])
def test_unsupported(powertrain):
    assert estimate_physics(c(vehicle={'powertrain':powertrain}),D,P).status=='unsupported'

@pytest.mark.parametrize('eff',[0,1.1,float('nan')])
def test_efficiency_validation(eff):
    with pytest.raises(ValidationError):
        MotorcycleProfile.model_validate(P.model_dump() | {'drivetrain_efficiency':eff})

def test_missing_inputs():
    r=estimate_physics(c(vehicle={'usable_battery_wh':None},telemetry=None,journey=None),D,None)
    assert len(r.reason_codes)==4 and r.service_journey_wh is None

def test_baseline_rate_not_needed():
    assert estimate_physics(c(vehicle={'baseline_wh_per_km':None}),D,P).status=='complete'

def test_multisegment():
    r=estimate_physics(c(journey=Journey(pickup=(seg(),seg()),delivery=(seg(),))),D,P)
    assert r.pickup_wh==pytest.approx(2*segment_energy(seg(),P,0))
