#!/usr/bin/env python3
"""
End-to-end automated verification suite for Shalom Reserve CRM.
Tests all 6 required scenarios plus concurrency, idempotency, quick-action safety,
round-trip two-leg blocking, portfolio visibility, CSV exports, and Stripe webhooks.
"""

from __future__ import annotations

import hashlib
import hmac
import http.cookiejar
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Configure isolated temporary test database before importing backend
TEST_TMP = Path(tempfile.mkdtemp(prefix="shalom_crm_test_"))
os.environ["APP_ENV"] = "test"
os.environ["SQLITE_DB_PATH"] = str(TEST_TMP / "test_crm.db")
# Ensure all optional external providers are disconnected by default for Scenario 6!
for env_k in [
    "GOOGLE_CALENDAR_ID", "GOOGLE_SERVICE_ACCOUNT_JSON_PATH", "GOOGLE_CLIENT_ID",
    "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN", "SMTP_HOST", "SMTP_USERNAME",
    "SMTP_PASSWORD", "SMTP_FROM_EMAIL", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN",
    "TWILIO_FROM_NUMBER", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "GOOGLE_MAPS_SERVER_API_KEY",
]:
    os.environ.pop(env_k, None)

from backend.config import Settings
Settings.SQLITE_DB_PATH = TEST_TMP / "test_crm.db"
Settings.APP_ENV = "test"

from backend.server import create_server


class ApiClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(self.cj),
        )
        self.csrf_token = ""

    def request(self, method: str, path: str, body=None, headers=None):
        url = f"{self.base_url}{path}"
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            if isinstance(body, (bytes, bytearray)):
                raw = bytes(body)
            else:
                raw = json.dumps(body).encode("utf-8")
                hdrs.setdefault("Content-Type", "application/json")
        if method != "GET" and self.csrf_token:
            hdrs.setdefault("X-CSRF-Token", self.csrf_token)
        req = urllib.request.Request(url, data=raw, method=method, headers=hdrs)
        try:
            with self.opener.open(req, timeout=10) as resp:
                data = resp.read()
                ct = resp.headers.get("Content-Type", "")
                parsed = json.loads(data.decode("utf-8")) if "application/json" in ct else data.decode("utf-8")
                return resp.status, parsed
        except urllib.error.HTTPError as e:
            data = e.read()
            try:
                parsed = json.loads(data.decode("utf-8"))
            except Exception:
                parsed = data.decode("utf-8", errors="replace")
            return e.code, parsed

    def login(self, email: str, password: str):
        st, res = self.request("POST", "/api/auth/login", {"email": email, "password": password})
        assert st == 200, f"Login failed for {email}: {st} {res}"
        self.csrf_token = res["csrf_token"]
        return res


