"""A bounded agent. Gemini proposes an intent. Only this controller can call tools."""

import asyncio
import logging
import re
import time
from collections import Counter
from weakref import WeakValueDictionary

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from . import config, planner
from .db import account
from .schema import Limits

log = logging.getLogger("genie")
locks = WeakValueDictionary()
mcp_client = httpx.AsyncClient
YES = {
    "yes",
    "confirm",
    "confirm order",
    "yes please",
    "yes place it",
    "yes place the order",
    "place it",
    "haan",
    "ha",
    "han",
    "हाँ",
    "haan kar do",
    "haan confirm",
}
NO = {
    "no",
    "no thanks",
    "stop",
    "never mind",
    "nevermind",
    "nahi",
    "nahin",
    "cancel",
    "don't order",
    "do not order",
}


def load(uid):
    with account(uid) as (_, u):
        return u.chat, u.profile, u.version


def save(uid, state, profile):
    with account(uid, True) as (_, u):
        if u.profile == profile:
            u.chat = state


class Halt(Exception):
    pass


class Agent:
    def __init__(self, state, profile, emit):
        self.state = state
        self.profile = profile
        self.emit = emit
        self.trace = []
        self.usage = {"planner": "local", "input": 0, "output": 0}

    async def call(self, name, **args):
        start = time.monotonic()
        self.emit("tool_start", {"name": name})
        result = await self.session.call_tool(name, args)
        trace = {
            "name": name,
            "ms": round((time.monotonic() - start) * 1000),
            "ok": not result.isError,
        }
        self.trace.append(trace)
        self.emit("tool_end", trace)
        if result.isError:
            problem = result.content[0].text
            if " — " in problem:
                raise Halt(problem.split(" — ", 1)[1][:250])
            raise Halt(
                "I couldn't apply that change. Please check your cart and try again."
            )
        output = result.structuredContent
        if name in ("add_to_cart", "view_cart"):
            self.emit("cart", output)
        if name in ("track_order", "place_order", "cancel_order"):
            self.emit("order", output)
            self.state["order"] = output["order_id"]
        return output

    async def preview(self, ack=None):
        result = await self.call(
            "preview_order", **({"acknowledgement_id": ack} if ack else {})
        )
        self.state["pending"] = {
            k: result.pop(k)
            for k in ("confirmation_id", "acknowledgement_id", "expires_at", "version")
        }
        self.emit("preview", result)
        summary = ", ".join(f"{x['quantity']} × {x['name']}" for x in result["items"])
        total = f"₹{result['total']:g}"
        sentence = f"{summary} from {result['restaurant']} · {total} · about {result['eta']} min. Deliver to {result['address']}."
        if result["requires_extra_approval"]:
            return sentence + " This exceeds ₹2,000. Continue to the final review?"
        if self.state.get("hinglish"):
            return sentence + " Order place kar doon?"
        return sentence + " Shall I place the order?"

    async def run(self, text, version):
        key = text.lower().strip(" .!?\n")
        pending = self.state.pop("pending", None)
        hinglish = bool(
            re.search(
                r"\b(bhai|khana|kar do|mujhe|nahi|chahiye|dikhao|bina|haan|andar)\b",
                key,
            )
        )
        if hinglish:
            self.state["hinglish"] = True
        choices = self.state.pop("choices", [])
        limits = self.state.pop("choice_limits", {})
        if key in YES:
            if not pending:
                return "There’s no active preview. Would you like to review your cart first?"
            if pending["version"] != version or pending["expires_at"] <= time.time():
                return "That preview is out of date. Please review your cart again."
            if pending["acknowledgement_id"]:
                return await self.preview(pending["acknowledgement_id"])
            order = await self.call(
                "place_order", confirmation_id=pending["confirmation_id"]
            )
            await self.call("view_cart")
            return f"Order #{order['order_id'][-6:].upper()} placed. I'll keep the delivery tracker updated here."
        if key in NO or re.search(
            r"\b(do not|don't|never) (order|place|add|confirm)", key
        ):
            return "I stopped checkout. Your cart is unchanged."
        if re.search(
            r"\b(track|status|where is|where's|cancel (?:my|the|last|this|it|order))\b",
            key,
        ):
            found = re.search(r"\b[a-f\d]{24}\b", key)
            oid = found[0] if found else self.state.get("order")
            if not oid:
                orders = (await self.call("order_history"))["orders"]
                if not orders:
                    return "There are no orders to track yet."
                oid = orders[0]["order_id"]
            o = await self.call(
                "cancel_order" if key.startswith("cancel ") else "track_order",
                order_id=oid,
            )
            return (
                f"Order #{oid[-6:].upper()} is {o['status'].replace('_', ' ').lower()}."
            )
        pick = re.fullmatch(
            r"(?:add |option |choose )?(?:the )?(1|2|3|first|second|third)(?: one)?",
            key,
        )
        if choices and pick:
            ix = {"first": 0, "second": 1, "third": 2, "1": 0, "2": 1, "3": 2}[pick[1]]
            if ix >= len(choices):
                return "Which listed option would you like?"
            await self.call("add_to_cart", dish_id=choices[ix], constraints=limits,
                            quantity=self.state.pop("choice_quantity", 1))
            return await self.preview()
        prior = [
            x["text"] for x in self.state.get("messages", []) if x["role"] == "user"
        ]
        p, self.usage = await planner.plan(text, prior)
        if p.action == "clarify":
            return "What would you like to eat, or should I suggest something within your budget?"
        if p.action == "view":
            return await self.preview()
        if p.action == "usual":
            orders = [
                o
                for o in (await self.call("order_history"))["orders"]
                if o["status"] != "CANCELLED"
            ]
            if not orders:
                return "I don't have a past order yet. What would you like to try?"
            counts = Counter(
                item["dish_id"] for o in orders for item in o["cart"]["items"]
            )
            did = counts.most_common(1)[0][0]
            await self.call(
                "add_to_cart",
                dish_id=did,
                quantity=p.quantity,
                constraints=Limits(
                    **{k: getattr(p, k) for k in Limits.model_fields}
                ).model_dump(),
            )
            return (
                "Your most frequent dish is back in the cart. " + await self.preview()
            )
        cart = await self.call("view_cart")
        items = cart["items"]
        target = None
        constraints = Limits(
            **{k: getattr(p, k) for k in Limits.model_fields}
        ).model_dump()
        if p.action in ("set", "remove", "swap") and (p.action != "swap" or items):
            matches = [x for x in items if p.target.casefold() in x["name"].casefold()]
            if len(matches) != 1:
                return "Which dish in your cart should I change?"
            target = matches[0]
            if p.action != "swap":
                updated = await self.call(
                    "add_to_cart",
                    operation=p.action,
                    quantity=p.quantity,
                    dish_id=target["dish_id"],
                    constraints=constraints,
                )
                if not updated["items"]:
                    return "Your cart is now empty."
                return await self.preview()
            p.quantity = target["quantity"]
            if p.max_spice == 1:
                p.max_spice = min(1, max(0, target["spice_level"] - 1))
        if p.quantity > 50 or p.quantity < 1:
            return "How many servings would you like, between 1 and 50?"
        cap = (
            min(cart["budget"], p.budget or cart["budget"])
            - cart["total"]
            + (target["subtotal"] if target else 0)
        )
        if cap <= 0:
            return "There’s no room in your budget for another dish. Which item should I replace?"
        args = {
            **constraints,
            "query": p.query,
            "restaurant_name": p.restaurant,
            "min_rating": p.min_rating,
            "min_spice": p.min_spice,
            "max_spice": p.max_spice,
            "max_price": cap / p.quantity,
            "limit": 12,
        }
        if items and (not target or len(items) > 1):
            args["restaurant_id"] = cart["restaurant_id"]
        results = (await self.call("search_restaurants", **args))["restaurants"]
        options = []
        for r in results:
            for d in r["dishes"]:
                if target and d["dish_id"] == target["dish_id"]:
                    continue
                if p.diet == "nonveg" and d["diet"] != "nonveg":
                    continue
                if p.query and not any(
                    all(w in field.casefold() for w in p.query.casefold().split())
                    for field in (d["name"], r["cuisine"])
                ):
                    continue
                options.append({**d, "restaurant": r["name"], "cuisine": r["cuisine"]})
        options.sort(
            key=lambda d: (
                0 if target and d["restaurant_id"] == cart["restaurant_id"] else 1,
                -d["rating"],
                d["eta"],
                d["price"],
            )
        )
        if not options:
            if p.restaurant:
                return f"I couldn't find a safe match at {p.restaurant} in {self.profile['city']}. Should I try another restaurant?"
            if p.quantity > 1:
                return f"I couldn't find {p.quantity} servings within ₹{cap:g} and your other limits. Would you like a different dish or quantity?"
            if self.profile["allergens"] or p.allergens:
                return "I couldn't find a match within your allergy and other limits. Would you like a different dish?"
            return "I couldn't find a match within those limits. Would you like to try a different dish?"
        if not p.query and re.search(r"\b(lunch|dinner|meal)\b", key):
            options.sort(key=lambda d: d["cuisine"].casefold() in {"desserts", "street food"})
        if p.action == "suggest":
            # Prefer common meal-time dishes only when the user did not name a dish.
            hour = time.gmtime(time.time() + 19800).tm_hour
            favourite = (
                "dosa|uttapam|idli"
                if hour < 11
                else "thali|biryani|rice"
                if hour < 16
                else "roll|chaat|momos"
                if hour < 19
                else "paneer|biryani|pizza"
            )
            if not p.query:
                options.sort(key=lambda d: not re.search(favourite, d["name"], re.I))
            shown = options[:3]
            self.emit("options", shown)
            self.state.update(
                choices=[x["dish_id"] for x in shown], choice_limits=constraints,
                choice_quantity=p.quantity,
            )
            return (
                "  ".join(
                    f"{i}. {d['name']} · ₹{d['price']:g} · {d['eta']} min."
                    for i, d in enumerate(shown, 1)
                )
                + " Which one would you like?"
            )
        chosen = options[0]
        edit = (
            {"operation": "swap", "replace_dish_id": target["dish_id"]}
            if target
            else {}
        )
        await self.call(
            "add_to_cart",
            dish_id=chosen["dish_id"],
            quantity=p.quantity,
            constraints=constraints,
            **edit,
        )
        return await self.preview()


