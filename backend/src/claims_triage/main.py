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
                   allow_methods=["POST"], allow_headers=["Content-Type"])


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
async def triage_claim(claim: Claim, workflow=Depends(workflow_dependency)) -> TriageResponse:
    response = await atriage(claim, workflow)
    if workflow is not None:
        response.mode = "live_extraction"
    return response
