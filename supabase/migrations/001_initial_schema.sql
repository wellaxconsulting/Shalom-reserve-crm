-- ============================================================================
-- Supabase / PostgreSQL Migration 001: Shalom Reserve CRM & Artist Portfolio
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "btree_gist";

CREATE TABLE IF NOT EXISTS public.profiles (
  id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  email TEXT NOT NULL UNIQUE,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('owner', 'driver')),
  phone TEXT DEFAULT '',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  driver_tracking_consent BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.business_settings (
  id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1),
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
  social_links JSONB NOT NULL DEFAULT '{}'::jsonb,
  instant_ride_confirmation BOOLEAN NOT NULL DEFAULT FALSE,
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
  is_sample_content BOOLEAN NOT NULL DEFAULT TRUE,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.contacts (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  full_name TEXT NOT NULL,
  email TEXT DEFAULT '',
  email_norm TEXT GENERATED ALWAYS AS (LOWER(TRIM(COALESCE(email, '')))) STORED,
  phone TEXT DEFAULT '',
  phone_norm TEXT GENERATED ALWAYS AS (REGEXP_REPLACE(COALESCE(phone, ''), '[^0-9]', '', 'g')) STORED,
  company_or_venue TEXT DEFAULT '',
  lead_source TEXT DEFAULT 'public_web',
  private_notes TEXT DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_pg_contacts_email_norm ON public.contacts(email_norm);
CREATE INDEX IF NOT EXISTS idx_pg_contacts_phone_norm ON public.contacts(phone_norm);

CREATE TABLE IF NOT EXISTS public.bookings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  reference_code TEXT NOT NULL UNIQUE,
  booking_type TEXT NOT NULL CHECK (booking_type IN ('ride', 'music')),
  contact_id UUID NOT NULL REFERENCES public.contacts(id),
  status TEXT NOT NULL CHECK (status IN (
    'new_request', 'new_inquiry', 'quoted', 'agreement_sent',
    'confirmed', 'driver_assigned', 'in_progress', 'completed',
    'cancelled', 'declined'
  )),
  payment_status TEXT NOT NULL DEFAULT 'unpaid' CHECK (payment_status IN (
    'unpaid', 'deposit_due', 'deposit_paid', 'partially_paid', 'paid', 'refunded'
  )),
  assigned_driver_id UUID REFERENCES public.profiles(id),
  owner_resource_id UUID NOT NULL REFERENCES public.profiles(id),
  customer_portal_token TEXT NOT NULL UNIQUE DEFAULT encode(gen_random_bytes(24), 'base64url'),
  idempotency_key TEXT UNIQUE,
  lead_source TEXT DEFAULT 'public_web',

  ride_service_type TEXT CHECK (ride_service_type IS NULL OR ride_service_type IN (
    'airport_transfer', 'point_to_point', 'hourly_chauffeur', 'event_transportation'
  )),
  trip_type TEXT CHECK (trip_type IS NULL OR trip_type IN ('one_way', 'round_trip')),
  pickup_address TEXT DEFAULT '',
  dropoff_address TEXT DEFAULT '',
  stops JSONB NOT NULL DEFAULT '[]'::jsonb,
  flight_number TEXT DEFAULT '',
  airport_terminal TEXT DEFAULT '',
  passengers INTEGER DEFAULT 1,
  luggage INTEGER DEFAULT 0,
  estimated_duration_min INTEGER DEFAULT 60,
  estimated_distance_miles NUMERIC(8,2) DEFAULT 0,
  special_instructions TEXT DEFAULT '',
  driver_live_tracking_enabled BOOLEAN NOT NULL DEFAULT FALSE,
  driver_last_lat DOUBLE PRECISION,
  driver_last_lng DOUBLE PRECISION,
  driver_last_ping_at TIMESTAMPTZ,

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

  quote_notes TEXT DEFAULT '',
  quote_reviewed BOOLEAN NOT NULL DEFAULT FALSE,
  quote_sent_at TIMESTAMPTZ,
  subtotal_cents INTEGER NOT NULL DEFAULT 0,
  discount_cents INTEGER NOT NULL DEFAULT 0,
  total_cents INTEGER NOT NULL DEFAULT 0,
  deposit_cents INTEGER NOT NULL DEFAULT 0,
  amount_paid_cents INTEGER NOT NULL DEFAULT 0,
  balance_due_cents INTEGER NOT NULL DEFAULT 0,

  primary_start_at TIMESTAMPTZ NOT NULL,
  primary_end_at TIMESTAMPTZ NOT NULL,
  gcal_event_id TEXT DEFAULT '',
  gcal_sync_status TEXT NOT NULL DEFAULT 'not_connected',

  internal_notes TEXT DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.booking_legs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_id UUID NOT NULL REFERENCES public.bookings(id) ON DELETE CASCADE,
  leg_type TEXT NOT NULL CHECK (leg_type IN ('outbound', 'return', 'performance')),
  pickup_address TEXT DEFAULT '',
  dropoff_address TEXT DEFAULT '',
  start_at TIMESTAMPTZ NOT NULL,
  end_at TIMESTAMPTZ NOT NULL,
  buffer_before_min INTEGER NOT NULL DEFAULT 0,
  buffer_after_min INTEGER NOT NULL DEFAULT 0,
  blocked_window TSTZRANGE NOT NULL,
  assigned_user_id UUID NOT NULL REFERENCES public.profiles(id),
  is_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
  -- Hard database-level guard against concurrent overlapping confirmed commitments
  CONSTRAINT no_overlapping_confirmed_legs EXCLUDE USING GIST (
    assigned_user_id WITH =,
    blocked_window WITH &&
  ) WHERE (is_confirmed = TRUE)
);