async def produce(uid, header, text, emit):
    lock = locks.setdefault(uid, asyncio.Lock())
    async with lock:
        state, profile, version = await asyncio.to_thread(load, uid)
        agent = Agent(state, profile, emit)
        try:
            async with (
                mcp_client(
                    headers={"Authorization": header}, trust_env=False, timeout=30
                ) as h,
                streamable_http_client(config.MCP_URL, http_client=h) as (r, w, _),
                ClientSession(r, w) as session,
            ):
                await session.initialize()
                agent.session = session
                try:
                    answer = await agent.run(text, version)
                except Halt as e:
                    answer = str(e)
        except Exception:
            log.exception("Agent failed")
            state.pop("pending", None)
            answer = "I lost the connection. Check your cart and order history before retrying."
            emit("error", {"message": answer})
        state["messages"] = (
            state.get("messages", [])
            + [
                {"role": "user", "text": text},
                {"role": "assistant", "text": answer, "trace": agent.trace},
            ]
        )[-40:]
        await asyncio.to_thread(save, uid, state, profile)
        emit("usage", agent.usage)
        for token in re.findall(r"\S+\s*", answer):
            emit("delta", {"text": token})
            await asyncio.sleep(0.008)
        emit("done", {"awaiting_confirmation": bool(state.get("pending"))})


async def respond(uid, header, text, event):
    queue = asyncio.Queue()

    def emit(kind, data):
        queue.put_nowait(event(kind, data))

    async def worker():
        try:
            await produce(uid, header, text, emit)
        except Exception:
            log.exception("Stream failure")
            emit(
                "error",
                {"message": "Unable to finish this turn. Check your connection."},
            )
        finally:
            queue.put_nowait(None)

    task = asyncio.create_task(worker())
    try:
        while (message := await queue.get()) is not None:
            yield message
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
