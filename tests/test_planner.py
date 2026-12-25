import asyncio
import json
import unittest
from unittest.mock import patch

import httpx

from app import config, planner


class Planner(unittest.TestCase):
    def test_add_to_cart_and_review_are_distinct(self):
        text = "Add one Mysore Masala Dosa to my cart under ₹300, no peanuts"
        base = planner.local(text)
        choice = planner.reconcile(text, base, planner.Plan(action="view"))
        self.assertEqual((choice.action, choice.query), ("add", "mysore masala dosa"))
        self.assertIn("peanut", choice.allergens)
        self.assertEqual(choice.budget, 300)
        for text in ("my cart", "show my cart", "what's in my cart?", "preview my cart"):
            self.assertEqual(planner.local(text).action, "view")

    def test_meal_descriptions_are_not_dish_names(self):
        for text, query, diet in (
            ("Get me a light Jain lunch", "light lunch", "jain"),
            ("A vegetarian dinner without dairy under 350", "dairy-free dinner", "veg"),
            ("Jain food, gluten free", "gluten free food", "jain"),
        ):
            proposal = planner.Plan(action="suggest", query=query, diet="nonveg")
            chosen = planner.reconcile(text, planner.local(text), proposal)
            self.assertEqual((chosen.action, chosen.query, chosen.diet), ("add", "", diet))
        text = "Show me Jain dinner options"
        chosen = planner.reconcile(text, planner.local(text), planner.Plan(action="add"))
        self.assertEqual(chosen.action, "suggest")

    def test_hinglish_filters_and_allergens(self):
        text = "Kuch teekha veg dikhao 300 ke andar, bina moongfali"
        proposal = planner.Plan(action="add", query="spicy veg food", budget=300)
        choice = planner.reconcile(text, planner.local(text), proposal)
        self.assertEqual((choice.action, choice.query, choice.max_price), ("suggest", "", 300))
        self.assertIsNone(choice.budget)
        self.assertIn("peanut", choice.allergens)
        self.assertEqual(choice.min_spice, 3)

    def test_edits_do_not_inherit_a_model_guessed_dish(self):
        text = "Swap the paneer for something less spicy"
        old = planner.Plan(query="paneer biryani", min_spice=4, target="it")
        choice = planner.reconcile(text, planner.local(text), old)
        self.assertEqual((choice.action, choice.target, choice.query), ("swap", "paneer", ""))
        self.assertEqual((choice.min_spice, choice.max_spice), (0, 1))
        text = "Make it two"
        choice = planner.reconcile(text, planner.local(text), old)
        self.assertEqual((choice.action, choice.target, choice.quantity), ("set", "", 2))

    def test_vague_or_invalid_requests_cannot_mutate_the_cart(self):
        with patch.object(config, "KEY", "fake"), patch.object(httpx, "AsyncClient") as client:
            for text in ("something nice", "order 0 dosas", "order 100 dosas",
                         "Dosa under ₹0", "pizza within 0 minutes"):
                choice, _ = asyncio.run(planner.plan(text, []))
                self.assertEqual(choice.action, "clarify", text)
            client.assert_not_called()
        self.assertEqual(planner.local("Under ₹300, order two dosas").quantity, 2)

    def test_fast_model_for_generic_request(self):
        def mock(req):
            if req.method == "GET":
                return httpx.Response(200, json={"models": [
                    {"name": "models/" + name, "supportedGenerationMethods": ["generateContent"]}
                    for name in ("gemini-3.8-flash", "gemini-3.5-flash-lite")
                ]})
            self.assertTrue(req.url.path.endswith("/gemini-3.5-flash-lite:generateContent"))
            options = json.loads(req.content)["generationConfig"]
            self.assertEqual(options["thinkingConfig"]["thinkingLevel"], "minimal")
            call = {
                "name": "propose_operation",
                "args": {"action": "add", "query": "spicy vegetarian food"},
            }
            return httpx.Response(200, json={
                "candidates": [{"content": {"parts": [{"functionCall": call}]}}]
            })

        real = httpx.AsyncClient
        with (
            patch.object(config, "KEY", "fake"),
            patch.object(config, "MODEL", "auto"),
            patch.object(planner, "_model", None),
            patch.object(httpx, "AsyncClient", lambda **kw: real(
                transport=httpx.MockTransport(mock), **kw
            )),
        ):
            choice, usage = asyncio.run(planner.plan(
                "Order something spicy under ₹300, no peanuts, I'm vegetarian", []
            ))
        self.assertEqual(usage["planner"], "gemini")
        self.assertEqual(choice.query, "")
        self.assertEqual(choice.diet, "veg")
        self.assertIn("peanut", choice.allergens)
        self.assertEqual(choice.budget, 300)
        self.assertGreaterEqual(choice.min_spice, 3)

    def test_provider_contract(self):
        def mock(req):
            if req.method == "GET":
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {
                                "name": "models/gemini-2.5-flash",
                                "supportedGenerationMethods": ["generateContent"],
                            }
                        ]
                    },
                )
            self.assertEqual(req.headers["x-goog-api-key"], "fake")
            return httpx.Response(
                200,
                json={
                    "usageMetadata": {"promptTokenCount": 21, "totalTokenCount": 30},
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {
                                        "functionCall": {
                                            "name": "propose_operation",
                                            "args": {
                                                "action": "add",
                                                "query": "pizza",
                                                "budget": 600,
                                            },
                                        }
                                    }
                                ]
                            }
                        }
                    ],
                },
            )

        real = httpx.AsyncClient
        with (
            patch.object(config, "KEY", "fake"),
            patch.object(config, "MODEL", "auto"),
            patch.object(planner, "_model", None),
            patch.object(
                httpx,
                "AsyncClient",
                lambda **kw: real(transport=httpx.MockTransport(mock), **kw),
            ),
        ):
            choice, usage = asyncio.run(
                planner.plan("Pizza under ₹300, no peanuts", [])
            )
            self.assertEqual(usage["planner"], "gemini")
            self.assertEqual(usage["output"], 9)
            self.assertEqual(choice.budget, 300)
            self.assertIn("peanut", choice.allergens)
            # A provider's budget field must not turn a menu price into a cart limit.
            menu, usage = asyncio.run(planner.plan("Show pizza options under ₹100", []))
            self.assertEqual(usage["planner"], "gemini")
            self.assertEqual(menu.action, "suggest")
            self.assertEqual(menu.max_price, 100)
            self.assertIsNone(menu.budget)

    def test_item_price_and_cart_budget(self):
        for message in ("give item under 100", "itme under ₹100", "show dishes below 100"):
            choice = planner.local(message)
            self.assertEqual(choice.action, "suggest")
            self.assertEqual(choice.max_price, 100)
            self.assertIsNone(choice.budget)
        for message in ("Show items under ₹100 total", "Order something under ₹100"):
            choice = planner.local(message)
            self.assertEqual(choice.budget, 100)
            self.assertIsNone(choice.max_price)

    def test_explicit_food(self):
        self.assertEqual(planner.local("Please order plain dosa").query, "plain dosa")
        self.assertEqual(
            planner.local("Order paneer tikka, no peanuts").query, "paneer tikka"
        )
        self.assertEqual(planner.local("within 30 minutes").max_eta, 30)
