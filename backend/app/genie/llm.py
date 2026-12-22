"""The model behind Genie: any OpenAI-compatible API, as a chain of providers tried in order.

A rate limit (429) is common on free tiers. If the provider says the limit frees up within a few
seconds (Groq's 8,000 tokens a minute), we wait once and retry. Otherwise, or on a timeout or a
server error, the next provider in the chain takes the call. When none can, LLMUnavailable tells
the user to try again shortly. A provider only takes over before any text was streamed, so a reply
never mixes two models.
"""

import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

import openai
from openai import AsyncOpenAI

from app.config import Settings

logger = logging.getLogger("twiggy.genie")
MAX_BAD_OUTPUT = 2  # tries per model call when the provider refuses the model's output
ERROR_COOLDOWN = 20  # seconds before retrying a provider that failed with a server error


@dataclass(frozen=True)
class Provider:
    label: str  # main, fallback or fallback2
    base_url: str
    model: str
    api_key: str = field(repr=False)
    price_in_per_m: float
    price_out_per_m: float

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.price_in_per_m + tokens_out * self.price_out_per_m) / 1_000_000


def providers_from_settings(settings: Settings) -> list[Provider]:
    """main, then fallback, then fallback2, each only if configured."""
    providers = []
    main_key = settings.genie_llm_api_key
    if main_key:
        providers.append(
            Provider("main", settings.genie_llm_base_url, settings.genie_llm_model,
                     main_key.get_secret_value(), settings.genie_price_in_per_m,
                     settings.genie_price_out_per_m)
        )  # fmt: skip
    if settings.genie_fallback_model:
        base = settings.genie_fallback_base_url or settings.genie_llm_base_url
        key = settings.genie_fallback_api_key
        if key is None and base == settings.genie_llm_base_url:
            key = main_key  # same provider: the same key works. Never send it anywhere else.
        if key:
            providers.append(
                Provider("fallback", base, settings.genie_fallback_model, key.get_secret_value(),
                         settings.genie_fallback_price_in_per_m,
                         settings.genie_fallback_price_out_per_m)
            )  # fmt: skip
    if (
        settings.genie_fallback2_model
        and settings.genie_fallback2_base_url
        and settings.genie_fallback2_api_key
    ):
        providers.append(
            Provider("fallback2", settings.genie_fallback2_base_url, settings.genie_fallback2_model,
                     settings.genie_fallback2_api_key.get_secret_value(),
                     settings.genie_fallback2_price_in_per_m,
                     settings.genie_fallback2_price_out_per_m)
        )  # fmt: skip
    return providers


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON text, as the model wrote it


@dataclass
class Completion:
    text: str
    tool_calls: list[ToolCall]
    tokens_in: int
    tokens_out: int
    model: str
    provider: str
    cost_usd: float
    waited_seconds: float = 0


@dataclass
class TextDelta:
    text: str


class LLMUnavailable(Exception):
    """No provider could answer, and why, as the user should hear it:
    quota: every provider has used its daily quota; try again in hours.
    busy: a per-minute limit; try again in seconds.
    bad_output: the provider refused the model's own reply (e.g. a malformed tool call).
    outage: a provider could not be reached or failed (5xx, timeout, connection)."""

    REASONS = ("quota", "busy", "bad_output", "outage")

    def __init__(self, busy: bool | str, detail: str, retry_after: float | None = None) -> None:
        super().__init__(detail)
        # Older callers pass a bool: True was "rate limited", False "unavailable".
        self.reason = busy if isinstance(busy, str) else ("busy" if busy else "outage")
        self.retry_after = retry_after

    @property
    def busy(self) -> bool:
        return self.reason in ("busy", "quota")


DAILY_LIMIT = re.compile(r"per day|\((?:TPD|RPD)\)", re.IGNORECASE)
DAILY_WAIT = 15 * 60  # a 429 with a longer wait than this is a daily quota, whatever it says


def rate_limit_kind(error: openai.RateLimitError, wait: float) -> str:
    """ "quota" for a daily limit, "busy" for a per-minute one. Groq says which in the message:
    "Rate limit reached ... on tokens per day (TPD)" or "... per minute (TPM)"."""
    return "quota" if DAILY_LIMIT.search(str(error)) or wait > DAILY_WAIT else "busy"


class LLM(Protocol):
    def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], deadline: float
    ) -> AsyncIterator[TextDelta | Completion]:
        """Yields text as it arrives, then one Completion."""
        ...


def parse_duration(text: str | None) -> float | None:
    """ "2.5", "2.512s", "14m24s" or "1h2m3s" in seconds."""
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass
    parts = re.findall(r"(\d+(?:\.\d+)?)(ms|h|m|s)", text)
    if not parts:
        return None
    scale = {"h": 3600, "m": 60, "s": 1, "ms": 0.001}
    return sum(float(number) * scale[unit] for number, unit in parts)


def retry_after(error: openai.RateLimitError) -> float | None:
    """How long until the limit frees up, from the provider's headers."""
    headers = error.response.headers
    return parse_duration(headers.get("retry-after")) or parse_duration(
        headers.get("x-ratelimit-reset-tokens")
    )


