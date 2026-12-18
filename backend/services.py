from __future__ import annotations

import csv
import io
import json
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.config import Settings
from backend.integrations import (
    build_driver_imessage_dispatch,
    build_google_calendar_web_link,
    build_navigation_links,
    create_stripe_checkout_session,
    estimate_route_maps,
    generate_ics_for_booking,
    send_email_notification,
    send_sms_notification,
    sync_google_calendar_event,
)
from backend.scheduling import (
    CONFIRMED_BLOCKING_STATUSES,
    compute_music_leg,
    compute_ride_legs,
    find_schedule_conflicts,
    format_local_display,
    format_utc_iso,
    get_tz,
    parse_iso_utc,
    parse_local_to_utc_iso,
    replace_booking_legs,
    split_local_date_time,
)
from backend.security import (
    generate_token,
    normalize_email,
    normalize_phone,
    sha256_hex,
    utc_now,
    utc_now_iso,
    verify_stripe_signature,
)

RIDE_STATUSES = [
    "new_request",
    "quoted",
    "confirmed",
    "driver_assigned",
    "in_progress",
    "completed",
    "cancelled",
    "declined",
]
MUSIC_STATUSES = [
    "new_inquiry",
    "quoted",
    "agreement_sent",
    "confirmed",
    "completed",
    "cancelled",
    "declined",
]
PAYMENT_STATUSES = ["unpaid", "deposit_due", "deposit_paid", "partially_paid", "paid", "refunded"]
RIDE_SERVICE_TYPES = {"airport_transfer", "point_to_point", "hourly_chauffeur", "event_transportation"}
MUSIC_EVENT_TYPES = {
    "live_performance",
    "band_substitution",
    "studio_session",
    "rehearsal",
    "wedding",
    "private_corporate",
}
INSTRUMENTS = {"keyboards", "bass_guitar", "lead_guitar", "drums", "multi_instrument"}


class ServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400, payload: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.payload = payload or {}


def get_business_settings(conn) -> Dict[str, Any]:
    row = conn.execute("SELECT * FROM business_settings WHERE id = 1").fetchone()
    if not row:
        raise ServiceError("Business settings not initialized.", 500)
    d = dict(row)
    d["social_links"] = json.loads(d.pop("social_links_json", "{}") or "{}")
    d["instant_ride_confirmation"] = bool(d["instant_ride_confirmation"])
    d["is_sample_content"] = bool(d["is_sample_content"])
    return d


def get_owner_id(conn) -> int:
    row = conn.execute(
        "SELECT id FROM users WHERE role IN ('super_admin', 'owner') AND is_active = 1 ORDER BY id ASC LIMIT 1"
    ).fetchone()
    if not row:
        raise ServiceError("No active owner/super_admin account found.", 500)
    return int(row["id"])


def build_super_admin_overview(conn) -> Dict[str, Any]:
    """Global platform overview strictly for Super Admin (multi-domain, roles, sessions, global audit)."""
    settings = get_business_settings(conn)
    role_counts = {
        r["role"]: int(r["cnt"])
        for r in conn.execute("SELECT role, COUNT(*) AS cnt FROM users WHERE is_active = 1 GROUP BY role").fetchall()
    }
    sessions_active = int(
        conn.execute("SELECT COUNT(*) AS cnt FROM sessions WHERE expires_at > ?", (utc_now_iso(),)).fetchone()["cnt"]
    )
    domain_stats = {
        "shalom_reserve": {
            "domain": settings.get("black_car_domain", "shalomreserve.com"),
            "brand": settings["company_name"],
            "bookings": int(conn.execute("SELECT COUNT(*) AS c FROM bookings WHERE booking_type = 'ride'").fetchone()["c"]),
            "revenue_cents": int(conn.execute("SELECT COALESCE(SUM(amount_paid_cents),0) AS r FROM bookings WHERE booking_type = 'ride'").fetchone()["r"]),
        },
        "daniel_clermond": {
            "domain": settings.get("artist_domain", "danielclermond.com"),
            "brand": settings["artist_name"],
            "bookings": int(conn.execute("SELECT COUNT(*) AS c FROM bookings WHERE booking_type = 'music'").fetchone()["c"]),
            "revenue_cents": int(conn.execute("SELECT COALESCE(SUM(amount_paid_cents),0) AS r FROM bookings WHERE booking_type = 'music'").fetchone()["r"]),
            "public_clips": int(conn.execute("SELECT COUNT(*) AS c FROM portfolio_items WHERE is_public = 1").fetchone()["c"]),
        },
    }
    recent_audits = [
        {**dict(r), "changes": json.loads(r["changes_json"] or "{}")}
        for r in conn.execute("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT 40").fetchall()
    ]
    staff = [
        {**dict(r), "is_active": bool(r["is_active"]), "driver_tracking_consent": bool(r["driver_tracking_consent"])}
        for r in conn.execute(
            "SELECT id, email, full_name, role, phone, is_active, driver_tracking_consent, created_at FROM users ORDER BY CASE role WHEN 'super_admin' THEN 0 WHEN 'admin' THEN 1 WHEN 'driver' THEN 2 ELSE 3 END, id ASC"
        ).fetchall()
    ]
    return {
        "role_counts": role_counts,
        "active_sessions": sessions_active,
        "domains": domain_stats,
        "integrations": Settings.integration_status(),
        "users": staff,
        "recent_audit_logs": recent_audits,
    }


def list_rider_bookings(conn, rider_email: str) -> Dict[str, Any]:
    """Strictly scoped Rider view: returns ONLY bookings belonging to this rider's verified email."""
    email_n = normalize_email(rider_email)
    rows = conn.execute(
        """SELECT b.customer_portal_token
           FROM bookings b
           JOIN contacts c ON c.id = b.contact_id
           WHERE c.email_norm = ?
           ORDER BY b.primary_start_at DESC""",
        (email_n,),
    ).fetchall()
    bookings = [serialize_booking_for_customer_token(conn, r["customer_portal_token"]) for r in rows]
    # Include each booking's secure portal token only for this authenticated owner of those bookings
    for b, r in zip(bookings, rows):
        b["portal_token"] = r["customer_portal_token"]
        b["portal_url"] = f"/booking/{r['customer_portal_token']}"
    return {"bookings": bookings}


