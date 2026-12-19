-- ============================================================================
-- Supabase / PostgreSQL Migration 003: Clearly Labeled Sample Branding & Templates
-- Note: Replace sample contact details, artist name, and portfolio items in CRM Settings.
-- ============================================================================

INSERT INTO public.business_settings (
  id, company_name, artist_name, tagline_car, tagline_music,
  logo_light_url, logo_dark_url, phone_car, phone_music, email_car, email_music,
  service_area, business_hours, timezone, social_links, instant_ride_confirmation,
  epk_headline, epk_bio, epk_location, epk_press_photo_url, epk_stage_rider_summary,
  is_sample_content
) VALUES (
  1,
  'Shalom Reserve',
  '[Sample Artist] Marcus Laurent Music',
  'Private Black Car & Executive Chauffeur Service',
  'Multi-Instrumentalist — Keyboards • Bass Guitar • Lead Guitar • Drums',
  '/assets/brand/shalom-reserve-light.png',
  '/assets/brand/shalom-reserve-dark.jpg',
  '(516) 673-3557',
  '(516) 673-3557',
  'srdanielclermond@gmail.com',
  'srdanielclermond@gmail.com',
  '[Sample Service Area] Tri-State Metro, Major Airports (JFK, LGA, EWR), and Private Events',
  '24/7 Chauffeur Dispatch by Reservation • Music Inquiries Mon–Sun 9:00 AM–9:00 PM',
  'America/New_York',
  '{"instagram":"https://instagram.com/shalomreserve.sample","youtube":"https://youtube.com/@shalomreserve.sample","spotify":"https://open.spotify.com","linkedin":"https://linkedin.com"}'::jsonb,
  FALSE,
  '[Sample Bio] Versatile Session & Live Multi-Instrumentalist',
  '[Sample Content — Edit in CRM Settings] Touring and studio multi-instrumentalist fluent across keyboards, 5-string bass guitar, lead guitar, and acoustic/hybrid drums. Available for weddings, corporate galas, church & gospel engagements, band substitutions, rehearsals, and studio tracking.',
  '[Sample Location] New York / Tri-State Metro',
  '/assets/daniel/daniel-press-portrait.jpg',
  '[Sample Technical Rider] Clean power at stage position, balanced stereo DI (keys/bass/guitar), dedicated monitor mix or IEM feed, and 45-minute setup + 30-minute soundcheck window.',
  TRUE
) ON CONFLICT (id) DO NOTHING;

INSERT INTO public.quote_templates (name, booking_type, description, default_deposit_pct, items)
VALUES
  (
    '[Sample] Airport Sedan Transfer (One-Way)',
    'ride',
    'Standard executive sedan airport transfer with flight tracking and 45-min grace period.',
    25,
    '[{"category":"base","description":"Executive Sedan Base Transfer","quantity":1,"unit_price_cents":14500},{"category":"tolls","description":"Estimated Bridge & Tunnel Tolls","quantity":1,"unit_price_cents":1800},{"category":"parking","description":"Airport Meet & Greet / Curbside Fee","quantity":1,"unit_price_cents":1500}]'::jsonb
  ),
  (
    '[Sample] Hourly Chauffeur Charter (3 Hr Min)',
    'ride',
    'Dedicated black car and chauffeur at your disposal for meetings, galas, or multi-stop evenings.',
    30,
    '[{"category":"hourly","description":"Chauffeur Hourly Rate (3 hr minimum)","quantity":3,"unit_price_cents":9500},{"category":"extra","description":"Complimentary Bottled Water & Amenities","quantity":1,"unit_price_cents":0}]'::jsonb
  ),
  (
    '[Sample] Live Band / Event Set (3 Hours)',
    'music',
    'Multi-instrumentalist performance including load-in, soundcheck, and up to 3 hours of live sets.',
    50,
    '[{"category":"base","description":"Live Performance Fee (Up to 3 Hours)","quantity":1,"unit_price_cents":65000},{"category":"extra","description":"Personal Rig / Backline & Travel","quantity":1,"unit_price_cents":12500}]'::jsonb
  ),
  (
    '[Sample] Studio Session / Band Sub (Half Day)',
    'music',
    'Charted or by-ear session work or short-notice band substitution on keys, bass, guitar, or drums.',
    50,
    '[{"category":"hourly","description":"Session / Sub Performance Rate (4 hrs)","quantity":4,"unit_price_cents":11000},{"category":"extra","description":"Chart Prep & Rig Setup","quantity":1,"unit_price_cents":6000}]'::jsonb
  );
