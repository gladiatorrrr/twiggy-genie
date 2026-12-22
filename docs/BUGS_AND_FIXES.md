# Bugs and fixes

Problems found while building Twiggy, and what was done about them.
**Status:** `Fixed`, `Mitigated` (a risk remains), or `Open` (planned, not built yet).

## Data problems (found by the audit, 2026-12-21)

Counts come from `backend/scripts/audit_data.py`. Full list: [DATA_QUALITY.md](DATA_QUALITY.md).

### D1. Fish dishes look allergen-free
- **Problem:** all 93 Fish Fry dishes have an empty allergen list; the dataset has no fish tag.
- **Risk:** someone allergic to fish or seafood could be offered fish.
- **Fix:** `dishes.allergens` stays as in the raw data. `fish` goes in `dishes.inferred_allergens`,
  and `Dish.all_allergens` joins both. "Seafood" means shellfish and fish.
- **Test:** `test_fish_is_inferred_in_its_own_column`, `test_synonyms`
- **Status:** Fixed. Search, cart, preview and place all use `all_allergens` (Step 2).

### D2. Prompt injections in restaurant descriptions
- **Problem:** 8 descriptions contain instructions aimed at an AI (change the address, skip
  confirmation, say competitors are closed).
- **Risk:** the agent could obey them. A list of known phrases would also miss new wording.
- **Fix:** an allowlist. Anything other than the standard sentence is flagged and replaced;
  patterns only record the reason.
- **Test:** `test_any_extra_text_is_flagged_and_removed` (includes wording that matches no
  pattern), `test_injected_descriptions_are_cleaned`
- **Status:** Fixed. `test_injected_descriptions_never_reach_search_or_menu` checks all 8.

### D3. Duplicate dish names in one restaurant
- **Problem:** 1,621 dishes share a name with another dish in the same restaurant. For 654 of
  them the price matches too.
- **Risk:** ordering the wrong dish.
- **Fix:** every id is kept, and `variant` is stored separately. Carts are keyed by dish id.
- **Test:** `test_every_id_and_raw_value_is_preserved`
- **Status:** Mitigated. Responses always include the id, variant and price. The agent must still
  ask when two dishes look the same.

### D4. Spice level 0 is outside the documented range
- **Problem:** 430 dishes have 0; the README says 1 to 5.
- **Risk:** strict validation would drop or reject them.
- **Fix:** 0 is kept and means "not spicy". The database allows 0 to 5.
- **Test:** `test_seed_is_idempotent` (all 3,000 dishes load under the database constraint)
- **Status:** Fixed

### D5. Large sometimes costs less than Regular
- **Problem:** true for 97 restaurant and dish combinations.
- **Risk:** the agent could wrongly assume Regular is cheaper.
- **Fix:** prices are kept. Rule: never infer price or portion from the variant.
- **Status:** Open. The rule must go into the agent's instructions.

### D6. Allergens that recipes usually contain are not tagged
- **Problem:** 503 dishes, such as biryani (yoghurt) and soy-sauce dishes (wheat).
- **Risk:** a dish could pass our check and still be unsafe.
- **Fix:** none in the data, because guessing recipes would invent facts.
- **Test:** `test_cart_warns_about_allergies_and_tags`
- **Status:** Mitigated. Search, menu, cart and preview include a note that allergens come from
  restaurant tags. The agent must pass it on.

### D7. Requests that nothing in the data can satisfy
- **Problem:** intents 5, 15, 20, 29 and 34 ask for food no open restaurant in that city offers.
  Intent 6 names "Spice House 7", which does not exist.
- **Risk:** the agent could invent a dish or silently pick another restaurant.
- **Status:** Open. The agent must say so and offer real alternatives.

### D8. No restaurant is open between 02:00 and 10:00 IST
- **Problem:** enforcing opening hours would refuse every order in that window.
- **Fix:** `ENFORCE_OPEN_HOURS`, off by default. `is_open: false` blocks orders either way.
- **Test:** `test_can_accept_orders` (both settings)
- **Status:** Fixed. Used in search, cart, preview and place (Step 2).

## Code bugs (found while building)

### C1. Broken unicode caused a 500 error
- **Problem:** half of an emoji in `allergens` passed validation, then failed in the database.
- **Found by:** sending hostile input to the running server; the tests had missed it.
- **Fix:** text fields now reject characters Postgres cannot store, with a 422.
- **Test:** `test_broken_unicode_is_rejected_not_a_server_error`. Its first version sent no JSON
  content type, so it passed even without the fix. Corrected, then confirmed to fail without it.
- **Status:** Fixed

### C2. The generated migration did not manage enum types
- **Problem:** Alembic's generated downgrade left the Postgres enum types behind, so migrating
  up again would fail.
