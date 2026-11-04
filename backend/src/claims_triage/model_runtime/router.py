"""One optional paid boundary. No retries after dispatch; deterministic fallbacks are caller-owned."""
import hashlib
import json
import os
from contextvars import ContextVar
from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from threading import RLock
from time import monotonic
from uuid import uuid4
from pydantic import BaseModel, ConfigDict, Field, model_validator
from claims_triage.model_runtime.ledger import BudgetLedger, BudgetError
from claims_triage.model_runtime.telemetry import span

class Task(StrEnum):
    DOCUMENT = 'document_extraction'
    POLICY = 'policy_analysis'

class ModelConfig(BaseModel):
    model_config=ConfigDict(extra='forbid', frozen=True)
    provider: str = 'openai'
    model_id: str = Field(min_length=1, max_length=100, pattern=r'^[A-Za-z0-9._:-]+$')
    tasks: frozenset[Task]
    context_tokens: int = Field(gt=0, le=1000000, strict=True)
    output_tokens: int = Field(gt=0, le=100000, strict=True)
    input_price_per_million: Decimal | None = None
    output_price_per_million: Decimal | None = None
    pricing_version: str = Field(min_length=1, max_length=100)
    enabled: bool = False
    capability: str = 'responses_parse'
    fallback_model: str | None = None
    max_request_usd: Decimal = Field(gt=0, le=15)
    timeout_seconds: float = Field(gt=0, le=30)

    @model_validator(mode='after')
    def valid(self):
        if self.provider!='openai' or self.capability!='responses_parse' or not self.tasks:
            raise ValueError('Unsupported provider/capability/tasks')
        if self.output_tokens >= self.context_tokens: raise ValueError('Invalid context limits')
        for price in (self.input_price_per_million,self.output_price_per_million):
            if price is not None and (not price.is_finite() or price <= 0): raise ValueError('Explicit positive pricing required')
        if self.enabled and (self.input_price_per_million is None or self.output_price_per_million is None):
            raise ValueError('Enabled models require known pricing')
        if not self.max_request_usd.is_finite(): raise ValueError('Invalid maximum cost')
        return self

    @property
    def trace_name(self):
        return 'model_'+hashlib.sha256(self.model_id.encode()).hexdigest()[:16]

class Catalog(BaseModel):
    model_config=ConfigDict(extra='forbid', frozen=True)
    models: tuple[ModelConfig,...] = ()
    allowlist: frozenset[str] = frozenset()
    routes: dict[Task,str] = Field(default_factory=dict)

    @model_validator(mode='after')
    def unique(self):
        if len({m.model_id for m in self.models}) != len(self.models): raise ValueError('Duplicate model')
        return self

class RouteError(ValueError):
    def __init__(self, category):
        self.category=category
        super().__init__(category)

class OpenAIProvider:
    def __init__(self, client=None): self.client=client
    def dispatch(self, model, messages, schema, output_tokens, timeout):
        client=self.client
        if client is None:
            from openai import OpenAI
            client=OpenAI(timeout=timeout,max_retries=0)
        return client.responses.parse(model=model.model_id, max_output_tokens=output_tokens,
                                      input=messages, text_format=schema, timeout=timeout)

