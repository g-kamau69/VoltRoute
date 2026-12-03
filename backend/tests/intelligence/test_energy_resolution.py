import pytest
from pydantic import ValidationError
from intelligence.energy_resolution import ReferenceProfile, ResolutionPolicy, resolve_energy
from test_physics import c, D, seg
from intelligence.contracts import Journey

R = ReferenceProfile()
F = ResolutionPolicy(mode='physics_with_baseline_fallback')

def test_reference_reusable():
    assert R.bind('a').vehicle_id == 'a' and R.bind('b').vehicle_id == 'b'
    assert R.bind('a').rider_mass_kg == 75

@pytest.mark.parametrize('updates',[{'rider_mass_lower_kg':80},{'rider_mass_upper_kg':70},{'drivetrain_efficiency':1.1},{'auxiliary_power_w':-1},{'rolling_coefficient':2}])
def test_invalid_profiles(updates):
    with pytest.raises(ValidationError): ReferenceProfile(**updates)

def test_explicit_baseline():
    r=resolve_energy(c(),D,R,ResolutionPolicy(mode='baseline'))
    assert r.estimate.model=='distance-baseline-v2' and r.profile_version is None

def test_physics_metadata():
    r=resolve_energy(c(),D,R)
    assert r.estimate.status=='complete' and r.estimate.model=='steady-speed-physics-v1'
    assert r.assumed_rider_mass_kg==75 and r.profile_source=='engineering_assumption'
    assert r.telemetry_source=='simulated' and not r.dispatch_authorized

def test_strict_missing_profile():
    assert resolve_energy(c(),D).estimate.reason_codes==('PHYSICS_PROFILE_UNKNOWN',)

def test_missing_profile_fallback():
    r=resolve_energy(c(),D,None,F)
    assert r.fallback_used and r.physics_reason_codes==('PHYSICS_PROFILE_UNKNOWN',)
    assert r.estimate.status=='complete'

def test_missing_grade_fallback():
    q=c(journey=Journey(pickup=(seg(None),),delivery=(seg(),)))
    r=resolve_energy(q,D,R,F)
    assert r.fallback_used and r.physics_reason_codes==('ROUTE_GRADE_UNKNOWN',)

def test_no_fallback_when_battery_unknown():
    r=resolve_energy(c(telemetry={'soc_fraction':None}),D,None,F)
    assert not r.fallback_used and 'SOC_UNKNOWN' in r.estimate.reason_codes

def test_no_fallback_when_rate_unknown():
    r=resolve_energy(c(vehicle={'baseline_wh_per_km':None}),D,None,F)
    assert not r.fallback_used and r.estimate.status=='incomplete'

def test_no_fallback_unsupported():
    r=resolve_energy(c(vehicle={'powertrain':'petrol'}),D,R,F)
    assert not r.fallback_used and r.estimate.status=='unsupported'

def test_no_cheapest_model_selection():
    r=resolve_energy(c(vehicle={'baseline_wh_per_km':1}),D,R,F)
    assert r.estimate.model=='steady-speed-physics-v1' and not r.fallback_used

def test_mass_sensitivity():
    q=c(journey=Journey(pickup=(seg(.05),),delivery=(seg(.05),)))
    vals=[resolve_energy(q,D,R,ResolutionPolicy(mass_case=m)).estimate.service_journey_wh for m in ('lower','reference','upper')]
    assert vals[0]<vals[1]<vals[2]

def test_no_recovery_dependency():
    assert resolve_energy(c(),D,R)==resolve_energy(c(journey=Journey(pickup=(seg(),),delivery=(seg(),),recovery=(seg(None),))),D,R)

def test_determinism():
    assert resolve_energy(c(),D,R,F)==resolve_energy(c(),D,R,F)
