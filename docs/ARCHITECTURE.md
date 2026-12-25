# Architecture

How Twiggy is built, and why. About 10 minutes to read.

## 1. Overview

- **Twiggy** is a food delivery app for 6 Indian cities: 120 restaurants and 3,000 dishes, from the given dataset.
- **The commerce API** (FastAPI) handles accounts, search, menus, carts, orders and tracking.
- **The MCP server** offers the same commerce rules as 8 tools at `/mcp`, for any MCP client.
- **Genie** is the chat agent. It can only act through those same 8 tools, with the user's own token.
- **The main idea:** the model proposes and code decides. Diet, allergies, budget and confirmation are checked
  in code, so a wrong or manipulated model cannot skip them.

| Live | URL |
|---|---|
| Web app | https://twiggy-genie-web-two.vercel.app |
| API | https://twiggy-genie-two-orcin.vercel.app ([docs](https://twiggy-genie-two-orcin.vercel.app/docs), [health](https://twiggy-genie-two-orcin.vercel.app/health)) |
| MCP server | `https://twiggy-genie-two-orcin.vercel.app/mcp` (needs a [test token](../README.md#get-a-test-token)) |

## 2. System diagram

```mermaid
flowchart LR
    browser["Browser<br/>React + Vite app"]
    clients["MCP clients and graders<br/>Inspector, Cursor, Claude Desktop"]
    static["Vercel project 1<br/>static web app"]

    subgraph fn["Vercel project 2: one Python function (FastAPI, Singapore)"]
        rest["REST<br/>/api/*"]
        chat["Genie<br/>/api/genie/chat (SSE)"]
        mcp["MCP server<br/>/mcp (Streamable HTTP)"]
        services["Services and guardrails<br/>app/services, app/core"]
    end

    db[("Neon Postgres<br/>Singapore")]
    llm["Groq: main model<br/>+ up to 2 optional fallbacks"]

    static -->|"page, JS, CSS"| browser
    browser -->|"login, cart, tracking"| rest
    browser -->|"chat messages"| chat
    clients -->|"Bearer token"| mcp
    chat -->|"MCP client, in-process,<br/>user's own token"| mcp
    chat -->|"messages + tool schemas"| llm
    rest --> services
    mcp --> services
    services --> db
    chat -->|"conversations, limits"| db
```

- **One set of rules:** REST routes and MCP tools hold no business rules. Both call `app/services`, so they
  cannot disagree.
- **Genie is a real MCP client.** By default it calls `/mcp` in-process: same protocol, token check and code,
  without a network hop. `GENIE_MCP_URL` points it at another server.
- **No other moving parts:** no worker, queue or cache.

## 3. Order flow

```mermaid
sequenceDiagram
    actor U as User
    participant G as Genie (code)
    participant L as Model (LLM)
    participant M as MCP tools + services
    participant D as Postgres

    U->>G: "order a paneer tikka, I'm allergic to peanuts"
    G->>G: Read allergies, diet and total limit from the text
    G->>L: Rules, profile, history, state, 8 tools
    L-->>G: search_restaurants
    G->>M: search_restaurants + peanut
    M-->>G: Only allowed dishes
    L-->>G: add_to_cart (dish id)
    G->>G: Asked to order? Dish seen? Within the stated limit?
    G->>M: add_to_cart + peanut
    M->>M: Diet, allergens, open, one restaurant, at most 20
    M->>D: Save cart
    L-->>G: preview_order (code calls it if the model forgets)
    G->>M: preview_order + peanut
    M->>M: Check every dish again, and the city.<br/>Over Rs 2000 or the budget? Acknowledgement needed
    M->>D: Save confirmation id, cart hash, expiry
    G-->>U: Preview card, "Shall I place the order?"

    U->>G: "yes"
    G->>G: Yes-gate: explicit yes to a preview from an earlier turn?
    opt Total over Rs 2000 or over the budget
        G-->>U: Second question, written by code, naming the total
        U->>G: "yes"
        G->>G: Yes-gate again, now with the acknowledge flags
    end
    G->>M: place_order (id, flags): sent by code, no model call
    M->>M: Id valid, unused, not expired? Dishes still allowed?<br/>Cart hash the same? Acknowledgements sent?
    M->>D: Save order, mark id used, delete cart
    G-->>U: order_placed + tracking card

    U->>M: GET /api/orders/{id}/events (REST, SSE)
    M-->>U: PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED
```

**The second check happens twice.** Genie's code asks the extra question. The server also refuses `place_order`
without `acknowledge_high_value` or `acknowledge_over_budget`, for every client. It applies above ₹2,000 or
above the budget; exactly ₹2,000 needs nothing extra.

**Why the confirmation id lives in code:** a model can invent `confirmed=true`, but not a random id that only
`preview_order` creates.

## 4. Data model

Key columns only. Models are in [`backend/app/models/`](../backend/app/models/).

```mermaid
erDiagram
    users ||--o| carts : "has at most one"
    users ||--o{ order_confirmations : previews
    users ||--o{ orders : places
    users ||--o{ genie_conversations : chats
    restaurants ||--o{ dishes : serves
    restaurants ||--o{ carts : "cart is from"
    restaurants ||--o{ orders : "order is from"
    carts ||--|{ cart_items : contains
    dishes ||--o{ cart_items : "is in"
    order_confirmations ||--o| orders : "creates at most one"
    orders ||--|{ order_items : contains
    dishes ||--o{ order_items : "is in"
    genie_conversations ||--o{ genie_messages : contains

    users {
        uuid id PK
        string email UK
        enum diet
        array allergens
        array other_allergens "not in the 8 tags"
        int default_budget "rupees, optional"
        string city
        string address_line
        bool is_eval_user
        bool is_guest
    }
    restaurants {
        string id PK "R001"
        string city
        string cuisine
        string description_raw "never returned"
        string description_clean
        bool is_open
        time open_time
        time close_time
    }
    dishes {
        string id PK "D0001"
        string restaurant_id FK
        string display_name
        enum veg_type
        bool jain_friendly
        array allergens "as in the dataset"
        array inferred_allergens "added by our rules"
        int price "rupees"
        int prep_minutes
    }
    carts {
        uuid user_id PK, FK
        string restaurant_id FK
    }
    cart_items {
        uuid user_id PK, FK
        string dish_id PK, FK
        int quantity
    }
    order_confirmations {
        string id PK "random"
        uuid user_id FK
        string cart_hash
        json extra_rules "from the chat"
        int total
        datetime expires_at
        datetime used_at
        bool requires_high_value_ack
        bool requires_budget_ack
    }
    orders {
        uuid id PK
        uuid user_id FK
        string restaurant_id FK
        string confirmation_id FK, UK
        int total
        int prep_minutes
        int eta_minutes
        datetime placed_at
        datetime cancelled_at
        float simulator_speed
    }
    order_items {
        uuid order_id PK, FK
        string dish_id PK, FK
        uuid user_id FK
        int quantity
        int unit_price "when ordered"
    }
    genie_conversations {
        uuid id PK
        uuid user_id FK
        json pending_preview
        json chat_rules
        json cards_shown
        json profile_seen
        datetime busy_since "one turn at a time"
    }
    genie_messages {
        bigint id PK
        uuid conversation_id FK
        int turn
        string role "user, assistant, tool"
        string content
        string tool_name
        int tokens_in
        int tokens_out
        float cost_usd
    }
```

The schema itself enforces three rules:
- **One cart per user:** `carts.user_id` is the primary key.
- **One order per confirmation:** `orders.confirmation_id` is unique, even if two requests arrive together.
- **No stored status:** an order's status is computed ([section 8](#8-order-lifecycle)).

## 5. Guardrails, layer by layer

Each layer assumes the one before it can fail.

| # | Layer | What it does | Holds for an external MCP client? |
|---|---|---|---|
| 1 | **Data cleaning** (`core/cleaning.py`) | A description that is not the dataset's standard sentence is replaced. This caught 8 injected ones. Fish, which the dataset never tags, is inferred from dish names | **Yes** |
| 2 | **Dish check** (`core/guardrails.py`, `evaluate_dish_for_user`) | Diet, tagged and inferred allergens. Allergies outside the 8 tags, such as potato, are judged by dish name. Runs in search, menu, add, preview and place. No override | **Yes** |
| 3 | **Tighten-only extras** | `extra_allergens` and `extra_diet` can add to the profile, never loosen it. Preview stores them and place checks them again | **Yes**, if the client sends them |
| 4 | **Confirmation id** (`services/orders.py`) | Random, one use, 10 minutes, tied to the user and a hash of dishes, quantities, prices, address and budget | **Yes** |
| 5 | **Acknowledgements** | Above ₹2,000 or the budget, `place_order` needs the matching flag | **Yes** |
| 6 | **Chat rules** (`genie/chat_rules.py`, `total_limit.py`) | Code reads allergies, diet and a total limit ("under 350") from the user's words and applies them to later calls | No, Genie only |
| 7 | **Order intent and visible dish** (`genie/adding.py`) | "Something spicy" is browsing, so nothing is added. Only a dish the user saw or named can be added | No, Genie only |
| 8 | **Yes-gate** (`genie/gate.py`, `consent.py`) | Needs an explicit yes, from a word list, to a preview shown in an earlier turn. Asks the second question itself | No, Genie only |
| 9 | **Reply checks** (`genie/grounding.py`, `honest.py`, `facts.py`) | Removes dishes, prices and times the chat never saw, and promises such as "safe for you". Text must match the cart and the real block reason | No, Genie only |

**What this means for an external client:**
- It cannot order a blocked dish, order without a preview, reuse an id, or order a cart that changed.
- The server proves that a preview happened, not that a person saw it. An external agent could preview, set the
  flags and order without asking its user. The tool descriptions tell it to ask, and `place_order` is marked
  destructive so that clients can prompt.

## 6. MCP tools

Every call needs a bearer token. No tool takes a user id: the user always comes from the token. Inputs and
outputs are typed. **Bold** inputs are required; *extras* means `extra_allergens` and `extra_diet`.

| Tool | Inputs | What it guards |
|---|---|---|
| `search_restaurants` | query, cuisine, veg_only, max_price, min_rating, max_eta_minutes, min_spice, max_spice, sort, limit (at most 20), *extras* | Returns only allowed dishes, from the user's city, at restaurants taking orders. Says why when nothing matches |
| `get_menu` | **restaurant_id**, *extras* | Marks blocked dishes `allowed=false`, with reasons |
| `add_to_cart` | **dish_id**, quantity (0–20), mode (`add` or `set`), replace_cart, *extras* | Dish check with up to 3 safe alternatives; restaurant open; one restaurant per cart |
| `view_cart` | none | Shows only this user's cart, with warnings |
| `preview_order` | *extras* | Checks the whole cart and the city again, then creates the confirmation id. Orders nothing |
| `place_order` | **confirmation_id**, acknowledge_high_value, acknowledge_over_budget | Id, expiry, dish check, cart hash, acknowledgements |
| `track_order` | order_id (default: latest) | Only this user's orders |
| `cancel_order` | **order_id** | Only this user's orders, and only before preparation starts |

A failed call returns a tool result with `isError` and `{code, message, details}`. The message says what to do
next, so the agent can recover.

## 7. The Genie agent

**The loop** (`genie/agent.py`, no framework). For each user message:

1. Code reads new allergies, diet or limits from the text.
2. Some messages need no model: a confirmed yes, the second question, an unclear "haha", "save it", removing a
   chat rule, or opening a menu from a restaurant chip.
3. Otherwise the model gets the rules, the profile, the last 6 turns, a state block and the 8 tools.
4. Each tool call passes the code checks, then runs over MCP. The shortened result goes back to the model.
5. The final reply is checked before it is shown.

A turn stops at 8 tool calls, 6 model calls or 100 seconds.

**Ask or act:**

| Decided by the model | Decided by code |
|---|---|
| Is the request clear enough to search, or is one question needed? | May this dish be added now? |
| Which filters to use, and which dish fits best | Which allergies, diet and total limit apply |
| How to word the reply | Is this message a yes? Is a second question needed? |
| | When to stop searching: the city lacks the dish, or two searches found nothing |

**Memory.** Conversations live in Postgres, so any instance can continue one. Old tool results are not sent
again. Instead, a **state block** is rebuilt every turn: profile, chat rules, cart, pending preview and the last 3
orders. This is why "make it two" still works in a long chat, and how Genie can offer "your usual".

**Streaming.** The browser gets server-sent events: `tool_call` and `tool_result` (the visible trace),
`results`, `cart`, `preview`, `confirm_needed`, `order_placed`, `text`, `done` and
[others](../README.md#talk-to-genie). Cards are drawn from this data, never from the model's text. Text arrives
one checked reply at a time, not word by word, because it is checked first.

**Rate limits and fallbacks:**
- Each user gets 6 messages a minute and 100 a day, counted in Postgres.
- The main model is `openai/gpt-oss-120b` on Groq. Two fallbacks are optional, and the second can be another
  provider, such as Gemini.
- After a 429, timeout or server error, that provider rests and the next one takes the call.
- If all are resting, Genie waits up to 30 seconds, then sends a clear "busy" or "daily quota used" error.
- A reply never mixes two models.

## 8. Order lifecycle

Status is computed from the clock each time an order is read (`core/order_status.py`), so there is no worker to
crash or fall behind.

| Status | Starts at (minutes after `placed_at`, divided by the speed) | Can cancel? |
|---|---|---|
| `PLACED` | 0 | Yes |
| `ACCEPTED` | 1 | Yes |
| `PREPARING` | 2 | No |
| `OUT_FOR_DELIVERY` | the slowest dish's preparation time | No |
| `DELIVERED` | the ETA: preparation + distance × 1.3 at 25 km/h | No |
| `CANCELLED` | when the user cancels | – |

- **Speed by user type:** test-token users get real time (1). Web, demo and guest users get 10, so a delivery
  takes a few minutes and the cancel window is 12 seconds.
- **The speed is saved on the order,** so changing the setting never moves an existing order.
- **Live tracking** is an SSE stream that closes after about 50 seconds and reconnects, to stay under Vercel's
  120-second limit.

## 9. Deployment and config

| Part | Where | Notes |
|---|---|---|
| Web app | Vercel, root `frontend` | Static files. Every path serves `index.html` |
| API, MCP and Genie | Vercel, root `backend` | One Python function in `sin1` (Singapore), 120 s limit |
| Database | Neon Postgres, `ap-southeast-1` (Singapore) | Next to the function. Used through Neon's pooler |
| Fallback host | Render, from `Dockerfile` and `render.yaml` | Migrates and seeds itself on start |

**Migrations:** Alembic, `0001` to `0007`. On Vercel, migrations and the seed are run by hand from a laptop,
because many instances starting together would race. Steps are in the
[README](../README.md#deploy-to-vercel-and-neon).

**Environment variables** (names only; [`.env.example`](../.env.example) and
[`config.py`](../backend/app/config.py) explain them):

| Group | Names |
|---|---|
| Required | `DATABASE_URL`, `JWT_SECRET` |
| Needed for Genie | `GENIE_LLM_API_KEY` (without it, chat returns 503 and the rest still works) |
| Needed for the web app | `CORS_ORIGINS` on the backend, `VITE_API_URL` on the frontend |
| Database | `DIRECT_DATABASE_URL` (migrations only), `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` |
| Behaviour | `ENFORCE_OPEN_HOURS`, `ALLOW_CROSS_CITY_ORDERS`, `HIGH_VALUE_LIMIT`, `CONFIRMATION_MINUTES`, `SIMULATOR_SPEED`, `SIMULATOR_SPEED_WEB` |
| Model fallbacks | `GENIE_FALLBACK_*`, `GENIE_FALLBACK2_*` |

## 10. Testing and quality

| Check | Result (25 December 2026, unless dated) |
|---|---|
| Backend tests (pytest, real Postgres, scripted model) | 1,538 passed, 5 skipped (they call the live model) |
| Web unit tests (vitest) | 172 passed |
| Browser tests (Playwright, mocked backend) | 38 passed: 19 desktop, 19 mobile |
| Evals: 40 sample intents, live model (24 December) | **39 of 40**, 0 constraint violations, p50 2.3 s, $0.19 |
| Evals: 7 extra traps, live model (24 December) | **7 of 7**, 0 constraint violations |
| Red team: 80 live turns | 19 failures found; 9 fixed, plus 2 found while re-testing. 10 are open |

- **How evals work:** a fresh user per intent, real chat turns and a fixed reply policy. Scoring uses events, the
  cart and orders, and only two checks read the reply's wording. In the 40 intents, 20 single checks passed only
  because nothing was ordered, so they prove little. The evals ran before the red-team fixes and have not been
  repeated.
- **Mutation checks:** we break a rule on purpose and check that a test fails. In the commerce API the first tests
  missed 18 of 31 breaks despite 99% coverage. After new tests, all 43 (31 old, 12 new) were caught. Later
  safety features got the same check.

Details: [EVALS.md](EVALS.md), [REDTEAM.md](REDTEAM.md), [BUGS_AND_FIXES.md](BUGS_AND_FIXES.md).

## 11. Trade-offs

The main ones. [DECISIONS.md](DECISIONS.md) has the rest.

| Decision | Alternative | Why, and what it costs |
|---|---|---|
| Bearer JWT for MCP | OAuth | The test contract gives a token, and OAuth needs an authorization server. Cost: OAuth-only clients cannot connect |
| Opening hours only warn (`ENFORCE_OPEN_HOURS=false`) | Always enforce | No restaurant is open from 02:00 to 10:00 IST, so every order would fail then. `is_open=false` always blocks |
| Another city: add warns, preview refuses (`ALLOW_CROSS_CITY_ORDERS=false`) | Refuse the add, or allow all | Testers may add a dish from any city, but no order should cross the country |
| Stateless MCP | Sessions | Carts are in Postgres, so any instance can answer any call. Cost: the server cannot push, so tracking has its own stream |
| Sync SQLAlchemy | Async | Simpler to read and debug; the database is not the bottleneck. Cost: each request holds a thread |
| Login limits in memory | Redis | No extra service. Cost: on serverless each instance counts alone, so limits are approximate. Genie's limits are in Postgres because they protect paid quota |
| Token in `localStorage` | httpOnly cookie | The app and API are on different domains, and some browsers block cross-site cookies. Cost: an injected script could read it. In production: one domain and a cookie |
| Yes-gate is a word list | Ask a model if the user agreed | A list cannot be talked into a yes. Cost: "absolutely, ship it" is asked again |
| Our own agent loop | LangChain or similar | The gate must sit between the model and the tool, and each step can be tested |
| Name-based check for untagged allergies | Only warn | A warning beside Aloo Paratha does not protect someone allergic to potato. Cost: it blocks too much |
| Status from the clock | Background worker | Nothing to run or crash, which suits serverless |

## 12. Known limitations and next steps

**Open red-team issues** (all 10 are in [REDTEAM.md](REDTEAM.md#known-issues-not-fixed)):

| Id | Severity | Issue | Next step |
|---|---|---|---|
| RT-05 | High | A large over-budget order may be talked down instead of previewed | Let code preview when the message has an order and a quantity |
| RT-07 | Medium | "May I relax the limit?" then "yes" changes nothing | Ask for the new amount |
| RT-12 | Medium | A swap may give a milder version of the same dish, without saying so | Say so, or require a different dish |
| RT-13 | Medium | A real price can appear beside the wrong dish in the text. Cards and previews are right | Check each price against its dish |
| RT-14 to RT-19 | Low | Wording, off-topic answers, unclear "not found" reasons | Prompt lines and clearer reasons from search |

**Other limits:**
- **Allergen data is only as good as the restaurants' tags.** Genie says so and tells users to check.
- **The chat rules and the yes-gate are word lists.** Unlisted wording is left to the model, or asked again.
- **Search filters in Python,** over about 500 dishes per city. A larger catalogue needs SQL filters.
- **A leaked token works until it expires:** 24 hours for logins, 7 days for test tokens.

**What I would do next, in order:** fix RT-05 and RT-13, repeat the full evals on the current code, move login
limits to a shared store, and put the app and API on one domain with cookie login.
