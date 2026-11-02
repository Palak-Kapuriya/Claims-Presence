"""Strict contracts shared across the untrusted MCP transport boundary."""
import re
from datetime import date
from typing import Literal
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from claims_triage.policy.models import PolicyEvidence
from rag.selection import PolicySelection


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Safety(Contract):
    decision: Literal['not_made'] = 'not_made'
    human_review_required: Literal[True] = True


class PolicyInput(Contract):
    insurer_id: str = Field(min_length=1, max_length=100)
    product_id: str = Field(min_length=1, max_length=100)
    plan_id: str = Field(min_length=1, max_length=100)
    edition: str = Field(min_length=1, max_length=150)
    query: str = Field(min_length=1, max_length=400)
    top_k: int = Field(default=3, ge=1, le=10)
    candidate_k: int = Field(default=30, ge=1, le=30)

    @model_validator(mode='after')
    def bounds(self):
        if self.top_k > self.candidate_k or any(not getattr(self,k).strip() for k in ['insurer_id','product_id','plan_id','edition','query']):
            raise ValueError('Explicit selection and bounded retrieval required')
        return self


class PolicyOutput(Safety):
    selection: PolicySelection
    evidence: list[PolicyEvidence] = Field(max_length=10)
    retrieval_mode: Literal['hybrid'] = 'hybrid'
    warnings: list[str] = Field(max_length=10)
    limitations: list[str] = Field(max_length=10)


class HistoryInput(Contract):
    synthetic_customer_id: str = Field(pattern=r'^SYN-CUST-[0-9]{3}$')
    claim_id: str | None = Field(default=None, pattern=r'^SYN-HIST-[0-9]{3}$')
    limit: int = Field(default=5, ge=1, le=10)


class HistoryRecord(Contract):
    synthetic_customer_id: str = Field(pattern=r'^SYN-CUST-[0-9]{3}$')
    claim_id: str = Field(pattern=r'^SYN-HIST-[0-9]{3}$')
    incident_type: Literal['baggage_delay','trip_cancellation','medical_expenses']
    incident_date: str = Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    claimed_amount: str = Field(pattern=r'^\d+\.\d{2}$')
    currency: Literal['AUD','NZD','USD','EUR','GBP','JPY']
    status: Literal['closed','under_human_review']
    summary: str = Field(max_length=200)

    @field_validator('incident_date')
    @classmethod
    def valid_date(cls,v):
        date.fromisoformat(v)
        return v


class HistoryOutput(Safety):
    synthetic_customer_id: str = Field(pattern=r'^SYN-CUST-[0-9]{3}$')
    source_type: Literal['synthetic_fixture'] = 'synthetic_fixture'
    outcome: Literal['found','not_found']
    customer_found: bool | None = None
    total_matching_records: int | None = Field(default=None, ge=0)
    records: list[HistoryRecord] = Field(max_length=10)
    limitations: list[str] = Field(max_length=10)


class ExcessInput(Contract):
    # Decimal strings avoid binary-float coercion and scientific notation.
    claimed_amount: str = Field(max_length=16)
    excess_amount: str = Field(max_length=16)
    currency: Literal['AUD','NZD','USD','EUR','GBP']
    context: str | None = Field(default=None, max_length=300)

    @field_validator('claimed_amount','excess_amount')
    @classmethod
    def amount(cls,v):
        if not re.fullmatch(r'(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,2})?',v):
            raise ValueError('Nonnegative plain decimal with at most two fractional digits required')
        return v


class ExcessOutput(Safety):
    claimed_amount: str = Field(pattern=r'^\d+\.\d{2}$')
    excess_amount: str = Field(pattern=r'^\d+\.\d{2}$')
    currency: Literal['AUD','NZD','USD','EUR','GBP']
    arithmetic_remainder: str = Field(pattern=r'^\d+\.\d{2}$')
    formula: Literal['max(claimed_amount - excess_amount, 0)'] = 'max(claimed_amount - excess_amount, 0)'
    arithmetic_only: Literal[True] = True
    limitations: list[str] = Field(max_length=10)


CONTRACTS = {
    'policy_lookup': (PolicyInput, PolicyOutput),
    'claim_history_lookup': (HistoryInput, HistoryOutput),
    'excess_calculator': (ExcessInput, ExcessOutput),
}
