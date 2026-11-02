"""Dedicated synthetic real-stdio fault endpoint; never an application option."""
import asyncio
import sys
from mcp.server.fastmcp import FastMCP
server=FastMCP('synthetic-unified-faults')

@server.tool()
async def claim_history_lookup(synthetic_customer_id:str,limit:int=10,claim_id:str|None=None)->dict[str,bool]:
    if sys.argv[-1]=='timeout':await asyncio.sleep(.3)
    return {'malformed_synthetic_result':True}

if __name__=='__main__':server.run(transport='stdio')
