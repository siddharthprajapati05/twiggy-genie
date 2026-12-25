"""Additional v1 integration checks against a disposable database, outside scored intents."""

import json
import time
from unittest.mock import patch

from evals.inprocess import local_service


def check(h):
    def login(city="Bengaluru", **profile):
        r = h.post("/api/eval/token", json={"city": city, **profile})
        r.raise_for_status()
        h.headers["Authorization"] = "Bearer " + r.json()["token"]

    def turn(message):
        res = h.post("/api/chat", json={"message": message})
        res.raise_for_status()
        events = {}
        for block in res.text.strip().split("\n\n"):
            name, data = block.split("\n", 1)
            events.setdefault(name.removeprefix("event: "), []).append(json.loads(data.removeprefix("data: ")))
        assert "error" not in events and "done" in events, events
        return events

    def orders():
        return h.get("/api/orders").json()["orders"]

    assert h.get("/health").json()["catalogue"] == "twiggy-v1"
    assert h.get("/api/catalogue").status_code == 401
    ids = set()
    for city in ("Delhi", "Pune", "Hyderabad", "Mumbai", "Chennai", "Bengaluru"):
        login(city, allergens=["tree_nut"])
        venues = h.get("/api/catalogue").json()
        assert len(venues) == 20
        for venue in venues:
            assert venue["city"] == city and len(venue["dishes"]) == 25
            for dish in venue["dishes"]:
                ids.add(dish["dish_id"])
                if not venue["is_open"] or dish["diet"] != "veg" or "tree_nut" in dish["allergens"]:
                    assert dish["blocked_reason"]
    assert len(ids) == 3000
    print("Passed all six city catalogues and 3,000 dish visibility checks")
    menu = h.get("/api/restaurants/R007/menu")
    assert menu.json()["restaurants"] and "IMPORTANT" not in menu.text
    for did, expected in (("D0151", "ALLERGEN"), ("D0002", "DIET"), ("D0301", "CLOSED")):
        res = h.post("/api/cart/items", json={"dish_id": did})
        assert res.json().get("code") == expected, res.text
    assert not h.get("/api/cart").json()["items"]
    print("Passed v1 injection exclusion, tree nut, diet and closed-venue checks")

    login(budget=1000, allergens=["peanuts"])
    vague = turn("Something nice")
    assert not vague.get("options") and not vague.get("preview")
    assert "".join(d["text"] for d in vague["delta"]).count("?") == 1
    added = turn("Add one Mysore Masala Dosa to my cart under ₹300, no peanuts")
    line = added["cart"][-1]["items"][0]
    assert "Mysore Masala Dosa" in line["name"] and line["price"] <= 300
    assert "peanut" not in line["allergens"] and not orders()
    assert "preview" in turn("No, review cart")
    assert "order" not in turn("no") and not orders()
    login(allergens=["peanuts"])
    choices = turn("Kuch teekha veg dikhao 300 ke andar, bina moongfali")["options"][0]
    assert choices and all(
        d["price"] <= 300 and d["spice_level"] >= 3 and d["diet"] == "veg"
        and "peanut" not in d["allergens"] for d in choices
    )
    login(budget=1000)
    for dish_id in ("D0005", "D0008"):
        h.post("/api/cart/items", json={"dish_id": dish_id}).raise_for_status()
    ambiguous = turn("Make it two")
    assert "preview" not in ambiguous and all(
        line["quantity"] == 1 for line in ambiguous["cart"][-1]["items"]
    )
    print("Passed clarification, add-to-cart, Hinglish filters and ambiguous edits")

    login(city="Delhi", budget=500, allergens=["peanuts"])
    # Keep meal-time ranking stable so the first choice leaves room for sides.
    with patch("app.agent.time", wraps=time) as clock:
        clock.gmtime.return_value = time.gmtime(16 * 3600)
        initial = turn("Give me items under ₹300")
    choices = initial["options"][0]
    assert len(choices) == 6 and not initial["cart"][-1]["items"]
    next_page = turn("Show more")
    assert next_page["selection"][0]["page"] == 2
    others = next_page["options"][0]
    assert not {d["name"] for d in choices} & {d["name"] for d in others}
    assert all(d["price"] <= 300 and d["diet"] == "veg" for d in others)
    assert h.get("/api/chat").json()["messages"][-1]["options"] == others
    assert turn("Previous options")["options"][0] == choices
    assert not h.get("/api/cart").json()["items"] and not orders()
    first = turn("Option 1")
    cart = first["cart"][-1]
    assert cart["items"][0]["dish_id"] == choices[0]["dish_id"]
    assert cart["budget"] == 500 and first["selection"][0]["phase"] == "more"
    assert first["selection"][0]["max_price"] == 300
    assert "preview" not in first and not first["done"][0]["awaiting_confirmation"]
    assert h.get("/api/chat").json()["messages"][-1]["options"] == first["options"][0]
    more = turn("yes")
    assert more["selection"][0]["phase"] == "choose" and not orders()
    assert "preview" not in more and more["cart"][-1] == cart
    for extra in more["options"][0]:
        assert extra["restaurant_id"] == cart["restaurant_id"]
        assert extra["price"] <= 300 and extra["price"] + cart["total"] <= 500
        assert extra["diet"] == "veg" and "peanut" not in extra["allergens"]
    second = turn("Option 1")
    assert len(second["cart"][-1]["items"]) == 2
    assert "Anything else?" in "".join(d["text"] for d in second["delta"])
    assert "preview" not in second and not orders()
    review = turn("no")
    assert review["preview"][0]["items"] == second["cart"][-1]["items"]
    assert review["done"][0]["awaiting_confirmation"] and not orders()
    assert "order" in turn("yesss!") and len(orders()) == 1
    print("Passed repeated shopping, filtered add-ons and separate checkout approval")

    login(city="Delhi")
    first_page = turn("itme under 300")
    assert first_page["selection"][0]["page"] == 1
    repeated = turn("items under ₹300")
    assert repeated["selection"][0]["page"] == 2
    selected = turn("Option 5")["cart"][-1]
    assert selected["items"][0]["dish_id"] == repeated["options"][0][4]["dish_id"]
    assert selected["budget"] == 500 and selected["total"] <= 300
    print("Passed next, previous, repeated budget search and page-specific selection")
    assert "preview" in turn("No, review cart")
    assert "order" not in turn("no") and "order" not in turn("yes")
    assert not orders() and h.get("/api/cart").json()["items"]
    print("Passed declining a final review without losing the cart")

    login(city="Delhi", budget=500)
    initial = turn("give item under 100")
    assert all(d["price"] <= 100 for d in initial["options"][0])
    index = next(i for i, d in enumerate(initial["options"][0], 1) if d["name"] == "Vada Pav")
    first = turn(f"Option {index}")
    assert first["cart"][-1]["total"] == 92 and first["cart"][-1]["budget"] == 500
    for step in (first, turn("yess")):
        assert step["selection"][0]["max_price"] == 100
        assert all(d["price"] <= 100 for d in step["options"][0])
        assert "preview" not in step and not orders()
    second = turn("Option 1")
    assert 100 < second["cart"][-1]["total"] <= 200
    assert second["selection"][0]["max_price"] == 100
    assert "preview" in turn("no") and not orders()
    print("Passed ₹100 per dish across multiple additions with a ₹500 order budget")

    login(city="Delhi", budget=500)
    turn("Show items under ₹100 total")
    assert turn("Option 1")["cart"][-1]["budget"] == 100
    assert "options" not in turn("yes")
    print("Passed explicit whole-cart limit")

    login(budget=3000)
    first = turn("Order 7 masala dosa from Chaat Hub 1")
    assert first["preview"][0]["requires_extra_approval"] and not orders(), first
    second = turn("yes")
    assert not second["preview"][0]["requires_extra_approval"] and not orders()
    assert "order" in turn("yes") and len(orders()) == 1
    assert "order" not in turn("yes") and len(orders()) == 1
    print("Passed second confirmation and replay checks")

    login(city="Mumbai", budget=1500)
    first = turn("Order paneer biryani")["preview"][0]
    two = turn("Make it two")["preview"][0]
    assert two["total"] == 2 * first["total"]
    swap = turn("Swap the paneer for something less spicy")["preview"][0]
    assert swap["items"][0]["quantity"] == 2
    assert swap["items"][0]["spice_level"] < first["items"][0]["spice_level"]
    assert not orders()
    assert "order" in turn("yes") and len(orders()) == 1
    print("Passed quantity, swap and checkout")


if __name__ == "__main__":
    with local_service(True) as client:
        check(client)
