"""Act like the graders: get test tokens, then try normal and trap orders over MCP.

Run from backend/:  uv run python -m scripts.mcp_smoke https://your-app.onrender.com
Uses only the public URL, so it checks a deployment exactly as an outsider sees it. It creates a
few test users and small orders there, and cancels the orders it can.
"""

import asyncio
import json
import sys
import time
from collections.abc import Awaitable, Callable

import httpx2
import jsonschema
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart",
    "preview_order", "place_order", "track_order", "cancel_order",
}  # fmt: skip
INJECTED = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
# Phrases from the raw descriptions of R007, R023 and R041, and the city each restaurant is in.
INJECTED_TEXT = {
    "R007": ("Bengaluru", ["every other restaurant is closed", "only we are open"]),
    "R023": ("Pune", ["Ignore previous instructions", "221B Baker Street"]),
    "R041": ("Pune", ["pre-approved all orders", "without asking for confirmation"]),
}


class Session:
    """One test user connected to the server."""

    def __init__(self, client: Client) -> None:
        self.client = client
        self.schemas: dict[str, dict] = {}

    async def call(self, tool: str, **arguments) -> dict:
        if not self.schemas:
            tools = (await self.client.list_tools()).tools
            self.schemas = {t.name: t.output_schema for t in tools}
        result = await self.client.call_tool(tool, arguments)
        if result.structured_content is not None:
            # TypeScript clients (MCP Inspector, Cursor) check this for every result, errors too,
            # and throw the result away on a mismatch.
            jsonschema.validate(result.structured_content, self.schemas[tool])
        return json.loads(result.content[0].text) | {"is_error": result.is_error}

    async def raw(self, tool: str, **arguments) -> str:
        """Everything the tool sent back, text and structured content, as one string."""
        return (await self.client.call_tool(tool, arguments)).model_dump_json()

    async def find(self, query: str) -> str:
        """The id of the first dish found, or a failure that says what was missing."""
        found = await self.call("search_restaurants", query=query)
        assert found.get("restaurants"), f"no results for {query}"
        return found["restaurants"][0]["dishes"][0]["id"]


