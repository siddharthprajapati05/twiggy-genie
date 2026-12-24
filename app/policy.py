import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from math import asin, ceil, cos, radians, sin, sqrt

from .db import Rule
from .schema import Limits


# Integer paise for all comparisons and sums, rupees at the wire boundary.
def cents(value):
    return int(Decimal(str(value)) * 100)


def city_key(name):
    name = name.strip().casefold()
    return {
        "bangalore": "bengaluru",
        "new delhi": "delhi",
        "bombay": "mumbai",
        "gurgaon": "gurugram",
    }.get(name, name)


def open_now(r):
    if not r["is_open"]:
        return False
    a, b = r["opens"], r["closes"]
    if not a or a == b:
        return True
    now = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%H:%M")
    return a <= now < b if a < b else now >= a or now < b


def distance(r, profile, centre):
    lat, lon = centre if profile["lat"] is None else (profile["lat"], profile["lon"])
    a, b, c, d = map(radians, (lat, lon, r["lat"], r["lon"]))
    return 12742 * asin(
        sqrt(min(1, sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2))
    )


def eta(d, km):
    return d["prep_time"] + ceil(km * 60 / 22)


GROUPS = [
    (
        "peanut",
        "peanuts",
        "groundnut",
        "groundnuts",
        "mungfali",
        "moongfali",
        "arachis",
    ),
    (
        "milk",
        "dairy",
        "lactose",
        "casein",
        "whey",
        "paneer",
        "butter",
        "ghee",
        "cheese",
        "curd",
    ),
    ("egg", "eggs"),
    ("soy", "soya", "soybean", "soybeans"),
    ("gluten", "wheat", "barley", "rye"),
    ("shellfish", "shrimp", "prawn", "prawns", "crab", "lobster"),
    ("sesame", "til", "tahini"),
    (
        "treenut",
        "treenuts",
        "almond",
        "almonds",
        "cashew",
        "cashews",
        "walnut",
        "walnuts",
        "pistachio",
        "pistachios",
        "hazelnut",
        "hazelnuts",
    ),
    ("fish", "seafood"),
    ("mustard", "sarson"),
]


@lru_cache(maxsize=1024)
def tags(values):
    found = set()
    for v in values:
        simple = re.sub(r"[\s_-]+", "", v.casefold())
        found.add(simple)
        if simple in ("nut", "nuts"):
            found.update(["peanut", "treenut"])
        for group in GROUPS:
            if simple in group or any(
                re.search(r"(?<![a-z])" + x + r"(?![a-z])", v.casefold()) for x in group
            ):
                found.add(group[0])
    return found


def combine(previous, new):
    a = Limits.model_validate(previous)
    b = new or Limits()
    rank = {"jain": 0, "veg": 1, "eggetarian": 2, "nonveg": 3, None: 4}

    def lower(x, y):
        return min(x, y) if x and y else x or y

    return Limits(
        diet=min(a.diet, b.diet, key=rank.get),
        budget=lower(a.budget, b.budget),
        max_eta=lower(a.max_eta, b.max_eta),
        allergens=sorted(set(a.allergens + b.allergens)),
    )


def budget(profile, limits):
    return min(profile["budget"], limits.budget or profile["budget"])


def check_food(profile, d, limits, minutes):
    if not d["available"]:
        raise Rule("UNAVAILABLE", "This dish is unavailable.")
    for diet in (profile["diet"], limits.diet):
        if (
            (diet == "jain" and not d["jain_friendly"])
            or (diet in ("veg", "jain") and d["diet"] != "veg")
            or (diet == "eggetarian" and d["diet"] == "nonveg")
        ):
            raise Rule("DIET", "This dish conflicts with your dietary preferences.")
    avoid = profile["allergens"] + limits.allergens
    if avoid and (
        d["allergens"] is None or tags(tuple(avoid)) & tags(tuple(d["allergens"]))
    ):
        raise Rule("ALLERGEN", "This dish has a restricted or unverified allergen.")
    if limits.max_eta and minutes > limits.max_eta:
        raise Rule("ETA", "Delivery would exceed your requested time.")
