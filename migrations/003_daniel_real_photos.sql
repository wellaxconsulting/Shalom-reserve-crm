-- ============================================================================
-- Local SQLite Migration 003: Daniel Clermond Real Press & Instrument Photos
-- Automatically updates existing live production, local, and demo databases.
-- ============================================================================

UPDATE business_settings
SET epk_press_photo_url = '/assets/daniel/daniel-press-portrait.jpg'
WHERE id = 1;

-- Upgrade any legacy placeholder SVG thumbnails to Daniel's real instrument photography
UPDATE portfolio_items SET thumbnail_url = '/assets/daniel/daniel-keyboards.jpg' WHERE thumbnail_url = '/assets/portfolio/inst-keyboards.svg';
UPDATE portfolio_items SET thumbnail_url = '/assets/daniel/daniel-bass-guitar.jpg' WHERE thumbnail_url = '/assets/portfolio/inst-bass.svg';
UPDATE portfolio_items SET thumbnail_url = '/assets/daniel/daniel-lead-guitar.jpg' WHERE thumbnail_url = '/assets/portfolio/inst-lead-guitar.svg';
UPDATE portfolio_items SET thumbnail_url = '/assets/daniel/daniel-drums.jpg' WHERE thumbnail_url = '/assets/portfolio/inst-drums.svg';
UPDATE portfolio_items
SET media_url = '/assets/daniel/daniel-press-portrait.jpg',
    thumbnail_url = '/assets/daniel/daniel-press-portrait.jpg',
    title = 'Daniel Clermond — Official Press Portrait',
    subtitle = 'Press & Promotional Photography',
    description = 'Official full-length artist portrait for event flyers, press kits, and concert programs.',
    is_sample = 0
WHERE media_url = '/assets/portfolio/press-hero.svg';

-- Ensure all 7 real photos appear publicly in Daniel Clermond's portfolio gallery (idempotent)
INSERT INTO portfolio_items (
  instrument, media_type, title, subtitle, description,
  media_url, thumbnail_url, venue_or_context, duration_label,
  is_public, is_featured, is_sample, sort_order, created_at, updated_at
)
SELECT 'press', 'photo', 'Daniel Clermond — Official Artist Portrait', 'Executive Press Photo',
       'Official promotional portrait for weddings, corporate galas, church engagements, and live concert billing.',
       '/assets/daniel/daniel-press-portrait.jpg', '/assets/daniel/daniel-press-portrait.jpg',
       'Official EPK', 'Photo', 1, 1, 0, 1, datetime('now') || 'Z', datetime('now') || 'Z'
WHERE NOT EXISTS (SELECT 1 FROM portfolio_items WHERE media_url = '/assets/daniel/daniel-press-portrait.jpg');

INSERT INTO portfolio_items (
  instrument, media_type, title, subtitle, description,
  media_url, thumbnail_url, venue_or_context, duration_label,
  is_public, is_featured, is_sample, sort_order, created_at, updated_at
)
SELECT 'keyboards', 'photo', 'Yamaha Keyboards — Studio & Live Rig', 'Keyboards & Piano',
       'Daniel Clermond performing on Yamaha keyboards with percussion accompaniment.',
       '/assets/daniel/daniel-keyboards.jpg', '/assets/daniel/daniel-keyboards.jpg',
       'Keyboards Showcase', 'Photo', 1, 1, 0, 2, datetime('now') || 'Z', datetime('now') || 'Z'
WHERE NOT EXISTS (SELECT 1 FROM portfolio_items WHERE media_url = '/assets/daniel/daniel-keyboards.jpg');

INSERT INTO portfolio_items (
  instrument, media_type, title, subtitle, description,
  media_url, thumbnail_url, venue_or_context, duration_label,
  is_public, is_featured, is_sample, sort_order, created_at, updated_at
)
SELECT 'bass_guitar', 'photo', 'Studio Bass Guitar Session Portrait', 'Bass Guitar • Live & Tracking',
       'Groove-driven electric bass performance for live bands, receptions, gospel sets, and studio tracking.',
       '/assets/daniel/daniel-bass-guitar.jpg', '/assets/daniel/daniel-bass-guitar.jpg',
       'Studio Session', 'Photo', 1, 1, 0, 3, datetime('now') || 'Z', datetime('now') || 'Z'