CREATE TABLE IF NOT EXISTS public.quote_line_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_id UUID NOT NULL REFERENCES public.bookings(id) ON DELETE CASCADE,
  category TEXT NOT NULL CHECK (category IN ('base', 'hourly', 'tolls', 'parking', 'extra', 'discount')),
  description TEXT NOT NULL,
  quantity NUMERIC(8,2) NOT NULL DEFAULT 1,
  unit_price_cents INTEGER NOT NULL DEFAULT 0,
  total_cents INTEGER NOT NULL DEFAULT 0,
  sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS public.quote_templates (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT NOT NULL,
  booking_type TEXT NOT NULL CHECK (booking_type IN ('ride', 'music')),
  description TEXT DEFAULT '',
  default_deposit_pct INTEGER NOT NULL DEFAULT 25,
  items JSONB NOT NULL DEFAULT '[]'::jsonb,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.payments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_id UUID NOT NULL REFERENCES public.bookings(id) ON DELETE CASCADE,
  payment_type TEXT NOT NULL CHECK (payment_type IN ('deposit', 'balance', 'full', 'refund')),
  provider TEXT NOT NULL CHECK (provider IN ('stripe', 'manual')),
  status TEXT NOT NULL CHECK (status IN ('pending', 'succeeded', 'failed', 'refunded', 'provider_disconnected')),
  amount_cents INTEGER NOT NULL,
  provider_reference TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  recorded_by_user_id UUID REFERENCES public.profiles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.webhook_events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  provider TEXT NOT NULL,
  event_id TEXT NOT NULL UNIQUE,
  event_type TEXT NOT NULL,
  payload JSONB NOT NULL,
  processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.communications (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_id UUID REFERENCES public.bookings(id) ON DELETE CASCADE,
  contact_id UUID REFERENCES public.contacts(id) ON DELETE CASCADE,
  channel TEXT NOT NULL CHECK (channel IN ('email', 'sms', 'note', 'portal')),
  direction TEXT NOT NULL CHECK (direction IN ('outbound', 'inbound', 'internal')),
  subject TEXT DEFAULT '',
  body TEXT NOT NULL,
  delivery_status TEXT NOT NULL CHECK (delivery_status IN ('sent', 'provider_disconnected', 'manual_logged', 'failed')),
  provider_message_id TEXT DEFAULT '',
  created_by_user_id UUID REFERENCES public.profiles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  action TEXT NOT NULL,
  actor_user_id UUID REFERENCES public.profiles(id),
  actor_label TEXT NOT NULL,
  changes JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.follow_up_tasks (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_id UUID REFERENCES public.bookings(id) ON DELETE SET NULL,
  contact_id UUID REFERENCES public.contacts(id) ON DELETE SET NULL,
  title TEXT NOT NULL,
  due_at TIMESTAMPTZ NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done')),
  priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('normal', 'high')),
  assigned_user_id UUID REFERENCES public.profiles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.portfolio_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  instrument TEXT NOT NULL CHECK (instrument IN ('keyboards', 'bass_guitar', 'lead_guitar', 'drums', 'press')),
  media_type TEXT NOT NULL CHECK (media_type IN ('audio', 'video', 'photo')),
  title TEXT NOT NULL,
  subtitle TEXT DEFAULT '',
  description TEXT DEFAULT '',
  media_url TEXT NOT NULL,
  thumbnail_url TEXT DEFAULT '',
  venue_or_context TEXT DEFAULT '',
  duration_label TEXT DEFAULT '',
  is_public BOOLEAN NOT NULL DEFAULT TRUE,
  is_featured BOOLEAN NOT NULL DEFAULT FALSE,
  is_sample BOOLEAN NOT NULL DEFAULT TRUE,
  sort_order INTEGER NOT NULL DEFAULT 0,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.quick_action_tokens (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_id UUID NOT NULL REFERENCES public.bookings(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  allowed_actions TEXT NOT NULL DEFAULT 'accept,decline',
  expires_at TIMESTAMPTZ NOT NULL,
  used_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
