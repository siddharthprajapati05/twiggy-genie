# Twiggy Genie

**[Try Twiggy Genie live](https://twiggy-genie-odcn.onrender.com/)** · [API docs](https://twiggy-genie-odcn.onrender.com/docs) · [Connect an MCP client](#connect-an-mcp-client)

Order a simulated meal through a streaming web chat or any Model Context Protocol (MCP) client that supports bearer authentication. Genie and external assistants use the same nine tools to search menus, update a cart and request approval before checkout.

> **You** — Order something spicy under ₹300 in 30 minutes, no peanuts, I'm vegetarian.
>
> **Genie** — 1 × Mysore Masala Dosa (Regular) from Sweet Corner 85 · ₹272 · about 18 min. Deliver to Bengaluru. Shall I place the order?

This example uses the local planner and the [Twiggy v1 catalogue](data/README.md). The catalogue covers **120 restaurants and 3,000 dishes across six cities**. Orders and deliveries are simulated. No payments are collected.

[Quick start](#quick-start) · [Try the demo](#try-the-demo) · [Architecture](#architecture) · [Evaluation](#evaluation) · [Configuration](#configuration) · [Deployment](DEPLOYMENT.md)

## Quick start

For a fresh clone, install **Python 3.12**, **Node.js 22.12+** and npm. The default setup uses SQLite and runs without a Gemini key.

```bash
git clone https://github.com/siddharthprajapati05/twiggy-genie.git
cd twiggy-genie
bash start.sh
```

Already in the project folder? Run just `bash start.sh`. The first launch creates `.venv`, installs dependencies, generates a private `.env` with a random JWT secret, downloads and verifies the [v1 ZIP](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) if needed, and builds React if the bundle is missing. The server seeds an empty database on startup.

| Local endpoint | What to expect |
| --- | --- |
| [Genie](http://127.0.0.1:8000) | Chat, Explore, Orders and the live cart |
| [Health](http://127.0.0.1:8000/health) | `catalogue` is `twiggy-v1`, with 120 restaurants and 3,000 dishes |
| [API docs](http://127.0.0.1:8000/docs) | Interactive FastAPI reference |
| `http://127.0.0.1:8000/mcp` | Streamable HTTP endpoint for authenticated MCP clients |

Leave the server running. For the Python commands below, open a second terminal in the project folder and run `source .venv/bin/activate`. Press **Ctrl+C** in the server terminal to stop it.

## Try the demo

### See a budget check in action

Open **Chat** and use the profile icon to choose Bengaluru, vegetarian, a peanut allergy and a ₹500 default budget. Leave the coordinates blank to reproduce the example above.

| Send this message | What Genie does |
| --- | --- |
| “Order something spicy under ₹300 in 30 minutes, no peanuts, I'm vegetarian.” | Calls `view_cart`, `search_restaurants`, `add_to_cart` and `preview_order`. Shows the ₹272 dosa and waits. |
| “Make it two.” | Rejects ₹544 because the request set a tighter ₹300 limit. The original serving stays in the cart. |
| “Preview my cart.” | Shows the current serving, total, ETA and delivery destination again. |
| “Yes.” | Places one simulated order and starts live tracking. |

The failed edit clears the pending chat approval. A “yes” immediately after that edit cannot place the earlier order.

### Explore other flows

- **Browse the full menu.** Explore shows 20 restaurant cards in the selected city. Open a card to see all 25 dishes, search by name or ID, or select **Can add now**. Restricted dishes show why they cannot be added. The cities are Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune.
- **Change an order.** In Mumbai, use a vegetarian profile with no allergies and a ₹1,500 budget. Try “Order paneer biryani”, “Make it two”, then “Swap the paneer for something less spicy”. Review both servings before saying “yes”.
- **Order together.** Add a dish, select **Invite friends to add food** and share the link privately. Guests can add compatible dishes from the same kitchen for 30 minutes. The host can revoke the link and controls checkout.
- **Use voice or Hinglish.** Dictate a request, review the transcript and send it. Try “Bhai ₹300 ke andar kuch spicy veg khana order kar do, peanuts nahi hone chahiye”. Speech support depends on the browser and may use an external service.
- **Repeat a favourite.** “Order my usual” picks the most frequent dish among the latest 20 orders after excluding cancellations. Genie checks it against the current profile before adding it.

Guest sessions are scoped to a browser tab. Sign up to return to an account later. Saving a profile clears the cart and chat, including pending approvals, while preserving order history.

## Connect an MCP client

### 1. Verify the server with the Python SDK

With the server running and the virtual environment active, run the included [smoke test](scripts/mcp_smoke.py).

```bash
python -m scripts.mcp_smoke --url http://127.0.0.1:8000 --city Bengaluru
```

The script creates its own test user, initializes the official MCP client, checks tool schemas, searches, reads a menu, adds a dish and verifies the preview total. It stops before placing an order.

### 2. Get a token for an external client

```bash
BASE=http://127.0.0.1:8000
curl -fsS "$BASE/api/eval/token" \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Bengaluru","budget":500}'
```

The response has the form `{"token":"…"}`. **Each request creates a fresh user.** Reuse the same token throughout a task to keep the cart, approvals and orders together. Keep the token out of Git, screenshots and shared logs.

Supported diets are `veg`, `jain`, `eggetarian` and `nonveg`. An optional `address` sets the delivery label. Supply both `lat` and `lon` for location-based ETA. For regular accounts, use `POST /api/auth/signup` with email, password and a nested profile, then `POST /api/auth/login`.

### 3. Connect with MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

Open the link printed by Inspector, choose **Streamable HTTP**, enter `http://127.0.0.1:8000/mcp` without a trailing slash and set the `Authorization` header to `Bearer <token>`. Connect and list tools.

For a hosted client, replace the local origin with your public HTTPS origin. Clients that require interactive OAuth discovery need an additional OAuth provider.

### Tool reference

The first three examples use the same Bengaluru profile and dosa as the walkthrough. For another search, use the IDs returned by that search. Prices are in INR, ETA is in minutes and spice runs from 0 to 5.

| Tool | Example arguments | Result |
| --- | --- | --- |
| `search_restaurants` | `{"city":"Bengaluru","veg":true,"max_price":300,"max_eta":30,"min_spice":3}` | Open venues and compatible dishes |
| `get_menu` | `{"restaurant_id":"R085"}` | Compatible menu and opening status |
| `add_to_cart` | `{"dish_id":"D2114","quantity":1,"constraints":{"budget":300,"max_eta":30,"allergens":["peanuts"]}}` | Updated cart |
| `view_cart` | `{}` | Items, total, ETA and any blocking issue |
| `preview_order` | `{}` | Current checkout details and approval ID |
| `place_order` | `{"confirmation_id":"<from preview>"}` | Receipt and order ID |
| `track_order` | `{"order_id":"<from receipt>"}` | Current status and cancellation eligibility |
| `cancel_order` | `{"order_id":"<from receipt>"}` | Cancellation before preparation begins |
| `order_history` | `{}` | Latest 20 orders, newest first |

**Search is read-only.** Pass request-specific limits again in `add_to_cart.constraints`. Profile rules always apply. A cart holds dishes from one restaurant. Use `operation` with `set` for an absolute quantity, `remove` for deletion or `swap` with the new `dish_id` and existing `replace_dish_id` for an atomic replacement.

## Architecture

```mermaid
flowchart TD
    UI["React web app"] -->|"Chat and SSE"| Genie["Genie controller"]
    UI -->|"Profile, catalogue, cart and tracking"| API["FastAPI routes"]
    Genie -->|"Interpret request"| Planner["Local planner or Gemini"]
    Genie -->|"Official Python client"| MCP["MCP server · /mcp"]
    Client["External MCP client"] -->|"Streamable HTTP + bearer token"| MCP
    MCP --> Commerce["Commerce rules and transactions"]
    API --> Commerce
    Commerce --> DB[("SQLite or PostgreSQL")]
```

The [controller](app/agent.py) decides when to call a tool, ask a question or wait for confirmation. If “make it two” could refer to several dishes, Genie asks which one to change. The [MCP server](app/protocol.py) and REST routes share the [commerce service](app/commerce.py) and [dietary rules](app/policy.py).

### Why checkout approval lives in code

1. **Preview.** The server rechecks ownership, opening status, price, ETA, diet, allergens and budget. It binds a single-use confirmation ID to the user and exact cart snapshot. The default expiry is five minutes.
2. **Ask.** Show the preview and wait for explicit approval. Above ₹2,000, the first preview returns an `acknowledgement_id`. After the first yes, pass it to `preview_order`, show the final preview and ask again.
3. **Commit.** Only a valid `confirmation_id` can place an order. The server consumes it in the same transaction that creates the order. Changed carts, expired IDs, replayed IDs and IDs belonging to another user fail.

External clients must collect the user's approval themselves. The server can validate the ID and cart state but cannot observe what someone said in another assistant.

Restaurant descriptions are discarded at import, including any embedded instructions. The v1 `is_open` flag determines availability. ETA combines preparation time with travel at 22 km/h from the restaurant to the supplied coordinates or the city restaurant centroid. The simulator runs independently of ETA and streams updates through server-sent events (SSE).

`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`

See [ARCHITECTURE.md](ARCHITECTURE.md) for transaction boundaries, authentication and deployment limits. Allergen checks rely on catalogue labels and cannot establish kitchen cross-contact.

## Evaluation

### Recorded results on the 40 supplied v1 intents

| Metric | [Local planner](evals/official-results.json) | [Gemini enabled](evals/gemini-local.json) |
| --- | ---: | ---: |
| Tasks passed | **39 / 40 (97.5%)** | **39 / 40 (97.5%)** |
| Detected constraint violations | 0 | 0 |
| Mean MCP tool calls per task | 2.67 | 2.67 |
| Mean chat latency per task | 235.6 ms | 1,683.8 ms |
| Reported LLM input / output tokens | 0 / 0 | 11,625 / 798 |
| Estimated LLM cost | USD 0 | Unavailable without token prices |

Both runs used the [project scorer](evals/official.py) and SQLite. The local planner ran in process. The Gemini run used a temporary local HTTP server at revision `7845def` with real model requests. Gemini supplied 28 plans, 11 turns used the local fallback, and Genie handled one ambiguous request directly. The [earlier Render run](evals/render-check.json) scored 26/40 before the planner changes. Hosted performance can differ. These measurements exclude hidden grading tasks.

Each case starts with a fresh profile and sends the supplied message unchanged. The runner checks streamed events, cart contents and order history. It never inserts a “yes”. Timing covers streamed chat turns, excluding setup and final inspection. Rejected calls count toward tool usage. Violations are counted once per category per task.

The run produced **17 previews, 6 clarifying questions and 17 refusals**. The adapter accepted 16 refusals because the source catalogue had no eligible match. The pass rate measures task handling, including safe refusals.

- **Case 5 remains unresolved.** The Pune profile has a ₹400 budget and requests ten paneer biryanis. The expected outcome requires a second review above ₹2,000. There is no matching Pune offer and the budget prevents checkout. Genie declined. A separate [integration check](scripts/check_official.py) verifies two approvals and replay protection with a ₹3,000 budget.
- **Case 15 exposed a search bug.** A Chicken Kathi Roll from Biryani Express 93 matched “chicken biryani” because the search combined words from the dish and venue. Genie now requires the food terms to match together in a dish or cuisine. It asks for an alternative when no match exists.

### Reproduce the checks

```bash
source .venv/bin/activate
python -m unittest discover -v
python -m scripts.check_official
python -m evals.run --in-process --output evals/latest.json
```

The first command after activation runs the contract and planner tests. The next checks all 3,000 dish IDs, restrictions, injected descriptions, quantity changes, swaps and checkout. The final command runs all 40 supplied requests against a temporary database. **It exits nonzero for any failed task**, including case 5. The saved report stays unchanged.

To measure a running test service, use `python -m evals.run --url http://127.0.0.1:8000`. It creates disposable users on that service. With a configured Gemini key this can consume model quota. To run the separate developer fixtures, use `python -m evals.run --in-process --file evals/practice.json`.

For a deployed simulator, set `BASE` to its HTTPS origin and run the following checks. The first stops at a preview. The second creates disposable profiles, places and cancels a simulated order, and checks the two approval stages, group access, all seven allergen categories and cart isolation.

```bash
BASE=https://twiggy-genie-odcn.onrender.com
python -m scripts.mcp_smoke --url "$BASE" --city Bengaluru
python -m scripts.mcp_edges --url "$BASE"
```

## Configuration

Edit the root `.env` and restart the server. Keep secrets out of Git and frontend variables. See [.env.example](.env.example) for the complete template.

| Setting | Purpose |
| --- | --- |
| `DATABASE_URL` | Defaults to `sqlite:///./official.db`. For PostgreSQL, include your provider's SSL options. |
| `DATA_DIR` | Defaults to `twiggy_genie_v1`. See [data setup](data/README.md) for offline import. |
| `GEMINI_API_KEY`, `LLM_MODEL` | Optional Gemini function calling. `auto` prefers `gemini-3.5-flash-lite` with minimal thinking when listed. Set a model name to override selection. |
| `JWT_SECRET` | Generated locally. Set a persistent random secret on the host. |
| `PUBLIC_URL`, `FRONTEND_URL` | Trusted API and browser origins. Use the same HTTPS origin for a single hosted service. |
| `MCP_SERVER_URL` | Leave blank for internal loopback. Override only for a trusted Twiggy server sharing identities and data. |
| `EVAL_TOKEN_ENABLED` | Enables guest creation and the test-token endpoint. Disable outside isolated demo or grading environments. |
| `SIMULATOR_SECONDS`, `CONFIRMATION_TTL_SECONDS` | Default delivery simulation and preview lifetime are 120 and 300 seconds. |
| `INPUT_USD_PER_MILLION`, `OUTPUT_USD_PER_MILLION` | Set both rates to estimate Gemini cost. Missing prices produce a null estimate. |
| `VITE_API_URL` | Set at build time only when hosting React separately. |

With Gemini enabled, Google receives the current message and up to four earlier user messages. The controller keeps tool results, bearer tokens and confirmation IDs out of the model prompt. If the model request fails, Genie reports the fallback and uses the local planner, which has a limited food vocabulary.

### Development and troubleshooting

| Situation | What to do |
| --- | --- |
| Python defaults to an older version | Run `PYTHON=python3.12 bash start.sh` when creating the environment. |
| UI changes are missing | Run `REBUILD=1 bash start.sh`. For hot reload, keep the backend running and use `cd web && npm ci && npm run dev` in another terminal. |
| Health shows the old demo catalogue | Check `DATA_DIR` and use a fresh `DATABASE_URL`. Keep the old `twiggy.db` for previous accounts. Restart and open a fresh browser session. |
| MCP returns 401 | Send `Authorization: Bearer <token>` to the same instance that issued the token. A newly issued evaluation token starts a different user. |
| Test-token endpoint returns 404 | Check `EVAL_TOKEN_ENABLED` on the isolated test instance and restart after changes. |

For **Docker Compose**, set `TWIGGY_POSTGRES_PASSWORD` in your private `.env`. Use `openssl rand -hex 32` for a new volume or the existing database password for a reused volume. Run `docker compose up --build` to start PostgreSQL 16 and the web service.

[Deployment checklist](DEPLOYMENT.md) · [Architecture notes](ARCHITECTURE.md) · [Frontend licenses](web/licenses/)
