"""Process configuration (env-driven). One source of truth for budgets, the seam, vendors.

All latency numbers default to the constitution (CLAUDE.md golden rules) so a bare container
already enforces the budget; env only tunes per-environment.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LatencyBudget(BaseSettings):
    """The latency budget — the product. Per-stage targets + e2e p95 ceiling + trip points."""

    model_config = SettingsConfigDict(env_prefix="MW_BUDGET_", extra="ignore")

    stt_ms: int = 210
    llm_ms: int = 330
    tts_ms: int = 200
    e2e_p95_ms: int = 740
    warn_ms: int = 800
    human_route_ms: int = 1200

    @property
    def target_ms(self) -> int:
        """Sum of stage targets — the design e2e for one turn (<= e2e_p95_ms by construction)."""
        return self.stt_ms + self.llm_ms + self.tts_ms


class Settings(BaseSettings):
    """Top-level service settings."""

    model_config = SettingsConfigDict(env_prefix="MW_", env_file=".env", extra="ignore")

    env: str = "local"
    log_level: str = "INFO"
    http_host: str = "0.0.0.0"
    http_port: int = 8080

    # SE-1 seam (gRPC). Defaults to the local echo stub for dev.
    se1_target: str = "localhost:50551"
    se1_tls: bool = False

    # SE-2 webhook verification.
    webhook_tolerance_s: int = 300

    # SE-3 federation.
    sts_role_arn: str = ""
    sts_session_duration_s: int = 900

    # Speech vendors (VP-1 / VP-3) — pluggable; "mock" needs no SDK/keys.
    stt_vendor: str = "mock"
    tts_vendor: str = "mock"

    # Recording (DM-4).
    recording_bucket: str = ""
    recording_enabled: bool = False

    budget: LatencyBudget = Field(default_factory=LatencyBudget)


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
