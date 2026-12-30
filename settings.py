"""Typed runtime settings for the legacy application and its replacement."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and an optional `.env` file.

    Provider credentials are optional by default so local development and the offline
    test suite work without secrets. Enabling a provider without its credential fails
    fast with an actionable configuration error.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        hide_input_in_errors=True,
    )

    app_environment: Literal["development", "test", "production"] = Field(
        default="development",
        validation_alias=AliasChoices("FINANCIAL_AI_APP_ENVIRONMENT", "APP_ENVIRONMENT"),
    )
    host: str = Field(default="127.0.0.1", validation_alias="FINANCIAL_AI_HOST")
    port: int = Field(default=8501, ge=1, le=65535, validation_alias="PORT")
    debug: bool = Field(default=False, validation_alias="FINANCIAL_AI_DEBUG")
    enable_live_research: bool = False
    synthetic_evidence_origin: str = "http://localhost:8000"

    @field_validator("synthetic_evidence_origin")
    @classmethod
    def valid_synthetic_origin(cls, value: str) -> str:
        from financial_ai.providers.synthetic import SyntheticCollector

        return SyntheticCollector(value).base_url

    sec_user_agent: str = ""
    research_news_feeds: list[str] = Field(default_factory=list)
    telemetry_export_enabled: bool = False
    telemetry_retention_days: int = Field(default=7, ge=1, le=90)
    allowed_browser_origins: list[str] = Field(
        default=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
            "http://localhost:8501",
            "http://127.0.0.1:8501",
        ],
        validation_alias="ALLOWED_BROWSER_ORIGINS",
    )
    allowed_hosts: list[str] = Field(
        default=["localhost", "127.0.0.1", "testserver"], validation_alias="ALLOWED_HOSTS"
    )

    document_allowed_hosts: list[str] = Field(
        default=["www.sec.gov", "data.sec.gov", "api.gdeltproject.org"],
        validation_alias="DOCUMENT_ALLOWED_HOSTS",
    )
    article_allowed_hosts: list[str] = Field(
        default=[
            "finance.yahoo.com",
            "www.fool.com",
            "www.benzinga.com",
            "www.sec.gov",
            "abc.xyz",
            "investor.nvidia.com",
            "nvidianews.nvidia.com",
        ],
        validation_alias="ARTICLE_ALLOWED_HOSTS",
    )

    @field_validator("article_allowed_hosts")
    @classmethod
    def valid_article_hosts(cls, values: list[str]) -> list[str]:
        import re

        if not values or any(not re.fullmatch(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", h) for h in values):
            raise ValueError("ARTICLE_ALLOWED_HOSTS requires explicit lowercase hostnames")
        return list(dict.fromkeys(values))

    persist_dir: Path = Field(
        default=Path("data/runtime"),
        validation_alias=AliasChoices("FINANCIAL_AI_PERSIST_DIR", "PERSIST_DIR"),
    )
    deployment_profile: Literal["local", "scaled"] = "local"
    database_url: SecretStr | None = Field(default=None, repr=False)
    redis_url: SecretStr | None = Field(default=None, repr=False)
    redis_stream: str = Field(default="financial-ai:jobs", pattern=r"^[a-zA-Z0-9:_-]{1,80}$")
    worker_handler_factory: str | None = None
    worker_reclaim_seconds: int = Field(default=60, ge=30, le=3600)

    database_path: Path = Field(
        default=Path("data/runtime/financial_ai.db"),
        validation_alias="FINANCIAL_AI_DATABASE_PATH",
    )
    cache_ttl_seconds: int = Field(
        default=900, ge=0, le=86_400, validation_alias="CACHE_TTL_SECONDS"
    )
    request_timeout_seconds: float = Field(
        default=15.0, gt=0, le=120, validation_alias="REQUEST_TIMEOUT_SECONDS"
    )
    provider_rate_limit_per_minute: int = Field(
        default=30, ge=1, le=10_000, validation_alias="PROVIDER_RATE_LIMIT_PER_MINUTE"
    )

    api_requests_per_minute: int = Field(default=120, ge=1, le=10000)
    api_concurrency: int = Field(default=16, ge=1, le=100)
    max_pending_jobs: int = Field(default=20, ge=1, le=1000)
    max_running_jobs: int = Field(default=2, ge=1, le=20)
    run_call_budget: int = Field(default=60, ge=1, le=1000)
    run_article_budget: int = Field(default=20, ge=0, le=200)
    qa_max_prompt_bytes: int = Field(default=12288, ge=1024, le=65536)
    run_model_budget: int = Field(default=8, ge=0, le=100)
    provider_concurrency: int = Field(default=2, ge=1, le=20)
    max_retry_delay_seconds: float = Field(default=10, ge=0, le=60)

    enable_groq: bool = Field(default=False, validation_alias="ENABLE_GROQ")
    enable_fmp: bool = Field(default=False, validation_alias="ENABLE_FMP")
    enable_kronos: bool = Field(default=False, validation_alias="ENABLE_KRONOS")
    enable_local_llm: bool = Field(default=False, validation_alias="ENABLE_LOCAL_LLM")

    groq_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("GROQ_API_KEY", "FINANCIAL_AI_GROQ_API_KEY"),
        repr=False,
    )
    fmp_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("FMP_API_KEY", "FINANCIAL_AI_FMP_API_KEY"),
        repr=False,
    )
    groq_model: str = Field(default="openai/gpt-oss-120b", validation_alias="GROQ_MODEL")
    local_llm_model: str = Field(default="qwen3:8b", validation_alias="LOCAL_LLM_MODEL")
    local_llm_base_url: str = Field(
        default="http://127.0.0.1:11434",
        validation_alias="LOCAL_LLM_BASE_URL",
    )
    kronos_model: str = Field(default="NeoQuasar/Kronos-small", validation_alias="KRONOS_MODEL")
    kronos_cache_dir: Path = Field(
        default=Path("data/runtime/kronos"), validation_alias="KRONOS_CACHE_DIR"
    )
    kronos_source_dir: Path = Field(
        default=Path("data/runtime/kronos/source"), validation_alias="KRONOS_SOURCE_DIR"
    )
    kronos_device: Literal["cpu", "cuda", "mps"] = Field(
        default="cpu", validation_alias="KRONOS_DEVICE"
    )
    kronos_allow_downloads: bool = Field(default=False, validation_alias="KRONOS_ALLOW_DOWNLOADS")
    kronos_timeout_seconds: float = Field(
        default=120, gt=0, le=600, validation_alias="KRONOS_TIMEOUT_SECONDS"
    )
    kronos_max_retries: int = Field(default=1, ge=0, le=3, validation_alias="KRONOS_MAX_RETRIES")
    kronos_policy_path: Path | None = Field(default=None, validation_alias="KRONOS_POLICY_PATH")

    @field_validator("groq_model", "local_llm_model", "kronos_model")
    @classmethod
    def configured_model_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("configured model names must not be blank.")
        return value

    def storage_target(self) -> Path | str:
        if self.deployment_profile == "scaled":
            assert self.database_url is not None
            return self.database_url.get_secret_value()
        return self.database_path

    @model_validator(mode="after")
    def validate_enabled_providers(self) -> "Settings":
        if self.enable_live_research and (
            "@" not in self.sec_user_agent or len(self.sec_user_agent) < 10
        ):
            raise ValueError(
                "Live research requires SEC_USER_AGENT with your application name and contact email."
            )
        if self.deployment_profile == "scaled":
            if not self.database_url or not self.database_url.get_secret_value().startswith(
                ("postgresql://", "postgres://")
            ):
                raise ValueError("Scaled profile requires a PostgreSQL DATABASE_URL.")
            if not self.redis_url or not self.redis_url.get_secret_value().startswith(
                ("redis://", "rediss://")
            ):
                raise ValueError("Scaled profile requires REDIS_URL.")
        if self.enable_kronos and self.kronos_model != "NeoQuasar/Kronos-small":
            raise ValueError(
                "KRONOS_MODEL is not in the reviewed model manifest; use NeoQuasar/Kronos-small."
            )
        if self.enable_groq and self.groq_api_key is None:
            raise ValueError("ENABLE_GROQ=true requires GROQ_API_KEY.")
        if self.enable_fmp and self.fmp_api_key is None:
            raise ValueError("ENABLE_FMP=true requires FMP_API_KEY.")
        if self.enable_groq and self.enable_local_llm:
            raise ValueError("Enable only one chat provider: ENABLE_GROQ or ENABLE_LOCAL_LLM.")
        if not self.local_llm_base_url.startswith(("http://", "https://")):
            raise ValueError("LOCAL_LLM_BASE_URL must be an http(s) URL.")
        if self.debug:
            raise ValueError("FINANCIAL_AI_DEBUG must be false in all environments.")
        from urllib.parse import urlsplit

        for origin in self.allowed_browser_origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.username
                or "*" in origin
            ):
                raise ValueError("ALLOWED_BROWSER_ORIGINS requires exact http(s) origins.")
        if any("*" in host or "/" in host for host in self.allowed_hosts):
            raise ValueError("ALLOWED_HOSTS requires explicit hostnames, not wildcards.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached settings instance for application startup."""

    return Settings()
