from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Dict

BASE_DIR = Path(__file__).resolve().parent.parent


def load_dotenv(env_path: Path | None = None) -> None:
    path = env_path or (BASE_DIR / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


load_dotenv()


class Settings:
    APP_ENV: str = os.environ.get("APP_ENV", "development")
    _IS_CLOUD: bool = bool(os.environ.get("PORT") or os.environ.get("RENDER") or os.environ.get("RAILWAY_ENVIRONMENT"))
    APP_HOST: str = os.environ.get("APP_HOST") or ("0.0.0.0" if _IS_CLOUD else "127.0.0.1")
    APP_PORT: int = int(os.environ.get("PORT") or os.environ.get("APP_PORT") or "8090")
    APP_BASE_URL: str = os.environ.get("APP_BASE_URL", "http://127.0.0.1:8090").rstrip("/")
    EMBED_ALLOWED_ORIGINS: str = os.environ.get(
        "EMBED_ALLOWED_ORIGINS",
        "https://shalomreserve.com https://www.shalomreserve.com https://danielclermond.com https://www.danielclermond.com",
    ).strip()
    DEFAULT_TIMEZONE: str = os.environ.get("BUSINESS_TIMEZONE", "America/New_York")
    SESSION_SECRET: str = os.environ.get("SESSION_SECRET") or secrets.token_hex(32)
    DATA_DIR: Path = Path(os.environ["DATA_DIR"]).resolve() if os.environ.get("DATA_DIR") else (BASE_DIR / "data").resolve()
    SQLITE_DB_PATH: Path = (
        Path(os.environ["SQLITE_DB_PATH"]).resolve()
        if os.environ.get("SQLITE_DB_PATH")
        else (DATA_DIR / "shalom_reserve.db").resolve()
    )
    UPLOADS_DIR: Path = (DATA_DIR / "uploads").resolve()
    STATIC_DIR: Path = (BASE_DIR / "static").resolve()
    MIGRATIONS_DIR: Path = (BASE_DIR / "migrations").resolve()

    # Rate limits for public booking submissions (requests per window)
    PUBLIC_RATE_LIMIT_MAX: int = int(os.environ.get("PUBLIC_RATE_LIMIT_MAX", "20"))
    PUBLIC_RATE_LIMIT_WINDOW_SEC: int = int(os.environ.get("PUBLIC_RATE_LIMIT_WINDOW_SEC", "600"))

    @classmethod
    def integration_status(cls) -> Dict[str, Dict[str, object]]:
        """Return safe connection metadata ONLY. Never exposes secret keys."""
        gcal_sa = bool(os.environ.get("GOOGLE_CALENDAR_ID") and os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON_PATH"))
        gcal_oauth = bool(
            os.environ.get("GOOGLE_CALENDAR_ID")
            and os.environ.get("GOOGLE_CLIENT_ID")
            and os.environ.get("GOOGLE_CLIENT_SECRET")
            and os.environ.get("GOOGLE_REFRESH_TOKEN")
        )
        gcal_connected = gcal_sa or gcal_oauth

        email_connected = bool(
            os.environ.get("SMTP_HOST")
            and os.environ.get("SMTP_USERNAME")
            and os.environ.get("SMTP_PASSWORD")
            and os.environ.get("SMTP_FROM_EMAIL")
        )
        sms_connected = bool(
            os.environ.get("TWILIO_ACCOUNT_SID")
            and os.environ.get("TWILIO_AUTH_TOKEN")
            and os.environ.get("TWILIO_FROM_NUMBER")
        )
        stripe_connected = bool(os.environ.get("STRIPE_SECRET_KEY"))
        stripe_webhook_configured = bool(os.environ.get("STRIPE_WEBHOOK_SECRET"))
        maps_connected = bool(
            os.environ.get("GOOGLE_MAPS_SERVER_API_KEY") or os.environ.get("GOOGLE_MAPS_BROWSER_API_KEY")
        )

        return {
            "google_calendar": {
                "connected": gcal_connected,
                "label": "Google Calendar Sync",
                "status_label": "Connected" if gcal_connected else "Not Connected (Manual / .ics Fallback)",
                "missing_env": [] if gcal_connected else [
                    "GOOGLE_CALENDAR_ID",
                    "GOOGLE_SERVICE_ACCOUNT_JSON_PATH (or GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN)",
                ],
                "fallback": "Confirmed bookings stay synced in the built-in Unified Calendar with downloadable .ics files.",
            },
            "email": {
                "connected": email_connected,
                "label": "Email Notifications (SMTP)",
                "status_label": "Connected" if email_connected else "Not Connected (Manual Template Mode)",
                "missing_env": [] if email_connected else ["SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM_EMAIL"],
                "fallback": "Messages are logged as provider_disconnected with one-click copyable quote/confirmation text.",
            },
            "sms": {
                "connected": sms_connected,
                "label": "SMS Alerts & Owner Quick-Links (Twilio)",
                "status_label": "Connected" if sms_connected else "Not Connected (Manual SMS Mode)",
                "missing_env": [] if sms_connected else ["TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM_NUMBER"],
                "fallback": "Expiring owner accept/decline links are generated in-app for manual sharing; SMS is never marked sent.",
            },
            "stripe": {
                "connected": stripe_connected,
                "webhook_configured": stripe_webhook_configured,
                "label": "Stripe Hosted Checkout & Webhooks",
                "status_label": "Connected" if (stripe_connected and stripe_webhook_configured) else (
                    "Partial (Missing Webhook Secret)" if stripe_connected else "Not Connected (Manual Payment Mode)"
                ),
                "missing_env": (
                    []
                    if (stripe_connected and stripe_webhook_configured)
                    else ["STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"]
                ),
                "fallback": "Use Manual Payment Recording (cash, Zelle, check, card terminal) and downloadable invoices.",
            },
            "maps": {
                "connected": maps_connected,
                "label": "Google Maps Distance & Autocomplete",
                "status_label": "Connected" if maps_connected else "Not Connected (Deep-Link Nav Fallback)",
                "missing_env": [] if maps_connected else ["GOOGLE_MAPS_SERVER_API_KEY", "GOOGLE_MAPS_BROWSER_API_KEY"],
                "fallback": "Manual address entry, editable duration/distance, and direct Google/Apple Maps driver navigation links.",
            },
        }
