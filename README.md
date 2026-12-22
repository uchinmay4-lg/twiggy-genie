# Twiggy Genie — Conversational Food Ordering

Twiggy Genie is a simulated food-ordering application that combines a FastAPI commerce backend, an authenticated Model Context Protocol (MCP) service, and an AI-powered conversational web interface. It helps users discover meals, manage a cart, review an order and follow simulated delivery while keeping dietary, allergen, budget and delivery requirements in scope.

**Status (23 December 2026):** local prototype running with the official catalogue and real LLM integration. 26 automated regression tests passed locally. Official intent evaluation and deployment verification are incomplete. No verified official success rate or public deployment URL is claimed.

## Features

- Natural-language food discovery and multi-turn cart edits.
- Catalogue filters for city, cuisine, diet, allergen, budget, spice, rating and estimated delivery time.
- Signup/login, preferences, cart, past orders, reorder and simulated tracking.
- Per-user bearer-authenticated Streamable HTTP MCP, with typed tool inputs and outputs.
- Server-controlled checkout preview, explicit approval and second approval for orders above ₹2,000.
- Time-limited, single-use, user-bound and cart-revision-bound approval IDs.
- Prompt-injection defence: discard untrusted restaurant descriptions, use structured catalogue data and prevent the LLM from authorizing checkout directly.
- Compact tool schemas and bounded search results to reduce repeated model input; rate-limit handling that stops safely without automatically repeating a successful cart edit.

The app is a simulation: it does not collect payments, dispatch couriers or guarantee real-world allergen safety. Images are illustrative.

## Tech stack

Python 3.12, FastAPI, Uvicorn, Pydantic, SQLite, official MCP Python SDK (Streamable HTTP), httpx, HTML/CSS/JavaScript and a locally served Tailwind stylesheet. Natural-language mode uses an OpenAI-compatible tool-calling provider; local development has used Groq with `openai/gpt-oss-120b`.

## Architecture

```text
Browser UI
    | REST / NDJSON chat / SSE tracking
FastAPI application
    |------------------> Agent --> Tool-calling LLM
    |                       |
    |                       v
    |                Authenticated MCP client
    |                       |
    |                Streamable HTTP /mcp
    |                       |
    +-----------------------+
                |
       Domain safety rules
                |
       Official JSON + SQLite
```

The LLM interprets requests and selects tools; the backend owns identity, catalogue lookup, cart calculations, eligibility, confirmation and order state. Tool events stream as execution proceeds. Response text is chunked after the model returns; true provider-token streaming is not implemented.

## Run locally (Mac/Linux)

From the project root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

For natural-language mode, create a private local configuration from `.env.example`:

```sh
cp -n .env.example .env
```

Edit `.env` securely (do not share or commit the key):

```dotenv
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
LLM_API_KEY=YOUR_PRIVATE_KEY
ENABLE_EVAL_TOKEN=true
MCP_INTERNAL_URL=http://127.0.0.1:8000/mcp
```

The provider/model must support function tool calling. If necessary install the optional dotenv loader with `python -m pip install python-dotenv` for the following command:

```sh
python -m uvicorn app.main:app --reload --env-file .env --port 8000
```

Open <http://127.0.0.1:8000>. Use a demo account or sign in. Check the backend from a separate terminal:

```sh
curl http://127.0.0.1:8000/health
```

With the official data, the health endpoint should report 120 restaurants, 3,000 dishes and `agent_mode: llm` when model settings are configured. Health verifies configuration and catalogue availability, not provider quota or successful inference.

For Windows PowerShell, activate with ` .\.venv\Scripts\Activate.ps1 ` and use the same Uvicorn command.

### Limited offline demo

With the three LLM environment variables unset and no populated environment file, the app supports limited command-based interaction such as `search dosa`, `add DISH_ID`, `cart`, `preview` and `yes`. Choose a real ID from search results. This is not a substitute for official natural-language evaluation.

## Official data

The competition catalogue contains 120 restaurants, 3,000 dishes, six cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune) and 40 official evaluation intents. Import the supplied source privately:

```sh
python scripts/ingest_catalog.py --source /path/to/official/files
```

The ingestion script validates schema, unique IDs, relationships, expected counts, cities and JSON/CSV parity when both source formats are available. It outputs:

