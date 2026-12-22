# Twiggy Genie — Architecture and design decisions

**Implementation status, 23 December 2026:** Local prototype with validated official data, a real tool-calling LLM adapter, an authenticated MCP server and simulated ordering. The latest 26 offline automated regression tests passed. Official live evaluation and external deployment verification are incomplete.

## 1. System overview

Twiggy Genie separates language interpretation from authoritative commerce state. The LLM selects typed tools; backend domain functions decide whether a proposed cart or order is valid.

```mermaid
flowchart TD
    UI[Browser: HTML / CSS / JavaScript]
    API[FastAPI REST and chat endpoints]
    AG[Genie agent and per-user chat lock]
    LLM[OpenAI-compatible tool-calling LLM]
    MC[Official MCP ClientSession]
    MS[Authenticated Streamable HTTP MCP server]
    EXT[External evaluator / MCP Inspector]
    DOM[Domain rules and transactions]
    DB[(SQLite)]
    DATA[(Read-only normalized JSON catalogue)]
    UI <-->|REST / NDJSON / SSE| API
    API --> AG
    AG <-->|Model messages and tool definitions| LLM
    AG --> MC
    MC -->|Bearer-authenticated /mcp| MS
    EXT -->|Bearer-authenticated /mcp| MS
    API --> DOM
    MS --> DOM
    DOM --> DB
    DOM --> DATA
```

### Components and responsibilities

| Component | Source | Responsibility |
|---|---|---|
| Presentation | static/ | Chat, food exploration, preferences, cart, history, confirmation, tracking |
| API and transport | app/main.py | FastAPI routes, bearer authentication, agent streaming, SSE, health |
| Orchestration | app/agent.py | LLM adapter, MCP client, safe tool loop, context and explicit confirmation |
| MCP server | app/mcp_server.py | 15 typed tools, authentication, validation, structured results |
| Rules and storage | app/domain.py | Catalogue, profiles, search, transaction-safe cart/orders, consent capabilities |
| Ingestion | scripts/ingest_catalog.py | Schema, IDs, source parity, relationships and dataset validation |
| Tests | tests/ | Offline regressions, synthetic integration and official catalogue smoke checks |

FastAPI serves the static UI directly. Browser requests are not sent directly to the model provider and the provider key remains on the backend. REST and MCP share the same domain functions instead of implementing parallel commerce rules.

## 2. Identity and persistence

### Authentication

- Registration uses PBKDF2-HMAC-SHA256 with a random salt and 600,000 iterations; login compares derived hashes in constant time.
- User/evaluation identities receive opaque random bearer tokens. The database stores SHA-256 token digests rather than raw login tokens.
- Bearer tokens expire after seven days. Each request authenticates to a user ID; clients and the LLM cannot supply another user's ID as a tool argument.
- MCP discovery and tool calls require a valid bearer. External evaluators create isolated identities through POST /api/eval/token when enabled.
- Browser tokens are stored in sessionStorage. Production hardening must address XSS, token revocation, login throttling and public evaluation-token abuse.

### Database

SQLite stores mutable state. Foreign keys are enabled, WAL mode is used, and mutating domain operations run in BEGIN IMMEDIATE transactions. Exceptions cause rollback. The catalogue is loaded separately as immutable structured JSON into process-local lookup maps.

| Table | Key and fields | Responsibility |
|---|---|---|
| users | id PK, unique email, password hash, profile JSON, revision | Identity, preferences and cart version |
| tokens | digest PK, user_id FK, expires | Expiring authentication capabilities |
| cart | composite user_id/dish_id PK, quantity | Current selected dishes |
| constraints | user_id PK/FK, data JSON | Tightened temporary order constraints |
| confirmations | digest PK, user_id FK, revision, total, expires, used, approval digest | Preview and second-approval capabilities |
| orders | id PK, user_id FK, snapshot JSON, cancelled | Immutable order snapshot and cancellation flag |
| agent_state | user_id PK/FK, state JSON | Bounded history and pending preview state |

```text
users (1) ── (many) tokens
        ├── (many) cart lines ── dish IDs in catalogue JSON
        ├── (0 or 1) temporary constraints
        ├── (many) historical orders
        ├── (0 or 1) outstanding confirmation
        └── (0 or 1) agent state

catalogue restaurants (1) ── (many) dishes
```

The confirmation capability is stored as a digest in the confirmations table. The application also keeps a pending raw preview ID in server-side agent state for the chat confirmation flow. This is not a claim that every capability is stored only as a digest; protect the database as sensitive data.

## 3. Catalogue and selection

The official source has 120 restaurants, 3,000 dishes, 40 evaluation intents, and six supported cities. The importer verifies data models, expected IDs/counts, restaurant relationships and source agreement where JSON and CSV are both supplied. It discards restaurant free-text descriptions, preserves meaningful structured fields, normalizes coordinates and derives diet/spice labels.

Search checks restaurant city/open-state, requested cuisine/query, rating, profile compatibility, additional exclusions, current temporary constraints, price and ETA filters. Jain dishes satisfy vegetarian profiles; eggetarian and other diet combinations are handled by the domain compatibility function. Unknown listed-allergen data fails closed when exclusions apply.

