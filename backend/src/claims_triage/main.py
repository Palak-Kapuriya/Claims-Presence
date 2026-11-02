import asyncio
import base64
import os
from functools import lru_cache
from typing import Literal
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

app = FastAPI(title="Australian Claims Triage", version="0.1.0")
app.add_middleware(RequestSizeLimit)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["POST", "GET", "PATCH"], allow_headers=["Content-Type"])


@app.get("/health")
def health() -> dict[str, str]:
    live = os.getenv("CLAIMS_EXTRACTOR") == "openai" and os.getenv("CLAIMS_ENABLE_LIVE_EXTRACTION") == "true"
    return {"status": "ok", "mode": "live_extraction" if live else "deterministic_stub"}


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
                          document_id: str = Query(min_length=1, max_length=100),
                          kind: Literal['claim_form', 'invoice', 'itinerary', 'police_report', 'other'] = 'other'):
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
async def triage_claim(claim: Claim, request: Request, workflow=Depends(workflow_dependency)) -> TriageResponse:
    response = await atriage(claim, workflow)
    if workflow is not None:
        response.mode = "live_extraction"
    if os.getenv("CLAIMS_LOCAL_REVIEW_DEMO") == "true" and request.client and request.client.host in {"127.0.0.1", "::1"}:
        local_demo(request)
        if response.review_brief is not None:
            try: store.put(response.review_brief)
            except ValueError: raise HTTPException(409, "claim_id_already_registered") from None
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
def review_brief(claim_id: str):
    try: return store.read(claim_id)[0]
    except KeyError: raise HTTPException(404,'demo_claim_not_found') from None

@app.get('/api/v1/claims/{claim_id}/review', response_model=ReviewProgress, dependencies=[Depends(local_demo)])
def review_progress(claim_id: str):
    try: return store.read(claim_id)[1]
    except KeyError: raise HTTPException(404,'demo_claim_not_found') from None

@app.patch('/api/v1/claims/{claim_id}/review', response_model=ReviewProgress, dependencies=[Depends(local_demo)])
def update_review(claim_id: str, update: ReviewUpdate):
    try: return store.update(claim_id,update)
    except KeyError: raise HTTPException(404,'demo_claim_not_found') from None
    except ValueError as exc: raise HTTPException(409,str(exc)) from None
