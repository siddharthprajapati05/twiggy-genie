import time

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import SECRET, env
from .db import Invite, Rule, User, account, engine

hasher = PasswordHasher()


def mint(uid):
    now = int(time.time())
    return {
        "token": jwt.encode(
            {
                "sub": uid,
                "iat": now,
                "exp": now + 60 * int(env("TOKEN_MINUTES", "1440")),
                "aud": "twiggy",
            },
            SECRET,
            algorithm="HS256",
        )
    }


def authenticate(header):
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() != "bearer":
        raise Rule("AUTH", "A bearer token is required.")
    try:
        return jwt.decode(
            token,
            SECRET,
            algorithms=["HS256"],
            audience="twiggy",
            options={"require": ["exp", "sub"]},
        )["sub"]
    except jwt.InvalidTokenError:
        raise Rule("AUTH", "Sign in again. Your session is invalid or expired.")


def register(profile, credentials=None):
    try:
        with Session(engine) as db, db.begin():
            user = User(profile=profile.model_dump())
            if credentials:
                user.email = credentials.email.casefold()
                user.password = hasher.hash(credentials.password)
            db.add(user)
            db.flush()
            return mint(user.id)
    except IntegrityError:
        raise Rule("CONFLICT", "That email is already registered.")


def login(payload):
    with Session(engine) as db:
        u = db.scalar(select(User).where(User.email == payload.email.casefold()))
        try:
            if u and hasher.verify(u.password, payload.password):
                return mint(u.id)
        except VerifyMismatchError:
            pass
    raise Rule("AUTH", "Incorrect email or password.")


def profile(uid, new=None):
    with account(uid, new is not None) as (db, u):
        if new is not None:
            invite = db.get(Invite, u.id)
            if invite:
                db.delete(invite)
            u.profile = new.model_dump()
            u.version += 1
            u.cart = {}
            u.limits = {}
            u.chat = {}
        return u.profile
