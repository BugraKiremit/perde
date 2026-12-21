"""Ortam değişkenlerinden okunan uygulama ayarları (12-factor)."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from datetime import date


def _flag(name: str, default: str) -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    version: str = field(default_factory=lambda: os.getenv("APP_VERSION", "0.1.0"))
    commit: str = field(
        default_factory=lambda: os.getenv("RENDER_GIT_COMMIT", os.getenv("GIT_COMMIT", "local"))
    )
    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./perde.db")
    )
    secret_key: str = field(
        default_factory=lambda: os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)
    )
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    seed_demo: bool = field(default_factory=lambda: _flag("SEED_DEMO", "true"))
    demo_password: str = field(default_factory=lambda: os.getenv("DEMO_PASSWORD", "perde-demo"))
    festival_name: str = "Perde Kısa Film Festivali"
    festival_year: int = field(default_factory=lambda: int(os.getenv("FESTIVAL_YEAR", "2027")))
    deadline: date = field(
        default_factory=lambda: date.fromisoformat(os.getenv("FESTIVAL_DEADLINE", "2027-03-01"))
    )
    jurors_per_film: int = field(default_factory=lambda: int(os.getenv("JURORS_PER_FILM", "3")))

    @property
    def is_production(self) -> bool:
        return self.env == "production"
