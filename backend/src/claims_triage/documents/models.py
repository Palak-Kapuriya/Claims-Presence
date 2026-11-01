from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

DocumentType = Literal['claim_form', 'invoice', 'itinerary', 'police_report', 'other']


class EvidenceModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class SourceSpan(EvidenceModel):
    document_id: str
    page: int = Field(ge=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    quote: str = Field(min_length=1, max_length=2000)

    @model_validator(mode='after')
    def ordered(self):
        if self.end <= self.start:
            raise ValueError('Source end must follow start')
        return self


class ParsedPage(EvidenceModel):
    page: int = Field(ge=1)
    text: str
    source_spans: list[SourceSpan] = Field(default_factory=list)


class ParsedDocument(EvidenceModel):
    document_id: str
    sha256: str
    pages: list[ParsedPage]


class DateFact(EvidenceModel):
    value: date
    evidence: list[SourceSpan] = Field(min_length=1, max_length=10)


class AmountFact(EvidenceModel):
    value: Decimal = Field(gt=0, le=100000000, max_digits=11, decimal_places=2)
    currency: Literal['AUD', 'NZD', 'USD', 'EUR', 'GBP', 'JPY']
    evidence: list[SourceSpan] = Field(min_length=1, max_length=10)


class ClaimedItem(EvidenceModel):
    description: str = Field(min_length=1, max_length=300)
    amount: AmountFact
    evidence: list[SourceSpan] = Field(min_length=1, max_length=10)


class TravelExtraction(EvidenceModel):
    document_id: str
    document_type: DocumentType
    type_evidence: list[SourceSpan] = Field(min_length=1, max_length=10)
    incident_dates: list[DateFact] = Field(max_length=20)
    amounts: list[AmountFact] = Field(max_length=50)
    claimed_items: list[ClaimedItem] = Field(max_length=50)


class DocumentEvidence(EvidenceModel):
    document_id: str
    declared_type: str
    parse_status: Literal['parsed', 'missing', 'unsupported', 'unreadable', 'scanned', 'limit_exceeded']
    extraction_status: Literal['completed', 'not_attempted', 'invalid', 'failed'] = 'not_attempted'
    sha256: str | None = None
    pages: list[ParsedPage] = Field(default_factory=list)
    facts: TravelExtraction | None = None
    flags: list[str] = Field(default_factory=list)
    authenticity: Literal['not_verified'] = 'not_verified'