class TestShalomReserveCRM(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server("127.0.0.1", 0)
        host, port = cls.server.server_address
        cls.base_url = f"http://{host}:{port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_01_airport_ride_request_quote_confirm_and_idempotency(self):
        """Scenario 1: Customer submits airport ride -> owner opens, quotes, confirms + idempotency check."""
        pub = ApiClient(self.base_url)
        idem_key = "test-airport-ride-idem-001"
        payload = {
            "idempotency_key": idem_key,
            "customer_name": "Sophia Bennett",
            "customer_email": "sophia.bennett@example.com",
            "customer_phone": "(555) 777-1200",
            "ride_service_type": "airport_transfer",
            "trip_type": "round_trip",
            "pickup_address": "JFK International Airport",
            "dropoff_address": "200 Central Park South, New York, NY",
            "flight_number": "BA 177",
            "airport_terminal": "Terminal 8",
            "pickup_date": "2027-02-10",
            "pickup_time": "14:00",
            "return_date": "2027-02-12",
            "return_time": "09:30",
            "passengers": 2,
            "luggage": 4,
            "stops": ["Midtown Pharmacy"],
            "special_instructions": "Chilled still water please.",
        }
        st, res = pub.request("POST", "/api/public/rides", payload)
        self.assertEqual(st, 201, res)
        self.assertEqual(res["status"], "new_request")
        self.assertTrue(res["reference_code"].startswith("SR-R-"))
        self.assertEqual(res["notification_status"], "provider_disconnected")

        # Duplicate click retry with same idempotency_key must NOT create a second booking!
        st_dup, res_dup = pub.request("POST", "/api/public/rides", payload)
        self.assertEqual(st_dup, 200)
        self.assertTrue(res_dup["duplicate_prevented"])
        self.assertEqual(res_dup["booking_id"], res["booking_id"])

        # Owner logs in, opens booking, verifies 2 legs for round-trip, creates quote, confirms!
        owner = ApiClient(self.base_url)
        owner.login("owner@shalomreserve.local", "OwnerDemo!2026")
        bid = res["booking_id"]
        st, detail = owner.request("GET", f"/api/crm/bookings/{bid}")
        self.assertEqual(st, 200)
        self.assertEqual(detail["flight_number"], "BA 177")
        self.assertEqual(len(detail["legs"]), 2, "Round trip must produce 2 timed legs")
        self.assertEqual([l["leg_type"] for l in detail["legs"]], ["outbound", "return"])

        # Save & send quote
        st, quoted = owner.request(
            "POST",
            f"/api/crm/bookings/{bid}/quote",
            {
                "line_items": [
                    {"category": "base", "description": "Round-Trip JFK Executive Transfer", "quantity": 2, "unit_price_cents": 15000},
                    {"category": "tolls", "description": "Bridge Tolls", "quantity": 2, "unit_price_cents": 1800},
                    {"category": "discount", "description": "Round-Trip Courtesy", "quantity": 1, "unit_price_cents": 2000},
                ],
                "deposit_cents": 10000,
                "quote_notes": "Flight BA 177 monitored automatically.",
                "quote_reviewed": True,
                "send_to_customer": True,
            },
        )
        self.assertEqual(st, 200, quoted)
        self.assertEqual(quoted["status"], "quoted")
        self.assertEqual(quoted["total_cents"], 31600)
        self.assertEqual(quoted["balance_due_cents"], 31600)
        self.assertEqual(quoted["delivery_feedback"]["delivery_status"], "provider_disconnected")

        # Confirm booking
        st, confirmed = owner.request("PATCH", f"/api/crm/bookings/{bid}", {"status": "confirmed"})
        self.assertEqual(st, 200, confirmed)
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(confirmed["gcal_sync_status"], "not_connected")
        self.assertTrue(len(confirmed["audit_logs"]) >= 3)

        # Save token for Scenario 5
        self.__class__.ride1_id = bid
        self.__class__.ride1_token = res["portal_token"]

    def test_02_bass_guitar_music_booking_pipeline(self):
        """Scenario 2: Customer books musician for bass guitar via portfolio; owner quotes & confirms."""
        pub = ApiClient(self.base_url)
        st, boot = pub.request("GET", "/api/public/bootstrap")
        self.assertEqual(st, 200)
        bass_items = [i for i in boot["portfolio"] if i["instrument"] == "bass_guitar"]
        self.assertGreaterEqual(len(bass_items), 1)
        # Hidden draft portfolio item must NOT appear publicly
        self.assertTrue(all(i["is_public"] for i in boot["portfolio"]))

        st, res = pub.request(
            "POST",
            "/api/public/music",
            {
                "idempotency_key": "test-bass-gig-001",
                "customer_name": "Claire Donovan",
                "customer_email": "claire.donovan@example.com",
                "customer_phone": "(555) 890-3344",
                "company_or_venue": "Harborview Jazz Collective",
                "music_event_type": "live_performance",
                "instrument_requested": "bass_guitar",
                "event_date": "2027-02-20",
                "start_time": "19:00",
                "end_time": "22:00",
                "venue_name": "Harborview Ballroom",
                "venue_address": "88 Pier St, Brooklyn, NY",
                "music_style": "Neo-Soul & Modern Jazz",
                "budget_range": "$600 - $1,000",
                "production_backline_notes": "Ampeg bass cab and DI on stage.",
            },
        )
        self.assertEqual(st, 201, res)
        self.assertEqual(res["status"], "new_inquiry")
        self.assertTrue(res["reference_code"].startswith("SR-M-"))

        owner = ApiClient(self.base_url)
        owner.login("owner@shalomreserve.local", "OwnerDemo!2026")
        st, music_list = owner.request("GET", "/api/crm/bookings?type=music")
        self.assertEqual(st, 200)
        ids = [b["id"] for b in music_list["bookings"]]
        self.assertIn(res["booking_id"], ids)

        bid = res["booking_id"]
        st, quoted = owner.request(
            "POST",
            f"/api/crm/bookings/{bid}/quote",
            {
                "line_items": [
                    {"category": "base", "description": "Live 5-String Bass Performance (3 hrs)", "quantity": 1, "unit_price_cents": 75000},
                    {"category": "extra", "description": "Travel & Rig Prep", "quantity": 1, "unit_price_cents": 10000},
                ],
                "deposit_cents": 42500,
                "quote_reviewed": True,
                "send_to_customer": True,
            },
        )
        self.assertEqual(st, 200)
        self.assertEqual(quoted["status"], "quoted")
        self.assertEqual(quoted["total_cents"], 85000)

        st, confirmed = owner.request("PATCH", f"/api/crm/bookings/{bid}", {"status": "confirmed"})
        self.assertEqual(st, 200, confirmed)
        self.assertEqual(confirmed["status"], "confirmed")

        self.__class__.bass_gig_id = bid
        self.__class__.bass_gig_token = res["portal_token"]

    def test_03_overlap_with_gig_and_travel_buffer_blocked_and_concurrency(self):
        """Scenario 3: Ride overlapping confirmed bass gig OR its travel/setup buffer is caught & blocked."""
        pub = ApiClient(self.base_url)
        owner = ApiClient(self.base_url)
        owner.login("owner@shalomreserve.local", "OwnerDemo!2026")

        # Bass gig on 2027-02-20 is 19:00-22:00 EST.
        # Default buffers before = 45 travel + 45 setup + 30 soundcheck = 120 min => blocked starting at 17:00 EST!
        # Submit a ride at 16:30-17:30 EST (does NOT touch 19:00 show, ONLY overlaps the travel/setup buffer!).
        st, ride_res = pub.request(
            "POST",
            "/api/public/rides",
            {
                "customer_name": "Overlap Tester",
                "customer_email": "overlap@example.com",
                "customer_phone": "(555) 400-1122",
                "ride_service_type": "point_to_point",
                "trip_type": "one_way",
                "pickup_address": "Midtown Manhattan",
                "dropoff_address": "JFK Airport",
                "pickup_date": "2027-02-20",
                "pickup_time": "16:30",
            },
        )
        self.assertEqual(st, 201, ride_res)
        ride_id = ride_res["booking_id"]

        # Proactive conflict warning visible when owner inspects the booking BEFORE confirming
        st, detail = owner.request("GET", f"/api/crm/bookings/{ride_id}")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(detail["conflicts"]), 1, "Conflict with gig travel/setup buffer must be warned before confirming!")

        # Attempt to confirm MUST be blocked with 409 Conflict
        st, blocked = owner.request("PATCH", f"/api/crm/bookings/{ride_id}", {"status": "confirmed"})
        self.assertEqual(st, 409, f"Expected 409 Conflict, got {st}: {blocked}")
        self.assertIn("conflicts", blocked)

        # Assigning this ride to Driver 1 (not the owner playing the gig) clears the owner conflict!
        st, settings_d = owner.request("GET", "/api/crm/settings")
        driver1 = next(u for u in settings_d["staff"] if u["email"] == "driver1@shalomreserve.local")
        st, assigned = owner.request(
            "PATCH",
            f"/api/crm/bookings/{ride_id}",
            {"status": "driver_assigned", "assigned_driver_id": driver1["id"]},
        )
        self.assertEqual(st, 200, f"Assigning to separate driver should succeed: {assigned}")

        # Concurrency check: Two pending rides for the SAME slot confirmed simultaneously by two threads -> exactly one succeeds, one gets 409!
        r_a = pub.request("POST", "/api/public/rides", {
            "customer_name": "Race A", "customer_email": "racea@example.com", "customer_phone": "(555) 111-2233",
            "ride_service_type": "point_to_point", "trip_type": "one_way",
            "pickup_address": "SoHo", "dropoff_address": "LGA", "pickup_date": "2027-03-05", "pickup_time": "10:00",
        })[1]["booking_id"]
        r_b = pub.request("POST", "/api/public/rides", {
            "customer_name": "Race B", "customer_email": "raceb@example.com", "customer_phone": "(555) 111-2244",
            "ride_service_type": "point_to_point", "trip_type": "one_way",
            "pickup_address": "Tribeca", "dropoff_address": "EWR", "pickup_date": "2027-03-05", "pickup_time": "10:15",
        })[1]["booking_id"]

        results = []
        def _confirm(bid):
            c = ApiClient(self.base_url)
            c.login("owner@shalomreserve.local", "OwnerDemo!2026")
            code, _ = c.request("PATCH", f"/api/crm/bookings/{bid}", {"status": "confirmed"})
            results.append(code)

        t1 = threading.Thread(target=_confirm, args=(r_a,))
        t2 = threading.Thread(target=_confirm, args=(r_b,))
        t1.start(); t2.start(); t1.join(); t2.join()
        self.assertEqual(sorted(results), [200, 409], f"Concurrent confirmation race failed: {results}")

    def test_04_driver_rbac_isolation(self):
        """Scenario 4: Driver cannot access another driver's ride, private notes, or artist bookings."""
        owner = ApiClient(self.base_url)
        owner.login("owner@shalomreserve.local", "OwnerDemo!2026")
        st, all_b = owner.request("GET", "/api/crm/bookings")
        self.assertEqual(st, 200)
        d1_ride = next(b for b in all_b["bookings"] if b["reference_code"] == "SR-R-2026-1001")
        d2_ride = next(b for b in all_b["bookings"] if b["reference_code"] == "SR-R-2026-1002")
        music_b = next(b for b in all_b["bookings"] if b["booking_type"] == "music")

        drv1 = ApiClient(self.base_url)
        drv1.login("driver1@shalomreserve.local", "DriverDemo!2026")

        # 1. Own ride is visible, WITHOUT internal_notes, customer_email, or financials
        st, own = drv1.request("GET", f"/api/crm/bookings/{d1_ride['id']}")
        self.assertEqual(st, 200, own)
        self.assertNotIn("internal_notes", own)
        self.assertNotIn("contact_private_notes", own)
        self.assertNotIn("customer_email", own)
        self.assertNotIn("total_cents", own)
        self.assertIn("customer_name", own)
        self.assertIn("customer_phone", own)

        # 2. Another driver's ride -> 403 Forbidden
        st, _ = drv1.request("GET", f"/api/crm/bookings/{d2_ride['id']}")
        self.assertEqual(st, 403)

        # 3. Artist/music booking -> 403 Forbidden (both list filter and direct ID)
        st, _ = drv1.request("GET", f"/api/crm/bookings/{music_b['id']}")
        self.assertEqual(st, 403)
        st, _ = drv1.request("GET", "/api/crm/bookings?type=music")
        self.assertEqual(st, 403)
        st, _ = drv1.request("GET", "/api/crm/calendar?type=music")
        self.assertEqual(st, 403)

        # 4. Contacts, Reports, Settings, Portfolio Editor -> 403 Forbidden
        for forbidden_path in ["/api/crm/contacts", "/api/crm/reports", "/api/crm/settings", "/api/crm/portfolio"]:
            st, _ = drv1.request("GET", forbidden_path)
            self.assertEqual(st, 403, f"Driver should get 403 on {forbidden_path}, got {st}")

        # 5. Bookings list for Driver 1 returns ONLY their rides (never Driver 2 or Music)
        st, list_d1 = drv1.request("GET", "/api/crm/bookings")
        self.assertEqual(st, 200)
        refs = [b["reference_code"] for b in list_d1["bookings"]]
        self.assertIn("SR-R-2026-1001", refs)
        self.assertNotIn("SR-R-2026-1002", refs)
        self.assertTrue(all(b["booking_type"] == "ride" for b in list_d1["bookings"]))

    def test_05_customer_secure_portal_scoping(self):
        """Scenario 5: Customer can view only their own booking via secure link (no private notes, invalid tokens 404)."""
        pub = ApiClient(self.base_url)
        st, b1 = pub.request("GET", f"/api/public/booking/{self.ride1_token}")
        self.assertEqual(st, 200)
        self.assertEqual(b1["customer_name"], "Sophia Bennett")
        self.assertNotIn("internal_notes", b1)
        self.assertNotIn("contact_private_notes", b1)

        st, b2 = pub.request("GET", f"/api/public/booking/{self.bass_gig_token}")
        self.assertEqual(st, 200)
        self.assertEqual(b2["customer_name"], "Claire Donovan")
        self.assertNotEqual(b1["reference_code"], b2["reference_code"])

        # Guessed / invalid token returns 404
        st, _ = pub.request("GET", "/api/public/booking/invalid-guessed-token-12345")
        self.assertEqual(st, 404)

        # Customer invoice endpoint works for valid token
        st, inv_html = pub.request("GET", f"/api/public/booking/{self.ride1_token}/invoice")
        self.assertEqual(st, 200)
        self.assertIn(b1["reference_code"], inv_html)

    def test_06_reschedule_cancel_disconnected_providers_quick_action_and_webhooks(self):
        """Scenario 6: Reschedule & cancel update booking/calendar; disconnected providers never fake success."""
        owner = ApiClient(self.base_url)
        owner.login("owner@shalomreserve.local", "OwnerDemo!2026")

        # 1. Reschedule bass gig to a new date -> calendar reflects new window
        st, resched = owner.request(
            "PATCH",
            f"/api/crm/bookings/{self.bass_gig_id}",
            {"event_date": "2027-02-22", "start_time": "18:00", "end_time": "21:00"},
        )
        self.assertEqual(st, 200, resched)
        self.assertEqual(resched["start_date_local"], "2027-02-22")
        self.assertEqual(resched["gcal_sync_status"], "not_connected", "Disconnected Google Calendar must NEVER claim 'synced'")

        st, cal = owner.request("GET", "/api/crm/calendar?type=music")
        self.assertEqual(st, 200)
        gig_ev = next(e for e in cal["events"] if e["booking_id"] == self.bass_gig_id)
        self.assertIn("2027-02-22", gig_ev["start_at"])

        # 2. Cancel bass gig -> removed from active calendar & frees up slot
        st, cancelled = owner.request("PATCH", f"/api/crm/bookings/{self.bass_gig_id}", {"status": "cancelled"})
        self.assertEqual(st, 200)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["gcal_sync_status"], "not_connected")
        st, cal_after = owner.request("GET", "/api/crm/calendar?type=music")
        self.assertFalse(any(e["booking_id"] == self.bass_gig_id for e in cal_after["events"]))

        # 3. Disconnected Stripe payment attempt NEVER marks payment succeeded
        st, pay_res = owner.request(
            "POST",
            f"/api/crm/bookings/{self.ride1_id}/payments",
            {"provider": "stripe", "payment_type": "deposit", "amount_cents": 10000},
        )
        self.assertEqual(st, 503)
        self.assertEqual(pay_res["status"], "provider_disconnected")
        st, ride_after = owner.request("GET", f"/api/crm/bookings/{self.ride1_id}")
        self.assertEqual(ride_after["amount_paid_cents"], 0, "Disconnected Stripe must not mark ride paid")

        # 4. Disconnected Email & SMS communications NEVER mark sent
        st, comm_res = owner.request(
            "POST",
            f"/api/crm/bookings/{self.ride1_id}/communications",
            {"channel": "sms", "subject": "Reminder", "body": "See you tomorrow"},
        )
        self.assertEqual(st, 201)
        self.assertEqual(comm_res["delivery_status"], "provider_disconnected")

        # 5. Owner Quick-Action Link: GET preview NEVER changes status; POST with confirmed_by_human=True DOES!
        pub = ApiClient(self.base_url)
        qa_ride = pub.request("POST", "/api/public/rides", {
            "customer_name": "Quick Link Test", "customer_email": "ql@example.com", "customer_phone": "(555) 999-8877",
            "ride_service_type": "point_to_point", "trip_type": "one_way",
            "pickup_address": "Wall St", "dropoff_address": "JFK", "pickup_date": "2027-04-01", "pickup_time": "11:00",
        })[1]["booking_id"]
        st, qa = owner.request("POST", f"/api/crm/bookings/{qa_ride}/quick-action-link", {})
        self.assertEqual(st, 201)
        self.assertEqual(qa["sms_result"]["delivery_status"], "provider_disconnected")
        tok = qa["token"]

        # GET (simulating automated email/SMS link preview bot) must NOT confirm!
        st, prev = pub.request("GET", f"/api/quick-action/{tok}")
        self.assertEqual(st, 200)
        self.assertEqual(prev["booking"]["status"], "new_request")
        # POST without confirmed_by_human=True must fail
        st, _ = pub.request("POST", f"/api/quick-action/{tok}", {"action": "accept", "confirmed_by_human": False})
        self.assertEqual(st, 400)
        # POST with confirmed_by_human=True succeeds and consumes token
        st, done_qa = pub.request("POST", f"/api/quick-action/{tok}", {"action": "accept", "confirmed_by_human": True})
        self.assertEqual(st, 200)
        self.assertEqual(done_qa["booking"]["status"], "confirmed")
        # Replay attempt fails with 410 Gone
        st, _ = pub.request("POST", f"/api/quick-action/{tok}", {"action": "decline", "confirmed_by_human": True})
        self.assertEqual(st, 410)

        # 6. Stripe Signed Webhook verification & duplicate delivery idempotency
        os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test_unit_secret_only"
        try:
            evt_payload = json.dumps({
                "id": "evt_test_0001",
                "type": "checkout.session.completed",
                "data": {"object": {"id": "cs_test_1", "amount_total": 10000, "metadata": {"booking_id": str(self.ride1_id), "payment_type": "deposit"}}},
            }).encode("utf-8")
            # Invalid signature rejected with 401
            st, _ = pub.request("POST", "/api/webhooks/stripe", evt_payload, {"Content-Type": "application/json", "Stripe-Signature": "t=1,v1=bad"})
            self.assertEqual(st, 401)
            # Valid signature processed once
            ts = int(time.time())
            sig = hmac.new(b"whsec_test_unit_secret_only", f"{ts}.".encode() + evt_payload, hashlib.sha256).hexdigest()
            hdr = {"Content-Type": "application/json", "Stripe-Signature": f"t={ts},v1={sig}"}
            st, w1 = pub.request("POST", "/api/webhooks/stripe", evt_payload, hdr)
            self.assertEqual(st, 200, w1)
            self.assertFalse(w1["duplicate_ignored"])
            # Duplicate webhook delivery safely ignored (balance NOT double-credited!)
            st, w2 = pub.request("POST", "/api/webhooks/stripe", evt_payload, hdr)
            self.assertEqual(st, 200, w2)
            self.assertTrue(w2["duplicate_ignored"])
            st, r_paid = owner.request("GET", f"/api/crm/bookings/{self.ride1_id}")
            self.assertEqual(r_paid["amount_paid_cents"], 10000)
            self.assertEqual(r_paid["payment_status"], "deposit_paid")
        finally:
            os.environ.pop("STRIPE_WEBHOOK_SECRET", None)

        # 7. Reports & CSV Exports work cleanly for rides, music, and combined
        st, rep = owner.request("GET", "/api/crm/reports?scope=all")
        self.assertEqual(st, 200)
        self.assertIn("combined", rep)
        self.assertIn("ride", rep)
        self.assertIn("music", rep)
        st, csv_text = owner.request("GET", "/api/crm/reports/csv?kind=bookings&scope=all")
        self.assertEqual(st, 200)
        self.assertIn("Reference,Type,Status", csv_text)

    def test_07_super_admin_admin_rider_rbac_and_dual_domain_routing(self):
        """Scenario 7: Super Admin vs Admin vs Rider RBAC isolation + dual-domain Host routing (shalomreserve.com vs danielclermond.com)."""
        pub = ApiClient(self.base_url)

        # 1. Dual-domain Host header detection
        st, car_boot = pub.request("GET", "/api/public/bootstrap", headers={"Host": "shalomreserve.com"})
        self.assertEqual(st, 200)
        self.assertEqual(car_boot["active_site"], "car")
        self.assertEqual(car_boot["settings"]["artist_name"], "Daniel Clermond")
        self.assertEqual(car_boot["settings"]["black_car_domain"], "shalomreserve.com")
        self.assertEqual(car_boot["settings"]["artist_domain"], "danielclermond.com")

        st, mus_boot = pub.request("GET", "/api/public/bootstrap", headers={"Host": "danielclermond.com"})
        self.assertEqual(st, 200)
        self.assertEqual(mus_boot["active_site"], "music")

        # 2. Super Admin accesses global overview, audit logs, and user/domain controls
        sa = ApiClient(self.base_url)
        sa.login("owner@shalomreserve.local", "OwnerDemo!2026")
        st, ov = sa.request("GET", "/api/crm/super-admin/overview")
        self.assertEqual(st, 200, ov)
        self.assertIn("shalom_reserve", ov["domains"])
        self.assertIn("daniel_clermond", ov["domains"])
        self.assertGreaterEqual(len(ov["users"]), 5)

        # 3. Operations Admin can manage bookings/reports, but is BLOCKED (403) from Super Admin controls
        adm = ApiClient(self.base_url)
        adm.login("admin@shalomreserve.local", "AdminDemo!2026")
        st, adm_dash = adm.request("GET", "/api/crm/dashboard")
        self.assertEqual(st, 200)
        self.assertEqual(adm_dash["role"], "admin")
        st, _ = adm.request("GET", "/api/crm/bookings")
        self.assertEqual(st, 200)
        st, _ = adm.request("GET", "/api/crm/super-admin/overview")
        self.assertEqual(st, 403)
        st, _ = adm.request("PATCH", "/api/crm/settings", {"company_name": "Unauthorized Change"})
        self.assertEqual(st, 403)
        st, _ = adm.request("POST", "/api/crm/staff", {"email": "rogue@example.com", "full_name": "Rogue", "password": "Password!123", "role": "super_admin"})
        self.assertEqual(st, 403)

        # 4. Rider Portal: Elena sees ONLY her own bookings, zero internal notes, and 403 on all staff endpoints
        rider = ApiClient(self.base_url)
        rider.login("elena.vance@example.com", "RiderDemo!2026")
        st, r_books = rider.request("GET", "/api/rider/bookings")
        self.assertEqual(st, 200, r_books)
        self.assertGreaterEqual(len(r_books["bookings"]), 1)
        for b in r_books["bookings"]:
            self.assertEqual(b["customer_name"], "[Sample] Elena Vance")
            self.assertNotIn("internal_notes", b)
        for staff_path in ["/api/crm/bookings", "/api/crm/calendar", "/api/crm/contacts", "/api/crm/reports", "/api/crm/super-admin/overview"]:
            st, _ = rider.request("GET", staff_path)
            self.assertEqual(st, 403, f"Rider should get 403 on {staff_path}, got {st}")

        # 5. Public no-account Rider Lookup requires matching ref + email
        st, lk_ok = pub.request("POST", "/api/public/rider-lookup", {"reference_code": "SR-R-2026-1001", "email": "elena.vance@example.com"})
        self.assertEqual(st, 200, lk_ok)
        self.assertTrue(lk_ok["portal_url"].startswith("/booking/"))
        st, _ = pub.request("POST", "/api/public/rider-lookup", {"reference_code": "SR-R-2026-1001", "email": "wrong@example.com"})
        self.assertEqual(st, 404)

    def test_08_production_mode_no_demo_creds_no_sample_data_and_www_redirect(self):
        """Scenario 8: APP_ENV=production boots with ZERO sample customers/bookings, rejects demo credentials, and redirects www.shalomreserve.com -> https://shalomreserve.com."""
        prod_db = TEST_TMP / "prod_verify.db"
        old_env = Settings.APP_ENV
        old_db = Settings.SQLITE_DB_PATH
        try:
            Settings.APP_ENV = "production"
            Settings.SQLITE_DB_PATH = prod_db
            os.environ["BOOTSTRAP_ADMIN_EMAIL"] = "srdanielclermond@gmail.com"
            os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = "ProdSecure!2026Long"

            from backend.db import run_migrations, seed_demo_data
            run_migrations(prod_db)
            seed_demo_data(prod_db)

            prod_srv = create_server("127.0.0.1", 0)
            ph, pp = prod_srv.server_address
            prod_url = f"http://{ph}:{pp}"
            pt = threading.Thread(target=prod_srv.serve_forever, daemon=True)
            pt.start()
            try:
                pub = ApiClient(prod_url)
                st, boot = pub.request("GET", "/api/public/bootstrap", headers={"Host": "shalomreserve.com", "X-Forwarded-Proto": "https"})
                self.assertEqual(st, 200)
                self.assertTrue(boot["is_production"])
                self.assertFalse(boot["settings"]["is_sample_content"])
                self.assertEqual(boot["public_origin"], "https://shalomreserve.com")

                # Demo credentials MUST be rejected in production!
                st, _ = pub.request("POST", "/api/auth/login", {"email": "owner@shalomreserve.local", "password": "OwnerDemo!2026"})
                self.assertEqual(st, 401)
                st, _ = pub.request("POST", "/api/auth/login", {"email": "elena.vance@example.com", "password": "RiderDemo!2026"})
                self.assertEqual(st, 401)

                # Bootstrap Super Admin works and sees ZERO sample customers & ZERO sample bookings!
                adm = ApiClient(prod_url)
                adm.login("srdanielclermond@gmail.com", "ProdSecure!2026Long")
                st, bks = adm.request("GET", "/api/crm/bookings")
                self.assertEqual(st, 200)
                self.assertEqual(len(bks["bookings"]), 0, "Production DB must start with zero sample bookings!")
                st, cts = adm.request("GET", "/api/crm/contacts")
                self.assertEqual(st, 200)
                self.assertEqual(len(cts["contacts"]), 0, "Production DB must start with zero sample contacts!")

                # Canonical www.shalomreserve.com -> https://shalomreserve.com 301 redirect check
                import http.client
                hc = http.client.HTTPConnection(ph, pp, timeout=5)
                hc.request("GET", "/book-ride", headers={"Host": "www.shalomreserve.com"})
                r = hc.getresponse()
                self.assertEqual(r.status, 301)
                self.assertEqual(r.getheader("Location"), "https://shalomreserve.com/book-ride")
                hc.close()
            finally:
                prod_srv.shutdown()
                prod_srv.server_close()
        finally:
            Settings.APP_ENV = old_env
            Settings.SQLITE_DB_PATH = old_db
            os.environ.pop("BOOTSTRAP_ADMIN_EMAIL", None)
            os.environ.pop("BOOTSTRAP_ADMIN_PASSWORD", None)

    def test_09_vcard_ai_concierge_and_isolated_demo_sandbox(self):
        """Scenario 9: vCard .vcf download, AI Booking Concierge extraction, and isolated /demo sandbox DB/cookie separation."""
        old_data_dir = Settings.DATA_DIR
        Settings.DATA_DIR = TEST_TMP
        try:
            pub = ApiClient(self.base_url)

            # 1. Business Card .vcf download
            st, vcf = pub.request("GET", "/api/public/vcard")
            self.assertEqual(st, 200)
            self.assertIn("BEGIN:VCARD", vcf)
            self.assertIn("(516) 673-3557", vcf)
            self.assertIn("srdanielclermond@gmail.com", vcf)
            self.assertIn("Daniel Clermond", vcf)

            # 2. AI Booking Concierge — Ride extraction
            st, ai_ride = pub.request(
                "POST",
                "/api/public/ai-assistant",
                {"message": "Need an airport pickup from JFK Terminal 4 to Manhattan tomorrow at 3pm, flight DL 412, 2 passengers"},
            )
            self.assertEqual(st, 200, ai_ride)
            self.assertEqual(ai_ride["intent"], "ride")
            self.assertEqual(ai_ride["action"]["type"], "fill_ride")
            self.assertEqual(ai_ride["extracted"]["ride_service_type"], "airport_transfer")
            self.assertEqual(ai_ride["extracted"]["flight_number"], "DL 412")
            self.assertEqual(ai_ride["extracted"]["airport_terminal"], "Terminal 4")
            self.assertEqual(ai_ride["extracted"]["passengers"], 2)

            # 3. AI Booking Concierge — Music extraction
            st, ai_mus = pub.request(
                "POST",
                "/api/public/ai-assistant",
                {"message": "Looking for a bass guitar player for a wedding reception at The Grand Hall"},
            )
            self.assertEqual(st, 200, ai_mus)
            self.assertEqual(ai_mus["intent"], "music")
            self.assertEqual(ai_mus["action"]["type"], "fill_music")
            self.assertEqual(ai_mus["extracted"]["instrument_requested"], "bass_guitar")
            self.assertEqual(ai_mus["extracted"]["music_event_type"], "wedding")

            # 4. Isolated Demo Sandbox: Demo login works on /api/demo/* and is 100% rejected on real /api/crm/*!
            st, d_info = pub.request("GET", "/api/demo/info")
            self.assertEqual(st, 200)
            self.assertEqual(len(d_info["accounts"]), 4)

            demo_client = ApiClient(self.base_url)
            st, d_login = demo_client.request(
                "POST",
                "/api/demo/auth/login",
                {"email": "demo-superadmin@shalomreserve.demo", "password": "DemoSuper!2026"},
            )
            self.assertEqual(st, 200, d_login)
            demo_client.csrf_token = d_login["csrf_token"]

            st, d_books = demo_client.request("GET", "/api/demo/crm/bookings")
            self.assertEqual(st, 200)
            self.assertGreaterEqual(len(d_books["bookings"]), 4)

            # Demo session cookie MUST NOT grant access to real /api/crm/bookings!
            st, _ = demo_client.request("GET", "/api/crm/bookings")
            self.assertEqual(st, 401, "Demo cookie must NEVER authenticate against real CRM endpoints!")
        finally:
            Settings.DATA_DIR = old_data_dir


if __name__ == "__main__":
    unittest.main(verbosity=2)
