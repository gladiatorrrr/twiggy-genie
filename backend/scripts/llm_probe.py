"""One real call to Genie's LLM: prints the provider's rate limits and checks what Genie relies on.

Run from backend/:  uv run python -m scripts.llm_probe [--fallback]
Reads GENIE_LLM_* (or GENIE_FALLBACK_*) from the environment or .env. Never prints the key.
Makes 2 small requests: one plain, to read the limit headers, and one streamed with a tool.
"""

import json
import sys
import time

from openai import OpenAI

from app.config import settings

TOOL = {
    "type": "function",
    "function": {
        "name": "get_menu",
        "description": "Get every dish of one restaurant.",
        "parameters": {
            "type": "object",
            "properties": {"restaurant_id": {"type": "string", "description": "For example R001"}},
            "required": ["restaurant_id"],
        },
    },
}
ASK = [{"role": "user", "content": "Show me the menu of restaurant R001."}]


def target(fallback: bool) -> tuple[str, str, str]:
    if fallback:
        if not settings.genie_fallback_model:
            sys.exit("GENIE_FALLBACK_MODEL is not set.")
        key = settings.genie_fallback_api_key or settings.genie_llm_api_key
        base = settings.genie_fallback_base_url or settings.genie_llm_base_url
        model = settings.genie_fallback_model
    else:
        key, base, model = (
            settings.genie_llm_api_key,
            settings.genie_llm_base_url,
            settings.genie_llm_model,
        )
    if key is None:
        sys.exit("No API key: set GENIE_LLM_API_KEY in .env (see README).")
    return base, model, key.get_secret_value()


def main() -> None:
    base, model, key = target("--fallback" in sys.argv)
    client = OpenAI(base_url=base, api_key=key, timeout=30, max_retries=0)
    print(f"Provider: {base}\nModel:    {model}\n")

    # 1. A plain call with a tool, to read the headers.
    started = time.perf_counter()
    raw = client.chat.completions.with_raw_response.create(
        model=model, messages=ASK, tools=[TOOL], max_tokens=200
    )
    reply = raw.parse()
    seconds = time.perf_counter() - started
    print(f"1. Plain call: HTTP {raw.http_response.status_code} in {seconds:.1f}s")
    print(f"   Answered by: {reply.model}")
    calls = reply.choices[0].message.tool_calls or []
    print(f"   Tool call:   {[(c.function.name, c.function.arguments) for c in calls] or 'none'}")
    if reply.usage:
        print(
            f"   Tokens:      {reply.usage.prompt_tokens} in, {reply.usage.completion_tokens} out"
        )
    limits = {
        k: v for k, v in raw.headers.items() if "ratelimit" in k.lower() or k == "retry-after"
    }
    print("   Limit headers:")
    for name, value in sorted(limits.items()) or [("(none)", "")]:
        print(f"     {name}: {value}")

    # 2. Streaming and a tool call together, which Genie uses to show text as it arrives.
    started = time.perf_counter()
    stream = client.chat.completions.create(
        model=model,
        messages=ASK,
        tools=[TOOL],
        max_tokens=200,
        stream=True,
        stream_options={"include_usage": True},
    )
    chunks, text, args, name, usage = 0, "", "", None, None
    for chunk in stream:
        chunks += 1
        usage = chunk.usage or usage
        for choice in chunk.choices:
            text += choice.delta.content or ""
            for call in choice.delta.tool_calls or []:
                name = call.function.name or name if call.function else name
                args += (call.function.arguments or "") if call.function else ""
    seconds = time.perf_counter() - started
    print(f"\n2. Streamed call with a tool: {chunks} chunks in {seconds:.1f}s")
    print(f"   Tool call:   {name}({args})" if name else "   Tool call:   none")
    try:
        parsed = json.loads(args) if args else None
        print(f"   Arguments parse as JSON: {parsed is not None}")
    except json.JSONDecodeError:
        print("   Arguments parse as JSON: NO")
    print(f"   Text:        {text[:80]!r}")
    print(
        f"   Usage in stream: {bool(usage)}"
        + (f" ({usage.prompt_tokens} in, {usage.completion_tokens} out)" if usage else "")
    )


if __name__ == "__main__":
    main()
