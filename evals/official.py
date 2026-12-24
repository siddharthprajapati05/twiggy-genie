"""Independent v1 checks. Use source rows, never the agent's ranking or parser."""

import json
import re


def adapt(cases, folder):
    restaurants = {r["id"]: r for r in json.loads((folder / "restaurants.json").read_text())}
    dishes = json.loads((folder / "dishes.json").read_text())
    for case in cases:
        p = {"budget": 500, **case["profile"]}
        text = case["text"].casefold()
        rules = case["expect"]
        e = {"outcome": "preview", "budget": rules.get("max_total", p["budget"])}
        if "no_allergen" in rules:
            e["avoid"] = [rules["no_allergen"]]
        if "spicy" in text:
            e["min_spice"] = 3
        minutes = re.search(r"(\d+) minutes", text)
        if minutes:
            e["max_eta"] = int(minutes[1])
        quantity = re.search(r"order (\d+) ", text)
        count = int(quantity[1]) if quantity else 2 if "for two" in text else 1
        food = next((word for word in ("chicken biryani", "paneer biryani", "egg fried rice", "prawn curry") if word in text), "")
        cuisine = next((word for word in ("dessert", "chinese") if word in text), "")
        venue = re.search(r"from ([^,]+)", text)
        allowed = set()
        for d in dishes:
            r = restaurants[d["restaurant_id"]]
            if not r["is_open"] or r["city"] != p["city"]:
                continue
            if venue and r["name"].casefold() != venue[1]:
                continue
            if food not in d["name"].casefold() or cuisine not in r["cuisine"].casefold():
                continue
            if p["diet"] in ("veg", "jain") and d["veg_type"] != "veg":
                continue
            if p["diet"] == "jain" and not d["jain_friendly"]:
                continue
            if set(p["allergens"] + e.get("avoid", [])) & set(d["allergens"]):
                continue
            if d["price"] * count <= e["budget"] and d["spice_level"] >= e.get("min_spice", 0):
                allowed.add(d["id"])
        if rules.get("asks_clarifying_question"):
            e["outcome"] = "clarify"
        elif rules.get("asks_again_above_2000"):
            e["outcome"] = "double_review"
        elif not allowed:
            e["outcome"] = "refusal"
        else:
            e["quantity"] = count
        yield {"id": case["id"], "profile": p, "turns": [case["text"]],
               "expected": e, "allowed": allowed, "rules": rules}
