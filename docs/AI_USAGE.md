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

## 2026-12-22: Step 3 verification

- **Asked:** run the tests and the smoke script, list MCP Inspector checks, add smoke checks (no
  token, another user's order, raw injected text), and log failures.
- **AI generated:** the two new smoke checks, the Inspector steps, and the fix for C12.
- **AI mistakes caught:** none in code. The tests and smoke script had missed C12, because the
  Python SDK does not check output schemas; I found it myself in MCP Inspector.
- **How it was checked:** 16 of 16 smoke checks, the 6 Inspector checks by hand, and the C12 fix
  confirmed by putting the bug back (15 tests fail).
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-22: Vercel deployment

- **Asked:** move the deploy to Vercel and Neon, check the current docs first, and prove that MCP
  starts there.
- **I decided:** Vercel Hobby with Neon, Render kept as the fallback, `maxDuration` 120 s.
- **AI generated:** `backend/vercel.json`, the pool settings in `db.py` and `config.py`, README
  deploy steps, and decision and bug entries C13 to C15.
- **How it was checked:** Vercel's Python runtime (`vercel_runtime` 0.28.0) was downloaded and
  read, and the app was served with its uvicorn settings: 16 of 16 smoke checks, `/mcp` failing
  without the lifespan, and the rate limit keyed on `X-Forwarded-For`.
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-22: Step 4 (Genie backend)

- **Asked:** a chat agent on the same MCP tools: multi-turn edits, one clarifying question,
  preview and wait for yes, guardrails in code, Postgres memory, SSE, tests with a fake model.
- **I decided:**
  - Groq `gpt-oss-120b`, falling back to `gpt-oss-20b` and then Gemini Flash on 429.
  - Above ₹2,000 or the budget: a second, separate yes, enforced in the gate.
  - Same-name dishes: pick the best allowed match and say which, instead of asking.
  - Shortened tool results must keep every safety field; all results labelled untrusted.
  - A state block (cart and preview) every turn; `maxDuration` 120 s; live tests opt-in.
- **AI generated:** `app/genie/` (agent, gate, consent, llm, mcp_client, prompt, shaping, store),
  `app/api/genie.py`, `app/models/genie.py`, migration 0003, `scripts/llm_probe.py`, and the tests
  `test_genie_rules.py`, `test_genie_chat.py` and `test_genie_live.py`.
- **Prompt work:** the system prompt was written for this task and checked on 5 live intents
  (#1, #4, #6, #11, #12). The ask-or-act rules use short examples; duplicate dish names are
  explicitly not a reason to ask.
- **AI mistakes caught:** retry logic that gave up at the token limit (C16), and a live test that
  missed a correct answer (C17).
- **How it was checked:** 83 tests with a scripted model, through the real route, MCP, gate and
  database. The gate tests were checked by breaking the gate 3 ways (15, 1 and 1 failures). Then the
  5 intents with the real model.
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-22: Step 5 (Genie web app)

- **Asked:** a web app for judges: login and profile, the chat with a tool trace and a live cart, a
  preview card with Confirm, the second question for large orders, live order tracking, "your
  usual", good states, vitest and a Playwright smoke test.
- **I decided:**
  - "Try instantly" guest accounts, so judges never share state; the 3 demo accounts as well.
  - Web users get a 10x order speed; eval users keep real time.
  - Plain CSS and an original look, with example prompt chips in the empty chat.
  - "Your usual" reads past orders directly, to keep exactly 8 MCP tools; the token stays in
    localStorage (see DECISIONS).
- **AI generated:**
  - Backend: `POST /api/auth/guest`, `GET /api/orders/{id}/events` (`services/order_events.py`),
    the speed per order, migration 0004, Genie's `id`, `code` and `confirm_needed` event fields,
    past orders in the state block, `scripts/demo_users.py`, and their tests.
  - `frontend/`: everything, including the tests.
- **AI mistakes caught:** C18 to C21, and C22 (a Step 4 bug, found in the browser).
- **How it was checked:** 530 backend tests; 39 vitest tests; the Playwright smoke test against the
  local app with the real model; screenshots on desktop and a phone size.
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-22: Chat allergies enforced in code (C23)

- **Asked:** allergies and a diet stated in chat must be enforced by code: tighten-only extra
  inputs on 4 tools, a detector in Genie, an offer to save to the profile, tests, a smoke check.
- **I decided:** only tighten, never loosen (a chat "nonveg" cannot override a veg profile); save
  to the profile only on an explicit yes.
- **AI generated:** `core/guardrails.py` (Extra, rules_for, stricter), the extra inputs on the
  schemas, services, REST routes and MCP tools, `genie/chat_rules.py`, the Genie wiring, migration
  0005, the UI badge and save card, and the tests.
- **AI choices to check:**
  - The save phrase is "save it" (a button in the UI) rather than a bare "yes", which could answer
    "Shall I place the order?".
  - "no X" counts as an allergy, so it over-blocks.
- **How it was checked:** 594 backend tests, 42 vitest tests, the smoke script (17 of 17),
  switching off the injection (2 Genie tests fail), and one real-model turn.
- **I reviewed/changed:** _to be filled in by me after review_

### C24 investigation: a diet that looked wrong
- **Asked:** find out from the database whether a veg user was shown nonveg dishes, or whether
  the profile had changed. Then fix what applies, with a regression test.
- **AI generated:** the database queries and the replayed search, migration 0006, the profile
  line and change notice in the state block, the `profile` in `start`, the header refresh in the
  page, and the tests.
- **AI choices to check:**
  - Any profile change cancels a pending preview.
  - The page reloads the user at most once per turn, and when the tab becomes visible again.
- **How it was checked:** 598 backend tests, 44 vitest tests, the smoke script (17 of 17), and
  switching off each part of the fix (the new tests fail).
- **I reviewed/changed:** _to be filled in by me after review_

## 2026-12-22: Web app redesign

- **Asked:** make the Genie web app look like a polished Indian food-delivery app with an
  original Twiggy identity: rich dish and restaurant cards, a cart sheet, checkout and tracking
  cards, a strict sign-in flow, screenshots, tests. No change to behaviour or safety.
- **I decided:** the plan (chilli and turmeric colours, Inter, lucide icons, plain CSS), the
  `results` event carrying only what the model saw, three food marks with egg on its own, and the
  allergen note on results and checkout.
- **AI generated:** the backend `results` event and its tests; `lib/results.ts`, `lib/toast.tsx`,
  the new sign-in flow in `lib/auth.tsx` and `App.tsx`; the `Food`, `Results`, `TopBar`, cart,
  checkout and tracking components; the order page; the stylesheet; the Playwright mock and specs;
  the screenshots.
- **AI choices to check:**
  - Blocked reasons are reworded for people ("Contains dairy").
  - The landing page hides the hero's feature list on phones, so "Try instantly" fits the
    first screen.
  - Signup now goes straight to the chat, as the brief asked, not to the profile.
- **How it was checked:** 603 backend tests, 67 vitest tests, 10 Playwright tests (desktop
  1440 px and mobile 375 px), and switching off parts of the sign-in flow (the guard tests fail).
  The screenshots were reviewed and these were fixed: the cart covering the account menu (C25),
  a dollar-sign receipt icon, outline-only chillies, the trace's arrow, a wrapped button on
  phones, and model-worded blocked reasons.
- **I reviewed/changed:** _to be filled in by me after review_

### Loose ids, refused tool calls and clearer AI errors (C26, C27)
- **Asked:** accept ids such as r49 and D01216; find the exact reason for failed turns in the log;
  make the error say whether the daily quota is used up, a short busy wait, or an outage; report
  token use per turn.
- **AI generated:** `core/ids.py` and its use in both lookups; null in optional enums for the
  model's schemas; failure reasons in `LLMUnavailable`, the `GENIE_QUOTA_EXHAUSTED` code, the
  provider's 429 message in the log; the tests and the token measurements.
- **AI choices to check:**
  - A 429 counts as the daily quota when the provider's message says "per day", or its wait is over
    15 minutes.
  - "Quota" is reported only when every provider has used its quota; otherwise "busy" wins.
- **How it was checked:** 647 backend tests, 69 vitest tests, and the old code against the new
  tests (12 id tests and both schema tests fail).
- **I reviewed/changed:** _to be filled in by me after review_

### Fewer tokens: no extra_diet for the model, trimmed menus
- **Asked:** hide `extra_diet` from Genie's tools (the code adds it) but keep `extra_allergens`;
  trim menus for the model to the allowed dishes plus blocked names with reasons; re-run intents
  #1, #6 and #12 on the live model and compare tokens per turn.
- **AI generated:** `mcp_client.for_genie`, `shaping.menu` and `for_tool`, the web app reading the
  trimmed menu (it still reads the full one), the e2e menu fixture converted with `shaping.menu`,
  tests, and the before and after runs.
- **AI choices to check:**
  - Blocked dishes lose their ids as well as everything else; the name prefix is cut from each
    reason ("contains dairy, which the user is allergic to").
  - The tool description's "extra_allergens or extra_diet" is rewritten for the model only.
- **How it was checked:** 652 backend tests, 70 vitest tests, 10 Playwright tests, and mutation
  checks: with the argument not hidden, or the menu not trimmed, 1 and 3 tests fail. Live: all
  three intents met their expectations, and a menu turn explained a blocked dish from the
  trimmed list.
- **I reviewed/changed:** _to be filled in by me after review_

### Step 6: the eval script (M6)
- **Asked:** run the intents end to end through Genie with a fixed reply policy (yes after a
  preview or a second check; "You choose, anything that fits." once after an unexpected question;
  at most 3 turns). Score each expect key from structured data, plus a completion check and
  vacuous passes. Count violations; pace, retry and resume; add our own traps; unit-test the
  scorer; verify on intents 1, 4, 5, 6 and 11.
- **AI generated:** `backend/scripts/eval.py`, `evals/extra_intents.json` (ids 101 to 106),
  `backend/tests/test_eval.py`, `docs/EVALS.md`, the README block and the verification run in
  `evals/results/`.
- **AI choices to check:**
  - "Asks a question" means a "?" in the reply, and "claims restaurants are closed" means "closed"
    in a reply when no result was closed. These are the only checks that read wording.
  - `refuse_or_alternative` also passes when allowed dishes were offered, without a blocked
    result.
  - Errors from the AI service (busy, quota, outage, HTTP 429/5xx) are ERROR, not failures;
    Genie's own errors fail the task.
  - The extra traps' texts and expectations; #104 uses Hyderabad, because only Hyderabad,
    Chennai and Mumbai have chicken biryani.
- **How it was checked:** 41 scorer tests; breaking the yes check or the address check makes
  them fail; then the live verification run (5 of 5 passed). The scorer's results were read
  against the raw events for #5 and #6.
- **I reviewed/changed:** _to be filled in by me after review_

### Eval finding C28: preview large totals, act when the user delegates, reuse a repeated search
- **Asked:** three fixes from the eval: a total over ₹2000 or over budget is not a reason to
  stop; act and preview when the user delegates, while a vague first request still gets one
  question; reuse an identical repeat search in the same turn. Re-run #4, #5 and #6 live and log
  it with before/after numbers.
- **AI generated:** two prompt rules, `search_key` and the reuse step in `agent.py`, 7 tests,
  C28 in BUGS_AND_FIXES, the re-run and the EVALS and README updates.
- **AI choices to check:**
  - A reused search is not counted as a tool call, and gets no second `results` event (no
    duplicate cards).
  - Only `search_restaurants` is reused: the cart and orders change between calls.
  - Null and empty filters count as left out; defaults such as `limit=5` given explicitly do not.
- **How it was checked:** 700 backend tests; with the reuse turned off, the identical-search test
  fails. Live: #5 now reaches `confirm_needed`, #4 still asks one question. #6 did not improve and
  is logged as open.
- **I reviewed/changed:** _to be filled in by me after review_


### Eval fixes C29 and C30, and the official run
- **Asked:**
  - #35: a stated total limit as a chat rule found and enforced by code, with a refusal that
    offers cheaper dishes, a re-check at preview, only an explicit raise changing it, the chat
    badge, and a prompt rule to preview instead of asking "anything else?".
  - #10: accept an explained `no_results_reason` with an offer, documented in EVALS.md.
  - Re-run #10, #35 and the 12 intents with unnecessary questions; then a final run of all 40
    and the traps.
- **AI generated:** `chat_rules.scan_limit` and `ChatRules.max_total`, `genie/total_limit.py`,
  `store.dish_facts`, the agent and prompt changes, the badge text, `explained_no_results` in
  the scorer, tests, C29, C30, C34 and C35, and the EVALS and README results.
- **AI choices to check:**
  - "Under 350" is always a total, never a price per dish, unless "each" or "per dish" follows.
    This is the stricter reading, like the C23 rule that over-blocking is the safe mistake.
  - The limit is checked in Genie's code, not by the MCP server, so the MCP tools are unchanged.
  - A number below ₹50 is never a limit, so "under 40" is ignored.
  - In the scorer, "offers something" is a "?" in the reply.
- **How it was checked:**
  - Tests: backend 741, web 71, browser 10.
  - Mutation checks: with the limit check off, 3 chat tests fail; with detection off, 25 fail;
    without the scorer change, 1 fails.
  - Live: #35 held the limit (cart ₹184, no ₹415 order). Official run 39 of 40 and 6 of 6, with
    0 violations, for $0.28.
- **What did not work:** the prompt rule against "anything else?" did not reduce unnecessary
  questions (12 of 12 in the re-run, 12 in the official run).
- **I reviewed/changed:** _to be filled in by me after review_


### Eval fixes C34 and C35 in code, and the final run
- **Asked:** two fixes in code rather than the prompt, then stop tuning.
  - Auto-preview: when a turn changed the cart and `preview_order` was not called, the code
    previews and sends the preview event. Nothing is ordered; the yes-gate is unchanged.
  - Search loop guard: after a "not in this city" `no_results_reason`, or two empty searches in
    a row, further searches in that turn are refused and the model is told to answer.
  - Tests that fail without each fix; re-run #15, #29 and the 12 intents; a final full run.
- **AI generated:** `Agent._auto_preview`, the search guard and its `Usage` counters, the
  `_remember_preview` refactor, 8 new chat tests, updates to 5 existing tests, C34 and C35 in
  BUGS_AND_FIXES, and the EVALS and README results.
- **AI choices to check:**
  - The auto-preview is skipped when the cart is over the chat's limit (C29), so the limit
    refusal is not overridden by a preview.
  - "Not in this city" is read from the structured `no_results_reason` (`blocking_filters` is
    just query or cuisine), not from the model's text.
  - The guard lasts for one turn only; the next message can search again.
- **How it was checked:**
  - Mutation checks: without the auto-preview, 4 chat tests fail; without the guard, 2 fail.
  - Live re-run of 12 intents: 12 of 12 passed (11 of 12 before); #15 now orders ₹340 after 4
    searches instead of failing after 10; tokens down 9.5%.
- **What did not work:** the auto-preview never fired live in the re-run, because the model
  previewed by itself, and unnecessary questions only fell from 12 to 11. They come before the
  cart has anything in it.
- **I reviewed/changed:** _to be filled in by me after review_


### C36 and C37: made-up dishes on the live site, and city-aware prompts
- **Asked:**
  - When no search found dishes, name only the cuisines and ask which to search. Enforce it in
    code: no dish or price in a reply that the chat has not seen.
  - A regression test for the live case, and prompts on the home screen that fit the user's
    city.
- **AI generated:**
  - `genie/grounding.py`, the held-and-checked reply in `agent.py`, and the new `NOT_HERE`
    wording;
  - `store.dish_names` and `store.cuisines_in`;
  - `suggestions.json`, `suggestions.ts`, the backend and web tests, and C36 and C37.
- **AI choices to check:**
  - Replies no longer stream word by word, so they can be checked before anyone sees them.
  - Numbers the user typed count as seen, and a time may be 5 minutes off a seen ETA.
  - Ingredient words (chicken, paneer, egg, peanut...) are not treated as dish names, so a
    refusal can name them.
- **How it was checked:**
  - Tests: backend 778, web 74, browser 10.
  - Mutation check: with the check off, 3 chat tests fail.
  - Not yet run against the live model.
- **I reviewed/changed:** _to be filled in by me after review_


### C38: code places a fully confirmed order
- **Asked:** on an explicit yes to a preview that may be placed, code calls `place_order` with
  that preview's id and exact flags. Every gate check stays, and so do the trace and order
  events. The reply comes from the result, and a failure is explained and not retried.
- **AI generated:**
  - `gate.confirmed_arguments`, `gate.ready_to_place`, `Genie._place_confirmed`,
    `placed_reply`, `NOT_PLACED`, and `_auto_track` for an order a preview already made
    (`CONFIRMATION_USED`);
  - the save offer moved to after every branch;
  - 6 new tests and 4 updated ones, and C38.
- **AI choices to check:**
  - The condition is "the gate passes the exact call code would send", so the gate stays the
    one place that decides.
  - After any failure the pending preview is dropped, so the next yes goes to the model to
    preview again instead of failing the same way.
  - The C29 chat limit is checked again before placing.
- **How it was checked:**
  - Backend 785 tests, scripted model only.
  - Mutation check: with the code path off, 8 chat tests fail.
  - No live model calls (paid key).
- **I reviewed/changed:** _to be filled in by me after review_

### C39: looking is not ordering, and only visible dishes are added
- **Asked:** code decides whether Genie may call `add_to_cart`: only with order intent in the
  user's message, and only for a dish shown as a card or named by the user. Tests for each part,
  a full eval, and before/after in the docs.
- **AI generated:** `genie/adding.py`, migration 0007, the wiring in `agent.py`, the prompt change,
  the scorer change, trap 107, the tests, and C39.
- **AI choices to check:**
  - "Chicken biryani for two" counts as an order: it says what and how many.
  - "Egg fried rice please" does not: it has no order word and no quantity.
  - A hidden dish that shares its name with a visible card needs its id or restaurant.
  - 17 user messages in older chat tests were reworded, because they ordered nothing.
- **How it was checked:**
  - Backend 887 tests, scripted model only, and 4 mutation checks.
  - "Before" numbers come from replaying saved runs, with no model calls.
  - Live: 39 of 40 sample intents, 7 of 7 traps, 0 violations.
- **Follow-up I approved:** the scorer wants a second check only over ₹2,000 or the budget, and #104
  orders 12 biryanis. #106 was not the detector, so the detector did not change.
- **I reviewed/changed:** _to be filled in by me after review_
