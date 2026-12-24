"""Additional v1 integration checks against a disposable database, outside scored intents."""

import json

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
