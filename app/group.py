"""An expiring link grants add-only access at a single kitchen. No profile, cart or receipt access."""

import secrets
import time
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .commerce import apply_edit, digest, snapshot
from .db import Dish, Invite, Rule, User, account, engine
from .policy import cents, check_food
from .schema import Item, Limits, Schema, Text


class Contribution(Schema):
    code: Text
    dish_id: Optional[Text] = None


def invite(uid, revoke=False):
    with account(uid, True) as (db, u):
        old = db.get(Invite, uid)
        if old:
            db.delete(old)
            db.flush()
        if revoke:
            return {"revoked": True}
        cart = snapshot(db, u)
        if not cart.items:
            raise Rule("EMPTY", "Start with one dish before inviting friends.")
        code = secrets.token_urlsafe(32)
        db.add(
            Invite(
                owner=uid,
                digest=digest(code),
                restaurant_id=cart.restaurant_id,
                expires=time.time() + 1800,
            )
        )
        return {"code": code, "expires_in": 1800}


def contribute(uid, request):
    key = digest(request.code)
    with Session(engine) as db:
        host = db.scalar(select(Invite.owner).where(Invite.digest == key))
    expired = Rule("INVITE", "This invitation is no longer active.")
    if not host:
        raise expired
    with account(host, True) as (db, u):
        grant = db.get(Invite, host)
        if not grant or grant.digest != key or grant.expires < time.time():
            raise expired
        cart = snapshot(db, u)
        if cart.restaurant_id != grant.restaurant_id:
            raise expired
        guest = db.get(User, uid)
        if not guest:
            raise expired
        available = []
        for row in db.scalars(
            select(Dish).where(Dish.restaurant_id == cart.restaurant_id)
        ):
            d = row.data
            if (
                cents(d["price"]) + cents(cart.total) > cents(cart.budget)
                or d["price"] > guest.profile["budget"]
            ):
                continue
            minutes = cart.eta - max(x.prep_time for x in cart.items) + d["prep_time"]
            try:
                check_food(guest.profile, d, Limits(), minutes)
                check_food(u.profile, d, Limits(**u.limits), minutes)
            except Rule:
                continue
            available.append(
                {
                    k: d[k]
                    for k in (
                        "dish_id",
                        "name",
                        "price",
                        "allergens",
                        "diet",
                        "spice_level",
                        "jain_friendly",
                    )
                }
                | {"eta": minutes}
            )
        if not request.dish_id:
            return {"restaurant": cart.restaurant, "dishes": available}
        if request.dish_id not in [x["dish_id"] for x in available]:
            raise Rule(
                "RESTRICTED", "This contribution is unavailable or exceeds a limit."
            )
        apply_edit(db, u, Item(dish_id=request.dish_id))
        return {"added": True}
