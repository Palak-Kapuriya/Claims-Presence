"""Versioned labels are kept separate from runtime Claim inputs."""
import hashlib
import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from claims_triage.schemas import Claim

VERSION = 'sprint11-v1'
IMPLEMENTATION = 'unified-1'

class Model(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Expectations(Model):
    exact: dict[str, str | bool | int] = Field(default_factory=dict)
    acceptable: dict[str, list[str]] = Field(default_factory=dict)
    required: dict[str, list[str]] = Field(default_factory=dict)
    forbidden: dict[str, list[str]] = Field(default_factory=dict)
    observations: list[str] = Field(default_factory=list)
    evidence_references: list[str] | None = None
    relevance_labels: dict[str, bool] | None = None
    authorization_status: int | None = None
    failure_behavior: str | None = None

    @model_validator(mode='after')
    def valid_labels(self):
        scalars={'decision','human_review_required','history_availability','policy_status','priority','review_status','status_code'}
        sets={'signals','signal_categories','missing_information','question_categories','citations','agent_failures'}
        if not set(self.exact) <= scalars or not set(self.acceptable) <= scalars:
            raise ValueError('Unknown scalar expectation')
        if not set(self.required) <= sets or not set(self.forbidden) <= sets:
            raise ValueError('Unknown set expectation')
        if any(not values for values in self.acceptable.values()):
            raise ValueError('Acceptable outcome sets cannot be empty')
        if any(set(v) & set(self.forbidden.get(k,[])) for k,v in self.required.items()):
            raise ValueError('Conflicting positive/negative constraints')
        return self

Fault = Literal['none','history_unavailable','history_malformed','mcp_timeout','mcp_malformed','missing_cache','retrieval_failure','empty_evidence','corrupt_citation','unsupported_conclusion','document_failure','policy_failure','history_failure','risk_failure','triage_failure']

class Case(Model):
    id: str = Field(pattern=r'^SYN-E11-[a-z0-9-]+$')
    dataset_version: Literal['sprint11-v1']
    category: str = Field(min_length=1)
    integration_level: Literal['full_integration','component_integration','unit']
    boundary: Literal['workflow','security','model_runtime','transport','citation_relevance','sqlite_contention']
    claim: Claim | None = None
    synthetic_history: dict | None = None
    fault: Fault = 'none'
    component_case: str | None = None
    expected: Expectations
    label_basis: str = Field(min_length=10)

    @model_validator(mode='after')
    def boundary_valid(self):
        if self.boundary == 'workflow' and self.claim is None:
            raise ValueError('Workflow requires a synthetic claim')
        if self.boundary in {'security','model_runtime','transport'} and not self.component_case:
            raise ValueError('Component requires explicit scenario')
        if self.integration_level=='full_integration' and (self.boundary!='workflow' or self.fault!='none' or self.synthetic_history is not None):
            raise ValueError('Full integration must use uninjected workflow dependencies')
        return self

class Dataset(Model):
    version: Literal['sprint11-v1']
    description: str
    cases: list[Case] = Field(min_length=60)

    @model_validator(mode='after')
    def unique(self):
        if len({c.id for c in self.cases}) != len(self.cases):
            raise ValueError('Duplicate case IDs')
        return self

def canonical_hash(value):
    if isinstance(value,BaseModel): value=value.model_dump(mode='json')
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def load_dataset(path=Path(__file__).with_name('cases.json')):
    return Dataset.model_validate_json(path.read_text())
