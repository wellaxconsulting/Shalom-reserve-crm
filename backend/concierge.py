from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from backend.scheduling import get_tz
from backend.security import utc_now


def build_vcard(settings: Dict[str, Any], public_origin: str) -> str:
    """Generate RFC 6350 / vCard 3.0 contact card for 1-tap iPhone/Android Save Contact."""
    company = settings.get("company_name") or "Shalom Reserve"
    artist = settings.get("artist_name") or "Daniel Clermond"
    phone_car = settings.get("phone_car") or "(516) 673-3557"
    email = settings.get("email_car") or "srdanielclermond@gmail.com"
    car_dom = settings.get("black_car_domain") or "shalomreserve.com"
    art_dom = settings.get("artist_domain") or "danielclermond.com"
    area = settings.get("service_area") or "New York Tri-State Metro & Airports"

    parts = artist.strip().split()
    first = parts[0] if parts else "Daniel"
    last = " ".join(parts[1:]) if len(parts) > 1 else "Clermond"

    def _v(s: str) -> str:
        return str(s or "").replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")

    lines = [
        "BEGIN:VCARD",
        "VERSION:3.0",
        f"N:{_v(last)};{_v(first)};;;",
        f"FN:{_v(artist)} — {_v(company)}",
        f"ORG:{_v(company)}",
        "TITLE:Executive Chauffeur & Multi-Instrumentalist (Keys, Bass, Guitar, Drums)",
        f"TEL;TYPE=CELL,VOICE,PREF:{_v(phone_car)}",
        f"EMAIL;TYPE=INTERNET,WORK,PREF:{_v(email)}",
        f"URL;TYPE=WORK:https://{_v(car_dom)}",
        f"URL;TYPE=HOME:https://{_v(art_dom)}",
        f"ADR;TYPE=WORK:;;{_v(area)};;;;",
        f"NOTE:{_v('Private Black Car & Airport Chauffeur Service + Live Multi-Instrumentalist (Keyboards, Bass Guitar, Lead Guitar, Drums). Book rides: https://' + car_dom + '/book-ride | Book music: https://' + car_dom + '/book-music')}",
        "END:VCARD",
    ]
    return "\r\n".join(lines) + "\r\n"


