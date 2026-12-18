from __future__ import annotations

import base64
import json
import os
import re
import smtplib
import urllib.parse
import urllib.request
from email.message import EmailMessage
from typing import Any, Dict, List, Optional

from backend.config import Settings
from backend.scheduling import format_local_display, parse_iso_utc


def format_e164_us(phone: str) -> str:
    """Normalize a phone string into E.164 (+1XXXXXXXXXX for 10-digit US numbers)."""
    raw = (phone or "").strip()
    if raw.startswith("+"):
        digits = re.sub(r"[^0-9]", "", raw)
        return f"+{digits}" if digits else ""
    digits = re.sub(r"[^0-9]", "", raw)
    if len(digits) == 10:
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1"):
        return f"+{digits}"
    return f"+{digits}" if digits else ""


def build_driver_imessage_dispatch(
    booking: Dict[str, Any],
    dispatch_phone: str,
    tz_name: str,
    quick_action_url: str = "",
) -> Dict[str, str]:
    """Build an Apple Messages (iMessage/SMS) deep link and dispatch text for driver reservations."""
    e164 = format_e164_us(dispatch_phone)
    when_local = booking.get("primary_start_local") or format_local_display(booking.get("primary_start_at", ""), tz_name)
    lines = [
        f"SHALOM RESERVE — DRIVER DISPATCH ({booking.get('reference_code', '')})",
        f"Status: {str(booking.get('status', '')).replace('_', ' ').upper()}",
        f"Passenger: {booking.get('customer_name', '')} ({booking.get('customer_phone', '')})",
        f"When: {when_local}",
        f"Service: {str(booking.get('ride_service_type') or 'ride').replace('_', ' ').title()} ({str(booking.get('trip_type') or 'one_way').replace('_', ' ')})",
        f"Pickup: {booking.get('pickup_address', '')}",
        f"Drop-off: {booking.get('dropoff_address', '')}",
    ]
    if booking.get("flight_number"):
        lines.append(f"Flight: {booking['flight_number']} {booking.get('airport_terminal', '')}".strip())
    lines.append(f"Pax/Bags: {booking.get('passengers', 1)} pax / {booking.get('luggage', 0)} bags")
    if booking.get("special_instructions"):
        lines.append(f"Notes: {booking['special_instructions']}")
    if quick_action_url:
        lines.append(f"Confirm/Decline: {quick_action_url}")

    body = "\n".join(lines)
    encoded = urllib.parse.quote(body, safe="")
    # `sms:+15166733557?&body=...` opens Apple Messages (iMessage/SMS) natively on macOS and iOS
    imessage_url = f"sms:{e164}?&body={encoded}" if e164 else ""
    return {
        "phone": dispatch_phone,
        "phone_e164": e164,
        "message_text": body,
        "imessage_url": imessage_url,
    }


def build_google_calendar_web_link(
    booking: Dict[str, Any],
    legs: List[Dict[str, Any]],
    company_name: str,
) -> str:
    """Build a 1-click Google Calendar template URL (works anytime even before API OAuth sync)."""
    first_leg = legs[0] if legs else {}
    dt_s = parse_iso_utc(first_leg.get("blocked_start_at") or booking["primary_start_at"]).strftime("%Y%m%dT%H%M%SZ")
    dt_e = parse_iso_utc(first_leg.get("blocked_end_at") or booking["primary_end_at"]).strftime("%Y%m%dT%H%M%SZ")
    is_ride = booking.get("booking_type") == "ride"
    title = (
        f"[{company_name} Ride] {booking['reference_code']} — {booking.get('customer_name', '')}"
        if is_ride
        else f"[{company_name} Music] {booking['reference_code']} — {str(booking.get('instrument_requested', '')).replace('_', ' ').title()}"
    )
    location = booking.get("pickup_address", "") if is_ride else (booking.get("venue_address") or booking.get("venue_name") or "")
    details_lines = [
        f"Reference: {booking['reference_code']}",
        f"Status: {booking['status']}",
        f"Client: {booking.get('customer_name', '')} ({booking.get('customer_phone', '')})",
    ]
    if is_ride:
        details_lines.append(f"Route: {booking.get('pickup_address', '')} -> {booking.get('dropoff_address', '')}")
        if booking.get("flight_number"):
            details_lines.append(f"Flight: {booking['flight_number']} {booking.get('airport_terminal', '')}".strip())
    else:
        details_lines.append(f"Venue: {booking.get('venue_name', '')}")
        details_lines.append(f"Instrument: {booking.get('instrument_requested', '')}")
    params = urllib.parse.urlencode(
        {
            "action": "TEMPLATE",
            "text": title,
            "dates": f"{dt_s}/{dt_e}",
            "location": location,
            "details": "\n".join(details_lines),
        }
    )
    return f"https://calendar.google.com/calendar/render?{params}"