def log_audit(
    conn,
    entity_type: str,
    entity_id: int,
    action: str,
    actor_user_id: Optional[int],
    actor_label: str,
    changes: Dict[str, Any],
) -> None:
    conn.execute(
        """INSERT INTO audit_logs (entity_type, entity_id, action, actor_user_id, actor_label, changes_json, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (entity_type, int(entity_id), action, actor_user_id, actor_label, json.dumps(changes), utc_now_iso()),
    )


def generate_reference_code(conn, booking_type: str) -> str:
    prefix = "SR-R" if booking_type == "ride" else "SR-M"
    year = utc_now().year
    row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM bookings WHERE booking_type = ?",
        (booking_type,),
    ).fetchone()
    seq = int(row["cnt"]) + (1001 if booking_type == "ride" else 2001)
    while True:
        code = f"{prefix}-{year}-{seq}"
        exists = conn.execute("SELECT 1 FROM bookings WHERE reference_code = ?", (code,)).fetchone()
        if not exists:
            return code
        seq += 1


def find_or_create_contact(
    conn,
    *,
    full_name: str,
    email: str,
    phone: str,
    company_or_venue: str = "",
    lead_source: str = "public_web",
) -> Tuple[int, bool]:
    email_n = normalize_email(email)
    phone_n = normalize_phone(phone)
    existing = None
    if email_n:
        existing = conn.execute("SELECT * FROM contacts WHERE email_norm = ? LIMIT 1", (email_n,)).fetchone()
    if not existing and phone_n and len(phone_n) >= 7:
        existing = conn.execute("SELECT * FROM contacts WHERE phone_norm = ? LIMIT 1", (phone_n,)).fetchone()
    now_iso = utc_now_iso()
    if existing:
        # Enrich missing fields without overwriting owner edits
        updates = []
        params: List[Any] = []
        if not existing["email"] and email:
            updates.extend(["email = ?", "email_norm = ?"])
            params.extend([email.strip(), email_n])
        if not existing["phone"] and phone:
            updates.extend(["phone = ?", "phone_norm = ?"])
            params.extend([phone.strip(), phone_n])
        if not existing["company_or_venue"] and company_or_venue:
            updates.append("company_or_venue = ?")
            params.append(company_or_venue.strip())
        if updates:
            updates.append("updated_at = ?")
            params.append(now_iso)
            params.append(existing["id"])
            conn.execute(f"UPDATE contacts SET {', '.join(updates)} WHERE id = ?", params)
        return int(existing["id"]), True

    cur = conn.execute(
        """INSERT INTO contacts (full_name, email, email_norm, phone, phone_norm, company_or_venue, lead_source, private_notes, created_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, '', ?, ?)""",
        (full_name.strip(), email.strip(), email_n, phone.strip(), phone_n, company_or_venue.strip(), lead_source, now_iso, now_iso),
    )
    return int(cur.lastrowid), False


def _validate_contact_basics(data: Dict[str, Any]) -> Tuple[str, str, str]:
    name = str(data.get("customer_name") or data.get("full_name") or "").strip()
    email = str(data.get("customer_email") or data.get("email") or "").strip()
    phone = str(data.get("customer_phone") or data.get("phone") or "").strip()
    if len(name) < 2:
        raise ServiceError("Please provide your full name.")
    if not email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise ServiceError("Please provide a valid email address.")
    if len(normalize_phone(phone)) < 7:
        raise ServiceError("Please provide a valid phone number.")
    return name, email, phone


def serialize_booking_for_owner(conn, booking_id: int, tz_name: str) -> Dict[str, Any]:
    row = conn.execute(
        """SELECT b.*, c.full_name AS customer_name, c.email AS customer_email, c.phone AS customer_phone,
                  c.company_or_venue AS customer_company, c.private_notes AS contact_private_notes,
                  d.full_name AS assigned_driver_name, d.phone AS assigned_driver_phone,
                  o.full_name AS owner_resource_name
           FROM bookings b
           JOIN contacts c ON c.id = b.contact_id
           LEFT JOIN users d ON d.id = b.assigned_driver_id
           JOIN users o ON o.id = b.owner_resource_id
           WHERE b.id = ?""",
        (booking_id,),
    ).fetchone()
    if not row:
        raise ServiceError("Booking not found.", 404)
    b = dict(row)
    b["stops"] = json.loads(b.pop("stops_json", "[]") or "[]")
    b["quote_reviewed"] = bool(b["quote_reviewed"])
    b["driver_live_tracking_enabled"] = bool(b["driver_live_tracking_enabled"])
    b["primary_start_local"] = format_local_display(b["primary_start_at"], tz_name)
    b["primary_end_local"] = format_local_display(b["primary_end_at"], tz_name)
    start_d, start_t = split_local_date_time(b["primary_start_at"], tz_name)
    end_d, end_t = split_local_date_time(b["primary_end_at"], tz_name)
    b["start_date_local"] = start_d
    b["start_time_local"] = start_t
    b["end_date_local"] = end_d
    b["end_time_local"] = end_t
    b["portal_url"] = f"/booking/{b['customer_portal_token']}"

    legs_rows = conn.execute(
        """SELECT bl.*, u.full_name AS assigned_user_name
           FROM booking_legs bl JOIN users u ON u.id = bl.assigned_user_id
           WHERE bl.booking_id = ? ORDER BY bl.start_at ASC""",
        (booking_id,),
    ).fetchall()
    b["legs"] = [
        {
            **dict(l),
            "start_local": format_local_display(l["start_at"], tz_name),
            "end_local": format_local_display(l["end_at"], tz_name),
            "blocked_start_local": format_local_display(l["blocked_start_at"], tz_name),
            "blocked_end_local": format_local_display(l["blocked_end_at"], tz_name),
            "start_date_local": split_local_date_time(l["start_at"], tz_name)[0],
            "start_time_local": split_local_date_time(l["start_at"], tz_name)[1],
        }
        for l in legs_rows
    ]

    b["line_items"] = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM quote_line_items WHERE booking_id = ? ORDER BY sort_order ASC, id ASC",
            (booking_id,),
        ).fetchall()
    ]
    b["payments"] = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM payments WHERE booking_id = ? ORDER BY created_at DESC",
            (booking_id,),
        ).fetchall()
    ]
    b["communications"] = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM communications WHERE booking_id = ? ORDER BY created_at DESC",
            (booking_id,),
        ).fetchall()
    ]
    b["audit_logs"] = [
        {**dict(r), "changes": json.loads(r["changes_json"] or "{}")}
        for r in conn.execute(
            "SELECT * FROM audit_logs WHERE entity_type = 'booking' AND entity_id = ? ORDER BY created_at DESC",
            (booking_id,),
        ).fetchall()
    ]
    settings = get_business_settings(conn)
    if b["booking_type"] == "ride":
        b["navigation"] = build_navigation_links(b["pickup_address"], b["dropoff_address"], b["stops"])
        b["imessage_dispatch"] = build_driver_imessage_dispatch(b, settings["phone_car"], tz_name)
    else:
        b["navigation"] = build_navigation_links("", b["venue_address"] or b["venue_name"], [])
        b["imessage_dispatch"] = None
    b["google_calendar_link"] = build_google_calendar_web_link(b, b["legs"], settings["company_name"])

    # Proactive conflict preview for non-confirmed bookings (and validation for confirmed)
    b["conflicts"] = find_schedule_conflicts(conn, b["legs"], exclude_booking_id=booking_id, tz_name=tz_name)
    return b


def serialize_booking_for_driver(conn, booking_id: int, driver_user_id: int, tz_name: str) -> Dict[str, Any]:
    """Strictly scoped driver view: ONLY their assigned rides and required trip/passenger info."""
    row = conn.execute(
        """SELECT b.id, b.reference_code, b.booking_type, b.status, b.assigned_driver_id,
                  b.ride_service_type, b.trip_type, b.pickup_address, b.dropoff_address,
                  b.stops_json, b.flight_number, b.airport_terminal, b.passengers, b.luggage,
                  b.estimated_duration_min, b.special_instructions, b.primary_start_at, b.primary_end_at,
                  b.driver_live_tracking_enabled, b.driver_last_lat, b.driver_last_lng, b.driver_last_ping_at,
                  c.full_name AS customer_name, c.phone AS customer_phone
           FROM bookings b
           JOIN contacts c ON c.id = b.contact_id
           WHERE b.id = ?""",
        (booking_id,),
    ).fetchone()
    if not row:
        raise ServiceError("Booking not found.", 404)
    if row["booking_type"] != "ride" or row["assigned_driver_id"] != driver_user_id:
        raise ServiceError("Access denied: drivers can only access their own assigned rides.", 403)
    b = dict(row)
    b["stops"] = json.loads(b.pop("stops_json", "[]") or "[]")
    b["driver_live_tracking_enabled"] = bool(b["driver_live_tracking_enabled"])
    b["primary_start_local"] = format_local_display(b["primary_start_at"], tz_name)
    b["primary_end_local"] = format_local_display(b["primary_end_at"], tz_name)
    b["navigation"] = build_navigation_links(b["pickup_address"], b["dropoff_address"], b["stops"])
    legs_rows = conn.execute(
        "SELECT id, leg_type, pickup_address, dropoff_address, start_at, end_at, buffer_before_min, buffer_after_min FROM booking_legs WHERE booking_id = ? ORDER BY start_at ASC",
        (booking_id,),
    ).fetchall()
    b["legs"] = [
        {
            **dict(l),
            "start_local": format_local_display(l["start_at"], tz_name),
            "end_local": format_local_display(l["end_at"], tz_name),
        }
        for l in legs_rows
    ]
    return b


def serialize_booking_for_customer_token(conn, token: str) -> Dict[str, Any]:
    """Strictly scoped customer portal view: ONLY the booking matching this secure token."""
    settings = get_business_settings(conn)
    tz_name = settings["timezone"]
    row = conn.execute(
        """SELECT b.id, b.reference_code, b.booking_type, b.status, b.payment_status,
                  b.ride_service_type, b.trip_type, b.pickup_address, b.dropoff_address,
                  b.stops_json, b.flight_number, b.airport_terminal, b.passengers, b.luggage,
                  b.special_instructions, b.music_event_type, b.venue_name, b.venue_address,
                  b.instrument_requested, b.music_style, b.budget_range, b.production_backline_notes,
                  b.quote_notes, b.quote_sent_at, b.subtotal_cents, b.discount_cents,
                  b.total_cents, b.deposit_cents, b.amount_paid_cents, b.balance_due_cents,
                  b.primary_start_at, b.primary_end_at, b.created_at,
                  b.driver_live_tracking_enabled, b.driver_last_lat, b.driver_last_lng, b.driver_last_ping_at,
                  c.full_name AS customer_name
           FROM bookings b
           JOIN contacts c ON c.id = b.contact_id
           WHERE b.customer_portal_token = ?""",
        (token,),
    ).fetchone()
    if not row:
        raise ServiceError("Booking link is invalid or expired.", 404)
    b = dict(row)
    b["stops"] = json.loads(b.pop("stops_json", "[]") or "[]")
    b["primary_start_local"] = format_local_display(b["primary_start_at"], tz_name)
    b["primary_end_local"] = format_local_display(b["primary_end_at"], tz_name)
    # Only expose driver live coordinates if ride is actively in_progress AND driver consented/enabled it
    if not (b["status"] == "in_progress" and b["driver_live_tracking_enabled"]):
        b["driver_live_tracking_enabled"] = False
        b["driver_last_lat"] = None
        b["driver_last_lng"] = None
        b["driver_last_ping_at"] = None
    else:
        b["driver_live_tracking_enabled"] = True

    legs_rows = conn.execute(
        "SELECT leg_type, pickup_address, dropoff_address, start_at, end_at FROM booking_legs WHERE booking_id = ? ORDER BY start_at ASC",
        (b["id"],),
    ).fetchall()
    b["legs"] = [
        {
            **dict(l),
            "start_local": format_local_display(l["start_at"], tz_name),
            "end_local": format_local_display(l["end_at"], tz_name),
        }
        for l in legs_rows
    ]
    b["line_items"] = [
        dict(r)
        for r in conn.execute(
            "SELECT category, description, quantity, unit_price_cents, total_cents FROM quote_line_items WHERE booking_id = ? ORDER BY sort_order ASC, id ASC",
            (b["id"],),
        ).fetchall()
    ]
    b["payments"] = [
        dict(r)
        for r in conn.execute(
            "SELECT payment_type, provider, status, amount_cents, created_at FROM payments WHERE booking_id = ? AND status IN ('succeeded', 'refunded') ORDER BY created_at DESC",
            (b["id"],),
        ).fetchall()
    ]
    b["brand"] = {
        "company_name": settings["company_name"],
        "artist_name": settings["artist_name"],
        "logo_light_url": settings["logo_light_url"],
        "logo_dark_url": settings["logo_dark_url"],
        "phone": settings["phone_car"] if b["booking_type"] == "ride" else settings["phone_music"],
        "email": settings["email_car"] if b["booking_type"] == "ride" else settings["email_music"],
        "timezone": tz_name,
    }
    b["stripe_connected"] = bool(Settings.integration_status()["stripe"]["connected"])
    return b


def create_public_ride_request(conn, data: Dict[str, Any], base_url: Optional[str] = None) -> Dict[str, Any]:
    origin = (base_url or Settings.APP_BASE_URL).rstrip("/")
    name, email, phone = _validate_contact_basics(data)
    settings = get_business_settings(conn)
    tz_name = settings["timezone"]
    owner_id = get_owner_id(conn)

    idempotency_key = (str(data.get("idempotency_key") or "").strip()) or None
    if idempotency_key:
        existing = conn.execute(
            "SELECT id, reference_code, status, customer_portal_token FROM bookings WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing:
            return {
                "duplicate_prevented": True,
                "booking_id": existing["id"],
                "reference_code": existing["reference_code"],
                "status": existing["status"],
                "portal_token": existing["customer_portal_token"],
                "portal_url": f"/booking/{existing['customer_portal_token']}",
                "next_steps": "Your request was already received. Use your secure status link to track your quote and reservation.",
            }

    service_type = str(data.get("ride_service_type") or "point_to_point").strip()
    if service_type not in RIDE_SERVICE_TYPES:
        raise ServiceError("Invalid ride service type.")
    trip_type = str(data.get("trip_type") or "one_way").strip()
    if trip_type not in ("one_way", "round_trip"):
        raise ServiceError("Trip type must be one_way or round_trip.")

    pickup = str(data.get("pickup_address") or "").strip()
    dropoff = str(data.get("dropoff_address") or "").strip()
    if len(pickup) < 3 or len(dropoff) < 3:
        raise ServiceError("Pickup and drop-off addresses are required.")

    flight_number = str(data.get("flight_number") or "").strip()
    airport_terminal = str(data.get("airport_terminal") or "").strip()
    if service_type == "airport_transfer" and not flight_number:
        raise ServiceError("Flight number is required for airport transfers.")

    passengers = max(1, min(20, int(data.get("passengers") or 1)))
    luggage = max(0, min(30, int(data.get("luggage") or 0)))
    stops_raw = data.get("stops") or []
    if isinstance(stops_raw, str):
        stops = [s.strip() for s in stops_raw.splitlines() if s.strip()]
    else:
        stops = [str(s).strip() for s in stops_raw if str(s).strip()]

    special_instructions = str(data.get("special_instructions") or "").strip()
    lead_source = str(data.get("lead_source") or "public_web").strip()

    try:
        outbound_start_utc = parse_local_to_utc_iso(str(data.get("pickup_date") or ""), str(data.get("pickup_time") or ""), tz_name)
    except ValueError as e:
        raise ServiceError(f"Invalid pickup date or time: {e}")

    return_start_utc = None
    if trip_type == "round_trip":
        try:
            return_start_utc = parse_local_to_utc_iso(str(data.get("return_date") or ""), str(data.get("return_time") or ""), tz_name)
        except ValueError as e:
            raise ServiceError(f"Invalid return date or time: {e}")

    est_dur = int(data.get("estimated_duration_min") or (180 if service_type == "hourly_chauffeur" else settings["default_ride_duration_min"]))
    buf_min = int(settings["default_ride_buffer_min"])

    try:
        legs = compute_ride_legs(
            pickup_address=pickup,
            dropoff_address=dropoff,
            outbound_start_utc=outbound_start_utc,
            estimated_duration_min=est_dur,
            buffer_min=buf_min,
            assigned_user_id=owner_id,
            trip_type=trip_type,
            return_start_utc=return_start_utc,
        )
    except ValueError as e:
        raise ServiceError(str(e))

    # Optional Maps lookup if configured
    maps_res = estimate_route_maps(pickup, dropoff)
    est_miles = float(maps_res["estimated_distance_miles"] or 0)
    if maps_res.get("estimated_duration_min") and service_type != "hourly_chauffeur":
        est_dur = int(maps_res["estimated_duration_min"])
        legs = compute_ride_legs(
            pickup_address=pickup,
            dropoff_address=dropoff,
            outbound_start_utc=outbound_start_utc,
            estimated_duration_min=est_dur,
            buffer_min=buf_min,
            assigned_user_id=owner_id,
            trip_type=trip_type,
            return_start_utc=return_start_utc,
        )

    conn.execute("BEGIN IMMEDIATE")
    try:
        contact_id, _ = find_or_create_contact(
            conn,
            full_name=name,
            email=email,
            phone=phone,
            company_or_venue=str(data.get("company_or_venue") or ""),
            lead_source=lead_source,
        )
        ref_code = generate_reference_code(conn, "ride")
        portal_token = generate_token(24)
        now_iso = utc_now_iso()

        # Instant confirmation ONLY if enabled in settings AND there are zero schedule conflicts
        initial_status = "new_request"
        if settings["instant_ride_confirmation"]:
            conflicts = find_schedule_conflicts(conn, legs, tz_name=tz_name)
            if not conflicts:
                initial_status = "confirmed"

        cur = conn.execute(
            """INSERT INTO bookings (
                reference_code, booking_type, contact_id, status, payment_status,
                assigned_driver_id, owner_resource_id, customer_portal_token, idempotency_key, lead_source,
                ride_service_type, trip_type, pickup_address, dropoff_address, stops_json,
                flight_number, airport_terminal, passengers, luggage, estimated_duration_min,
                estimated_distance_miles, special_instructions,
                primary_start_at, primary_end_at, gcal_sync_status, internal_notes, created_at, updated_at
            ) VALUES (?, 'ride', ?, ?, 'unpaid', NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'not_connected', '', ?, ?)""",
            (
                ref_code,
                contact_id,
                initial_status,
                owner_id,
                portal_token,
                idempotency_key,
                lead_source,
                service_type,
                trip_type,
                pickup,
                dropoff,
                json.dumps(stops),
                flight_number,
                airport_terminal,
                passengers,
                luggage,
                est_dur,
                est_miles,
                special_instructions,
                legs[0]["start_at"],
                legs[-1]["end_at"],
                now_iso,
                now_iso,
            ),
        )
        booking_id = int(cur.lastrowid)
        replace_booking_legs(conn, booking_id, legs)

        # Auto-create follow-up task for owner review
        conn.execute(
            """INSERT INTO follow_up_tasks (booking_id, contact_id, title, due_at, status, priority, assigned_user_id, created_at)
               VALUES (?, ?, ?, ?, 'open', 'high', ?, ?)""",
            (
                booking_id,
                contact_id,
                f"Review & quote ride request {ref_code} ({name})",
                format_utc_iso(utc_now() + timedelta(hours=2)),
                owner_id,
                now_iso,
            ),
        )

        # Attempt customer email + driver reservation SMS alert to configured dispatch number (516-673-3557)
        email_res = send_email_notification(
            email,
            f"Ride Request Received — {ref_code}",
            f"Thank you {name}. Your ride request {ref_code} was received. View status: {origin}/booking/{portal_token}",
        )
        conn.execute(
            """INSERT INTO communications (booking_id, contact_id, channel, direction, subject, body, delivery_status, provider_message_id, created_at)
               VALUES (?, ?, 'email', 'outbound', ?, ?, ?, ?, ?)""",
            (
                booking_id,
                contact_id,
                f"Ride Request Received — {ref_code}",
                f"Request {ref_code} received. Secure status link: /booking/{portal_token}. ({email_res['detail']})",
                email_res["delivery_status"],
                email_res["provider_message_id"],
                now_iso,
            ),
        )
        dispatch_sms_body = (
            f"{settings['company_name']} Ride Reserve {ref_code}: {name} ({phone}) | "
            f"{format_local_display(legs[0]['start_at'], tz_name)} | {pickup} -> {dropoff}"
            + (f" | Flight {flight_number}" if flight_number else "")
        )
        sms_res = send_sms_notification(settings["phone_car"], dispatch_sms_body)
        conn.execute(
            """INSERT INTO communications (booking_id, contact_id, channel, direction, subject, body, delivery_status, provider_message_id, created_at)
               VALUES (?, ?, 'sms', 'outbound', ?, ?, ?, ?, ?)""",
            (
                booking_id,
                contact_id,
                f"Driver Reserve Alert to {settings['phone_car']} — {ref_code}",
                f"{dispatch_sms_body} ({sms_res['detail']})",
                sms_res["delivery_status"],
                sms_res["provider_message_id"],
                now_iso,
            ),
        )

        if initial_status == "confirmed":
            gcal_res = sync_google_calendar_event(
                {"reference_code": ref_code, "booking_type": "ride", "status": initial_status, "customer_name": name, "pickup_address": pickup, "primary_start_at": legs[0]["start_at"], "primary_end_at": legs[-1]["end_at"]},
                legs,
                action="upsert",
            )
            conn.execute(
                "UPDATE bookings SET gcal_sync_status = ?, gcal_event_id = ? WHERE id = ?",
                (gcal_res["gcal_sync_status"], gcal_res["gcal_event_id"], booking_id),
            )

        log_audit(conn, "booking", booking_id, "public_ride_submitted", None, f"Customer ({name})", {"reference_code": ref_code, "status": initial_status, "trip_type": trip_type})
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

    next_steps = (
        "Your ride has been instantly confirmed. Save your secure link below to review details."
        if initial_status == "confirmed"
        else "Our dispatch team will review your itinerary, verify availability, and prepare a tailored quote. Bookmark your secure link below to check status and view your quote."
    )
    return {
        "duplicate_prevented": False,
        "booking_id": booking_id,
        "reference_code": ref_code,
        "status": initial_status,
        "portal_token": portal_token,
        "portal_url": f"/booking/{portal_token}",
        "next_steps": next_steps,
        "notification_status": email_res["delivery_status"],
    }


def create_public_music_request(conn, data: Dict[str, Any], base_url: Optional[str] = None) -> Dict[str, Any]:
    origin = (base_url or Settings.APP_BASE_URL).rstrip("/")
    name, email, phone = _validate_contact_basics(data)
    settings = get_business_settings(conn)
    tz_name = settings["timezone"]
    owner_id = get_owner_id(conn)

    idempotency_key = (str(data.get("idempotency_key") or "").strip()) or None
    if idempotency_key:
        existing = conn.execute(
            "SELECT id, reference_code, status, customer_portal_token FROM bookings WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing:
            return {
                "duplicate_prevented": True,
                "booking_id": existing["id"],
                "reference_code": existing["reference_code"],
                "status": existing["status"],
                "portal_token": existing["customer_portal_token"],
                "portal_url": f"/booking/{existing['customer_portal_token']}",
                "next_steps": "Your music booking inquiry was already received. Use your secure link to view status.",
            }

    event_type = str(data.get("music_event_type") or "live_performance").strip()
    if event_type not in MUSIC_EVENT_TYPES:
        raise ServiceError("Invalid music event type.")
    instrument = str(data.get("instrument_requested") or "").strip()
    if instrument not in INSTRUMENTS:
        raise ServiceError("Please choose an instrument (keyboards, bass_guitar, lead_guitar, drums, or multi_instrument).")

    venue_name = str(data.get("venue_name") or "").strip()
    venue_address = str(data.get("venue_address") or "").strip()
    if len(venue_name) < 2:
        raise ServiceError("Please provide the venue or event location.")

    try:
        start_utc = parse_local_to_utc_iso(str(data.get("event_date") or ""), str(data.get("start_time") or ""), tz_name)
        end_utc = parse_local_to_utc_iso(str(data.get("event_date") or ""), str(data.get("end_time") or ""), tz_name)
    except ValueError as e:
        raise ServiceError(f"Invalid event date or time: {e}")

    t_before = int(settings["default_music_travel_min"])
    setup_m = int(settings["default_music_setup_min"])
    sc_m = int(settings["default_music_soundcheck_min"])
    lo_m = int(settings["default_music_loadout_min"])
    t_after = int(settings["default_music_travel_min"])

    try:
        legs = compute_music_leg(
            venue_name=venue_name,
            venue_address=venue_address or venue_name,
            start_utc=start_utc,
            end_utc=end_utc,
            travel_before_min=t_before,
            setup_min=setup_m,
            soundcheck_min=sc_m,
            loadout_min=lo_m,
            travel_after_min=t_after,
            owner_user_id=owner_id,
        )
    except ValueError as e:
        raise ServiceError(str(e))

    music_style = str(data.get("music_style") or "").strip()
    budget_range = str(data.get("budget_range") or "").strip()
    backline = str(data.get("production_backline_notes") or "").strip()
    lead_source = str(data.get("lead_source") or "artist_epk").strip()

    conn.execute("BEGIN IMMEDIATE")
    try:
        contact_id, _ = find_or_create_contact(
            conn,
            full_name=name,
            email=email,
            phone=phone,
            company_or_venue=str(data.get("company_or_venue") or venue_name),
            lead_source=lead_source,
        )
        ref_code = generate_reference_code(conn, "music")
        portal_token = generate_token(24)
        now_iso = utc_now_iso()

        cur = conn.execute(
            """INSERT INTO bookings (
                reference_code, booking_type, contact_id, status, payment_status,
                assigned_driver_id, owner_resource_id, customer_portal_token, idempotency_key, lead_source,
                music_event_type, venue_name, venue_address, instrument_requested,
                music_style, budget_range, production_backline_notes,
                travel_before_min, setup_min, soundcheck_min, loadout_min, travel_after_min,
                primary_start_at, primary_end_at, gcal_sync_status, internal_notes, created_at, updated_at
            ) VALUES (?, 'music', ?, 'new_inquiry', 'unpaid', NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'not_connected', '', ?, ?)""",
            (
                ref_code,
                contact_id,
                owner_id,
                portal_token,
                idempotency_key,
                lead_source,
                event_type,
                venue_name,
                venue_address or venue_name,
                instrument,
                music_style,
                budget_range,
                backline,
                t_before,
                setup_m,
                sc_m,
                lo_m,
                t_after,
                legs[0]["start_at"],
                legs[0]["end_at"],
                now_iso,
                now_iso,
            ),
        )
        booking_id = int(cur.lastrowid)
        replace_booking_legs(conn, booking_id, legs)

        conn.execute(
            """INSERT INTO follow_up_tasks (booking_id, contact_id, title, due_at, status, priority, assigned_user_id, created_at)
               VALUES (?, ?, ?, ?, 'open', 'high', ?, ?)""",
            (
                booking_id,
                contact_id,
                f"Review & quote music inquiry {ref_code} — {instrument.replace('_', ' ').title()} ({name})",
                format_utc_iso(utc_now() + timedelta(hours=4)),
                owner_id,
                now_iso,
            ),
        )

        email_res = send_email_notification(
            email,
            f"Music Booking Inquiry Received — {ref_code}",
            f"Thank you {name}. Your music booking inquiry {ref_code} for {instrument.replace('_', ' ')} at {venue_name} was received. View status: {origin}/booking/{portal_token}",
        )
        conn.execute(
            """INSERT INTO communications (booking_id, contact_id, channel, direction, subject, body, delivery_status, provider_message_id, created_at)
               VALUES (?, ?, 'email', 'outbound', ?, ?, ?, ?, ?)""",
            (
                booking_id,
                contact_id,
                f"Music Inquiry Received — {ref_code}",
                f"Inquiry {ref_code} received. Secure link: /booking/{portal_token}. ({email_res['detail']})",
                email_res["delivery_status"],
                email_res["provider_message_id"],
                now_iso,
            ),
        )
        log_audit(conn, "booking", booking_id, "public_music_submitted", None, f"Client ({name})", {"reference_code": ref_code, "instrument": instrument, "venue": venue_name})
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

    return {
        "duplicate_prevented": False,
        "booking_id": booking_id,
        "reference_code": ref_code,
        "status": "new_inquiry",
        "portal_token": portal_token,
        "portal_url": f"/booking/{portal_token}",
        "next_steps": "Your performance inquiry has been logged. We will confirm availability (including soundcheck & travel windows) and send your custom quote via your secure link.",
        "notification_status": email_res["delivery_status"],
    }


def _recompute_booking_legs_from_row(conn, booking_row, tz_name: str, overrides: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    overrides = overrides or {}
    btype = booking_row["booking_type"]
    owner_id = int(booking_row["owner_resource_id"])
    settings = get_business_settings(conn)

    if btype == "ride":
        assigned_uid = int(overrides.get("assigned_driver_id") or booking_row["assigned_driver_id"] or owner_id)
        pickup = overrides.get("pickup_address", booking_row["pickup_address"])
        dropoff = overrides.get("dropoff_address", booking_row["dropoff_address"])
        est_dur = int(overrides.get("estimated_duration_min", booking_row["estimated_duration_min"] or settings["default_ride_duration_min"]))
        buf_min = int(overrides.get("buffer_min", settings["default_ride_buffer_min"]))
        trip_type = overrides.get("trip_type", booking_row["trip_type"] or "one_way")

        if "pickup_date" in overrides and "pickup_time" in overrides:
            out_utc = parse_local_to_utc_iso(overrides["pickup_date"], overrides["pickup_time"], tz_name)
        elif "primary_start_at" in overrides:
            out_utc = format_utc_iso(parse_iso_utc(overrides["primary_start_at"]))
        else:
            existing_out = conn.execute(
                "SELECT start_at FROM booking_legs WHERE booking_id = ? AND leg_type = 'outbound' LIMIT 1",
                (booking_row["id"],),
            ).fetchone()
            out_utc = existing_out["start_at"] if existing_out else booking_row["primary_start_at"]

        ret_utc = None
        if trip_type == "round_trip":
            if "return_date" in overrides and "return_time" in overrides:
                ret_utc = parse_local_to_utc_iso(overrides["return_date"], overrides["return_time"], tz_name)
            elif "return_start_at" in overrides:
                ret_utc = format_utc_iso(parse_iso_utc(overrides["return_start_at"]))
            else:
                existing_ret = conn.execute(
                    "SELECT start_at FROM booking_legs WHERE booking_id = ? AND leg_type = 'return' LIMIT 1",
                    (booking_row["id"],),
                ).fetchone()
                ret_utc = existing_ret["start_at"] if existing_ret else None

        return compute_ride_legs(
            pickup_address=pickup,
            dropoff_address=dropoff,
            outbound_start_utc=out_utc,
            estimated_duration_min=est_dur,
            buffer_min=buf_min,
            assigned_user_id=assigned_uid,
            trip_type=trip_type,
            return_start_utc=ret_utc,
        )
    else:
        venue_name = overrides.get("venue_name", booking_row["venue_name"])
        venue_addr = overrides.get("venue_address", booking_row["venue_address"])
        if "event_date" in overrides and "start_time" in overrides and "end_time" in overrides:
            s_utc = parse_local_to_utc_iso(overrides["event_date"], overrides["start_time"], tz_name)
            e_utc = parse_local_to_utc_iso(overrides["event_date"], overrides["end_time"], tz_name)
        else:
            s_utc = format_utc_iso(parse_iso_utc(overrides.get("primary_start_at", booking_row["primary_start_at"])))
            e_utc = format_utc_iso(parse_iso_utc(overrides.get("primary_end_at", booking_row["primary_end_at"])))

        return compute_music_leg(
            venue_name=venue_name,
            venue_address=venue_addr,
            start_utc=s_utc,
            end_utc=e_utc,
            travel_before_min=int(overrides.get("travel_before_min", booking_row["travel_before_min"] or 45)),
            setup_min=int(overrides.get("setup_min", booking_row["setup_min"] or 45)),
            soundcheck_min=int(overrides.get("soundcheck_min", booking_row["soundcheck_min"] or 30)),
            loadout_min=int(overrides.get("loadout_min", booking_row["loadout_min"] or 30)),
            travel_after_min=int(overrides.get("travel_after_min", booking_row["travel_after_min"] or 45)),
            owner_user_id=owner_id,
        )


def update_booking_owner(conn, booking_id: int, data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    """
    Owner update for status, driver assignment, internal notes, buffers, or rescheduling.
    Enforces atomic conflict blocking inside BEGIN IMMEDIATE whenever booking enters/stays in a confirmed state!
    """
    settings = get_business_settings(conn)
    tz_name = settings["timezone"]

    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        if not row:
            raise ServiceError("Booking not found.", 404)

        btype = row["booking_type"]
        valid_statuses = RIDE_STATUSES if btype == "ride" else MUSIC_STATUSES
        new_status = data.get("status", row["status"])
        if new_status not in valid_statuses:
            raise ServiceError(f"Invalid status '{new_status}' for {btype} pipeline.")

        new_payment_status = data.get("payment_status", row["payment_status"])
        if new_payment_status not in PAYMENT_STATUSES:
            raise ServiceError(f"Invalid payment status '{new_payment_status}'.")

        assigned_driver_id = row["assigned_driver_id"]
        if "assigned_driver_id" in data:
            val = data["assigned_driver_id"]
            if val in (None, "", 0, "0"):
                assigned_driver_id = None
            else:
                drv = conn.execute("SELECT id, role FROM users WHERE id = ? AND is_active = 1", (int(val),)).fetchone()
                if not drv:
                    raise ServiceError("Assigned driver user not found.")
                assigned_driver_id = int(drv["id"])

        # Recompute legs if driver, buffers, or schedule changed
        schedule_keys = {
            "assigned_driver_id",
            "pickup_date",
            "pickup_time",
            "return_date",
            "return_time",
            "event_date",
            "start_time",
            "end_time",
            "primary_start_at",
            "primary_end_at",
            "estimated_duration_min",
            "buffer_min",
            "travel_before_min",
            "setup_min",
            "soundcheck_min",
            "loadout_min",
            "travel_after_min",
            "trip_type",
        }
        leg_overrides = {k: data[k] for k in schedule_keys if k in data}
        if "assigned_driver_id" in data:
            leg_overrides["assigned_driver_id"] = assigned_driver_id

        try:
            candidate_legs = _recompute_booking_legs_from_row(conn, row, tz_name, leg_overrides)
        except ValueError as e:
            raise ServiceError(str(e), 400)

        # ATOMIC CONFLICT CHECK: block overlapping confirmed commitments for the same owner or assigned driver!
        if new_status in CONFIRMED_BLOCKING_STATUSES:
            conflicts = find_schedule_conflicts(conn, candidate_legs, exclude_booking_id=booking_id, tz_name=tz_name)
            if conflicts:
                raise ServiceError(
                    "Scheduling conflict detected — cannot confirm overlapping commitment for the same owner or assigned driver.",
                    409,
                    {"conflicts": conflicts},
                )

        now_iso = utc_now_iso()
        before_snapshot = {
            "status": row["status"],
            "payment_status": row["payment_status"],
            "assigned_driver_id": row["assigned_driver_id"],
            "primary_start_at": row["primary_start_at"],
            "primary_end_at": row["primary_end_at"],
            "internal_notes": row["internal_notes"],
        }

        internal_notes = data.get("internal_notes", row["internal_notes"])
        t_before = int(data.get("travel_before_min", row["travel_before_min"] or 45))
        setup_m = int(data.get("setup_min", row["setup_min"] or 45))
        sc_m = int(data.get("soundcheck_min", row["soundcheck_min"] or 30))
        lo_m = int(data.get("loadout_min", row["loadout_min"] or 30))
        t_after = int(data.get("travel_after_min", row["travel_after_min"] or 45))
        est_dur = int(data.get("estimated_duration_min", row["estimated_duration_min"] or 60))

        conn.execute(
            """UPDATE bookings SET
                status = ?, payment_status = ?, assigned_driver_id = ?,
                internal_notes = ?, estimated_duration_min = ?,
                travel_before_min = ?, setup_min = ?, soundcheck_min = ?,
                loadout_min = ?, travel_after_min = ?,
                primary_start_at = ?, primary_end_at = ?, updated_at = ?
               WHERE id = ?""",
            (
                new_status,
                new_payment_status,
                assigned_driver_id,
                internal_notes,
                est_dur,
                t_before,
                setup_m,
                sc_m,
                lo_m,
                t_after,
                candidate_legs[0]["start_at"],
                candidate_legs[-1]["end_at"],
                now_iso,
                booking_id,
            ),
        )
        replace_booking_legs(conn, booking_id, candidate_legs)

        # Google Calendar sync on confirmation, reschedule, or cancellation (never fakes 'synced' if disconnected)
        gcal_res = None
        if new_status in CONFIRMED_BLOCKING_STATUSES:
            contact = conn.execute("SELECT full_name FROM contacts WHERE id = ?", (row["contact_id"],)).fetchone()
            gcal_res = sync_google_calendar_event(
                {
                    **dict(row),
                    "status": new_status,
                    "customer_name": contact["full_name"] if contact else "",
                    "primary_start_at": candidate_legs[0]["start_at"],
                    "primary_end_at": candidate_legs[-1]["end_at"],
                },
                candidate_legs,
                action="upsert",
            )
            conn.execute(
                "UPDATE bookings SET gcal_sync_status = ?, gcal_event_id = ? WHERE id = ?",
                (gcal_res["gcal_sync_status"], gcal_res["gcal_event_id"], booking_id),
            )
        elif new_status in ("cancelled", "declined"):
            gcal_res = sync_google_calendar_event(dict(row), candidate_legs, action="cancel")
            conn.execute(
                "UPDATE bookings SET gcal_sync_status = ?, gcal_event_id = ? WHERE id = ?",
                (gcal_res["gcal_sync_status"], gcal_res["gcal_event_id"], booking_id),
            )

        after_snapshot = {
            "status": new_status,
            "payment_status": new_payment_status,
            "assigned_driver_id": assigned_driver_id,
            "primary_start_at": candidate_legs[0]["start_at"],
            "primary_end_at": candidate_legs[-1]["end_at"],
            "internal_notes": internal_notes,
        }
        diff = {
            k: {"before": before_snapshot[k], "after": after_snapshot[k]}
            for k in after_snapshot
            if before_snapshot[k] != after_snapshot[k]
        }
        action_name = "booking_rescheduled" if "primary_start_at" in diff else (
            f"status_changed_to_{new_status}" if "status" in diff else "booking_updated"
        )
        log_audit(conn, "booking", booking_id, action_name, actor["id"], actor["full_name"], diff)
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

    result = serialize_booking_for_owner(conn, booking_id, tz_name)
    if gcal_res:
        result["gcal_sync_detail"] = gcal_res["detail"]
    return result


def save_quote(conn, booking_id: int, data: Dict[str, Any], actor: Dict[str, Any]) -> Dict[str, Any]:
    """Save line-item quote, calculate totals & balance, optionally send quote (honest provider status)."""
    settings = get_business_settings(conn)
    tz_name = settings["timezone"]
    items = data.get("line_items") or []
    if not isinstance(items, list) or len(items) == 0:
        raise ServiceError("Please add at least one quote line item.")

    valid_cats = {"base", "hourly", "tolls", "parking", "extra", "discount"}
    subtotal = 0
    discount = 0
    normalized_items = []
    for idx, it in enumerate(items):
        cat = str(it.get("category") or "base").strip()
        if cat not in valid_cats:
            raise ServiceError(f"Invalid line item category: {cat}")
        desc = str(it.get("description") or "").strip()
        if not desc:
            raise ServiceError("Each quote line item must have a description.")
        qty = float(it.get("quantity") if it.get("quantity") is not None else 1)
        unit_cents = int(round(float(it.get("unit_price_cents") or 0)))
        line_total = int(round(qty * unit_cents))
        if cat == "discount":
            line_total = -abs(line_total)
            discount += abs(line_total)
        else:
            subtotal += line_total
        normalized_items.append((cat, desc, qty, unit_cents, line_total, idx))

    total_cents = max(0, subtotal - discount)
    deposit_cents = max(0, min(total_cents, int(round(float(data.get("deposit_cents") or 0)))))
    quote_notes = str(data.get("quote_notes") or "").strip()
    send_to_customer = bool(data.get("send_to_customer", False))
    owner_reviewed = bool(data.get("quote_reviewed", True))

    if send_to_customer and not owner_reviewed:
        raise ServiceError("Owner must review and approve the final total before sending the quote.")

    now_iso = utc_now_iso()
    comm_result = None
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(
            """SELECT b.*, c.full_name AS customer_name, c.email AS customer_email
               FROM bookings b JOIN contacts c ON c.id = b.contact_id WHERE b.id = ?""",
            (booking_id,),
        ).fetchone()
        if not row:
            raise ServiceError("Booking not found.", 404)

        amount_paid = int(row["amount_paid_cents"] or 0)
        balance_due = max(0, total_cents - amount_paid)
        payment_status = row["payment_status"]
        if amount_paid >= total_cents and total_cents > 0:
            payment_status = "paid"
        elif amount_paid > 0:
            payment_status = "deposit_paid" if (deposit_cents > 0 and amount_paid >= deposit_cents) else "partially_paid"
        elif deposit_cents > 0:
            payment_status = "deposit_due"
        else:
            payment_status = "unpaid"

        new_status = row["status"]
        quote_sent_at = row["quote_sent_at"]
        if send_to_customer:
            if row["status"] in ("new_request", "new_inquiry"):
                new_status = "quoted"
            quote_sent_at = now_iso

        conn.execute("DELETE FROM quote_line_items WHERE booking_id = ?", (booking_id,))
        for cat, desc, qty, unit_cents, line_total, idx in normalized_items:
            conn.execute(
                """INSERT INTO quote_line_items (booking_id, category, description, quantity, unit_price_cents, total_cents, sort_order)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (booking_id, cat, desc, qty, unit_cents, line_total, idx),
            )

        conn.execute(
            """UPDATE bookings SET
                status = ?, payment_status = ?, quote_notes = ?, quote_reviewed = ?, quote_sent_at = ?,
                subtotal_cents = ?, discount_cents = ?, total_cents = ?, deposit_cents = ?,
                balance_due_cents = ?, updated_at = ?
               WHERE id = ?""",
            (
                new_status,
                payment_status,
                quote_notes,
                1 if owner_reviewed else 0,
                quote_sent_at,
                subtotal,
                discount,
                total_cents,
                deposit_cents,
                balance_due,
                now_iso,
                booking_id,
            ),
        )

        if send_to_customer:
            portal_link = f"{Settings.APP_BASE_URL}/booking/{row['customer_portal_token']}"
            body = (
                f"Hello {row['customer_name']},\n\n"
                f"Your quote for {row['reference_code']} is ready.\n"
                f"Total: ${total_cents / 100:,.2f} | Deposit: ${deposit_cents / 100:,.2f}\n"
                f"Review your quote and invoice here: {portal_link}\n\n"
                f"Notes: {quote_notes or 'Thank you for choosing ' + settings['company_name'] + '.'}"
            )
            comm_result = send_email_notification(
                row["customer_email"],
                f"Your Quote is Ready — {row['reference_code']}",
                body,
            )
            conn.execute(
                """INSERT INTO communications (booking_id, contact_id, channel, direction, subject, body, delivery_status, provider_message_id, created_by_user_id, created_at)
                   VALUES (?, ?, 'email', 'outbound', ?, ?, ?, ?, ?, ?)""",
                (
                    booking_id,
                    row["contact_id"],
                    f"Quote Ready — {row['reference_code']}",
                    body,
                    comm_result["delivery_status"],
                    comm_result["provider_message_id"],
                    actor["id"],
                    now_iso,
                ),
            )

        log_audit(
            conn,
            "booking",
            booking_id,
            "quote_sent" if send_to_customer else "quote_saved",
            actor["id"],
            actor["full_name"],
            {
                "subtotal_cents": subtotal,
                "discount_cents": discount,
                "total_cents": total_cents,
                "deposit_cents": deposit_cents,
                "status": new_status,
                "email_delivery": comm_result["delivery_status"] if comm_result else "not_sent",
            },
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

    res = serialize_booking_for_owner(conn, booking_id, tz_name)
    if comm_result:
        res["delivery_feedback"] = comm_result
    return res


def record_payment(conn, booking_id: int, data: Dict[str, Any], actor: Optional[Dict[str, Any]], provider: str = "manual") -> Dict[str, Any]:
    """
    Record a manual payment OR initiate a Stripe Checkout session.
    CRITICAL: Never marks a Stripe payment as 'succeeded' without a verified webhook or live confirmation!
    """
    settings = get_business_settings(conn)
    tz_name = settings["timezone"]
    payment_type = str(data.get("payment_type") or "deposit").strip()
    if payment_type not in ("deposit", "balance", "full", "refund"):
        raise ServiceError("Invalid payment type.")
    amount_cents = int(round(float(data.get("amount_cents") or 0)))
    if amount_cents <= 0:
        raise ServiceError("Payment amount must be greater than zero.")

    row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if not row:
        raise ServiceError("Booking not found.", 404)

    now_iso = utc_now_iso()
    if provider == "stripe":
        portal_url = f"{Settings.APP_BASE_URL}/booking/{row['customer_portal_token']}"
        stripe_res = create_stripe_checkout_session(
            dict(row),
            amount_cents,
            payment_type,
            success_url=f"{portal_url}?payment=pending_verification",
            cancel_url=f"{portal_url}?payment=cancelled",
        )
        # Log honest attempt (provider_disconnected or pending — NEVER succeeded!)
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                """INSERT INTO payments (booking_id, payment_type, provider, status, amount_cents, provider_reference, notes, recorded_by_user_id, created_at)
                   VALUES (?, ?, 'stripe', ?, ?, ?, ?, ?, ?)""",
                (
                    booking_id,
                    payment_type,
                    stripe_res["status"],
                    amount_cents,
                    stripe_res.get("session_id", ""),
                    stripe_res["detail"],
                    actor["id"] if actor else None,
                    now_iso,
                ),
            )
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        return {
            "provider_connected": stripe_res["provider_connected"],
            "status": stripe_res["status"],
            "checkout_url": stripe_res.get("checkout_url"),
            "detail": stripe_res["detail"],
        }

    # Manual payment recording by owner
    ref = str(data.get("provider_reference") or "").strip() or f"MANUAL-{utc_now().strftime('%Y%m%d%H%M')}"
    notes = str(data.get("notes") or "Manual payment recorded by owner").strip()
    conn.execute("BEGIN IMMEDIATE")
    try:
        signed_delta = -amount_cents if payment_type == "refund" else amount_cents
        pay_status = "refunded" if payment_type == "refund" else "succeeded"
        conn.execute(
            """INSERT INTO payments (booking_id, payment_type, provider, status, amount_cents, provider_reference, notes, recorded_by_user_id, created_at)
               VALUES (?, ?, 'manual', ?, ?, ?, ?, ?, ?)""",
            (booking_id, payment_type, pay_status, amount_cents, ref, notes, actor["id"] if actor else None, now_iso),
        )
        new_paid = max(0, int(row["amount_paid_cents"] or 0) + signed_delta)
        total_cents = int(row["total_cents"] or 0)
        deposit_cents = int(row["deposit_cents"] or 0)
        new_balance = max(0, total_cents - new_paid)

        if payment_type == "refund" and new_paid == 0:
            new_pstatus = "refunded"
        elif total_cents > 0 and new_paid >= total_cents:
            new_pstatus = "paid"
        elif new_paid > 0:
            new_pstatus = "deposit_paid" if (deposit_cents > 0 and new_paid >= deposit_cents) else "partially_paid"
        else:
            new_pstatus = "deposit_due" if deposit_cents > 0 else "unpaid"

        conn.execute(
            "UPDATE bookings SET amount_paid_cents = ?, balance_due_cents = ?, payment_status = ?, updated_at = ? WHERE id = ?",
            (new_paid, new_balance, new_pstatus, now_iso, booking_id),
        )
        log_audit(
            conn,
            "booking",
            booking_id,
            "manual_payment_recorded",
            actor["id"] if actor else None,
            actor["full_name"] if actor else "System",
            {"payment_type": payment_type, "amount_cents": amount_cents, "reference": ref, "payment_status": new_pstatus},
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return serialize_booking_for_owner(conn, booking_id, tz_name)


def process_stripe_webhook(conn, payload_bytes: bytes, sig_header: str) -> Dict[str, Any]:
    """Verify signed Stripe webhook & apply idempotent payment update via webhook_events."""
    webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        raise ServiceError("Stripe webhook secret is not configured on this server.", 503)
    if not verify_stripe_signature(payload_bytes, sig_header, webhook_secret):
        raise ServiceError("Invalid Stripe webhook signature.", 401)

    event = json.loads(payload_bytes.decode("utf-8"))
    event_id = str(event.get("id") or "").strip()
    event_type = str(event.get("type") or "").strip()
    if not event_id:
        raise ServiceError("Missing Stripe event id.", 400)

    now_iso = utc_now_iso()
    conn.execute("BEGIN IMMEDIATE")
    try:
        already = conn.execute("SELECT id FROM webhook_events WHERE event_id = ?", (event_id,)).fetchone()
        if already:
            conn.execute("COMMIT")
            return {"received": True, "duplicate_ignored": True, "event_id": event_id}

        conn.execute(
            "INSERT INTO webhook_events (provider, event_id, event_type, payload_json, processed_at) VALUES ('stripe', ?, ?, ?, ?)",
            (event_id, event_type, payload_bytes.decode("utf-8"), now_iso),
        )

        if event_type == "checkout.session.completed":
            obj = event.get("data", {}).get("object", {})
            meta = obj.get("metadata", {})
            booking_id = int(meta.get("booking_id") or 0)
            amount_total = int(obj.get("amount_total") or 0)
            payment_type = meta.get("payment_type") or "deposit"
            session_id = obj.get("id") or event_id

            if booking_id and amount_total > 0:
                row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
                if row:
                    conn.execute(
                        """INSERT INTO payments (booking_id, payment_type, provider, status, amount_cents, provider_reference, notes, created_at)
                           VALUES (?, ?, 'stripe', 'succeeded', ?, ?, 'Verified via Stripe signed webhook', ?)""",
                        (booking_id, payment_type, amount_total, session_id, now_iso),
                    )
                    new_paid = int(row["amount_paid_cents"] or 0) + amount_total
                    total_cents = int(row["total_cents"] or 0)
                    deposit_cents = int(row["deposit_cents"] or 0)
                    new_balance = max(0, total_cents - new_paid)
                    new_pstatus = (
                        "paid"
                        if (total_cents > 0 and new_paid >= total_cents)
                        else ("deposit_paid" if (deposit_cents > 0 and new_paid >= deposit_cents) else "partially_paid")
                    )
                    conn.execute(
                        "UPDATE bookings SET amount_paid_cents = ?, balance_due_cents = ?, payment_status = ?, updated_at = ? WHERE id = ?",
                        (new_paid, new_balance, new_pstatus, now_iso, booking_id),
                    )
                    log_audit(
                        conn,
                        "booking",
                        booking_id,
                        "stripe_webhook_payment_verified",
                        None,
                        "Stripe Webhook",
                        {"event_id": event_id, "amount_cents": amount_total, "payment_status": new_pstatus},
                    )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise

    return {"received": True, "duplicate_ignored": False, "event_id": event_id, "event_type": event_type}


def create_owner_quick_action_link(conn, booking_id: int, actor: Dict[str, Any], ttl_hours: int = 24, base_url: Optional[str] = None) -> Dict[str, Any]:
    row = conn.execute("SELECT id, reference_code FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    if not row:
        raise ServiceError("Booking not found.", 404)
    raw_token = generate_token(24)
    tok_hash = sha256_hex(raw_token)
    now_iso = utc_now_iso()
    exp_iso = format_utc_iso(utc_now() + timedelta(hours=ttl_hours))
    conn.execute(
        """INSERT INTO quick_action_tokens (booking_id, token_hash, allowed_actions, expires_at, created_at)
           VALUES (?, ?, 'accept,decline', ?, ?)""",
        (booking_id, tok_hash, exp_iso, now_iso),
    )
    origin = (base_url or Settings.APP_BASE_URL).rstrip("/")
    url = f"{origin}/quick-action/{raw_token}"
    # Optionally attempt SMS to owner phone if Twilio is connected (honest status!)
    settings = get_business_settings(conn)
    sms_res = send_sms_notification(
        settings["phone_car"],
        f"{settings['company_name']}: Action needed for {row['reference_code']}. Review & confirm: {url}",
    )
    log_audit(conn, "booking", booking_id, "quick_action_link_created", actor["id"], actor["full_name"], {"expires_at": exp_iso, "sms_status": sms_res["delivery_status"]})
    return {
        "token": raw_token,
        "url": f"/quick-action/{raw_token}",
        "full_url": url,
        "expires_at": exp_iso,
        "sms_result": sms_res,
    }


def preview_quick_action(conn, raw_token: str) -> Dict[str, Any]:
    """SAFE READ-ONLY GET preview: automated link scanners CANNOT mutate booking state."""
    tok_hash = sha256_hex(raw_token)
    trow = conn.execute("SELECT * FROM quick_action_tokens WHERE token_hash = ?", (tok_hash,)).fetchone()
    if not trow:
        raise ServiceError("Quick-action link is invalid.", 404)
    if trow["used_at"]:
        raise ServiceError("This quick-action link has already been used.", 410)
    if parse_iso_utc(trow["expires_at"]) < utc_now():
        raise ServiceError("This quick-action link has expired.", 410)
    settings = get_business_settings(conn)
    booking = serialize_booking_for_owner(conn, int(trow["booking_id"]), settings["timezone"])
    return {
        "valid": True,
        "expires_at": trow["expires_at"],
        "requires_explicit_confirmation": True,
        "booking": {
            "id": booking["id"],
            "reference_code": booking["reference_code"],
            "booking_type": booking["booking_type"],
            "status": booking["status"],
            "customer_name": booking["customer_name"],
            "primary_start_local": booking["primary_start_local"],
            "pickup_address": booking["pickup_address"],
            "dropoff_address": booking["dropoff_address"],
            "venue_name": booking["venue_name"],
            "instrument_requested": booking["instrument_requested"],
            "total_cents": booking["total_cents"],
            "conflicts": booking["conflicts"],
        },
    }


def execute_quick_action(conn, raw_token: str, action: str, confirmed_by_human: bool) -> Dict[str, Any]:
    if not confirmed_by_human:
        raise ServiceError("Explicit human confirmation is required before changing booking status.", 400)
    if action not in ("accept", "decline"):
        raise ServiceError("Action must be 'accept' or 'decline'.", 400)
    tok_hash = sha256_hex(raw_token)
    trow = conn.execute("SELECT * FROM quick_action_tokens WHERE token_hash = ?", (tok_hash,)).fetchone()
    if not trow:
        raise ServiceError("Quick-action link is invalid.", 404)
    if trow["used_at"]:
        raise ServiceError("This quick-action link has already been used.", 410)
    if parse_iso_utc(trow["expires_at"]) < utc_now():
        raise ServiceError("This quick-action link has expired.", 410)

    owner_id = get_owner_id(conn)
    owner_row = conn.execute("SELECT id, full_name FROM users WHERE id = ?", (owner_id,)).fetchone()
    target_status = "confirmed" if action == "accept" else "declined"
    updated = update_booking_owner(
        conn,
        int(trow["booking_id"]),
        {"status": target_status},
        {"id": owner_row["id"], "full_name": f"{owner_row['full_name']} (via Quick-Action Link)"},
    )
    conn.execute("UPDATE quick_action_tokens SET used_at = ? WHERE id = ?", (utc_now_iso(), trow["id"]))
    return {"executed": True, "action": action, "booking": updated}


def build_dashboard_owner(conn) -> Dict[str, Any]:
    settings = get_business_settings(conn)
    tz = get_tz(settings["timezone"])
    now_local = utc_now().astimezone(tz)
    today_start_utc = format_utc_iso(now_local.replace(hour=0, minute=0, second=0, microsecond=0))
    today_end_utc = format_utc_iso(now_local.replace(hour=23, minute=59, second=59, microsecond=0))
    now_utc_iso = utc_now_iso()

    def _rows(sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        out = []
        for r in conn.execute(sql, params).fetchall():
            d = dict(r)
            if "primary_start_at" in d and d["primary_start_at"]:
                d["primary_start_local"] = format_local_display(d["primary_start_at"], settings["timezone"])
            out.append(d)
        return out

    new_inquiries = _rows(
        """SELECT b.id, b.reference_code, b.booking_type, b.status, b.primary_start_at,
                  b.ride_service_type, b.instrument_requested, b.venue_name, b.pickup_address,
                  c.full_name AS customer_name
           FROM bookings b JOIN contacts c ON c.id = b.contact_id
           WHERE b.status IN ('new_request', 'new_inquiry')
           ORDER BY b.created_at DESC"""
    )
    quotes_waiting = _rows(
        """SELECT b.id, b.reference_code, b.booking_type, b.status, b.total_cents, b.balance_due_cents,
                  b.quote_sent_at, b.primary_start_at, c.full_name AS customer_name
           FROM bookings b JOIN contacts c ON c.id = b.contact_id
           WHERE b.status IN ('quoted', 'agreement_sent')
           ORDER BY b.updated_at DESC"""
    )
    todays_rides = _rows(
        """SELECT b.id, b.reference_code, b.status, b.primary_start_at, b.pickup_address, b.dropoff_address,
                  b.flight_number, d.full_name AS assigned_driver_name, c.full_name AS customer_name
           FROM bookings b
           JOIN contacts c ON c.id = b.contact_id
           LEFT JOIN users d ON d.id = b.assigned_driver_id
           WHERE b.booking_type = 'ride'
             AND b.status NOT IN ('cancelled', 'declined')
             AND b.primary_start_at >= ? AND b.primary_start_at <= ?
           ORDER BY b.primary_start_at ASC""",
        (today_start_utc, today_end_utc),
    )
    upcoming_gigs = _rows(
        """SELECT b.id, b.reference_code, b.status, b.primary_start_at, b.venue_name,
                  b.instrument_requested, b.music_event_type, c.full_name AS customer_name
           FROM bookings b JOIN contacts c ON c.id = b.contact_id
           WHERE b.booking_type = 'music'
             AND b.status NOT IN ('cancelled', 'declined', 'completed')
             AND b.primary_end_at >= ?
           ORDER BY b.primary_start_at ASC LIMIT 10""",
        (now_utc_iso,),
    )
    outstanding_rows = _rows(
        """SELECT b.id, b.reference_code, b.booking_type, b.status, b.payment_status,
                  b.total_cents, b.amount_paid_cents, b.balance_due_cents, c.full_name AS customer_name
           FROM bookings b JOIN contacts c ON c.id = b.contact_id
           WHERE b.balance_due_cents > 0 AND b.status NOT IN ('cancelled', 'declined')
           ORDER BY b.primary_start_at ASC"""
    )
    tasks = _rows(
        """SELECT t.*, b.reference_code, c.full_name AS contact_name
           FROM follow_up_tasks t
           LEFT JOIN bookings b ON b.id = t.booking_id
           LEFT JOIN contacts c ON c.id = t.contact_id
           WHERE t.status = 'open'
           ORDER BY CASE t.priority WHEN 'high' THEN 0 ELSE 1 END, t.due_at ASC"""
    )

    total_outstanding_cents = sum(int(r["balance_due_cents"] or 0) for r in outstanding_rows)
    revenue_row = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN status = 'succeeded' THEN amount_cents WHEN status = 'refunded' THEN -amount_cents ELSE 0 END), 0) AS rev FROM payments"
    ).fetchone()

    return {
        "kpis": {
            "new_inquiries_count": len(new_inquiries),
            "quotes_waiting_count": len(quotes_waiting),
            "todays_rides_count": len(todays_rides),
            "upcoming_gigs_count": len(upcoming_gigs),
            "outstanding_balance_cents": total_outstanding_cents,
            "revenue_collected_cents": int(revenue_row["rev"] or 0),
            "open_tasks_count": len(tasks),
        },
        "new_inquiries": new_inquiries,
        "quotes_waiting": quotes_waiting,
        "todays_rides": todays_rides,
        "upcoming_gigs": upcoming_gigs,
        "outstanding_balances": outstanding_rows,
        "follow_up_tasks": tasks,
        "integrations": Settings.integration_status(),
    }