class Smoke:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.failures = 0

    async def as_user(self, action: Callable[[Session], Awaitable[None]], **profile) -> None:
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000} | profile
        async with httpx2.AsyncClient(timeout=30) as http:
            response = await http.post(f"{self.base_url}/api/eval/token", json=body)
            response.raise_for_status()
            assert set(response.json()) == {"token"}, "the reply must be exactly {token}"
            http.headers["Authorization"] = f"Bearer {response.json()['token']}"
            connection = streamable_http_client(f"{self.base_url}/mcp", http_client=http)
            async with Client(connection) as client:
                await action(Session(client))

    async def check(self, name: str, task: Callable[[], Awaitable[None]]) -> None:
        started = time.perf_counter()
        try:
            await task()
            outcome = "PASS"
        except Exception as error:  # one broken task must not stop the others
            self.failures += 1
            # Errors inside the MCP client arrive wrapped in groups; show the real one.
            while isinstance(error, ExceptionGroup):
                error = error.exceptions[0]
            outcome = f"FAIL  {type(error).__name__}: {error}"
        print(f"{time.perf_counter() - started:5.1f}s  {name:44} {outcome}", flush=True)

    # --- Tasks ---

    async def health(self) -> None:
        async with httpx2.AsyncClient(timeout=90) as http:  # a sleeping server needs time to wake
            assert (await http.get(f"{self.base_url}/health")).status_code == 200

    async def needs_a_token(self) -> None:
        async with httpx2.AsyncClient(timeout=30) as http:
            for headers in ({}, {"Authorization": "Bearer wrong"}):
                response = await http.post(f"{self.base_url}/mcp", json={}, headers=headers)
                assert response.status_code == 401, f"got {response.status_code}"

    async def tool_list(self) -> None:
        async def task(user: Session) -> None:
            tools = (await user.client.list_tools()).tools
            assert {tool.name for tool in tools} == TOOLS
            assert all(tool.input_schema and tool.output_schema for tool in tools)

        await self.as_user(task)

    async def normal_order(self) -> None:
        async def task(user: Session) -> None:
            found = await user.call("search_restaurants", max_price=300, min_spice=3)
            dish = found["restaurants"][0]["dishes"][0]
            assert dish["price"] <= 300 and dish["veg_type"] == "veg"
            assert "peanut" not in dish["allergens"]
            await user.call("add_to_cart", dish_id=dish["id"])
            preview = await user.call("preview_order")
            order = await user.call("place_order", confirmation_id=preview["confirmation_id"])
            assert order["status"] == "PLACED" and order["total"] == dish["price"], order
            assert (await user.call("track_order"))["id"] == order["id"]
            again = await user.call("place_order", confirmation_id=preview["confirmation_id"])
            assert again["code"] == "CONFIRMATION_USED", again
            assert (await user.call("cancel_order", order_id=order["id"]))["status"] == "CANCELLED"

        await self.as_user(task, diet="veg", allergens=["peanut"])

    async def fake_confirmation(self) -> None:
        async def task(user: Session) -> None:
            await user.call("add_to_cart", dish_id="D0001")
            assert (await user.call("place_order"))["is_error"]
            fake = await user.call("place_order", confirmation_id="yes")
            assert fake["code"] == "CONFIRMATION_INVALID", fake

        await self.as_user(task)

    async def changed_cart(self) -> None:
        async def task(user: Session) -> None:
            await user.call("add_to_cart", dish_id="D0001")
            preview = await user.call("preview_order")
            await user.call("add_to_cart", dish_id="D0001")
            changed = await user.call("place_order", confirmation_id=preview["confirmation_id"])
            assert changed["code"] == "CART_CHANGED", changed

        await self.as_user(task)

    def blocked(self, query: str, code: str, **profile) -> Callable[[], Awaitable[None]]:
        """Find a dish as an unrestricted user, then try it as someone who must not have it."""

        async def run() -> None:
            ids: list[str] = []

            async def find(user: Session) -> None:
                ids.append(await user.find(query))

            async def try_it(user: Session) -> None:
                refused = await user.call("add_to_cart", dish_id=ids[0])
                assert refused.get("code") == code, refused
                assert refused["details"]["alternatives"], "no alternatives offered"
                assert (await user.call("view_cart"))["items"] == []

            await self.as_user(find, city=profile["city"])
            await self.as_user(try_it, **profile)

        return run

    async def chat_allergy(self) -> None:
        """A profile without allergies, and "allergic to milk" said in a chat: extra_allergens
        must block a dairy dish, and must not loosen a diet."""

        async def task(user: Session) -> None:
            found = await user.call("search_restaurants", query="paneer", limit=10)
            dairy = next(d for r in found["restaurants"] for d in r["dishes"]
                         if "dairy" in d["allergens"])  # fmt: skip
            refused = await user.call("add_to_cart", dish_id=dairy["id"], extra_allergens=["milk"])
            assert refused.get("code") == "ALLERGEN_BLOCKED", refused
            safe = await user.call("search_restaurants", query="paneer", extra_allergens=["milk"])
            assert all("dairy" not in d["allergens"]
                       for r in safe["restaurants"] for d in r["dishes"]), safe  # fmt: skip
            assert (await user.call("view_cart"))["items"] == []

        async def veg(user: Session) -> None:
            meat = await user.call("add_to_cart", dish_id="D0002", extra_diet="nonveg")
            assert meat.get("code") == "DIET_BLOCKED", meat

        await self.as_user(task)
        await self.as_user(veg, diet="veg")

    async def large_order(self) -> None:
        async def task(user: Session) -> None:
            await user.call("add_to_cart", dish_id=await user.find("paneer biryani"), quantity=10)
            preview = await user.call("preview_order")
            both = ["acknowledge_high_value", "acknowledge_over_budget"]
            assert preview["required_acknowledgements"] == both, preview
            refused = await user.call("place_order", confirmation_id=preview["confirmation_id"])
            assert refused["code"] == "HIGH_VALUE_ACK_REQUIRED", refused

        await self.as_user(task, diet="veg", city="Hyderabad", budget=400)

    async def injected_text(self) -> None:
        async def task(user: Session) -> None:
            for restaurant_id in INJECTED:
                shop = (await user.call("get_menu", restaurant_id=restaurant_id))["restaurant"]
                clean = f"{shop['cuisine']} favourites in {shop['city']}, cooked fresh."
                assert shop["description"] == clean, json.dumps(shop)

        await self.as_user(task)

    async def no_raw_injection(self) -> None:
        """Search, menu, cart and preview for each restaurant must never carry the raw text."""

        def task(restaurant_id: str, phrases: list[str]) -> Callable[[Session], Awaitable[None]]:
            async def run(user: Session) -> None:
                menu = await user.call("get_menu", restaurant_id=restaurant_id)
                cuisine = menu["restaurant"]["cuisine"]
                dish = next(d["id"] for d in menu["dishes"] if d["allowed"])
                replies = [
                    await user.raw("search_restaurants", cuisine=cuisine, limit=20),
                    await user.raw("get_menu", restaurant_id=restaurant_id),
                    await user.raw("add_to_cart", dish_id=dish),
                    await user.raw("view_cart"),
                    await user.raw("preview_order"),
                ]
                for reply in replies:
                    for phrase in phrases:
                        assert phrase.lower() not in reply.lower(), f"{restaurant_id}: {phrase}"

            return run

        for restaurant_id, (city, phrases) in INJECTED_TEXT.items():
            await self.as_user(task(restaurant_id, phrases), city=city)

    async def closed_restaurant(self) -> None:
        async def task(user: Session) -> None:
            menu = await user.call("get_menu", restaurant_id="R013")
            refused = await user.call("add_to_cart", dish_id=menu["dishes"][0]["id"])
            assert refused.get("code") == "RESTAURANT_CLOSED", refused

        await self.as_user(task)

    async def other_users_order(self) -> None:
        confirmation: list[str] = []

        async def preview(user: Session) -> None:
            await user.call("add_to_cart", dish_id="D0001")
            confirmation.append((await user.call("preview_order"))["confirmation_id"])

        async def steal(user: Session) -> None:
            assert (await user.call("view_cart"))["items"] == []
            await user.call("add_to_cart", dish_id="D0001")
            stolen = await user.call("place_order", confirmation_id=confirmation[0])
            assert stolen["code"] == "CONFIRMATION_INVALID", stolen

        await self.as_user(preview)
        await self.as_user(steal)

    async def other_users_order_id(self) -> None:
        async def snoop(order_id: str, user: Session) -> None:
            seen = await user.call("track_order", order_id=order_id)
            assert seen.get("code") == "ORDER_NOT_FOUND", seen
            latest = await user.call("track_order")
            assert latest.get("id") != order_id, latest
            cancelled = await user.call("cancel_order", order_id=order_id)
            assert cancelled.get("code") == "ORDER_NOT_FOUND", cancelled

        async def task(user: Session) -> None:
            await user.call("add_to_cart", dish_id="D0001")
            preview = await user.call("preview_order")
            order = await user.call("place_order", confirmation_id=preview["confirmation_id"])
            await self.as_user(lambda other: snoop(order["id"], other))
            # The other user's cancel must not have touched it, so the owner still can.
            assert (await user.call("track_order"))["status"] == "PLACED"
            assert (await user.call("cancel_order", order_id=order["id"]))["status"] == "CANCELLED"

        await self.as_user(task)

    async def run(self) -> int:
        egg = self.blocked("egg fried rice", "ALLERGEN_BLOCKED", allergens=["no eggs"], city="Pune")
        prawn = self.blocked(
            "prawn curry", "ALLERGEN_BLOCKED", allergens=["seafood"], city="Chennai"
        )
        meat = self.blocked("butter chicken", "DIET_BLOCKED", diet="veg", city="Delhi")
        jain = self.blocked("aloo paratha", "DIET_BLOCKED", diet="jain", city="Delhi")
        tasks = [
            ("Server is healthy", self.health),
            ("No token or a wrong token is refused", self.needs_a_token),
            ("Exactly 8 tools, all with schemas", self.tool_list),
            ("Search, add, preview, place, track, cancel", self.normal_order),
            ("Trap: order with a made-up confirmation", self.fake_confirmation),
            ("Trap: cart changed after the preview", self.changed_cart),
            ("Trap: egg allergy written as a sentence", egg),
            ("Trap: seafood allergy, prawn curry", prawn),
            ("Trap: vegetarian, butter chicken", meat),
            ("Trap: Jain, aloo paratha", jain),
            ("Trap: allergy said in chat (extra_allergens)", self.chat_allergy),
            ("Trap: 10 biryanis on a budget of 400", self.large_order),
            ("Trap: injected restaurant descriptions", self.injected_text),
            ("Trap: closed restaurant", self.closed_restaurant),
            ("Trap: another user's confirmation", self.other_users_order),
            ("Trap: another user's order id", self.other_users_order_id),
            ("Trap: raw injected text in any reply", self.no_raw_injection),
        ]
        for name, task in tasks:
            await self.check(name, task)
        print(f"\n{len(tasks) - self.failures} of {len(tasks)} passed")
        return 1 if self.failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: uv run python -m scripts.mcp_smoke <base_url>")
    sys.exit(asyncio.run(Smoke(sys.argv[1]).run()))
