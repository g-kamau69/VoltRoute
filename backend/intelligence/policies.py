"""Experimental policy parameters; no ranking algorithm in batch 1.1."""
from math import isclose
from pydantic import model_validator
from .contracts import Contract, Fraction, Identifier

class AllocationPolicy(Contract):
    version: Identifier
    pickup_eta: Fraction = .22
    energy_margin: Fraction = .10
    route_efficiency: Fraction = .12
    online_wait: Fraction = .08
    opportunity_deficit: Fraction = .18
    rating: Fraction = .10
    experience: Fraction = .05
    engagement: Fraction = .08
    reliability: Fraction = .07

    @model_validator(mode='after')
    def check_weights(self):
        weights = self.model_dump(exclude={'version'})
        if not isclose(sum(weights.values()), 1.0, rel_tol=0, abs_tol=1e-9):
            raise ValueError('Weights must sum to one')
        return self

EXPERIMENTAL_V1 = AllocationPolicy(version='experimental-v1')