def list_contacts_with_duplicates(conn, search: str = "") -> Dict[str, Any]:
    q = f"%{search.strip().lower()}%"
    if search.strip():
        rows = conn.execute(
            """SELECT * FROM contacts
               WHERE LOWER(full_name) LIKE ? OR LOWER(email) LIKE ? OR phone LIKE ? OR LOWER(company_or_venue) LIKE ?
               ORDER BY updated_at DESC""",
            (q, q, q, q),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM contacts ORDER BY updated_at DESC").fetchall()

    # Duplicate detection by normalized email or normalized phone across ALL contacts
    all_rows = conn.execute("SELECT id, full_name, email_norm, phone_norm FROM contacts").fetchall()
    email_map: Dict[str, List[int]] = {}
    phone_map: Dict[str, List[int]] = {}
    for r in all_rows:
        if r["email_norm"]:
            email_map.setdefault(r["email_norm"], []).append(int(r["id"]))
        if r["phone_norm"] and len(r["phone_norm"]) >= 7:
            phone_map.setdefault(r["phone_norm"], []).append(int(r["id"]))

    contacts_out = []
    for r in rows:
        cid = int(r["id"])
        dups = set()
        if r["email_norm"] and len(email_map.get(r["email_norm"], [])) > 1:
            dups.update(i for i in email_map[r["email_norm"]] if i != cid)
        if r["phone_norm"] and len(phone_map.get(r["phone_norm"], [])) > 1:
            dups.update(i for i in phone_map[r["phone_norm"]] if i != cid)

        counts = conn.execute(
            """SELECT
                 SUM(CASE WHEN booking_type = 'ride' THEN 1 ELSE 0 END) AS ride_count,
                 SUM(CASE WHEN booking_type = 'music' THEN 1 ELSE 0 END) AS music_count,
                 COALESCE(SUM(amount_paid_cents), 0) AS total_paid_cents
               FROM bookings WHERE contact_id = ?""",
            (cid,),
        ).fetchone()
        contacts_out.append(
            {
                **dict(r),
                "ride_count": int(counts["ride_count"] or 0),
                "music_count": int(counts["music_count"] or 0),
                "total_paid_cents": int(counts["total_paid_cents"] or 0),
                "potential_duplicate_ids": sorted(dups),
            }
        )
    return {"contacts": contacts_out}


def build_reports(conn, scope: str = "all") -> Dict[str, Any]:
    """Generate separate (ride / music) and combined reports for bookings, revenue, outstanding, lead sources."""
    def _agg(filter_type: Optional[str]) -> Dict[str, Any]:
        where = "WHERE b.booking_type = ?" if filter_type else ""
        params = (filter_type,) if filter_type else ()

        summary = conn.execute(
            f"""SELECT
                  COUNT(*) AS total_bookings,
                  SUM(CASE WHEN b.status IN ('confirmed', 'driver_assigned', 'in_progress', 'completed') THEN 1 ELSE 0 END) AS confirmed_or_completed,
                  SUM(CASE WHEN b.status IN ('cancelled', 'declined') THEN 1 ELSE 0 END) AS cancelled_or_declined,
                  COALESCE(SUM(CASE WHEN b.status NOT IN ('cancelled', 'declined') THEN b.total_cents ELSE 0 END), 0) AS quoted_value_cents,
                  COALESCE(SUM(b.amount_paid_cents), 0) AS revenue_collected_cents,
                  COALESCE(SUM(CASE WHEN b.status NOT IN ('cancelled', 'declined') THEN b.balance_due_cents ELSE 0 END), 0) AS outstanding_cents
                FROM bookings b {where}""",
            params,
        ).fetchone()

        by_status = [
            dict(r)
            for r in conn.execute(
                f"SELECT b.status, COUNT(*) AS count, COALESCE(SUM(b.total_cents), 0) AS total_cents FROM bookings b {where} GROUP BY b.status",
                params,
            ).fetchall()
        ]
        by_source = [
            dict(r)
            for r in conn.execute(
                f"SELECT COALESCE(NULLIF(b.lead_source, ''), 'unknown') AS lead_source, COUNT(*) AS count, COALESCE(SUM(b.amount_paid_cents), 0) AS revenue_cents FROM bookings b {where} GROUP BY lead_source ORDER BY count DESC",
                params,
            ).fetchall()
        ]
        outstanding_invoices = [
            dict(r)
            for r in conn.execute(
                f"""SELECT b.id, b.reference_code, b.booking_type, b.status, b.payment_status,
                           b.total_cents, b.amount_paid_cents, b.balance_due_cents, b.primary_start_at,
                           c.full_name AS customer_name, c.email AS customer_email
                    FROM bookings b JOIN contacts c ON c.id = b.contact_id
                    {where + ' AND ' if where else 'WHERE '} b.balance_due_cents > 0 AND b.status NOT IN ('cancelled', 'declined')
                    ORDER BY b.balance_due_cents DESC""",
                params,
            ).fetchall()
        ]
        return {
            "summary": {k: int(summary[k] or 0) for k in summary.keys()},
            "by_status": by_status,
            "by_lead_source": by_source,
            "outstanding_invoices": outstanding_invoices,
        }

    return {
        "combined": _agg(None),
        "ride": _agg("ride"),
        "music": _agg("music"),
        "scope": scope,
    }


def export_report_csv(conn, report_kind: str, scope: str = "all") -> Tuple[str, str]:
    """Generate clean CSV string for bookings, revenue, outstanding_invoices, or lead_sources."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    type_filter = scope if scope in ("ride", "music") else None
    where = "WHERE b.booking_type = ?" if type_filter else ""
    params = (type_filter,) if type_filter else ()

    if report_kind == "bookings":
        writer.writerow(["Reference", "Type", "Status", "Payment Status", "Client", "Email", "Phone", "Lead Source", "Start (UTC)", "Total ($)", "Paid ($)", "Balance ($)"])
        rows = conn.execute(
            f"""SELECT b.reference_code, b.booking_type, b.status, b.payment_status, c.full_name, c.email, c.phone,
                       b.lead_source, b.primary_start_at, b.total_cents, b.amount_paid_cents, b.balance_due_cents
                FROM bookings b JOIN contacts c ON c.id = b.contact_id {where} ORDER BY b.created_at DESC""",
            params,
        ).fetchall()
        for r in rows:
            writer.writerow([r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], f"{r[9]/100:.2f}", f"{r[10]/100:.2f}", f"{r[11]/100:.2f}"])
    elif report_kind == "revenue":
        writer.writerow(["Date (UTC)", "Booking Ref", "Business Type", "Payment Type", "Provider", "Status", "Amount ($)", "Reference"])
        rows = conn.execute(
            f"""SELECT p.created_at, b.reference_code, b.booking_type, p.payment_type, p.provider, p.status, p.amount_cents, p.provider_reference
                FROM payments p JOIN bookings b ON b.id = p.booking_id {where} ORDER BY p.created_at DESC""",
            params,
        ).fetchall()
        for r in rows:
            writer.writerow([r[0], r[1], r[2], r[3], r[4], r[5], f"{r[6]/100:.2f}", r[7]])
    elif report_kind == "outstanding":
        writer.writerow(["Reference", "Type", "Status", "Payment Status", "Client", "Email", "Total ($)", "Paid ($)", "Balance Due ($)"])
        rows = conn.execute(
            f"""SELECT b.reference_code, b.booking_type, b.status, b.payment_status, c.full_name, c.email,
                       b.total_cents, b.amount_paid_cents, b.balance_due_cents
                FROM bookings b JOIN contacts c ON c.id = b.contact_id
                {where + ' AND ' if where else 'WHERE '} b.balance_due_cents > 0 AND b.status NOT IN ('cancelled', 'declined')
                ORDER BY b.balance_due_cents DESC""",
            params,
        ).fetchall()
        for r in rows:
            writer.writerow([r[0], r[1], r[2], r[3], r[4], r[5], f"{r[6]/100:.2f}", f"{r[7]/100:.2f}", f"{r[8]/100:.2f}"])
    elif report_kind == "lead_sources":
        writer.writerow(["Lead Source", "Business Type", "Bookings", "Revenue Collected ($)"])
        rows = conn.execute(
            f"""SELECT COALESCE(NULLIF(b.lead_source, ''), 'unknown') AS src, b.booking_type, COUNT(*), COALESCE(SUM(b.amount_paid_cents), 0)
                FROM bookings b {where} GROUP BY src, b.booking_type ORDER BY COUNT(*) DESC""",
            params,
        ).fetchall()
        for r in rows:
            writer.writerow([r[0], r[1], r[2], f"{r[3]/100:.2f}"])
    else:
        raise ServiceError("Unsupported CSV report kind. Choose bookings, revenue, outstanding, or lead_sources.")

    filename = f"shalom-reserve-{report_kind}-{scope}.csv"
    return filename, buf.getvalue()


def render_invoice_html(booking: Dict[str, Any], settings: Dict[str, Any]) -> str:
    """Clean, printable downloadable HTML invoice & receipt."""
    rows_html = ""
    for item in booking.get("line_items", []):
        rows_html += (
            f"<tr><td>{item['description']}</td>"
            f"<td style='text-transform:capitalize'>{item['category']}</td>"
            f"<td style='text-align:right'>{item['quantity']}</td>"
            f"<td style='text-align:right'>${item['unit_price_cents']/100:,.2f}</td>"
            f"<td style='text-align:right'><strong>${item['total_cents']/100:,.2f}</strong></td></tr>"
        )
    if not rows_html:
        rows_html = "<tr><td colspan='5' style='text-align:center;color:#666'>Quote line items pending.</td></tr>"

    svc_title = (
        f"Black Car Service — {(booking.get('ride_service_type') or 'ride').replace('_', ' ').title()}"
        if booking["booking_type"] == "ride"
        else f"Live Music Engagement — {(booking.get('instrument_requested') or '').replace('_', ' ').title()}"
    )
    brand_title = settings["company_name"] if booking["booking_type"] == "ride" else f"{settings['artist_name']} • {settings['company_name']}"
    phone = settings["phone_car"] if booking["booking_type"] == "ride" else settings["phone_music"]
    email = settings["email_car"] if booking["booking_type"] == "ride" else settings["email_music"]

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Invoice {booking['reference_code']} — {settings['company_name']}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; color: #16191E; margin: 0; padding: 32px; background: #F7F5F0; }}
  .sheet {{ max-width: 780px; margin: 0 auto; background: #fff; padding: 40px; border: 1px solid #E5DFD2; border-radius: 10px; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 2px solid #C5A25D; padding-bottom: 20px; margin-bottom: 24px; }}
  .logo {{ max-height: 70px; }}
  .meta {{ text-align: right; font-size: 13px; line-height: 1.6; }}
  .badge {{ display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; background: #F4EFE4; color: #7C5F24; text-transform: uppercase; }}
  table {{ width: 100%; border-collapse: collapse; margin: 24px 0; font-size: 14px; }}
  th {{ text-align: left; border-bottom: 1px solid #D9D2C5; padding: 10px 8px; color: #555; font-size: 12px; text-transform: uppercase; }}
  td {{ border-bottom: 1px solid #EFECE5; padding: 10px 8px; }}
  .totals {{ width: 320px; margin-left: auto; font-size: 14px; }}
  .totals div {{ display: flex; justify-content: space-between; padding: 6px 0; }}
  .totals .grand {{ font-size: 18px; font-weight: 700; border-top: 2px solid #16191E; margin-top: 6px; padding-top: 10px; }}
  .actions {{ text-align: right; margin-bottom: 16px; }}
  @media print {{ body {{ background: #fff; padding: 0; }} .sheet {{ border: none; padding: 0; }} .actions {{ display: none; }} }}
</style></head><body>
<div class="actions"><button onclick="window.print()" style="padding:10px 18px;background:#16191E;color:#fff;border:none;border-radius:6px;cursor:pointer;font-weight:600">Print / Save PDF</button></div>
<div class="sheet">
  <div class="hdr">
    <div>
      <img src="{settings['logo_light_url']}" alt="{settings['company_name']}" class="logo" />
      <div style="margin-top:8px;font-weight:700;font-size:15px">{brand_title}</div>
      <div style="font-size:12px;color:#555">{phone} • {email}</div>
    </div>
    <div class="meta">
      <div style="font-size:22px;font-weight:700;letter-spacing:0.5px">INVOICE / QUOTE</div>
      <div><strong>Ref:</strong> {booking['reference_code']}</div>
      <div><strong>Booking:</strong> <span class="badge">{booking['status'].replace('_', ' ')}</span></div>
      <div><strong>Payment:</strong> <span class="badge">{booking['payment_status'].replace('_', ' ')}</span></div>
    </div>
  </div>
  <div style="display:flex;justify-content:space-between;gap:24px;font-size:14px;margin-bottom:20px">
    <div>
      <div style="font-size:11px;text-transform:uppercase;color:#777;letter-spacing:1px">Billed To</div>
      <div style="font-weight:700;font-size:16px;margin-top:4px">{booking.get('customer_name','')}</div>
      <div>{booking.get('customer_email','')}</div>
      <div>{booking.get('customer_phone','')}</div>
    </div>
    <div style="text-align:right">
      <div style="font-size:11px;text-transform:uppercase;color:#777;letter-spacing:1px">Service Summary</div>
      <div style="font-weight:600;margin-top:4px">{svc_title}</div>
      <div>{booking.get('primary_start_local','')}</div>
      <div style="color:#555">{booking.get('venue_name') or booking.get('pickup_address','')}</div>
    </div>
  </div>
  <table>
    <thead><tr><th>Description</th><th>Category</th><th style="text-align:right">Qty</th><th style="text-align:right">Rate</th><th style="text-align:right">Amount</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
  <div class="totals">
    <div><span>Subtotal</span><span>${booking['subtotal_cents']/100:,.2f}</span></div>
    <div><span>Discount</span><span>-${booking['discount_cents']/100:,.2f}</span></div>
    <div class="grand"><span>Total</span><span>${booking['total_cents']/100:,.2f}</span></div>
    <div><span>Deposit Requested</span><span>${booking['deposit_cents']/100:,.2f}</span></div>
    <div><span>Amount Paid</span><span>${booking['amount_paid_cents']/100:,.2f}</span></div>
    <div style="font-weight:700;color:#8B651E"><span>Balance Due</span><span>${booking['balance_due_cents']/100:,.2f}</span></div>
  </div>
  <div style="margin-top:28px;padding-top:16px;border-top:1px solid #EEE;font-size:12px;color:#555">
    <strong>Notes:</strong> {booking.get('quote_notes') or 'Thank you for your business.'}
  </div>
</div></body></html>"""
