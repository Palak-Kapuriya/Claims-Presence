import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import state
from .routers import batch, claims, human, intake

app = FastAPI(title="Claims Presence - Agentic FNOL Discovery Prototype")

_default_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
_extra_origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_default_origins + _extra_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(intake.router)
app.include_router(claims.router)
app.include_router(human.router)
app.include_router(batch.router)


@app.on_event("startup")
def startup():
    state.load_all_persisted()


@app.get("/api/health")
def health():
    return {"ok": True, "openai_key_present": bool(os.getenv("OPENAI_API_KEY"))}