def _extract_booking_intent(message: str, tz_name: str) -> Dict[str, Any]:
    """Deterministic NLP parser extracting ride or music booking fields from natural language."""
    text = (message or "").strip()
    low = text.lower()

    # Intent detection
    music_keywords = [
        "music", "musician", "band", "gig", "wedding", "keyboard", "piano", "bass",
        "guitar", "drum", "percussion", "studio", "rehearsal", "play for", "church",
        "gospel", "jazz", "concert", "reception", "cocktail", "backline", "instrument",
    ]
    ride_keywords = [
        "ride", "car", "chauffeur", "limo", "airport", "jfk", "lga", "ewr", "laguardia",
        "newark", "kennedy", "pickup", "pick up", "drop off", "dropoff", "flight",
        "hourly", "round trip", "round-trip", "suv", "sedan", "transfer", "driver",
    ]
    card_keywords = ["qr", "card", "vcard", "contact", "phone number", "save contact", "download card"]

    m_score = sum(1 for k in music_keywords if k in low)
    r_score = sum(1 for k in ride_keywords if k in low)
    c_score = sum(1 for k in card_keywords if k in low)

    extracted: Dict[str, Any] = {}
    now_local = utc_now().astimezone(get_tz(tz_name))

    # Date extraction
    if "tomorrow" in low:
        extracted["date"] = (now_local + timedelta(days=1)).strftime("%Y-%m-%d")
    elif "today" in low or "tonight" in low:
        extracted["date"] = now_local.strftime("%Y-%m-%d")
    else:
        m_iso = re.search(r"\b(202[6-9]-\d{2}-\d{2})\b", text)
        if m_iso:
            extracted["date"] = m_iso.group(1)
        else:
            weekdays = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
            for idx, wd in enumerate(weekdays):
                if wd in low:
                    delta = (idx - now_local.weekday()) % 7
                    if delta == 0:
                        delta = 7
                    extracted["date"] = (now_local + timedelta(days=delta)).strftime("%Y-%m-%d")
                    break

    # Time extraction (e.g. "3pm", "10:30 am", "7:00pm")
    m_time = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low)
    if m_time:
        hr = int(m_time.group(1))
        mn = int(m_time.group(2) or 0)
        ampm = m_time.group(3)
        if ampm == "pm" and hr < 12:
            hr += 12
        if ampm == "am" and hr == 12:
            hr = 0
        extracted["time"] = f"{hr:02d}:{mn:02d}"

    # Flight number extraction (e.g. DL 412, AA108, UA 1908, BA 177)
    m_flight = re.search(r"\b([A-Z]{2}\s?\d{2,4})\b", text)
    if m_flight and r_score >= m_score:
        extracted["flight_number"] = m_flight.group(1)

    m_term = re.search(r"\bterminal\s*([A-Z0-9]+)\b", text, re.IGNORECASE)
    if m_term:
        extracted["airport_terminal"] = f"Terminal {m_term.group(1).upper()}"

    m_pax = re.search(r"\b(\d{1,2})\s*(?:passengers?|people|guests?|pax)\b", low)
    if m_pax:
        extracted["passengers"] = max(1, min(20, int(m_pax.group(1))))

    m_bags = re.search(r"\b(\d{1,2})\s*(?:bags?|luggage|suitcases?)\b", low)
    if m_bags:
        extracted["luggage"] = max(0, min(30, int(m_bags.group(1))))

    # Pickup / dropoff extraction ("from X to Y")
    m_route = re.search(r"\bfrom\s+([^,.;\n]+?)\s+to\s+([^,.;\n]+?)(?:\s+(?:on|at|tomorrow|today|for|flight)\b|$)", text, re.IGNORECASE)
    if m_route:
        extracted["pickup_address"] = m_route.group(1).strip()
        extracted["dropoff_address"] = m_route.group(2).strip()
    else:
        for code, full_ap in [("jfk", "JFK International Airport"), ("lga", "LaGuardia Airport (LGA)"), ("ewr", "Newark Liberty International Airport (EWR)")]:
            if re.search(rf"\b{code}\b", low):
                extracted.setdefault("pickup_address", full_ap)
                break

    if c_score > 0 and r_score == 0 and m_score == 0:
        return {"intent": "card", "extracted": extracted}

    if m_score > r_score:
        # Music specifics
        if "bass" in low:
            extracted["instrument_requested"] = "bass_guitar"
        elif "lead" in low or "guitar" in low:
            extracted["instrument_requested"] = "lead_guitar"
        elif "drum" in low or "percussion" in low:
            extracted["instrument_requested"] = "drums"
        elif "key" in low or "piano" in low or "rhodes" in low or "synth" in low:
            extracted["instrument_requested"] = "keyboards"
        else:
            extracted["instrument_requested"] = "multi_instrument"

        if "wedding" in low:
            extracted["music_event_type"] = "wedding"
        elif "studio" in low or "track" in low or "record" in low:
            extracted["music_event_type"] = "studio_session"
        elif "sub" in low:
            extracted["music_event_type"] = "band_substitution"
        elif "rehearsal" in low:
            extracted["music_event_type"] = "rehearsal"
        elif "corporate" in low or "gala" in low or "private" in low:
            extracted["music_event_type"] = "private_corporate"
        else:
            extracted["music_event_type"] = "live_performance"

        m_venue = re.search(r"\bat\s+([A-Z][A-Za-z0-9\s'&-]{2,45})", text)
        if m_venue:
            extracted["venue_name"] = m_venue.group(1).strip()
        return {"intent": "music", "extracted": extracted}

    if r_score > 0:
        if any(k in low for k in ["airport", "jfk", "lga", "ewr", "flight", "terminal", "laguardia", "newark"]):
            extracted["ride_service_type"] = "airport_transfer"
        elif any(k in low for k in ["hourly", "hours", "charter", "standby"]):
            extracted["ride_service_type"] = "hourly_chauffeur"
        elif any(k in low for k in ["event", "gala", "wedding", "concert", "prom"]):
            extracted["ride_service_type"] = "event_transportation"
        else:
            extracted["ride_service_type"] = "point_to_point"
        extracted["trip_type"] = "round_trip" if ("round trip" in low or "round-trip" in low or "return" in low) else "one_way"
        return {"intent": "ride", "extracted": extracted}

    return {"intent": "general", "extracted": extracted}


