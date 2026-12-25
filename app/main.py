import asyncio
import json
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import auth, commerce, config, group, seed
from .db import Rule, account
from .protocol import mcp, remote
from .schema import (
    Confirm,
    Credentials,
    Filters,
    Item,
    MenuVenue,
    PreviewInput,
    Profile,
    Signup,
    Turn,
)


@asynccontextmanager
async def lifespan(app):
    seed.load()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Genie", version="1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(config.ORIGINS),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(Rule)
async def policy_error(request, exc):
    code = {"AUTH": 401, "NOT_FOUND": 404, "CONFLICT": 409}.get(exc.code, 400)
    return JSONResponse({"detail": exc.message, "code": exc.code}, code)


def identity(request: Request):
    return auth.authenticate(request.headers.get("authorization"))


user = Depends(identity)

hits = defaultdict(deque)


async def throttle(request: Request):
    now = time.monotonic()
    key = (request.client.host, request.url.path)
    q = hits[key]
    while q and q[0] < now - 60:
        q.popleft()
    if len(q) >= (120 if key[1] in ("/api/eval/token", "/api/chat") else 20):
        raise HTTPException(429, "Too many requests. Try again in a minute.")
    q.append(now)


limited = [Depends(throttle)]


@app.get("/health")
def health():
    from sqlalchemy import func, select

    from .db import Dish, Restaurant, engine

    with engine.connect() as conn:
        return {
            "ok": True,
            "restaurants": conn.scalar(select(func.count()).select_from(Restaurant)),
            "dishes": conn.scalar(select(func.count()).select_from(Dish)),
            "planner": "gemini" if config.KEY else "local",
            "demo": conn.scalar(select(Dish.id).where(Dish.id == "R100-00")) is not None,
            "catalogue": "twiggy-v1" if conn.scalar(select(Dish.id).where(Dish.id == "D0001")) else "other",
            "eval": eval_enabled(),
        }


def eval_enabled():
    return config.env("EVAL_TOKEN_ENABLED", "true").lower() == "true"


@app.post("/api/eval/token", dependencies=limited)
def evaluation(profile: Profile):
    if not eval_enabled():
        raise HTTPException(404)
    return auth.register(profile)


@app.post("/api/auth/signup", dependencies=limited)
def signup(data: Signup):
    return auth.register(data.profile, data)


@app.post("/api/auth/login", dependencies=limited)
def login(data: Credentials):
    return auth.login(data)


@app.get("/api/profile")
def get_profile(uid=user):
    return auth.profile(uid)


@app.patch("/api/profile")
def set_profile(profile: Profile, uid=user):
    return auth.profile(uid, profile)


@app.get("/api/catalogue")
def catalogue(uid=user) -> list[MenuVenue]:
    return commerce.catalogue(uid)


@app.get("/api/restaurants")
def restaurants(filters: Filters = Query(), uid=user):
    return commerce.search(uid, filters)


@app.post("/api/restaurants/search")
def search(filters: Filters, uid=user):
    return commerce.search(uid, filters)


@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, uid=user):
    return commerce.menu(uid, restaurant_id)


@app.get("/api/cart")
def cart(uid=user):
    return commerce.view(uid)


@app.post("/api/cart/items")
def edit(item: Item, uid=user):
    return commerce.edit(uid, item)


@app.post("/api/orders/preview")
def preview(payload: PreviewInput | None = None, uid=user):
    return commerce.preview(uid, payload.acknowledgement_id if payload else None)


@app.post("/api/orders/place")
def place(payload: Confirm, uid=user):
    return commerce.place(uid, payload.confirmation_id)


@app.get("/api/orders")
def orders(uid=user):
    return commerce.history(uid)


@app.get("/api/orders/{oid}")
def order(oid: str, uid=user):
    return commerce.track(uid, oid)


@app.post("/api/orders/{oid}/cancel")
def cancel(oid: str, uid=user):
    return commerce.track(uid, oid, True)


def event(kind, data):
    return f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def stream(gen):
    return StreamingResponse(
        gen,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@app.get("/api/orders/{oid}/events")
async def follow(oid: str, uid=user):
    await run_in_threadpool(commerce.track, uid, oid)

    async def generate():
        while True:
            result = await run_in_threadpool(commerce.track, uid, oid)
            yield event("status", result.model_dump())
            if result.status in ("DELIVERED", "CANCELLED"):
                break
            await asyncio.sleep(1)

    return stream(generate())


@app.get("/api/chat")
def conversation(uid=user):
    from .agent import visible_offer

    with account(uid) as (_, u):
        messages = list(u.chat.get("messages", []))
        offer = u.chat.get("offer")
        if messages and offer and offer["version"] == u.version:
            messages[-1] = {**messages[-1], **visible_offer(offer)}
        return {"messages": messages}


@app.post("/api/chat", dependencies=limited)
async def chat(request: Request, turn: Turn, uid=user):
    from .agent import respond

    return stream(respond(uid, request.headers["authorization"], turn.message, event))


dist = config.ROOT / "web/dist"
if dist.exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/")
    def home():
        return FileResponse(dist / "index.html")

    @app.get("/mark.svg")
    def icon():
        return FileResponse(dist / "mark.svg")
else:

    @app.get("/")
    def home():
        return {
            "setup": "Build the web app with npm ci and npm run build inside web, then restart."
        }


@app.post("/api/group/invite")
def create_invite(uid=user):
    return group.invite(uid)


@app.delete("/api/group/invite")
def revoke_invite(uid=user):
    return group.invite(uid, True)


@app.post("/api/group/contribute", dependencies=limited)
def contribute(data: group.Contribution, uid=user):
    return group.contribute(uid, data)


app.mount("/", remote)
