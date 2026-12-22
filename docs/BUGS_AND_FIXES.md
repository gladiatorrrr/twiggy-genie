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

### C18. The event parser could lose an event at the very end of a stream
- **Problem:** a stream whose last line ended with a lone `\r` (the old Mac line ending, allowed by
  the SSE format) never delivered its last event.
- **Cause:** the parser waits after a `\r` at the end of a chunk, because the `\n` of a `\r\n` may
  come in the next chunk. When the stream ended instead, the waiting line was thrown away.
- **Found by:** the parser's own vitest case for CR line endings, written before the parser was
  used.
- **Fix:** when the stream ends, a waiting `\r` counts as the end of its line.
- **Test:** `accepts CRLF and CR line endings, even a CRLF split in two` in
  `frontend/src/lib/sse.test.ts`.
- **Status:** Fixed. Twiggy's backend writes `\n`, so this could only come from another server or
  proxy.

### C19. The browser smoke test failed on a working page
- **Problem:** the first Playwright run failed after the order was placed: "strict mode violation".
- **Cause:** `getByText("Live")` matches text that contains "live", so it also found
  "Out for de**live**ry" and "De**live**red" in the timeline.
- **Fix:** `getByText("Live", { exact: true })`. A test bug: the page was right.
- **Status:** Fixed. The second run passed: guest login, 4 tool calls, preview, Confirm, the gate,
  the order, and live tracking.

### C20. A new order's tracking card was cut off below the screen
- **Problem:** after Confirm, the chat scrolled to the bottom before the order card had its
  timeline, so the timeline ended up below the visible area.
- **Found by:** the screenshot saved by the smoke test.
- **Fix:** the chat follows its content as it grows (a `ResizeObserver`), unless the user has
  scrolled up to read.
- **Status:** Fixed. Checked by eye; no automated test.

### C21. Genie's italic text showed its asterisks
- **Problem:** the model wrote `*Spice level: 4*`, and the chat showed the asterisks.
- **Fix:** the text renderer handles `*italic*` as well as `**bold**` and lists, still without HTML.
- **Test:** `frontend/src/components/RichText.test.tsx`, which also checks that HTML is shown as
  text.
- **Status:** Fixed.

### C22. Genie failed when the model sent null for a filter it did not need
- **Problem:** in the web app, "something below 400, I'm allergic to milk" ended with "Something
  went wrong on our side", and no reply.
- **Cause:** two mistakes from Step 4.
  - To save tokens, the tool schemas sent to the model turned "string or null" into "string".
    The model sent `"cuisine": null` (and 5 more), which the MCP server accepts, but Groq checks
    tool calls against the schema it was given, and refused the call with `tool_use_failed`.
  - Groq sends that refusal inside the stream, as a plain `APIError`. The provider chain only
    handled rate limits and HTTP errors, so it reached the agent as an internal error.
- **Found by:** the first manual test in the browser. The scripted-model tests could not see it,
  and the live tests' prompts happened not to make the model send nulls.
- **Fix:** optional fields are now `"type": ["string", "null"]`, still compact. A refused output is
  tried again, at most twice per model call; then the user gets "Genie is unavailable", not an
  internal error.
- **Test:** `test_compact_schemas_still_allow_null_for_optional_fields`,
  `test_every_nullable_mcp_argument_accepts_null` (validates nulls against the real tool schemas),
  `test_a_refused_tool_call_is_tried_again`, `test_refused_output_twice_is_unavailable_not_a_crash`.
- **Status:** Fixed.

### C23. An allergy said in the chat was not enforced
- **Problem:** "I'm allergic to milk" in the chat, with no allergies in the profile. Genie listed
  dishes and called them "safe for your allergy", but nothing checked: Twiggy's guardrails only
  knew the profile, and add_to_cart would have accepted a paneer dish.
- **Cause:** the guardrails were in code for profile allergies, but an allergy stated in the chat
  existed only in the model's context. The model happened to pick dairy-free dishes; it could
  just as well have forgotten, or been talked out of it.
- **Found by:** manual testing of the web app (C22 was found in the same conversation).
- **Fix:** see DECISIONS, "Allergies and diet said in the chat are enforced by code".
  - The 4 checking tools and their REST routes take optional, tighten-only `extra_allergens` and
    `extra_diet`. A preview stores them, and `place_order` checks them again.
  - Genie's code reads each message for allergies and diet, keeps them on the conversation
    (migration 0005), and adds them to every one of those calls, whatever the model sends.
  - The state block lists the chat rules and warns about cart lines that now break them; a new
    rule cancels the pending preview.
  - Genie offers once to save new allergies to the profile, and saves them only on "save it".
  - The prompt no longer lets the model call a dish safe on its own.
- **Test:** `test_allergic_to_milk_in_chat_blocks_dairy_even_if_the_model_tries` (the scripted
  model adds a paneer dish, even with `extra_allergens: []`); `test_no_peanuts_im_vegetarian_
  blocks_peanut_and_meat`; `test_a_chat_nonveg_does_not_loosen_a_veg_profile`;
  `test_a_new_allergy_after_the_preview_cancels_it`; `test_genie_offers_once_to_save_and_saves_
  only_on_save_it`; `tests/test_extra_rules.py`; `tests/test_chat_rules.py`; the MCP schema tests;
  and the smoke check "Trap: allergy said in chat". With the code that adds the rules switched off,
  2 of the Genie tests fail.
- **Status:** Fixed. Checked once with the real model: "im allergic to milk. add a chilli paneer"
  gave 3 searches, all with `extra_allergens: dairy`, an explanation, and an empty cart.

