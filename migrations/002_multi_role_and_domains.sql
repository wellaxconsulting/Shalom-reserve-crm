-- ============================================================================
-- Local SQLite Migration 002: Multi-Role RBAC (Super Admin, Admin, Driver, Rider)
-- and Dual-Domain Configuration (shalomreserve.com + danielclermond.com)
-- ============================================================================

PRAGMA foreign_keys = OFF;
BEGIN TRANSACTION;

CREATE TABLE users_new (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('super_admin', 'admin', 'owner', 'driver', 'rider')),
  phone TEXT DEFAULT '',
  is_active INTEGER NOT NULL DEFAULT 1,
  driver_tracking_consent INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

INSERT INTO users_new (id, email, password_hash, full_name, role, phone, is_active, driver_tracking_consent, created_at)
SELECT id, email, password_hash, full_name,
       CASE WHEN role = 'owner' THEN 'super_admin' ELSE role END,
       phone, is_active, driver_tracking_consent, created_at
FROM users;

DROP TABLE users;
ALTER TABLE users_new RENAME TO users;

ALTER TABLE business_settings ADD COLUMN black_car_domain TEXT NOT NULL DEFAULT 'shalomreserve.com';
ALTER TABLE business_settings ADD COLUMN artist_domain TEXT NOT NULL DEFAULT 'danielclermond.com';

UPDATE business_settings
SET artist_name = 'Daniel Clermond',
    black_car_domain = 'shalomreserve.com',
    artist_domain = 'danielclermond.com',
    email_car = 'srdanielclermond@gmail.com',
    email_music = 'srdanielclermond@gmail.com',
    phone_car = '(516) 673-3557',
    phone_music = '(516) 673-3557'
WHERE id = 1;

COMMIT;
PRAGMA foreign_keys = ON;
