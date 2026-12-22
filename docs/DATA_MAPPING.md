# Official data integration
The v1 catalogue and intents have been supplied and verified. Use scripts/ingest_catalog.py to regenerate the safe normalized files.
- 120 restaurant IDs R001–R120 and 3,000 dish IDs D0001–D3000 remain unchanged.
- lat/lng are mapped to latitude/longitude; original fields retained.
- veg_type and jain_friendly map to internal diet categories: Jain, vegetarian, eggetarian, nonveg.
- Original spice_level 0–5 is retained; mild 0–2, medium 3, hot 4–5 is a documented UI/search mapping.
- All allergens, prices, prep times, dish rating, restaurant rating, open_hours and price_band retained.
- All restaurant description fields are discarded (untrusted text with injected instructions).
- is_open is authoritative in the dataset and checked by the commerce backend.
- All 40 official intents are retained unchanged; their expect object needs an evaluator adapter, not fabricated expected output.
- data/catalog_validation.json records source hashes, counts and full JSON/CSV parity.
- Delivery ETA currently uses supplied coordinates, a 20 km/h travel model and city-centre fallback for profiles without coordinates. This is a starter assumption, not an official speed.
- Only publish dataset-derived files if the contest allows redistribution.
