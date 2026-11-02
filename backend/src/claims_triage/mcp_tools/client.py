"""Fixed-command stdio gateway. Claim content cannot choose transport or tools."""
import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
import json
import logging
import os
from pathlib import Path
import sys
from decimal import Decimal
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from claims_triage.mcp_tools.contracts import CONTRACTS, PolicyInput, HistoryInput, ExcessInput
from rag.selection import resolve_policy

ROOT = Path(__file__).resolve().parents[4]
MAX_OUTPUT_BYTES = 100_000
TIMEOUTS = {'policy_lookup': 20.0, 'claim_history_lookup': 3.0, 'excess_calculator': 3.0}
LOG = logging.getLogger(__name__)


class ToolFailure(Exception):
    """Only safe codes cross into specialist results; never raw exception text."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def reassess_policy_relevance(citation, query):
    """Reassess verified text locally; wire metadata cannot promote evidence."""
    from rag.relevance import assessment
    relevance = assessment(query, citation.quote, citation.section)
    status = 'partial' if (relevance['status'] == 'partial'
                           and citation.relevance_status == 'partial') else 'uncertain'
    reason = relevance['reason']
    if relevance['status'] == 'rejected':
        reason = 'Excerpt subject mismatch; insufficient policy evidence.'
    elif relevance['status'] == 'partial' and status == 'uncertain':
        reason = 'Source marked uncertain; lexical support does not establish relevance.'
    return citation.model_copy(update={'relevance_status': status, 'relevance_reason': reason})


def validate_output(name, request, payload):
    if len(json.dumps(payload).encode()) > MAX_OUTPUT_BYTES:
        raise ToolFailure('tool_output_too_large')
    try:
        output = CONTRACTS[name][1].model_validate(payload)
        if name == 'policy_lookup':
            expected = resolve_policy(request.insurer_id,request.product_id,request.plan_id,request.edition)
            if output.selection != expected or len(output.evidence) > request.top_k:
                raise ValueError('Selection changed')
            # Independent local hashes/spans/provenance verification before evidence is accepted.
            from rag.core import load_index
            from rag.service import index_directory, SelectedRetriever
            from rag.retrieval import Retriever
            from claims_triage.policy.engine import verify_evidence
            if output.evidence:
                selected = SelectedRetriever(expected,Retriever(load_index(index_directory(expected.policy)/'index.json',expected.policy)))
                output.evidence = [reassess_policy_relevance(verify_evidence(citation, selected), request.query)
                                   for citation in output.evidence]
        elif name == 'claim_history_lookup':
            if output.synthetic_customer_id != request.synthetic_customer_id or len(output.records) > request.limit:
                raise ValueError('Customer changed')
            if (output.outcome == 'found') != bool(output.records):
                raise ValueError('Inconsistent history outcome')
            if output.customer_found is False and (output.records or output.total_matching_records not in {None, 0}):
                raise ValueError('Unknown customer has records')
            if not output.records and output.total_matching_records not in {None, 0}:
                raise ValueError('Empty response has matching records')
            if output.total_matching_records is not None and output.total_matching_records < len(output.records):
                raise ValueError('Invalid matching total')
            for record in output.records:
                if record.synthetic_customer_id != request.synthetic_customer_id or (request.claim_id is not None and record.claim_id != request.claim_id):
                    raise ValueError('History isolation failed')
        else:
            expected = max(Decimal(request.claimed_amount)-Decimal(request.excess_amount),Decimal('0'))
            if output.currency != request.currency or Decimal(output.claimed_amount) != Decimal(request.claimed_amount) or Decimal(output.excess_amount) != Decimal(request.excess_amount) or Decimal(output.arithmetic_remainder) != expected:
                raise ValueError('Arithmetic changed')
        return output
    except ToolFailure:
        raise
    except Exception:
        raise ToolFailure('tool_output_invalid') from None


class ToolGateway:
    def __init__(self, session, *, timeouts=None, max_concurrency=2):
        if not 1 <= max_concurrency <= 4:
            raise ValueError('Concurrency must be 1..4')
        self.session = session
        self.timeouts = {**TIMEOUTS, **(timeouts or {})}
        if set(self.timeouts) != set(CONTRACTS) or any(not 0 < v <= 30 for v in self.timeouts.values()):
            raise ValueError('Invalid timeout configuration')
        self.semaphore = asyncio.Semaphore(max_concurrency)

    async def discover(self):
        try:
            async with asyncio.timeout(3):
                result = await self.session.list_tools()
            if len(result.tools) != 3 or {t.name for t in result.tools} != set(CONTRACTS):
                raise ToolFailure('tool_discovery_invalid')
            return result.tools
        except ToolFailure:
            raise
        except Exception:
            raise ToolFailure('tool_unavailable') from None

    async def invoke(self, name, arguments):
        if name not in CONTRACTS:
            raise ToolFailure('tool_not_allowed')
        try:
            request = CONTRACTS[name][0].model_validate(arguments)
        except Exception:
            raise ToolFailure('tool_input_invalid') from None
        try:
            async with asyncio.timeout(self.timeouts[name]):
                async with self.semaphore:
                    result = await self.session.call_tool(name,request.model_dump())
                    if result.isError or result.structuredContent is None:
                        raise ToolFailure('tool_execution_failed')
                    # Bound the whole parsed SDK result too, including redundant text blocks.
                    if len(result.model_dump_json().encode()) > MAX_OUTPUT_BYTES:
                        raise ToolFailure('tool_output_too_large')
                    output = validate_output(name,request,result.structuredContent)
            LOG.info('mcp_tool_completed tool=%s',name)
            return output
        except ToolFailure:
            raise
        except TimeoutError:
            raise ToolFailure('tool_timeout') from None
        except Exception:
            raise ToolFailure('tool_unavailable') from None

    async def policy_lookup(self, request: PolicyInput):
        return await self.invoke('policy_lookup',request.model_dump())

    async def claim_history_lookup(self, request: HistoryInput):
        return await self.invoke('claim_history_lookup',request.model_dump())

    async def excess_calculator(self, request: ExcessInput):
        return await self.invoke('excess_calculator',request.model_dump())


@asynccontextmanager
async def local_gateway():
    # No inherited API keys, proxy credentials, provider gates or claim-controlled paths.
    from rag.relevance import retrieval_settings
    strategy = retrieval_settings().strategy
    env = {'PATH':os.defpath,'PYTHONPATH':str(ROOT/'backend/src')+os.pathsep+str(ROOT),
           'CLAIMS_RETRIEVAL_STRATEGY':strategy,
           'PYTHONUNBUFFERED':'1','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1',
           'POLICY_ANALYSIS_MODE':'deterministic','POLICY_ENABLE_LIVE_ANALYSIS':'false',
           'CLAIMS_ENABLE_LIVE_EXTRACTION':'false'}
    parameters = StdioServerParameters(command=sys.executable,args=['-m','claims_triage.mcp_tools.server'],cwd=str(ROOT),env=env)
    failure = None
    try:
        # Server stderr can contain argument echoes on validation errors; discard it.
        with open(os.devnull,'w') as stderr:
            async with stdio_client(parameters,errlog=stderr) as streams:
                async with ClientSession(*streams,read_timeout_seconds=timedelta(seconds=25)) as session:
                    try:
                        async with asyncio.timeout(5):
                            await session.initialize()
                        gateway = ToolGateway(session)
                        await gateway.discover()
                        yield gateway
                    except ToolFailure as exc:
                        # Do not let SDK task groups wrap our validated safe code
                        # in ExceptionGroup during their context-manager teardown.
                        failure = exc
    except ToolFailure:
        raise
    except Exception:
        if failure is not None:
            raise failure from None
        raise ToolFailure('tool_unavailable') from None
    if failure is not None:
        raise failure from None