class ChainLLM:
    def __init__(
        self, providers: list[Provider], settings: Settings, http_client: Any = None
    ) -> None:
        """http_client: only for tests, to answer without the network."""
        self.providers = providers
        self.settings = settings
        self.clients = {
            p.label: AsyncOpenAI(
                base_url=p.base_url,
                api_key=p.api_key,
                timeout=settings.genie_llm_timeout_seconds,
                max_retries=0,  # retries are decided here, per provider
                http_client=http_client,
            )
            for p in providers
        }
        # When each provider may be tried again (monotonic clock). Shared by every turn in this
        # process, so a provider that just answered 429 is not asked again straight away.
        self.cooling: dict[str, float] = {p.label: 0.0 for p in providers}

    async def stream(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], deadline: float
    ) -> AsyncIterator[TextDelta | Completion]:
        """Try each provider not cooling down, in order. When all are, wait for the soonest if
        that is short and the turn has time; otherwise give up with LLMUnavailable."""
        failures, waited, bad_output = [], 0.0, 0
        reasons: dict[str, str] = {}  # each provider's last failure: quota, busy, outage
        for _ in range(len(self.providers) + 4):  # a few rounds at most
            for provider in self.providers:
                if self.cooling[provider.label] > time.monotonic():
                    continue
                started = False
                try:
                    async for event in self._one(provider, messages, tools):
                        started = True
                        if isinstance(event, Completion):
                            event.waited_seconds = waited
                        yield event
                    return
                except openai.RateLimitError as error:
                    if started:
                        raise LLMUnavailable(True, f"{provider.label} stopped mid-reply") from error
                    wait = retry_after(error) or 60
                    kind = rate_limit_kind(error, wait)
                    reasons[provider.label] = kind
                    self.cooling[provider.label] = time.monotonic() + wait
                    # The provider's own words say which limit: per minute (TPM) or per day.
                    logger.warning("LLM 429 provider=%s model=%s kind=%s retry_after=%s: %s",
                                   provider.label, provider.model, kind, wait,
                                   str(error)[:300])  # fmt: skip
                    label = "daily quota used" if kind == "quota" else "rate limited"
                    failures.append(f"{provider.label}: {label} for {wait:.0f}s")
                except (openai.APIStatusError, openai.APIConnectionError) as error:
                    if started:
                        raise LLMUnavailable(False, f"{provider.label} failed mid-reply") from error
                    status = getattr(error, "status_code", None)
                    reasons[provider.label] = "outage"
                    self.cooling[provider.label] = time.monotonic() + ERROR_COOLDOWN
                    logger.warning("LLM error provider=%s model=%s status=%s: %s",
                                   provider.label, provider.model, status,
                                   type(error).__name__)  # fmt: skip
                    failures.append(f"{provider.label}: {status or type(error).__name__}")
                except openai.APIError as error:
                    # An error sent inside the stream, e.g. Groq refusing the model's own tool call
                    # (tool_use_failed). The next try usually works: a model's output varies.
                    if started:
                        raise LLMUnavailable(False, f"{provider.label} failed mid-reply") from error
                    bad_output += 1
                    logger.warning("LLM output refused provider=%s model=%s: %s",
                                   provider.label, provider.model, str(error)[:300])  # fmt: skip
                    failures.append(f"{provider.label}: output refused")
                    if bad_output >= MAX_BAD_OUTPUT:
                        raise LLMUnavailable("bad_output", "; ".join(failures[-4:])) from error
            # Every provider is cooling down. Wait for the first one, if it is worth it.
            now = time.monotonic()
            pause = max(0.0, min(self.cooling.values()) - now)
            if pause > self.settings.genie_max_wait_seconds or now + pause > deadline - 15:
                break
            await asyncio.sleep(pause)
            waited += pause
        raise LLMUnavailable(
            self._why(reasons, bad_output),
            "; ".join(failures[-4:]) or "no provider configured",
            retry_after=max(0.0, min(self.cooling.values()) - time.monotonic()) or None,
        )

    def _why(self, reasons: dict[str, str], bad_output: int) -> str:
        """One reason for the user. Daily quota only if every provider is out of it; otherwise a
        per-minute limit (it clears soon) wins over an outage."""
        kinds = set(reasons.values())
        if kinds and kinds == {"quota"} and len(reasons) == len(self.providers):
            return "quota"
        if kinds & {"busy", "quota"}:
            return "busy"
        if bad_output and not kinds:
            return "bad_output"
        return "outage"

    async def _one(
        self, provider: Provider, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
    ) -> AsyncIterator[TextDelta | Completion]:
        extra = {}
        if self.settings.genie_reasoning_effort:
            extra["reasoning_effort"] = self.settings.genie_reasoning_effort
        stream = await self.clients[provider.label].chat.completions.create(
            model=provider.model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            temperature=self.settings.genie_temperature,
            max_tokens=self.settings.genie_max_output_tokens,
            stream=True,
            stream_options={"include_usage": True},
            **extra,
        )
        text, calls, usage, model = [], {}, None, provider.model
        async for chunk in stream:
            model = chunk.model or model
            usage = chunk.usage or usage
            for choice in chunk.choices:
                delta = choice.delta
                if delta.content:
                    text.append(delta.content)
                    yield TextDelta(delta.content)
                for part in delta.tool_calls or []:
                    call = calls.setdefault(part.index, {"id": "", "name": "", "arguments": ""})
                    call["id"] = part.id or call["id"]
                    if part.function:
                        call["name"] += part.function.name or ""
                        call["arguments"] += part.function.arguments or ""
        tokens_in = usage.prompt_tokens if usage else 0
        tokens_out = usage.completion_tokens if usage else 0
        yield Completion(
            text="".join(text),
            tool_calls=[
                ToolCall(c["id"] or f"call_{i}", c["name"], c["arguments"] or "{}")
                for i, c in sorted(calls.items())
            ],
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            model=model,
            provider=provider.label,
            cost_usd=provider.cost(tokens_in, tokens_out),
        )


def parse_arguments(text: str) -> dict[str, Any] | None:
    """The model's tool arguments, or None if they are not a JSON object."""
    try:
        value = json.loads(text or "{}")
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None
