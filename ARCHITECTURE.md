# Twiggy Genie architecture

## Boundaries

The API, controller and MCP transport run under one Uvicorn process. The browser uses authenticated REST for account management, manual browsing and direct cart controls. Natural-language commerce actions travel through the official MCP client, including when the server runs in the same process. External assistants enter through the same Streamable HTTP endpoint.

```mermaid
flowchart TD
  UI["React app"] -->|chat SSE| C["Genie controller"]
  UI -->|manual controls| R["FastAPI routes"]
  C -->|optional intent proposal| G["Gemini"]
  C -->|official client| M["/mcp"]
  E["External client"] -->|bearer| M
  M --> S["Commerce services"]
  R --> S
  S --> P["Policy and validation"]
  S --> D["PostgreSQL or SQLite"]
  D --> T["Status clock"]
  T -->|live SSE| UI
```

| Module | Responsibility |
| --- | --- |
| app/main.py | Application lifespan, REST, throttling and SSE |
| app/protocol.py | FastMCP transport, scoped identity, typed tools |
| app/auth.py | Argon2 password hashing and time-limited signed JWTs |
| app/db.py | Relational schema and transaction helper |
| app/policy.py | Dietary compatibility, allergen aliases, cart limits, distance |
| app/commerce.py | Filtered discovery, one-restaurant cart, preview and orders |
| app/planner.py | Local intent extraction and optional Gemini function calling |
| app/agent.py | Conversation state, MCP calls, preview and approval gate |
| app/group.py | Restricted shared ordering links |
| app/seed.py | Transactional JSON or CSV ingestion |
| web/src | Chat, live tool traces, browsing, shared orders and tracking |
| evals/run.py | HTTP-based evaluation and metric collection |

## Why confirmation lives in code

A prompt can guide a model, but it cannot lock a row, verify ownership or prevent two clients from checking out the same cart. The application implements a capability bound to a particular validated cart.

1. A transaction locks the user before modifying the cart. User identity is authenticated outside the model. The user record holds a versioned cart, active order constraints, profile and bounded conversation state. A rejected mutation rolls back.
2. Preview recalculates every dish, opening state, availability, dietary eligibility, ETA and final price. Prices enter as decimal INR, and comparisons and totals use integer paise. The demo charges no fees. A sorted snapshot includes quantity, identity, address, price, version and ETA.
3. The server issues a random single-use token with a five-minute default lifetime. The approvals table stores its digest, owner, snapshot digest, expiry and usage flag. The controller keeps the pending capability in private conversation state, excluded from the chat-history response.
4. A cart over ₹2,000 receives an acknowledgement challenge first. After the user accepts, preview consumes the challenge and issues the final token. This stage never creates an order.
5. Genie allows checkout only on an explicit positive reply to its current pending preview. Any other user turn removes that pending approval. The controller never exposes a placement function to the model. The web confirm button sends the same positive reply.
6. Placement locks the owner row and recomputes the snapshot before consuming the token. Token use, order snapshot, invite revocation and cart clearing commit in one transaction. Parallel attempts cannot place the same cart twice. Other previously issued previews become stale as soon as the version changes.

An external client can call both tools itself. The server can prove the preview existed and matched the cart. Independent proof of a human decision in a third-party assistant would require a trusted approval UI or signed human interaction outside this bearer-token contract.

## Ask versus act

The controller handles approvals, refusals, order lookups, cancellations and ordinal choices directly. The local parser extracts explicit instructions and constraints. When Gemini is enabled, the planner reconciles its proposal with those instructions before making any MCP call. A named dish takes priority over a generic model query. The planner combines allergy lists and keeps the tighter budget, ETA and diet limits. If Gemini times out or returns an invalid proposal, the local parser supplies the plan and the chat reports the fallback.

| Situation | Decision |
| --- | --- |
| “I’m hungry” without a useful constraint | Ask one question |
| “Suggest a quick meal” | Show up to six choices per page and wait |
| “Add one dosa to my cart” | Add a matching dish and ask whether to keep shopping |
| “No” after an add-on offer | Preview the cart and wait for separate approval |
| “No” after a preview | Stop checkout and keep the cart |
| “Make it two” with one cart line | Set absolute quantity and re-preview |
| “Make it two” with multiple possible targets | Ask which dish to edit |
| “Swap paneer for something less spicy” | Search below the previous spice level, then atomically replace and preview |
| “Yes” with no current preview | Refuse checkout and offer a review |
| Unknown or unverified allergen data | Exclude the dish for allergy-restricted requests |

Each account retains up to 40 chat messages, the current offer and any pending approval. A per-user async lock serializes Genie turns in a single process. The database remains authoritative across clients. The optional Gemini adapter receives only user-authored text. Free-form restaurant descriptions are discarded on import. Structured results are rendered as text. Responses are templated from actual tool output and streamed in chunks. No chain of thought or credentials are displayed.

## Catalogue and safety

The profile limits and any narrower request limits are intersected. An external caller must pass request-specific restrictions through the constraints input when adding a dish. JWT profile restrictions cannot be removed through a tool argument. An explicit vegetarian choice excludes eggs. Jain eligibility requires both vegetarian classification and a positive Jain label. Eggetarians can order vegetarian or egg dishes. The conservative ingredient alias groups can over-filter. Accuracy depends on catalogue labels and cannot account for kitchen cross-contact.

The default source is the organizer's twiggy_genie_v1 folder. The importer preserves source IDs and reads only the fields used for commerce. Restaurant descriptions, including embedded instructions, are discarded before persistence. The v1 is_open flag represents availability at the dataset snapshot. The descriptive open_hours field does not override it. Explicit opens and closes fields in other fixtures use India time and allow overnight windows. The original demonstration catalogue is reserved for regression tests.

Catalogue data is normalized at ingestion. Search narrows by the user's city and restaurant attributes and filters the city's dishes in memory. This is reasonable for the small supplied scale. Larger catalogues should use indexed relational attributes and geospatial queries. Without a supplied coordinate pair, the centroid of the catalogue's restaurants in that city represents the delivery point. The address is displayed but is not geocoded. Haversine distance and 22 km/h give travel minutes rounded up. Parallel preparation uses the longest dish prep time.

Order status is derived from persistent creation time and cancellation state. For a 120-second demo the transitions occur at 0, 12, 30, 74.4 and 120 seconds. Cancellation is possible until preparation starts. The simulated clock is independent of real-world ETA. A dedicated authenticated SSE request publishes status once per second and ends on cancellation or delivery. Browser fetch streaming supports bearer headers.

## Sharing and isolation

A 30-minute group link carries a random secret in its URL fragment. The server stores a digest. A contributor must have a session and can only fetch a filtered list and add one serving from the host's current restaurant. Both profiles and the host cart limits are checked on every contribution. The response excludes the host address, identity, order IDs and checkout credentials. The owner's open sharing panel checks for changes every three seconds. Each change increments the cart version. Clearing the cart, changing restaurant, saving a profile or placing an order ends the invite. Links are bearer capabilities. Give them only to intended invitees.

## Operations and limitations

Use one application worker for this build. Horizontal scaling would require a shared conversation lock, distributed throttling and coordinated schema migrations. Tables are created on first start with SQLAlchemy metadata. Use an explicit migration plan for schema upgrades. The grading endpoint is intentionally accessible without an existing account. Keep it on an isolated demo service and disable it elsewhere. Add upstream quotas and a data-retention policy before accepting public traffic. The included local defaults, bearer-only MCP interface and simulated purchase flow are for an engineering demonstration.
