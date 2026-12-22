# AI usage log

Tool: Claude Code (Claude Opus 5.5). The AI does not make commits; I review and commit myself.

## 2026-12-21: Step 1, plan

- **Asked:** a plan for the foundation (data audit, schema, seed, auth, eval token), with no code
  before approval.
- **AI produced:** a read-only profile of the dataset, a file plan and a list of decisions.
- **I changed:**
  - Unknown allergens are stored in `users.other_allergens` instead of returning 422.
  - Fish goes in a separate `dishes.inferred_allergens` column; raw allergens stay untouched.
  - Rate limiting covers only `/api/auth/*` and `/api/eval/token` (120/min per IP).
  - Token lifetimes come from env.

## 2026-12-21: Step 1, part 1 (repo setup and data audit)

- **Asked:** set up the repo, move the dataset to `data/raw/`, write the audit script and report.
- **AI generated:** `.gitignore`, `backend/pyproject.toml`, `backend/uv.lock`,
  `backend/app/core/cleaning.py`, `backend/tests/test_cleaning.py`,
  `backend/scripts/audit_data.py`, and `docs/DATA_QUALITY.md` (script output).
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-21: Step 1, part 2 (domain rules, database, seed, auth, eval token)

- **Asked:** build the rest of Step 1.
- **I decided:**
  - `ENFORCE_OPEN_HOURS`, off by default; `is_open: false` always blocks orders.
  - An unknown city returns 422 listing valid cities, after trying aliases (Bombay, Bangalore...).
  - Keep a bugs and fixes log.
- **AI generated:** `docker-compose.yml`, `.env.example`, `README.md`, `docs/BUGS_AND_FIXES.md`,
  and in `backend/`: `app/` (config, db, core, models, schemas, services, api), `alembic/`,
  `scripts/seed.py`, `tests/`.
- **AI mistakes caught:** broken unicode caused a 500 error (C1 in `BUGS_AND_FIXES.md`). Found by
  the AI probing the running server, after its own tests had passed. Its first regression test for
  this was also wrong (it passed without the fix) and was corrected.
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-21: Step 2 (Commerce API)

- **Asked:** a plan, then search, menus, cart, preview, orders, tracking and cancelling.
- **I decided:**
  - Going over budget needs an acknowledgement; it is not blocked outright.
  - The other-city rule goes behind `ALLOW_CROSS_CITY_ORDERS`, tested both ways.
  - `SIMULATOR_SPEED` stays at 1.
  - Required: stable error codes, `no_results_reason`, alternatives for blocked dishes,
    `mode="set"`, `list_orders`, and tests for double orders and user isolation.
- **AI generated:** in `backend/app/`: `core/{clock,eta,order_status,guardrails}.py`,
  `services/{catalog,cart,orders,errors}.py`, `schemas/{catalog,cart,order}.py`,
  `api/{restaurants,cart,orders}.py`; migration `0002`; four test files; `docs/DECISIONS.md`.
- **AI mistakes caught:** a misleading `no_results_reason` (C3 in `BUGS_AND_FIXES.md`), tests that
  assumed Bengaluru has biryani restaurants, and a test that would have failed at night.
- **How it was checked:** the test suite, a run against a live server, and removing four safeguards
  one at a time to confirm that a test fails each time.
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-21: Step 2, ETA settings and gap check

- **Asked:** move the ETA constants into config, rewrite `DECISIONS.md` as decision, alternatives
  and why, then compare the code with my Step 2 checklist without changing it.
- **AI generated:** `ETA_ROAD_FACTOR` and `ETA_SPEED_KMH` with tests, and the new `DECISIONS.md`.
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-21: Step 2, fixing the 12 gaps

- **Asked:** fix every gap from the check, test my exact scenarios, and repeat the break test.
- **I decided:** one error when both acknowledgements are missing; the cleaning rules for unknown
  allergies; the same error for unknown and other users' ids; one shape for all errors; small search
  results with sorting; which missed breaks to test first.
- **AI generated:** `core/errors.py`, `tests/test_errors.py`, `tests/test_scenarios.py`, and changes
  across `core/`, `services/`, `schemas/`, `api/`, the other tests and the docs.
- **AI mistakes caught:** the tests from the first Step 2 round missed 18 of 31 deliberate breaks.
- **Result:** 350 tests pass and all 43 breaks (31 old, 12 new) are caught.
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-21: Combined allergies, and the Step 3 plan

- **Asked:** split entries such as "peanuts and eggs", then plan the MCP server using the current
  SDK docs.
- **AI generated:** `split_entry` in `core/allergens.py`, its tests, and a plan. The plan was tested
  first with a prototype outside the repo, using both new and old MCP clients.
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-21: Step 3 (MCP server and deployment files)

- **Asked:** build the approved MCP plan, block allergies written as sentences, and prepare the
  deployment to Render and Neon.
- **I decided:** block and warn for sentences; reject only a wrong `Origin`; `order_id` optional in
  `track_order` only; `httpx2` for tests; Render with Neon.
- **AI generated:** `app/mcp/{auth,server,tools}.py`, `tests/test_mcp.py`, `scripts/mcp_smoke.py`,
  `Dockerfile`, `.dockerignore`, `start.sh`, `render.yaml`, README sections, and changes to
  `core/allergens.py`, `services/orders.py`, `db.py`, `config.py` and `main.py`.
- **AI mistakes caught:** the first container could not read the dataset (C9).
- **How it was checked:** tests through the official MCP client, the smoke script against the real
  container behind PgBouncer, MCP Inspector (command line and web page), and `mcp-remote`.
- **I reviewed/changed:** _to be filled in by me after review_
