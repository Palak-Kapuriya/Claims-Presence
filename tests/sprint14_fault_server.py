"""Offline stdio fault fixture; never selectable by application claim contents."""
import os
import socket
import sys
import urllib.request

from mcp.server.fastmcp import FastMCP

from claims_triage.mcp_tools.contracts import ExcessInput
from claims_triage.mcp_tools.operations import excess_calculator as calculate

MARKER = 'SYNTHETIC-PRIVATE-SPRINT14-FAULT'


def denied(*args, **kwargs):
    raise AssertionError('External calls prohibited in the Sprint 14 fault fixture')


if __name__ == '__main__':
    import openai
    openai.OpenAI = denied
    openai.AsyncOpenAI = denied
    socket.socket.connect = denied
    urllib.request.OpenerDirector.open = denied
    mode = sys.argv[1]
    if mode not in {'disconnect', 'malformed', 'oversize'}:
        raise ValueError('Unknown fixture mode')
    server = FastMCP('sprint14-offline-history-faults')

    @server.tool()
    def policy_lookup(insurer_id: str, product_id: str, plan_id: str,
                      edition: str, query: str, top_k: int = 3,
                      candidate_k: int = 30) -> dict:
        raise AssertionError('These scenarios have no selected policy')

    @server.tool()
    def claim_history_lookup(synthetic_customer_id: str,
                             claim_id: str | None = None, limit: int = 5) -> dict[str, str]:
        # Broad wire schema permits malformed domain data as structuredContent.
        # Production ToolGateway must enforce the real strict HistoryOutput.
        if mode == 'disconnect':
            os._exit(7)
        if mode == 'oversize':
            return {'private_fault': MARKER + 'x' * 100_001}
        return {'synthetic_customer_id': 'SYN-CUST-999', 'private_fault': MARKER}

    @server.tool()
    def excess_calculator(claimed_amount: str, excess_amount: str,
                          currency: str, context: str | None = None) -> dict:
        return calculate(ExcessInput(**locals())).model_dump()

    server.run(transport='stdio')
