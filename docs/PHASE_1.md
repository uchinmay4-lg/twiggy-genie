# Phase 1 — Catalogue validation checkpoint
Official dataset imported: 120 restaurants, 3,000 dishes, 40 intents. All ID ranges and relations checked. Each restaurant has 25 dishes. JSON and CSV records were compared field-by-field. Restaurant descriptions omitted entirely. Original spice levels including 0 preserved; mapping labels mild 0–2, medium 3, hot 4–5.
The real local MCP smoke test passed all six assertions groups in tests/official_catalog_smoke.py:
1. Correct official counts.
2. get_menu R001 contains D0001 with ₹343 and spice level 4.
3. Restaurant search respects city, open status, vegetarian diet, peanut allergy, item price and omits descriptions.
4. D0001 added and total is ₹343.
5. Preview is valid; fake confirmation fails and no order has been placed.
6. Valid confirmation places the intended order.
Not an official intent eval. No real LLM used. No deployment yet.
Next: verify user authentication/data model and update budget handling before official agent evaluation, especially intent 5, where the explicit office order conflicts with the default budget.
