# Shalom Reserve — Executive Black Car & Multi-Instrumentalist CRM

A unified, mobile-friendly web application combining three connected experiences for an owner-operator running a private black car/limousine business and working as a live & session multi-instrumentalist (**Keyboards, Bass Guitar, Lead Guitar, and Drums**):

1. **Public Black Car Website (`/`, `/book-ride`)** — Mobile-first ride booking without requiring an account (Airport Transfer with flight/terminal fields, Point-to-Point, Hourly Chauffeur, Event Transportation; One-Way & Round-Trip with two timed legs; optional instant confirmation defaulting to Owner Review & Quote).
2. **Public Artist Portfolio / EPK & Music Booking (`/artist`, `/book-music`)** — Editable Electronic Press Kit with dedicated portfolio entries and playable audio/video/photo clips for Keyboards, Bass Guitar, Lead Guitar, and Drums, plus direct music booking inquiries.
3. **Private CRM & Driver Portal (`/crm`)** — Unified owner dashboard, separate Ride & Music pipelines, line-item quote builder with editable templates, downloadable invoices, unified conflict-blocking calendar (with travel, setup, soundcheck, load-out, and turnaround buffers), searchable contacts with duplicate detection, portfolio editor, reports + CSV exports, and strict Owner vs. Driver role isolation.

> **Important:** This is a brand-new standalone project in `/Users/gardyjean/.gemini/antigravity/scratch/shalom-reserve-crm`. No existing website, domain, or QR code destination has been modified.

---

## Quick Start (Zero External Dependencies)

Runs natively on macOS/Linux with Python 3.9+ and SQLite 3 (WAL mode):

```bash
cd /Users/gardyjean/.gemini/antigravity/scratch/shalom-reserve-crm
cp .env.example .env   # Optional — edit when ready to connect live providers
python3 app.py
```

Open **`http://127.0.0.1:8090`** in your browser.

### Direct Routes
- **Public Home:** `http://127.0.0.1:8090/`
- **Book a Ride:** `http://127.0.0.1:8090/book-ride`
- **Artist Portfolio (EPK):** `http://127.0.0.1:8090/artist`
- **Book the Musician:** `http://127.0.0.1:8090/book-music`
- **Private CRM & Driver Portal:** `http://127.0.0.1:8090/crm`
- **Customer Secure Booking Link:** `/booking/<secure-token>` (generated per booking)
- **Owner Phone Quick-Action Link:** `/quick-action/<expiring-token>` (link-preview safe)

### Local Demo Credentials (Clearly Labeled Sample Data)
| Role | Email | Password | Access Scope |
| --- | --- | --- | --- |
| **Owner / Admin** | `owner@shalomreserve.local` | `OwnerDemo!2026` | Full CRM, Rides & Music Pipelines, Quotes, Payments, Contacts, Portfolio Editor, Reports, Settings |
| **Driver 1 (Devon)** | `driver1@shalomreserve.local` | `DriverDemo!2026` | Assigned rides only (`SR-R-2026-1001`) + required passenger logistics; zero access to private notes, other drivers, or music |
| **Driver 2 (Andre)** | `driver2@shalomreserve.local` | `DriverDemo!2026` | Assigned rides only (`SR-R-2026-1002`) |

---

## Database Migrations

- **Local SQLite (`migrations/001_initial_schema.sql`)**: Automatically applied on startup with `schema_migrations` tracking and idempotent demo seeding (`backend/db.py`).
- **Supabase / PostgreSQL (`supabase/migrations/`)**: Production-ready migrations for cloud deployment:
  - `001_initial_schema.sql` — Full PostgreSQL schema (`timestamptz`, `btree_gist` exclusion constraint blocking concurrent overlapping confirmed legs).
  - `002_rls_policies.sql` — Row-Level Security (RLS) policies on all tables, scoped `driver_assigned_rides` view, and token-scoped customer RPC.
  - `003_demo_seed.sql` — Sample brand settings and quote templates.

---

## Optional Integrations (Server-Side Keys Only)

All provider credentials live strictly in `.env` on the server and are never sent to the browser. When disconnected, the CRM stays fully usable with manual workflows and **never** marks a payment, email/SMS, or Google Calendar event as successful without live provider confirmation:

| Integration | Required `.env` Variables | Manual Fallback When Disconnected |
| --- | --- | --- |
| **Google Calendar** | `GOOGLE_CALENDAR_ID` + OAuth (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN`) or Service Account | Built-in Unified Calendar + 1-click `.ics` export |
| **Email (SMTP)** | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | Logged as `provider_disconnected` with copyable message text |
| **SMS (Twilio)** | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` | In-app expiring Quick-Action links; never marked `sent` |
| **Stripe Payments** | `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` | Manual Payment Recording (Zelle/Cash/Check/Card Terminal) + Printable Invoices; signed webhook endpoint at `POST /api/webhooks/stripe` |
| **Google Maps** | `GOOGLE_MAPS_SERVER_API_KEY`, `GOOGLE_MAPS_BROWSER_API_KEY` | Manual address & duration entry + Google/Apple Maps driver nav deep links |

---

## Automated Verification

Run the end-to-end test suite covering all 6 scenarios, concurrency race protection, idempotency, link-preview safety, and Stripe webhook verification:

```bash
python3 tests/test_scenarios.py
```