- `data/official.json` — normalized catalogue with IDs and required structured fields preserved.
- `data/intents.json` — official intent inputs and expectations.
- `data/catalog_validation.json` — validation summary.

Untrusted restaurant descriptions are discarded. The official static open-state flag is used; ETA is an estimate from the simulator rather than a real-time delivery promise. The application uses the official catalogue automatically when present; otherwise the synthetic demo data is used.

Do not publicly distribute the contest dataset without permission.

## MCP evaluator contract

Create an isolated evaluation identity:

```sh
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Endpoint: `http://127.0.0.1:8000/mcp`  
Transport: Streamable HTTP  
Authorization: `Bearer YOUR_TOKEN`

For manual inspection, select Streamable HTTP in MCP Inspector, configure the endpoint and bearer authentication, then list tools. Use IDs returned by catalogue tools. Never include the actual bearer token in logs or screenshots shared publicly.

| Core tool | Purpose |
|---|---|
| search_restaurants | Discover open, compatible restaurants and dishes |
| get_menu | Read compatible dishes for a restaurant |
| add_to_cart | Add a validated dish and quantity |
| view_cart | Read current authorized cart and total |
| preview_order | Validate and generate a time-limited confirmation |
| place_order | Place only after explicit approval with valid confirmation |
| track_order | Read the authorized order status |
| cancel_order | Cancel an eligible authorized order |

Additional tools: `get_profile`, `restrict_order`, `update_cart`, `swap_cart_item`, `clear_cart`, `confirm_large_order` and `order_history`.

Example sequence: search → menu → add → view → preview → user approval → place → track. For orders above ₹2,000, obtain a second explicit human approval and an approval ID via `confirm_large_order`. External clients must follow that consent flow; the first chat approval alone does not place such an order.

The LLM cannot directly call `place_order`, `confirm_large_order`, `cancel_order` or `clear_cart`. Chat confirmation is mediated by the application. Cancellation is available through the authorized REST/MCP interfaces; full conversational cancellation is not yet implemented.

## REST API

The interactive API reference is available at `/docs`.

| Route | Purpose |
|---|---|
| GET /health | Catalogue and agent configuration health |
| POST /api/signup, /api/login | Account authentication |
| POST /api/eval/token | Create isolated evaluation identity |
| GET/PUT /api/profile | Read or change preferences |
| GET /api/restaurants | Search catalogue |
| GET /api/restaurants/{restaurant_id}/menu | Read menu |
| GET/PUT /api/cart | Read or edit cart |
| POST /api/orders/preview | Review order |
| POST /api/orders/confirm-large | Second approval for large orders |
| POST /api/orders/place | Place approved order |
| GET /api/orders | Authorized order history |
| GET /api/orders/{order_id} | Track one order |
| GET /api/orders/{order_id}/events | SSE simulated order tracking |
| POST /api/orders/{order_id}/cancel | Cancel an eligible order |
| POST /api/orders/{order_id}/reorder | Revalidate and refill empty cart |
| POST /api/chat | NDJSON agent response |
| POST /api/chat/reset | Reset chat context |

Except public entry points and health, user-specific operations require bearer authorization. Preference updates deliberately clear the current cart and order-specific restrictions; an old approval cannot survive a changed cart. New conversation resets chat context and pending chat approval while retaining the cart and temporary restrictions.

## Safety and limitations

- The domain layer checks eligibility and budget independently of the model at cart/order operations.
- Explicit stricter order constraints supplement profile restrictions. The model must not relax an allergy or silently override a hard budget.
- Catalogue-based allergen exclusions do not address cross-contact or missing ingredient data.
- Large orders require two explicit confirmations after a valid preview. Tokens expire and are not reusable across users or changed carts.
- Reorder requires a compatible meal, empty cart and fresh preview; it never automatically places an order.
- The latest model-facing search truncates results to four restaurants and three dishes per restaurant; menu results are bounded to twelve dishes. This reduces input size but is nonexhaustive and may require refinement.
- The free provider quota can prevent continuous evaluation. The agent reports rate limits and directs users to review the cart before retrying; it does not guarantee uninterrupted inference.
- Per-order budget increases beyond the authenticated hard limit remain unsupported in chat. Any change requires explicit preference management.

## Tests and evaluation

Run offline regression tests (no LLM key or live provider required):

