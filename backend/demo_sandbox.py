from __future__ import annotations

from pathlib import Path
from typing import Dict

from backend.config import Settings
from backend.db import get_connection, run_migrations
from backend.security import hash_password, utc_now_iso

DEMO_ACCOUNTS = [
    {
        "role": "super_admin",
        "label": "Super Admin (Full Control)",
        "email": "demo-superadmin@shalomreserve.demo",
        "password": "DemoSuper!2026",
        "full_name": "Daniel Clermond (Demo Super Admin)",
        "phone": "(516) 673-3557",
    },
    {
        "role": "admin",
        "label": "Operations Admin (Dispatcher)",
        "email": "demo-admin@shalomreserve.demo",
        "password": "DemoAdmin!2026",
        "full_name": "Sarah Jenkins (Demo Admin)",
        "phone": "(516) 673-3557",
    },
    {
        "role": "driver",
        "label": "Chauffeur / Driver Portal",
        "email": "demo-driver@shalomreserve.demo",
        "password": "DemoDriver!2026",
        "full_name": "Devon Brooks (Demo Chauffeur)",
        "phone": "(555) 010-2411",
    },
    {
        "role": "rider",
        "label": "Rider / Passenger Portal",
        "email": "demo-rider@shalomreserve.demo",
        "password": "DemoRider!2026",
        "full_name": "Elena Vance (Demo Rider)",
        "phone": "(555) 201-4410",
    },
]


def get_demo_db_path() -> Path:
    return (Settings.DATA_DIR / "demo_sandbox.db").resolve()


def ensure_demo_sandbox(reset: bool = False) -> Path:
    """
    Maintain a completely isolated SQLite sandbox (`demo_sandbox.db`) for `/demo`!
    Never touches production `shalom_reserve.db`.
    """
    demo_path = get_demo_db_path()
    if reset:
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(demo_path) + suffix)
            if p.exists():
                p.unlink()

    if not demo_path.exists():
        # Temporarily seed demo_sandbox.db with rich sample bookings & demo-scoped emails
        old_env = Settings.APP_ENV
        try:
            Settings.APP_ENV = "development"
            run_migrations(demo_path)
            from backend.db import seed_demo_data
            seed_demo_data(demo_path)
        finally:
            Settings.APP_ENV = old_env

        conn = get_connection(demo_path)
        try:
            now_iso = utc_now_iso()
            conn.execute("BEGIN IMMEDIATE")
            # Re-map demo emails cleanly so sandbox logins are unmistakable and separate from production
            conn.execute(
                "UPDATE users SET email = ?, password_hash = ?, full_name = ? WHERE email = 'owner@shalomreserve.local'",
                (DEMO_ACCOUNTS[0]["email"], hash_password(DEMO_ACCOUNTS[0]["password"]), DEMO_ACCOUNTS[0]["full_name"]),
            )
            conn.execute(
                "UPDATE users SET email = ?, password_hash = ?, full_name = ? WHERE email = 'admin@shalomreserve.local'",
                (DEMO_ACCOUNTS[1]["email"], hash_password(DEMO_ACCOUNTS[1]["password"]), DEMO_ACCOUNTS[1]["full_name"]),
            )
            conn.execute(
                "UPDATE users SET email = ?, password_hash = ?, full_name = ? WHERE email = 'driver1@shalomreserve.local'",
                (DEMO_ACCOUNTS[2]["email"], hash_password(DEMO_ACCOUNTS[2]["password"]), DEMO_ACCOUNTS[2]["full_name"]),
            )
            conn.execute(
                "UPDATE users SET email = ?, password_hash = ?, full_name = ? WHERE email = 'elena.vance@example.com'",
                (DEMO_ACCOUNTS[3]["email"], hash_password(DEMO_ACCOUNTS[3]["password"]), DEMO_ACCOUNTS[3]["full_name"]),
            )
            # Align demo rider contact email with demo-rider@shalomreserve.demo so Rider Portal shows sample rides!
            conn.execute(
                "UPDATE contacts SET email = ?, email_norm = ? WHERE email_norm = 'elena.vance@example.com'",
                (DEMO_ACCOUNTS[3]["email"], DEMO_ACCOUNTS[3]["email"]),
            )
            conn.execute("UPDATE business_settings SET is_sample_content = 1, updated_at = ? WHERE id = 1", (now_iso,))
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()
    else:
        # Keep existing demo_sandbox.db synced with latest migrations (e.g. Daniel's real photos)
        run_migrations(demo_path)
    return demo_path


def public_demo_credentials() -> list:
    """Safe metadata for the public /demo sandbox launcher (never production credentials!)."""
    return [
        {
            "role": a["role"],
            "label": a["label"],
            "email": a["email"],
            "password": a["password"],
            "full_name": a["full_name"],
        }
        for a in DEMO_ACCOUNTS
    ]
