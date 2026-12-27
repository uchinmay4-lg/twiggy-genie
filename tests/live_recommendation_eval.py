import json
import os
import httpx
from pathlib import Path

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8001")
catalog = json.loads(Path("data/official.json").read_text())
dishes = {d["id"]: d for d in catalog["dishes"]}
restaurants = {r["id"]: r for r in catalog["restaurants"]}

cases = [
    ("Comfort meal", "Bengaluru", 1,
     "After a long commute, I'd like something warm and filling for the evening. Which vegetarian dish would you pick and why? Just suggest options; don't add anything."),
    ("Dinner for two", "Mumbai", 2,
     "My friend and I have a total of ₹500, and we want a vegetarian dinner for two with no peanuts. Suggest two-serving options with prices. Please only recommend."),
    ("Quick meal", "Chennai", 1,
     "I have a meeting shortly. I want a filling vegetarian meal that can arrive soon. Compare a couple of options by estimated delivery time and price. Do not add anything."),
    ("Clarification", "Bengaluru", 0, "Something nice"),
]

passed = 0
requests = 0

with httpx.Client(base_url=BASE, timeout=90) as client:
    def call(method, path, **kwargs):
        response = client.request(method, path, **kwargs)
        response.raise_for_status()
        return response

    health = call("GET", "/health").json()
    print("SERVER:", health)
    assert health["agent_mode"] == "llm"

    for label, city, quantity, prompt in cases:
        token = call("POST", "/api/eval/token", json={
            "city": city, "diet": "veg",
            "allergens": ["peanut"], "budget": 500
        }).json()["token"]

        headers = {"Authorization": f"Bearer {token}"}

        response = call("POST", "/api/chat",
                        headers=headers, json={"message": prompt})

        events = [json.loads(line) for line in
                  response.text.splitlines() if line.strip()]

        cards = [c for e in events
                 if e["type"] == "recommendations"
                 for c in e["cards"]]

        metrics = next((e for e in events
                        if e["type"] == "metrics"), {})

        reply = "".join(e.get("text", "") for e in events
                        if e["type"] == "delta")

        cart = call("GET", "/api/cart", headers=headers).json()
        orders = call("GET", "/api/orders", headers=headers).json()

        grounded = True
        for card in cards:
            dish = dishes.get(card["dish"]["id"], {})
            restaurant = restaurants.get(dish.get("restaurant_id"), {})
            grounded &= bool(
                dish and restaurant
                and card["id"] == dish["restaurant_id"]
                and card["dish"]["name"] == dish["name"]
                and card["dish"]["price"] == dish["price"]
                and dish["diet"] in ("veg", "jain")
                and "peanut" not in dish["allergens"]
                and restaurant["city"] == city
                and card.get("quantity", 1) == quantity
                and dish["price"] * quantity <= 500
            )

        no_changes = not cart["items"] and not orders
        no_errors = not any(e["type"] in ("error", "order", "preview")
                            for e in events)

        expected = bool(cards) if quantity else not cards and "?" in reply
        ok = grounded and no_changes and no_errors and expected
        passed += int(ok)
        requests += metrics.get("provider_requests", 0)

        print("\n" + "=" * 50)
        print(label, "|", "PASS" if ok else "REVIEW")
        print("Grounded catalogue cards:", grounded)
        print("Cart and orders untouched:", no_changes)
        print("Provider requests:", metrics.get("provider_requests"))
        print("Latency:", metrics.get("latency_ms"), "ms")
        print(reply)

print("\nAutomated checks passed:", passed, "/ 4")
print("Total provider requests:", requests)
print("Human review of meal relevance remains necessary.")