def build_navigation_links(pickup: str, dropoff: str, stops: Optional[List[str]] = None) -> Dict[str, str]:
    """Generate zero-dependency driver navigation deep links (works even without Maps API key)."""
    stops = [s for s in (stops or []) if s and s.strip()]
    params: Dict[str, str] = {"api": "1"}
    if pickup:
        params["origin"] = pickup
    if dropoff:
        params["destination"] = dropoff
    if stops:
        params["waypoints"] = "|".join(stops)
    gmaps_url = "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(params)
    apple_url = "https://maps.apple.com/?" + urllib.parse.urlencode(
        {"saddr": pickup or "", "daddr": dropoff or ""}
    )
    return {
        "google_maps_url": gmaps_url,
        "apple_maps_url": apple_url,
    }


def estimate_route_maps(pickup: str, dropoff: str) -> Dict[str, Any]:
    """Optional Google Maps Distance Matrix lookup. Honest fallback when disconnected."""
    api_key = os.environ.get("GOOGLE_MAPS_SERVER_API_KEY", "").strip()
    nav = build_navigation_links(pickup, dropoff)
    if not api_key:
        return {
            "provider_connected": False,
            "status": "provider_disconnected",
            "message": "Google Maps API key not configured. Enter estimated travel duration manually or use driver nav link.",
            "estimated_distance_miles": None,
            "estimated_duration_min": None,
            **nav,
        }
    try:
        query = urllib.parse.urlencode(
            {"origins": pickup, "destinations": dropoff, "units": "imperial", "key": api_key}
        )
        url = f"https://maps.googleapis.com/maps/api/distancematrix/json?{query}"
        with urllib.request.urlopen(url, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        elem = data.get("rows", [{}])[0].get("elements", [{}])[0]
        if elem.get("status") == "OK":
            miles = round(elem["distance"]["value"] / 1609.344, 1)
            minutes = max(10, round(elem["duration"]["value"] / 60))
            return {
                "provider_connected": True,
                "status": "ok",
                "estimated_distance_miles": miles,
                "estimated_duration_min": minutes,
                **nav,
            }
        return {
            "provider_connected": True,
            "status": "route_not_found",
            "message": elem.get("status", "Unable to compute route"),
            "estimated_distance_miles": None,
            "estimated_duration_min": None,
            **nav,
        }
    except Exception as exc:
        return {
            "provider_connected": True,
            "status": "error",
            "message": f"Maps lookup failed: {exc}",
            "estimated_distance_miles": None,
            "estimated_duration_min": None,
            **nav,
        }


def send_email_notification(to_email: str, subject: str, body: str) -> Dict[str, Any]:
    """Send live SMTP email ONLY if configured. Never reports 'sent' when disconnected."""
    status = Settings.integration_status()["email"]
    if not status["connected"]:
        return {
            "delivery_status": "provider_disconnected",
            "provider_message_id": "",
            "detail": "Email provider (SMTP) is not connected. Message saved as manual draft — copy & send manually until SMTP credentials are supplied.",
        }
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        from_name = os.environ.get("SMTP_FROM_NAME", "Shalom Reserve")
        from_email = os.environ["SMTP_FROM_EMAIL"]
        msg["From"] = f"{from_name} <{from_email}>"
        msg["To"] = to_email
        msg.set_content(body)
        host = os.environ["SMTP_HOST"]
        port = int(os.environ.get("SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=10) as server:
            server.starttls()
            server.login(os.environ["SMTP_USERNAME"], os.environ["SMTP_PASSWORD"])
            server.send_message(msg)
        return {
            "delivery_status": "sent",
            "provider_message_id": f"smtp-{host}",
            "detail": "Email delivered via SMTP.",
        }
    except Exception as exc:
        return {
            "delivery_status": "failed",
            "provider_message_id": "",
            "detail": f"SMTP delivery failed: {exc}",
        }


def send_sms_notification(to_phone: str, body: str) -> Dict[str, Any]:
    """Send live Twilio SMS ONLY if configured. Never reports 'sent' when disconnected."""
    status = Settings.integration_status()["sms"]
    if not status["connected"]:
        return {
            "delivery_status": "provider_disconnected",
            "provider_message_id": "",
            "detail": "SMS provider (Twilio) is not connected. Message was NOT sent — configure Twilio credentials in .env or send manually.",
        }
    try:
        sid = os.environ["TWILIO_ACCOUNT_SID"]
        token = os.environ["TWILIO_AUTH_TOKEN"]
        from_num = os.environ["TWILIO_FROM_NUMBER"]
        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
        dest_num = format_e164_us(to_phone) or to_phone
        data = urllib.parse.urlencode({"To": dest_num, "From": from_num, "Body": body}).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST")
        auth_b64 = base64.b64encode(f"{sid}:{token}".encode("utf-8")).decode("ascii")
        req.add_header("Authorization", f"Basic {auth_b64}")
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return {
            "delivery_status": "sent",
            "provider_message_id": payload.get("sid", ""),
            "detail": "SMS delivered via Twilio.",
        }
    except Exception as exc:
        return {
            "delivery_status": "failed",
            "provider_message_id": "",
            "detail": f"Twilio SMS failed: {exc}",
        }


def sync_google_calendar_event(booking: Dict[str, Any], legs: List[Dict[str, Any]], action: str = "upsert") -> Dict[str, Any]:
    """
    Sync confirmed booking to Google Calendar when configured.
    Never reports 'synced' when Google Calendar credentials are absent!
    """
    status = Settings.integration_status()["google_calendar"]
    if not status["connected"]:
        return {
            "gcal_sync_status": "not_connected",
            "gcal_event_id": booking.get("gcal_event_id") or "",
            "detail": "Google Calendar is not connected. Updated in local unified calendar only; download .ics or configure Google Calendar credentials.",
        }
    # If OAuth refresh token is configured, attempt live Google Calendar API call
    cal_id = os.environ.get("GOOGLE_CALENDAR_ID", "primary")
    refresh_token = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    if not (refresh_token and client_id and client_secret):
        return {
            "gcal_sync_status": "sync_failed",
            "gcal_event_id": booking.get("gcal_event_id") or "",
            "detail": "Google Calendar service account JWT signing requires external crypto library; supply OAuth refresh credentials or deploy with Node/Supabase runtime.",
        }
    try:
        tok_data = urllib.parse.urlencode(
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }
        ).encode("utf-8")
        tok_req = urllib.request.Request("https://oauth2.googleapis.com/token", data=tok_data, method="POST")
        with urllib.request.urlopen(tok_req, timeout=10) as r:
            access_token = json.loads(r.read().decode("utf-8"))["access_token"]

        existing_id = booking.get("gcal_event_id") or ""
        base_url = f"https://www.googleapis.com/calendar/v3/calendars/{urllib.parse.quote(cal_id)}/events"
        if action == "cancel":
            if not existing_id:
                return {"gcal_sync_status": "cancelled", "gcal_event_id": "", "detail": "No remote calendar event to cancel."}
            req = urllib.request.Request(f"{base_url}/{urllib.parse.quote(existing_id)}", method="DELETE")
            req.add_header("Authorization", f"Bearer {access_token}")
            with urllib.request.urlopen(req, timeout=10):
                pass
            return {"gcal_sync_status": "cancelled", "gcal_event_id": "", "detail": "Google Calendar event deleted."}

        first_leg = legs[0] if legs else {}
        summary = f"[{booking['booking_type'].upper()}] {booking['reference_code']} — {booking.get('customer_name', '')}"
        location = booking.get("venue_address") or booking.get("pickup_address") or ""
        event_body = json.dumps(
            {
                "summary": summary,
                "location": location,
                "description": f"Status: {booking['status']}\nRef: {booking['reference_code']}",
                "start": {"dateTime": first_leg.get("blocked_start_at", booking["primary_start_at"])},
                "end": {"dateTime": first_leg.get("blocked_end_at", booking["primary_end_at"])},
            }
        ).encode("utf-8")
        method = "PATCH" if existing_id else "POST"
        url = f"{base_url}/{urllib.parse.quote(existing_id)}" if existing_id else base_url
        req = urllib.request.Request(url, data=event_body, method=method)
        req.add_header("Authorization", f"Bearer {access_token}")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=10) as r:
            res = json.loads(r.read().decode("utf-8"))
        return {"gcal_sync_status": "synced", "gcal_event_id": res.get("id", existing_id), "detail": "Synced with Google Calendar."}
    except Exception as exc:
        return {
            "gcal_sync_status": "sync_failed",
            "gcal_event_id": booking.get("gcal_event_id") or "",
            "detail": f"Google Calendar sync failed: {exc}",
        }


def create_stripe_checkout_session(
    booking: Dict[str, Any],
    amount_cents: int,
    payment_type: str,
    success_url: str,
    cancel_url: str,
) -> Dict[str, Any]:
    """Create live Stripe Hosted Checkout session ONLY when STRIPE_SECRET_KEY is configured."""
    secret_key = os.environ.get("STRIPE_SECRET_KEY", "").strip()
    if not secret_key:
        return {
            "provider_connected": False,
            "status": "provider_disconnected",
            "checkout_url": None,
            "detail": "Stripe is not connected. No charge was created — connect STRIPE_SECRET_KEY & STRIPE_WEBHOOK_SECRET or record payment manually in the CRM.",
        }
    try:
        currency = os.environ.get("STRIPE_CURRENCY", "usd")
        form_data = urllib.parse.urlencode(
            {
                "mode": "payment",
                "success_url": success_url,
                "cancel_url": cancel_url,
                "line_items[0][price_data][currency]": currency,
                "line_items[0][price_data][unit_amount]": str(amount_cents),
                "line_items[0][price_data][product_data][name]": (
                    f"{booking['reference_code']} — {payment_type.title()} Payment"
                ),
                "line_items[0][quantity]": "1",
                "metadata[booking_id]": str(booking["id"]),
                "metadata[reference_code]": booking["reference_code"],
                "metadata[payment_type]": payment_type,
            }
        ).encode("utf-8")
        req = urllib.request.Request("https://api.stripe.com/v1/checkout/sessions", data=form_data, method="POST")
        auth_b64 = base64.b64encode(f"{secret_key}:".encode("utf-8")).decode("ascii")
        req.add_header("Authorization", f"Basic {auth_b64}")
        with urllib.request.urlopen(req, timeout=12) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return {
            "provider_connected": True,
            "status": "pending",
            "session_id": payload.get("id", ""),
            "checkout_url": payload.get("url"),
            "detail": "Stripe Hosted Checkout session created.",
        }
    except Exception as exc:
        return {
            "provider_connected": True,
            "status": "failed",
            "checkout_url": None,
            "detail": f"Stripe API error: {exc}",
        }


def generate_ics_for_booking(booking: Dict[str, Any], legs: List[Dict[str, Any]], company_name: str) -> str:
    """Generate RFC-5545 .ics calendar file as an always-available fallback when Google Calendar is disconnected."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//{company_name}//CRM Calendar//EN",
        "CALSCALE:GREGORIAN",
    ]
    for leg in legs:
        dt_s = parse_iso_utc(leg["blocked_start_at"]).strftime("%Y%m%dT%H%M%SZ")
        dt_e = parse_iso_utc(leg["blocked_end_at"]).strftime("%Y%m%dT%H%M%SZ")
        summary = f"{booking['reference_code']} ({booking['booking_type'].title()} - {leg['leg_type'].title()})"
        loc = leg.get("pickup_address") or booking.get("venue_address") or ""
        desc = (
            f"Client: {booking.get('customer_name', '')}\\n"
            f"Status: {booking['status']}\\n"
            f"Core Time: {leg['start_at']} to {leg['end_at']}\\n"
            f"Buffers: -{leg['buffer_before_min']}m / +{leg['buffer_after_min']}m"
        )
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{booking['reference_code']}-{leg['id']}@shalomreserve.local",
                f"DTSTART:{dt_s}",
                f"DTEND:{dt_e}",
                f"SUMMARY:{summary}",
                f"LOCATION:{loc}",
                f"DESCRIPTION:{desc}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