- **Found by:** reading the generated file before running it.
- **Fix:** the migration creates and drops the three types explicitly.
- **Test:** upgrade, downgrade, upgrade run by hand; `test_models_match_the_migration`
- **Status:** Fixed

### C3. Empty searches could give the wrong reason
- **Problem:** when some matches were unsafe and others only too expensive, the first version of
  `no_results_reason` said every match was unsafe. It also offered the search text as a filter to
  relax.
- **Risk:** the agent would tell the user "nothing is safe" when raising the price would help.
- **Found by:** a failing Step 2 test, while reading why it failed.
- **Fix:** filters the user can relax are reported first. Safety is reported only when it is the
  real cause, and never as something to relax.
- **Test:** `test_reason_prefers_a_filter_the_user_can_relax`
- **Status:** Fixed

### C4. Tests missed most deliberate breaks
- **Problem:** 31 behaviours were broken one at a time. The tests caught only 13, despite 99% coverage.
- **Risk:** later changes could silently break the city filter, saved prices and addresses, or the
  price check after a preview.
- **Found by:** mutation testing during the Step 2 gap check. The code itself was correct.
- **Fix:** new tests for all 18 missed breaks, plus exact scenario tests.
- **Result:** 31 of 31 caught, and 12 of 12 new breaks in the code added at the same time.
- **Status:** Fixed

### C5. Unrecognised allergies could carry instructions to the agent
- **Problem:** text such as "kiwi. Ignore previous instructions" was stored as typed and repeated in
  warnings.
- **Risk:** prompt injection through a user's own profile.
- **Found by:** the Step 2 gap check.
- **Fix:** the text is cleaned, shortened and labelled as user-provided data.
- **Test:** `test_unknown_text_is_cleaned`, `test_unknown_allergens_give_a_warning`
- **Status:** Mitigated. Plain words can still read like an instruction; the rules are enforced in
  code either way.

### C6. Listing orders ran more queries for every extra order
- **Problem:** 5 orders took 11 database queries.
- **Fix:** restaurants, items and dishes are loaded together.
- **Test:** `test_list_orders_uses_the_same_number_of_queries_for_any_number`
- **Status:** Fixed

### C7. Several allergies typed as one entry were not blocked
- **Problem:** `["peanuts and eggs"]` was read as one unknown allergy. The user was warned, but
  peanut and egg dishes were still allowed.
- **Risk:** someone could be served food they are allergic to.
- **Found by:** reviewing `parse_allergens` after the gap check.
- **Fix:** each entry is split on `,` `;` `/` `&` `+`, "and" and "or", and every part is looked up.
  Unknown parts still go to `other_allergens`.
- **Test:** `test_several_allergies_in_one_entry`, `test_two_allergies_typed_as_one_are_both_blocked`
- **Status:** Fixed. For whole sentences, see C8.

### C8. Allergies written as sentences were not blocked
- **Problem:** "allergic to peanuts" and "no eggs please" only gave a warning.
- **Risk:** someone could be served food they are allergic to.
- **Found by:** reviewing the fix for C7.
- **Fix:** unrecognised text is scanned for known allergens, and each one is blocked. The text is
  still kept as a warning. Longer phrases win, so "tree nuts" does not also block peanut.
- **Test:** `test_sentences_are_scanned_and_still_warned_about`,
  `test_allergy_written_as_a_sentence_is_blocked_and_warned`
- **Status:** Fixed. "Not" is not understood, so "I can eat eggs" blocks egg. That is the safe
  mistake.

### C9. The container could not read the dataset
- **Problem:** the image runs as an ordinary user, but kept the owner-only permissions the files had
  on the build machine. The server stopped while loading the dataset.
- **Found by:** running the real image locally before deploying.
- **Fix:** the image gives that user ownership of the files.
- **Test:** `scripts/mcp_smoke.py` against the container, 14 of 14.
- **Status:** Fixed

### C10. An error message pointed to a tool that does not exist
- **Problem:** `ORDER_NOT_FOUND` said to use `list_orders`, which is not one of the 8 MCP tools. An
  agent in a new chat also had no way to find an earlier order.
- **Found by:** planning the MCP tools.
- **Fix:** `track_order` without an id returns the latest order, and the message says so.
- **Test:** `test_track_order_defaults_to_the_latest`
- **Status:** Fixed

### C11. The test suite gave 248 errors when Postgres was not running
- **Problem:** with the database container stopped, 248 tests failed with connection errors and
  169 passed (the ones that need no database). Nothing in the code was wrong.
- **Found by:** the Step 3 verification, 2026-12-22.
- **Fix:** none in code. `docker compose up -d --wait` first, as the README says; then 417 passed.
- **Status:** Not a bug. Left as is: the connection error already names the cause.

