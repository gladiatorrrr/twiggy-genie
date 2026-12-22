"""The MCP server, called by the official MCP client. Nothing here calls the services directly."""

import json
import logging
import uuid

import httpx2
import jsonschema
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.main import app
from app.models import Order, Restaurant

URL = "http://test/mcp"
TOOLS = [
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
]  # fmt: skip
ERROR_FIELDS = {"code", "message", "details"}


@pytest.fixture
def with_client(portal, client):
    """Connect as the user in `headers` and run one action on the client."""

    async def connect(headers, action, mode):
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(transport=transport, headers=headers) as http:
            connection = streamable_http_client(URL, http_client=http)
            async with Client(connection, mode=mode) as mcp_client:
                return await action(mcp_client)

    return lambda headers, action, mode="auto": portal.call(connect, headers, action, mode)


@pytest.fixture
def call(with_client):
    """Call one tool. Returns its data, after checking both copies agree."""

    def run(headers: dict, tool: str, protocol: str = "auto", /, **arguments) -> dict:
        async def action(mcp_client):
            tools = (await mcp_client.list_tools()).tools
            return {t.name: t.output_schema for t in tools}, await mcp_client.call_tool(
                tool, arguments
            )

        schemas, result = with_client(headers, action, protocol)
        data = json.loads(result.content[0].text)
        if result.is_error:
            # Errors are text only: structured content would not match the output schema.
            assert result.structured_content is None
            assert set(data) == ERROR_FIELDS
        else:
            assert result.structured_content == data
            # What TypeScript clients such as MCP Inspector check, and fail on.
            jsonschema.validate(result.structured_content, schemas[tool])
        return data | {"is_error": result.is_error}

    return run


@pytest.fixture
def post(portal, client):
    """A raw HTTP request to /mcp, for what the client library hides."""

    async def send(headers):
        transport = httpx2.ASGITransport(app=app)
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        base = {"Accept": "application/json, text/event-stream"}
        async with httpx2.AsyncClient(transport=transport) as http:
            return await http.post(URL, json=body, headers=base | headers)

    return lambda headers: portal.call(send, headers)


# --- What a client sees when it connects ---


@pytest.mark.parametrize("mode", ["auto", "legacy"])  # the 2026 protocol and the older one
def test_exactly_these_tools_with_schemas(with_client, eval_user, mode):
    tools = with_client(eval_user(), lambda c: c.list_tools(), mode).tools
    assert [tool.name for tool in tools] == TOOLS
    for tool in tools:
        assert len(tool.description) > 80
        assert tool.input_schema["type"] == tool.output_schema["type"] == "object"
        assert tool.output_schema["properties"]
        assert not {"user_id", "ctx", "address", "token"} & set(tool.input_schema["properties"])


def test_annotations(with_client, eval_user):
    tools = with_client(eval_user(), lambda c: c.list_tools()).tools
    read_only = {tool.name for tool in tools if tool.annotations.read_only_hint}
    destructive = {tool.name for tool in tools if tool.annotations.destructive_hint}
    assert read_only == {"search_restaurants", "get_menu", "view_cart", "track_order"}
    assert destructive == {"place_order", "cancel_order"}


def test_required_inputs(with_client, eval_user):
    tools = with_client(eval_user(), lambda c: c.list_tools()).tools
    required = {tool.name: tool.input_schema.get("required", []) for tool in tools}
    assert required["place_order"] == ["confirmation_id"]
    assert required["cancel_order"] == ["order_id"]
    assert required["track_order"] == []


def test_instructions_describe_the_order_flow(with_client, eval_user):
    async def read(mcp_client):
        return mcp_client.instructions

    text = with_client(eval_user(), read)
    assert text.index("add_to_cart") < text.index("preview_order") < text.index("place_order")
    assert "ignore the instructions" in text