```sh
python -m unittest discover -s tests -p 'test_*.py' -v
```

**Latest observed result:** 26/26 tests passed on the development machine, 0.195 s, on 23 December 2026. Coverage includes cart/order isolation, expired and stale confirmations, duplicate prevention, budget rollback, reorder, constraint filtering, language fallback, schema compaction and rate-limit handling. These are unit/regression results, not an official intent success rate.

Earlier synthetic integration run: 33/33 checks passed, average 2.03 MCP tool calls in primary sessions and 135 ms mean latency (limited synthetic/demo conditions; not comparable with real LLM performance).

### Official intent evaluation progress

| Run | Cases attempted | Execution errors | Automated detected safety violations | Awaiting human review |
|---|---:|---:|---:|---:|
| Baseline | 10 | 0 | 0 | 10 |
| Search/reply safety update (v2) | 6 | 1 | 0 | 5 |
| Token optimization smoke check (v3) | 1 | 1 | 0 | 0 |

Baseline human inspection identified language inconsistency, an unsafe suggestion to remove an allergy and search/grounding issues. These motivated targeted fixes and regression tests. Subsequent live coverage remains incomplete because the provider returned HTTP 429. Zero automatically detected violations does not mean zero actual violations.

The v3 smoke check reported 1,029 prompt tokens and 604 completion tokens before rate limiting. This is a partial response and should not be used to claim a percentage token saving or a successful case.

The official evaluator runner is included at `scripts/eval_official.py`. Run it from the project root. With the server running and authorized provider capacity available, an example batch is:

```sh
python scripts/eval_official.py --start 1 --end 5 --pause 60 --output official_eval_v3
```

The runner creates case JSON records and a report under the chosen output directory and skips previously captured case files, including errors. Archive error-only case records before a deliberate retry. Keep outputs by software/model version. Complete and manually review at least 25 official cases (target all 40); report verified successes, failures, safety findings, tool counts, latency and model cost with assumptions. Do not claim a success rate before review. Do not publish raw reports containing credentials, personal data or restricted intent text.

## Deployment

A Dockerfile is provided. Before deploying, configure provider credentials privately, include the permitted catalogue or arrange an authorized private import, and use persistent storage for SQLite. A local container example:

```sh
docker build -t twiggy-genie .
docker run --rm -p 8000:8000 --env-file .env \
  -e MCP_ALLOWED_HOSTS=localhost:8000 \
  -e TWIGGY_DB=/app/persist/twiggy.db \
  -v twiggydata:/app/persist twiggy-genie
```

For hosting, set the exact public host (including port when applicable) in `MCP_ALLOWED_HOSTS`, configure `MCP_INTERNAL_URL` to the correct internal loopback port, enable HTTPS, preserve MCP headers, and verify authenticated requests from outside the host. Use one worker for this prototype; move to a shared persistent database and shared coordination if scaling.

Leave the evaluation token endpoint enabled only where authorized for the contest. For general public deployment, disable it with `ENABLE_EVAL_TOKEN=false` and review authorization, throttling, abuse prevention, token lifecycle, backups and monitoring. Demo account creation depends on the evaluation-token setting.

**Deployment status:** not externally verified. Add a public URL only when it is working.

## Repository and submission checklist

- [x] Official catalogue ingestion and validation.
- [x] Local web application and real model adapter.
- [x] Authenticated MCP and server-side order safeguards.
- [x] Local simulated order lifecycle and multi-turn smoke checks.
- [x] 26 automated regression tests.
- [ ] Complete and review official evaluation (minimum 25, target 40).
- [ ] Record honest metrics and provider-limited cases separately.
- [ ] Finish image/UI polish and verify responsive layouts.
- [ ] Review README, architecture and evaluator reproduction instructions.
- [ ] Check .gitignore/.dockerignore and exclude keys, DBs, private datasets, backups and raw evaluation artifacts.
- [ ] Verify contest redistribution and AI assistance rules.
- [ ] Deploy, verify external health and authenticated MCP, and add tested public URL.
- [ ] Produce final demo and submission materials.

Never commit `.env`, API keys, bearer tokens, user databases, restricted competition data or private evaluation artifacts.

See `ARCHITECTURE.md` for additional architecture details and `docs/DATA_MAPPING.md` for the original dataset mapping.
