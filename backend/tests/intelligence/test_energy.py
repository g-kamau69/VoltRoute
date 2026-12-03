from datetime import datetime, timezone
import pytest
from intelligence.contracts import Candidate, Rider, Vehicle, Telemetry, Point, Journey, RouteSegment
from intelligence.energy import estimate_baseline


def candidate(**updates):
    def seg(km):
        return RouteSegment(distance_km=km, duration_seconds=km*120)
    data = dict(rider=Rider(rider_id='r1', affiliation='independent', verified=True,
                          availability='available', eligible_wait_seconds=0,
                          eligible_online_seconds=0, completed_deliveries=0, rating_count=0),
                vehicle=Vehicle(vehicle_id='v1', powertrain='electric_swap', operational=True,
                                max_payload_kg=20, usable_battery_wh=3200, baseline_wh_per_km=45),
                telemetry=Telemetry(vehicle_id='v1', observed_at=datetime(2026,11,29,tzinfo=timezone.utc),
                                    location=Point(latitude=-1.28,longitude=36.82), source='simulated', soc_fraction=.6),
                journey=Journey(pickup=(seg(2),seg(1)), delivery=(seg(8),), recovery=(seg(3),)))
    for key, value in updates.items():
        data[key] = type(data[key]).model_validate(data[key].model_dump() | value) if isinstance(value,dict) else value
    return Candidate(**data)


def test_complete():
    r=estimate_baseline(candidate())
    assert (r.pickup_wh,r.delivery_wh,r.recovery_wh,r.service_journey_wh,r.total_journey_wh,r.available_wh)==(135,360,135,495,630,1920)
    assert r.status=='complete' and not r.reason_codes and not r.dispatch_authorized

@pytest.mark.parametrize('powertrain',['petrol','pedal_assist'])
def test_unsupported(powertrain):
    r=estimate_baseline(candidate(vehicle={'powertrain':powertrain}))
    assert r.status=='unsupported' and r.total_journey_wh is None


def test_charge():
    assert estimate_baseline(candidate(vehicle={'powertrain':'electric_charge'})).total_journey_wh==630


def test_unknown_recovery():
    r=estimate_baseline(candidate(journey={'recovery':None}))
    assert r.service_journey_wh==495 and r.total_journey_wh is None and r.reason_codes==() and r.status=='complete'
    assert r.recovery_estimate_status=='not_supplied' and r.recovery_wh is None


def test_empty_recovery():
    r=estimate_baseline(candidate(journey={'recovery':()}))
    assert r.recovery_wh==0 and r.total_journey_wh==495 and r.status=='complete'


def test_missing_journey():
    r=estimate_baseline(candidate(journey=None))
    assert r.available_wh==1920 and r.total_journey_wh is None and r.reason_codes==('JOURNEY_MISSING',)


def test_missing_baseline():
    r=estimate_baseline(candidate(vehicle={'baseline_wh_per_km':None}))
    assert r.pickup_wh is None and r.available_wh==1920 and r.reason_codes==('BASELINE_CONSUMPTION_UNKNOWN',)


def test_missing_capacity():
    r=estimate_baseline(candidate(vehicle={'usable_battery_wh':None}))
    assert r.available_wh is None and r.total_journey_wh==630 and r.reason_codes==('BATTERY_CAPACITY_UNKNOWN',)


def test_missing_telemetry():
    r=estimate_baseline(candidate(telemetry=None))
    assert r.available_wh is None and r.reason_codes==('TELEMETRY_MISSING',)


def test_missing_soc():
    r=estimate_baseline(candidate(telemetry={'soc_fraction':None}))
    assert r.available_wh is None and r.reason_codes==('SOC_UNKNOWN',)


def test_depleted():
    r=estimate_baseline(candidate(telemetry={'soc_fraction':0}))
    assert r.available_wh==0 and r.status=='complete' and not r.dispatch_authorized


def test_multiple_missing():
    r=estimate_baseline(candidate(vehicle={'baseline_wh_per_km':None,'usable_battery_wh':None},telemetry=None,journey=None))
    assert len(r.reason_codes)==4 and r.status=='incomplete'


def test_zero_distance():
    z=RouteSegment(distance_km=0,duration_seconds=60)
    r=estimate_baseline(candidate(journey=Journey(pickup=(z,),delivery=(z,),recovery=())))
    assert r.total_journey_wh==0


def test_deterministic():
    c=candidate(); assert estimate_baseline(c)==estimate_baseline(c)


def test_recovery_does_not_change_service_prediction():
    a=estimate_baseline(candidate())
    b=estimate_baseline(candidate(journey={'recovery':None}))
    assert a.nominal_post_delivery_wh == b.nominal_post_delivery_wh == 1425
    assert a.nominal_post_delivery_soc == b.nominal_post_delivery_soc == pytest.approx(1425/3200)
    assert a.recovery_estimate_status == 'estimated'
    assert b.total_journey_wh is None


def test_shortfall_is_not_clamped():
    r=estimate_baseline(candidate(telemetry={'soc_fraction':0}))
    assert r.nominal_post_delivery_wh == -495
    assert r.nominal_post_delivery_soc == pytest.approx(-495/3200)
    assert not r.dispatch_authorized


def test_missing_soc_with_no_recovery():
    r=estimate_baseline(candidate(telemetry={'soc_fraction':None}, journey={'recovery':None}))
    assert r.status == 'incomplete' and r.reason_codes == ('SOC_UNKNOWN',)
    assert r.service_journey_wh == 495 and r.nominal_post_delivery_wh is None


def test_supplied_recovery_without_consumption_rate():
    r=estimate_baseline(candidate(vehicle={'baseline_wh_per_km':None}))
    assert r.recovery_estimate_status == 'unavailable'
    assert r.nominal_post_delivery_soc is None


def test_plug_in_without_station():
    r=estimate_baseline(candidate(vehicle={'powertrain':'electric_charge'}, journey={'recovery':None}))
    assert r.status == 'complete' and r.service_journey_wh == 495
    assert not r.dispatch_authorized