Search uses optional requested price filters and temporary limits; it is not itself proof that all returned dishes or combinations fit the full profile cart budget. The final authenticated cart budget is enforced by domain validation at mutation, preview and placement. The model is instructed to search within budget and not present an over-budget recommendation as eligible; end-to-end evaluation must verify its behaviour.

Dishes are sorted by price, ETA and ID; restaurant hits are sorted by estimated delivery, rating and ID. The model receives a shortened, non-exhaustive view rather than the whole catalogue. It must refine searches when needed.

### Simulator assumptions

- Use the supplied static is_open flag, not a live restaurant scheduling service.
- Integer rupee prices, zero delivery fee in this prototype.
- User coordinates if supplied; otherwise a supported city-center fallback.
- Haversine distance, assumed 20 km/h travel and minimum five-minute travel time.
- Item ETA = preparation minutes + estimated travel minutes; multi-item cart ETA is the maximum item ETA.
- Stored order snapshots use the validated current catalogue prices and ETA. Delivery progresses by elapsed simulator time, not by a real courier.

These assumptions must be checked against the full competition contract. Catalogue allergen metadata cannot establish absence of cross-contact or guarantee a real-world dish is safe.

## 4. Agent and MCP interaction

The MCP server exposes eight core commerce tools (search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order) and seven additional tools (get_profile, restrict_order, update_cart, swap_cart_item, clear_cart, confirm_large_order, order_history).

```mermaid
sequenceDiagram
    actor User
    participant Web as Browser/FastAPI
    participant Agent as Genie
    participant Model as LLM
    participant MCP as MCP service
    participant Domain as Rules/SQLite
    User->>Web: Request food with constraints
    Web->>Agent: Authenticated chat
    Agent->>MCP: Initialize and list tools
    Agent->>Model: System rules, recent chat, tool schemas
    Model-->>Agent: Requested tool calls
    Agent->>MCP: Tighten restrictions before edits when requested
    MCP->>Domain: Persist stricter restrictions
    Agent->>MCP: Filter search / menu
    MCP->>Domain: Validate eligible results
    MCP-->>Agent: Structured results
    Agent->>Model: Compact results
    Model-->>Agent: Recommendation or resolved cart edit
    Agent->>MCP: Validated edit and preview, if resolved
    MCP->>Domain: Validate cart / issue preview
    Agent-->>Web: Stream events, review card; no placement
    User->>Web: Explicit affirmative reply
    Web->>Agent: Confirm pending preview
    opt Total above INR 2000
        Agent-->>User: Ask for second confirmation
        User->>Agent: Second affirmative reply
        Agent->>MCP: confirm_large_order
    end
    Agent->>MCP: place_order with valid capability
    MCP->>Domain: Revalidate and place transactionally
    Agent-->>User: Order ID and status
```

This is a representative successful flow, not a guarantee that a model chooses that sequence for every prompt.

Agent context is limited to the most recent twelve saved natural-language messages. A per-user asynchronous process-local lock serializes chat requests. The model-facing tool list excludes place_order, confirm_large_order, cancel_order and clear_cart. An affirmative confirmation and explicit review request take server-controlled paths without asking the model to choose the placement operation. A new unrelated request invalidates the agent's pending preview.

The tool loop bounds iterations, validates tool selection and arguments, normalizes generic meal queries, blocks a preview after a failed edit and prevents writes/preview after a failed restriction. The underlying domain independently validates cart/order writes.

### Streaming

Agent output is an NDJSON event stream: tool_start, tool, recommendations, preview, order, delta, metrics and error as applicable. Tool progress arrives during execution. The model response text is broken into chunks after generation; it is not true provider-token streaming. Tracking uses a separate SSE endpoint that polls the simulated status internally.

## 5. Order workflow and transaction invariants

```mermaid
stateDiagram-v2
    [*] --> Cart
    Cart --> Review: validated preview
    Review --> Cart: edit / expiry / reject
    Review --> Placed: valid explicit approval (total <= INR 2000)
    Review --> SecondApproval: confirmed total > INR 2000
    SecondApproval --> Placed: second approval token + valid preview
    SecondApproval --> Cart: reject / expiry / cart change
    Placed --> Accepted
    Accepted --> Preparing
    Preparing --> OutForDelivery
    OutForDelivery --> Delivered
    Placed --> Cancelled
    Accepted --> Cancelled
    Delivered --> [*]
    Cancelled --> [*]
```

1. The cart revision changes on cart mutation, profile change and temporary restriction change.
2. Cart validation enforces availability, city, open state, diet, allergen exclusions, requested ETA and total budget. An invalid write rolls back.
3. Preview revalidates a non-empty cart and creates one outstanding opaque confirmation ID per user, valid for 300 seconds and bound to revision and amount.
4. The browser/chat presents a review; affirmative chat confirmation is checked against pending state. If total exceeds ₹2,000, the chat requires a second affirmative reply and obtains an approval capability.
5. Placement transaction validates ownership, freshness, unused state, version, amount, all cart restrictions and required second approval. It stores an order snapshot, marks the capability used, clears the cart/temporary restrictions and advances the revision.
6. Simulator status advances every eight seconds through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Cancellation is restricted to PLACED or ACCEPTED.
7. Reorder reads an authorized previous order, requires an empty cart, resolves current catalogue dishes and prices, restores all quantities transactionally and does not place an order. A fresh approval is required.

