"""The only path for both REST and MCP commerce operations."""

import hashlib
import json
import secrets
import time
from collections import defaultdict

from sqlalchemy import select

from . import config
from .db import Approval, Dish, Invite, Order, Restaurant, Rule, account
from .policy import (
    budget,
    cents,
    check_food,
    city_key,
    combine,
    distance,
    eta,
    open_now,
)
from .schema import MenuVenue, Cart, Filters, History, Limits, Place, Preview, Receipt, Results


def area(db, profile):
    city = city_key(profile["city"])
    places = {
        r.id: r.data for r in db.scalars(select(Restaurant)) if city_key(r.city) == city
    }
    if not places:
        return {}, (0, 0)
    centre = tuple(
        sum(p[key] for p in places.values()) / len(places) for key in ("lat", "lon")
    )
    return places, centre


def search(uid, f):
    with account(uid) as (db, u):
        profile = u.profile
        if f.city and city_key(f.city) != city_key(profile["city"]):
            raise Rule("CITY", "Update your delivery city first.")
        limits = combine(u.limits, f)
        if f.veg:
            limits = combine(limits, Limits(diet="veg"))
        venues, centre = area(db, profile)
        venues = {
            rid: r
            for rid, r in venues.items()
            if (not f.restaurant_id or rid == f.restaurant_id)
            and (not f.restaurant_name or f.restaurant_name.casefold() == r["name"].casefold())
            and f.cuisine.casefold() in r["cuisine"].casefold()
            and r["rating"] >= f.min_rating
            and (f.include_closed or open_now(r))
        }
        if not venues:
            return Results(restaurants=[])
        cap = min(budget(profile, limits), f.max_price or 1e6)
        matches = defaultdict(list)
        distances = {k: distance(r, profile, centre) for k, r in venues.items()}
        words = f.query.casefold().split()
        for row in db.scalars(select(Dish).where(Dish.restaurant_id.in_(venues))):
            d = row.data
            rid = row.restaurant_id
            r = venues[rid]
            if not f.min_spice <= d["spice_level"] <= f.max_spice or d["price"] > cap:
                continue
            if words:
                # A dish and a venue must not supply half a food phrase each.
                fields = (d["name"], r["cuisine"], r["name"])
                if not any(all(w in field.casefold() for w in words) for field in fields):
                    continue
            minutes = eta(d, distances[rid])
            try:
                check_food(profile, d, limits, minutes)
            except Rule:
                continue
            matches[rid].append(dict(d, eta=minutes, rating=r["rating"]))
        result = []
        dish_limit = f.dishes_per_restaurant or (100 if f.restaurant_id else 3)
        for rid, items in matches.items():
            r = venues[rid]
            items.sort(key=lambda x: (x["eta"], x["price"], x["dish_id"]))
            result.append(
                Place(
                    **{
                        k: r[k]
                        for k in ("restaurant_id", "name", "city", "cuisine", "rating")
                    },
                    is_open=open_now(r),
                    distance_km=round(distances[rid], 2),
                    dishes=items[:dish_limit],
                )
            )
        result.sort(key=lambda x: (-x.rating, x.dishes[0].eta, x.restaurant_id))
        return Results(restaurants=result[: f.limit])


