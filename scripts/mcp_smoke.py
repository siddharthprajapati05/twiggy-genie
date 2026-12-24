"""Exercise the remote server using the official client and a disposable account."""

import argparse
import asyncio
from urllib.parse import urlparse

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def main(url, city):
    parsed = urlparse(url)
    if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1"):
        raise ValueError("Use HTTPS for external servers")
    async with httpx.AsyncClient(base_url=url, timeout=45, trust_env=False) as client:
        r = await client.post(
            "/api/eval/token",
            json={"city": city, "diet": "veg", "allergens": ["peanuts"], "budget": 500},
        )
        r.raise_for_status()
        client.headers["Authorization"] = "Bearer " + r.json()["token"]
        async with (
            streamable_http_client(url + "/mcp", http_client=client) as (
                read,
                write,
                _,
            ),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tools = (await session.list_tools()).tools
            for tool in tools:
                assert tool.inputSchema and tool.outputSchema
                print("✓", tool.name)

            async def call(tool, **args):
                response = await session.call_tool(tool, args)
                if response.isError:
                    raise RuntimeError(response.content)
                return response.structuredContent

            places = (await call("search_restaurants", limit=1))["restaurants"]
            if not places:
                raise SystemExit("No suitable restaurant. Pass a supported --city.")
            first = places[0]
            menu = await call("get_menu", restaurant_id=first["restaurant_id"])
            dish = menu["restaurants"][0]["dishes"][0]
            await call("add_to_cart", dish_id=dish["dish_id"])
            cart = await call("view_cart")
            quote = await call("preview_order")
            assert cart["total"] == quote["total"] and quote["confirmation_id"]
            print(
                f"Previewed {dish['name']} from {first['name']} for ₹{cart['total']}. No order placed."
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--city", default="Delhi")
    config = parser.parse_args()
    asyncio.run(main(config.url.rstrip("/"), config.city))
