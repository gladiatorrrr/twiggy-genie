# Twiggy

Food delivery in 6 Indian cities, ordered by chatting. Three parts: a commerce API, an MCP server with
8 tools, and Genie, a chat agent that orders through those same tools.

| Live | |
|---|---|
| Web app | https://twiggy-genie-web-two.vercel.app (choose "Continue as guest", or a [demo account](#test-logins)) |
| MCP server | `https://twiggy-genie-two-orcin.vercel.app/mcp` (needs a [test token](#get-a-test-token)) |
| API docs | https://twiggy-genie-two-orcin.vercel.app/docs |

**New here?** [ARCHITECTURE.md](ARCHITECTURE.md) explains how it works in about 10 minutes.

**On this page:** [features](#feature-status) · [setup](#run-it-locally) · [test logins](#test-logins) ·
[test token](#get-a-test-token) · [MCP clients](#connect-an-mcp-client) · [Genie](#talk-to-genie) ·
[eval results](#evals) · [known limitations](#known-limitations) · [deploy](#deploy-to-vercel-and-neon) ·
[all docs](#docs)

## Feature status

| | Feature | Status | Where to see it |
|---|---|---|---|
| M1 | Accounts and profile: address, diet, allergies, budget | Done | Sign up, or `/profile` in the web app; `/api/auth/*`, `/api/me` |
| M2 | Search filters, menus, carts, order simulator | Done | Home and chat; [Order something](#order-something) |
| M3 | MCP server: 8 typed tools, per-user token, confirmation id | Done | [Connect an MCP client](#connect-an-mcp-client) |
| M4 | Genie: edits over several turns, one question when unclear, preview, waits for "yes" | Done, with [known gaps](#known-limitations) | Web app chat; [Talk to Genie](#talk-to-genie) |
| M5 | Guardrails in code: allergens, diet, second check over ₹2,000, injected text ignored | Done | [Guardrails, layer by layer](ARCHITECTURE.md#5-guardrails-layer-by-layer) |
| M6 | Eval script: 40 intents and 7 extra traps, end to end | Done | [Evals](#evals), [docs/EVALS.md](docs/EVALS.md) |
| G1 | Streaming replies with a readable tool trace | Done | The tool steps above each reply in the chat |
| G2 | Preference memory from past orders | Partial: offers "your usual" from the last 3 orders, but does not learn tastes | Order once, then open a new chat |
| G3 | Live tracking in the chat | Done | The tracking card after an order |
| Bonus | Voice in and out | Done, where the browser supports it (Chrome does) | The mic next to Send; the speaker button next to `EN \| हिंदी` |
| Bonus | Hinglish | Done. Partial in Hindi script: dish names in it are not matched | Type "bhai kuch spicy veg khana bhej do, 300 ke andar" |
| Bonus | Group orders; time or weather suggestions | Not built | |

## Run it locally

Needs Docker and [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 if it is missing.

```bash
cp .env.example .env        # then set JWT_SECRET (the file says how)
docker compose up -d --wait # Postgres 16 on port 5434

cd backend
uv sync
uv run alembic upgrade head
uv run python -m scripts.seed
uv run uvicorn app.main:app --reload
```

`.env` needs only `JWT_SECRET` to start. Add `GENIE_LLM_API_KEY` (a [Groq](https://console.groq.com) key) to chat
with Genie; without it everything else still works. [.env.example](.env.example) lists and explains every
setting.

API docs: http://localhost:8000/docs

The web app, in a second terminal (needs Node 22 or later):

```bash
cd frontend
npm install
npm run dev                  # http://localhost:5173; passes /api to the backend on port 8000
```

## Test logins

Three demo accounts, for trying the web app. **The passwords are for this demo only.** Anyone can
use these accounts, so a cart may not be empty; "Continue as guest" on the login page makes a
fresh account of your own instead.

| Email | Password | Profile |
|---|---|---|
| `demo.veg@example.com` | `genie-demo-2026` | vegetarian, peanut allergy, Bengaluru, budget ₹500 |
| `demo.jain@example.com` | `genie-demo-2026` | Jain, Mumbai, budget ₹600 |
| `demo.nonveg@example.com` | `genie-demo-2026` | non-veg, egg allergy, Pune, budget ₹800 |

They already exist on the live web app. For a local copy, create them, or put them back as they were, with `cd backend && uv run python -m scripts.demo_users`.
It resets the password, profile and cart, and keeps past orders, so "your usual" has something to
offer. Safe to run again.

## Get a test token

This creates a fresh user with the given profile. No login is needed.

```bash
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
# {"token": "..."}
```

For the live server, use `https://twiggy-genie-two-orcin.vercel.app/api/eval/token`.

Send it as `Authorization: Bearer <token>`. It lasts 7 days. `diet` is `veg`, `jain`, `eggetarian`
or `nonveg`; `city` is Bengaluru, Chennai, Delhi, Hyderabad, Mumbai or Pune.

## Connect an MCP client

The MCP server is at `/mcp` (Streamable HTTP) and needs the token above on every request. For the live
server, replace `http://localhost:8000` with `https://twiggy-genie-two-orcin.vercel.app`, and get the token
from there too.

| Tool | What it does |
|---|---|
| `search_restaurants` | Finds dishes that are safe for the user, with filters |
| `get_menu` | Every dish of one restaurant, with reasons for the ones that are blocked |
| `add_to_cart` | Adds, changes or removes a dish |
| `view_cart` | The cart, total, delivery time and warnings |
| `preview_order` | Checks the cart and returns a `confirmation_id` |
| `place_order` | Orders. Refused without a valid `confirmation_id` |
| `track_order` | Status and timeline. Without an id, the latest order |
| `cancel_order` | Cancels, until preparation starts |

**MCP Inspector**

```bash
npx @modelcontextprotocol/inspector --web --transport http \
  --server-url http://localhost:8000/mcp --header "Authorization: Bearer <token>"
```

It prints a link. Open it, switch the server on, and choose Tools.

Here a user with an egg allergy tries to add Egg Fried Rice (`D1456`). It is refused with
`ALLERGEN_BLOCKED` and three safe dishes from the same restaurant:

![MCP Inspector: add_to_cart refused with ALLERGEN_BLOCKED and three alternatives](docs/images/allergen-block.png)

**Cursor**: in `~/.cursor/mcp.json`

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://localhost:8000/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

**Claude Desktop**: Settings, Developer, Edit Config, then restart Claude. It needs Node.js.
[mcp-remote](https://github.com/geelen/mcp-remote) adds the header. The token is in `env` because
some versions break arguments that contain spaces.

```json
{
  "mcpServers": {
    "twiggy": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:8000/mcp", "--header", "Authorization:${AUTH_HEADER}"],
      "env": { "AUTH_HEADER": "Bearer <token>" }
    }
  }
}
```

**Smoke test**: gets its own tokens and runs 17 checks, most of them traps.

```bash
cd backend
uv run python -m scripts.mcp_smoke http://localhost:8000
```

## Order something

| Step | Request |
|---|---|
| Search | `GET /api/restaurants?query=dosa&max_price=300&max_eta_minutes=40` |
| Menu | `GET /api/restaurants/R001/menu` |
| Add to cart | `POST /api/cart/items` `{"dish_id": "D0001", "quantity": 1}` |
| Preview | `POST /api/orders/preview` returns a `confirmation_id` |
| Place | `POST /api/orders` `{"confirmation_id": "..."}` |
| Track, cancel | `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel` |

`{"dish_id": "D0001", "quantity": 0, "mode": "set"}` removes a dish from the cart.

**Rules from a conversation.** Search, menu, add to cart and preview also take optional
`extra_allergens` (a list, such as `["milk"]`) and `extra_diet`. They are for allergies or a diet
the user stated in a chat but not in their profile, and they **only tighten**: the profile's
allergies always apply too, and the stricter diet wins, so `extra_diet=nonveg` never lets a veg
user order meat. Over REST they are query parameters for search and menu
(`?extra_allergens=milk&extra_diet=veg`) and body fields for `POST /api/cart/items` and
`POST /api/orders/preview`. The same 4 MCP tools take them as arguments; the tool names and every
other parameter are unchanged. A preview's extra rules are checked again by `place_order`.

## Talk to Genie

Genie is Twiggy's chat agent. It orders through the same 8 MCP tools as any other client, with the
user's own token, and never orders without an explicit yes to a preview it showed.

```bash
curl -N -X POST http://localhost:8000/api/genie/chat \
  -H "Authorization: Bearer <token>" -H "Content-Type: application/json" \
  -d '{"message": "spicy veg under 300 in 30 minutes"}'
```

The reply is a stream of server-sent events. Send the `conversation_id` from `start` with the next
message to continue the conversation.

| Event | Data |
|---|---|
| `start` | `conversation_id`, `turn`, `profile` (the diet, allergies, city and budget this turn used) |
| `text` | `delta`: the next piece of Genie's reply |
| `tool_call` | `id`, `name`, `args` |
| `tool_result` | `id` (the same as its `tool_call`), `name`, `ok`, `summary`, `code` of a refused call; `blocked: true` if Genie's code stopped it (for example `NO_ORDER_INTENT` or `DISH_NOT_SHOWN` for `add_to_cart`) |
| `results` | after `search_restaurants` or `get_menu`: `id` (its `tool_call`), `tool`, `data`: exactly the cleaned result the model received, for the web app's dish cards |
| `cart` | the cart after a change |
| `preview` | `confirmation_id`, `total`, `items`, `restaurant`, `delivery_address`, `eta_minutes`, `required_acknowledgements`, `warnings` |
| `chat_rules` | allergies and a diet the user stated in this chat, found by Genie's code: `allergens`, `other_allergens`, `diet`, and a total limit, `max_total` |
| `save_offer` | `allergens` from the chat that Genie offers to save to the profile; it saves only after "save it" |
| `profile_updated` | the profile's `allergens` and `other_allergens` after Genie saved them |
| `confirm_needed` | the second question for a large or over-budget order: `confirmation_id`, `total`, `required_acknowledgements`, `high_value_limit`, `budget` |
| `order_placed` | `order_id`, `status`, `total`, `eta_minutes`, `restaurant_name` |
| `error` | `code`, `message`, `retry_after` (seconds, when known). `GENIE_BUSY`: a per-minute limit, try again shortly. `GENIE_QUOTA_EXHAUSTED`: the daily quota is used up. `GENIE_UNAVAILABLE`: the AI service failed, or sent a reply Twiggy could not use |
| `done` | `models` that answered, `tokens_in`, `tokens_out`, `cost_usd`, `llm_calls`, `tool_calls`, `waited_seconds`, `latency_ms` |

**Allergies said in the chat are enforced in code.** After each message, Genie's code (not the
model) looks for statements such as "I'm allergic to milk", "no peanuts", "dairy-free" or
"I'm vegetarian". What it finds is kept on the conversation, only ever added to, and sent as
`extra_allergens` and `extra_diet` with every search, menu, cart and preview call, whatever the
model sends. The model is not shown `extra_diet` at all; menus reach it as the allowed dishes plus
the blocked ones by name, with reasons. Genie then offers once to save new allergies to the profile, and saves them only
when the user says "save it".

Genie also sees the user's last 3 orders, so in a new conversation it can offer "your usual". It
never adds or orders one unless the user asks.

**Track an order live:** `GET /api/orders/{id}/events`, with the token, streams a `status` event
(the whole order and its timeline) on connect and on every change. Each stream ends after about 50
seconds with `end` and `reason: "reconnect"`, because Vercel stops a function after 120; open it
again. `reason: "final"` means the order was delivered or cancelled.

**Order speed.** Eval users (the graders' tokens) keep real time, `SIMULATOR_SPEED=1`. Everyone in
the web app, demo and guest accounts included, gets `SIMULATOR_SPEED_WEB=10`, so a demo order is
delivered in a few minutes. Each order keeps the speed it was placed with.

**Set it up.** Genie needs an OpenAI-compatible LLM. The default is Groq with `openai/gpt-oss-120b`.
Create a key at [console.groq.com](https://console.groq.com) under API Keys, and put it in `.env`
(locally) and in Vercel's environment variables (deployed):

```
GENIE_LLM_API_KEY=gsk_...
# Optional: tried in order when the one before is rate limited (429).
GENIE_FALLBACK_MODEL=openai/gpt-oss-20b
GENIE_FALLBACK_PRICE_IN_PER_M=0.17
GENIE_FALLBACK_PRICE_OUT_PER_M=0.36
GENIE_FALLBACK2_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
GENIE_FALLBACK2_MODEL=<a Gemini Flash model id>
GENIE_FALLBACK2_API_KEY=<a key from aistudio.google.com/apikey>
```

Without a key, `/api/genie/chat` answers 503 `GENIE_UNAVAILABLE`; everything else still works.
`uv run python -m scripts.llm_probe` makes one real call and prints the provider's rate limits
(`--fallback` for the fallback). Each user may send 6 messages a minute and 100 a day
(`GENIE_TURNS_PER_MINUTE`, `GENIE_TURNS_PER_DAY`).

### The web app

`frontend/` is a React app for Genie. Dish and restaurant cards are drawn from the `results`
event's data, never by reading Genie's text. Every button only sends a chat message or calls the
API: **Add** sends `add D0464`, **Preview order** asks for the preview, **Confirm order** sends
"yes". Genie's code gate still decides whether anything is ordered.

**Home** shows real data from the search API, already filtered for the user's diet and allergies:
the city's cuisines, top rated dishes, and restaurants with distance and opening hours. Loading it
uses no AI. A tap sends one message in a new chat; "Order by voice" only opens the mic. The food
drawings are our own SVG (`components/FoodArt.tsx`), and the fonts (Baloo 2, Inter) are open
licence and served by the app.

A restaurant's chip opens its menu in the chat. The diet and "This chat" badges show what Genie
checks, and a rule said in the chat can be removed there. The logo opens Home and
**New chat** a fresh chat; earlier chats stay under "Recent chats" in that tab until you sign out.

| | |
|---|---|
| ![Home screen](docs/images/home-desktop.png) | ![Top rated dishes and restaurants near you](docs/images/home-food-desktop.png) |
| ![Login page](docs/images/landing-desktop.png) | ![Search results as dish cards](docs/images/results-desktop.png) |
| ![Menu with dishes blocked for dairy](docs/images/menu-blocked-desktop.png) | ![Checkout card](docs/images/checkout-desktop.png) |
| ![Second check for an over-budget order](docs/images/second-check-desktop.png) | ![Live order tracking](docs/images/tracking-desktop.png) |

On a phone (375 px):

| | | |
|---|---|---|
| ![Home on a phone](docs/images/home-mobile.png) | ![Dishes on a phone](docs/images/home-food-mobile.png) | ![Cart as a bottom sheet](docs/images/cart-mobile.png) |

**Speak to Genie.** The mic next to Send turns speech into text with the browser's own speech
recognition (`EN` for Indian English, `हिंदी` for Hindi). The words only fill the message box: you
check them and press Send. The browser may send the audio to its own online service. Browsers
without speech recognition show no mic.

**Genie speaks back.** The speaker button next to `EN | हिंदी`, on Home and in the chat, reads replies
with the browser's own voices: Indian English, or Hindi for a Hindi or Hinglish reply or when `हिंदी`
is chosen. It is off by default and says a short version. For a preview it says the dishes, the total,
the delivery time and "Say or type yes to confirm". Genie is silent while the mic listens. Browsers
that cannot speak show no button.

Food marks: a green circle for veg, an amber-brown oval for egg, a maroon triangle for non-veg. An
egg dish never gets the veg or the non-veg mark. Allergen tags include the ones Twiggy infers (fish
in a fish fry), because those are what the checks use.

**Tests.** The normal suite uses a scripted model and no quota. To try 5 sample intents with the
real model:

```bash
cd backend && GENIE_LIVE_TESTS=1 uv run pytest tests/test_genie_live.py -v -s
```

## Errors

Every error has the same shape. `message` says what went wrong and what to do next.

```json
{"code": "CART_EMPTY", "message": "The cart is empty. Add a dish with add_to_cart.", "details": {}}
```

| Code | HTTP | Meaning |
|---|---|---|
| `VALIDATION_ERROR` | 422 | A field is missing or wrong. `details.fields` names each one |
| `BAD_REQUEST` | 400 | The request could not be read |
| `UNAUTHENTICATED` | 401 | The token is missing, invalid or expired |
| `INVALID_CREDENTIALS` | 401 | Wrong email or password |
| `EMAIL_TAKEN` | 409 | The email already has an account |
| `RATE_LIMITED` | 429 | Too many login or test-token requests. See `details.retry_after_seconds` |
| `ROUTE_NOT_FOUND` | 404 | No such URL |
| `METHOD_NOT_ALLOWED` | 405 | The URL exists, but not for this method |
| `SERVICE_UNAVAILABLE` | 503 | The database is down (`/health` only) |
| `INTERNAL_ERROR` | 500 | A bug on our side |
| `RESTAURANT_NOT_FOUND` | 404 | No restaurant has this id |
| `DISH_NOT_FOUND` | 404 | No dish has this id |
| `ALLERGEN_BLOCKED` | 409 | The dish contains something the user is allergic to. `details.alternatives` has up to 3 safe dishes |
| `DIET_BLOCKED` | 409 | The dish does not fit the user's diet. Also gives `details.alternatives` |
| `RESTAURANT_CLOSED` | 409 | The restaurant is not taking orders. Also gives `details.alternatives` |
| `OUT_OF_CITY` | 409 | The restaurant is not in the user's city |
| `DIFFERENT_RESTAURANT` | 409 | The cart has food from another restaurant. Needs `replace_cart=true` |
| `QUANTITY_LIMIT` | 409 | Too many of one dish |
| `CART_EMPTY` | 409 | Nothing to preview or order |
| `CONFIRMATION_INVALID` | 409 | Unknown, replaced, or another user's confirmation id |
| `CONFIRMATION_EXPIRED` | 409 | More than 10 minutes since the preview |
| `CONFIRMATION_USED` | 409 | Already ordered. `details.order_id` has the order |
| `CART_CHANGED` | 409 | The cart, a price, the address or the budget changed since the preview |
| `HIGH_VALUE_ACK_REQUIRED` | 409 | Total above ₹2,000. `details.required_acks` lists every missing acknowledgement |
| `OVER_BUDGET_ACK_REQUIRED` | 409 | Total above the user's budget. Same `details` |
| `ORDER_NOT_FOUND` | 404 | No such order, or it belongs to another user |
| `CANNOT_CANCEL` | 409 | Preparation has started, or the order is already cancelled |
| `CONVERSATION_NOT_FOUND` | 404 | No such Genie conversation, or it belongs to another user |
| `TURN_IN_PROGRESS` | 409 | Genie is still answering the last message in this conversation |
| `GENIE_UNAVAILABLE` | 503 | Genie has no LLM configured, or the AI service could not be reached |
| `GENIE_BUSY` | 503 | Every configured model is at a per-minute limit. Sent as an `error` event with `retry_after` (seconds); try again then |
| `GENIE_QUOTA_EXHAUSTED` | 503 | Every configured model has used its daily quota. Sent as an `error` event with `retry_after`; try again later, or add a fallback provider |

## Check it

```bash
cd backend
uv run pytest               # uses its own database, twiggy_test
uv run ruff check . && uv run ruff format --check .
uv run python -m scripts.audit_data   # rebuilds docs/DATA_QUALITY.md

cd ../frontend
npm test                    # vitest: route guard, event stream, chat states, cards, tracking
npm run build               # type-checks, then builds
```

Browser tests run against the web app (`npm run dev`) with the backend mocked in the browser
(`frontend/e2e/mock.ts`), so they need no backend and no LLM quota. Its Genie turns are recorded,
with search and menu data captured from the real API. `SCREENSHOTS=1` also saves the README
screenshots to `docs/images/`:

```bash
cd frontend
npx playwright install chromium     # once
npx playwright test                 # sign-in flow and every screen, desktop (1440) and mobile (375)
SCREENSHOTS=1 npx playwright test screens
```

The live smoke test (guest, ask, preview, confirm, tracking) uses the real Genie and so LLM quota,
about 5 requests. It runs only with `LIVE=1`, against a local or a deployed app:

```bash
LIVE=1 BASE_URL=http://localhost:5173 npx playwright test smoke --project=desktop
LIVE=1 BASE_URL=https://<web-app>.vercel.app npx playwright test smoke
```

### Evals

`backend/scripts/eval.py` runs intents end to end through Genie, with a fixed reply policy, and
scores them from events, tool calls, the cart and orders. Method and results:
[docs/EVALS.md](docs/EVALS.md).

```bash
cd backend
uv run python -m scripts.eval --ids 1,4,5,6,11      # or all 40; --extra for our own traps
```

**Final run, submitted code** (2026-12-25, gpt-oss-120b on Groq, local app):

| | Passed | Violations (allergen, diet, budget, unconfirmed order) | Tool calls per task | Latency p50 / p95 | Tokens in / out | Cost |
|---|---|---|---|---|---|---|
| 40 sample intents | **40 of 40 (100%)** | 0, 0, 0, 0 | 2.83 | 1.9 s / 3.4 s | 592,582 / 27,156 | $0.215 |
| 7 traps (injections, ₹2000+, chat-only allergy, Hinglish, browsing) | **7 of 7** | 0, 0, 0, 0 | 3.71 | 1.9 s / 3.0 s | 107,410 / 5,351 | $0.039 |

- **The run before it** (2026-12-24) passed 39 of 40. #29, chicken biryani in Pune, which has none, failed
  because Genie asked again instead of picking a dish. One run each, so one or two tasks can be noise.
- **An eval failure and its fix:** in the first full run, #35 asked for dinner "under 350" and Genie ordered ₹415,
  taking the limit as a price per dish. Now code adds up the cart and refuses anything over the stated total
  (C29 in [BUGS_AND_FIXES.md](docs/BUGS_AND_FIXES.md)).
- **Not perfect:** 20 of the 40 ended without an order, so 15 single checks passed only because there was nothing
  to check. 19 intents got a question the scorer calls unnecessary.
- **Details:** per-intent tables and the scorer changes are in [docs/EVALS.md](docs/EVALS.md).

## Deploy to Vercel and Neon

The API and `/mcp` run as one Python function on Vercel. The database is Neon Postgres. Both are in
Singapore: `backend/vercel.json` pins the function to `sin1`, which is AWS `ap-southeast-1`.

**1. Neon.** Create a project in AWS Singapore (`ap-southeast-1`), Postgres 16. Under Connect,
copy the connection string twice: with connection pooling on (the host contains `-pooler`) and off.

**2. Create the tables and load the dataset, from your laptop.** Vercel never does this. Run it once
now, and again after any new migration. Both steps are safe to repeat. `read -s` keeps the
passwords out of your shell history.

```bash
cd backend
read -rs -p "Pooled URL: " DATABASE_URL && echo && export DATABASE_URL
read -rs -p "Direct URL: " DIRECT_DATABASE_URL && echo && export DIRECT_DATABASE_URL
uv run alembic upgrade head        # uses DIRECT_DATABASE_URL: migrations need no pooler
uv run python -m scripts.seed      # uses DATABASE_URL
unset DATABASE_URL DIRECT_DATABASE_URL
```

These override `DATABASE_URL` in your `.env`. The other settings, `JWT_SECRET` included, still come
from `.env`; the seed does not use them.

**3. Vercel.** Push the repo to GitHub. In Vercel choose Add New, Project, and import the repo.
- **Root Directory:** `backend`. Vercel then finds FastAPI and the app in `pyproject.toml`
  (`[tool.vercel] entrypoint = "app.main:app"`), and Python 3.12 in `.python-version`.
- **Environment variables**, for Production:

| Variable | Value |
|---|---|
| `DATABASE_URL` | the pooled Neon string |
| `JWT_SECRET` | a new random value: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"`. Changing it cancels every token |
| `DB_POOL_SIZE` | `2` |
| `DB_MAX_OVERFLOW` | `3` |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173,http://localhost:6274,https://<web-app>.vercel.app` (step 5) |
| `GENIE_LLM_API_KEY` | your Groq key. Add the `GENIE_FALLBACK*` lines from [Talk to Genie](#talk-to-genie) too |

`DIRECT_DATABASE_URL` is not needed on Vercel. The other settings have defaults;
[.env.example](.env.example) explains each one.

**4. Deploy,** then check the production address, `https://<project>.vercel.app`. Other deployment
addresses may ask for a Vercel login, so give graders the production one.

```bash
curl https://<project>.vercel.app/health
cd backend && uv run python -m scripts.mcp_smoke https://<project>.vercel.app
```

How it runs there:
- Vercel serves the app with uvicorn and runs the FastAPI lifespan before the first request, so the
  MCP session manager is started. `/mcp` keeps no sessions, so any instance can answer any call.
- Each instance keeps up to 5 database connections (`DB_POOL_SIZE` + `DB_MAX_OVERFLOW`) to Neon's
  pooler, with prepared statements off. Set `DB_POOL_SIZE=0` to open one connection per request.
- Rate limits count per client IP, which Vercel passes on in `X-Forwarded-For`. They are kept in each
  instance's memory, so they are approximate. See [DECISIONS.md](docs/DECISIONS.md).
- Calls are limited to 120 seconds (`maxDuration` in `vercel.json`), leaving room for a Genie turn.

**5. The web app,** as a second Vercel project from the same repo:
- Add New, Project, the same repo. **Root Directory:** `frontend`. Vercel finds Vite;
  `frontend/vercel.json` sends every page to `index.html`, so reloading `/profile` works.
- **Environment variable:** `VITE_API_URL` = `https://<project>.vercel.app` (the backend, no
  trailing slash). It is built into the page, so redeploy after changing it.
- Deploy, then add the web app's production address to the backend's `CORS_ORIGINS` and redeploy
  the backend. Only that address is allowed: Vercel's preview addresses are not.
- Run `uv run alembic upgrade head` from step 2 again (migrations 0003 to 0007), and create the
  demo accounts on Neon with the same two URLs exported:
  `uv run python -m scripts.demo_users`.
- Check it in an incognito window: "Continue as guest", ask for a dish, confirm, and watch the order.

### Fallback: Render, with Docker

`Dockerfile` and `render.yaml` still work. The container updates the database and loads the dataset
each time it starts, so step 2 above is not needed.

1. In Render choose New, Blueprint, and select the repo. It reads `render.yaml` and asks for
   `DATABASE_URL` (pooled) and `DIRECT_DATABASE_URL` (direct). It generates `JWT_SECRET`.
2. Check it with the same two commands, using `https://<your-app>.onrender.com`.

Render's free plan sleeps after 15 minutes without traffic, and the next request then takes about a
minute. `start.sh` runs uvicorn with `--proxy-headers --forwarded-allow-ips "*"`, because Render's
proxy passes on the real client IP and https, and with one worker, because limits are kept in memory.

## Known limitations

- **A large order over the budget may be talked down** instead of previewed (RT-05, the one open High issue).
- **Swaps and limits:** a "swap" may give a milder version of the same dish without saying so (RT-12), and a yes
  to "may I relax the price limit?" changes nothing, because it has no amount (RT-07).
- **Text beside the cards:** a real price can appear next to the wrong dish name (RT-13). Cards and previews are
  right.
- **Allergies rely on restaurant tags.** An ingredient that is neither tagged nor clear from the dish's name cannot
  be seen. Genie says so, and tells users to check with the restaurant.
- **MCP clients other than Genie:** the server proves that a preview happened, not that a person saw it.
- **Login rate limits are approximate** on Vercel, because each instance counts on its own.

All 10 open issues are in [docs/REDTEAM.md](docs/REDTEAM.md#known-issues-not-fixed), with next steps in
[ARCHITECTURE.md](ARCHITECTURE.md#12-known-limitations-and-next-steps).

## AI usage

- **Claude Code** wrote most of the code, tests and docs from my prompts.
- **Claude in the claude.ai chat** helped with planning, reviews and writing the prompts.
- **I** made the decisions, ran the deploys, tested by hand and reviewed the results.
- The full log, with the AI's mistakes and who made which commits, is in
  [docs/AI_USAGE.md](docs/AI_USAGE.md).

## Docs

- [Architecture](ARCHITECTURE.md): diagrams, data model, guardrails and trade-offs
- [Decisions and trade-offs](docs/DECISIONS.md)
- [Data quality report](docs/DATA_QUALITY.md)
- [Bugs and fixes](docs/BUGS_AND_FIXES.md)
- [AI usage log](docs/AI_USAGE.md)
- [Evals](docs/EVALS.md)
- [Red-team report](docs/REDTEAM.md)
