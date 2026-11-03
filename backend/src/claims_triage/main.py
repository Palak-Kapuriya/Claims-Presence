import asyncio
from claims_triage.model_runtime.telemetry import span, telemetry
import base64
import os
from functools import lru_cache
from typing import Literal, Annotated
from uuid import uuid4
from claims_triage.security import authenticate, authorize, claim_permission, capability, audit, Identity, IDENTITIES, CLAIM_TEAMS, registry_lock
from dataclasses import replace
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from claims_triage.schemas import Claim, TriageResponse
from claims_triage.supervisor import AgentName, ExecutionPolicy, atriage, build_graph
from claims_triage.schemas import Document
from claims_triage.agents.specialists import document_agent
from claims_triage.documents.extraction import configured_extractor
from claims_triage.documents.http import RequestSizeLimit
from claims_triage.documents.models import ParsedDocument
from claims_triage.documents.parsing import MAX_FILE_BYTES, ParseIssue, parse_bytes

from claims_triage.deployment import lifespan
from claims_triage.admission import AdmissionLimit

app = FastAPI(title="Australian Claims Triage", version="0.1.0", lifespan=lifespan)
# Validation responses must not echo narratives, document bytes, tokens or values.
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(RequestValidationError)
async def safe_validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({'detail': 'request_validation_failed'}, status_code=422)

app.add_middleware(RequestSizeLimit)
app.add_middleware(AdmissionLimit)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["POST", "GET", "PATCH"], allow_headers=["Content-Type", "Authorization"])


@app.middleware('http')
async def security_audit(request: Request, call_next):
    request.state.correlation_id = str(uuid4())
    protected = request.url.path.startswith('/api/v1/')
    try:
        with span('request', trace_id=request.state.correlation_id) as request_span:
            response = await call_next(request)
            request_span['status']='ok' if response.status_code<400 else 'failed'
    except Exception:
        if protected: audit.append(request, 500)
        raise
    if protected: audit.append(request, response.status_code)
    response.headers['X-Request-ID'] = request.state.correlation_id
    return response


@app.get("/health")
def health() -> dict[str, str]:
    live = os.getenv("CLAIMS_EXTRACTOR") == "openai" and os.getenv("CLAIMS_ENABLE_LIVE_EXTRACTION") == "true"
    return {"status": "ok", "mode": "live_extraction" if live else "deterministic_stub"}


@app.get('/api/v1/policies/catalog')
def policy_catalog(identity: Identity = Depends(authenticate)):
    """Read-only registered public metadata, not inferred contract applicability.

    No corpus reads, model initialization, paths, credentials or user evidence are
    exposed. Authentication and the demo's actual-peer checks remain mandatory.
    """
    from rag.selection import load_catalog
    return load_catalog().model_dump(mode='json')


@lru_cache(maxsize=1)
def live_workflow():
    extractor = configured_extractor()
    async def extract_documents(claim, upstream):
        return await asyncio.to_thread(document_agent, claim, extractor)
    # Paid operations are never automatically retried by the graph or SDK.
    return build_graph({AgentName.DOCUMENT: extract_documents}, ExecutionPolicy(60, 1))


def workflow_dependency():
    if os.getenv('CLAIMS_EXTRACTOR', 'deterministic') == 'deterministic':
        return None
    if os.getenv('CLAIMS_EXTRACTOR') != 'openai' or os.getenv('CLAIMS_ENABLE_LIVE_EXTRACTION') != 'true':
        raise HTTPException(503, 'live_extraction_not_enabled')
    return live_workflow()


@app.post('/api/v1/documents')
async def upload_document(request: Request,
                          document_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), Query()],
                          kind: Literal['claim_form', 'invoice', 'itinerary', 'police_report', 'other'] = 'other',
                          identity: Identity = Depends(claim_permission('document:parse'))):
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > MAX_FILE_BYTES:
            raise HTTPException(413, 'document_size_limit')
    media_type = request.headers.get('content-type', '').split(';')[0].strip().lower()
    try:
        parsed: ParsedDocument = await asyncio.to_thread(parse_bytes, document_id, media_type, bytes(content))
    except ParseIssue as issue:
        raise HTTPException(415 if issue.status == 'unsupported' else 422,
                            {'status': issue.status, 'code': issue.code}) from None
    return {
        'document': Document(document_id=document_id, kind=kind, description='Synthetic uploaded document',
                             media_type=media_type, content_base64=base64.b64encode(content).decode()),
        'parsed': parsed,
    }


@app.post("/api/v1/claims/triage", response_model=TriageResponse)
async def triage_claim(claim: Claim, request: Request, identity: Identity = Depends(authenticate), workflow=Depends(workflow_dependency)) -> TriageResponse:
    authorize(request, identity, 'claim:triage', claim.claim_id)
    from contextlib import nullcontext
    review_enabled = os.getenv("CLAIMS_LOCAL_REVIEW_DEMO") == "true" and request.client and request.client.host in {"127.0.0.1", "::1"}
    if review_enabled:
        local_demo(request)
    # Enter the reservation before running the graph, without holding the store lock.
    reservation = store.intake(claim.claim_id) if review_enabled else nullcontext()
    try:
        with reservation:
            response = await atriage(claim, workflow)
            if workflow is not None:
                response.mode = "live_extraction"
            if review_enabled and response.review_brief is not None:
                store.put(response.review_brief)
    except ValueError as exc:
        if str(exc) == 'claim_id_already_registered':
            raise HTTPException(409, "claim_id_already_registered") from None
        raise
    return response