Explicit preference edits clear cart, agent state and temporary restrictions. Chat reset clears chat context and pending chat preview, not the cart. Temporary restrictions only tighten current-order limits; chat does not implement a budget override feature.

External MCP/REST users must obtain real human approval before using the placement tools. The backend enforces valid capability possession and version checks; it cannot independently prove the external client actually asked a person. Production systems should integrate a trusted consent mechanism. No real payment or dispatch occurs.

## 6. Security and threat model

| Threat | Implemented control | Remaining limitation |
|---|---|---|
| Cross-user data access | Bearer-derived ownership; user-filtered SQL; ownership-bound previews/orders | Keep tokens private and harden auth lifecycle |
| Prompt injection | Remove untrusted descriptions, instruct model to treat data as untrusted, prohibit model-controlled placement | Names/user text may still contain injection; model prompt not a security boundary |
| Stale/duplicate checkout | Revision/total/expiry checks, used flag, transaction | External consent must be trusted |
| Allergy/diet/budget violation | Domain eligibility and total checks at mutation, preview and placement | New one-order constraints rely on correct interpretation and restrict_order calls; no guarantee on model prose or cross-contact |
| Unsafe retry | Bounded retry on short 429 delay, preserve last confirmed cart summary, stop safely | No durable cross-process retry scheduler; ambiguous network failures require checking cart/order state |
| Secret exposure | Server-side provider key, opaque bearer digests, no preview ID in model history | Protect SQLite, sessionStorage and private env; deployment hardening pending |

The prompt's language and allergy-suggestion fallbacks mitigate some observed bad responses; they are not a complete language detector or a universal safety classifier.

## 7. Token optimization and provider failure

Version v3 shortens system instructions, removes schema title annotations from model-facing tool definitions while preserving validation rules, limits search output to four restaurant hits with three dishes each and menu output to twelve dishes, and sends compact JSON. Full MCP tools, domain checks and frontend cards remain available; truncated model-facing results can reduce initial recall and may require refinement.

The agent logs retry-after and available remaining/reset headers on HTTP 429. It may retry one short rate-limited model request before returning a clear rate-limit status, without re-executing a completed tool mutation. Long delays stop the current turn. A partial cart edit may have succeeded; the user must inspect current cart and request a new preview before confirmation. Avoid immediately rerunning an entire interrupted ordering turn.

Latest observed Groq request quota diagnostic: remaining requests 0, reset-requests 24h0m0s, retry-after 864 seconds. These are observed provider headers, not a claim that a new full daily allowance becomes available in 864 seconds. Provider capacity is external to this application.

## 8. Evaluation and known gaps

- 26/26 automated regression tests passed on the development machine (0.195 s, 23 December 2026). This includes user isolation, duplicate/stale/expired approval, budget rollback, reorder, compact schemas/results, restriction failures and rate-limit handling.
- Manual local smoke testing demonstrated conversational selection, quantity/budget enforcement, diet restriction handling, order preview, confirmation, simulated delivery and rejection of a stale confirmation.
- Baseline official evaluation: ten cases attempted, ten awaiting human review; review identified language, allergy-suggestion and search issues despite zero automated violations.
- v2 search/reply patch evaluation: six captured cases, one provider execution error and five awaiting review.
- v3 optimized agent: one live case attempted, interrupted by HTTP 429. Reported 1,029 prompt tokens and 604 completion tokens before interruption. This is not a completed benchmark.
- No verified official success rate, hidden-intent score, proven latency/cost improvement or production throughput is claimed.
- Complete at least 25 official cases (target all 40), review each case against its own expectations, retain error evidence, and report success, safety findings, tool counts, latency and cost assumptions. Keep distinct versions separate.
- Some conversational functionality, including cancellation and budget override, is incomplete; cancellation exists through authorized MCP/REST.

## 9. Deployment and future scaling

The Dockerfile and configuration examples support a single-instance prototype. Use private model secrets, permitted catalogue distribution, TLS, exact allowed MCP host configuration, persistent SQLite disk, correct MCP loopback URL and verified SSE/NDJSON proxy handling. Check external /health, authenticated MCP tool discovery, and the end-to-end order flow before advertising a hosted URL.

A public evaluation token endpoint must be enabled only as authorized by the contest. General public operation requires abuse/throttling controls, token lifecycle/revocation, stronger request validation, CSP, monitoring, migration and backup plans. For multiple workers/instances, use shared database/coordination rather than relying on process-local locks and SQLite. Future extensions include true provider-token streaming, additional language accessibility and optional voice features after mandatory evaluation is complete.

No API keys, private bearer tokens, user databases or restricted source data should be committed or exposed in reports. See README.md for reproducible setup and current project status.