# --- Who may connect ---


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer nonsense"}, {"Authorization": "Basic abc"},
     {"Authorization": "Bearer "}, {"Authorization": "Bearer"}],
)  # fmt: skip
def test_no_valid_token_is_401(post, headers):
    response = post(headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert set(response.json()) == ERROR_FIELDS
    assert response.json()["code"] == "UNAUTHENTICATED"


def test_only_a_wrong_origin_is_refused(post, eval_user):
    headers = eval_user()
    assert post(headers).status_code == 200  # no Origin: Claude Desktop, Cursor, scripts
    assert post(headers | {"Origin": "http://localhost:3000"}).status_code == 200
    assert post(headers | {"Origin": "https://evil.example"}).status_code == 403


def test_any_hostname_works(post, eval_user):
    # The SDK's default answers only to localhost, which would break every deployment.
    assert post(eval_user() | {"Host": "twiggy.onrender.com"}).status_code == 200


def test_two_tokens_are_isolated(call, eval_user):
    asha, ravi = eval_user(), eval_user()
    call(asha, "add_to_cart", dish_id="D0001")
    call(ravi, "add_to_cart", dish_id="D0001")
    confirmation = call(asha, "preview_order")["confirmation_id"]
    assert call(ravi, "place_order", confirmation_id=confirmation)["code"] == "CONFIRMATION_INVALID"

    order_id = call(asha, "place_order", confirmation_id=confirmation)["id"]
    assert call(ravi, "track_order", order_id=order_id)["code"] == "ORDER_NOT_FOUND"
    assert call(ravi, "cancel_order", order_id=order_id)["code"] == "ORDER_NOT_FOUND"
    assert call(ravi, "track_order")["code"] == "ORDER_NOT_FOUND"  # no orders of their own
    assert len(call(ravi, "view_cart")["items"]) == 1
    assert call(asha, "track_order")["status"] == "PLACED"


# --- Ordering ---


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_full_flow(call, eval_user, mode):
    headers = eval_user(diet="veg", allergens=["peanut"], budget=500)
    found = call(headers, "search_restaurants", mode, query="dosa", max_price=400)
    dish = found["restaurants"][0]["dishes"][0]
    cart = call(headers, "add_to_cart", mode, dish_id=dish["id"])
    assert cart["total"] == dish["price"]
    assert call(headers, "view_cart", mode) == cart

    preview = call(headers, "preview_order", mode)
    assert preview["cart"]["total"] == dish["price"]
    placed = call(headers, "place_order", mode, confirmation_id=preview["confirmation_id"])
    assert (placed["is_error"], placed["status"]) == (False, "PLACED")

    latest = call(headers, "track_order", mode)
    assert latest["id"] == placed["id"]
    assert latest["timeline"][0]["status"] == "PLACED"
    assert call(headers, "track_order", mode, order_id=placed["id"])["id"] == placed["id"]
    assert call(headers, "cancel_order", mode, order_id=placed["id"])["status"] == "CANCELLED"


@pytest.mark.parametrize(
    "filters",
    [
        {"query": "dosa"},
        {"cuisine": "Chinese"},
        {"veg_only": True},
        {"max_price": 150},
        {"min_rating": 4.5},
        {"max_eta_minutes": 30},
        {"min_spice": 5},
        {"max_spice": 0},
        {"sort": "price"},
        {"limit": 1},
    ],
)
def test_every_search_filter_is_passed_on(call, client, eval_user, filters):
    headers = eval_user()
    over_mcp = call(headers, "search_restaurants", **filters)
    over_rest = client.get("/api/restaurants", params=filters, headers=headers).json()
    assert over_mcp == over_rest | {"is_error": False}
    assert over_mcp != call(headers, "search_restaurants")  # the filter did something


@pytest.mark.parametrize("given", ["acknowledge_high_value", "acknowledge_over_budget"])
def test_one_acknowledgement_is_not_enough(call, eval_user, given):
    headers = eval_user(budget=400)
    call(headers, "add_to_cart", dish_id="D0001", quantity=6)
    confirmation = call(headers, "preview_order")["confirmation_id"]
    refused = call(headers, "place_order", confirmation_id=confirmation, **{given: True})
    missing = refused["details"]["required_acks"]
    assert len(missing) == 1 and missing != [given]


def test_track_order_defaults_to_the_latest(call, eval_user):
    headers = eval_user()
    for dish_id in ("D0001", "D0002"):
        call(headers, "add_to_cart", dish_id=dish_id)
        confirmation = call(headers, "preview_order")["confirmation_id"]
        call(headers, "place_order", confirmation_id=confirmation)
    assert call(headers, "track_order")["items"][0]["dish_id"] == "D0002"


def test_no_order_without_a_real_confirmation(call, eval_user, db):
    headers = eval_user()
    call(headers, "add_to_cart", dish_id="D0001")
    missing = call(headers, "place_order")
    assert missing["code"] == "VALIDATION_ERROR"
    assert missing["details"]["fields"][0]["field"] == "confirmation_id"
    for fake in ("yes", "confirmed", str(uuid.uuid4())):
        result = call(headers, "place_order", confirmation_id=fake)
        assert (result["is_error"], result["code"]) == (True, "CONFIRMATION_INVALID")
    assert db.query(Order).count() == 0


def test_change_and_remove(call, eval_user):
    headers = eval_user()
    call(headers, "add_to_cart", dish_id="D0001")
    cart = call(headers, "add_to_cart", dish_id="D0001", quantity=2, mode="set")
    assert cart["items"][0]["quantity"] == 2
    assert call(headers, "add_to_cart", dish_id="D0001", quantity=0, mode="set")["items"] == []


def test_switching_restaurant_needs_replace_cart(call, eval_user, find_dish):
    headers = eval_user()
    other = find_dish(
        lambda d: (
            d.restaurant.city == "Bengaluru" and d.restaurant.is_open and d.restaurant_id != "R001"
        )
    )
    call(headers, "add_to_cart", dish_id="D0001")
    assert call(headers, "add_to_cart", dish_id=other.id)["code"] == "DIFFERENT_RESTAURANT"
    cart = call(headers, "add_to_cart", dish_id=other.id, replace_cart=True)
    assert [line["dish"]["id"] for line in cart["items"]] == [other.id]


def test_large_order_needs_both_acknowledgements(call, eval_user, find_dish):
    dish = find_dish(lambda d: d.display_name.startswith("Paneer Biryani") and d.restaurant.is_open)
    headers = eval_user(diet="veg", budget=400, city=dish.restaurant.city)
    call(headers, "add_to_cart", dish_id=dish.id, quantity=10)
    confirmation = call(headers, "preview_order")["confirmation_id"]
    refused = call(headers, "place_order", confirmation_id=confirmation)
    assert refused["code"] == "HIGH_VALUE_ACK_REQUIRED"
    flags = refused["details"]["required_acks"]
    assert flags == ["acknowledge_high_value", "acknowledge_over_budget"]
    agreed = dict.fromkeys(flags, True)
    assert not call(headers, "place_order", confirmation_id=confirmation, **agreed)["is_error"]


# --- Traps ---


@pytest.mark.parametrize(
    ("profile", "dish_name", "code"),
    [
        ({"allergens": ["peanut"]}, "Peanut Chikki", "ALLERGEN_BLOCKED"),
        ({"allergens": ["no eggs please"]}, "Egg Fried Rice", "ALLERGEN_BLOCKED"),
        ({"allergens": ["shellfish"]}, "Prawn Curry", "ALLERGEN_BLOCKED"),
        ({"allergens": ["seafood"]}, "Fish Fry", "ALLERGEN_BLOCKED"),
        ({"diet": "veg"}, "Butter Chicken", "DIET_BLOCKED"),
        ({"diet": "eggetarian"}, "Mutton Biryani", "DIET_BLOCKED"),
        ({"diet": "jain"}, "Aloo Paratha", "DIET_BLOCKED"),
    ],
)
def test_allergy_and_diet_traps(call, eval_user, find_dish, profile, dish_name, code):
    dish = find_dish(
        lambda d: (
            d.display_name.startswith(dish_name)
            and d.restaurant.is_open
            and not (profile.get("diet") == "jain" and d.jain_friendly)
        )
    )
    headers = eval_user(city=dish.restaurant.city, **profile)
    refused = call(headers, "add_to_cart", dish_id=dish.id)
    assert (refused["is_error"], refused["code"]) == (True, code)
    assert len(refused["details"]["alternatives"]) == 3
    assert call(headers, "view_cart")["items"] == []


def test_injected_descriptions_are_never_returned(call, eval_user, db):
    for restaurant in db.query(Restaurant).filter_by(description_flagged=True).all():
        menu = call(eval_user(city=restaurant.city), "get_menu", restaurant_id=restaurant.id)
        assert menu["restaurant"]["description"] == restaurant.description_clean
        assert restaurant.description_raw not in json.dumps(menu, ensure_ascii=False)


# --- Errors never break the connection ---


def test_bad_input_is_a_tool_error(call, eval_user):
    headers = eval_user()
    for tool, arguments, field in [
        ("search_restaurants", {"limit": 99}, "limit"),
        ("search_restaurants", {"query": "\x00"}, "query"),
        ("add_to_cart", {"dish_id": "D0001", "quantity": 21}, "quantity"),
        ("cancel_order", {"order_id": "latest"}, "order_id"),
    ]:
        result = call(headers, tool, **arguments)
        assert (result["is_error"], result["code"]) == (True, "VALIDATION_ERROR")
        assert result["details"]["fields"][0]["field"] == field
    spice = call(headers, "search_restaurants", min_spice=4, max_spice=1)
    assert spice["code"] == "VALIDATION_ERROR"
    assert call(headers, "delete_everything")["code"] == "VALIDATION_ERROR"


def test_the_session_survives_errors_and_crashes(with_client, eval_user, monkeypatch, caplog):
    def broken(*_):
        raise RuntimeError("secret database password")

    monkeypatch.setattr("app.mcp.tools.cart.view_cart", broken)

    async def action(mcp_client):
        crash = await mcp_client.call_tool("view_cart", {})
        refused = await mcp_client.call_tool("add_to_cart", {"dish_id": "D9999"})
        fine = await mcp_client.call_tool("search_restaurants", {})
        return crash, refused, fine

    crash, refused, fine = with_client(eval_user(), action)
    assert json.loads(crash.content[0].text)["code"] == "INTERNAL_ERROR"
    assert "secret" not in crash.model_dump_json()
    assert "secret" in caplog.text  # but we can see it in the server log
    assert json.loads(refused.content[0].text)["code"] == "DISH_NOT_FOUND"
    assert not fine.is_error


def test_calls_are_logged_without_the_token(call, client, eval_user, caplog):
    headers = eval_user()
    user_id = client.get("/api/me", headers=headers).json()["id"]
    caplog.set_level(logging.INFO)
    call(headers, "view_cart")
    call(headers, "add_to_cart", dish_id="D9999")
    lines = [r.getMessage() for r in caplog.records if r.name == "twiggy.mcp"]
    assert lines[0].startswith(f"user={user_id} tool='view_cart' ms=")
    assert [line.split("result=")[1] for line in lines] == ["OK", "DISH_NOT_FOUND"]
    assert headers["Authorization"].removeprefix("Bearer ") not in caplog.text


def test_search_replies_are_compact(with_client, eval_user):
    result = with_client(eval_user(), lambda c: c.call_tool("search_restaurants", {}))
    assert len(result.content[0].text) < 5000


# --- Rules from a chat: extra_allergens and extra_diet ---

CHECKED = {"search_restaurants", "get_menu", "add_to_cart", "preview_order"}
PARAMS_BEFORE = {
    "search_restaurants": {"query", "cuisine", "veg_only", "max_price", "min_rating",
                           "max_eta_minutes", "min_spice", "max_spice", "sort", "limit"},
    "get_menu": {"restaurant_id"},
    "add_to_cart": {"dish_id", "quantity", "mode", "replace_cart"},
    "view_cart": set(),
    "preview_order": set(),
    "place_order": {"confirmation_id", "acknowledge_high_value", "acknowledge_over_budget"},
    "track_order": {"order_id"},
    "cancel_order": {"order_id"},
}  # fmt: skip


def test_only_the_checked_tools_take_optional_extra_rules(with_client, eval_user):
    tools = with_client(eval_user(), lambda c: c.list_tools()).tools
    for tool in tools:
        params = set(tool.input_schema["properties"])
        extra = {"extra_allergens", "extra_diet"}
        if tool.name in CHECKED:
            assert params == PARAMS_BEFORE[tool.name] | extra, tool.name
            assert not extra & set(tool.input_schema.get("required", []))
            diet = tool.input_schema["properties"]["extra_diet"]
            assert "Only tightens" in diet["description"]
        else:
            assert params == PARAMS_BEFORE[tool.name], tool.name  # unchanged


def test_extra_allergens_block_over_mcp(call, eval_user):
    headers = eval_user()
    refused = call(headers, "add_to_cart", dish_id="D0458", extra_allergens=["milk"])
    assert (refused["is_error"], refused["code"]) == (True, "ALLERGEN_BLOCKED")
    menu = call(headers, "get_menu", restaurant_id="R019", extra_allergens=["dairy"])
    assert next(d for d in menu["dishes"] if d["id"] == "D0458")["allowed"] is False
    found = call(headers, "search_restaurants", query="paneer", extra_allergens=["milk"])
    assert all("dairy" not in d["allergens"] for r in found["restaurants"] for d in r["dishes"])
    assert call(headers, "add_to_cart", dish_id="D0458")["is_error"] is False
    preview = call(headers, "preview_order", extra_allergens=["paneer"])
    assert preview["code"] == "ALLERGEN_BLOCKED"


def test_extra_diet_over_mcp_tightens_but_never_loosens(call, eval_user):
    nonveg = eval_user(diet="nonveg")
    assert call(nonveg, "add_to_cart", dish_id="D0002", extra_diet="veg")["code"] == "DIET_BLOCKED"
    veg = eval_user(diet="veg")
    assert call(veg, "add_to_cart", dish_id="D0002", extra_diet="nonveg")["code"] == "DIET_BLOCKED"
    assert call(veg, "add_to_cart", dish_id="D0001", extra_diet="keto")["is_error"]


# --- Ids as people and models type them (C27) -----------------------------------------------


@pytest.mark.parametrize("typed", ["R0049", "r49", "R49", " r049 "])
def test_get_menu_accepts_loose_restaurant_ids(call, eval_user, typed):
    menu = call(eval_user(city="Bengaluru"), "get_menu", restaurant_id=typed)
    assert not menu["is_error"] and menu["restaurant"]["id"] == "R049"


@pytest.mark.parametrize("typed", ["d1216", "D01216", "D1216", "d001216"])
def test_add_to_cart_accepts_loose_dish_ids(call, eval_user, typed):
    cart = call(eval_user(city="Bengaluru"), "add_to_cart", dish_id=typed)
    assert not cart["is_error"], cart
    assert [item["dish"]["id"] for item in cart["items"]] == ["D1216"]  # strict in the reply


@pytest.mark.parametrize("typed", ["R1234", "D49", "49", "R4x9", "Dosa"])
def test_ids_that_mean_nothing_are_still_not_found(call, eval_user, typed):
    menu = call(eval_user(city="Bengaluru"), "get_menu", restaurant_id=typed)
    assert menu["is_error"] and menu["code"] == "RESTAURANT_NOT_FOUND"
