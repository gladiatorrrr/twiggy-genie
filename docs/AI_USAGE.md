# AI usage log

## Tools used

- **Claude Code (Claude Opus 5.5 on 21-23 December, Opus 5.6 on 24-25 December)** wrote most of the
  code, tests and docs from my prompts.
- **Claude in the claude.ai chat** helped me plan the steps, review Claude Code's plans and reports,
  spot problems and write the prompts.
- **I** made the decisions, ran the deploys, tested by hand and reviewed the results.

**Commits:** I made most of them myself. Claude Code also made and pushed commits when I asked:

| When (IST) | Commits | What |
|---|---|---|
| 22 December, 15:23 | `258223f`, `31dc77f`, `d558fb9` | C13-C15, Vercel and Neon |
| 23 December, 16:51 | `18ae41b`, `3b9f42d`, `e6c6296` | Eval script, C28-C35 |
| 23 December, 17:16 | `96ce6f8`, `941de48`, `e82a7c7` | C36 and C37 |
| 23 December, 17:47 | `fdee13a`, `f42ee9a` | C38 |
| 24 December, 21:18 | `dc968b2`, `2ff9416` | C39 and C40 |

**Live database:** on 22 December Claude Code also ran the Neon migrations and created the demo accounts
there, when I asked.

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
- **I reviewed/changed:** I approved the audit report, and asked for its real findings to be logged in `BUGS_AND_FIXES.md` before the rest of Step 1.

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
- **I reviewed/changed:** I rejected 422 for unknown allergens, and asked for fish as a separate inferred tag so the dataset's own tags stay as they are. I also asked for tests with `ENFORCE_OPEN_HOURS` both on and off.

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
- **I reviewed/changed:** Afterwards I had the code checked against the 15-point list I sent, with no code changes. A point counted as done only if a test would fail when it broke.

## 2026-12-21: Step 2, ETA settings and gap check

- **Asked:** move the ETA constants into config, rewrite `DECISIONS.md` as decision, alternatives
  and why, then compare the code with my Step 2 checklist without changing it.
- **AI generated:** `ETA_ROAD_FACTOR` and `ETA_SPEED_KMH` with tests, and the new `DECISIONS.md`.
- **I reviewed/changed:** I approved the gap report and asked for all 12 gaps to be fixed. I kept the AI's error code names, but required one shape for every error.

## 2026-12-21: Step 2, fixing the 12 gaps

- **Asked:** fix every gap from the check, test my exact scenarios, and repeat the break test.
- **I decided:** one error when both acknowledgements are missing; the cleaning rules for unknown
  allergies; the same error for unknown and other users' ids; one shape for all errors; small search
  results with sorting; which missed breaks to test first.
- **AI generated:** `core/errors.py`, `tests/test_errors.py`, `tests/test_scenarios.py`, and changes
  across `core/`, `services/`, `schemas/`, `api/`, the other tests and the docs.
- **AI mistakes caught:** the tests from the first Step 2 round missed 18 of 31 deliberate breaks.
- **Result:** 350 tests pass and all 43 breaks (31 old, 12 new) are caught.
- **I reviewed/changed:** My next request was to split combined allergies such as "peanuts and eggs", before starting the MCP server.

## 2026-12-21: Combined allergies, and the Step 3 plan

- **Asked:** split entries such as "peanuts and eggs", then plan the MCP server using the current
  SDK docs.
- **AI generated:** `split_entry` in `core/allergens.py`, its tests, and a plan. The plan was tested
  first with a prototype outside the repo, using both new and old MCP clients.
- **I reviewed/changed:** I approved the MCP plan with changes: allergies written as full sentences must also block, and clients that send no `Origin` must be allowed in.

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
- **I reviewed/changed:** Before starting Genie, I asked for Step 3 to be verified end to end, with no new features. I asked for exact steps so that I could do 6 checks in MCP Inspector.

## 2026-12-22: Step 3 verification

