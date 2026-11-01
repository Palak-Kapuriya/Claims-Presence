from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from claims_triage.schemas import Claim, TriageResponse
from claims_triage.supervisor import atriage

app = FastAPI(title="Australian Claims Triage", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["POST"], allow_headers=["Content-Type"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "deterministic_stub"}


@app.post("/api/v1/claims/triage", response_model=TriageResponse)
async def triage_claim(claim: Claim) -> TriageResponse:
    return await atriage(claim)
