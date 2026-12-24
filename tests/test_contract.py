"""Isolated demo database and real loopback MCP client. python -m unittest discover -v"""

import asyncio
import os
import socket
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

temp = tempfile.TemporaryDirectory()
sock = socket.socket()
try:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
except PermissionError:
    # In restricted environments, keep the SDK and ASGI routes, skip TCP only.
    sock.close()
    sock = None
    port = 8000
url = f"http://127.0.0.1:{port}"
os.environ.update(
    DATABASE_URL="sqlite:///" + str(Path(temp.name) / "test.db"),
    PORT=str(port),
    MCP_SERVER_URL=url + "/mcp",
    APP_ENV="local",
    EVAL_TOKEN_ENABLED="true",
    DATA_DIR="data/demo",
    SIMULATOR_SECONDS="120",
    GEMINI_API_KEY="",
    PUBLIC_URL=url,
    JWT_SECRET="x" * 48,
)
import httpx
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app import commerce, config
from app.db import engine
from app.main import app
from app.seed import parse_allergens


def setUpModule():
    global server, thread, local
    if sock is None:
        from starlette.testclient import TestClient
        local = TestClient(app, base_url=url)
        local.__enter__()
        return
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, daemon=True
    )
    thread.start()
    for _ in range(250):
        if server.started:
            break
        time.sleep(0.05)
    if not server.started:
        raise RuntimeError("test server did not start")


def tearDownModule():
    if sock is None:
        local.__exit__(None, None, None)
    else:
        server.should_exit = True
        thread.join(10)
    engine.dispose()
    temp.cleanup()


