from __future__ import annotations

import base64
import http.cookies
import json
import mimetypes
import re
import secrets
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.concierge import answer_concierge, build_vcard
from backend.config import Settings
from backend.db import get_connection, run_migrations, seed_demo_data
from backend.demo_sandbox import ensure_demo_sandbox, public_demo_credentials
from backend.integrations import (
    build_google_calendar_web_link,
    estimate_route_maps,
    generate_ics_for_booking,
    send_email_notification,
    send_sms_notification,
)
from backend.scheduling import format_local_display, parse_iso_utc
from backend.security import (
    check_rate_limit,
    generate_token,
    hash_password,
    normalize_email,
    normalize_phone,
    session_expiry_iso,
    sha256_hex,
    utc_now,
    utc_now_iso,
    verify_password,
)
from backend.services import (
    ServiceError,
    build_dashboard_owner,
    build_reports,
    build_super_admin_overview,
    create_owner_quick_action_link,
    create_public_music_request,
    create_public_ride_request,
    execute_quick_action,
    export_report_csv,
    get_business_settings,
    list_contacts_with_duplicates,
    list_rider_bookings,
    log_audit,
    preview_quick_action,
    process_stripe_webhook,
    record_payment,
    render_invoice_html,
    save_quote,
    serialize_booking_for_customer_token,
    serialize_booking_for_driver,
    serialize_booking_for_owner,
    update_booking_owner,
)

SUPER_ADMIN_ROLES = {"super_admin", "owner"}
ADMIN_OR_ABOVE_ROLES = {"super_admin", "admin", "owner"}

ALLOWED_UPLOAD_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif",
    ".mp3", ".wav", ".ogg", ".m4a", ".mp4", ".webm",
}
MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB
SESSION_COOKIE_NAME = "sr_session"
DEMO_SESSION_COOKIE_NAME = "sr_demo_session"