class ModelRouter:
    def __init__(self, catalog, ledger, provider=None, *, clock=monotonic):
        self.catalog=catalog
        self.ledger=ledger
        self.provider=provider or OpenAIProvider()
        self.clock=clock
        self.failures={}
        self.lock=RLock()
        self._usage=ContextVar("router_usage", default={})

    @property
    def last_usage(self): return self._usage.get()

    @last_usage.setter
    def last_usage(self, value): self._usage.set(value)

    def _gate(self, task):
        if os.getenv('CLAIMS_DEPLOYMENT_PROFILE') == 'hosted-preview':
            raise RouteError('disabled')
        if task == Task.DOCUMENT:
            ready=os.getenv('CLAIMS_EXTRACTOR')=='openai' and os.getenv('CLAIMS_ENABLE_LIVE_EXTRACTION')=='true'
        else:
            ready=os.getenv('POLICY_ANALYSIS_MODE')=='llm' and os.getenv('POLICY_ENABLE_LIVE_ANALYSIS')=='true'
        if not ready: raise RouteError('disabled')
        if not os.getenv('OPENAI_API_KEY'): raise RouteError('missing_key')

    def _model(self, task, input_bound, output_tokens, deadline):
        model_id=self.catalog.routes.get(task)
        by_id={m.model_id:m for m in self.catalog.models}
        # Explicit primary; optional alternative is considered only before any dispatch.
        for _ in range(2):
            if model_id not in self.catalog.allowlist: raise RouteError('allowlist')
            model=by_id.get(model_id)
            if model is None: raise RouteError('configuration')
            if not model.enabled:
                if model.fallback_model:
                    model_id=model.fallback_model
                    continue
                raise RouteError('disabled')
            if task not in model.tasks: raise RouteError('task_mismatch')
            if model.input_price_per_million is None or model.output_price_per_million is None: raise RouteError('configuration')
            if type(output_tokens) is not int or not 0 < output_tokens <= model.output_tokens: raise RouteError('token_limit')
            if input_bound+output_tokens > model.context_tokens: raise RouteError('context_limit')
            if deadline is not None and deadline <= self.clock(): raise RouteError('deadline')
            with self.lock:
                if self.failures.get(model.model_id,0)>self.clock(): raise RouteError('circuit_open')
            return model
        raise RouteError('configuration')

    def call(self, task, messages, schema, *, output_tokens, deadline=None):
        self.last_usage={}
        with span('router') as routing:
            try:
                try: task=Task(task)
                except ValueError: raise RouteError('unsupported_task')
                routing['task']=task.value
                self._gate(task)
                # Conservative UTF-8 byte bound plus schema and envelope allowance, not chars/4.
                input_bound=len(json.dumps(messages,ensure_ascii=False).encode())+len(json.dumps(schema.model_json_schema()).encode())+4096
                model=self._model(task,input_bound,output_tokens,deadline)
                routing['model']=model.trace_name
                maximum=(Decimal(input_bound)*model.input_price_per_million+Decimal(output_tokens)*model.output_price_per_million)/Decimal(1000000)
                if maximum > model.max_request_usd: raise RouteError('budget_exhausted')
                if self.ledger.frozen(): raise RouteError('usage_overrun')
                with span('budget',task=task.value,model=model.trace_name,estimated_cost=str(maximum)) as budget:
                    rid=self.ledger.reserve(maximum,str(uuid4()))
                    budget['status']='reserved'
                self.last_usage={'reserved': maximum, 'calls': 0}
                # Prepare all local checks before marking dispatch. No timeout ever releases dispatch.
                if deadline is not None and deadline <= self.clock():
                    self.ledger.release(rid)
                    raise RouteError('deadline')
                timeout=min(model.timeout_seconds,deadline-self.clock()) if deadline is not None else model.timeout_seconds
                self.ledger.dispatch(rid)
                self.last_usage['calls']=1
                with span('provider',task=task.value,model=model.trace_name) as attempt:
                    try:
                        response=self.provider.dispatch(model,messages,schema,output_tokens,timeout)
                    except BaseException as exc:
                        self.ledger.uncertain(rid)
                        category='timeout' if isinstance(exc,TimeoutError) or type(exc).__name__=='APITimeoutError' else 'rate_limit' if type(exc).__name__=='RateLimitError' else 'provider_error'
                        attempt.update(status='failed',error_category=category)
                        with self.lock: self.failures[model.model_id]=self.clock()+30
                        if not isinstance(exc,Exception): raise
                        raise RouteError(category) from None
                    usage=getattr(response,'usage',None)
                    inp,out=getattr(usage,'input_tokens',None),getattr(usage,'output_tokens',None)
                    if type(inp) is int and type(out) is int and 0 <= inp <= 10000000 and 0 <= out <= 10000000:
                        actual=(Decimal(inp)*model.input_price_per_million+Decimal(out)*model.output_price_per_million)/Decimal(1000000)
                        safe=self.ledger.reconcile(rid,actual)
                        attempt.update(input_tokens=inp,output_tokens=out,reconciled_cost=str(actual))
                        self.last_usage.update(input_tokens=inp,output_tokens=out,actual=actual)
                        if not safe:
                            attempt.update(status='failed',error_category='usage_overrun')
                            raise RouteError('usage_overrun')
                    else:
                        self.ledger.uncertain(rid)
                        attempt['error_category']='unknown_usage'
                    with span('validation',task=task.value) as validation:
                        parsed=getattr(response,'output_parsed',None)
                        if parsed is None:
                            validation.update(status='failed',error_category='malformed')
                            raise RouteError('malformed')
                        try:
                            result=schema.model_validate_json(parsed.model_dump_json())
                        except Exception:
                            validation.update(status='failed',error_category='schema_invalid')
                            raise RouteError('schema_invalid') from None
                    routing['status']='selected'
                    return result
            except BudgetError as exc:
                routing.update(status='failed',error_category=str(exc))
                raise RouteError(str(exc)) from None
            except RouteError as exc:
                routing.update(status='failed',error_category=exc.category)
                raise

@lru_cache(maxsize=1)
def configured_router():
    try:
        catalog=Catalog.model_validate_json(os.getenv('CLAIMS_MODEL_CATALOG','{}'))
        if os.getenv('CLAIMS_DEPLOYMENT_PROFILE') == 'hosted-preview':
            from claims_triage.hosted.storage import HostedLedger
            ledger = HostedLedger()
        else:
            ledger=BudgetLedger(os.getenv('CLAIMS_BUDGET_DB','.cache/models/budget.sqlite3'))
    except Exception:
        raise RouteError('configuration') from None
    return ModelRouter(catalog,ledger)