def catalogue(uid) -> list[MenuVenue]:
    """Read-only city catalogue for browsing. MCP search stays filtered."""
    with account(uid) as (db, u):
        places, centre = area(db, u.profile)
        limits = Limits(**u.limits)
        cart = snapshot(db, u, strict=False)
        remaining = cents(cart.budget) - cents(cart.total)
        by_venue = defaultdict(list)
        for row in db.scalars(select(Dish).where(Dish.restaurant_id.in_(places)).order_by(Dish.id)):
            by_venue[row.restaurant_id].append(row.data)
        result = []
        for rid, r in places.items():
            km = distance(r, u.profile, centre)
            opened = open_now(r)
            dishes = []
            for d in by_venue[rid]:
                minutes = eta(d, km)
                reason = None
                try:
                    check_food(u.profile, d, limits, minutes)
                except Rule as exc:
                    reason = exc.message
                if not reason:
                    if not opened:
                        reason = "Restaurant closed"
                    elif cart.restaurant_id and cart.restaurant_id != rid:
                        reason = "Your cart is from another restaurant"
                    elif cart.issue:
                        reason = cart.issue
                    elif cents(d["price"]) > remaining:
                        reason = "Over remaining budget"
                    elif u.cart.get(d["dish_id"], 0) >= 50:
                        reason = "Serving limit reached"
                dishes.append(dict(d, eta=minutes, rating=r["rating"], blocked_reason=reason))
            result.append(MenuVenue(
                restaurant_id=rid, name=r["name"], city=r["city"], cuisine=r["cuisine"],
                rating=r["rating"], is_open=opened, distance_km=round(km, 2), dishes=dishes,
            ))
        return sorted(result, key=lambda v: (not v.is_open, -v.rating, v.name))


def menu(uid, restaurant_id, query=""):
    return search(
        uid, Filters(restaurant_id=restaurant_id, query=query, include_closed=True)
    )


def snapshot(db, u, strict=True):
    items = []
    total = minutes = 0
    rid = name = issue = None
    limits = Limits(**u.limits)
    p = u.profile
    cap = budget(p, limits)

    def problem(err):
        nonlocal issue
        if strict:
            raise err
        issue = issue or str(err)

    if u.cart:
        places, centre = area(db, p)
        for did, quantity in sorted(u.cart.items()):
            row = db.get(Dish, did)
            if not row:
                raise Rule("NOT_FOUND", "Dish not found.")
            d = row.data
            if rid and rid != row.restaurant_id:
                raise Rule("RESTAURANT", "Choose dishes from one restaurant per order.")
            rid = row.restaurant_id
            r = places.get(rid)
            if not r:
                raise Rule("CITY", "This restaurant does not serve your city.")
            name = r["name"]
            if not open_now(r):
                problem(Rule("CLOSED", "The restaurant is closed."))
            delay = eta(d, distance(r, p, centre))
            try:
                check_food(p, d, limits, delay)
            except Rule as e:
                problem(e)
            minutes = max(minutes, delay)
            subtotal = cents(d["price"]) * quantity
            total += subtotal
            items.append(
                dict(
                    d,
                    quantity=quantity,
                    subtotal=subtotal / 100,
                    eta=delay,
                    rating=r["rating"],
                )
            )
    if total > cents(cap):
        problem(
            Rule(
                "BUDGET",
                f"₹{total / 100:g} exceeds your ₹{cap:g} limit. Choose a smaller quantity or a cheaper dish.",
            )
        )
    return Cart(
        items=items,
        restaurant_id=rid,
        restaurant=name,
        total=total / 100,
        eta=minutes,
        version=u.version,
        budget=cap,
        address=p["address"] or p["city"],
        issue=issue,
    )


def view(uid):
    with account(uid) as (db, u):
        return snapshot(db, u, False)


def edit(uid, item):
    with account(uid, True) as (db, u):
        return apply_edit(db, u, item)


def apply_edit(db, u, item):
    cart = dict(u.cart)
    did = item.dish_id
    removing = item.operation == "remove" or (
        item.operation == "set" and item.quantity == 0
    )
    if removing:
        if did not in cart:
            raise Rule("NOT_FOUND", "That dish is not in your cart.")
        del cart[did]
    else:
        if item.operation == "swap":
            if item.replace_dish_id not in cart:
                raise Rule("NOT_FOUND", "Select an existing dish to replace.")
            del cart[item.replace_dish_id]
        qty = item.quantity + (cart.get(did, 0) if item.operation != "set" else 0)
        if not 1 <= qty <= 50 or not item.quantity:
            raise Rule("QUANTITY", "Choose 1–50 servings.")
        cart[did] = qty
    u.cart = cart
    u.limits = combine(u.limits, item.constraints).model_dump() if cart else {}
    u.version += 1
    result = snapshot(db, u, strict=not removing)
    invite = db.get(Invite, u.id)
    if invite and result.restaurant_id != invite.restaurant_id:
        db.delete(invite)
    return result


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def binding(cart):
    return digest(json.dumps(cart.model_dump(), sort_keys=True, separators=(",", ":")))


