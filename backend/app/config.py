"""All configuration comes from environment variables (or the .env file in the repo root)."""

from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    database_url: str
    direct_database_url: str | None = None  # for migrations, when database_url is a pooler
    # Connections kept open per process, plus extra ones opened under load. 0: no pool.
    db_pool_size: int = Field(default=5, ge=0)
    db_max_overflow: int = Field(default=10, ge=0)
    jwt_secret: str = Field(min_length=32)  # no default: the app must not start without one
    access_token_hours: int = Field(default=24, gt=0)
    eval_token_hours: int = Field(default=24 * 7, gt=0)
    auth_rate_limit_per_minute: int = Field(default=60, gt=0)
    eval_rate_limit_per_minute: int = Field(default=120, gt=0)
    guest_rate_limit_per_minute: int = Field(default=5, gt=0)  # "Try instantly" accounts, per IP
    enforce_open_hours: bool = False
    allow_cross_city_orders: bool = False
    # How fast orders move. Eval users (the graders) get simulator_speed; people using the web app
    # get simulator_speed_web, so a demo order is delivered in minutes. Saved on each order.
    simulator_speed: float = Field(default=1, gt=0, allow_inf_nan=False)
    simulator_speed_web: float = Field(default=10, gt=0, allow_inf_nan=False)
    eta_road_factor: float = Field(default=1.3, gt=0, allow_inf_nan=False)
    eta_speed_kmh: float = Field(default=25, gt=0, allow_inf_nan=False)
    high_value_limit: int = Field(default=2000, gt=0)  # rupees; more needs a second yes
    confirmation_minutes: int = Field(default=10, gt=0)
    max_quantity_per_dish: int = Field(default=20, gt=0)
    cors_origins: str = ""
    # GET /api/orders/{id}/events: each stream ends after this long, and the client reconnects.
    # Well under Vercel's 120 s function limit.
    order_events_seconds: float = Field(default=50, gt=0)
    order_events_poll_seconds: float = Field(default=2, gt=0)
    order_events_ping_seconds: float = Field(default=15, gt=0)

    # --- Genie: the LLM, through any OpenAI-compatible API ---
    genie_llm_base_url: str = "https://api.groq.com/openai/v1"
    genie_llm_model: str = "openai/gpt-oss-120b"
    genie_llm_api_key: SecretStr | None = None  # no key: Genie answers 503, the rest still works
    genie_price_in_per_m: float = Field(default=0.33, ge=0)  # US$ per 1M tokens, paid tier
    genie_price_out_per_m: float = Field(default=0.71, ge=0)
    # Used when the main model answers 429 (rate limited). All optional.
    genie_fallback_base_url: str | None = None  # default: the same as genie_llm_base_url
    genie_fallback_model: str | None = None
    genie_fallback_api_key: SecretStr | None = None  # default: the same as genie_llm_api_key
    genie_fallback_price_in_per_m: float = Field(default=0, ge=0)
    genie_fallback_price_out_per_m: float = Field(default=0, ge=0)
    # A second fallback, e.g. Gemini Flash. Base URL and key are required: the main key is never
    # sent to another provider.
    genie_fallback2_base_url: str | None = None
    genie_fallback2_model: str | None = None
    genie_fallback2_api_key: SecretStr | None = None
    genie_fallback2_price_in_per_m: float = Field(default=0, ge=0)
    genie_fallback2_price_out_per_m: float = Field(default=0, ge=0)
    genie_reasoning_effort: str | None = None  # e.g. low: fewer tokens. None: provider default
    genie_temperature: float = Field(default=0.2, ge=0, le=2)
    genie_max_output_tokens: int = Field(default=1024, gt=0)
    # MCP server Genie uses. None: this app's own /mcp, called in-process (same code, no network).
    genie_mcp_url: str | None = None
    # One turn: at most this many tool calls and model calls, and this long in total.
    genie_max_tool_calls: int = Field(default=8, gt=0)
    genie_max_llm_calls: int = Field(default=6, gt=0)
    genie_llm_timeout_seconds: float = Field(default=30, gt=0)
    genie_turn_seconds: float = Field(default=100, gt=0)  # Vercel stops a request at 120
    # If every provider is rate limited, wait if the first frees up within this many seconds.
    genie_max_wait_seconds: float = Field(default=30, ge=0)
    genie_history_turns: int = Field(default=6, ge=0)  # earlier turns sent to the model, as text
    genie_turns_per_minute: int = Field(default=6, gt=0)  # per user
    genie_turns_per_day: int = Field(default=100, gt=0)

    @field_validator("database_url", "direct_database_url")
    @classmethod
    def use_psycopg3(cls, url: str | None) -> str | None:
        """Neon and others hand out postgres:// URLs; SQLAlchemy needs the driver named."""
        if url is None:
            return None
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url.removeprefix(prefix)
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
