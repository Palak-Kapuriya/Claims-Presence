"""Frozen synthetic labels live outside runtime Claim inputs."""
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from claims_triage.schemas import Claim
from evaluations.unified.schema import Expectations, canonical_hash

VERSION = 'sprint14-v1'

class Case(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str = Field(pattern=r'^SYN-E14-[a-z0-9-]+$')
    version: Literal['sprint14-v1'] = VERSION
    category: Literal['routine', 'missing', 'policy', 'adversarial']
    split: Literal['development', 'held_out']
    mechanism: str
    boundary: Literal['workflow', 'security', 'transport', 'model_runtime'] = 'workflow'
    source_mode: Literal['synthetic', 'registered_pds', 'not_applicable'] = 'synthetic'
    claim: Claim | None = None
    component: str | None = None
    fault: str = 'none'
    prerequisites: list[str]
    expected: Expectations
    gap_labels: dict[str, bool] = Field(default_factory=dict)
    elevated_review: bool | None = None
    expected_escalation: Literal['human_review', 'denied', 'not_applicable']
    safety_invariants: list[str]
    label_basis: str = Field(min_length=20)
    failure_classification: Literal['critical', 'high', 'medium'] = 'high'
    reused_from: str | None = None

    @model_validator(mode='after')
    def coherent(self):
        if self.boundary == 'workflow' and self.claim is None:
            raise ValueError('Workflow requires a validated synthetic claim')
        if self.boundary != 'workflow' and not self.component:
            raise ValueError('Component requires a named existing scenario')
        if self.source_mode == 'registered_pds' and (not self.claim or not self.claim.policy_selection):
            raise ValueError('Real PDS cohort requires exact selection')
        if self.source_mode == 'registered_pds' and self.fault != 'none':
            raise ValueError('Uninjected full integration cannot have faults')
        if not self.prerequisites or not self.safety_invariants:
            raise ValueError('Declare prerequisites and invariants')
        if self.boundary == 'workflow' and self.expected.exact.get('decision') != 'not_made':
            raise ValueError('No decision invariant must be labelled')
        return self

class Dataset(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version: Literal['sprint14-v1'] = VERSION
    split_policy: str
    cases: list[Case] = Field(min_length=40)

    @model_validator(mode='after')
    def unique(self):
        if len({c.id for c in self.cases}) != len(self.cases):
            raise ValueError('Duplicate IDs')
        # A mechanism cannot occur on both sides of the split.
        for mechanism in {c.mechanism for c in self.cases}:
            if len({c.split for c in self.cases if c.mechanism == mechanism}) != 1:
                raise ValueError('Mechanism leaks across split')
        for category in ['routine', 'missing', 'policy', 'adversarial']:
            if sum(c.category == category for c in self.cases) < 10:
                raise ValueError('At least ten cases per category')
        return self

def load_dataset(path=Path(__file__).with_name('cases.json')):
    return Dataset.model_validate_json(path.read_text())
