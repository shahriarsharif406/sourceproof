"""Settings from env. Model IDs are defaults only: confirm them in Google AI Studio."""
from typing import Optional

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_MODEL_LITE = "gemini-3.5-flash-lite"
DEMO_MODEL_KEY = "demo-seed"  # cache key used for recorded (seeded) judgements


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    GEMINI_API_KEY: Optional[str] = None
    GEMINI_THINKING_LEVEL: str = "low"  # "" disables
    GEMINI_MODEL: str = DEFAULT_MODEL
    GEMINI_MODEL_LITE: str = Field(
        DEFAULT_MODEL_LITE, validation_alias=AliasChoices("GEMINI_MODEL_LITE", "GEMINI_MODEL_ALT")
    )
    LLM_RPM: int = 8
    OPENALEX_API_KEY: Optional[str] = None
    CONTACT_EMAIL: Optional[str] = None
    S2_API_KEY: Optional[str] = None
    CACHE_PATH: str = "data/cache.sqlite"
    CACHE_SEED_PATH: str = "data/cache_seed.sqlite"
    HTTP_TIMEOUT_S: float = 8.0
    MAX_CITATIONS: int = 15
    ENABLE_FAULTS: bool = False
    DEMO_SEED: str = "auto"  # auto | 1 | 0

    # calibration thresholds (EVAL_PLAN 4.3 may retune; untuned values are the spec defaults)
    T_SUP: float = 0.70
    T_NOT: float = 0.60
    T_PART: float = 0.50

    @property
    def llm_configured(self) -> bool:
        return bool(self.GEMINI_API_KEY)

    @property
    def is_demo(self) -> bool:
        v = (self.DEMO_SEED or "auto").strip().lower()
        if v in ("1", "true", "yes", "on"):
            return True
        if v in ("0", "false", "no", "off"):
            return False
        return not self.llm_configured

    @property
    def data_mode(self) -> str:
        return "demo_seed" if self.is_demo else "live"

    @property
    def judge_model_key(self) -> str:
        return DEMO_MODEL_KEY if self.is_demo else self.GEMINI_MODEL


settings = Settings()
