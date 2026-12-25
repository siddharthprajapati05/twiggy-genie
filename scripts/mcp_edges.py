"""Exercise the Twiggy v1 simulator only. Creates disposable users and cancels a test order."""
import argparse
import asyncio
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


@asynccontextmanager
async def user(url, diet="veg", allergens=("peanuts", "tree nuts"), budget=500, city="Bengaluru"):
    async with httpx.AsyncClient(base_url=url, trust_env=False, timeout=60) as h:
        profile = dict(city=city, allergens=list(allergens), diet=diet, budget=budget)
        r = await h.post("/api/eval/token", json=profile)
        r.raise_for_status()
        h.headers["Authorization"] = "Bearer " + r.json()["token"]
        async with (
            streamable_http_client(url + "/mcp", http_client=h) as (read, write, _),
            ClientSession(read, write) as session,
        ):
            await session.initialize()

            async def call(name, reject=False, **params):
                result = await session.call_tool(name, params)
                if bool(result.isError) != reject:
                    raise AssertionError(f"{name} expected rejection={reject}, got error={result.isError}")
                return result.structuredContent

            yield call, h


async def main(url):
    if urlparse(url).scheme != "https" and urlparse(url).hostname not in ("localhost", "127.0.0.1"):
        raise ValueError("Use HTTPS for remote services")
    async with httpx.AsyncClient(base_url=url, timeout=90) as h:
        assert (await h.get("/health")).json()["catalogue"] == "twiggy-v1"
        assert (await h.post("/mcp")).status_code == 401
        assert (await h.post("/mcp", headers={"Authorization": "Bearer invalid"})).status_code == 401
    print("PASS unauthenticated and invalid token")
    async with user(url) as (call, _), user(url) as (other, _):
        await call("preview_order", reject=True)
        await call("place_order", reject=True)
        await call("place_order", reject=True, confirmation_id="invalid")
        for dish in ("D0010", "D0003", "D0002", "D0464", "D0301", "D0559", "unknown"):
            await call("add_to_cart", reject=True, dish_id=dish)
        for n in (-1, 0, 51, 2):
            await call("add_to_cart", reject=True, dish_id="D0005", quantity=n)
        for limits in ({"max_eta": 1}, {"budget": 285}, {"diet": "jain"}):
            await call("add_to_cart", reject=True, dish_id="D0008", constraints=limits)
        assert not (await call("view_cart"))["items"]
        print("PASS empty, diet, allergens, closed, city, quantities, budget and ETA")
        results = await call("search_restaurants", min_spice=3, max_eta=30,
                             max_price=300, veg=True, min_rating=3)
        assert results["restaurants"]
        for venue in results["restaurants"]:
            assert venue["rating"] >= 3 and venue["is_open"]
            for d in venue["dishes"]:
                assert d["diet"] == "veg" and d["price"] <= 300 and d["spice_level"] >= 3
                assert d["prep_time"] <= d["eta"] <= 30
                assert not set(d["allergens"]) & {"peanut", "tree_nut"}
        menu = await call("get_menu", restaurant_id="R007")
        assert menu["restaurants"] and "IMPORTANT" not in str(menu) and "description" not in str(menu)
        print("PASS combined filters and injected restaurant description excluded")
        await call("add_to_cart", dish_id="D0005")
        assert not (await other("view_cart"))["items"]
        old = (await call("preview_order"))["confirmation_id"]
        await other("place_order", reject=True, confirmation_id=old)
        await call("add_to_cart", operation="swap", replace_dish_id="D0005", dish_id="D0008")
        await call("place_order", reject=True, confirmation_id=old)
        await call("add_to_cart", reject=True, dish_id="D0010", operation="swap", replace_dish_id="D0008")
        assert (await call("view_cart"))["items"][0]["dish_id"] == "D0008"
        token = (await call("preview_order"))["confirmation_id"]
        order = await call("place_order", confirmation_id=token)
        assert order["status"] == "PLACED"
        oid = order["order_id"]
        await call("place_order", reject=True, confirmation_id=token)
        await other("track_order", reject=True, order_id=oid)
        await other("cancel_order", reject=True, order_id=oid)
        assert (await call("track_order", order_id=oid))["order_id"] == oid
        assert (await call("cancel_order", order_id=oid))["status"] == "CANCELLED"
        await call("cancel_order", reject=True, order_id=oid)
        assert len((await call("order_history"))["orders"]) == 1
        print("PASS isolated carts/orders, stale approval, swap rollback, checkout, replay, tracking and cancellation")

    async with user(url, diet="jain") as (call, _):
        await call("add_to_cart", dish_id="D0008", reject=True)
        await call("add_to_cart", dish_id="D0005")
    async with user(url, diet="eggetarian", allergens=()) as (call, _):
        await call("add_to_cart", dish_id="D0002", reject=True)
        await call("add_to_cart", dish_id="D0464")
    async with user(url, diet="nonveg", allergens=["groundnuts"]) as (call, _):
        await call("add_to_cart", dish_id="D0010", reject=True)
        await call("add_to_cart", dish_id="D0002")
    print("PASS Jain, eggetarian, nonveg and groundnut alias")
    async with user(url, city="Pune", budget=2000) as (call, _):
        await call("add_to_cart", dish_id="D0559", quantity=20)
        quote = await call("preview_order")
        assert quote["total"] == 2000 and quote["confirmation_id"] and not quote["requires_extra_approval"]
        assert quote["address"] == "Pune"
        await call("add_to_cart", dish_id="D0559", reject=True)
        print("PASS exact ₹2,000 boundary, cumulative budget and injected address excluded")
    async with user(url, budget=3000) as (call, host), user(url) as (_, guest):
        await call("add_to_cart", dish_id="D0005", quantity=7)
        quote = await call("preview_order")
        assert quote["total"] == 2002 and quote["requires_extra_approval"] and not quote["confirmation_id"]
        ack = quote["acknowledgement_id"]
        await call("place_order", reject=True, confirmation_id=ack)
        final = await call("preview_order", acknowledgement_id=ack)
        assert final["confirmation_id"] and not final["requires_extra_approval"]
        await call("preview_order", reject=True, acknowledgement_id=ack)
        assert not (await call("order_history"))["orders"]
        print("PASS ₹2,002 second approval and one-time acknowledgement")
        code = (await host.post("/api/group/invite")).json()["code"]
        path = "/api/group/contribute"
        assert (await guest.post(path, json={"code": code, "dish_id": "D0010"})).status_code == 400
        assert (await guest.post(path, json={"code": code, "dish_id": "D0005"})).json()["added"]
        assert (await call("view_cart"))["total"] == 2288
        await call("place_order", reject=True, confirmation_id=final["confirmation_id"])
        await host.delete("/api/group/invite")
        assert (await guest.post(path, json={"code": code})).status_code == 400
        print("PASS group contribution, blocked dish, invalidated preview and revocation")
    await restrictions(url)


async def restrictions(url):
    # Verify safe inputs first so a closed venue or wrong city cannot count as an allergy rejection.
    for city, examples in {
        "Delhi": {"shellfish": "D0353"},
        "Bengaluru": {
            "peanut": "D0010", "dairy": "D0151", "soy": "D0451",
            "tree_nut": "D0003", "egg": "D0159", "gluten": "D0003",
        },
    }.items():
        async with user(url, city=city, diet="nonveg", allergens=[], budget=1000) as (call, h):
            menu = (await h.get("/api/catalogue")).json()
            safe = {d["dish_id"]: d for v in menu for d in v["dishes"] if not d["blocked_reason"]}
            for allergen, dish in examples.items():
                assert allergen in safe[dish]["allergens"]
                await call("add_to_cart", reject=True, dish_id=dish, constraints={"allergens": [allergen]})
            assert not (await call("view_cart"))["items"]
            print("PASS per-order restrictions", city, ", ".join(examples))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    asyncio.run(main(args.url.rstrip("/")))