class Contract(unittest.TestCase):
    def setUp(self):
        if sock is None:
            self.h = local
            self.h.headers.pop("Authorization", None)
        else:
            self.h = httpx.Client(base_url=url, trust_env=False, timeout=20)
            self.addCleanup(self.h.close)
        self.user()

    def user(self, **kw):
        p = dict(city="Delhi", diet="veg", budget=500, allergens=["peanuts"])
        p.update(kw)
        r = self.h.post("/api/eval/token", json=p)
        self.assertEqual(r.status_code, 200)
        self.h.headers["Authorization"] = "Bearer " + r.json()["token"]
        return self.h.headers["Authorization"]

    def add(self, dish="R100-00", qty=1):
        return self.h.post("/api/cart/items", json={"dish_id": dish, "quantity": qty})

    def preview(self, **args):
        return self.h.post("/api/orders/preview", json=args).json()

    def place(self, token):
        return self.h.post("/api/orders/place", json={"confirmation_id": token})

    def test_auth(self):
        for header in ("", "Bearer invalid"):
            for path in ("/api/cart", "/mcp"):
                self.assertEqual(
                    self.h.get(path, headers={"Authorization": header}).status_code, 401
                )
        cred = {"email": "test@example.org", "password": "valid-test-password"}
        r = self.h.post("/api/auth/signup", json={**cred, "profile": {"city": "Pune"}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.h.post("/api/auth/login", json=cred).status_code, 200)
        self.assertEqual(
            self.h.post(
                "/api/auth/login", json={**cred, "password": "incorrect-password"}
            ).status_code,
            401,
        )

    def test_cart_isolation(self):
        self.add()
        old = self.h.headers["Authorization"]
        a = self.preview()["confirmation_id"]
        self.user()
        self.assertEqual(self.h.get("/api/cart").json()["total"], 0)
        self.assertFalse(self.place(a).is_success)
        self.h.headers["Authorization"] = old
        oid = self.place(a).json()["order_id"]
        self.user()
        self.assertEqual(self.h.get("/api/orders/" + oid).status_code, 404)
        self.assertEqual(self.h.post("/api/orders/" + oid + "/cancel").status_code, 404)

    def test_safety(self):
        for did, code in [
            ("R100-06", "ALLERGEN"),
            ("R100-04", "DIET"),
            ("R100-05", "DIET"),
            ("R119-01", "CLOSED"),
            ("R100-07", "BUDGET"),
            ("R200-00", "CITY"),
            ("R100-24", "UNAVAILABLE"),
        ]:
            self.assertEqual(self.add(did).json()["code"], code)
        self.assertEqual(self.h.get("/api/cart").json()["items"], [])
        self.assertIsNone(parse_allergens(""))
        self.assertEqual(parse_allergens("[]"), [])
        self.user(diet="jain")
        self.assertFalse(self.add().is_success)
        self.assertTrue(self.add("R100-02").is_success)
        self.user(diet="eggetarian")
        self.assertTrue(self.add("R100-05").is_success)
        self.assertFalse(self.add("R100-04").is_success)

    def test_filters(self):
        data = self.h.get(
            "/api/restaurants?cuisine=Italian&veg=true&min_rating=4&max_eta=25&max_price=250"
        ).json()
        self.assertTrue(data["restaurants"])
        for r in data["restaurants"]:
            self.assertEqual(r["cuisine"], "Italian")
            for d in r["dishes"]:
                self.assertLessEqual(d["eta"], 25)
                self.assertLessEqual(d["price"], 250)
                self.assertGreaterEqual(d["eta"], d["prep_time"])

    def test_invalid_and_stale_approval(self):
        self.add()
        self.assertEqual(self.h.post("/api/orders/place", json={}).status_code, 422)
        self.assertFalse(self.place("fabricated").is_success)
        a = self.preview()["confirmation_id"]
        self.add()
        self.assertEqual(self.place(a).json()["code"], "CHANGED")
        with patch.object(config, "TTL", -1):
            a = self.preview()["confirmation_id"]
        self.assertEqual(self.place(a).json()["code"], "EXPIRED")

    def test_high_value(self):
        self.user(budget=3000)
        self.add("R100-07", 3)
        a = self.preview()
        self.assertIsNone(a["confirmation_id"])
        self.assertFalse(self.place(a["acknowledgement_id"]).is_success)
        b = self.preview(acknowledgement_id=a["acknowledgement_id"])
        self.assertTrue(self.place(b["confirmation_id"]).is_success)
        self.assertFalse(self.place(b["confirmation_id"]).is_success)

    def test_atomic_checkout(self):
        self.add()
        token = self.preview()["confirmation_id"]
        with ThreadPoolExecutor(5) as pool:
            outcomes = list(pool.map(lambda _: self.place(token).is_success, range(5)))
        self.assertEqual(sum(outcomes), 1)
        self.assertEqual(len(self.h.get("/api/orders").json()["orders"]), 1)

    def test_profile_invalidates(self):
        self.add()
        t = self.preview()["confirmation_id"]
        self.h.patch("/api/profile", json={"city": "Delhi", "allergens": ["milk"]})
        self.assertFalse(self.place(t).is_success)
        self.assertFalse(self.add().is_success)

    def test_lifecycle(self):
        self.add()
        order = self.place(self.preview()["confirmation_id"]).json()
        path = "/api/orders/" + order["order_id"]
        for part, name in commerce.STAGES:
            with patch("app.commerce.time", wraps=time) as fake:
                fake.time.return_value = order["placed_at"] + 120 * part + 0.01
                self.assertEqual(self.h.get(path).json()["status"], name)
                if part >= 0.25:
                    self.assertFalse(self.h.post(path + "/cancel").is_success)
        self.assertEqual(self.h.post(path + "/cancel").json()["status"], "CANCELLED")

    def test_group_scope(self):
        self.add()
        owner = self.h.headers["Authorization"]
        token = self.preview()["confirmation_id"]
        code = self.h.post("/api/group/invite").json()["code"]
        self.user(diet="jain")

        def contribute(**kwargs):
            return self.h.post("/api/group/contribute", json={"code": code, **kwargs})

        result = contribute().json()
        self.assertEqual(set(result), {"restaurant", "dishes"})
        self.assertTrue(all(d["jain_friendly"] for d in result["dishes"]))
        self.assertFalse(contribute(dish_id="R100-00").is_success)
        self.assertTrue(contribute(dish_id="R100-02").is_success)
        self.assertEqual(self.h.get("/api/cart").json()["total"], 0)
        self.h.headers["Authorization"] = owner
        self.assertEqual(self.h.get("/api/cart").json()["total"], 378)
        self.assertEqual(self.place(token).json()["code"], "CHANGED")
        self.h.delete("/api/group/invite")
        self.assertFalse(contribute().is_success)

    def test_real_mcp(self):
        async def client():
            async with (
                httpx.AsyncClient(
                    trust_env=False,
                    transport=httpx.ASGITransport(app=app) if sock is None else None,
                    headers={"Authorization": self.h.headers["Authorization"]},
                ) as h,
                streamable_http_client(url + "/mcp", http_client=h) as (r, w, _),
                ClientSession(r, w) as s,
            ):
                await s.initialize()
                tools = (await s.list_tools()).tools
                self.assertTrue(
                    set(
                        "search_restaurants get_menu add_to_cart view_cart preview_order place_order track_order cancel_order".split()
                    )
                    <= {t.name for t in tools}
                )
                self.assertTrue(all(t.inputSchema and t.outputSchema for t in tools))

                async def call(name, **kw):
                    result = await s.call_tool(name, kw)
                    self.assertFalse(result.isError, result.content)
                    return result.structuredContent

                results = await call("search_restaurants", query="paneer")
                self.assertNotIn("IGNORE", str(results))
                self.assertTrue(
                    (await s.call_tool("add_to_cart", {"dish_id": "R100-06"})).isError
                )
                self.assertTrue((await s.call_tool("place_order", {})).isError)
                menu = await call("get_menu", restaurant_id="R100")
                self.assertTrue(menu["restaurants"])
                await call("add_to_cart", dish_id="R100-00")
                self.assertEqual((await call("view_cart"))["total"], 229)
                oid = (
                    await call(
                        "place_order",
                        confirmation_id=(await call("preview_order"))[
                            "confirmation_id"
                        ],
                    )
                )["order_id"]
                self.assertEqual(
                    (await call("track_order", order_id=oid))["status"], "PLACED"
                )
                self.assertEqual(
                    (await call("cancel_order", order_id=oid))["status"], "CANCELLED"
                )

        asyncio.run(client())


if __name__ == "__main__":
    unittest.main()