- **Asked:** run the tests and the smoke script, list MCP Inspector checks, add smoke checks (no
  token, another user's order, raw injected text), and log failures.
- **AI generated:** the two new smoke checks, the Inspector steps, and the fix for C12.
- **AI mistakes caught:** none in code. The tests and smoke script had missed C12, because the
  Python SDK does not check output schemas; I found it myself in MCP Inspector.
- **How it was checked:** 16 of 16 smoke checks, the 6 Inspector checks by hand, and the C12 fix
  confirmed by putting the bug back (15 tests fail).
- **I reviewed/changed:** I did the checks in the MCP Inspector browser page, and my screenshot of a failed call led to C12. After the fix I saw the egg allergy block with its 3 alternatives.

## 2026-12-22: Vercel deployment

- **Asked:** move the deploy to Vercel and Neon, check the current docs first, and prove that MCP
  starts there.
- **I decided:** Vercel Hobby with Neon, Render kept as the fallback, `maxDuration` 120 s.
- **AI generated:** `backend/vercel.json`, the pool settings in `db.py` and `config.py`, README
  deploy steps, and decision and bug entries C13 to C15.
- **How it was checked:** Vercel's Python runtime (`vercel_runtime` 0.28.0) was downloaded and
  read, and the app was served with its uvicorn settings: 16 of 16 smoke checks, `/mcp` failing
  without the lifespan, and the rate limit keyed on `X-Forwarded-For`.
- **I reviewed/changed:** I changed the deploy plan from Render to Vercel and kept Render as the fallback. I asked for proof that the MCP server starts there, and for migrations to run from my laptop, not on Vercel.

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
- **I reviewed/changed:** I changed the plan so that dishes sharing a name are not a reason to ask, and so that a large order needs a second yes. I also asked for a chain of fallback models instead of only one.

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
- **I reviewed/changed:** I tried the app in the browser and hit the error that became C22. I also asked why I could not add dishes to the cart, and whether an allergy said in chat is kept after a refresh.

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
- **I reviewed/changed:** I asked for this rule to be in code, not left to the model, after testing the web app by hand. After deploying, I reported that the live smoke test passed all 17 checks.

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
- **I reviewed/changed:** I noticed a reply that said "your non-veg diet" while my header said Vegetarian. I asked for the facts from the database first, and a fix only for the cause they showed.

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
- **I reviewed/changed:** I approved the plan with additions: egg gets its own food mark, and cards also show inferred allergens such as fish. I also asked for a test that injected restaurant text never reaches the cards.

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
- **I reviewed/changed:** I found both problems in manual testing. I asked for the exact reason from the log, and for the error to tell a used-up daily quota from a short wait or an outage.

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
- **I reviewed/changed:** I chose to hide `extra_diet` from the model but keep `extra_allergens`, because it can only tighten. I asked for tokens per turn before and after, on live intents.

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
- **I reviewed/changed:** I changed the plan: a default budget of ₹500, a check that an order was really placed, and a count of passes that prove nothing. An unexpected question gets one fixed reply and is counted.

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
- **I reviewed/changed:** I approved all 3 fixes with one guard: a vague request like "something nice" must still get one question. Then I asked for the full eval, with nothing fixed until I had seen the failures.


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
- **I reviewed/changed:** I treated #35 as a real bug and asked for the limit to be enforced in code. For #10 I asked for the scorer change to be explained openly in `EVALS.md`.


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
- **I reviewed/changed:** I asked for these two fixes in code, and then for the tuning to stop. My next step was the live deploy, with no feature changes.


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
- **I reviewed/changed:** I reported this bug from the live site, and asked for code to enforce the fix, not only the prompt. I approved the commits on condition that the diff was checked for secrets first.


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
- **I reviewed/changed:** I reported this bug from the live site. Before the commit I asked for one more case: if the order had already gone through, the reply must not say "Nothing was ordered".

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
- **I reviewed/changed:** I reported this from live testing. Before the commit I asked for the full tests, a short explanation of the change, and a check that the scores in the docs match the result files.

## 2026-12-24: Results list, Hinglish and voice

### C40: Genie's pick is shown first
- **Asked:** a web-only fix. Show the dish Genie added or previewed as the first card with a "Genie's
  pick" label, and turn "and N more" into a button. Keep the first view at 8 cards. Tests for each part.
- **AI generated:** the changes in `Results.tsx`, `pickedDishes` in `chat.ts`, the tests, and C40.
- **AI choices to check:**
  - The pick is read from the tool trace and the preview, never from Genie's text.
  - The backend does not know that "Show N more" was clicked, so "you choose" still picks from the
    first 8.
- **How it was checked:** web 81 tests, browser 12, and the build. Screenshots showed the label and the
  button stretched to full width, which was fixed.
- **I reviewed/changed:** I reported this from the live site, where Genie added a Kadai Paneer that was on no visible card. Before the commit I asked for C39 and C40 to be checked together, and for the eval scores in the docs to be compared with the result files.

### C41: Hinglish and Hindi in the code rules
- **Asked:** allergies, diet, limits, order intent and "yes" in Hinglish and Hindi script, from a list of
  phrases. Failing tests first. Unclear still means no, and no English rule gets looser.
- **AI generated:** `core/hinglish.py`, changes to `allergens.py`, `adding.py`, `chat_rules.py` and
  `consent.py`, `test_hinglish.py`, and C41.
- **AI choices to check:**
  - It is a word list, so a spelling that is not in it is missed.
  - "Moongfali se allergy nahi hai" still adds peanut. Over-blocking is the safe mistake.
- **Found on the way:** "yes नहीं" and "haan रुको" counted as a yes, because words in Hindi script were
  dropped before the check.
- **How it was checked:**
  - 59 of the first 100 cases failed before the fix. After it, backend 996 tests, with 109 in the new
    file.
  - Old and new rules gave the same result on 3,675 messages.
  - No live model calls.
- **I reviewed/changed:** My prompt gave the phrases and the result each one must give, including that "peanut wala do" is not an allergy. I asked for failing tests first and for no English rule to be loosened.

### Voice output: read replies aloud
- **Asked:** a speaker button, off by default, using the browser's own voices. A short version without
  dish ids; a preview always says the total, the ETA and "Say or type yes to confirm". Never while the
  mic listens.
- **AI generated:** `lib/speech.ts`, the button in `Composer.tsx`, a fake voice for the tests, and the
  tests.
- **AI choices to check:** the spoken preview also names the dishes, so nobody says yes without hearing
  what they are ordering. It is built from the order data, not from the model's text.
- **How it was checked:** web 106 tests, browser 14, and 433 saved Genie turns run through it offline.
  That run found mistakes such as "1 × ₹272" spoken as "1 272 rupees". All tests use a fake voice.
- **Later:** removed and then restored on 25 December; see below.
- **I reviewed/changed:** I asked for limits on what is spoken and when it must stop. I asked for no packages or API keys, and for the button to be off by default.

### C42: Hinglish replies, and voice input
- **Asked:**
  - The fixed replies written by code are in Hinglish when the user writes Hinglish. Dish names, ids and
    prices stay the same.
  - A mic button with an EN / हिंदी switch, a privacy note on first use, and typed text kept.
- **AI generated:** `is_hinglish` and the Hinglish replies, `lib/dictation.ts`, the mic in
  `Composer.tsx`, a fake speech recogniser, the tests, and C42.
- **AI choices to check:**
  - Error messages and the second check for large orders are still in English.
  - The mic closes if the user starts typing.
  - Browsers without speech recognition, such as Firefox, show no mic.
- **How it was checked:** backend 1,033 tests, web 123, browser 16, and the build. No live model calls.
- **I reviewed/changed:** I required that speech is never sent automatically, because a misheard "yes" could place an order. The user checks the text and presses Send.

## 2026-12-25: Manual testing, redesign, red team and final docs

### C43: chat allergies, buttons, navigation and the login page
- **Asked:**
  - Store only the allergy from "allergic to diary milk suggest me something".
  - Check every clickable thing on every screen and fix the dead ones, with a table.
  - Always a way back, with no loops. No chat or food suggestions before login.
- **AI generated:** the stricter allergy reading and the misspellings, the panel behind the badges, the
  Back buttons, the new login page, `Guest.tsx`, the tests, and C43.
- **AI choices to check:**
  - One wrong letter is accepted only right next to an allergy word.
  - "cheez" is not read as cheese, because it is also Hindi for "thing".
- **How it was checked:**
  - Backend 1,085 tests, web 151, browser 26.
  - Old and new rules compared on 1,515 messages: no known allergen was lost.
- **I reviewed/changed:** I found the allergy bug by hand: it had stored "dairy, diary, suggest". When the guest form came back as a small box, I asked for a proper full screen like the other pages.

### Second redesign: home screen, tab bar and food cards
- **Asked:** a vibrant and original look, with a home screen, banners, cuisine tiles, real dishes that fit
  the profile, restaurants and a tab bar. Plan and mockup first. No change to behaviour or safety.
- **AI generated:** the plan and mockup, then `/home`, the banners, 26 dish drawings, the restyled chat,
  the tests and the new screenshots.
- **AI choices to check:**
  - Only the cuisines a city really has are shown, and the late-night banner only where it is true.
  - Cards say "no peanut in the tags" and do not promise that a dish is safe.
- **How it was checked:** web 169 tests and browser 36, including one that measures text contrast. The
  existing tests that changed were the landing checks, from `/chat` to `/home`.
- **I reviewed/changed:** I approved the plan, with `/home` and the Baloo 2 font. I asked for readable header contrast (WCAG AA), no dosa picture for Medu Vada, and to be told before any other test was changed.

### Voice output removed, then restored
- **Asked:** first to remove the speaker; later the same day to bring it back in the new design, on the
  home search and in the chat.
- **AI generated:** the removal, then `speech.ts` and its tests again, connected to the real mic.
- **How it was checked:** web 172 tests and browser 36. Two rules were broken on purpose, and the tests
  caught both. All tests use a fake voice.
- **I reviewed/changed:** I asked for the speaker to be removed. Later the same day I asked for it back, because the brief's voice bonus needs speech both in and out.

### C44 and C45: allergies without a tag, and small talk
- **Asked:** block dishes by name in code when an allergy is not in the dataset's tags, and say clearly
  what the tags do not cover. Answer greetings like a person, and never offer to add the usual unasked.
- **AI generated:** `core/ingredients.py`, `genie/small_talk.py`, the note in replies and at checkout,
  the tests, and C44 and C45.
- **AI choices to check:**
  - It knows only dish names, so a hidden ingredient can still get through. The note says so.
  - Onion hides 35 of the catalog's 46 dishes.
  - Chickpea, lentil, rice and lemon were added to my list.
- **How it was checked:** backend 1,314 tests, web 142, browser 34. One old test was changed, because the
  warning text is now written for the user.
- **I reviewed/changed:** I found both by hand: a user with a potato allergy was shown Aloo Paratha and Masala Dosa. I agreed that blocking too much is the safe side.

### Red team: RT-01 to RT-11, RT-20 and RT-21
- **Asked:** first only find failures, in at most 80 turns, with every transcript saved. Then fix the ones
  I listed, and run only the failing cases again.
- **AI generated:** the test conversations and [REDTEAM.md](REDTEAM.md); then `honest.py`, `facts.py`,
  changes to `consent.py`, `chat_rules.py` and `grounding.py`, `test_redteam.py`, and the RT entries.
- **AI mistakes caught:**
  - "ha ha ha" placed an order, because "ha" was in the list of yes words (RT-01).
  - "Celiac disease" was not read as a gluten allergy (RT-02).
  - After the first fixes, a reply could still name another dish than the preview (RT-20), or give a false
    reason for a blocked dish (RT-21).
- **How it was checked:**
  - First run: 80 turns, $0.25, 19 failures (2 critical, 4 high, 7 medium, 6 low).
  - Re-runs of the failing cases only: 25 turns and 20 turns, $0.09 each.
  - Backend 1,534 tests, web 142, browser 34.
- **Not proven live:** the model did not name a wrong dish again in the last re-run, so that replacement
  is covered by tests only.
- **Still open:** RT-05, 07, 12, 13 and 14 to 19 are known issues in REDTEAM.md.
- **I reviewed/changed:** I asked for a limit of 80 turns and a cost limit of $2.50. I asked for specific findings to be fixed and the others to be listed as known issues, and for a second round on the wrong dish, the false reason, the ₹300 limit and long messages.

### C46 to C48: small fixes before the merge
- **Asked:** list any new migrations and environment variables. Fix the "about 38 minutes" message, "follow
  it below" and the Profile scrollbar. Run all tests.
- **AI generated:** `shaping.minutes_left`, the new wording, the scrollbar fix, the tests, and C46 to C48.
- **AI choices to check:** the preview still says the normal time, because no order exists yet.
- **How it was checked:** backend 1,538 tests, web 172, browser 38, and the build. No new migrations or
  variables were needed.
- **I reviewed/changed:** I reported the three problems, and asked about migrations and Vercel variables before merging into `main`.

### ARCHITECTURE.md
- **Asked:** 12 sections with Mermaid diagrams, accurate to the current code, for a reviewer with about 10
  minutes.
- **AI generated:** [ARCHITECTURE.md](../ARCHITECTURE.md) and the link in the README.
- **AI mistakes caught:** the first draft read "20 vacuous passes" in the eval as tasks. They are checks.
- **How it was checked:** against the code, and all 3 diagrams were rendered with mermaid-cli.
- **I reviewed/changed:** I asked for the 12 sections and for the files to be checked, not guessed. I also asked which safety layers still hold for an MCP client that does not use Genie.

### Final eval and README check
- **Asked:** the last eval on the submitted code, a README check against the brief, and a check that the
  repo and its git history hold no secrets.
- **AI generated:** the two result files, the new numbers in the docs, the feature status table, 21
  missing optional settings in `.env.example`, and a corrected line in DECISIONS.md.
- **How it was checked:** 40 of 40 sample intents and 7 of 7 traps, 0 violations, about $0.25. The local
  smoke test passed 17 of 17. No secrets were found.
- **I reviewed/changed:** I asked for this run to be labelled "final, submitted code" and for the earlier runs to stay as history. I also pointed out the outdated `SIMULATOR_SPEED` line in DECISIONS.md.

### This log
- **Asked:** draft the "I reviewed/changed" lines from my own messages and the git history only. Then
  correct the line about commits, add "Tools used", and add the entries from C40 on.
- **AI generated:** the drafts of those lines, the "Tools used" section, and the entries from C40 on.
- **AI mistakes caught:** the log said that the AI never commits, which was not true, and it stopped at C39.
- **How it was checked:** each draft was traced to one of my messages or to a commit, and listed in a table
  for me to verify.
- **I reviewed/changed:** I told the AI never to invent a review, test or opinion, and to mark every draft so I can check it. I asked for the wrong line about commits to be corrected.