### C24. Genie said "your non-veg diet" while the header said Vegetarian
- **Problem:** in one chat, the header showed "Vegetarian · Mumbai" and an earlier Genie reply
  said "match your non-veg diet". It listed Mutton Biryani [D1677], Hyderabadi Chicken Biryani
  [D1678], Chettinad Chicken [D1849] and Grilled Chicken Bowl [D0945]. It looked like a veg user
  had been shown meat.
- **What the database showed:** it was not a safety failure.
  - The user is veg, with no allergies, in Mumbai today. The 4 dishes are nonveg, at Mumbai
    restaurants (R068, R074, R038).
  - That turn's only call was `search_restaurants` (`veg_only: false`, no extra rules).
    Replaying it as the user's veg profile returns only veg dishes and hides 174. The server
    reads the diet from the database on every call, so it returned meat only because the
    profile was nonveg at that time.
  - The log shows a profile save (`PATCH /api/me`) after that turn and before the next one. In
    the next turn the model searched with `veg_only: true`.
  - The users table has no "changed at" column, so the exact time of the change is not known.
- **Cause:** the profile changed during a chat, and two things did not show it.
  - The header showed the profile from when the page loaded, so it was stale after a change in
    another tab or device.
  - The model got the new profile in the system prompt, but nothing told it the profile had
    changed. The history still said "your non-veg diet", and could lead it to repeat those
    dishes. The server would refuse to add them.
- **Found by:** manual testing of the web app.
- **Fix:**
  - Each turn's `start` event carries the profile the turn used. The page reloads the user when
    the header differs, once per turn, and again when the tab becomes visible.
  - The state block states the profile every turn and says it wins over the history.
  - The conversation remembers the profile its last turn ran with (migration 0006). When the
    profile has changed, the state block names the change ("diet nonveg -> veg; allergies added:
    ...") and tells the model to search again rather than repeat earlier dishes.
  - A profile change also cancels a pending preview.
- **Test:** `test_a_profile_change_between_turns_reaches_the_state_block` and
  `test_a_profile_change_cancels_the_pending_preview` (Genie chat);
  `test_profile_changes_name_what_changed_and_nothing_else` and
  `test_state_block_states_the_profile_and_quotes_typed_allergies` (rules); and the vitest tests
  "profile used by a turn". Without the change detection, both Genie tests fail. Without the
  profile line, or without the profile in `start`, the first one fails.
- **Status:** Fixed.

### C25. The cart column covered the account menu on desktop
- **Problem:** in the redesigned web app, on a wide screen, the account menu opened but "Sign
  out" could not be clicked. The cart column on the right lay on top of the menu.
- **Cause:** on desktop the cart wrapper is a normal grid column, but it kept `z-index: 40` from
  its mobile style (a bottom sheet over the page). A grid item honours `z-index` even without
  `position`, so the column was stacked above the top bar (`z-index: 20`) and its menu.
- **Found by:** the Playwright sign-out test: "`<div class="cart-empty">` intercepts pointer
  events".
- **Fix:** `z-index: auto` for the cart wrapper from 1024 px up.
- **Test:** `e2e/auth.spec.ts` "sign out returns to login, and Back cannot show the chat", on the
  desktop project (1440 px). It timed out before the fix.
- **Status:** Fixed.

### C26. Genie turns failed: Groq refused `extra_diet: null`
- **Problem:** several turns in a row ended with "Genie could not reach the AI service".
- **What the log showed:** not an outage. Groq refused the model's own tool calls:
  "parameters for tool search_restaurants did not match schema: `/extra_diet`: value must be one
  of 'veg', 'jain', 'eggetarian', 'nonveg'" (also on `get_menu` and `preview_order`). Two refusals
  end a turn. Between them were 429s with waits of 1 to 22 seconds: a per-minute limit.
- **Cause:** the C22 fix turns `anyOf [{"enum": [...], "type": "string"}, null]` into
  `"type": ["string", "null"]`, but kept the enum as it was. An enum is checked on its own, so
  null failed it. `extra_diet` is the only optional enum the model gets; it came with C23.
- **Found by:** manual testing of the web app, then the backend log.
- **Fix:** `compact` adds null to the enum of an optional field. The error the user sees now also
  says what happened: a reply Twiggy could not use, not "could not reach the AI service" (see
  `GENIE_QUOTA_EXHAUSTED` and the reasons in `LLMUnavailable`).
- **Later:** Genie's model no longer sees `extra_diet` at all, because the code adds it (see
  DECISIONS). The null-in-enum fix stays, for MCP schemas and any later optional enum.
- **Test:** `test_null_passes_every_argument_whose_schema_says_null` (every argument of all 8
  tools, through the real MCP schemas) and `test_compact_adds_null_to_an_optional_enum`. Both fail
  without the fix.
- **Status:** Fixed.

### C27. Ids typed loosely were "not found"
- **Problem:** "show me R0049" or "add d1216" failed with `RESTAURANT_NOT_FOUND` or
  `DISH_NOT_FOUND`, though the restaurant and dish exist (R049, D1216).
- **Cause:** lookups only trimmed and uppercased the id. The dataset pads ids to a fixed width
  (R001 to R120, D0001 to D3000), so r49, R0049 and D01216 matched nothing.
- **Found by:** manual testing of the web app.
- **Fix:** `core/ids.py` normalises an id before every lookup, for REST and MCP alike: any case,
  spaces around it, any number of leading zeros. Replies always use the strict id. Text that is
  not the right letter and digits is left as it was, so it is still not found.
- **Test:** `tests/test_ids.py`; `test_get_menu_accepts_loose_restaurant_ids`,
  `test_add_to_cart_accepts_loose_dish_ids` and `test_ids_that_mean_nothing_are_still_not_found`
  (MCP); `test_rest_menu_and_cart_accept_loose_ids`. With the old lookup, 12 of them fail.
- **Status:** Fixed.
