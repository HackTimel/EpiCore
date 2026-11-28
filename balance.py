"""Connect to Kaspa testnet-10 via a public Resolver and print block count + address balance."""
import asyncio
import sys

from kaspa import Resolver, RpcClient, sompi_to_kaspa

NETWORK_ID = "testnet-10"
DEFAULT_ADDRESS = "kaspatest:qrgzw68eqyjp9j3n0cwehe7avhscumt5vwsdq6zuz78t9q3frqk3kl5wsfstr"
CONNECT_TIMEOUT_S = 15
RPC_TIMEOUT_S = 20
MAX_ATTEMPTS = 5


async def fetch_once(address: str) -> tuple[str, int, int]:
    client = RpcClient(resolver=Resolver(), network_id=NETWORK_ID)
    await asyncio.wait_for(client.connect(), CONNECT_TIMEOUT_S)
    try:
        block_count = await asyncio.wait_for(client.get_block_count(), RPC_TIMEOUT_S)
        balance = await asyncio.wait_for(
            client.get_balance_by_address({"address": address}), RPC_TIMEOUT_S
        )
        return client.url, int(block_count["blockCount"]), int(balance["balance"])
    finally:
        try:
            await asyncio.wait_for(client.disconnect(), 5)
        except Exception:
            pass


async def fetch_with_retry(address: str) -> tuple[str, int, int]:
    # The Resolver hands out a random public node; some hang on connect or RPC calls,
    # so each retry starts a fresh session on a (likely) different node.
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return await fetch_once(address)
        except Exception as exc:
            print(f"Attempt {attempt}/{MAX_ATTEMPTS} failed: {type(exc).__name__} {exc}", file=sys.stderr)
    raise ConnectionError(f"Could not query {NETWORK_ID} after {MAX_ATTEMPTS} attempts")


async def main(address: str) -> None:
    url, block_count, balance_sompi = await fetch_with_retry(address)
    print(f"Node:        {url} ({NETWORK_ID})")
    print(f"Block count: {block_count}")
    print(f"Address:     {address}")
    print(f"Balance:     {sompi_to_kaspa(balance_sompi)} TKAS ({balance_sompi} sompi)")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ADDRESS))
