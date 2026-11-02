"""Bounded local demonstration traces. Only an explicit metadata vocabulary is stored."""
from collections import Counter, deque
from contextlib import contextmanager
from contextvars import ContextVar
from threading import RLock
from time import perf_counter
from uuid import uuid4

_current = ContextVar('model_trace', default=(None, None))
FIELDS = {'task', 'model', 'status', 'input_tokens', 'output_tokens', 'estimated_cost',
          'reconciled_cost', 'error_category', 'fallback_reason', 'agent'}
KINDS = {'request', 'graph', 'agent', 'router', 'budget', 'provider', 'validation', 'fallback', 'review_brief'}
VALUES = {'document_extraction', 'policy_analysis', 'document', 'policy', 'history', 'risk', 'triage',
          'ok', 'failed', 'completed', 'not_configured', 'blocked', 'timed_out', 'selected',
          'disabled', 'missing_key', 'configuration', 'unsupported_task', 'allowlist', 'task_mismatch',
          'token_limit', 'context_limit', 'deadline', 'budget_exhausted', 'duplicate', 'circuit_open',
          'timeout', 'rate_limit', 'provider_error', 'malformed', 'schema_invalid', 'unknown_usage',
          'usage_overrun', 'deterministic', 'unavailable', 'reserved', 'reconciled', 'uncertain'}

class Telemetry:
    def __init__(self, capacity=512):
        self.events = deque(maxlen=capacity)
        self.lock = RLock()

    def append(self, event):
        with self.lock: self.events.append(event)

    def read(self):
        with self.lock: return [dict(e) for e in self.events]

    def snapshot(self):
        from decimal import Decimal
        rows = self.read()
        counts = Counter(f"{r['kind']}:{r.get('task', r.get('agent', 'all'))}:{r.get('status', 'ok')}" for r in rows)
        return {'window': 'bounded_local_not_durable', 'events_retained': len(rows),
                'counts': dict(sorted(counts.items())),
                'estimated_spend': str(sum((Decimal(r.get('estimated_cost','0')) for r in rows if r['kind']=='budget'),Decimal('0'))),
                'reconciled_spend': str(sum((Decimal(r.get('reconciled_cost','0')) for r in rows if r['kind']=='provider'),Decimal('0'))),
                'fallback_count': sum(r['kind']=='fallback' for r in rows),
                'timeout_count': sum(r.get('error_category')=='timeout' and r['kind']=='provider' for r in rows),
                'triage_completions': sum(r['kind']=='graph' and r['status']=='ok' for r in rows),
                'input_tokens': sum(r.get('input_tokens', 0) for r in rows if r['kind']=='provider'),
                'output_tokens': sum(r.get('output_tokens', 0) for r in rows if r['kind']=='provider'),
                'agent_latency_ms': {a: round(sum(r['duration_ms'] for r in rows if r.get('agent')==a and r['kind']=='agent'), 3)
                                     for a in ('document','policy','history','risk','triage')}}

telemetry = Telemetry()

@contextmanager
def span(kind, *, trace_id=None, **attributes):
    if kind not in KINDS: raise ValueError('Unsupported span kind')
    trace, parent = _current.get()
    event = {'trace_id': trace_id or trace or str(uuid4()), 'span_id': str(uuid4()),
             'parent_span_id': parent, 'kind': kind, 'status': 'ok'}
    started = perf_counter()
    token = _current.set((event['trace_id'], event['span_id']))
    safe = {}
    try:
        yield safe
    except BaseException:
        safe['status'] = 'failed'
        raise
    finally:
        for key, value in {**attributes, **safe}.items():
            if key not in FIELDS: continue
            if key in {'input_tokens', 'output_tokens'}:
                if type(value) is int and 0 <= value <= 10000000: event[key] = value
            elif key in {'estimated_cost', 'reconciled_cost'}:
                from decimal import Decimal, InvalidOperation
                try:
                    amount=Decimal(str(value))
                    if amount.is_finite() and amount >= 0: event[key]=str(amount)
                except InvalidOperation: pass
            elif key == 'model':
                # Router supplies an opaque catalog fingerprint, never a free-text provider ID.
                if isinstance(value,str) and value.startswith('model_') and len(value)==22: event[key]=value
            elif isinstance(value,str) and value in VALUES: event[key]=value
        event['duration_ms'] = round((perf_counter()-started)*1000, 3)
        telemetry.append(event)
        _current.reset(token)

def traced(kind, **attributes):
    from functools import wraps
    from inspect import iscoroutinefunction
    def decorate(fn):
        if iscoroutinefunction(fn):
            @wraps(fn)
            async def asynchronous(*args, **kwargs):
                with span(kind, **attributes) as event:
                    result=await fn(*args, **kwargs)
                    if hasattr(result,'status'): event['status']=result.status
                    if kind=='agent' and isinstance(result,dict):
                        values=list(result.get('results',{}).values())
                        if values and hasattr(values[0],'status'):event['status']=values[0].status
                    return result
            return asynchronous
        @wraps(fn)
        def synchronous(*args, **kwargs):
            with span(kind, **attributes): return fn(*args, **kwargs)
        return synchronous
    return decorate
