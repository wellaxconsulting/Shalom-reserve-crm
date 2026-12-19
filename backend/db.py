from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from backend.config import Settings
from backend.security import generate_token, hash_password, normalize_email, normalize_phone, utc_now, utc_now_iso


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    path = db_path or Settings.SQLITE_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    return conn


def run_migrations(db_path: Optional[Path] = None) -> None:
    conn = get_connection(db_path)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        applied = {
            r["version"] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }
        migration_files = sorted(Settings.MIGRATIONS_DIR.glob("*.sql"))
        for mig in migration_files:
            if mig.name in applied:
                continue
            sql = mig.read_text(encoding="utf-8")
            conn.executescript(sql)
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (mig.name, utc_now_iso()),
            )
    finally:
        conn.close()


def seed_demo_data(db_path: Optional[Path] = None) -> None:
    """
    Initialize database records safely by environment:
    - Production (APP_ENV=production): ZERO sample customers, ZERO sample bookings, ZERO public demo passwords.
      Provisions clean business settings, starter templates/portfolio, and a single Super Admin from env vars.
    - Development / Test: Seeds clearly labeled demo accounts, contacts, and sample bookings.
    """
    if Settings.APP_ENV == "production":
        _bootstrap_production_data(db_path)
        return

    conn = get_connection(db_path)
    try:
        now_iso = utc_now_iso()
        existing_owner = conn.execute(
            "SELECT id FROM users WHERE role IN ('super_admin', 'owner') LIMIT 1"
        ).fetchone()
        if existing_owner:
            # Ensure newer multi-role demo accounts (admin & rider) exist on migrated DBs too
            _ensure_multi_role_demo_accounts(conn, now_iso)
            return

        conn.execute("BEGIN IMMEDIATE")

        # 1. Seed Staff & Portal Users (Super Admin, Operations Admin, 2 Drivers, Demo Rider)
        owner_cur = conn.execute(
            """INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at)
               VALUES (?, ?, ?, 'super_admin', ?, 1, ?)""",
            (
                "owner@shalomreserve.local",
                hash_password("OwnerDemo!2026"),
                "Daniel Clermond (Super Admin / Owner)",
                "(516) 673-3557",
                now_iso,
            ),
        )
        owner_id = owner_cur.lastrowid

        conn.execute(
            """INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at)
               VALUES (?, ?, ?, 'admin', ?, 1, ?)""",
            (
                "admin@shalomreserve.local",
                hash_password("AdminDemo!2026"),
                "Sarah Jenkins (Operations Admin)",
                "(516) 673-3557",
                now_iso,
            ),
        )

        d1_cur = conn.execute(
            """INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at)
               VALUES (?, ?, ?, 'driver', ?, 1, ?)""",
            (
                "driver1@shalomreserve.local",
                hash_password("DriverDemo!2026"),
                "Devon Brooks (Chauffeur)",
                "(555) 010-2411",
                now_iso,
            ),
        )
        driver1_id = d1_cur.lastrowid

        d2_cur = conn.execute(
            """INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at)
               VALUES (?, ?, ?, 'driver', ?, 1, ?)""",
            (
                "driver2@shalomreserve.local",
                hash_password("DriverDemo!2026"),
                "Andre Morales (Chauffeur)",
                "(555) 010-2422",
                now_iso,
            ),
        )
        driver2_id = d2_cur.lastrowid

        # Demo Rider account matching Elena Vance's contact email so Rider Dashboard shows real bookings
        conn.execute(
            """INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at)
               VALUES (?, ?, ?, 'rider', ?, 1, ?)""",
            (
                "elena.vance@example.com",
                hash_password("RiderDemo!2026"),
                "[Sample] Elena Vance (Rider)",
                "(555) 201-4410",
                now_iso,
            ),
        )

        # 2. Seed Business Settings (Shalom Reserve logos + clearly labeled sample content)
        social_json = json.dumps(
            {
                "instagram": "https://instagram.com/shalomreserve.sample",
                "youtube": "https://youtube.com/@shalomreserve.sample",
                "spotify": "https://open.spotify.com",
                "linkedin": "https://linkedin.com",
                "website": "",
            }
        )
        conn.execute(
            """INSERT OR REPLACE INTO business_settings (
                id, company_name, artist_name, tagline_car, tagline_music,
                logo_light_url, logo_dark_url, artist_logo_url,
                phone_car, phone_music, email_car, email_music,
                service_area, business_hours, timezone, social_links_json,
                instant_ride_confirmation,
                default_ride_buffer_min, default_ride_duration_min,
                default_music_travel_min, default_music_setup_min,
                default_music_soundcheck_min, default_music_loadout_min,
                epk_headline, epk_bio, epk_location, epk_press_photo_url,
                epk_stage_rider_summary, is_sample_content, updated_at
            ) VALUES (
                1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0,
                30, 60, 45, 45, 30, 30, ?, ?, ?, ?, ?, 1, ?
            )""",
            (
                "Shalom Reserve",
                "Daniel Clermond",
                "Private Black Car & Executive Chauffeur Service",
                "Multi-Instrumentalist — Keyboards • Bass Guitar • Lead Guitar • Drums",
                "/assets/brand/shalom-reserve-light.png",
                "/assets/brand/shalom-reserve-dark.jpg",
                "/assets/brand/shalom-reserve-dark.jpg",
                "(516) 673-3557",
                "(516) 673-3557",
                "srdanielclermond@gmail.com",
                "srdanielclermond@gmail.com",
                "[Sample Area] Tri-State Metro, Major Airports (JFK, LGA, EWR) & Private Events",
                "24/7 Chauffeur Dispatch by Reservation • Music Desk 9:00 AM – 9:00 PM",
                "America/New_York",
                social_json,
                "[Sample EPK] Live & Session Multi-Instrumentalist",
                "[Sample Content — Edit in CRM Settings] Expressive live and studio multi-instrumentalist performing on keyboards, 5-string bass guitar, lead guitar, and drums. Trusted for luxury weddings, corporate galas, touring band substitutions, rehearsals, and studio tracking with punctual white-glove professionalism.",
                "[Sample Location] New York / Tri-State Metro",
                "/assets/daniel/daniel-press-portrait.jpg",
                "[Sample Rider] Dedicated 20A stage power, stereo DI lines (keys/bass/guitar), monitor wedge or IEM feed, and 45-min load-in + 30-min soundcheck prior to doors.",
                now_iso,
            ),
        )

        # 3. Seed Quote Templates
        templates = [
            (
                "[Sample] Airport Executive Transfer",
                "ride",
                "One-way luxury black car airport pickup with flight tracking & 45-min wait grace.",
                25,
                [
                    {"category": "base", "description": "Executive Black Car Base Fare", "quantity": 1, "unit_price_cents": 14500},
                    {"category": "tolls", "description": "Estimated Tolls & Tunnel Surcharge", "quantity": 1, "unit_price_cents": 1800},
                    {"category": "parking", "description": "Airport Meet & Greet / Terminal Fee", "quantity": 1, "unit_price_cents": 1500},
                ],
            ),
            (
                "[Sample] Hourly Executive Chauffeur (3 Hr Min)",
                "ride",
                "Dedicated chauffeur and black SUV/sedan for corporate roadshows or evening events.",
                30,
                [
                    {"category": "hourly", "description": "Chauffeur Hourly Charter (3 hrs)", "quantity": 3, "unit_price_cents": 9500},
                    {"category": "extra", "description": "Refreshments & Executive Amenities", "quantity": 1, "unit_price_cents": 0},
                ],
            ),
            (
                "[Sample] Live Performance Set (3 Hours)",
                "music",
                "Full live instrumental set including setup, soundcheck, and performance.",
                50,
                [
                    {"category": "base", "description": "Live Multi-Instrumentalist Fee (3 hrs)", "quantity": 1, "unit_price_cents": 65000},
                    {"category": "extra", "description": "Rig / Backline Transport & Setup", "quantity": 1, "unit_price_cents": 12500},
                ],
            ),
            (
                "[Sample] Studio Session / Band Sub (Half Day)",
                "music",
                "Sight-reading or by-ear tracking and short-notice band substitution.",
                50,
                [
                    {"category": "hourly", "description": "Session / Sub Hourly Rate (4 hrs)", "quantity": 4, "unit_price_cents": 11000},
                    {"category": "extra", "description": "Chart Prep & Rig Cartage", "quantity": 1, "unit_price_cents": 6000},
                ],
            ),
        ]
        for name, btype, desc, dep_pct, items in templates:
            conn.execute(
                """INSERT INTO quote_templates (name, booking_type, description, default_deposit_pct, items_json, is_active, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
                (name, btype, desc, dep_pct, json.dumps(items), now_iso, now_iso),
            )

        # 4. Seed Artist Portfolio Items (Keyboards, Bass Guitar, Lead Guitar, Drums + Press Photo)
        portfolio_seed = [
            (
                "keyboards",
                "audio",
                "[Sample] Warm Rhodes & Maj9 Cocktail Groove",
                "Keyboards • Solo & Ensemble Voicings",
                "Expressive Rhodes & grand piano voicings suited for luxury receptions, cocktail hours, and R&B/gospel live sets.",
                "/assets/samples/sample-keyboards-rhodes.wav",
                "/assets/daniel/daniel-keyboards.jpg",
                "Sample Studio Recording",
                "0:06",
                1,
                1,
                1,
                1,
            ),
            (
                "keyboards",
                "video",
                "[Sample] Live Gala Keyboard Rig Showcase",
                "Yamaha Montage + MOX8 Performance",
                "Replace with your YouTube or Vimeo live clip URL or upload a video directly in the CRM Portfolio Editor.",
                "https://www.youtube.com/embed/jfKfPfyJRdk",
                "/assets/daniel/daniel-live-band-keys.jpg",
                "Sample Ballroom Showcase",
                "Live Reel",
                1,
                0,
                1,
                2,
            ),
            (
                "bass_guitar",
                "audio",
                "[Sample] 5-String Neo-Soul & Funk Pocket",
                "Bass Guitar • Fingerstyle & Tight Groove",
                "Locked-in 5-string bass line demonstrating low-end warmth, ghost-note articulation, and band-leading feel.",
                "/assets/samples/sample-bass-groove.wav",
                "/assets/daniel/daniel-bass-guitar.jpg",
                "Sample Live Room Session",
                "0:06",
                1,
                1,
                1,
                3,
            ),
            (
                "lead_guitar",
                "audio",
                "[Sample] Clean Jazz-Soul Melodic Phrase",
                "Lead Guitar • Hollow-Body & Modern Tone",
                "Melodic lead guitar phrasing tailored for weddings, corporate jazz ensembles, gospel sets, and studio overdubs.",
                "/assets/samples/sample-lead-guitar.wav",
                "/assets/daniel/daniel-lead-guitar.jpg",
                "Sample Studio Take",
                "0:06",
                1,
                1,
                1,
                4,
            ),
            (
                "drums",
                "audio",
                "[Sample] 96 BPM Live Pocket Groove",
                "Drums • Acoustic Kit & Click-Tight Feel",
                "Crisp pocket drumming with dynamic control for weddings, worship events, R&B showcases, and band substitutions.",
                "/assets/samples/sample-drums-pocket.wav",
                "/assets/daniel/daniel-drums.jpg",
                "Sample Tracking Room",
                "0:05",
                1,
                1,
                1,
                5,
            ),
            (
                "press",
                "photo",
                "Daniel Clermond — Official Press Portrait",
                "High-Resolution Promo Image",
                "Official promotional artist portrait. Upload additional press photos in the CRM Portfolio tab and toggle public visibility anytime.",
                "/assets/daniel/daniel-press-portrait.jpg",
                "/assets/daniel/daniel-press-portrait.jpg",
                "EPK Press Kit",
                "Photo",
                1,
                1,
                0,
                6,
            ),
            (
                "bass_guitar",
                "photo",
                "[Sample] Private Rehearsal Draft (Hidden)",
                "CRM-Only Draft Media",
                "Example of a portfolio item marked hidden (not public) so you can test toggling public visibility in the CRM.",
                "/assets/daniel/daniel-bass-guitar.jpg",
                "/assets/daniel/daniel-bass-guitar.jpg",
                "Internal Archive",
                "Draft",
                0,
                0,
                1,
                7,
            ),
        ]
        for item in portfolio_seed:
            conn.execute(
                """INSERT INTO portfolio_items (
                    instrument, media_type, title, subtitle, description,
                    media_url, thumbnail_url, venue_or_context, duration_label,
                    is_public, is_featured, is_sample, sort_order, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (*item, now_iso, now_iso),
            )

        # 5. Seed Clearly Labeled Demo Contacts
        contacts_seed = [
            (
                "[Sample] Elena Vance",
                "elena.vance@example.com",
                "(555) 201-4410",
                "Vance Capital Advisors",
                "public_web",
                "VIP corporate traveler. Prefers quiet cabin, chilled sparkling water, and JFK Terminal 4 curbside pickup.",
            ),
            (
                "[Sample] Jordan Ellis",
                "jordan.ellis@example.com",
                "(555) 304-8821",
                "The Mercer Ballroom",
                "artist_epk",
                "Event producer booking live jazz/soul sets and corporate receptions. Pays 50% deposit promptly.",
            ),
            (
                "[Sample] Naomi Sterling",
                "naomi.sterling@example.com",
                "(555) 488-1920",
                "Sterling Events & Weddings",
                "referral",
                "Books both bridal party black car transfers and ceremony/cocktail live musicians.",
            ),
        ]
        contact_ids = []
        for full_name, email, phone, org, src, notes in contacts_seed:
            cur = conn.execute(
                """INSERT INTO contacts (full_name, email, email_norm, phone, phone_norm, company_or_venue, lead_source, private_notes, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (full_name, email, normalize_email(email), phone, normalize_phone(phone), org, src, notes, now_iso, now_iso),
            )
            contact_ids.append(cur.lastrowid)

        # Helper to compute clean future UTC dates relative to today
        base_day = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)

        # Booking 1: Today's confirmed ride assigned to Driver 1 (Devon Brooks)
        r1_start = (base_day + timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r1_end = (base_day + timedelta(hours=19, minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r1_bstart = (base_day + timedelta(hours=17, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r1_bend = (base_day + timedelta(hours=19, minutes=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
        b1 = conn.execute(
            """INSERT INTO bookings (
                reference_code, booking_type, contact_id, status, payment_status,
                assigned_driver_id, owner_resource_id, customer_portal_token, lead_source,
                ride_service_type, trip_type, pickup_address, dropoff_address, stops_json,
                flight_number, airport_terminal, passengers, luggage, estimated_duration_min,
                special_instructions, quote_notes, quote_reviewed, quote_sent_at,
                subtotal_cents, discount_cents, total_cents, deposit_cents, amount_paid_cents, balance_due_cents,
                primary_start_at, primary_end_at, gcal_sync_status, internal_notes, created_at, updated_at
            ) VALUES (
                'SR-R-2026-1001', 'ride', ?, 'driver_assigned', 'deposit_paid',
                ?, ?, ?, 'public_web',
                'airport_transfer', 'one_way', 'JFK International Airport', '432 Park Ave, New York, NY', '[]',
                'DL 412', 'Terminal 4', 2, 3, 75,
                'Please text upon landing. Meet outside Arrivals Door B.',
                'Includes airport meet & greet and estimated bridge toll.', 1, ?,
                18500, 0, 18500, 5000, 5000, 13500,
                ?, ?, 'not_connected',
                'PRIVATE OWNER NOTE: Corporate account billing target for Q1 — high margin client.',
                ?, ?
            )""",
            (contact_ids[0], driver1_id, owner_id, generate_token(24), now_iso, r1_start, r1_end, now_iso, now_iso),
        ).lastrowid
        conn.execute(
            """INSERT INTO booking_legs (booking_id, leg_type, pickup_address, dropoff_address, start_at, end_at, buffer_before_min, buffer_after_min, blocked_start_at, blocked_end_at, assigned_user_id)
               VALUES (?, 'outbound', 'JFK International Airport', '432 Park Ave, New York, NY', ?, ?, 30, 30, ?, ?, ?)""",
            (b1, r1_start, r1_end, r1_bstart, r1_bend, driver1_id),
        )
        conn.execute(
            """INSERT INTO quote_line_items (booking_id, category, description, quantity, unit_price_cents, total_cents, sort_order)
               VALUES (?, 'base', 'Executive Sedan Airport Transfer', 1, 15000, 15000, 0),
                      (?, 'tolls', 'Bridge & Tunnel Toll', 1, 2000, 2000, 1),
                      (?, 'parking', 'Terminal Curbside / Meet & Greet', 1, 1500, 1500, 2)""",
            (b1, b1, b1),
        )
        conn.execute(
            """INSERT INTO payments (booking_id, payment_type, provider, status, amount_cents, provider_reference, notes, recorded_by_user_id, created_at)
               VALUES (?, 'deposit', 'manual', 'succeeded', 5000, 'MANUAL-ZELLE-1001', 'Sample deposit recorded via Zelle', ?, ?)""",
            (b1, owner_id, now_iso),
        )

        # Booking 2: Tomorrow's ride assigned to Driver 2 (Andre Morales) — for testing driver isolation!
        r2_start = (base_day + timedelta(days=1, hours=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r2_end = (base_day + timedelta(days=1, hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r2_bstart = (base_day + timedelta(days=1, hours=14, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r2_bend = (base_day + timedelta(days=1, hours=18, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        b2 = conn.execute(
            """INSERT INTO bookings (
                reference_code, booking_type, contact_id, status, payment_status,
                assigned_driver_id, owner_resource_id, customer_portal_token, lead_source,
                ride_service_type, trip_type, pickup_address, dropoff_address, stops_json,
                passengers, luggage, estimated_duration_min,
                special_instructions, quote_notes, quote_reviewed, quote_sent_at,
                subtotal_cents, discount_cents, total_cents, deposit_cents, amount_paid_cents, balance_due_cents,
                primary_start_at, primary_end_at, gcal_sync_status, internal_notes, created_at, updated_at
            ) VALUES (
                'SR-R-2026-1002', 'ride', ?, 'driver_assigned', 'paid',
                ?, ?, ?, 'referral',
                'hourly_chauffeur', 'one_way', 'The Plaza Hotel, New York, NY', 'Lincoln Center, New York, NY', '["SoHo Boutique Stop"]',
                3, 1, 180,
                'Evening gala transport with wait-and-return.',
                '3-hour executive charter.', 1, ?,
                28500, 0, 28500, 10000, 28500, 0,
                ?, ?, 'not_connected',
                'PRIVATE OWNER NOTE: Driver 1 must NEVER see this ride or note.',
                ?, ?
            )""",
            (contact_ids[2], driver2_id, owner_id, generate_token(24), now_iso, r2_start, r2_end, now_iso, now_iso),
        ).lastrowid
        conn.execute(
            """INSERT INTO booking_legs (booking_id, leg_type, pickup_address, dropoff_address, start_at, end_at, buffer_before_min, buffer_after_min, blocked_start_at, blocked_end_at, assigned_user_id)
               VALUES (?, 'outbound', 'The Plaza Hotel, New York, NY', 'Lincoln Center, New York, NY', ?, ?, 30, 30, ?, ?, ?)""",
            (b2, r2_start, r2_end, r2_bstart, r2_bend, driver2_id),
        )
        conn.execute(
            """INSERT INTO payments (booking_id, payment_type, provider, status, amount_cents, provider_reference, notes, recorded_by_user_id, created_at)
               VALUES (?, 'full', 'manual', 'succeeded', 28500, 'MANUAL-WIRE-1002', 'Sample full payment recorded', ?, ?)""",
            (b2, owner_id, now_iso),
        )

        # Booking 3: Confirmed upcoming Music Gig for Owner (Keyboards) with travel/setup/soundcheck/loadout buffers
        m1_start = (base_day + timedelta(days=2, hours=23)).strftime("%Y-%m-%dT%H:%M:%SZ")  # 6:00 PM EST
        m1_end = (base_day + timedelta(days=3, hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")     # 9:00 PM EST
        # travel_before(45) + setup(45) + soundcheck(30) = 120 min before; loadout(30) + travel_after(45) = 75 min after
        m1_bstart = (base_day + timedelta(days=2, hours=21)).strftime("%Y-%m-%dT%H:%M:%SZ")
        m1_bend = (base_day + timedelta(days=3, hours=3, minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        b3 = conn.execute(
            """INSERT INTO bookings (
                reference_code, booking_type, contact_id, status, payment_status,
                assigned_driver_id, owner_resource_id, customer_portal_token, lead_source,
                music_event_type, venue_name, venue_address, instrument_requested, music_style,
                budget_range, production_backline_notes,
                travel_before_min, setup_min, soundcheck_min, loadout_min, travel_after_min,
                quote_notes, quote_reviewed, quote_sent_at,
                subtotal_cents, discount_cents, total_cents, deposit_cents, amount_paid_cents, balance_due_cents,
                primary_start_at, primary_end_at, gcal_sync_status, internal_notes, created_at, updated_at
            ) VALUES (
                'SR-M-2026-2001', 'music', ?, 'confirmed', 'deposit_paid',
                NULL, ?, ?, 'artist_epk',
                'private_corporate', 'The Mercer Ballroom', '147 Mercer St, New York, NY', 'keyboards', 'Jazz / Neo-Soul',
                '$750 - $1,000', 'Venue provides stereo DI and QSC monitor wedge. Bringing Nord Stage 4.',
                45, 45, 30, 30, 45,
                'Includes 3-hour live keyboard set, load-in, and soundcheck.', 1, ?,
                82500, 0, 82500, 41250, 41250, 41250,
                ?, ?, 'not_connected',
                'PRIVATE ARTIST NOTE: Confirm parking validation with Jordan 24h before load-in.',
                ?, ?
            )""",
            (contact_ids[1], owner_id, generate_token(24), now_iso, m1_start, m1_end, now_iso, now_iso),
        ).lastrowid
        conn.execute(
            """INSERT INTO booking_legs (booking_id, leg_type, pickup_address, dropoff_address, start_at, end_at, buffer_before_min, buffer_after_min, blocked_start_at, blocked_end_at, assigned_user_id)
               VALUES (?, 'performance', 'The Mercer Ballroom', '147 Mercer St, New York, NY', ?, ?, 120, 75, ?, ?, ?)""",
            (b3, m1_start, m1_end, m1_bstart, m1_bend, owner_id),
        )
        conn.execute(
            """INSERT INTO quote_line_items (booking_id, category, description, quantity, unit_price_cents, total_cents, sort_order)
               VALUES (?, 'base', 'Live Keyboard Performance (3 Hours)', 1, 70000, 70000, 0),
                      (?, 'extra', 'Keyboard Rig & Cartage', 1, 12500, 12500, 1)""",
            (b3, b3),
        )
        conn.execute(
            """INSERT INTO payments (booking_id, payment_type, provider, status, amount_cents, provider_reference, notes, recorded_by_user_id, created_at)
               VALUES (?, 'deposit', 'manual', 'succeeded', 41250, 'MANUAL-ACH-2001', '50% retainer deposit received', ?, ?)""",
            (b3, owner_id, now_iso),
        )

        # Booking 4: New Ride Request awaiting quote (for Dashboard "New Inquiries")
        r4_start = (base_day + timedelta(days=4, hours=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r4_end = (base_day + timedelta(days=4, hours=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r4_bstart = (base_day + timedelta(days=4, hours=13, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r4_bend = (base_day + timedelta(days=4, hours=15, minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        b4 = conn.execute(
            """INSERT INTO bookings (
                reference_code, booking_type, contact_id, status, payment_status,
                assigned_driver_id, owner_resource_id, customer_portal_token, lead_source,
                ride_service_type, trip_type, pickup_address, dropoff_address, stops_json,
                flight_number, airport_terminal, passengers, luggage, estimated_duration_min,
                special_instructions, primary_start_at, primary_end_at, gcal_sync_status,
                internal_notes, created_at, updated_at
            ) VALUES (
                'SR-R-2026-1003', 'ride', ?, 'new_request', 'unpaid',
                NULL, ?, ?, 'public_web',
                'airport_transfer', 'one_way', '100 Hudson St, New York, NY', 'Newark Liberty International Airport (EWR)', '[]',
                'UA 1908', 'Terminal C', 1, 2, 60,
                'Early morning departure, please arrive 10 minutes early.',
                ?, ?, 'not_connected',
                'Sample incoming ride request ready for owner review and quoting.',
                ?, ?
            )""",
            (contact_ids[0], owner_id, generate_token(24), r4_start, r4_end, now_iso, now_iso),
        ).lastrowid
        conn.execute(
            """INSERT INTO booking_legs (booking_id, leg_type, pickup_address, dropoff_address, start_at, end_at, buffer_before_min, buffer_after_min, blocked_start_at, blocked_end_at, assigned_user_id)
               VALUES (?, 'outbound', '100 Hudson St, New York, NY', 'Newark Liberty International Airport (EWR)', ?, ?, 30, 30, ?, ?, ?)""",
            (b4, r4_start, r4_end, r4_bstart, r4_bend, owner_id),
        )

        # Booking 5: Quoted Music Inquiry awaiting response (for Dashboard "Quotes Waiting")
        m2_start = (base_day + timedelta(days=6, hours=22)).strftime("%Y-%m-%dT%H:%M:%SZ")
        m2_end = (base_day + timedelta(days=7, hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        m2_bstart = (base_day + timedelta(days=6, hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
        m2_bend = (base_day + timedelta(days=7, hours=2, minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        b5 = conn.execute(
            """INSERT INTO bookings (
                reference_code, booking_type, contact_id, status, payment_status,
                assigned_driver_id, owner_resource_id, customer_portal_token, lead_source,
                music_event_type, venue_name, venue_address, instrument_requested, music_style,
                budget_range, production_backline_notes,
                travel_before_min, setup_min, soundcheck_min, loadout_min, travel_after_min,
                quote_notes, quote_reviewed, quote_sent_at,
                subtotal_cents, discount_cents, total_cents, deposit_cents, amount_paid_cents, balance_due_cents,
                primary_start_at, primary_end_at, gcal_sync_status, internal_notes, created_at, updated_at
            ) VALUES (
                'SR-M-2026-2002', 'music', ?, 'quoted', 'deposit_due',
                NULL, ?, ?, 'referral',
                'wedding', 'The Glasshouse Loft', '660 12th Ave, New York, NY', 'lead_guitar', 'Acoustic Soul & Modern Standards',
                '$800 - $1,200', 'Ceremony + cocktail hour solo guitar & looper.',
                45, 30, 30, 30, 45,
                'Includes custom song arrangement for processional.', 1, ?,
                95000, 5000, 90000, 45000, 0, 90000,
                ?, ?, 'not_connected',
                'Follow up in 48 hours regarding song list.',
                ?, ?
            )""",
            (contact_ids[2], owner_id, generate_token(24), now_iso, m2_start, m2_end, now_iso, now_iso),
        ).lastrowid
        conn.execute(
            """INSERT INTO booking_legs (booking_id, leg_type, pickup_address, dropoff_address, start_at, end_at, buffer_before_min, buffer_after_min, blocked_start_at, blocked_end_at, assigned_user_id)
               VALUES (?, 'performance', 'The Glasshouse Loft', '660 12th Ave, New York, NY', ?, ?, 105, 75, ?, ?, ?)""",
            (b5, m2_start, m2_end, m2_bstart, m2_bend, owner_id),
        )
        conn.execute(
            """INSERT INTO quote_line_items (booking_id, category, description, quantity, unit_price_cents, total_cents, sort_order)
               VALUES (?, 'base', 'Wedding Ceremony & Cocktail Lead Guitar', 1, 95000, 95000, 0),
                      (?, 'discount', 'Repeat Partner Courtesy Credit', 1, -5000, -5000, 1)""",
            (b5, b5),
        )

        # Seed Follow-up Tasks
        tasks = [
            (b4, contact_ids[0], "[Sample] Review & send airport transfer quote for SR-R-2026-1003", (base_day + timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ"), "high"),
            (b5, contact_ids[2], "[Sample] Follow up with Naomi Sterling on wedding guitar quote", (base_day + timedelta(days=1, hours=16)).strftime("%Y-%m-%dT%H:%M:%SZ"), "normal"),
            (b3, contact_ids[1], "[Sample] Confirm venue loading dock & soundcheck call time", (base_day + timedelta(days=1, hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ"), "normal"),
        ]
        for bid, cid, title, due, prio in tasks:
            conn.execute(
                """INSERT INTO follow_up_tasks (booking_id, contact_id, title, due_at, status, priority, assigned_user_id, created_at)
                   VALUES (?, ?, ?, ?, 'open', ?, ?, ?)""",
                (bid, cid, title, due, prio, owner_id, now_iso),
            )

        # Seed Audit Log entries
        for bid, ref in [(b1, "SR-R-2026-1001"), (b2, "SR-R-2026-1002"), (b3, "SR-M-2026-2001")]:
            conn.execute(
                """INSERT INTO audit_logs (entity_type, entity_id, action, actor_user_id, actor_label, changes_json, created_at)
                   VALUES ('booking', ?, 'seeded_demo', ?, 'System Demo Seed', ?, ?)""",
                (bid, owner_id, json.dumps({"reference_code": ref, "sample": True}), now_iso),
            )

        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _bootstrap_production_data(db_path: Optional[Path] = None) -> None:
    """Production bootstrap: clean settings + env-configured Super Admin ONLY (zero sample customers or demo passwords)."""
    import os
    import secrets as _secrets

    conn = get_connection(db_path)
    try:
        now_iso = utc_now_iso()
        conn.execute("BEGIN IMMEDIATE")

        # 1. Provision initial Super Admin if no super_admin/owner exists
        existing_admin = conn.execute(
            "SELECT id FROM users WHERE role IN ('super_admin', 'owner') LIMIT 1"
        ).fetchone()
        if not existing_admin:
            admin_email = normalize_email(os.environ.get("BOOTSTRAP_ADMIN_EMAIL") or "srdanielclermond@gmail.com")
            admin_pw = (os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or "").strip()
            generated = False
            if len(admin_pw) < 10:
                admin_pw = _secrets.token_urlsafe(16)
                generated = True
            conn.execute(
                """INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at)
                   VALUES (?, ?, 'Daniel Clermond (Super Admin)', 'super_admin', '(516) 673-3557', 1, ?)""",
                (admin_email, hash_password(admin_pw), now_iso),
            )
            if generated:
                print(
                    f"[BOOTSTRAP] Created initial Super Admin ({admin_email}) with one-time generated password: {admin_pw}\n"
                    "[BOOTSTRAP] Sign in and rotate this password immediately, or set BOOTSTRAP_ADMIN_PASSWORD before first boot."
                )
            else:
                print(f"[BOOTSTRAP] Initialized Super Admin account: {admin_email}")

        # 2. Ensure clean production business_settings exist (no sample notice banner)
        if not conn.execute("SELECT 1 FROM business_settings WHERE id = 1").fetchone():
            social_json = json.dumps({"instagram": "", "youtube": "", "spotify": "", "linkedin": "", "website": ""})
            conn.execute(
                """INSERT INTO business_settings (
                    id, company_name, artist_name, tagline_car, tagline_music,
                    logo_light_url, logo_dark_url, artist_logo_url,
                    phone_car, phone_music, email_car, email_music,
                    service_area, business_hours, timezone, social_links_json,
                    instant_ride_confirmation,
                    default_ride_buffer_min, default_ride_duration_min,
                    default_music_travel_min, default_music_setup_min,
                    default_music_soundcheck_min, default_music_loadout_min,
                    epk_headline, epk_bio, epk_location, epk_press_photo_url,
                    epk_stage_rider_summary, black_car_domain, artist_domain,
                    is_sample_content, updated_at
                ) VALUES (
                    1, 'Shalom Reserve', 'Daniel Clermond',
                    'Private Black Car & Executive Chauffeur Service',
                    'Multi-Instrumentalist — Keyboards • Bass Guitar • Lead Guitar • Drums',
                    '/assets/brand/shalom-reserve-light.png',
                    '/assets/brand/shalom-reserve-dark.jpg',
                    '/assets/brand/shalom-reserve-dark.jpg',
                    '(516) 673-3557', '(516) 673-3557',
                    'srdanielclermond@gmail.com', 'srdanielclermond@gmail.com',
                    'New York Tri-State Metro, Long Island & Major Airports (JFK, LGA, EWR)',
                    '24/7 Chauffeur Dispatch by Reservation • Music Desk 9:00 AM – 9:00 PM',
                    'America/New_York', ?, 0,
                    30, 60, 45, 45, 30, 30,
                    'Live & Studio Multi-Instrumentalist',
                    'Versatile live and studio multi-instrumentalist performing on keyboards, bass guitar, lead guitar, and drums for weddings, corporate events, band substitutions, rehearsals, and studio sessions.',
                    'New York / Long Island Metro',
                    '/assets/daniel/daniel-press-portrait.jpg',
                    'Clean stage power, balanced DI/monitor mix, and 45-minute setup + 30-minute soundcheck window.',
                    'shalomreserve.com', 'danielclermond.com', 0, ?
                )""",
                (social_json, now_iso),
            )

        # 3. Starter Quote Templates (pricing helpers only, zero customer data)
        if conn.execute("SELECT COUNT(*) FROM quote_templates").fetchone()[0] == 0:
            for name, btype, desc, dep_pct, items in [
                ("Airport Executive Transfer", "ride", "One-way executive sedan airport pickup with flight tracking.", 25,
                 [{"category": "base", "description": "Executive Black Car Transfer", "quantity": 1, "unit_price_cents": 14500}]),
                ("Hourly Executive Chauffeur (3 Hr Min)", "ride", "Dedicated black car and chauffeur charter.", 30,
                 [{"category": "hourly", "description": "Chauffeur Hourly Charter (3 hrs)", "quantity": 3, "unit_price_cents": 9500}]),
                ("Live Music Set (3 Hours)", "music", "Live multi-instrumentalist performance including load-in and soundcheck.", 50,
                 [{"category": "base", "description": "Live Multi-Instrumentalist Performance (3 hrs)", "quantity": 1, "unit_price_cents": 65000}]),
            ]:
                conn.execute(
                    """INSERT INTO quote_templates (name, booking_type, description, default_deposit_pct, items_json, is_active, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, 1, ?, ?)""",
                    (name, btype, desc, dep_pct, json.dumps(items), now_iso, now_iso),
                )

        # 4. Seed Daniel Clermond's 7 Real Portfolio Photos in fresh production DBs
        if conn.execute("SELECT COUNT(*) FROM portfolio_items").fetchone()[0] == 0:
            real_photos = [
                ("press", "photo", "Daniel Clermond — Official Artist Portrait", "Executive Press Photo",
                 "Official promotional portrait for weddings, corporate galas, church engagements, and live concert billing.",
                 "/assets/daniel/daniel-press-portrait.jpg", "/assets/daniel/daniel-press-portrait.jpg", "Official EPK", "Photo", 1, 1, 0, 1),
                ("keyboards", "photo", "Yamaha Keyboards — Studio & Live Rig", "Keyboards & Piano",
                 "Daniel Clermond performing on Yamaha keyboards with percussion accompaniment.",
                 "/assets/daniel/daniel-keyboards.jpg", "/assets/daniel/daniel-keyboards.jpg", "Keyboards Showcase", "Photo", 1, 1, 0, 2),
                ("bass_guitar", "photo", "Studio Bass Guitar Session Portrait", "Bass Guitar • Live & Tracking",
                 "Groove-driven electric bass performance for live bands, receptions, gospel sets, and studio tracking.",
                 "/assets/daniel/daniel-bass-guitar.jpg", "/assets/daniel/daniel-bass-guitar.jpg", "Studio Session", "Photo", 1, 1, 0, 3),
                ("lead_guitar", "photo", "Studio Lead Guitar Showcase", "Lead Guitar • Jazz, Soul & Contemporary",
                 "Expressive electric lead guitar tone for live stages, private events, and studio overdubs.",
                 "/assets/daniel/daniel-lead-guitar.jpg", "/assets/daniel/daniel-lead-guitar.jpg", "Studio Session", "Photo", 1, 1, 0, 4),
                ("drums", "photo", "Acoustic Drum Kit Studio Session", "Drums & Percussion",
                 "Pocket-focused acoustic drumming for live bands, worship engagements, weddings, and studio sessions.",
                 "/assets/daniel/daniel-drums.jpg", "/assets/daniel/daniel-drums.jpg", "Studio Session", "Photo", 1, 1, 0, 5),
                ("keyboards", "photo", "Live Dual-Tier Yamaha MOX8 & Montage Performance", "Live Ensemble & Band Direction",
                 "Performing live on dual Yamaha MOX8 and Montage keyboards alongside full band and percussion.",
                 "/assets/daniel/daniel-live-band-keys.jpg", "/assets/daniel/daniel-live-band-keys.jpg", "Live Band Performance", "Photo", 1, 1, 0, 6),
                ("keyboards", "photo", "Live Worship & Stage Yamaha Montage Set", "Live Performance • Keyboards",
                 "Live stage performance on Yamaha Montage with percussionists.",
                 "/assets/daniel/daniel-live-montage.jpg", "/assets/daniel/daniel-live-montage.jpg", "Live Stage", "Photo", 1, 0, 0, 7),
            ]
            for row in real_photos:
                conn.execute(
                    """INSERT INTO portfolio_items (
                        instrument, media_type, title, subtitle, description, media_url, thumbnail_url,
                        venue_or_context, duration_label, is_public, is_featured, is_sample, sort_order, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (*row, now_iso, now_iso),
                )

        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _ensure_multi_role_demo_accounts(conn, now_iso: str) -> None:
    """Ensure Super Admin name, Admin account, and Rider demo account exist on migrated DBs."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            "UPDATE users SET role = 'super_admin', full_name = 'Daniel Clermond (Super Admin / Owner)', phone = '(516) 673-3557' WHERE email = 'owner@shalomreserve.local'"
        )
        if not conn.execute("SELECT 1 FROM users WHERE email = 'admin@shalomreserve.local'").fetchone():
            conn.execute(
                """INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at)
                   VALUES ('admin@shalomreserve.local', ?, 'Sarah Jenkins (Operations Admin)', 'admin', '(516) 673-3557', 1, ?)""",
                (hash_password("AdminDemo!2026"), now_iso),
            )
        if not conn.execute("SELECT 1 FROM users WHERE email = 'elena.vance@example.com'").fetchone():
            conn.execute(
                """INSERT INTO users (email, password_hash, full_name, role, phone, is_active, created_at)
                   VALUES ('elena.vance@example.com', ?, '[Sample] Elena Vance (Rider)', 'rider', '(555) 201-4410', 1, ?)""",
                (hash_password("RiderDemo!2026"), now_iso),
            )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
