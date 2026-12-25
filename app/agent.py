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
DONE_SHOPPING = {
    "no", "no thanks", "no, thanks", "no, review cart", "no more", "nothing else",
    "that's all", "thats all", "done", "nahi", "nahin",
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


def distinct_dishes(dishes, existing=()):
    """Keep the first ranked match for each dish, ignoring size variants."""
    def name(dish):
        return re.sub(r"\s*\([^)]*\)$", "", dish["name"].casefold())

    seen = {name(dish) for dish in existing}
    unique = []
    for dish in dishes:
        key = name(dish)
        if key not in seen:
            unique.append(dish)
            seen.add(key)
    return unique


def visible_offer(offer):
    """Use the same numbered choices for the stream, reload and selection."""
    size = 6 if offer["phase"] == "browse" else 3
    dishes = offer["options"]
    page = offer.get("page", 1)
    return {
        "options": dishes[(page - 1) * size : page * size],
        "selection": {
            "phase": offer["phase"], "version": offer["version"],
            "max_price": offer.get("max_price"),
            "page": page, "pages": max(1, (len(dishes) + size - 1) // size),
        },
    }


def browse_key(key):
    key = re.sub(r"^(?:give me|show me|suggest)\s+", "", key)
    return re.sub(r"\b(?:items?|itmes?)\b", "items", key).replace("₹", "")


class Agent:
    def __init__(self, state, profile, emit):
        self.state = state
        self.profile = profile
        self.emit = emit
        self.trace = []
        self.item_limit = None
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
        self.state.pop("shopping", None)
        self.state.pop("offer", None)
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

    def show_offer(self, offer):
        self.state["offer"] = offer
        visible = visible_offer(offer)
        dishes = visible["options"]
        if dishes:
            self.emit("options", dishes)
        self.emit("selection", visible["selection"])
        return dishes

    def offer(self, cart, dishes, limits=None, quantity=1, phase="browse", request=None):
        return self.show_offer({
            "options": dishes, "version": cart["version"], "phase": phase,
            "limits": limits or {}, "quantity": quantity, "request": request,
            "max_price": self.item_limit,
        })

    @staticmethod
    def describe_options(dishes):
        return "  ".join(
            f"{i}. {d['name']} · ₹{d['price']:g} · {d['eta']} min."
            for i, d in enumerate(dishes, 1)
        ) + " Which one would you like?"

    async def anything_else(self, cart, added=None, choosing=False):
        self.state["shopping"] = True
        remaining = round(cart["budget"] - cart["total"], 2)
        suggestions = []
        if remaining > 0 and not cart["issue"]:
            results = await self.call(
                "search_restaurants", restaurant_id=cart["restaurant_id"],
                max_price=min(remaining, self.item_limit or remaining),
            )
            dishes = [d for r in results["restaurants"] for d in r["dishes"]]
            dishes.sort(key=lambda d: ("pani puri" not in d["name"].casefold(), d["price"]))
            suggestions = distinct_dishes(dishes, cart["items"])
        shown = self.offer(cart, suggestions, phase="choose" if choosing else "more")
        summary = f"Cart total ₹{cart['total']:g}."
        if added:
            name = next(d["name"] for d in cart["items"] if d["dish_id"] == added)
            summary = f"Added {name}. " + summary
        if choosing:
            if suggestions:
                limit = f" up to ₹{self.item_limit:g} each" if self.item_limit else ""
                return f"More from {cart['restaurant']}{limit}. " + self.describe_options(shown)
            if self.item_limit and self.item_limit < remaining:
                return (
                    f"No other dishes at {cart['restaurant']} fit ₹{self.item_limit:g} each. "
                    f"You have ₹{remaining:g} left for the order. Try a higher item price or say “no” to review."
                )
            return f"No new dishes fit your remaining ₹{remaining:g}. You can change a quantity or say “no” to review your cart."
        if not suggestions:
            summary += " No new dishes fit this cart right now."
        return summary + " Anything else?"

    async def run(self, text, version):
        key = text.lower().strip(" .!?\n")
        if re.fullmatch(r"yess+", key):
            key = "yes"
        pending = self.state.pop("pending", None)
        hinglish = bool(
            re.search(
                r"\b(bhai|khana|kar do|mujhe|nahi|chahiye|dikhao|bina|haan|andar)\b",
                key,
            )
        )
        if hinglish:
            self.state["hinglish"] = True
        offer = self.state.pop("offer", {})
        shopping = self.state.get("shopping", False)
        if offer.get("version") == version:
            self.item_limit = offer.get("max_price")
        previous = key in {"previous", "back", "previous options", "previous page"}
        more = re.fullmatch(
            r"(?:show (?:me )?|give me )?(?:more|next|other|different|change|another)"
            r"(?: (?:the )?(?:options|choices|items?|itmes?|dishes|suggestions|page))?"
            r"|something else|what else|aur dikhao", key,
        )
        repeated = offer.get("request") == browse_key(key)
        if previous or more or repeated:
            if not offer or offer["version"] != version or not offer["options"]:
                return "What would you like me to search for?"
            selection = visible_offer(offer)["selection"]
            pages = selection["pages"]
            if pages == 1:
                self.show_offer(offer)
                return "These are the only matches. Would you like to try a different dish?"
            page = selection["page"] + (-1 if previous else 1)
            offer["page"] = (page - 1) % pages + 1
            return self.describe_options(self.show_offer(offer))
        if shopping and key in DONE_SHOPPING:
            return await self.preview()
        if shopping and (key in YES or key == "yes, add more"):
            cart = await self.call("view_cart")
            if not cart["items"]:
                self.state.pop("shopping", None)
                return "Your cart is empty. What would you like to eat?"
            return await self.anything_else(cart, choosing=True)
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
            self.state.pop("shopping", None)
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
            r"(?:add |option |choose )?(?:the )?([1-6]|first|second|third|fourth|fifth|sixth)(?: one)?",
            key,
        )
        if pick:
            if not offer or offer["version"] != version:
                return "Those options are out of date. Ask for fresh suggestions."
            choices = visible_offer(offer)["options"]
            ordinals = ("first", "second", "third", "fourth", "fifth", "sixth")
            ix = int(pick[1]) - 1 if pick[1].isdigit() else ordinals.index(pick[1])
            if ix >= len(choices):
                self.show_offer(offer)
                return "Which listed option would you like?"
            dish_id = choices[ix]["dish_id"]
            cart = await self.call("add_to_cart", dish_id=dish_id,
                                   constraints=offer["limits"], quantity=offer["quantity"])
            return await self.anything_else(cart, dish_id)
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
            updated = await self.call(
                "add_to_cart",
                dish_id=did,
                quantity=p.quantity,
                constraints=Limits(
                    **{k: getattr(p, k) for k in Limits.model_fields}
                ).model_dump(),
            )
            if shopping:
                return await self.anything_else(updated, did)
            return (
                "Your most frequent dish is back in the cart. " + await self.preview()
            )
        cart = await self.call("view_cart")
        items = cart["items"]
        target = None
        constraints = Limits(
            **{k: getattr(p, k) for k in Limits.model_fields}
        ).model_dump()
        if p.action in ("set", "remove", "swap"):
            if not items:
                return "Your cart is empty. Which dish would you like to add?"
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
                    self.state.pop("shopping", None)
                    return "Your cart is now empty."
                if shopping:
                    return await self.anything_else(updated)
                return await self.preview()
            p.quantity = target["quantity"]
            if re.search(r"\b(less spicy|milder|kam teekha|kam spicy)\b", key):
                if target["spice_level"] == 0:
                    return "That dish already has the lowest spice level. Would you like a different mild dish?"
                p.max_spice = min(p.max_spice, target["spice_level"] - 1)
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
        if target:
            # The fastest three dishes can all be variants of the current dish.
            args.update(limit=100, dishes_per_restaurant=100)
        if p.action == "suggest":
            self.item_limit = p.max_price
            if self.item_limit:
                args["max_price"] = min(args["max_price"], self.item_limit)
            args.update(limit=100, dishes_per_restaurant=100)
        results = (await self.call("search_restaurants", **args))["restaurants"]
        options = []
        for r in results:
            for d in r["dishes"]:
                if target and d["dish_id"] == target["dish_id"]:
                    continue
                if p.diet == "nonveg" and d["diet"] != "nonveg":
                    continue
                if p.query and not any(
                    all(re.search(r"\b" + re.escape(w) + r"s?\b", field.casefold())
                        for w in p.query.casefold().split())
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
            shown = self.offer(
                cart, distinct_dishes(options), constraints, p.quantity,
                "choose" if shopping else "browse", browse_key(key),
            )
            return self.describe_options(shown)
        chosen = options[0]
        edit = (
            {"operation": "swap", "replace_dish_id": target["dish_id"]}
            if target
            else {}
        )
        updated = await self.call(
            "add_to_cart",
            dish_id=chosen["dish_id"],
            quantity=p.quantity,
            constraints=constraints,
            **edit,
        )
        if shopping or re.match(r"^(?:please )?add\b", key):
            return await self.anything_else(updated, chosen["dish_id"])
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