def _optional_gemini_reply(message: str, settings: Dict[str, Any], parsed: Dict[str, Any]) -> Optional[str]:
    """Use live Gemini API ONLY if GEMINI_API_KEY is configured in server env; otherwise return None."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        prompt = (
            f"You are the luxury AI Booking Concierge for {settings['company_name']} (Executive Black Car & Airport Chauffeur) "
            f"and {settings['artist_name']} (Multi-Instrumentalist playing Keyboards, Bass Guitar, Lead Guitar, and Drums). "
            f"Phone: {settings['phone_car']}. Email: {settings['email_car']}. Service Area: {settings['service_area']}. "
            f"Respond in 2-4 crisp, warm, high-craft sentences helping the guest book a ride or live music, "
            f"mentioning that final pricing is confirmed via a tailored quote. Never promise instant confirmation unless told. "
            f"Extracted fields so far: {json.dumps(parsed['extracted'])}. Guest message: {message}"
        )
        body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None


def answer_concierge(message: str, settings: Dict[str, Any], templates: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Produce a helpful AI concierge response + auto-fill action for ride/music forms or business card."""
    tz = settings.get("timezone") or "America/New_York"
    parsed = _extract_booking_intent(message, tz)
    intent = parsed["intent"]
    ex = parsed["extracted"]

    # Optional live Gemini polish if key configured
    gemini_text = _optional_gemini_reply(message, settings, parsed)

    if intent == "card":
        reply = gemini_text or (
            f"You can save {settings['artist_name']} & {settings['company_name']} directly to your phone contacts "
            f"in one tap ({settings['phone_car']} • {settings['email_car']}). Tap **Open Digital Business Card** below to download the `.vcf` contact card!"
        )
        return {
            "reply": reply,
            "intent": "card",
            "extracted": ex,
            "action": {"type": "open_card", "label": "Open & Download Business Card (.vcf)"},
            "suggestions": ["Book an Airport Transfer", "Book Bass Guitar for an event", "Show pricing estimates"],
        }

    if intent == "ride":
        svc = ex.get("ride_service_type", "point_to_point").replace("_", " ").title()
        trip = "Round-Trip" if ex.get("trip_type") == "round_trip" else "One-Way"
        est_hint = "Airport Executive Transfers typically start around $145–$185+ and Hourly Charters around $95/hr (3-hr min) — final pricing is tailored in your personal quote."
        summary_bits = [f"{svc} ({trip})"]
        if ex.get("pickup_address"):
            summary_bits.append(f"from {ex['pickup_address']}")
        if ex.get("dropoff_address"):
            summary_bits.append(f"to {ex['dropoff_address']}")
        if ex.get("date"):
            summary_bits.append(f"on {ex['date']}")
        if ex.get("time"):
            summary_bits.append(f"at {ex['time']}")
        if ex.get("flight_number"):
            summary_bits.append(f"(Flight {ex['flight_number']})")

        reply = gemini_text or (
            f"I'd love to help arrange your **{' '.join(summary_bits)}** with **{settings['company_name']}**. "
            f"{est_hint} Tap **Auto-Fill Ride Form** below and I'll pre-populate your itinerary so you can submit in seconds without creating an account."
        )
        return {
            "reply": reply,
            "intent": "ride",
            "extracted": ex,
            "action": {"type": "fill_ride", "label": "Auto-Fill Ride Booking Form →", "route": "/book-ride"},
            "suggestions": ["Make it a round-trip", "Add JFK flight DL 412 Terminal 4", "Save Business Card (.vcf)"],
        }

    if intent == "music":
        inst_map = {
            "keyboards": "Keyboards & Piano",
            "bass_guitar": "Bass Guitar",
            "lead_guitar": "Lead Guitar",
            "drums": "Drums & Percussion",
            "multi_instrument": "Multi-Instrumentalist / MD",
        }
        inst_label = inst_map.get(ex.get("instrument_requested", "multi_instrument"), "Multi-Instrumentalist")
        ev_label = ex.get("music_event_type", "live_performance").replace("_", " ").title()
        reply = gemini_text or (
            f"**{settings['artist_name']}** performs professionally on **Keyboards, Bass Guitar, Lead Guitar, and Drums**! "
            f"I prepared your **{ev_label}** request for **{inst_label}**"
            + (f" at **{ex['venue_name']}**" if ex.get("venue_name") else "")
            + (f" on **{ex['date']}**" if ex.get("date") else "")
            + ". Live sets typically start around $650+ and session/sub work around $110/hr (final quote tailored to your event & backline). Tap **Auto-Fill Music Booking** below to continue!"
        )
        return {
            "reply": reply,
            "intent": "music",
            "extracted": ex,
            "action": {"type": "fill_music", "label": f"Auto-Fill Music Form ({inst_label}) →", "route": "/book-music"},
            "suggestions": ["Audition all 4 instruments", "Book Keyboards for a wedding", "Book a Black Car for our event too"],
        }

    # General welcome / pricing / overview
    reply = gemini_text or (
        f"Welcome to **{settings['company_name']}** & **{settings['artist_name']}**! Tell me what you're planning — for example:\n"
        f"• *\"JFK Terminal 4 airport pickup to Manhattan tomorrow at 3pm, flight DL 412, 2 passengers\"*\n"
        f"• *\"Need a bass player for a wedding reception next Saturday 6pm–9pm\"*\n"
        f"• *\"Download your digital business card\"*\n"
        f"I'll extract your details and pre-fill the right booking form for you in one tap!"
    )
    return {
        "reply": reply,
        "intent": "general",
        "extracted": ex,
        "action": None,
        "suggestions": [
            "Airport pickup from JFK Terminal 4 tomorrow at 2pm",
            "Book Bass Guitar for a wedding reception",
            "Book Keyboards for a corporate gala",
            "Download Business Card (.vcf)",
        ],
    }
