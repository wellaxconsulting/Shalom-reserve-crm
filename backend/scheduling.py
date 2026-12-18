from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None  # type: ignore

# Statuses that actively lock calendar availability for owner or assigned driver
CONFIRMED_BLOCKING_STATUSES = ("confirmed", "driver_assigned", "in_progress")


def get_tz(tz_name: str):
    if ZoneInfo is None:
        return timezone.utc
    try:
        return ZoneInfo(tz_name or "America/New_York")
    except Exception:
        return ZoneInfo("America/New_York")


def parse_local_to_utc_iso(date_str: str, time_str: str, tz_name: str) -> str:
    """Parse YYYY-MM-DD and HH:MM in configured business timezone to ISO-8601 UTC."""
    date_str = (date_str or "").strip()
    time_str = (time_str or "").strip()
    if not date_str or not time_str:
        raise ValueError("Date and time are required.")
    if len(time_str) == 5:
        time_str = f"{time_str}:00"
    dt_naive = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M:%S")
    tz = get_tz(tz_name)
    dt_local = dt_naive.replace(tzinfo=tz)
    dt_utc = dt_local.astimezone(timezone.utc)
    return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso_utc(iso_str: str) -> datetime:
    s = (iso_str or "").strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_utc_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def format_local_display(iso_str: str, tz_name: str) -> str:
    if not iso_str:
        return ""
    dt = parse_iso_utc(iso_str).astimezone(get_tz(tz_name))
    return dt.strftime("%a, %b %d, %Y at %I:%M %p %Z")


def split_local_date_time(iso_str: str, tz_name: str) -> Tuple[str, str]:
    dt = parse_iso_utc(iso_str).astimezone(get_tz(tz_name))
    return dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M")


