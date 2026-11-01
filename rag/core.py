"""Canonical policy pages, deterministic section chunks and citation integrity."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FORMAT = 'pds-index-v1'
CHUNKER = 'verified-headings-v1'
EXTRACTOR = 'pypdf-6.21.4-plain-v1'
REGISTRY = Path(__file__).with_name('registry.json')


class RagError(ValueError):
    pass


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Policy(Contract):
    pds_id: str
    edition: str
    title: str
    insurer: str
    issuer: str
    source_url: str
    discovery_url: str
    link_evidence_url: str
    prepared_date: str
    effective_date: str | None
    document_code: str
    retrieved_date_australia_sydney: str
    sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    canonical_text_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    page_count: int = Field(ge=1, le=100)
    plans: list[str]
    redistribution_permission: str


class Chunk(Contract):
    chunk_id: str
    page: int = Field(ge=1)
    section: str | None
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str


class Index(Contract):
    format: Literal['pds-index-v1'] = FORMAT
    extractor: str = EXTRACTOR
    chunker: str = CHUNKER
    policy: Policy
    chunk_size: int
    overlap: int
    pages: list[str]
    chunks: list[Chunk]


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def registry_policy(pds_id: str, edition: str, path: Path = REGISTRY) -> Policy:
    raw = json.loads(path.read_text())
    if raw.get('schema_version') != 1:
        raise RagError('Unsupported registry format')
    policies = [Policy.model_validate(p) for p in raw['policies']]
    ids = [(p.pds_id, p.edition) for p in policies]
    if len(ids) != len(set(ids)):
        raise RagError('Duplicate PDS edition in registry')
    matches = [p for p in policies if (p.pds_id, p.edition) == (pds_id, edition)]
    if not matches:
        raise RagError('Unknown PDS identifier or edition')
    return matches[0]


KNOWN_HEADINGS = {
    'About this Product Disclosure Statement', 'Plans & Cover Types', 'Excesses',
    'Base excess', 'Medical excess', 'Pre-existing medical conditions',
    'General Exclusions', 'Our Definitions', 'Claims', 'Policy Benefits',
    'Comprehensive Plan', 'Basic Plan', 'Domestic Plan', 'Multi-Trip Plan', 'Non-Medical Plan',
}


def heading(line: str) -> str | None:
    stripped = line.strip()
    if stripped.casefold() in {x.casefold() for x in KNOWN_HEADINGS}:
        return stripped
    if re.fullmatch(r'\d+\.\d+\.\d+ (What we cover|What we do not cover|Emergency arrangements)', stripped):
        return stripped
    benefits = {
        '1.1 Overseas Emergency Assistance', '1.2 Overseas Medical & Hospital Expenses',
        '1.3 Funeral Expenses', '1.4 Accidental Death', '1.5 Permanent Disability',
        '1.6 Hospital Cash Allowance', '2.1 Cancellation', '3.1 Additional Expenses',
        '3.2 Travel Delay Expenses', '3.3 Alternative Transport Expenses',
        '4.1 Luggage, Personal Effects & Valuables', '4.2 Luggage & Personal Effects Delay Expenses',
        '4.4 Theft of Cash', '5.1 Rental Vehicle Excess', '6.1 Personal Liability',
        '7.1 Medical Cover While Cruising', '7.2 Evacuation Cover - Ship to Shore',
        '7.3 Cabin Confinement', '7.4 Pre-paid Shore Excursion Cancellation',
        '7.5 Formal Wear- Cruise', '7.6 Formal Wear Delay Expenses', '7.7 Marine Rescue Diversion',
        '7.8 Overseas Emergency Snow Sport Assistance', '7.9 Own Snow Sport Equipment',
        '7.10 Snow Sport Equipment Hire', '7.11 Snow Sport Pack', '7.12 Piste Closure',
        '7.13 Bad Weather & Avalanches',
    }
    if stripped in benefits:
        return stripped
    return None



def chubb_heading(line: str) -> str | None:
    text = line.strip()
    known = {
        'General Terms and Conditions', 'Eligibility Criteria', 'Choice of Plans and Coverage Options',
        'Excess', 'Pre-Existing Medical Conditions', 'Definitions', 'Coverage Summary',
        'Schedule of Benefits', 'General Exclusions Applicable to All Sections',
        'How do I make a claim?', 'What will I need to submit a claim online?',
        'What should I do before I submit a claim?', 'What We Cover',
    }
    if text in known:
        return text
    if '..' not in text and (re.fullmatch(r'Section [A-M] - [A-Z][^\n]{5,120}', text) or
       text.startswith(('Terms and Conditions applicable to ', 'Exclusions applicable to ',
                        'Excess applicable to ', 'Depreciation applicable to '))):
        return text
    return None


def nib_heading(line: str) -> str | None:
    text = line.strip()
    headings = {
        'About this document', 'Important information', 'Plans', 'Comprehensive Plan',
        'Essentials Plan', 'Annual Multi Trip Plan', 'Australian Travel Plan',
        'Cancellation and Additional Expenses Plan', 'Definitions', 'Existing medical conditions',
        'Cancellation and additional expenses', 'Medical expenses', 'Overseas medical expenses',
        'Medical evacuation and repatriation', 'Extra travel cover', 'Travel delay',
        'Rental vehicle expenses', 'Luggage', 'Luggage and personal effects',
        'Personal accident', 'Personal liability', 'Coronavirus travel costs',
        'General exclusions', 'Claims', 'Financial Services Guide', 'About the Insurer',
        'What is covered?', 'What is not covered?', 'What is the most we will pay?',
    }
    return text if text in headings else None


def covermore_heading(line: str) -> str | None:
    text = line.strip()
    exact = {
        'International Plans', 'Domestic Plans', 'Inbound Plan',
        'Claims', 'How to make a claim', 'Words with special meaning',
        'Policy conditions', 'The benefits', 'General exclusions',
        'Existing Medical Conditions', 'Choose Your excess', 'Overseas Medical Expenses',
        'General Information', 'Financial Services Guide',
        'We will not pay for:', 'We will not pay for claims caused by:',
    }
    sections = {
        'SECTION 1: Overseas Medical and', 'SECTION 1: Overseas Medical and Dental Expenses',
        'SECTION 2: Additional Expenses', 'SECTION 3: Travel Services Provider',
        'SECTION 4: Amendment or', 'SECTION 4: Amendment or Cancellation Costs',
        'SECTION 5: Luggage and Travel', 'SECTION 6: Delayed Luggage',
        'SECTION 7: Money', 'SECTION 8: Driving Holidays', 'SECTION 9: Travel Delay',
        'SECTION 10: Resumption of Journey', 'SECTION 11: Missed Connections',
        'SECTION 12: Special Events', 'SECTION 13: Hospital Incidentals',
        'SECTION 14: Hijacking', 'SECTION 15: Loss of Income', 'SECTION 16: Disability',
        'SECTION 17: Accidental Death', 'SECTION 18: Personal Liability',
        'SECTION 19: Medical and Dental', 'SECTION 19: Medical and Dental Expenses in Australia',
        'SECTION 20: Business Pack', 'SECTION 21: Cruise Cover',
        'SECTION 22: Adventure Activities', 'SECTION 23: COVID-19 Benefits',
    }
    if text in exact or text in sections:
        return text
    return None

def chunk_pages(policy: Policy, pages: list[str], size: int = 900, overlap: int = 150) -> list[Chunk]:
    if not 100 <= size <= 3000 or not 0 <= overlap < size:
        raise RagError('Require chunk size 100..3000 and overlap 0..size-1')
    chunks = []
    section = None
    benefits_active = policy.pds_id != 'allianz-au-travel'
    for page_number, text in enumerate(pages, 1):
        boundaries = [(0, section)]
        offset = 0
        for line in text.splitlines(keepends=True):
            if policy.pds_id == 'covermore-au-travel':
                found = covermore_heading(line)
            elif policy.pds_id.startswith('nib-au-'):
                found = nib_heading(line) if page_number >= 4 else None
            elif policy.pds_id == 'chubb-au-single-trip':
                found = chubb_heading(line) if page_number >= 5 else None
            else:
                found = heading(line)
            if found == 'Policy Benefits':
                benefits_active = True
            if found and found[0].isdigit() and not benefits_active:
                found = None
            if found is not None:
                if offset == 0:
                    boundaries[0] = (0, found)
                else:
                    boundaries.append((offset, found))
                section = found
            offset += len(line)
        for i, (begin, label) in enumerate(boundaries):
            stop = boundaries[i + 1][0] if i + 1 < len(boundaries) else len(text)
            start = begin
            while start < stop:
                end = min(start + size, stop)
                # Prefer a word boundary, without discarding or normalizing source characters.
                if end < stop:
                    boundary = text.rfind(' ', start + size // 2, end)
                    if boundary > start:
                        end = boundary
                passage = text[start:end]
                if passage.strip():
                    identity = [policy.pds_id, policy.edition, policy.sha256,
                                EXTRACTOR, CHUNKER, label, size, overlap, page_number, start, end, passage]
                    chunks.append(Chunk(chunk_id=digest(identity), page=page_number,
                                        section=label, start=start, end=end, text=passage))
                if end == stop:
                    break
                start = max(start + 1, end - overlap)
    return chunks


def make_index(policy: Policy, pages: list[str], size=900, overlap=150) -> Index:
    if digest(pages) != policy.canonical_text_sha256:
        raise RagError('Canonical text hash does not match registered extraction')
    if len(pages) != policy.page_count or any(not p.strip() for p in pages):
        raise RagError('Incomplete or unreadable pages; partial ingestion prohibited')
    if sum(map(len, pages)) > 2000000:
        raise RagError('Policy text limit exceeded')
    return Index(policy=policy, pages=pages, chunk_size=size, overlap=overlap,
                 chunks=chunk_pages(policy, pages, size, overlap))


def validate_index(index: Index, expected: Policy | None = None):
    if expected is not None and index.policy != expected:
        raise RagError('Index metadata does not match registered edition')
    if index.extractor != EXTRACTOR or index.chunker != CHUNKER:
        raise RagError('Unsupported extractor version')
    rebuilt = make_index(index.policy, index.pages, index.chunk_size, index.overlap)
    if rebuilt.chunks != index.chunks:
        raise RagError('Corrupt chunk IDs, sections, offsets or passages')


def verify_quote(index: Index, chunk: Chunk):
    if not 1 <= chunk.page <= len(index.pages) or not 0 <= chunk.start < chunk.end <= len(index.pages[chunk.page - 1]):
        raise RagError('Invalid citation offsets')
    if index.pages[chunk.page - 1][chunk.start:chunk.end] != chunk.text:
        raise RagError('Citation quote does not match canonical source')
    matches = [c for c in index.chunks if c.chunk_id == chunk.chunk_id]
    if len(matches) != 1 or matches[0] != chunk:
        raise RagError('Citation not in selected versioned index')


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.write-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def save_index(path: Path, index: Index):
    validate_index(index)
    if path.exists():
        previous = load_index(path, index.policy)
        if previous != index:
            raise RagError('Refusing to overwrite a different existing index')
        return
    data = index.model_dump(mode='json')
    atomic_json(path, {'sha256': digest(data), 'index': data})


def load_index(path: Path, expected: Policy) -> Index:
    try:
        envelope = json.loads(path.read_text())
        if envelope['sha256'] != digest(envelope['index']):
            raise RagError('Index integrity checksum mismatch')
        index = Index.model_validate(envelope['index'])
        validate_index(index, expected)
        return index
    except (OSError, KeyError, ValueError) as exc:
        raise RagError(f'Invalid or missing policy index: {type(exc).__name__}') from exc
