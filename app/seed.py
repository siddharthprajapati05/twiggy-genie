"""Import paired JSON or CSV files. Free-form catalogue descriptions never enter tool results."""

import csv
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import DATA
from .db import Base, Dish, Restaurant, User, engine


def rows(folder, name):
    path = folder / (name + ".json")
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, list) else data[name]
    with (folder / (name + ".csv")).open(encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def pick(row, *keys, default=None):
    return next((row[k] for k in keys if row.get(k) not in ("", None)), default)


def flag(x):
    if str(x).lower() in ["true", "yes", "1", "y"]:
        return True
    if str(x).lower() in ["false", "no", "0", "n"]:
        return False
    raise ValueError(f"Unknown flag {x}")


def required(x):
    if x is None or not str(x).strip():
        raise ValueError("Missing required field")
    return str(x).strip()


def parse_allergens(value):
    if value is None or str(value).lower().strip() in {"", "unknown", "null", "n/a"}:
        return None
    if isinstance(value, str):
        value = json.loads(value) if value.startswith("[") else re.split("[,;|]", value)
    if not isinstance(value, list):
        raise ValueError("Expected allergen array")
    return [required(a).lower() for a in value]


def restaurant(r):
    coords = r.get("location") or {}
    if not isinstance(coords, dict):
        coords = {}
    city = required(pick(r, "city", default=coords.get("city")))
    lat = float(pick(r, "lat", "latitude", default=pick(coords, "latitude", "lat")))
    lon = float(
        pick(
            r,
            "lon",
            "lng",
            "longitude",
            default=pick(coords, "lng", "lon", "longitude"),
        )
    )
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates")
    cuisine = pick(r, "cuisine", "cuisines", default="")
    rid = required(pick(r, "restaurant_id", "id"))
    opens = pick(r, "opens", "open_time", "opening_time")
    closes = pick(r, "closes", "close_time", "closing_time")
    if bool(opens) != bool(closes):
        raise ValueError("Missing opening or closing time")
    for h in (opens, closes):
        if h and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", h):
            raise ValueError("Use HH:MM hours")
    if not opens and pick(r, "is_open", "open") is None:
        raise ValueError("Specify is_open or hours")
    info = dict(
        restaurant_id=rid,
        city=city,
        name=required(r["name"]),
        lat=lat,
        lon=lon,
        cuisine=", ".join(cuisine) if isinstance(cuisine, list) else str(cuisine),
        rating=float(r["rating"]),
        is_open=flag(pick(r, "is_open", "open", default=True)),
        opens=opens,
        closes=closes,
    )
    return Restaurant(id=rid, city=city.casefold(), data=info)


def dish(d):
    diet = pick(d, "diet", "diet_type", "food_type", "veg_type")
    if not diet:
        diet = "veg" if flag(pick(d, "veg", "is_veg", "vegetarian")) else "nonveg"
    diet = str(diet).lower().replace("-", "").replace(" ", "")
    diet = {"vegetarian": "veg", "egg": "eggetarian", "nonvegetarian": "nonveg"}.get(
        diet, diet
    )
    if diet not in ("veg", "jain", "eggetarian", "nonveg"):
        raise ValueError("Invalid diet")
    spice = str(pick(d, "spice_level", "spice")).lower()
    spice = int(
        {
            "none": 0,
            "mild": 1,
            "low": 1,
            "medium": 2,
            "spicy": 3,
            "high": 4,
            "hot": 4,
            "very spicy": 5,
        }.get(spice, spice)
    )
    price = Decimal(str(d["price"]))
    prep = int(
        pick(d, "prep_time", "prep_time_min", "prep_minutes", "prep_time_minutes")
    )
    if not (
        0 <= spice <= 5
        and 0 < price <= 1000000
        and price == price.quantize(Decimal(".01"))
        and 0 <= prep <= 1440
    ):
        raise ValueError("Invalid spice, price or prep time")
    rid = required(d["restaurant_id"])
    did = required(pick(d, "dish_id", "id"))
    data = dict(
        dish_id=did,
        restaurant_id=rid,
        name=required(d["name"]),
        price=float(price),
        prep_time=prep,
        spice_level=spice,
        diet="veg" if diet == "jain" else diet,
        jain_friendly=diet == "jain"
        or flag(pick(d, "jain_friendly", "is_jain", "jain", default=False)),
        # The v1 CSV encodes the JSON empty list as an empty cell.
        allergens=[] if "veg_type" in d and d.get("allergens") == "" else parse_allergens(d.get("allergens")),
        dish_rating=float(d["rating"]) if d.get("rating") is not None else None,
        available=flag(pick(d, "available", "is_available", default=True)),
    )
    return Dish(id=did, restaurant_id=rid, data=data)


def load(folder=DATA, replace=False):
    Base.metadata.create_all(engine)
    with Session(engine) as db, db.begin():
        if db.scalar(select(Restaurant.id).limit(1)) and not replace:
            if folder.name == "twiggy_genie_v1" and not db.get(Dish, "D0001"):
                raise ValueError("Existing database lacks v1 IDs. Use a fresh DATABASE_URL.")
            return
        rs = [restaurant(r) for r in rows(folder, "restaurants")]
        ds = [dish(d) for d in rows(folder, "dishes")]
        if not rs or not ds:
            raise ValueError("Empty catalogue")
        if replace:
            if any(db.scalars(select(User.cart))):
                raise ValueError("Empty all carts first or use a fresh database")
            db.execute(delete(Dish))
            db.execute(delete(Restaurant))
        db.add_all(rs)
        db.flush()
        db.add_all(ds)
        db.flush()
        print(f"Imported {len(rs)} restaurants, {len(ds)} dishes from {folder.name}")


if __name__ == "__main__":
    load(
        Path(sys.argv[1]) if len(sys.argv) > 1 else DATA,
        replace="--replace" in sys.argv,
    )
