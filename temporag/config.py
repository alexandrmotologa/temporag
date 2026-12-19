"""Runtime configuration and guardrails for temporag."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

EMBEDDING_DIM = 384
EMBEDDING_MODEL_ID = "temporag-det-384-v1"
MAX_QUERY_CHARS = 600
MAX_POLICY_BYTES = 4 * 1024 * 1024
MAX_POLICY_CHARS = 20_000
DEFAULT_ALPHA = 0.80
DEFAULT_HALF_LIFE_DAYS = 365
DEFAULT_DEMO_WORKSPACE = "demo-archive"

RATE_LIMIT_BURST_MAX = 8
RATE_LIMIT_BURST_WINDOW_SEC = 120
RATE_LIMIT_DAILY_IP_MAX = 35
RATE_LIMIT_DAILY_GLOBAL_MAX = 150


@dataclass(frozen=True)
class Settings:
    env: str
    storage_mode: str
    sqlite_path: Path
    supabase_url: str
    supabase_anon_key: str
    gemini_api_key: str
    gemini_model: str
    webhook_url: str
    webhook_hmac_secret: str
    ip_salt: str
    allowed_origins: tuple[str, ...]

    @property
    def use_supabase(self) -> bool:
        return (
            self.storage_mode == "supabase"
            and bool(self.supabase_url)
            and bool(self.supabase_anon_key)
        )


def load_settings() -> Settings:
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    supabase_anon_key = os.getenv("SUPABASE_ANON_KEY", "").strip()
    requested_mode = os.getenv("TEMPORAG_STORAGE_MODE", "").strip().lower()
    if not requested_mode:
        requested_mode = "supabase" if (supabase_url and supabase_anon_key) else "sqlite"

    raw_origins = os.getenv(
        "TEMPORAG_ALLOWED_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    )
    allowed = tuple(o.strip() for o in raw_origins.split(",") if o.strip())

    raw_sqlite = os.getenv("TEMPORAG_SQLITE_PATH", ".temporag/temporag.db").strip()
    return Settings(
        env=os.getenv("TEMPORAG_ENV", "development").strip().lower(),
        storage_mode=requested_mode,
        sqlite_path=Path(raw_sqlite),
        supabase_url=supabase_url,
        supabase_anon_key=supabase_anon_key,
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        webhook_url=os.getenv("TEMPORAG_WEBHOOK_URL", "").strip(),
        webhook_hmac_secret=os.getenv("TEMPORAG_WEBHOOK_HMAC_SECRET", "").strip(),
        ip_salt=os.getenv("TEMPORAG_IP_SALT", "temporag-local-salt").strip(),
        allowed_origins=allowed,
    )


def default_today() -> date:
    return date.today()
