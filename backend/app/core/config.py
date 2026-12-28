"""
Markedline — configuration, read from the environment (or .env).

Keep .env.example in step with this file.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings

_DEFAULT_JWT_SECRET = "CHANGE-ME-TO-A-SECURE-RANDOM-STRING"
_DEFAULT_DATA_KEY = "CHANGE-ME-TOO-WITH-ANOTHER-RANDOM-STRING"


class Settings(BaseSettings):
    """Application-wide configuration."""

    # ── Deployment ─────────────────────────────────────────────────────
    environment: str = "development"  # development | production
    auth_enabled: bool = True
    # Comma-separated browser origins allowed to call the API cross-origin.
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    # ── Product ────────────────────────────────────────────────────────
    product_name: str = "Markedline"  # on exported reports
    licence_key: str = ""  # empty: the Community plan, see app.core.licence

    # Rows of one chain are written one after the other. More chains are faster, but the
    # newest row of each could be deleted without a trace. Raise it only for huge systems.
    activity_chains: int = 1

    # ── Accounts ───────────────────────────────────────────────────────
    admin_username: str = "admin"
    admin_password: str = "crimescope"
    allow_signup: bool = False  # anyone may create an account when true
    jwt_secret: str = _DEFAULT_JWT_SECRET
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_expire_minutes: int = 15
    # Encrypts the secrets of authenticator apps. Losing it means setting those up again.
    data_key: str = _DEFAULT_DATA_KEY
    two_step_required: bool = True  # everybody signs in with two factors
    session_hours: int = 24
    session_idle_minutes: int = 60
    # Sign-up only for these e-mail domains, comma-separated. Empty: any.
    signup_domains: str = ""
    # "none" is needed only when the frontend lives on another site (HTTPS only).
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # ── E-mail: codes to prove an address or reset a password ──────────
    smtp_host: str = ""  # empty: no sign-up and no reset by e-mail, administrators hand out codes
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_security: Literal["starttls", "tls", "none"] = "starttls"
    mail_from: str = ""

    # ── Limits per person ──────────────────────────────────────────────
    rate_limit_per_minute: int = 120
    ai_rate_limit_per_minute: int = 20
    max_active_cases: int = 3
    max_cases_per_day: int = 50
    max_files_per_case: int = 20
    max_download_mb: int = 200  # largest single evidence file

    # ── Live progress ──────────────────────────────────────────────────
    max_ws_connections: int = 500  # per API process
    max_ws_per_user: int = 10

    # ── Stores ─────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "crimescope"
    minio_endpoint: str = "minio:9000"  # inside the container network
    minio_endpoint_public: str = "localhost:9000"  # what the browser can reach
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "crimescope-evidence"
    minio_region: str = "us-east-1"
    minio_secure: bool = False
    minio_public_secure: bool | None = None  # defaults to minio_secure
    database_url: str = "postgresql+asyncpg://crimescope:crimescope@localhost:5432/crimescope"
    db_pool_size: int = 8
    db_max_overflow: int = 4

    # ── AI models (OpenRouter-compatible API) ──────────────────────────
    openrouter_api_key: str = ""
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_fast_model: str = "anthropic/claude-haiku-5.5"
    llm_reasoning_model: str = "anthropic/claude-sonnet-5.6"
    llm_vision_model: str = "anthropic/claude-haiku-5.5"
    llm_concurrency: int = 6  # simultaneous model calls per case
    # Most evidence sent in one call. Lower it for a local model, which refuses more
    # than its window holds. Anything left out is named in the case's warnings.
    llm_max_input_chars: int = 120_000
    llm_temperature: float | None = None  # unset: the model's own default
    llm_reasoning_effort: str = ""  # "none" stops a local model from thinking for minutes

    # ── Analysis ───────────────────────────────────────────────────────
    consensus_agent_count: int = 3
    consensus_threshold: float = 0.5
    max_personas: int = 5
    max_evidence_chars: int = 600_000  # per case; anything beyond is reported
    whisper_model: str = "small"  # or "base": twice as fast, more mistakes
    max_video_duration_seconds: int = 1800
    scenario_enabled: bool = True

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    @property
    def is_production(self) -> bool:
        return self.environment.strip().lower() in {"production", "prod"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    def is_jwt_secret_weak(self) -> bool:
        """True for the shipped default or anything shorter than 32 characters."""
        return self.jwt_secret.startswith("CHANGE-ME") or len(self.jwt_secret) < 32


def validate_startup_security(settings: Settings) -> list[str]:
    """Refuse to start in production with unsafe settings.

    Returns the problems so development can log them as warnings.
    """
    problems = []
    if settings.is_jwt_secret_weak():
        problems.append(
            "JWT_SECRET is unset, default or shorter than 32 characters "
            '(python -c "import secrets; print(secrets.token_hex(32))")'
        )
    if settings.data_key.startswith("CHANGE-ME") or len(settings.data_key) < 32:
        problems.append("DATA_KEY is unset, default or shorter than 32 characters")
    elif settings.data_key == settings.jwt_secret:
        problems.append("DATA_KEY and JWT_SECRET are the same")
    if not settings.auth_enabled:
        problems.append("AUTH_ENABLED is false")
    if not settings.two_step_required:
        problems.append("TWO_STEP_REQUIRED is false")
    if settings.admin_password == "crimescope" or len(settings.admin_password) < 12:
        problems.append("ADMIN_PASSWORD is the default or shorter than 12 characters")
    if settings.smtp_host and settings.smtp_security == "none":
        problems.append("SMTP_SECURITY is none, so codes travel in readable form")
    if settings.smtp_host and not settings.mail_from:
        problems.append("MAIL_FROM is missing")
    if settings.minio_secret_key == "minioadmin":
        problems.append("MINIO_SECRET_KEY is the default")
    if settings.neo4j_password == "crimescope":
        problems.append("NEO4J_PASSWORD is the default")
    if "://crimescope:crimescope@" in settings.database_url or ":crimescope-app@" in settings.database_url:
        problems.append("The Postgres password (APP_DB_PASSWORD or DATABASE_URL) is the default")
    if "://:crimescope@" in settings.redis_url:
        problems.append("REDIS_PASSWORD is the default")
    if "*" in settings.cors_origins:
        problems.append("CORS_ORIGINS allows every site")
    if problems and settings.is_production:
        raise RuntimeError("Refusing to start in production. " + "; ".join(problems))
    return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