WHERE NOT EXISTS (SELECT 1 FROM portfolio_items WHERE media_url = '/assets/daniel/daniel-bass-guitar.jpg');

INSERT INTO portfolio_items (
  instrument, media_type, title, subtitle, description,
  media_url, thumbnail_url, venue_or_context, duration_label,
  is_public, is_featured, is_sample, sort_order, created_at, updated_at
)
SELECT 'lead_guitar', 'photo', 'Studio Lead Guitar Showcase', 'Lead Guitar • Jazz, Soul & Contemporary',
       'Expressive electric lead guitar tone for live stages, private events, and studio overdubs.',
       '/assets/daniel/daniel-lead-guitar.jpg', '/assets/daniel/daniel-lead-guitar.jpg',
       'Studio Session', 'Photo', 1, 1, 0, 4, datetime('now') || 'Z', datetime('now') || 'Z'
WHERE NOT EXISTS (SELECT 1 FROM portfolio_items WHERE media_url = '/assets/daniel/daniel-lead-guitar.jpg');

INSERT INTO portfolio_items (
  instrument, media_type, title, subtitle, description,
  media_url, thumbnail_url, venue_or_context, duration_label,
  is_public, is_featured, is_sample, sort_order, created_at, updated_at
)
SELECT 'drums', 'photo', 'Acoustic Drum Kit Studio Session', 'Drums & Percussion',
       'Pocket-focused acoustic drumming for live bands, worship engagements, weddings, and studio sessions.',
       '/assets/daniel/daniel-drums.jpg', '/assets/daniel/daniel-drums.jpg',
       'Studio Session', 'Photo', 1, 1, 0, 5, datetime('now') || 'Z', datetime('now') || 'Z'
WHERE NOT EXISTS (SELECT 1 FROM portfolio_items WHERE media_url = '/assets/daniel/daniel-drums.jpg');

INSERT INTO portfolio_items (
  instrument, media_type, title, subtitle, description,
  media_url, thumbnail_url, venue_or_context, duration_label,
  is_public, is_featured, is_sample, sort_order, created_at, updated_at
)
SELECT 'keyboards', 'photo', 'Live Dual-Tier Yamaha MOX8 & Montage Performance', 'Live Ensemble & Band Direction',
       'Performing live on dual Yamaha MOX8 and Montage keyboards alongside full band and percussion.',
       '/assets/daniel/daniel-live-band-keys.jpg', '/assets/daniel/daniel-live-band-keys.jpg',
       'Live Band Performance', 'Photo', 1, 1, 0, 6, datetime('now') || 'Z', datetime('now') || 'Z'
WHERE NOT EXISTS (SELECT 1 FROM portfolio_items WHERE media_url = '/assets/daniel/daniel-live-band-keys.jpg');

INSERT INTO portfolio_items (
  instrument, media_type, title, subtitle, description,
  media_url, thumbnail_url, venue_or_context, duration_label,
  is_public, is_featured, is_sample, sort_order, created_at, updated_at
)
SELECT 'keyboards', 'photo', 'Live Worship & Stage Yamaha Montage Set', 'Live Performance • Keyboards',
       'Live stage performance on Yamaha Montage with percussionists.',
       '/assets/daniel/daniel-live-montage.jpg', '/assets/daniel/daniel-live-montage.jpg',
       'Live Stage', 'Photo', 1, 0, 0, 7, datetime('now') || 'Z', datetime('now') || 'Z'
WHERE NOT EXISTS (SELECT 1 FROM portfolio_items WHERE media_url = '/assets/daniel/daniel-live-montage.jpg');
