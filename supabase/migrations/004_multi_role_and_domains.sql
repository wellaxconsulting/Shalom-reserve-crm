-- ============================================================================
-- Supabase / PostgreSQL Migration 004: Multi-Role RBAC & Dual Domains
-- Roles: super_admin, admin, driver, rider
-- Domains: shalomreserve.com (Black Car) & danielclermond.com (Musician)
-- ============================================================================

ALTER TABLE public.profiles
  DROP CONSTRAINT IF EXISTS profiles_role_check;

ALTER TABLE public.profiles
  ADD CONSTRAINT profiles_role_check
  CHECK (role IN ('super_admin', 'admin', 'owner', 'driver', 'rider'));

UPDATE public.profiles SET role = 'super_admin' WHERE role = 'owner';

ALTER TABLE public.business_settings
  ADD COLUMN IF NOT EXISTS black_car_domain TEXT NOT NULL DEFAULT 'shalomreserve.com',
  ADD COLUMN IF NOT EXISTS artist_domain TEXT NOT NULL DEFAULT 'danielclermond.com';

UPDATE public.business_settings
SET artist_name = 'Daniel Clermond',
    black_car_domain = 'shalomreserve.com',
    artist_domain = 'danielclermond.com'
WHERE id = 1;

CREATE OR REPLACE FUNCTION public.is_super_admin()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid() AND role IN ('super_admin', 'owner') AND is_active = TRUE
  );
$$;

CREATE OR REPLACE FUNCTION public.is_admin_or_above()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.profiles
    WHERE id = auth.uid() AND role IN ('super_admin', 'admin', 'owner') AND is_active = TRUE
  );
$$;

-- Update existing is_owner() helper so existing RLS policies grant operations access to Admin & Super Admin
CREATE OR REPLACE FUNCTION public.is_owner()
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
AS $$
  SELECT public.is_admin_or_above();
$$;

-- Rider RLS: riders may read ONLY bookings tied to their own verified email
CREATE POLICY "rider_read_own_bookings" ON public.bookings
  FOR SELECT USING (
    EXISTS (
      SELECT 1 FROM public.profiles p
      JOIN public.contacts c ON LOWER(c.email) = LOWER(p.email)
      WHERE p.id = auth.uid()
        AND p.role = 'rider'
        AND p.is_active = TRUE
        AND c.id = bookings.contact_id
    )
  );