# Every demo read/write requires an actual loopback peer; forwarding headers are ignored.
def local_demo(request: Request):
    if os.getenv('CLAIMS_LOCAL_REVIEW_DEMO') != 'true':
        raise HTTPException(404, 'local_review_demo_disabled')
    if request.client is None or request.client.host not in {'127.0.0.1','::1'}:
        raise HTTPException(403, 'loopback_peer_required')
    if request.headers.get('origin') not in {None,'http://localhost:5173','http://127.0.0.1:5173'}:
        raise HTTPException(403, 'local_origin_required')
    if request.headers.get('sec-fetch-site') == 'cross-site':
        raise HTTPException(403, 'cross_site_demo_request_denied')

from claims_triage.review_workflow import store, ReviewUpdate, ReviewProgress
from claims_triage.agents.review import HumanReviewBrief

@app.get('/api/v1/claims/{claim_id}/review-brief', response_model=HumanReviewBrief, dependencies=[Depends(local_demo)])
def review_brief(claim_id: str, identity: Identity = Depends(claim_permission('brief:read'))):
    try: return store.read(claim_id)[0]
    except KeyError: raise HTTPException(404,'demo_claim_not_found') from None

@app.get('/api/v1/claims/{claim_id}/review', response_model=ReviewProgress, dependencies=[Depends(local_demo)])
def review_progress(claim_id: str, identity: Identity = Depends(claim_permission('review:read'))):
    try: return store.read(claim_id)[1]
    except KeyError: raise HTTPException(404,'demo_claim_not_found') from None

@app.patch('/api/v1/claims/{claim_id}/review', response_model=ReviewProgress, dependencies=[Depends(local_demo)])
def update_review(claim_id: str, update: ReviewUpdate, request: Request, identity: Identity = Depends(claim_permission('review:update'))):
    try:
        old, progress = store.update_with_previous(claim_id, update, actor=identity.subject)
        request.state.transition = {'from': old, 'to': progress.status}
        return progress
    except KeyError: raise HTTPException(404,'demo_claim_not_found') from None
    except ValueError as exc: raise HTTPException(409,str(exc)) from None


@app.get('/api/v1/session')
def session(identity: Identity = Depends(authenticate)):
    return {'subject': identity.subject, 'role': identity.role, 'team': identity.team,
            'permitted_claims': sorted(c for c in CLAIM_TEAMS if permitted(identity, 'brief:read', c))}

from claims_triage.security import permitted

class AssignmentUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    subject: str = Field(max_length=100)
    claim_id: str = Field(max_length=100)
    assigned: bool

@app.patch('/api/v1/demo/assignments')
def assignment_update(update: AssignmentUpdate, identity: Identity = Depends(capability('assignments:manage'))):
    with registry_lock:
        target = IDENTITIES.get(update.subject)
        if target is None or target.role != 'reviewer' or CLAIM_TEAMS.get(update.claim_id) != target.team:
            raise HTTPException(403, 'restricted_demo_assignment')
        assignments = set(target.assignments)
        if update.assigned: assignments.add(update.claim_id)
        else: assignments.discard(update.claim_id)
        IDENTITIES[target.subject] = replace(target, assignments=frozenset(assignments))
    return {'subject': target.subject, 'assignments': sorted(assignments)}

class IdentityUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    subject: str = Field(max_length=100)
    active: bool

@app.patch('/api/v1/demo/identities')
def identity_update(update: IdentityUpdate, identity: Identity = Depends(capability('identities:manage'))):
    with registry_lock:
        target = IDENTITIES.get(update.subject)
        if target is None or target.role == 'administrator':
            raise HTTPException(403, 'restricted_demo_identity')
        IDENTITIES[target.subject] = replace(target, active=update.active)
    return {'subject': target.subject, 'active': update.active}

@app.get('/api/v1/demo/audit')
def audit_metadata(identity: Identity = Depends(capability('audit:read'))):
    return {'storage': 'bounded_in_memory_not_tamper_proof', 'events': audit.read()}


@app.get('/api/v1/demo/observability')
def observability(identity: Identity = Depends(capability('audit:read'))):
    # Existing admin capability includes local-mode and actual-loopback authentication.
    from claims_triage.model_runtime.ledger import BudgetLedger
    try:
        budget=BudgetLedger(os.getenv('CLAIMS_BUDGET_DB','.cache/models/budget.sqlite3')).snapshot()
    except Exception:
        raise HTTPException(503,'budget_observability_unavailable') from None
    return {'metrics':telemetry.snapshot(), 'budget':budget, 'timeline':telemetry.read(),
            'limitations':'Bounded local demo; traces are not durable production observability. Configured costs are not provider invoices.'}


@app.get('/health/live')
def liveness():
    return {'status': 'alive'}


@app.get('/health/ready')
def readiness(request: Request):
    state = getattr(request.app.state, 'readiness', None)
    result = state.public() if state else {'status': 'unavailable'}
    from fastapi.responses import JSONResponse
    return JSONResponse(result, status_code=200 if result['status'] == 'ready' else 503)


@app.get('/api/v1/demo/diagnostics')
def diagnostics(request: Request, identity: Identity = Depends(capability('audit:read'))):
    state = getattr(request.app.state, 'readiness', None)
    return {'status': state.public()['status'] if state else 'unavailable',
            'checks': state.checks if state else {},
            'limitations': 'Local demo only; artifact presence is not retrieval certification.'}
