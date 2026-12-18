from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

PBKDF2_ITERATIONS = 200_000
SESSION_TTL_HOURS = 24 * 7


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iters_s, salt, digest_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iters_s))
        return hmac.compare_digest(dk.hex(), digest_hex)
    except Exception:
        return False


def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def generate_token(nbytes: int = 24) -> str:
    return secrets.token_urlsafe(nbytes)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def normalize_phone(phone: str) -> str:
    digits = re.sub(r"[^0-9]", "", phone or "")
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits


def check_rate_limit(conn, rate_key: str, max_hits: int, window_sec: int) -> Tuple[bool, int]:
    """SQLite-backed fixed-window rate limiter for public submissions & auth."""
    now_ts = int(time.time())
    row = conn.execute("SELECT window_start, hit_count FROM rate_limits WHERE rate_key = ?", (rate_key,)).fetchone()
    if row is None or (now_ts - int(row["window_start"])) >= window_sec:
        conn.execute(
            "INSERT OR REPLACE INTO rate_limits (rate_key, window_start, hit_count) VALUES (?, ?, 1)",
            (rate_key, now_ts),
        )
        return True, max_hits - 1
    current_hits = int(row["hit_count"])
    if current_hits >= max_hits:
        return False, 0
    conn.execute("UPDATE rate_limits SET hit_count = hit_count + 1 WHERE rate_key = ?", (rate_key,))
    return True, max_hits - (current_hits + 1)


def verify_stripe_signature(payload_bytes: bytes, sig_header: str, webhook_secret: str, tolerance_sec: int = 300) -> bool:
    """Verify Stripe-Signature header (t=<ts>,v1=<hmac_sha256>) safely."""
    if not sig_header or not webhook_secret:
        return False
    parts = {}
    v1_sigs = []
    for item in sig_header.split(","):
        if "=" not in item:
            continue
        k, v = item.strip().split("=", 1)
        if k == "v1":
            v1_sigs.append(v)
        else:
            parts[k] = v
    if "t" not in parts or not v1_sigs:
        return False
    try:
        ts = int(parts["t"])
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > tolerance_sec:
        return False
    signed_payload = f"{ts}.".encode("utf-8") + payload_bytes
    expected = hmac.new(webhook_secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, sig) for sig in v1_sigs)


def session_expiry_iso() -> str:
    return (utc_now() + timedelta(hours=SESSION_TTL_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
