-- ============================================================================
-- Local SQLite Migration 001: Shalom Reserve CRM & Artist Portfolio Schema
-- All timestamps stored as ISO-8601 UTC strings (YYYY-MM-DDTHH:MM:SSZ)
-- ============================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
  version TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('owner', 'driver')),
  phone TEXT DEFAULT '',
  is_active INTEGER NOT NULL DEFAULT 1,
  driver_tracking_consent INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  csrf_token TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_token_hash ON sessions(token_hash);

CREATE TABLE IF NOT EXISTS business_settings (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  company_name TEXT NOT NULL,
  artist_name TEXT NOT NULL,
  tagline_car TEXT NOT NULL,
  tagline_music TEXT NOT NULL,
  logo_light_url TEXT NOT NULL,
  logo_dark_url TEXT NOT NULL,
  artist_logo_url TEXT DEFAULT '',
  phone_car TEXT NOT NULL,
  phone_music TEXT NOT NULL,
  email_car TEXT NOT NULL,
  email_music TEXT NOT NULL,
  service_area TEXT NOT NULL,
  business_hours TEXT NOT NULL,
  timezone TEXT NOT NULL DEFAULT 'America/New_York',
  social_links_json TEXT NOT NULL DEFAULT '{}',
  instant_ride_confirmation INTEGER NOT NULL DEFAULT 0,
  default_ride_buffer_min INTEGER NOT NULL DEFAULT 30,
  default_ride_duration_min INTEGER NOT NULL DEFAULT 60,
  default_music_travel_min INTEGER NOT NULL DEFAULT 45,
  default_music_setup_min INTEGER NOT NULL DEFAULT 45,
  default_music_soundcheck_min INTEGER NOT NULL DEFAULT 30,
  default_music_loadout_min INTEGER NOT NULL DEFAULT 30,
  epk_headline TEXT NOT NULL,
  epk_bio TEXT NOT NULL,
  epk_location TEXT NOT NULL,
  epk_press_photo_url TEXT NOT NULL,
  epk_stage_rider_summary TEXT NOT NULL,
  is_sample_content INTEGER NOT NULL DEFAULT 1,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contacts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name TEXT NOT NULL,
  email TEXT DEFAULT '',
  email_norm TEXT DEFAULT '',
  phone TEXT DEFAULT '',
  phone_norm TEXT DEFAULT '',
  company_or_venue TEXT DEFAULT '',
  lead_source TEXT DEFAULT 'public_web',
  private_notes TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_contacts_email_norm ON contacts(email_norm);
CREATE INDEX IF NOT EXISTS idx_contacts_phone_norm ON contacts(phone_norm);

CREATE TABLE IF NOT EXISTS bookings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reference_code TEXT NOT NULL UNIQUE,
  booking_type TEXT NOT NULL CHECK (booking_type IN ('ride', 'music')),
  contact_id INTEGER NOT NULL REFERENCES contacts(id),
  status TEXT NOT NULL CHECK (status IN (
    'new_request', 'new_inquiry', 'quoted', 'agreement_sent',
    'confirmed', 'driver_assigned', 'in_progress', 'completed',
    'cancelled', 'declined'
  )),
  payment_status TEXT NOT NULL DEFAULT 'unpaid' CHECK (payment_status IN (
    'unpaid', 'deposit_due', 'deposit_paid', 'partially_paid', 'paid', 'refunded'
  )),
  assigned_driver_id INTEGER REFERENCES users(id),
  owner_resource_id INTEGER NOT NULL REFERENCES users(id),
  customer_portal_token TEXT NOT NULL UNIQUE,
  idempotency_key TEXT UNIQUE,
  lead_source TEXT DEFAULT 'public_web',

  -- Ride fields
  ride_service_type TEXT CHECK (ride_service_type IS NULL OR ride_service_type IN (
    'airport_transfer', 'point_to_point', 'hourly_chauffeur', 'event_transportation'
  )),
  trip_type TEXT CHECK (trip_type IS NULL OR trip_type IN ('one_way', 'round_trip')),
  pickup_address TEXT DEFAULT '',
  dropoff_address TEXT DEFAULT '',
  stops_json TEXT DEFAULT '[]',
  flight_number TEXT DEFAULT '',
  airport_terminal TEXT DEFAULT '',
  passengers INTEGER DEFAULT 1,
  luggage INTEGER DEFAULT 0,
  estimated_duration_min INTEGER DEFAULT 60,
  estimated_distance_miles REAL DEFAULT 0,
  special_instructions TEXT DEFAULT '',
  driver_live_tracking_enabled INTEGER NOT NULL DEFAULT 0,
  driver_last_lat REAL,
  driver_last_lng REAL,
  driver_last_ping_at TEXT,

  -- Music fields
  music_event_type TEXT CHECK (music_event_type IS NULL OR music_event_type IN (
    'live_performance', 'band_substitution', 'studio_session', 'rehearsal', 'wedding', 'private_corporate'
  )),
  venue_name TEXT DEFAULT '',
  venue_address TEXT DEFAULT '',
  instrument_requested TEXT CHECK (instrument_requested IS NULL OR instrument_requested IN (
    'keyboards', 'bass_guitar', 'lead_guitar', 'drums', 'multi_instrument'
  )),
  music_style TEXT DEFAULT '',
  budget_range TEXT DEFAULT '',
  production_backline_notes TEXT DEFAULT '',
  travel_before_min INTEGER DEFAULT 45,
  setup_min INTEGER DEFAULT 45,
  soundcheck_min INTEGER DEFAULT 30,
  loadout_min INTEGER DEFAULT 30,
  travel_after_min INTEGER DEFAULT 45,

  -- Quote & Financials (stored in integer cents)
  quote_notes TEXT DEFAULT '',
  quote_reviewed INTEGER NOT NULL DEFAULT 0,
  quote_sent_at TEXT,
  subtotal_cents INTEGER NOT NULL DEFAULT 0,
  discount_cents INTEGER NOT NULL DEFAULT 0,
  total_cents INTEGER NOT NULL DEFAULT 0,
  deposit_cents INTEGER NOT NULL DEFAULT 0,
  amount_paid_cents INTEGER NOT NULL DEFAULT 0,
  balance_due_cents INTEGER NOT NULL DEFAULT 0,

  -- Primary schedule summary & External sync
  primary_start_at TEXT NOT NULL,
  primary_end_at TEXT NOT NULL,
  gcal_event_id TEXT DEFAULT '',
  gcal_sync_status TEXT NOT NULL DEFAULT 'not_connected',

  -- Private staff-only notes (strictly excluded from drivers & customers)
  internal_notes TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bookings_type_status ON bookings(booking_type, status);
CREATE INDEX IF NOT EXISTS idx_bookings_driver ON bookings(assigned_driver_id);
CREATE INDEX IF NOT EXISTS idx_bookings_portal_token ON bookings(customer_portal_token);
CREATE INDEX IF NOT EXISTS idx_bookings_start ON bookings(primary_start_at);

CREATE TABLE IF NOT EXISTS booking_legs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
  leg_type TEXT NOT NULL CHECK (leg_type IN ('outbound', 'return', 'performance')),
  pickup_address TEXT DEFAULT '',
  dropoff_address TEXT DEFAULT '',
  start_at TEXT NOT NULL,
  end_at TEXT NOT NULL,
  buffer_before_min INTEGER NOT NULL DEFAULT 0,
  buffer_after_min INTEGER NOT NULL DEFAULT 0,
  blocked_start_at TEXT NOT NULL,
  blocked_end_at TEXT NOT NULL,
  assigned_user_id INTEGER NOT NULL REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_booking_legs_booking ON booking_legs(booking_id);
CREATE INDEX IF NOT EXISTS idx_booking_legs_window ON booking_legs(assigned_user_id, blocked_start_at, blocked_end_at);

CREATE TABLE IF NOT EXISTS quote_line_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
  category TEXT NOT NULL CHECK (category IN ('base', 'hourly', 'tolls', 'parking', 'extra', 'discount')),
  description TEXT NOT NULL,
  quantity REAL NOT NULL DEFAULT 1,
  unit_price_cents INTEGER NOT NULL DEFAULT 0,
  total_cents INTEGER NOT NULL DEFAULT 0,
  sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS quote_templates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  booking_type TEXT NOT NULL CHECK (booking_type IN ('ride', 'music')),
  description TEXT DEFAULT '',
  default_deposit_pct INTEGER NOT NULL DEFAULT 25,
  items_json TEXT NOT NULL DEFAULT '[]',
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
  payment_type TEXT NOT NULL CHECK (payment_type IN ('deposit', 'balance', 'full', 'refund')),
  provider TEXT NOT NULL CHECK (provider IN ('stripe', 'manual')),
  status TEXT NOT NULL CHECK (status IN ('pending', 'succeeded', 'failed', 'refunded', 'provider_disconnected')),
  amount_cents INTEGER NOT NULL,
  provider_reference TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  recorded_by_user_id INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS webhook_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  provider TEXT NOT NULL,
  event_id TEXT NOT NULL UNIQUE,
  event_type TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  processed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS communications (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER REFERENCES bookings(id) ON DELETE CASCADE,
  contact_id INTEGER REFERENCES contacts(id) ON DELETE CASCADE,
  channel TEXT NOT NULL CHECK (channel IN ('email', 'sms', 'note', 'portal')),
  direction TEXT NOT NULL CHECK (direction IN ('outbound', 'inbound', 'internal')),
  subject TEXT DEFAULT '',
  body TEXT NOT NULL,
  delivery_status TEXT NOT NULL CHECK (delivery_status IN ('sent', 'provider_disconnected', 'manual_logged', 'failed')),
  provider_message_id TEXT DEFAULT '',
  created_by_user_id INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity_type TEXT NOT NULL,
  entity_id INTEGER NOT NULL,
  action TEXT NOT NULL,
  actor_user_id INTEGER REFERENCES users(id),
  actor_label TEXT NOT NULL,
  changes_json TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_logs(entity_type, entity_id);

CREATE TABLE IF NOT EXISTS follow_up_tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER REFERENCES bookings(id) ON DELETE SET NULL,
  contact_id INTEGER REFERENCES contacts(id) ON DELETE SET NULL,
  title TEXT NOT NULL,
  due_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
  priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('normal', 'high')),
  assigned_user_id INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS portfolio_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  instrument TEXT NOT NULL CHECK (instrument IN ('keyboards', 'bass_guitar', 'lead_guitar', 'drums', 'press')),
  media_type TEXT NOT NULL CHECK (media_type IN ('audio', 'video', 'photo')),
  title TEXT NOT NULL,
  subtitle TEXT DEFAULT '',
  description TEXT DEFAULT '',
  media_url TEXT NOT NULL,
  thumbnail_url TEXT DEFAULT '',
  venue_or_context TEXT DEFAULT '',
  duration_label TEXT DEFAULT '',
  is_public INTEGER NOT NULL DEFAULT 1,
  is_featured INTEGER NOT NULL DEFAULT 0,
  is_sample INTEGER NOT NULL DEFAULT 1,
  sort_order INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quick_action_tokens (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  allowed_actions TEXT NOT NULL DEFAULT 'accept,decline',
  expires_at TEXT NOT NULL,
  used_at TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rate_limits (
  rate_key TEXT PRIMARY KEY,
  window_start INTEGER NOT NULL,
  hit_count INTEGER NOT NULL DEFAULT 0
);
