"""Controlled local deployment contract. No production identity fallback."""
import asyncio
from contextlib import asynccontextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from time import monotonic

from pydantic import BaseModel, ConfigDict, Field


class DeploymentSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid')
    profile: str = 'development'
    max_concurrency: int = Field(default=2, ge=1, le=4)
    request_timeout: float = Field(default=90, gt=0, le=240)
    probe_interval: float = Field(default=30, ge=10, le=120)
    budget_db: Path = Path('.cache/models/budget.sqlite3')


class ConfigurationError(ValueError):
    pass


def settings():
    try:
        result = DeploymentSettings(profile=os.getenv('CLAIMS_DEPLOYMENT_PROFILE', 'development'),
            max_concurrency=os.getenv('CLAIMS_MAX_CONCURRENCY', '2'),
            request_timeout=os.getenv('CLAIMS_REQUEST_TIMEOUT', '90'),
            budget_db=os.getenv('CLAIMS_BUDGET_DB', '.cache/models/budget.sqlite3'))
        if result.profile not in {'development', 'controlled-local', 'hosted-preview'}:
            raise ValueError()
        if result.profile != 'hosted-preview' and result.request_timeout > 120:
            raise ValueError()
        from rag.relevance import retrieval_settings
        retrieval_settings()
        from claims_triage.model_runtime.router import Catalog
        catalog = Catalog.model_validate_json(os.getenv('CLAIMS_MODEL_CATALOG', '{}'))
        if result.profile == 'hosted-preview':
            from claims_triage.hosted.config import config as hosted_config
            hosted_config()
            required = {'CLAIMS_DEMO_AUTH': 'false', 'CLAIMS_LOCAL_REVIEW_DEMO': 'false',
                'CLAIMS_EXTRACTOR': 'deterministic', 'CLAIMS_ENABLE_LIVE_EXTRACTION': 'false',
                'POLICY_ANALYSIS_MODE': 'deterministic', 'POLICY_ENABLE_LIVE_ANALYSIS': 'false'}
            if (any(os.getenv(k) != v for k,v in required.items()) or catalog.models
                    or catalog.routes or catalog.allowlist or os.getenv('CLAIMS_DEMO_JWT_SECRET')
                    or os.getenv('FIRESTORE_EMULATOR_HOST') or result.max_concurrency > 2):
                raise ValueError()
        if result.profile == 'controlled-local':
            from claims_triage.security import signing_secret
            signing_secret()
            required = {'CLAIMS_ENV': 'local', 'CLAIMS_DEMO_AUTH': 'true',
                'CLAIMS_EXTRACTOR': 'deterministic', 'CLAIMS_ENABLE_LIVE_EXTRACTION': 'false',
                'POLICY_ANALYSIS_MODE': 'deterministic', 'POLICY_ENABLE_LIVE_ANALYSIS': 'false'}
            if any(os.getenv(k) != v for k, v in required.items()):
                raise ValueError()
            if catalog.models or catalog.routes or catalog.allowlist:
                raise ValueError()
            if not result.budget_db.is_absolute() or result.budget_db.name in {'', ':memory:'}:
                raise ValueError()
            # Operational paths are fixed, not supplied by claim contents or a command env var.
            if Path.cwd() != Path(__file__).resolve().parents[3]:
                raise ValueError()
        return result
    except Exception:
        raise ConfigurationError('deployment_configuration_invalid') from None


def prepare_state(config):
    """Fail startup on inaccessible accounting; never replace an existing ledger."""
    from claims_triage.model_runtime.ledger import BudgetLedger
    try:
        BudgetLedger(config.budget_db).snapshot()
        with tempfile.TemporaryFile(dir=config.budget_db.parent) as handle:
            handle.write(b'write-probe')
        with tempfile.TemporaryFile() as handle:
            handle.write(b'temporary-probe')
    except Exception:
        raise ConfigurationError('deployment_state_unavailable') from None


def artifact_status():
    """Presence + pinned model hashes once per startup; no neural initialization."""
    from rag.selection import load_catalog, resolve_policy
    from rag.service import index_directory
    from rag.core import load_index, digest
    from rag.retrieval import valid_vectors
    root = Path('.cache/rag')
    spec = json.loads(Path('rag/model.json').read_text())
    try:
        model = all((root/'model'/Path(name).name).is_file() and
            hashlib.sha256((root/'model'/Path(name).name).read_bytes()).hexdigest() == item['sha256']
            for name, item in spec['files'].items())
    except OSError:
        model = False
    corpus = True
    for insurer in load_catalog().insurers:
        for product in insurer.products:
            for edition in product.editions:
                selection = resolve_policy(insurer.insurer_id, product.product_id, edition.plan_ids[0], edition.edition)
                directory = index_directory(selection.policy)
                try:
                    index = load_index(directory/'index.json', selection.policy)
                    saved = json.loads((directory/'embeddings.json').read_text())
                    expected = digest({'index': index.model_dump(mode='json'), 'embedder': digest(spec)})
                    if saved['key'] != expected or saved['sha256'] != digest(saved['vectors']):
                        raise ValueError()
                    valid_vectors(saved['vectors'], len(index.chunks))
                except Exception:
                    corpus = False
    return {'model_artifacts': model, 'corpus_artifacts': corpus}


class Readiness:
    def __init__(self, config):
        self.config = config
        self.checks = {'startup': False}
        self.checked_at = 0.0
        self.stopping = False

    async def refresh(self):
        from claims_triage.mcp_tools.client import local_gateway
        checks = {k: v for k, v in self.checks.items() if k.endswith('_artifacts')}
        try:
            if self.config.profile == 'hosted-preview':
                from claims_triage.hosted.storage import repository
                await asyncio.to_thread(repository().read)
            else:
                # Read-only short connection: probes cannot initialize or repair accounting.
                from claims_triage.model_runtime.ledger import accounting_snapshot, CEILING
                with sqlite3.connect(self.config.budget_db.resolve().as_uri()+'?mode=ro', uri=True, timeout=.2) as db:
                    accounting_snapshot(db, CEILING)
                with tempfile.TemporaryFile(dir=self.config.budget_db.parent) as handle:
                    handle.write(b'write-probe')
            checks['budget'] = True
        except Exception:
            checks['budget'] = False
        try:
            async with asyncio.timeout(6):
                async with local_gateway():
                    checks['mcp'] = True
        except Exception:
            checks['mcp'] = False
        self.checks = checks
        self.checked_at = monotonic()

    def public(self):
        ready = not self.stopping and bool(self.checked_at) and monotonic()-self.checked_at < 2*self.config.probe_interval and all(self.checks.values())
        return {'status': 'ready' if ready else 'unavailable'}


@asynccontextmanager
async def lifespan(app):
    config = settings()
    app.state.deployment = config
    app.state.readiness = readiness = Readiness(config)
    if config.profile in {'controlled-local', 'hosted-preview'}:
        if config.profile == 'controlled-local':
            prepare_state(config)
        else:
            from claims_triage.hosted.storage import repository
            try:
                await asyncio.to_thread(repository().read)
            except Exception:
                raise ConfigurationError('hosted_durable_state_or_migration_unavailable') from None
        readiness.checks = await asyncio.to_thread(artifact_status)
        await readiness.refresh()
    async def periodic():
        while True:
            await asyncio.sleep(config.probe_interval)
            await readiness.refresh()
    task = asyncio.create_task(periodic()) if config.profile in {'controlled-local', 'hosted-preview'} else None
    try:
        yield
    finally:
        readiness.stopping = True
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
