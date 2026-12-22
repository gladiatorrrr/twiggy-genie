"""All configuration comes from environment variables (or the .env file in the repo root)."""

from pathlib import Path

from pydantic import Field, field_validator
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
    enforce_open_hours: bool = False
    allow_cross_city_orders: bool = False
    simulator_speed: float = Field(default=1, gt=0, allow_inf_nan=False)
    eta_road_factor: float = Field(default=1.3, gt=0, allow_inf_nan=False)
    eta_speed_kmh: float = Field(default=25, gt=0, allow_inf_nan=False)
    high_value_limit: int = Field(default=2000, gt=0)  # rupees; more needs a second yes
    confirmation_minutes: int = Field(default=10, gt=0)
    max_quantity_per_dish: int = Field(default=20, gt=0)
    cors_origins: str = ""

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
