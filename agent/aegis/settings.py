"""Server settings from environment / .env (see .env.example). Secrets never have real defaults."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

AGENT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = Path(__file__).resolve().parent / "config"


class ServerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=AGENT_DIR / ".env", extra="ignore")

    database_url: str = f"sqlite:///{AGENT_DIR / 'data' / 'aegis.db'}"
    worker_token: str = ""
    parent_jwt_secret: str = ""
    admin_token: str = ""
    evidence_key: str = ""            # Fernet-style key material; required before break-glass release
    # Local development only: a pre-paired device + family so mocks work without pairing.
    dev_device_key: str = ""
    dev_family_id: str = "00000000-0000-4000-8000-000000000001"
    dev_device_id: str = "00000000-0000-4000-8000-0000000000d1"

    allow_third_party_fallback: bool = False   # ADR-21: true only in the demo .env
    openrouter_api_key: str = ""
    openrouter_daily_cap: int = 45             # stay under the 50/day free limit

    ledger_pending_window_s: int = 1800        # ADR-17; 0 in the demo .env
    rate_per_min: int = 20                     # ADR-23: enforced only while the AI server is busy
    rate_burst_per_min: int = 120              # ceiling per device even when the AI server is idle
    busy_jobs: int = 4                         # jobs waiting on / running at the AI server that count as "busy"
    concurrent_wait_s: float = 20.0            # a device's extra checks wait this long for a free slot, then 429
    queue_max_depth: int = 40                  # max classify requests waiting across all devices before fast 429
    rate_per_day: int = 500                    # soft cap: enforced only when the AI server is busy
    rate_concurrent: int = 2
    pair_per_min_per_ip: int = 10              # ADR-04: pair/start and pair/confirm, no auth on start
    ask_per_min: int = 10                      # "Ask AEGIS", per device (same pattern as ADR-31)
    ask_per_day: int = 50
    rate_exempt_devices: str = ""              # comma-separated device ids (eval device)
    global_classify_per_day: int = 1500        # all devices together; caps Render egress at ~3.5 GB/month (docs/measurements.md)
    # Beta downloads + update check (GET /v1/version): raise AEGIS_LATEST after publishing a new release
    aegis_latest: str = "0.3.3"
    aegis_download_page: str = "https://github.com/Hany-hazem/AEGIS-Browse/releases/latest"
    aegis_download_windows: str = "https://github.com/Hany-hazem/AEGIS-Browse/releases/latest/download/AEGIS-beta-windows-x64-setup.exe"
    aegis_download_linux: str = "https://github.com/Hany-hazem/AEGIS-Browse/releases/latest/download/AEGIS-beta-linux-amd64.deb"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"  # comma-separated CORS origins for the static dashboard
    # Password reset email (Resend HTTP API preferred on Render, SMTP optional)
    dashboard_url: str = "http://localhost:5173"
    resend_api_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "AEGIS-Browse <noreply@aegis-browse.example>"


@lru_cache
def get_settings() -> ServerSettings:
    return ServerSettings()
