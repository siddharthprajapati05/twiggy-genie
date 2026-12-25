"""Streamable HTTP tools. Identity comes exclusively from authenticated request headers."""

from contextvars import ContextVar
from typing import Literal
from urllib.parse import urlparse

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from . import commerce as shop
from . import config
from .auth import authenticate
from .db import Rule
from .schema import (
    Cart,
    Diet,
    Filters,
    History,
    Item,
    Limits,
    Preview,
    Receipt,
    Results,
    Text,
)

current = ContextVar("mcp_principal")
hosts = list(
    {urlparse(x).netloc for x in config.ORIGINS} | {"localhost:*", "127.0.0.1:*"}
)
mcp = FastMCP(
    "Twiggy Genie",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/mcp",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=list(config.ORIGINS),
    ),
)


class Authenticated:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        try:
            uid = authenticate(Headers(scope=scope).get("authorization"))
        except Rule as e:
            return await JSONResponse(
                {"detail": e.message}, 401, headers={"WWW-Authenticate": "Bearer"}
            )(scope, receive, send)
        previous = current.set(uid)
        try:
            await self.app(scope, receive, send)
        finally:
            current.reset(previous)


@mcp.tool()
def search_restaurants(
    query: str = "",
    city: str = "",
    cuisine: str = "",
    restaurant_name: str = "",
    veg: bool = False,
    diet: Diet | None = None,
    allergens: list[str] | None = None,
    budget: float | None = None,
    max_price: float | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    min_spice: int = 0,
    max_spice: int = 5,
    limit: int = 10,
    restaurant_id: str | None = None,
    dishes_per_restaurant: int | None = None,
) -> Results:
    """Search open restaurants and safe dishes. Rupees, minutes, spice 0–5. Supply any extra constraints again when adding."""
    args = locals().copy()
    args["allergens"] = allergens or []
    return shop.search(current.get(), Filters(**args))


@mcp.tool()
def get_menu(restaurant_id: Text, query: str = "") -> Results:
    """Get a restaurant's compatible dishes and current open flag."""
    return shop.menu(current.get(), restaurant_id, query)


@mcp.tool()
def add_to_cart(
    dish_id: Text,
    quantity: int = 1,
    operation: Literal["add", "set", "remove", "swap"] = "add",
    replace_dish_id: str | None = None,
    constraints: Limits | None = None,
) -> Cart:
    """Add or edit a dish. Set uses absolute quantity. Swap replaces replace_dish_id atomically. Pass all explicit order limits in constraints."""
    return shop.edit(current.get(), Item(**locals()))


@mcp.tool()
def view_cart() -> Cart:
    """Read the authenticated user's current cart."""
    return shop.view(current.get())


@mcp.tool()
def preview_order(acknowledgement_id: Text | None = None) -> Preview:
    """Show this preview and wait for explicit approval. Above ₹2,000 first request acknowledgement, then pass its id here and ask again."""
    return shop.preview(current.get(), acknowledgement_id)


@mcp.tool()
def place_order(confirmation_id: Text) -> Receipt:
    """Only after explicit user approval of the latest preview, consume its unexpired confirmation id."""
    return shop.place(current.get(), confirmation_id)


@mcp.tool()
def track_order(order_id: Text) -> Receipt:
    """Read one of the authenticated user's orders."""
    return shop.track(current.get(), order_id)


@mcp.tool()
def cancel_order(order_id: Text) -> Receipt:
    """Cancel an owned order before preparation begins."""
    return shop.track(current.get(), order_id, True)


@mcp.tool()
def order_history() -> History:
    """List the latest 20 orders, newest first, to resolve tracking or repeat requests."""
    return shop.history(current.get())


remote = Authenticated(mcp.streamable_http_app())