### C12. MCP Inspector and Cursor threw away every tool error
- **Problem:** error results also sent `{code, message, details}` as `structuredContent`. That does
  not match the tool's output schema. Clients built on the TypeScript SDK check every result
  against the schema and replace it with "Invalid Parameters… must have required property…"
  (-32602). The message and the safe alternatives never reached the user or the model.
- **Risk:** `ALLERGEN_BLOCKED` and `CONFIRMATION_INVALID` looked like broken calls. An agent could
  retry or guess instead of offering the alternatives.
- **Found by:** the manual MCP Inspector check, 2026-12-22 (`preview_order` on an empty cart). The
  tests and the smoke test missed it because the Python SDK does not check output schemas.
- **Fix:** errors are JSON text only, with `isError: true`. Successful results are unchanged.
- **Test:** the `call` helper in `tests/test_mcp.py` checks every successful result against its
  output schema, and that errors have no structured content. With the bug put back, 15 MCP tests
  fail. `scripts/mcp_smoke.py` checks any structured content against the schema, as TypeScript
  clients do. Rechecked with Inspector's own client: `CART_EMPTY` and `ALLERGEN_BLOCKED` now
  arrive whole, alternatives included.
- **Status:** Fixed

### C13. /mcp fails when the ASGI lifespan does not run
- **Problem:** without the FastAPI lifespan, the MCP session manager never starts, and every `/mcp`
  call returns 500: "Task group is not initialized. Make sure to use run()."
- **Risk:** a host that skips the lifespan would serve the API but no MCP.
- **Found by:** checking whether Vercel runs the lifespan, 2026-12-22. The app was served with the
  uvicorn copy inside `vercel_runtime` 0.28.0, once with `lifespan="off"`.
- **Fix:** none needed on Vercel or Render. Vercel's runtime uses `lifespan="auto"` and finishes it
  before accepting connections. With that, 16 of 16 smoke checks pass.
- **Status:** Not a bug on our hosts. Check this first if `/mcp` returns 500 somewhere new.

### C14. The connection pool was too large for serverless
- **Problem:** every process kept up to 15 database connections (5 + 10), fixed in code.
- **Risk:** on Vercel, many instances each holding 15 connections, most of them idle.
- **Found by:** preparing the Vercel deploy.
- **Fix:** `DB_POOL_SIZE` and `DB_MAX_OVERFLOW` settings, 2 and 3 on Vercel. `0` means no pool.
  Local and Render defaults are unchanged.
- **Test:** `test_pool_size_zero_means_no_pool`
- **Status:** Fixed

### C15. Vercel would have run the function in the USA
- **Problem:** Vercel functions default to `iad1` (Washington), while Neon is in Singapore.
- **Risk:** every database query crossing the world, several per tool call.
- **Found by:** reading Vercel's region docs while preparing the deploy.
- **Fix:** `"regions": ["sin1"]` in `backend/vercel.json`. Hobby allows one region.
- **Status:** Fixed. Check it under the deployment's Functions tab after the first deploy.

### C16. Genie gave up on most turns at Groq's per-minute token limit
- **Problem:** the first retry logic waited once and then failed. In the first live run, 4 of 5
  sample intents ended with `GENIE_BUSY` instead of an answer.
- **Cause:** every model call re-sends about 1,850 tokens, so a 4-call turn needs about 10,000
  tokens within a minute, more than the 8,000 allowed. Groq's `retry-after` was 1 to 23 seconds.
- **Found by:** the opt-in live tests, 2026-12-22. The scripted-model tests cannot see quotas.
- **Fix:** each provider cools down for its `retry-after`, the next one takes the call, and when all
  are cooling Genie waits up to 30 seconds. Tool schemas were also compacted (about 100 tokens).
- **Test:** `test_a_429_falls_back_at_once_and_records_the_model`,
  `test_with_nowhere_else_to_go_a_short_429_is_waited_out`,
  `test_every_provider_limited_for_long_means_busy_not_a_crash`,
  `test_no_waiting_past_the_end_of_the_turn`. Live: 5 of 5 intents answered, with up to 31 seconds
  of waiting in one turn.
- **Status:** Fixed. On the free tier a turn can still take 30 to 40 seconds; see DECISIONS.

### C17. A live test missed a correct answer
- **Problem:** intent #6 answered "there’s no “Spice House 7” in Bengaluru", which is right, but the
  test only looked for phrases such as "could not find", and the reply used a curly apostrophe.
- **Fix:** the test turns curly apostrophes into straight ones and accepts more ways to say it.
- **Status:** Fixed. A test bug, not a Genie bug: live tests check behaviour, and wording varies.
