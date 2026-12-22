# Twiggy

Food delivery in 6 Indian cities. Built in steps: a commerce API, an MCP server, and Genie, a
chat agent that orders food. **Done so far:** data audit, database, seed, accounts, the eval
token endpoint, the commerce API and the MCP server.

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

API docs: http://localhost:8000/docs

## Get a test token

This creates a fresh user with the given profile. No login is needed.

```bash
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
# {"token": "..."}
```

Send it as `Authorization: Bearer <token>`. It lasts 7 days. `diet` is `veg`, `jain`, `eggetarian`
or `nonveg`; `city` is Bengaluru, Chennai, Delhi, Hyderabad, Mumbai or Pune.

## Connect an MCP client

The MCP server is at `/mcp` (Streamable HTTP) and needs the token above on every request. For a
deployed server, replace `http://localhost:8000` with its address.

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

**Smoke test**: gets its own tokens and runs 16 checks, most of them traps.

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

## Check it

```bash
cd backend
uv run pytest               # uses its own database, twiggy_test
uv run ruff check . && uv run ruff format --check .
uv run python -m scripts.audit_data   # rebuilds docs/DATA_QUALITY.md
```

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
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173,http://localhost:6274`, plus the web app's address later |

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
- Calls are limited to 60 seconds (`maxDuration` in `vercel.json`).

### Fallback: Render, with Docker

`Dockerfile` and `render.yaml` still work. The container updates the database and loads the dataset
each time it starts, so step 2 above is not needed.

1. In Render choose New, Blueprint, and select the repo. It reads `render.yaml` and asks for
   `DATABASE_URL` (pooled) and `DIRECT_DATABASE_URL` (direct). It generates `JWT_SECRET`.
2. Check it with the same two commands, using `https://<your-app>.onrender.com`.

Render's free plan sleeps after 15 minutes without traffic, and the next request then takes about a
minute. `start.sh` runs uvicorn with `--proxy-headers --forwarded-allow-ips "*"`, because Render's
proxy passes on the real client IP and https, and with one worker, because limits are kept in memory.

## Docs

- [Decisions and trade-offs](docs/DECISIONS.md)
- [Data quality report](docs/DATA_QUALITY.md)
- [Bugs and fixes](docs/BUGS_AND_FIXES.md)
- [AI usage log](docs/AI_USAGE.md)