def verify(db, user, cart, token, challenge=False):
    a = db.get(Approval, digest(token))
    if not a or a.owner != user.id or a.used or a.challenge != challenge:
        raise Rule("INVALID_CONFIRMATION", "Preview the cart and confirm again.")
    if a.expires <= time.time():
        raise Rule("EXPIRED", "Your preview expired. Preview again.")
    if a.snapshot != binding(cart):
        raise Rule("CHANGED", "The cart or delivery details changed. Preview again.")
    a.used = True


def preview(uid, acknowledgement_id=None):
    with account(uid, True) as (db, u):
        cart = snapshot(db, u)
        if not cart.items:
            raise Rule("EMPTY", "Your cart is empty.")
        high = cents(cart.total) > 200000
        if acknowledgement_id:
            verify(db, u, cart, acknowledgement_id, True)
        challenge = high and not acknowledgement_id
        token = secrets.token_urlsafe(32)
        expires = time.time() + config.TTL
        db.add(
            Approval(
                digest=digest(token),
                owner=uid,
                snapshot=binding(cart),
                expires=expires,
                challenge=challenge,
            )
        )
        return Preview(
            **cart.model_dump(),
            requires_extra_approval=challenge,
            expires_at=expires,
            confirmation_id=None if challenge else token,
            acknowledgement_id=token if challenge else None,
        )


STAGES = [
    (0, "PLACED"),
    (0.10, "ACCEPTED"),
    (0.25, "PREPARING"),
    (0.62, "OUT_FOR_DELIVERY"),
    (1, "DELIVERED"),
]


def receipt(order):
    elapsed = max(0, time.time() - order.created)
    status = next(s for t, s in reversed(STAGES) if elapsed >= t * config.SIM_SECONDS)
    if order.cancelled:
        status = "CANCELLED"
    return Receipt(
        order_id=order.id,
        cart=order.details,
        placed_at=order.created,
        status=status,
        cancellable=status in ["PLACED", "ACCEPTED"],
        seconds_left=0
        if order.cancelled
        else max(0, config.SIM_SECONDS - int(elapsed)),
    )


def place(uid, confirmation_id):
    with account(uid, True) as (db, u):
        cart = snapshot(db, u)
        verify(db, u, cart, confirmation_id)
        if not cart.items:
            raise Rule("EMPTY", "Your cart is empty.")
        order = Order(owner=u.id, details=cart.model_dump())
        db.add(order)
        invite = db.get(Invite, u.id)
        if invite:
            db.delete(invite)
        u.cart = {}
        u.limits = {}
        u.version += 1
        db.flush()
        return receipt(order)


def track(uid, order_id, cancel=False):
    with account(uid, cancel) as (db, u):
        order = db.scalar(
            select(Order).where(Order.id == order_id, Order.owner == u.id)
        )
        if not order:
            raise Rule("NOT_FOUND", "Order not found.")
        if cancel:
            if not receipt(order).cancellable:
                raise Rule(
                    "TOO_LATE", "Cancellation is allowed only before preparation."
                )
            order.cancelled = True
        return receipt(order)


def history(uid):
    with account(uid) as (db, u):
        rows = db.scalars(
            select(Order)
            .where(Order.owner == u.id)
            .order_by(Order.created.desc())
            .limit(20)
        )
        return History(orders=[receipt(o) for o in rows])
