"""Genie's only way to act: the MCP tools, called with the user's own token, like any MCP client.

With GENIE_MCP_URL set, Genie calls that server over HTTP. Without it, it calls this app's own
/mcp in-process: the same protocol, auth and code, without a network hop or a second invocation.
"""

import json
from contextlib import AsyncExitStack
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

IN_PROCESS_URL = "http://twiggy.internal/mcp"
_tool_cache: dict[str, list[dict[str, Any]]] = {}


def compact(schema: Any) -> Any:
    """The same schema in fewer tokens, for the model. Pydantic writes every optional field as
    anyOf [X, null] with default null, and adds a title to each. anyOf [{"type": "string"}, null]
    becomes "type": ["string", "null"]: null must stay allowed, because models send it for filters
    they do not use, and Groq refuses a call that does not match the schema (C22). An enum gets null
    as a value as well (C26). Descriptions, types and limits are kept."""
    if isinstance(schema, list):
        return [compact(v) for v in schema]
    if not isinstance(schema, dict):
        return schema
    options = schema.get("anyOf")
    if isinstance(options, list) and len(options) == 2 and {"type": "null"} in options:
        other = next(o for o in options if o != {"type": "null"})
        if isinstance(other.get("type"), str):
            other = other | {"type": [other["type"], "null"]}
            if isinstance(other.get("enum"), list) and None not in other["enum"]:
                # An enum is checked on its own: null must be one of its values too (C26).
                other = other | {"enum": [*other["enum"], None]}
            schema = {k: v for k, v in schema.items() if k != "anyOf"} | other
    return {
        k: compact(v)
        for k, v in schema.items()
        if k != "title" and not (k == "default" and v is None)
    }


# Genie's code adds the chat's diet to every checked call (ChatRules.tool_arguments), so the model
# is not shown the argument: fewer tokens, and nothing for it to get wrong (C26). MCP clients still
# see it. extra_allergens stays visible: it can only add checks, and the model may hear allergies
# the code's rules do not catch.
HIDDEN_ARGUMENTS = ("extra_diet",)
_DIET_HINT = ("extra_allergens or extra_diet", "extra_allergens (the code adds a stated diet)")


def for_genie(name: str, description: str, schema: dict[str, Any]) -> dict[str, Any]:
    """One tool as Genie's model sees it: compact, without the arguments the code fills in."""
    parameters = compact(schema)
    properties = {
        k: v for k, v in parameters.get("properties", {}).items() if k not in HIDDEN_ARGUMENTS
    }
    parameters = parameters | {"properties": properties}
    if "required" in parameters:
        parameters["required"] = [k for k in parameters["required"] if k not in HIDDEN_ARGUMENTS]
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description.replace(*_DIET_HINT),
            "parameters": parameters,
        },
    }


class MCPTools:
    def __init__(self, token: str, url: str | None = None) -> None:
        self.token = token
        self.url = url
        self._stack = AsyncExitStack()
        self._client: Client | None = None

    async def __aenter__(self) -> "MCPTools":
        headers = {"Authorization": f"Bearer {self.token}"}
        if self.url:
            http = httpx2.AsyncClient(headers=headers, timeout=30)
            url = self.url
        else:
            from app.main import app  # here, because app.main imports Genie's route

            transport = httpx2.ASGITransport(app=app)
            http = httpx2.AsyncClient(transport=transport, headers=headers, timeout=30)
            url = IN_PROCESS_URL
        await self._stack.enter_async_context(http)
        connection = streamable_http_client(url, http_client=http)
        self._client = await self._stack.enter_async_context(Client(connection))
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._stack.aclose()

    async def tool_schemas(self) -> list[dict[str, Any]]:
        """The 8 tools in the shape OpenAI-compatible APIs expect, as for_genie() shows them.
        Fetched once per process."""
        key = self.url or IN_PROCESS_URL
        if key not in _tool_cache:
            assert self._client
            tools = (await self._client.list_tools()).tools
            _tool_cache[key] = [
                for_genie(tool.name, tool.description or "", tool.input_schema) for tool in tools
            ]
        return _tool_cache[key]

    async def call(self, name: str, arguments: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
        """(is_error, data). Errors are tool results too: {code, message, details}."""
        assert self._client
        result = await self._client.call_tool(name, arguments)
        text = result.content[0].text if result.content else "{}"
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = {"code": "BAD_TOOL_RESULT", "message": text[:500], "details": {}}
        return bool(result.is_error), data if isinstance(data, dict) else {"value": data}
