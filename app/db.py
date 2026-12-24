"""Persistent aggregates. Lock a user's row before cart, profile or order writes."""

import secrets
import time
from contextlib import contextmanager

from sqlalchemy import (
    JSON,
    Float,
    ForeignKey,
    String,
    create_engine,
    event,
    update,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session
from sqlalchemy.orm import mapped_column as col

from .config import DB_URL

engine = create_engine(
    DB_URL,
    pool_pre_ping=True,
    **(
        {"connect_args": {"check_same_thread": False, "timeout": 20}}
        if DB_URL.startswith("sqlite")
        else {}
    ),
)
if engine.dialect.name == "sqlite":

    @event.listens_for(engine, "connect")
    def setup(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")


class Rule(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(f"{code} — {message}")


def ident():
    return secrets.token_hex(12)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = col(primary_key=True, default=ident)
    email: Mapped[str | None] = col(unique=True)
    password: Mapped[str | None]
    profile: Mapped[dict] = col(JSON)
    version: Mapped[int] = col(default=0)
    cart: Mapped[dict] = col(JSON, default=dict)
    limits: Mapped[dict] = col(JSON, default=dict)
    chat: Mapped[dict] = col(JSON, default=dict)


class Restaurant(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = col(primary_key=True)
    city: Mapped[str] = col(index=True)
    data: Mapped[dict] = col(JSON)


class Dish(Base):
    __tablename__ = "dishes"
    id: Mapped[str] = col(primary_key=True)
    restaurant_id: Mapped[str] = col(ForeignKey("restaurants.id"), index=True)
    data: Mapped[dict] = col(JSON)


class Approval(Base):
    __tablename__ = "approvals"
    digest: Mapped[str] = col(String(64), primary_key=True)
    owner: Mapped[str] = col(ForeignKey("users.id"), index=True)
    snapshot: Mapped[str]
    expires: Mapped[float] = col(Float)
    challenge: Mapped[bool]
    used: Mapped[bool] = col(default=False)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[str] = col(primary_key=True, default=ident)
    owner: Mapped[str] = col(ForeignKey("users.id"), index=True)
    details: Mapped[dict] = col(JSON)
    created: Mapped[float] = col(Float, default=time.time)
    cancelled: Mapped[bool] = col(default=False)


@contextmanager
def account(uid, write=False):
    with Session(engine) as db, db.begin():
        # Also obtains SQLite's writer lock before reading the cart, avoiding lost updates.
        if write:
            db.execute(update(User).where(User.id == uid).values(version=User.version))
        user = db.get(User, uid)
        if user is None:
            raise Rule("NO_USER", "Please sign in again.")
        yield db, user


class Invite(Base):
    __tablename__ = "invites"
    owner: Mapped[str] = col(ForeignKey("users.id"), primary_key=True)
    digest: Mapped[str] = col(String(64), unique=True)
    restaurant_id: Mapped[str]
    expires: Mapped[float] = col(Float)