class AppHandler(BaseHTTPRequestHandler):
    server_version = "ShalomReserveCRM/1.0"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if Settings.APP_ENV == "test":
            return
        try:
            super().log_message(format, *args)
        except OSError:
            pass

    # ---------- HTTP helpers ----------
    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str = "application/json; charset=utf-8",
        extra_headers: Optional[List[Tuple[str, str]]] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if Settings.EMBED_ALLOWED_ORIGINS:
            self.send_header("Content-Security-Policy", f"frame-ancestors 'self' {Settings.EMBED_ALLOWED_ORIGINS}")
        else:
            self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        if extra_headers:
            for k, v in extra_headers:
                self.send_header(k, v)
        self.end_headers()
        if getattr(self, "command", "GET") != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, data: Any, extra_headers: Optional[List[Tuple[str, str]]] = None) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, raw, "application/json; charset=utf-8", extra_headers)

    def _read_raw_body(self, max_bytes: int = 20 * 1024 * 1024) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length > max_bytes:
            raise ServiceError("Request payload too large.", 413)
        return self.rfile.read(length) if length > 0 else b""

    def _read_json(self) -> Dict[str, Any]:
        raw = self._read_raw_body()
        if not raw:
            return {}
        try:
            obj = json.loads(raw.decode("utf-8"))
            if not isinstance(obj, dict):
                raise ServiceError("JSON body must be an object.", 400)
            return obj
        except json.JSONDecodeError:
            raise ServiceError("Invalid JSON request body.", 400)

    def _is_https(self) -> bool:
        proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        return proto == "https" or Settings.APP_BASE_URL.startswith("https://")

    def _cookie_name(self) -> str:
        return DEMO_SESSION_COOKIE_NAME if getattr(self, "_is_demo_request", False) else SESSION_COOKIE_NAME

    def _session_cookie_header(self, value: str, max_age: int) -> str:
        secure = "; Secure" if self._is_https() else ""
        return f"{self._cookie_name()}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}"

    def _client_ip(self) -> str:
        fwd = self.headers.get("X-Forwarded-For")
        if fwd:
            return fwd.split(",")[0].strip()
        return self.client_address[0] if self.client_address else "unknown"

    def _get_session_user(self, conn) -> Optional[Dict[str, Any]]:
        cookie_hdr = self.headers.get("Cookie")
        if not cookie_hdr:
            return None
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(cookie_hdr)
        except Exception:
            return None
        morsel = jar.get(self._cookie_name())
        if not morsel or not morsel.value:
            return None
        tok_hash = sha256_hex(morsel.value)
        row = conn.execute(
            """SELECT s.id AS session_id, s.csrf_token, s.expires_at,
                      u.id, u.email, u.full_name, u.role, u.phone, u.is_active, u.driver_tracking_consent
               FROM sessions s JOIN users u ON u.id = s.user_id
               WHERE s.token_hash = ?""",
            (tok_hash,),
        ).fetchone()
        if not row or not row["is_active"]:
            return None
        if parse_iso_utc(row["expires_at"]) < utc_now():
            conn.execute("DELETE FROM sessions WHERE id = ?", (row["session_id"],))
            return None
        return dict(row)

    def _require_auth(
        self,
        conn,
        *,
        owner_only: bool = False,
        super_admin_only: bool = False,
        require_csrf: bool = False,
    ) -> Dict[str, Any]:
        user = self._get_session_user(conn)
        if not user:
            raise ServiceError("Authentication required.", 401)
        if require_csrf:
            hdr_csrf = self.headers.get("X-CSRF-Token", "")
            if not hdr_csrf or hdr_csrf != user["csrf_token"]:
                raise ServiceError("Invalid or missing CSRF token.", 403)
        if super_admin_only and user["role"] not in SUPER_ADMIN_ROLES:
            raise ServiceError("Super Admin authorization required.", 403)
        if owner_only and user["role"] not in ADMIN_OR_ABOVE_ROLES:
            raise ServiceError("Admin or Super Admin authorization required.", 403)
        return user

    # ---------- HTTP Verbs ----------
    def do_HEAD(self) -> None:
        self._dispatch("GET")

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    def _public_origin(self) -> str:
        host = (self.headers.get("Host") or "").strip()
        if host:
            scheme = "https" if self._is_https() else "http"
            return f"{scheme}://{host}"
        return Settings.APP_BASE_URL

    def _dispatch(self, method: str) -> None:
        # Canonical www -> apex redirects in production (shalomreserve.com & danielclermond.com)
        req_host = (self.headers.get("Host") or "").split(":")[0].strip().lower()
        if Settings.APP_ENV == "production" and not self.path.startswith("/api/health"):
            canonical_map = {
                "www.shalomreserve.com": "shalomreserve.com",
                "www.danielclermond.com": "danielclermond.com",
            }
            canon_host = canonical_map.get(req_host)
            if canon_host:
                target = f"https://{canon_host}{self.path}"
                self.send_response(301)
                self.send_header("Location", target)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = urllib.parse.parse_qs(parsed.query)
        q = {k: v[0] for k, v in qs.items() if v}

        try:
            if path.startswith("/api/"):
                self._handle_api(method, path, q)
            elif path.startswith("/uploads/") and method == "GET":
                self._serve_upload(path[len("/uploads/"):])
            elif method == "GET":
                self._serve_static_or_spa(path)
            else:
                self._send_json(405, {"error": "Method not allowed."})
        except ServiceError as err:
            body = {"error": err.message, **err.payload}
            self._send_json(err.status_code, body)
        except Exception as exc:
            self._send_json(500, {"error": f"Internal server error: {exc}"})

    def _serve_upload(self, filename: str) -> None:
        safe_name = Path(filename).name
        if not safe_name or safe_name != filename or ".." in safe_name:
            raise ServiceError("Invalid upload path.", 400)
        target = (Settings.UPLOADS_DIR / safe_name).resolve()
        if not str(target).startswith(str(Settings.UPLOADS_DIR)) or not target.exists():
            raise ServiceError("File not found.", 404)
        ctype, _ = mimetypes.guess_type(str(target))
        self._send_bytes(200, target.read_bytes(), ctype or "application/octet-stream")

    def _serve_static_or_spa(self, path: str) -> None:
        static_root = Settings.STATIC_DIR
        # Map legacy sample SVG paths to Daniel Clermond's real photography so cached tabs never show placeholder SVGs
        legacy_photo_map = {
            "/assets/portfolio/inst-keyboards.svg": "assets/daniel/daniel-keyboards.jpg",
            "/assets/portfolio/inst-bass.svg": "assets/daniel/daniel-bass-guitar.jpg",
            "/assets/portfolio/inst-lead-guitar.svg": "assets/daniel/daniel-lead-guitar.jpg",
            "/assets/portfolio/inst-drums.svg": "assets/daniel/daniel-drums.jpg",
            "/assets/portfolio/press-hero.svg": "assets/daniel/daniel-press-portrait.jpg",
        }
        mapped_rel = legacy_photo_map.get(path)
        if mapped_rel:
            mapped_file = (static_root / mapped_rel).resolve()
            if str(mapped_file).startswith(str(static_root)) and mapped_file.is_file():
                self._send_bytes(
                    200,
                    mapped_file.read_bytes(),
                    "image/jpeg",
                    [("Cache-Control", "no-cache, must-revalidate")],
                )
                return

        rel = path.lstrip("/")
        if rel:
            candidate = (static_root / rel).resolve()
            if str(candidate).startswith(str(static_root)) and candidate.is_file():
                ctype, _ = mimetypes.guess_type(str(candidate))
                ext = candidate.suffix.lower()
                if ext in (".html", ".js", ".css", ".json"):
                    cache_hdr = ("Cache-Control", "no-cache, must-revalidate")
                else:
                    cache_hdr = ("Cache-Control", "public, max-age=3600")
                self._send_bytes(200, candidate.read_bytes(), ctype or "application/octet-stream", [cache_hdr])
                return
        # SPA Fallback: serve index.html for /, /book-ride, /artist, /book-music, /booking/*, /quick-action/*, /crm*
        index_file = static_root / "index.html"
        if not index_file.exists():
            self._send_bytes(200, b"<h1>Shalom Reserve CRM</h1>", "text/html; charset=utf-8", [("Cache-Control", "no-cache, must-revalidate")])
            return
        self._send_bytes(200, index_file.read_bytes(), "text/html; charset=utf-8", [("Cache-Control", "no-cache, must-revalidate")])

    # ---------- API Router ----------
    def _handle_api(self, method: str, path: str, q: Dict[str, str]) -> None:
        self._is_demo_request = False
        # Dedicated Demo Sandbox Meta Endpoints (always isolated to demo_sandbox.db)
        if path == "/api/demo/info" and method == "GET":
            ensure_demo_sandbox()
            return self._send_json(
                200,
                {
                    "demo_mode": True,
                    "accounts": public_demo_credentials(),
                    "public_origin": self._public_origin(),
                },
            )
        if path == "/api/demo/reset" and method == "POST":
            ensure_demo_sandbox(reset=True)
            return self._send_json(200, {"reset": True, "message": "Demo sandbox database reset to fresh sample data."})

        # Route `/api/demo/...` against completely isolated `demo_sandbox.db` + `sr_demo_session` cookie
        if path.startswith("/api/demo/"):
            self._is_demo_request = True
            path = "/api/" + path[len("/api/demo/"):]
            conn = get_connection(ensure_demo_sandbox())
        else:
            conn = get_connection()
        try:
            # --- Health ---
            if path == "/api/health" and method == "GET":
                return self._send_json(200, {"status": "ok", "time_utc": utc_now_iso()})

            # --- Public Business Card vCard Download (.vcf) ---
            if path == "/api/public/vcard" and method == "GET":
                settings = get_business_settings(conn)
                vcf = build_vcard(settings, self._public_origin())
                return self._send_bytes(
                    200,
                    vcf.encode("utf-8"),
                    "text/vcard; charset=utf-8",
                    [("Content-Disposition", 'attachment; filename="Shalom-Reserve-Daniel-Clermond.vcf"')],
                )

            # --- Public AI Booking Concierge Assistant ---
            if path == "/api/public/ai-assistant" and method == "POST":
                allowed, _ = check_rate_limit(conn, f"ai_chat:{self._client_ip()}", 40, 300)
                if not allowed:
                    raise ServiceError("Concierge rate limit reached. Please wait a moment and try again.", 429)
                body = self._read_json()
                msg = str(body.get("message") or "").strip()
                if not msg:
                    raise ServiceError("Please enter a message for the booking concierge.")
                settings = get_business_settings(conn)
                templates = [dict(r) for r in conn.execute("SELECT name, booking_type, description FROM quote_templates WHERE is_active = 1").fetchall()]
                return self._send_json(200, answer_concierge(msg, settings, templates))

            # --- Public Bootstrap (Dual-Domain Host Detection: shalomreserve.com vs danielclermond.com) ---
            if path == "/api/public/bootstrap" and method == "GET":
                settings = get_business_settings(conn)
                portfolio = [
                    {**dict(r), "is_public": bool(r["is_public"]), "is_featured": bool(r["is_featured"]), "is_sample": bool(r["is_sample"])}
                    for r in conn.execute(
                        "SELECT * FROM portfolio_items WHERE is_public = 1 ORDER BY is_featured DESC, sort_order ASC, id ASC"
                    ).fetchall()
                ]
                integ = Settings.integration_status()
                req_host = (self.headers.get("Host") or "").split(":")[0].strip().lower()
                artist_dom = (settings.get("artist_domain") or "danielclermond.com").strip().lower()
                site_override = (q.get("site") or "").strip().lower()
                if site_override == "car":
                    active_site = "car"
                elif site_override == "music" or (artist_dom and (req_host == artist_dom or req_host == f"www.{artist_dom}")):
                    active_site = "music"
                else:
                    active_site = "car"
                return self._send_json(
                    200,
                    {
                        "is_production": Settings.APP_ENV == "production",
                        "active_site": active_site,
                        "request_host": req_host,
                        "public_origin": self._public_origin(),
                        "settings": settings,
                        "portfolio": portfolio,
                        "capabilities": {
                            "maps_connected": integ["maps"]["connected"],
                            "stripe_connected": integ["stripe"]["connected"],
                        },
                    },
                )

            # --- Public Rider Quick Lookup (Reference Code + Email -> Secure Portal URL) ---
            if path == "/api/public/rider-lookup" and method == "POST":
                allowed, _ = check_rate_limit(conn, f"rider_lookup:{self._client_ip()}", 20, 300)
                if not allowed:
                    raise ServiceError("Too many lookup attempts. Please wait a few minutes.", 429)
                body = self._read_json()
                ref = str(body.get("reference_code") or "").strip().upper()
                email_n = normalize_email(str(body.get("email") or ""))
                if not ref or not email_n:
                    raise ServiceError("Booking reference code and email are required.")
                row = conn.execute(
                    """SELECT b.customer_portal_token, b.reference_code, b.booking_type, b.status
                       FROM bookings b JOIN contacts c ON c.id = b.contact_id
                       WHERE UPPER(b.reference_code) = ? AND c.email_norm = ? LIMIT 1""",
                    (ref, email_n),
                ).fetchone()
                if not row:
                    raise ServiceError("No booking matched that reference code and email address.", 404)
                return self._send_json(
                    200,
                    {
                        "reference_code": row["reference_code"],
                        "booking_type": row["booking_type"],
                        "status": row["status"],
                        "portal_url": f"/booking/{row['customer_portal_token']}",
                    },
                )

            # --- Public Ride Submission ---
            if path == "/api/public/rides" and method == "POST":
                allowed, rem = check_rate_limit(
                    conn,
                    f"pub_ride:{self._client_ip()}",
                    Settings.PUBLIC_RATE_LIMIT_MAX,
                    Settings.PUBLIC_RATE_LIMIT_WINDOW_SEC,
                )
                if not allowed:
                    raise ServiceError("Too many booking submissions from this network. Please wait a few minutes and try again.", 429)
                res = create_public_ride_request(conn, self._read_json(), base_url=self._public_origin())
                return self._send_json(201 if not res["duplicate_prevented"] else 200, res)

            # --- Public Music Booking Submission ---
            if path == "/api/public/music" and method == "POST":
                allowed, rem = check_rate_limit(
                    conn,
                    f"pub_music:{self._client_ip()}",
                    Settings.PUBLIC_RATE_LIMIT_MAX,
                    Settings.PUBLIC_RATE_LIMIT_WINDOW_SEC,
                )
                if not allowed:
                    raise ServiceError("Too many booking submissions from this network. Please wait a few minutes and try again.", 429)
                res = create_public_music_request(conn, self._read_json(), base_url=self._public_origin())
                return self._send_json(201 if not res["duplicate_prevented"] else 200, res)

            # --- Customer Secure Portal ---
            m = re.match(r"^/api/public/booking/([A-Za-z0-9_-]+)$", path)
            if m and method == "GET":
                return self._send_json(200, serialize_booking_for_customer_token(conn, m.group(1)))

            m = re.match(r"^/api/public/booking/([A-Za-z0-9_-]+)/invoice$", path)
            if m and method == "GET":
                booking = serialize_booking_for_customer_token(conn, m.group(1))
                settings = get_business_settings(conn)
                html = render_invoice_html(booking, settings)
                return self._send_bytes(200, html.encode("utf-8"), "text/html; charset=utf-8")

            m = re.match(r"^/api/public/booking/([A-Za-z0-9_-]+)/pay$", path)
            if m and method == "POST":
                booking = serialize_booking_for_customer_token(conn, m.group(1))
                body = self._read_json()
                pay_type = body.get("payment_type") or ("deposit" if booking["deposit_cents"] > 0 and booking["amount_paid_cents"] == 0 else "balance")
                default_amt = booking["deposit_cents"] if pay_type == "deposit" and booking["deposit_cents"] > 0 else booking["balance_due_cents"]
                amt = int(body.get("amount_cents") or default_amt)
                res = record_payment(conn, int(booking["id"]), {"payment_type": pay_type, "amount_cents": amt}, None, provider="stripe")
                return self._send_json(200 if res["provider_connected"] else 503, res)

            # --- Owner Quick-Action Link (GET preview safe; POST requires explicit confirmation) ---
            m = re.match(r"^/api/quick-action/([A-Za-z0-9_-]+)$", path)
            if m and method == "GET":
                return self._send_json(200, preview_quick_action(conn, m.group(1)))
            if m and method == "POST":
                body = self._read_json()
                res = execute_quick_action(
                    conn,
                    m.group(1),
                    str(body.get("action") or ""),
                    bool(body.get("confirmed_by_human", False)),
                )
                return self._send_json(200, res)

            # --- Stripe Signed Webhook ---
            if path == "/api/webhooks/stripe" and method == "POST":
                raw = self._read_raw_body()
                sig = self.headers.get("Stripe-Signature", "")
                res = process_stripe_webhook(conn, raw, sig)
                return self._send_json(200, res)

            # --- Authentication ---
            if path == "/api/auth/login" and method == "POST":
                allowed, _ = check_rate_limit(conn, f"login:{self._client_ip()}", 25, 300)
                if not allowed:
                    raise ServiceError("Too many sign-in attempts. Please wait 5 minutes.", 429)
                body = self._read_json()
                email = normalize_email(str(body.get("email") or ""))
                pw = str(body.get("password") or "")
                user = conn.execute("SELECT * FROM users WHERE LOWER(email) = ? AND is_active = 1", (email,)).fetchone()
                if not user or not verify_password(pw, user["password_hash"]):
                    raise ServiceError("Invalid email or password.", 401)
                raw_session = generate_token(32)
                csrf = generate_token(24)
                conn.execute(
                    "INSERT INTO sessions (user_id, token_hash, csrf_token, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
                    (user["id"], sha256_hex(raw_session), csrf, session_expiry_iso(), utc_now_iso()),
                )
                cookie = self._session_cookie_header(raw_session, 7 * 86400)
                return self._send_json(
                    200,
                    {
                        "user": {
                            "id": user["id"],
                            "email": user["email"],
                            "full_name": user["full_name"],
                            "role": user["role"],
                            "phone": user["phone"],
                            "driver_tracking_consent": bool(user["driver_tracking_consent"]),
                        },
                        "csrf_token": csrf,
                    },
                    [("Set-Cookie", cookie)],
                )

            if path == "/api/auth/register-rider" and method == "POST":
                allowed, _ = check_rate_limit(conn, f"reg_rider:{self._client_ip()}", 15, 600)
                if not allowed:
                    raise ServiceError("Too many registration attempts. Please try again later.", 429)
                body = self._read_json()
                email = normalize_email(str(body.get("email") or ""))
                full_name = str(body.get("full_name") or "").strip()
                phone = str(body.get("phone") or "").strip()
                pw = str(body.get("password") or "")
                if not email or "@" not in email or len(full_name) < 2 or len(pw) < 8:
                    raise ServiceError("Valid email, full name, and password (8+ characters) are required.")
                if conn.execute("SELECT 1 FROM users WHERE LOWER(email) = ?", (email,)).fetchone():
                    raise ServiceError("An account with that email already exists. Please sign in instead.", 409)
                now_iso = utc_now_iso()
                cur = conn.execute(
                    "INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at) VALUES (?, ?, ?, 'rider', ?, 1, ?)",
                    (email, hash_password(pw), full_name, phone, now_iso),
                )
                uid = int(cur.lastrowid)
                raw_session = generate_token(32)
                csrf = generate_token(24)
                conn.execute(
                    "INSERT INTO sessions (user_id, token_hash, csrf_token, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
                    (uid, sha256_hex(raw_session), csrf, session_expiry_iso(), now_iso),
                )
                cookie = self._session_cookie_header(raw_session, 7 * 86400)
                return self._send_json(
                    201,
                    {
                        "user": {
                            "id": uid,
                            "email": email,
                            "full_name": full_name,
                            "role": "rider",
                            "phone": phone,
                            "driver_tracking_consent": False,
                        },
                        "csrf_token": csrf,
                    },
                    [("Set-Cookie", cookie)],
                )

            if path == "/api/rider/bookings" and method == "GET":
                user = self._require_auth(conn)
                if user["role"] == "driver":
                    raise ServiceError("Drivers use the Driver Portal for assigned rides.", 403)
                return self._send_json(200, list_rider_bookings(conn, user["email"]))

            if path == "/api/auth/logout" and method == "POST":
                user = self._get_session_user(conn)
                if user:
                    conn.execute("DELETE FROM sessions WHERE id = ?", (user["session_id"],))
                cookie = self._session_cookie_header("", 0)
                return self._send_json(200, {"logged_out": True}, [("Set-Cookie", cookie)])

            if path == "/api/auth/me" and method == "GET":
                user = self._get_session_user(conn)
                if not user:
                    return self._send_json(200, {"user": None, "csrf_token": None})
                return self._send_json(
                    200,
                    {
                        "user": {
                            "id": user["id"],
                            "email": user["email"],
                            "full_name": user["full_name"],
                            "role": user["role"],
                            "phone": user["phone"],
                            "driver_tracking_consent": bool(user["driver_tracking_consent"]),
                        },
                        "csrf_token": user["csrf_token"],
                    },
                )

            # ==================== CRM ENDPOINTS ====================

            # --- Super Admin Global Overview & Audit Logs (Super Admin ONLY) ---
            if path == "/api/crm/super-admin/overview" and method == "GET":
                self._require_auth(conn, super_admin_only=True)
                return self._send_json(200, build_super_admin_overview(conn))

            # --- Dashboard ---
            if path == "/api/crm/dashboard" and method == "GET":
                user = self._require_auth(conn)
                if user["role"] == "rider":
                    return self._send_json(200, {"role": "rider", **list_rider_bookings(conn, user["email"])})
                if user["role"] == "driver":
                    tz = get_business_settings(conn)["timezone"]
                    rows = conn.execute(
                        "SELECT id FROM bookings WHERE booking_type = 'ride' AND assigned_driver_id = ? ORDER BY primary_start_at ASC",
                        (user["id"],),
                    ).fetchall()
                    rides = [serialize_booking_for_driver(conn, int(r["id"]), int(user["id"]), tz) for r in rows]
                    return self._send_json(
                        200,
                        {
                            "role": "driver",
                            "assigned_rides": rides,
                            "driver_tracking_consent": bool(user["driver_tracking_consent"]),
                        },
                    )
                return self._send_json(200, {"role": user["role"], **build_dashboard_owner(conn)})

            # --- Bookings List ---
            if path == "/api/crm/bookings" and method == "GET":
                user = self._require_auth(conn)
                if user["role"] == "rider":
                    raise ServiceError("Access denied: riders must use the Rider Portal for their own bookings.", 403)
                tz = get_business_settings(conn)["timezone"]
                if user["role"] == "driver":
                    if q.get("type") == "music":
                        raise ServiceError("Access denied: drivers cannot view artist bookings.", 403)
                    rows = conn.execute(
                        "SELECT id FROM bookings WHERE booking_type = 'ride' AND assigned_driver_id = ? ORDER BY primary_start_at ASC",
                        (user["id"],),
                    ).fetchall()
                    return self._send_json(
                        200,
                        {"bookings": [serialize_booking_for_driver(conn, int(r["id"]), int(user["id"]), tz) for r in rows]},
                    )

                clauses = []
                params: List[Any] = []
                if q.get("type") in ("ride", "music"):
                    clauses.append("b.booking_type = ?")
                    params.append(q["type"])
                if q.get("status"):
                    clauses.append("b.status = ?")
                    params.append(q["status"])
                if q.get("search"):
                    s = f"%{q['search'].strip().lower()}%"
                    clauses.append(
                        "(LOWER(b.reference_code) LIKE ? OR LOWER(c.full_name) LIKE ? OR LOWER(c.email) LIKE ? OR LOWER(b.pickup_address) LIKE ? OR LOWER(b.venue_name) LIKE ?)"
                    )
                    params.extend([s, s, s, s, s])
                where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
                rows = conn.execute(
                    f"""SELECT b.id FROM bookings b JOIN contacts c ON c.id = b.contact_id
                        {where} ORDER BY b.created_at DESC""",
                    params,
                ).fetchall()
                return self._send_json(
                    200,
                    {"bookings": [serialize_booking_for_owner(conn, int(r["id"]), tz) for r in rows]},
                )

            # --- Single Booking Detail / Update ---
            m = re.match(r"^/api/crm/bookings/(\d+)$", path)
            if m:
                bid = int(m.group(1))
                if method == "GET":
                    user = self._require_auth(conn)
                    if user["role"] == "rider":
                        raise ServiceError("Access denied: use the Rider Portal for your own bookings.", 403)
                    tz = get_business_settings(conn)["timezone"]
                    if user["role"] == "driver":
                        return self._send_json(200, serialize_booking_for_driver(conn, bid, int(user["id"]), tz))
                    return self._send_json(200, serialize_booking_for_owner(conn, bid, tz))
                if method == "PATCH":
                    user = self._require_auth(conn, owner_only=True, require_csrf=True)
                    updated = update_booking_owner(conn, bid, self._read_json(), user)
                    return self._send_json(200, updated)

            # --- Booking Quote ---
            m = re.match(r"^/api/crm/bookings/(\d+)/quote$", path)
            if m and method == "POST":
                user = self._require_auth(conn, owner_only=True, require_csrf=True)
                res = save_quote(conn, int(m.group(1)), self._read_json(), user)
                return self._send_json(200, res)

            # --- Booking Payment ---
            m = re.match(r"^/api/crm/bookings/(\d+)/payments$", path)
            if m and method == "POST":
                user = self._require_auth(conn, owner_only=True, require_csrf=True)
                body = self._read_json()
                provider = str(body.get("provider") or "manual")
                res = record_payment(conn, int(m.group(1)), body, user, provider=provider)
                status = 200 if provider == "manual" or res.get("provider_connected") else 503
                return self._send_json(status, res)

            # --- Booking Communications ---
            m = re.match(r"^/api/crm/bookings/(\d+)/communications$", path)
            if m and method == "POST":
                user = self._require_auth(conn, owner_only=True, require_csrf=True)
                bid = int(m.group(1))
                body = self._read_json()
                row = conn.execute(
                    "SELECT b.id, b.contact_id, b.reference_code, c.email, c.phone FROM bookings b JOIN contacts c ON c.id = b.contact_id WHERE b.id = ?",
                    (bid,),
                ).fetchone()
                if not row:
                    raise ServiceError("Booking not found.", 404)
                channel = str(body.get("channel") or "note")
                subject = str(body.get("subject") or f"Update on {row['reference_code']}").strip()
                msg_body = str(body.get("body") or "").strip()
                if not msg_body:
                    raise ServiceError("Message body is required.")
                if channel == "email":
                    send_res = send_email_notification(row["email"], subject, msg_body)
                    dstat, pmid, detail = send_res["delivery_status"], send_res["provider_message_id"], send_res["detail"]
                elif channel == "sms":
                    send_res = send_sms_notification(row["phone"], msg_body)
                    dstat, pmid, detail = send_res["delivery_status"], send_res["provider_message_id"], send_res["detail"]
                else:
                    channel = "note"
                    dstat, pmid, detail = "manual_logged", "", "Logged internally."
                conn.execute(
                    """INSERT INTO communications (booking_id, contact_id, channel, direction, subject, body, delivery_status, provider_message_id, created_by_user_id, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (bid, row["contact_id"], channel, "internal" if channel == "note" else "outbound", subject, msg_body, dstat, pmid, user["id"], utc_now_iso()),
                )
                log_audit(conn, "booking", bid, f"communication_{channel}", user["id"], user["full_name"], {"delivery_status": dstat, "subject": subject})
                return self._send_json(201, {"delivery_status": dstat, "detail": detail})

            # --- Booking Quick-Action Link ---
            m = re.match(r"^/api/crm/bookings/(\d+)/quick-action-link$", path)
            if m and method == "POST":
                user = self._require_auth(conn, owner_only=True, require_csrf=True)
                res = create_owner_quick_action_link(conn, int(m.group(1)), user, base_url=self._public_origin())
                return self._send_json(201, res)

            # --- Booking Invoice HTML ---
            m = re.match(r"^/api/crm/bookings/(\d+)/invoice$", path)
            if m and method == "GET":
                user = self._require_auth(conn, owner_only=True)
                settings = get_business_settings(conn)
                booking = serialize_booking_for_owner(conn, int(m.group(1)), settings["timezone"])
                html = render_invoice_html(booking, settings)
                return self._send_bytes(200, html.encode("utf-8"), "text/html; charset=utf-8")

            # --- Booking .ics Calendar Download ---
            m = re.match(r"^/api/crm/bookings/(\d+)/ics$", path)
            if m and method == "GET":
                user = self._require_auth(conn)
                bid = int(m.group(1))
                settings = get_business_settings(conn)
                if user["role"] == "driver":
                    booking = serialize_booking_for_driver(conn, bid, int(user["id"]), settings["timezone"])
                else:
                    booking = serialize_booking_for_owner(conn, bid, settings["timezone"])
                legs = [dict(r) for r in conn.execute("SELECT * FROM booking_legs WHERE booking_id = ?", (bid,)).fetchall()]
                ics = generate_ics_for_booking(booking, legs, settings["company_name"])
                return self._send_bytes(
                    200,
                    ics.encode("utf-8"),
                    "text/calendar; charset=utf-8",
                    [("Content-Disposition", f"attachment; filename=\"{booking['reference_code']}.ics\"")],
                )

            # --- Driver Ride Progress & Active-Ride Live Tracking Consent ---
            m = re.match(r"^/api/crm/bookings/(\d+)/driver-status$", path)
            if m and method == "POST":
                user = self._require_auth(conn, require_csrf=True)
                bid = int(m.group(1))
                body = self._read_json()
                row = conn.execute("SELECT * FROM bookings WHERE id = ?", (bid,)).fetchone()
                if not row or row["booking_type"] != "ride":
                    raise ServiceError("Ride not found.", 404)
                if user["role"] == "driver" and row["assigned_driver_id"] != user["id"]:
                    raise ServiceError("Access denied: you are not assigned to this ride.", 403)

                new_status = body.get("status", row["status"])
                if new_status not in ("driver_assigned", "in_progress", "completed"):
                    raise ServiceError("Drivers can only move rides between driver_assigned, in_progress, and completed.")

                # Live tracking requires driver consent & is restricted to active (in_progress) ride only!
                live_enabled = bool(body.get("driver_live_tracking_enabled", row["driver_live_tracking_enabled"]))
                if "driver_tracking_consent" in body:
                    conn.execute("UPDATE users SET driver_tracking_consent = ? WHERE id = ?", (1 if body["driver_tracking_consent"] else 0, user["id"]))
                    user["driver_tracking_consent"] = bool(body["driver_tracking_consent"])

                if live_enabled and (not user["driver_tracking_consent"] or new_status != "in_progress"):
                    live_enabled = False
                if new_status != "in_progress":
                    live_enabled = False

                lat = body.get("lat") if live_enabled else None
                lng = body.get("lng") if live_enabled else None
                ping_at = utc_now_iso() if (live_enabled and lat is not None and lng is not None) else None

                conn.execute(
                    """UPDATE bookings SET status = ?, driver_live_tracking_enabled = ?,
                       driver_last_lat = COALESCE(?, driver_last_lat),
                       driver_last_lng = COALESCE(?, driver_last_lng),
                       driver_last_ping_at = COALESCE(?, driver_last_ping_at),
                       updated_at = ? WHERE id = ?""",
                    (new_status, 1 if live_enabled else 0, lat, lng, ping_at, utc_now_iso(), bid),
                )
                log_audit(conn, "booking", bid, "driver_progress_updated", user["id"], user["full_name"], {"status": new_status, "live_tracking": live_enabled})
                tz = get_business_settings(conn)["timezone"]
                if user["role"] == "driver":
                    return self._send_json(200, serialize_booking_for_driver(conn, bid, int(user["id"]), tz))
                return self._send_json(200, serialize_booking_for_owner(conn, bid, tz))

            # --- Unified Calendar ---
            if path == "/api/crm/calendar" and method == "GET":
                user = self._require_auth(conn)
                if user["role"] == "rider":
                    raise ServiceError("Access denied: riders cannot access staff calendar.", 403)
                settings = get_business_settings(conn)
                tz = settings["timezone"]
                filter_type = q.get("type", "all")

                if user["role"] == "driver":
                    if filter_type == "music":
                        raise ServiceError("Access denied: drivers cannot view artist calendar.", 403)
                    rows = conn.execute(
                        """SELECT bl.*, b.reference_code, b.booking_type, b.status, b.pickup_address, b.dropoff_address,
                                  c.full_name AS customer_name, u.full_name AS assigned_user_name
                           FROM booking_legs bl
                           JOIN bookings b ON b.id = bl.booking_id
                           JOIN contacts c ON c.id = b.contact_id
                           JOIN users u ON u.id = bl.assigned_user_id
                           WHERE b.booking_type = 'ride' AND b.assigned_driver_id = ? AND b.status NOT IN ('cancelled', 'declined')
                           ORDER BY bl.blocked_start_at ASC""",
                        (user["id"],),
                    ).fetchall()
                else:
                    clauses = ["b.status NOT IN ('cancelled', 'declined')"]
                    params: List[Any] = []
                    if filter_type in ("ride", "music"):
                        clauses.append("b.booking_type = ?")
                        params.append(filter_type)
                    if q.get("user_id"):
                        clauses.append("bl.assigned_user_id = ?")
                        params.append(int(q["user_id"]))
                    rows = conn.execute(
                        f"""SELECT bl.*, b.reference_code, b.booking_type, b.status, b.payment_status,
                                   b.pickup_address, b.dropoff_address, b.venue_name, b.instrument_requested,
                                   b.travel_before_min, b.setup_min, b.soundcheck_min, b.loadout_min, b.travel_after_min,
                                   b.gcal_sync_status, c.full_name AS customer_name, u.full_name AS assigned_user_name
                            FROM booking_legs bl
                            JOIN bookings b ON b.id = bl.booking_id
                            JOIN contacts c ON c.id = b.contact_id
                            JOIN users u ON u.id = bl.assigned_user_id
                            WHERE {' AND '.join(clauses)}
                            ORDER BY bl.blocked_start_at ASC""",
                        params,
                    ).fetchall()

                events = [
                    {
                        **dict(r),
                        "start_local": format_local_display(r["start_at"], tz),
                        "end_local": format_local_display(r["end_at"], tz),
                        "blocked_start_local": format_local_display(r["blocked_start_at"], tz),
                        "blocked_end_local": format_local_display(r["blocked_end_at"], tz),
                        "google_calendar_link": build_google_calendar_web_link(
                            {
                                "reference_code": r["reference_code"],
                                "booking_type": r["booking_type"],
                                "status": r["status"],
                                "customer_name": r["customer_name"],
                                "pickup_address": r["pickup_address"],
                                "dropoff_address": r["dropoff_address"],
                                "venue_name": r["venue_name"] if "venue_name" in r.keys() else "",
                                "venue_address": r["dropoff_address"],
                                "instrument_requested": r["instrument_requested"] if "instrument_requested" in r.keys() else "",
                                "primary_start_at": r["start_at"],
                                "primary_end_at": r["end_at"],
                            },
                            [dict(r)],
                            settings["company_name"],
                        ),
                    }
                    for r in rows
                ]
                return self._send_json(200, {"timezone": tz, "events": events})

            # --- Contacts (Owner ONLY) ---
            if path == "/api/crm/contacts":
                user = self._require_auth(conn, owner_only=True, require_csrf=(method != "GET"))
                if method == "GET":
                    return self._send_json(200, list_contacts_with_duplicates(conn, q.get("search", "")))
                if method == "POST":
                    body = self._read_json()
                    full_name = str(body.get("full_name") or "").strip()
                    if len(full_name) < 2:
                        raise ServiceError("Contact full name is required.")
                    email = str(body.get("email") or "").strip()
                    phone = str(body.get("phone") or "").strip()
                    now_iso = utc_now_iso()
                    cur = conn.execute(
                        """INSERT INTO contacts (full_name, email, email_norm, phone, phone_norm, company_or_venue, lead_source, private_notes, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            full_name,
                            email,
                            normalize_email(email),
                            phone,
                            normalize_phone(phone),
                            str(body.get("company_or_venue") or "").strip(),
                            str(body.get("lead_source") or "manual").strip(),
                            str(body.get("private_notes") or "").strip(),
                            now_iso,
                            now_iso,
                        ),
                    )
                    log_audit(conn, "contact", cur.lastrowid, "contact_created", user["id"], user["full_name"], {"full_name": full_name})
                    row = conn.execute("SELECT * FROM contacts WHERE id = ?", (cur.lastrowid,)).fetchone()
                    return self._send_json(201, dict(row))

            m = re.match(r"^/api/crm/contacts/(\d+)$", path)
            if m:
                cid = int(m.group(1))
                user = self._require_auth(conn, owner_only=True, require_csrf=(method != "GET"))
                if method == "GET":
                    c = conn.execute("SELECT * FROM contacts WHERE id = ?", (cid,)).fetchone()
                    if not c:
                        raise ServiceError("Contact not found.", 404)
                    tz = get_business_settings(conn)["timezone"]
                    ride_hist = [
                        {**dict(r), "primary_start_local": format_local_display(r["primary_start_at"], tz)}
                        for r in conn.execute(
                            "SELECT id, reference_code, status, payment_status, ride_service_type, pickup_address, dropoff_address, total_cents, amount_paid_cents, primary_start_at FROM bookings WHERE contact_id = ? AND booking_type = 'ride' ORDER BY primary_start_at DESC",
                            (cid,),
                        ).fetchall()
                    ]
                    music_hist = [
                        {**dict(r), "primary_start_local": format_local_display(r["primary_start_at"], tz)}
                        for r in conn.execute(
                            "SELECT id, reference_code, status, payment_status, music_event_type, instrument_requested, venue_name, total_cents, amount_paid_cents, primary_start_at FROM bookings WHERE contact_id = ? AND booking_type = 'music' ORDER BY primary_start_at DESC",
                            (cid,),
                        ).fetchall()
                    ]
                    dups = [
                        dict(r)
                        for r in conn.execute(
                            """SELECT id, full_name, email, phone FROM contacts
                               WHERE id != ? AND ((email_norm != '' AND email_norm = ?) OR (phone_norm != '' AND LENGTH(phone_norm) >= 7 AND phone_norm = ?))""",
                            (cid, c["email_norm"], c["phone_norm"]),
                        ).fetchall()
                    ]
                    return self._send_json(200, {**dict(c), "ride_history": ride_hist, "music_history": music_hist, "potential_duplicates": dups})
                if method == "PATCH":
                    c = conn.execute("SELECT * FROM contacts WHERE id = ?", (cid,)).fetchone()
                    if not c:
                        raise ServiceError("Contact not found.", 404)
                    body = self._read_json()
                    full_name = str(body.get("full_name", c["full_name"])).strip()
                    email = str(body.get("email", c["email"])).strip()
                    phone = str(body.get("phone", c["phone"])).strip()
                    org = str(body.get("company_or_venue", c["company_or_venue"])).strip()
                    notes = str(body.get("private_notes", c["private_notes"])).strip()
                    conn.execute(
                        """UPDATE contacts SET full_name=?, email=?, email_norm=?, phone=?, phone_norm=?,
                           company_or_venue=?, private_notes=?, updated_at=? WHERE id=?""",
                        (full_name, email, normalize_email(email), phone, normalize_phone(phone), org, notes, utc_now_iso(), cid),
                    )
                    log_audit(conn, "contact", cid, "contact_updated", user["id"], user["full_name"], {"full_name": full_name})
                    return self._send_json(200, dict(conn.execute("SELECT * FROM contacts WHERE id = ?", (cid,)).fetchone()))

            # --- Tasks (Owner ONLY) ---
            if path == "/api/crm/tasks":
                user = self._require_auth(conn, owner_only=True, require_csrf=(method != "GET"))
                if method == "GET":
                    rows = conn.execute(
                        """SELECT t.*, b.reference_code, c.full_name AS contact_name
                           FROM follow_up_tasks t
                           LEFT JOIN bookings b ON b.id = t.booking_id
                           LEFT JOIN contacts c ON c.id = t.contact_id
                           ORDER BY CASE t.status WHEN 'open' THEN 0 ELSE 1 END, t.due_at ASC"""
                    ).fetchall()
                    return self._send_json(200, {"tasks": [dict(r) for r in rows]})
                if method == "POST":
                    body = self._read_json()
                    title = str(body.get("title") or "").strip()
                    if not title:
                        raise ServiceError("Task title is required.")
                    due_at = str(body.get("due_at") or utc_now_iso())
                    prio = "high" if body.get("priority") == "high" else "normal"
                    cur = conn.execute(
                        """INSERT INTO follow_up_tasks (booking_id, contact_id, title, due_at, status, priority, assigned_user_id, created_at)
                           VALUES (?, ?, ?, ?, 'open', ?, ?, ?)""",
                        (body.get("booking_id"), body.get("contact_id"), title, due_at, prio, user["id"], utc_now_iso()),
                    )
                    return self._send_json(201, dict(conn.execute("SELECT * FROM follow_up_tasks WHERE id = ?", (cur.lastrowid,)).fetchone()))

            m = re.match(r"^/api/crm/tasks/(\d+)$", path)
            if m and method == "PATCH":
                self._require_auth(conn, owner_only=True, require_csrf=True)
                tid = int(m.group(1))
                body = self._read_json()
                status = "done" if body.get("status") == "done" else "open"
                conn.execute("UPDATE follow_up_tasks SET status = ? WHERE id = ?", (status, tid))
                return self._send_json(200, {"id": tid, "status": status})

            # --- Quote Templates (Owner ONLY) ---
            if path == "/api/crm/quote-templates":
                self._require_auth(conn, owner_only=True, require_csrf=(method != "GET"))
                if method == "GET":
                    rows = conn.execute("SELECT * FROM quote_templates WHERE is_active = 1 ORDER BY booking_type ASC, id ASC").fetchall()
                    return self._send_json(
                        200,
                        {"templates": [{**dict(r), "items": json.loads(r["items_json"] or "[]")} for r in rows]},
                    )
                if method == "POST":
                    body = self._read_json()
                    name = str(body.get("name") or "").strip()
                    btype = str(body.get("booking_type") or "ride")
                    if not name or btype not in ("ride", "music"):
                        raise ServiceError("Template name and valid booking_type (ride/music) required.")
                    now_iso = utc_now_iso()
                    cur = conn.execute(
                        """INSERT INTO quote_templates (name, booking_type, description, default_deposit_pct, items_json, is_active, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
                        (name, btype, str(body.get("description") or ""), int(body.get("default_deposit_pct") or 25), json.dumps(body.get("items") or []), now_iso, now_iso),
                    )
                    r = conn.execute("SELECT * FROM quote_templates WHERE id = ?", (cur.lastrowid,)).fetchone()
                    return self._send_json(201, {**dict(r), "items": json.loads(r["items_json"] or "[]")})

            m = re.match(r"^/api/crm/quote-templates/(\d+)$", path)
            if m and method in ("PATCH", "DELETE"):
                self._require_auth(conn, owner_only=True, require_csrf=True)
                tid = int(m.group(1))
                if method == "DELETE":
                    conn.execute("UPDATE quote_templates SET is_active = 0 WHERE id = ?", (tid,))
                    return self._send_json(200, {"deleted": True})
                body = self._read_json()
                row = conn.execute("SELECT * FROM quote_templates WHERE id = ?", (tid,)).fetchone()
                if not row:
                    raise ServiceError("Template not found.", 404)
                conn.execute(
                    """UPDATE quote_templates SET name=?, description=?, default_deposit_pct=?, items_json=?, updated_at=? WHERE id=?""",
                    (
                        str(body.get("name", row["name"])).strip(),
                        str(body.get("description", row["description"])).strip(),
                        int(body.get("default_deposit_pct", row["default_deposit_pct"])),
                        json.dumps(body["items"]) if "items" in body else row["items_json"],
                        utc_now_iso(),
                        tid,
                    ),
                )
                r = conn.execute("SELECT * FROM quote_templates WHERE id = ?", (tid,)).fetchone()
                return self._send_json(200, {**dict(r), "items": json.loads(r["items_json"] or "[]")})

            # --- Artist Portfolio Editor (Owner ONLY) ---
            if path == "/api/crm/portfolio":
                user = self._require_auth(conn, owner_only=True, require_csrf=(method != "GET"))
                if method == "GET":
                    rows = conn.execute("SELECT * FROM portfolio_items ORDER BY sort_order ASC, id ASC").fetchall()
                    return self._send_json(
                        200,
                        {"items": [{**dict(r), "is_public": bool(r["is_public"]), "is_featured": bool(r["is_featured"]), "is_sample": bool(r["is_sample"])} for r in rows]},
                    )
                if method == "POST":
                    body = self._read_json()
                    inst = str(body.get("instrument") or "keyboards")
                    mtype = str(body.get("media_type") or "audio")
                    title = str(body.get("title") or "").strip()
                    murl = str(body.get("media_url") or "").strip()
                    if inst not in ("keyboards", "bass_guitar", "lead_guitar", "drums", "press"):
                        raise ServiceError("Invalid instrument category.")
                    if mtype not in ("audio", "video", "photo"):
                        raise ServiceError("Invalid media_type.")
                    if not title or not murl:
                        raise ServiceError("Title and media URL are required.")
                    now_iso = utc_now_iso()
                    cur = conn.execute(
                        """INSERT INTO portfolio_items (
                            instrument, media_type, title, subtitle, description, media_url, thumbnail_url,
                            venue_or_context, duration_label, is_public, is_featured, is_sample, sort_order, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            inst,
                            mtype,
                            title,
                            str(body.get("subtitle") or "").strip(),
                            str(body.get("description") or "").strip(),
                            murl,
                            str(body.get("thumbnail_url") or "").strip(),
                            str(body.get("venue_or_context") or "").strip(),
                            str(body.get("duration_label") or "").strip(),
                            1 if body.get("is_public", True) else 0,
                            1 if body.get("is_featured", False) else 0,
                            1 if body.get("is_sample", False) else 0,
                            int(body.get("sort_order") or 10),
                            now_iso,
                            now_iso,
                        ),
                    )
                    log_audit(conn, "portfolio", cur.lastrowid, "portfolio_item_created", user["id"], user["full_name"], {"title": title, "instrument": inst})
                    r = conn.execute("SELECT * FROM portfolio_items WHERE id = ?", (cur.lastrowid,)).fetchone()
                    return self._send_json(201, {**dict(r), "is_public": bool(r["is_public"]), "is_featured": bool(r["is_featured"]), "is_sample": bool(r["is_sample"])})

            m = re.match(r"^/api/crm/portfolio/(\d+)$", path)
            if m and method in ("PATCH", "DELETE"):
                user = self._require_auth(conn, owner_only=True, require_csrf=True)
                pid = int(m.group(1))
                row = conn.execute("SELECT * FROM portfolio_items WHERE id = ?", (pid,)).fetchone()
                if not row:
                    raise ServiceError("Portfolio item not found.", 404)
                if method == "DELETE":
                    conn.execute("DELETE FROM portfolio_items WHERE id = ?", (pid,))
                    log_audit(conn, "portfolio", pid, "portfolio_item_deleted", user["id"], user["full_name"], {"title": row["title"]})
                    return self._send_json(200, {"deleted": True})
                body = self._read_json()
                conn.execute(
                    """UPDATE portfolio_items SET
                        instrument=?, media_type=?, title=?, subtitle=?, description=?, media_url=?,
                        thumbnail_url=?, venue_or_context=?, duration_label=?, is_public=?, is_featured=?, is_sample=?, updated_at=?
                       WHERE id=?""",
                    (
                        body.get("instrument", row["instrument"]),
                        body.get("media_type", row["media_type"]),
                        str(body.get("title", row["title"])).strip(),
                        str(body.get("subtitle", row["subtitle"])).strip(),
                        str(body.get("description", row["description"])).strip(),
                        str(body.get("media_url", row["media_url"])).strip(),
                        str(body.get("thumbnail_url", row["thumbnail_url"])).strip(),
                        str(body.get("venue_or_context", row["venue_or_context"])).strip(),
                        str(body.get("duration_label", row["duration_label"])).strip(),
                        1 if body.get("is_public", bool(row["is_public"])) else 0,
                        1 if body.get("is_featured", bool(row["is_featured"])) else 0,
                        1 if body.get("is_sample", bool(row["is_sample"])) else 0,
                        utc_now_iso(),
                        pid,
                    ),
                )
                r = conn.execute("SELECT * FROM portfolio_items WHERE id = ?", (pid,)).fetchone()
                return self._send_json(200, {**dict(r), "is_public": bool(r["is_public"]), "is_featured": bool(r["is_featured"]), "is_sample": bool(r["is_sample"])})

            # --- Safe File Upload (Logos / Press Photos / Audio / Video — Owner ONLY) ---
            if path == "/api/crm/upload" and method == "POST":
                self._require_auth(conn, owner_only=True, require_csrf=True)
                body = self._read_json()
                filename = Path(str(body.get("filename") or "upload.bin")).name
                ext = Path(filename).suffix.lower()
                if ext not in ALLOWED_UPLOAD_EXTS:
                    raise ServiceError(f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTS))}")
                b64 = str(body.get("data_base64") or "")
                if "," in b64:
                    b64 = b64.split(",", 1)[1]
                try:
                    raw = base64.b64decode(b64)
                except Exception:
                    raise ServiceError("Invalid base64 upload data.")
                if len(raw) == 0 or len(raw) > MAX_UPLOAD_BYTES:
                    raise ServiceError("File size must be between 1 byte and 15 MB.")
                Settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
                safe_out = f"{secrets.token_hex(8)}{ext}"
                (Settings.UPLOADS_DIR / safe_out).write_bytes(raw)
                return self._send_json(201, {"url": f"/uploads/{safe_out}", "filename": safe_out, "size_bytes": len(raw)})

            # --- Reports & CSV Exports (Owner ONLY) ---
            if path == "/api/crm/reports" and method == "GET":
                self._require_auth(conn, owner_only=True)
                return self._send_json(200, build_reports(conn, q.get("scope", "all")))

            if path == "/api/crm/reports/csv" and method == "GET":
                self._require_auth(conn, owner_only=True)
                fname, csv_text = export_report_csv(conn, q.get("kind", "bookings"), q.get("scope", "all"))
                return self._send_bytes(
                    200,
                    csv_text.encode("utf-8"),
                    "text/csv; charset=utf-8",
                    [("Content-Disposition", f"attachment; filename=\"{fname}\"")],
                )

            # --- Settings, Integrations & Staff (GET: Admin+, PATCH: Super Admin ONLY) ---
            if path == "/api/crm/settings":
                if method == "GET":
                    self._require_auth(conn, owner_only=True)
                    staff = [
                        {**dict(r), "is_active": bool(r["is_active"]), "driver_tracking_consent": bool(r["driver_tracking_consent"])}
                        for r in conn.execute("SELECT id, email, full_name, role, phone, is_active, driver_tracking_consent, created_at FROM users ORDER BY role DESC, id ASC").fetchall()
                    ]
                    return self._send_json(
                        200,
                        {
                            "settings": get_business_settings(conn),
                            "integrations": Settings.integration_status(),
                            "staff": staff,
                        },
                    )
                if method == "PATCH":
                    user = self._require_auth(conn, super_admin_only=True, require_csrf=True)
                    body = self._read_json()
                    cur_s = get_business_settings(conn)
                    fields = [
                        "company_name", "artist_name", "tagline_car", "tagline_music",
                        "logo_light_url", "logo_dark_url", "artist_logo_url",
                        "phone_car", "phone_music", "email_car", "email_music",
                        "service_area", "business_hours", "timezone",
                        "epk_headline", "epk_bio", "epk_location", "epk_press_photo_url", "epk_stage_rider_summary",
                        "black_car_domain", "artist_domain",
                    ]
                    int_fields = [
                        "default_ride_buffer_min", "default_ride_duration_min",
                        "default_music_travel_min", "default_music_setup_min",
                        "default_music_soundcheck_min", "default_music_loadout_min",
                    ]
                    vals = {f: str(body.get(f, cur_s.get(f, ""))).strip() for f in fields}
                    ivals = {f: max(0, int(body.get(f, cur_s[f]))) for f in int_fields}
                    socials = body.get("social_links", cur_s["social_links"])
                    instant = 1 if body.get("instant_ride_confirmation", cur_s["instant_ride_confirmation"]) else 0
                    is_sample = 1 if body.get("is_sample_content", cur_s["is_sample_content"]) else 0

                    conn.execute(
                        """UPDATE business_settings SET
                            company_name=?, artist_name=?, tagline_car=?, tagline_music=?,
                            logo_light_url=?, logo_dark_url=?, artist_logo_url=?,
                            phone_car=?, phone_music=?, email_car=?, email_music=?,
                            service_area=?, business_hours=?, timezone=?, social_links_json=?,
                            instant_ride_confirmation=?,
                            default_ride_buffer_min=?, default_ride_duration_min=?,
                            default_music_travel_min=?, default_music_setup_min=?,
                            default_music_soundcheck_min=?, default_music_loadout_min=?,
                            epk_headline=?, epk_bio=?, epk_location=?, epk_press_photo_url=?,
                            epk_stage_rider_summary=?, black_car_domain=?, artist_domain=?,
                            is_sample_content=?, updated_at=?
                           WHERE id = 1""",
                        (
                            vals["company_name"], vals["artist_name"], vals["tagline_car"], vals["tagline_music"],
                            vals["logo_light_url"], vals["logo_dark_url"], vals["artist_logo_url"],
                            vals["phone_car"], vals["phone_music"], vals["email_car"], vals["email_music"],
                            vals["service_area"], vals["business_hours"], vals["timezone"], json.dumps(socials),
                            instant,
                            ivals["default_ride_buffer_min"], ivals["default_ride_duration_min"],
                            ivals["default_music_travel_min"], ivals["default_music_setup_min"],
                            ivals["default_music_soundcheck_min"], ivals["default_music_loadout_min"],
                            vals["epk_headline"], vals["epk_bio"], vals["epk_location"], vals["epk_press_photo_url"],
                            vals["epk_stage_rider_summary"], vals["black_car_domain"], vals["artist_domain"],
                            is_sample, utc_now_iso(),
                        ),
                    )
                    log_audit(conn, "settings", 1, "settings_updated", user["id"], user["full_name"], {"company_name": vals["company_name"], "black_car_domain": vals["black_car_domain"], "artist_domain": vals["artist_domain"]})
                    return self._send_json(200, {"settings": get_business_settings(conn), "integrations": Settings.integration_status()})

            if path == "/api/crm/staff" and method == "POST":
                user = self._require_auth(conn, super_admin_only=True, require_csrf=True)
                body = self._read_json()
                email = normalize_email(str(body.get("email") or ""))
                full_name = str(body.get("full_name") or "").strip()
                pw = str(body.get("password") or "")
                role = str(body.get("role") or "driver").strip()
                if role not in ("super_admin", "admin", "driver", "rider"):
                    raise ServiceError("Role must be super_admin, admin, driver, or rider.")
                if not email or len(full_name) < 2 or len(pw) < 8:
                    raise ServiceError("Valid email, full name, and password (8+ chars) are required.")
                try:
                    cur = conn.execute(
                        "INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at) VALUES (?, ?, ?, ?, ?, 1, ?)",
                        (email, hash_password(pw), full_name, role, str(body.get("phone") or "").strip(), utc_now_iso()),
                    )
                except Exception:
                    raise ServiceError("A user with that email already exists.", 409)
                log_audit(conn, "user", cur.lastrowid, "staff_created", user["id"], user["full_name"], {"email": email, "role": role})
                return self._send_json(201, {"id": cur.lastrowid, "email": email, "full_name": full_name, "role": role})

            m = re.match(r"^/api/crm/staff/(\d+)$", path)
            if m and method == "PATCH":
                user = self._require_auth(conn, super_admin_only=True, require_csrf=True)
                target_id = int(m.group(1))
                row = conn.execute("SELECT * FROM users WHERE id = ?", (target_id,)).fetchone()
                if not row:
                    raise ServiceError("User not found.", 404)
                body = self._read_json()
                new_role = str(body.get("role", row["role"])).strip()
                if new_role not in ("super_admin", "admin", "driver", "rider", "owner"):
                    raise ServiceError("Invalid role.")
                new_active = 1 if body.get("is_active", bool(row["is_active"])) else 0
                if target_id == user["id"] and (not new_active or new_role not in SUPER_ADMIN_ROLES):
                    raise ServiceError("You cannot deactivate or demote your own Super Admin account.", 400)
                new_name = str(body.get("full_name", row["full_name"])).strip()
                new_phone = str(body.get("phone", row["phone"])).strip()
                if body.get("password"):
                    pw = str(body["password"])
                    if len(pw) < 8:
                        raise ServiceError("Password must be at least 8 characters.")
                    conn.execute(
                        "UPDATE users SET full_name=?, phone=?, role=?, is_active=?, password_hash=? WHERE id=?",
                        (new_name, new_phone, new_role, new_active, hash_password(pw), target_id),
                    )
                else:
                    conn.execute(
                        "UPDATE users SET full_name=?, phone=?, role=?, is_active=? WHERE id=?",
                        (new_name, new_phone, new_role, new_active, target_id),
                    )
                if not new_active:
                    conn.execute("DELETE FROM sessions WHERE user_id = ?", (target_id,))
                log_audit(conn, "user", target_id, "user_updated", user["id"], user["full_name"], {"role": new_role, "is_active": bool(new_active)})
                return self._send_json(200, {"id": target_id, "email": row["email"], "full_name": new_name, "role": new_role, "is_active": bool(new_active)})

            if path == "/api/crm/maps/estimate" and method == "POST":
                self._require_auth(conn, owner_only=True, require_csrf=True)
                body = self._read_json()
                res = estimate_route_maps(str(body.get("pickup_address") or ""), str(body.get("dropoff_address") or ""))
                return self._send_json(200, res)

            raise ServiceError(f"API route not found: {method} {path}", 404)
        finally:
            conn.close()


def create_server(host: Optional[str] = None, port: Optional[int] = None) -> ThreadingHTTPServer:
    run_migrations()
    seed_demo_data()
    bind_host = host or Settings.APP_HOST
    bind_port = port if port is not None else Settings.APP_PORT
    ThreadingHTTPServer.allow_reuse_address = True
    return ThreadingHTTPServer((bind_host, bind_port), AppHandler)
