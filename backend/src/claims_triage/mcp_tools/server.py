"""Official SDK MCP server. Local stdio only; exactly three read-only tools."""
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from claims_triage.mcp_tools.contracts import PolicyInput, PolicyOutput, HistoryInput, HistoryOutput, ExcessInput, ExcessOutput
from claims_triage.mcp_tools import operations

server = FastMCP('claims-triage-read-only')
READ_ONLY = ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)


@server.tool(annotations=READ_ONLY)
def policy_lookup(insurer_id: str, product_id: str, plan_id: str, edition: str, query: str,
                  top_k: int = 3, candidate_k: int = 30) -> PolicyOutput:
    """Retrieve only explicitly selected policy evidence; no coverage decision."""
    return operations.policy_lookup(PolicyInput(**locals()))


@server.tool(annotations=READ_ONLY)
def claim_history_lookup(synthetic_customer_id: str, claim_id: str | None = None, limit: int = 5) -> HistoryOutput:
    """Read isolated invented customer fixtures; never infer fraud."""
    return operations.claim_history_lookup(HistoryInput(**locals()))


@server.tool(annotations=READ_ONLY)
def excess_calculator(claimed_amount: str, excess_amount: str, currency: str, context: str | None = None) -> ExcessOutput:
    """Arithmetic only using caller-supplied amounts; no payout determination."""
    return operations.excess_calculator(ExcessInput(**locals()))


# Publish and enforce the same strict bounded schemas used by the gateway.
from claims_triage.mcp_tools.contracts import CONTRACTS
from pydantic import create_model
from mcp.server.fastmcp.utilities.func_metadata import ArgModelBase
for name, (input_contract, _) in CONTRACTS.items():
    tool = server._tool_manager.get_tool(name)
    tool.fn_metadata.arg_model = create_model(name + "Arguments", __base__=(input_contract, ArgModelBase))
    tool.parameters = input_contract.model_json_schema()


if __name__ == '__main__':
    server.run(transport='stdio')
