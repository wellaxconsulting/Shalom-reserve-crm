-- ============================================================================
-- Supabase / PostgreSQL Migration 002: Row-Level Security (RLS) & Scoped Views
-- Enforces strict isolation between Owner/Admin, Assigned Drivers, and Customers
-- ============================================================================

CREATE OR REPLACE FUNCTION public.is_owner()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid() AND role = 'owner' AND is_active = TRUE
  );
$$;

CREATE OR REPLACE FUNCTION public.is_driver()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid() AND role = 'driver' AND is_active = TRUE
  );
$$;

-- Enable RLS on every table
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.business_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.contacts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.booking_legs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.quote_line_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.quote_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.webhook_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.communications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.follow_up_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.portfolio_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.quick_action_tokens ENABLE ROW LEVEL SECURITY;

-- Profiles: owners manage all; drivers read/update their own profile only
CREATE POLICY "owners_all_profiles" ON public.profiles
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "self_read_profile" ON public.profiles
  FOR SELECT USING (id = auth.uid());

-- Business settings: public read for brand display; owner-only write
CREATE POLICY "public_read_settings" ON public.business_settings
  FOR SELECT USING (TRUE);
CREATE POLICY "owner_manage_settings" ON public.business_settings
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());

-- Portfolio items: public sees only is_public = TRUE; owner manages all
CREATE POLICY "public_read_visible_portfolio" ON public.portfolio_items
  FOR SELECT USING (is_public = TRUE OR public.is_owner());
CREATE POLICY "owner_manage_portfolio" ON public.portfolio_items
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());

-- Contacts: ONLY owners read/write full contacts (private_notes stays strictly off-limits to drivers)
CREATE POLICY "owner_all_contacts" ON public.contacts
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());

-- Bookings: owners full access; drivers strictly restricted to their own assigned rides
-- NOTE: Drivers query public.driver_assigned_rides view which strips internal_notes & financial margins
CREATE POLICY "owner_all_bookings" ON public.bookings
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());

CREATE POLICY "driver_read_own_rides" ON public.bookings
  FOR SELECT USING (
    public.is_driver()
    AND booking_type = 'ride'
    AND assigned_driver_id = auth.uid()
  );

-- Scoped Driver View exposing ONLY customer name/phone and trip logistics for assigned rides
CREATE OR REPLACE VIEW public.driver_assigned_rides AS
SELECT
  b.id,
  b.reference_code,
  b.status,
  b.ride_service_type,
  b.trip_type,
  b.pickup_address,
  b.dropoff_address,
  b.stops,
  b.flight_number,
  b.airport_terminal,
  b.passengers,
  b.luggage,
  b.special_instructions,
  b.primary_start_at,
  b.primary_end_at,
  b.driver_live_tracking_enabled,
  c.full_name AS customer_name,
  c.phone AS customer_phone
FROM public.bookings b
JOIN public.contacts c ON c.id = b.contact_id
WHERE b.booking_type = 'ride'
  AND b.assigned_driver_id = auth.uid();

-- Booking legs: owners all; drivers only legs of their own assigned rides
CREATE POLICY "owner_all_legs" ON public.booking_legs
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "driver_read_own_legs" ON public.booking_legs
  FOR SELECT USING (
    public.is_driver()
    AND EXISTS (
      SELECT 1 FROM public.bookings b
      WHERE b.id = booking_legs.booking_id
        AND b.booking_type = 'ride'
        AND b.assigned_driver_id = auth.uid()
    )
  );

-- Owner-only tables (strictly blocked from drivers and anonymous users)
CREATE POLICY "owner_only_quote_items" ON public.quote_line_items
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "owner_only_quote_templates" ON public.quote_templates
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "owner_only_payments" ON public.payments
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "owner_only_webhooks" ON public.webhook_events
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "owner_only_communications" ON public.communications
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "owner_only_audit_logs" ON public.audit_logs
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "owner_only_tasks" ON public.follow_up_tasks
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());
CREATE POLICY "owner_only_quick_tokens" ON public.quick_action_tokens
  FOR ALL USING (public.is_owner()) WITH CHECK (public.is_owner());

-- Customer secure token-scoped RPC (returns ONLY the matching booking, never internal_notes)
CREATE OR REPLACE FUNCTION public.get_customer_booking_by_token(p_token TEXT)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  result JSONB;
BEGIN
  SELECT jsonb_build_object(
    'reference_code', b.reference_code,
    'booking_type', b.booking_type,
    'status', b.status,
    'payment_status', b.payment_status,
    'primary_start_at', b.primary_start_at,
    'primary_end_at', b.primary_end_at,
    'pickup_address', b.pickup_address,
    'dropoff_address', b.dropoff_address,
    'venue_name', b.venue_name,
    'instrument_requested', b.instrument_requested,
    'subtotal_cents', b.subtotal_cents,
    'discount_cents', b.discount_cents,
    'total_cents', b.total_cents,
    'deposit_cents', b.deposit_cents,
    'amount_paid_cents', b.amount_paid_cents,
    'balance_due_cents', b.balance_due_cents,
    'quote_notes', b.quote_notes,
    'customer_name', c.full_name
  )
  INTO result
  FROM public.bookings b
  JOIN public.contacts c ON c.id = b.contact_id
  WHERE b.customer_portal_token = p_token;

  RETURN result;
END;
$$;
