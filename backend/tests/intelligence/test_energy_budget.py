import pytest
from pydantic import ValidationError
from intelligence.contracts import Journey
from intelligence.energy_resolution import ReferenceProfile, ResolutionPolicy
from intelligence.energy_budget import EnergyBudgetPolicy, evaluate_energy_budget
from test_physics import c, D, seg

R = ReferenceProfile()
B = ResolutionPolicy(mode='baseline')
F = ResolutionPolicy(mode='physics_with_baseline_fallback')


def budget(candidate=None, mode=B, policy=EnergyBudgetPolicy(), reference=R):
    return evaluate_energy_budget(candidate if candidate is not None else c(), D, reference, mode, policy)


def test_hand_calculation():
    r = budget()
    assert r.status == 'complete'
    assert r.predicted_wh == 90
    assert r.available_wh == 1920
    assert r.uncertainty_wh == 18
    assert r.conservative_wh == 108
    assert r.reserve_wh == 320
    assert r.post_delivery_wh == 1812
    assert r.margin_wh == 1492
    assert r.post_delivery_soc == pytest.approx(1812/3200)
    assert not r.dispatch_authorized


@pytest.mark.parametrize('soc,margin',[(.25,0),(.20,-160),(.30,160)])
def test_reserve_boundary(soc,margin):
    q=c(vehicle={'baseline_wh_per_km':200}, telemetry={'soc_fraction':soc})
    assert budget(q).margin_wh == pytest.approx(margin)


def test_negative_balance_preserved():
    r=budget(c(telemetry={'soc_fraction':0}))
    assert r.post_delivery_wh == -108 and r.margin_wh == -428


def test_zero_allowance_and_reserve():
    r=budget(policy=EnergyBudgetPolicy(baseline_uncertainty_fraction=0,reserve_fraction=0))
    assert r.conservative_wh==90 and r.reserve_wh==0 and r.margin_wh==1830


def test_model_specific_allowance():
    p=EnergyBudgetPolicy(baseline_uncertainty_fraction=.4,physics_uncertainty_fraction=.1)
    r=budget(mode=ResolutionPolicy(),policy=p)
    assert r.uncertainty_fraction==.1
    assert r.conservative_wh==pytest.approx(r.predicted_wh*1.1)


def test_fallback_uses_actual_model():
    p=EnergyBudgetPolicy(baseline_uncertainty_fraction=.4,physics_uncertainty_fraction=.1)
    r=budget(mode=F,policy=p,reference=None)
    assert r.resolution.fallback_used and r.uncertainty_fraction==.4
    assert r.conservative_wh==pytest.approx(126)


@pytest.mark.parametrize('updates',[{'reserve_fraction':1.01},{'reserve_fraction':-.01},{'physics_uncertainty_fraction':-1},{'baseline_uncertainty_fraction':float('nan')},{'physics_uncertainty_fraction':float('inf')}])
def test_invalid_policy(updates):
    with pytest.raises(ValidationError): EnergyBudgetPolicy(**updates)


def test_missing_soc():
    r=budget(c(telemetry={'soc_fraction':None}))
    assert r.status=='incomplete' and r.conservative_wh==108
    assert r.available_wh is None and r.margin_wh is None
    assert 'SOC_UNKNOWN' in r.reason_codes


def test_missing_capacity():
    r=budget(c(vehicle={'usable_battery_wh':None}))
    assert r.status=='incomplete' and r.reserve_wh is None and r.margin_wh is None


def test_missing_journey():
    r=budget(c(journey=None))
    assert r.status=='incomplete' and r.conservative_wh is None and r.margin_wh is None


def test_unsupported():
    r=budget(c(vehicle={'powertrain':'petrol'}))
    assert r.status=='unsupported' and r.margin_wh is None and r.reserve_wh is None


def test_recovery_independence():
    r=budget(c(journey=Journey(pickup=(seg(),),delivery=(seg(),),recovery=(seg(km=50),))))
    assert r.margin_wh==budget().margin_wh


def test_replay():
    assert budget()==budget()


def test_zero_service():
    r=budget(c(journey=Journey(pickup=(seg(km=0,seconds=0),),delivery=(seg(km=0,seconds=0),))))
    assert r.predicted_wh==0 and r.margin_wh==1600