def compute_ride_legs(
    *,
    pickup_address: str,
    dropoff_address: str,
    outbound_start_utc: str,
    estimated_duration_min: int,
    buffer_min: int,
    assigned_user_id: int,
    trip_type: str = "one_way",
    return_start_utc: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Build 1 leg (one-way) or 2 timed legs (round-trip) with travel/turnaround buffers."""
    dur = max(15, int(estimated_duration_min or 60))
    buf = max(0, int(buffer_min or 30))

    out_s = parse_iso_utc(outbound_start_utc)
    out_e = out_s + timedelta(minutes=dur)
    legs = [
        {
            "leg_type": "outbound",
            "pickup_address": pickup_address,
            "dropoff_address": dropoff_address,
            "start_at": format_utc_iso(out_s),
            "end_at": format_utc_iso(out_e),
            "buffer_before_min": buf,
            "buffer_after_min": buf,
            "blocked_start_at": format_utc_iso(out_s - timedelta(minutes=buf)),
            "blocked_end_at": format_utc_iso(out_e + timedelta(minutes=buf)),
            "assigned_user_id": assigned_user_id,
        }
    ]
    if trip_type == "round_trip":
        if not return_start_utc:
            raise ValueError("Return date and time are required for round-trip rides.")
        ret_s = parse_iso_utc(return_start_utc)
        if ret_s <= out_s:
            raise ValueError("Return leg must be scheduled after the outbound pickup time.")
        ret_e = ret_s + timedelta(minutes=dur)
        legs.append(
            {
                "leg_type": "return",
                "pickup_address": dropoff_address,
                "dropoff_address": pickup_address,
                "start_at": format_utc_iso(ret_s),
                "end_at": format_utc_iso(ret_e),
                "buffer_before_min": buf,
                "buffer_after_min": buf,
                "blocked_start_at": format_utc_iso(ret_s - timedelta(minutes=buf)),
                "blocked_end_at": format_utc_iso(ret_e + timedelta(minutes=buf)),
                "assigned_user_id": assigned_user_id,
            }
        )
    return legs


def compute_music_leg(
    *,
    venue_name: str,
    venue_address: str,
    start_utc: str,
    end_utc: str,
    travel_before_min: int,
    setup_min: int,
    soundcheck_min: int,
    loadout_min: int,
    travel_after_min: int,
    owner_user_id: int,
) -> List[Dict[str, Any]]:
    s = parse_iso_utc(start_utc)
    e = parse_iso_utc(end_utc)
    if e <= s:
        raise ValueError("Music event end time must be after start time.")
    buf_before = max(0, int(travel_before_min)) + max(0, int(setup_min)) + max(0, int(soundcheck_min))
    buf_after = max(0, int(loadout_min)) + max(0, int(travel_after_min))
    return [
        {
            "leg_type": "performance",
            "pickup_address": venue_name,
            "dropoff_address": venue_address,
            "start_at": format_utc_iso(s),
            "end_at": format_utc_iso(e),
            "buffer_before_min": buf_before,
            "buffer_after_min": buf_after,
            "blocked_start_at": format_utc_iso(s - timedelta(minutes=buf_before)),
            "blocked_end_at": format_utc_iso(e + timedelta(minutes=buf_after)),
            "assigned_user_id": owner_user_id,
        }
    ]


def find_schedule_conflicts(
    conn,
    candidate_legs: List[Dict[str, Any]],
    *,
    exclude_booking_id: Optional[int] = None,
    tz_name: str = "America/New_York",
) -> List[Dict[str, Any]]:
    """
    Find any confirmed/active commitments whose blocked window overlaps any candidate leg
    for the SAME assigned user (owner-operator or assigned driver).
    Two intervals [A_start, A_end) and [B_start, B_end) overlap iff A_start < B_end AND A_end > B_start.
    """
    conflicts: List[Dict[str, Any]] = []
    seen = set()
    placeholders = ",".join("?" for _ in CONFIRMED_BLOCKING_STATUSES)

    for leg in candidate_legs:
        uid = int(leg["assigned_user_id"])
        c_start = leg["blocked_start_at"]
        c_end = leg["blocked_end_at"]

        params: List[Any] = [uid, c_end, c_start, *CONFIRMED_BLOCKING_STATUSES]
        sql = f"""
            SELECT
                bl.id AS leg_id,
                bl.booking_id,
                bl.leg_type,
                bl.start_at,
                bl.end_at,
                bl.blocked_start_at,
                bl.blocked_end_at,
                bl.buffer_before_min,
                bl.buffer_after_min,
                bl.assigned_user_id,
                u.full_name AS assigned_user_name,
                b.reference_code,
                b.booking_type,
                b.status,
                b.venue_name,
                b.pickup_address,
                b.dropoff_address,
                b.instrument_requested
            FROM booking_legs bl
            JOIN bookings b ON b.id = bl.booking_id
            JOIN users u ON u.id = bl.assigned_user_id
            WHERE bl.assigned_user_id = ?
              AND bl.blocked_start_at < ?
              AND bl.blocked_end_at > ?
              AND b.status IN ({placeholders})
        """
        if exclude_booking_id is not None:
            sql += " AND bl.booking_id != ?"
            params.append(int(exclude_booking_id))

        rows = conn.execute(sql, params).fetchall()
        for r in rows:
            key = (leg["leg_type"], r["leg_id"])
            if key in seen:
                continue
            seen.add(key)
            label = (
                f"{r['reference_code']} ({r['booking_type'].title()}"
                + (f" — {r['venue_name']}" if r["venue_name"] else f" — {r['pickup_address']}")
                + ")"
            )
            conflicts.append(
                {
                    "candidate_leg": leg["leg_type"],
                    "conflicting_booking_id": r["booking_id"],
                    "conflicting_reference": r["reference_code"],
                    "conflicting_type": r["booking_type"],
                    "conflicting_status": r["status"],
                    "conflicting_leg": r["leg_type"],
                    "assigned_user_id": r["assigned_user_id"],
                    "assigned_user_name": r["assigned_user_name"],
                    "event_start_at": r["start_at"],
                    "event_end_at": r["end_at"],
                    "blocked_start_at": r["blocked_start_at"],
                    "blocked_end_at": r["blocked_end_at"],
                    "blocked_window_local": (
                        f"{format_local_display(r['blocked_start_at'], tz_name)} to "
                        f"{format_local_display(r['blocked_end_at'], tz_name)}"
                    ),
                    "summary": (
                        f"Overlaps confirmed {label} for {r['assigned_user_name']} "
                        f"(including {r['buffer_before_min']}m prep/travel before and "
                        f"{r['buffer_after_min']}m buffer after)."
                    ),
                }
            )
    return conflicts


def replace_booking_legs(conn, booking_id: int, legs: List[Dict[str, Any]]) -> None:
    conn.execute("DELETE FROM booking_legs WHERE booking_id = ?", (booking_id,))
    for leg in legs:
        conn.execute(
            """INSERT INTO booking_legs (
                booking_id, leg_type, pickup_address, dropoff_address,
                start_at, end_at, buffer_before_min, buffer_after_min,
                blocked_start_at, blocked_end_at, assigned_user_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                booking_id,
                leg["leg_type"],
                leg.get("pickup_address", ""),
                leg.get("dropoff_address", ""),
                leg["start_at"],
                leg["end_at"],
                int(leg.get("buffer_before_min", 0)),
                int(leg.get("buffer_after_min", 0)),
                leg["blocked_start_at"],
                leg["blocked_end_at"],
                int(leg["assigned_user_id"]),
            ),
        )
