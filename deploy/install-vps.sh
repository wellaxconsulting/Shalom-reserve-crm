#!/usr/bin/env bash
# ==============================================================================
# Hostinger VPS Dual-Domain Deployment Script (Ubuntu / Debian)
# Connects BOTH shalomreserve.com (or book.shalomreserve.com) AND danielclermond.com
# Usage (on your Hostinger VPS as root):
#   sudo bash deploy/install-vps.sh book.shalomreserve.com danielclermond.com srdanielclermond@gmail.com
# ==============================================================================
set -euo pipefail

CAR_DOMAIN="${1:-book.shalomreserve.com}"
ARTIST_DOMAIN="${2:-danielclermond.com}"
CERT_EMAIL="${3:-srdanielclermond@gmail.com}"
APP_DIR="/opt/shalom-reserve-crm"

echo "==> Installing system packages (python3, nginx, certbot)..."
apt-get update -y
apt-get install -y python3 nginx certbot python3-certbot-nginx

echo "==> Installing Shalom Reserve & Daniel Clermond CRM to ${APP_DIR}..."
mkdir -p "${APP_DIR}"
rsync -a --exclude 'data/*.db*' --exclude '.env' ./ "${APP_DIR}/"
mkdir -p "${APP_DIR}/data/uploads"

if [ ! -f "${APP_DIR}/.env" ]; then
  cp "${APP_DIR}/.env.example" "${APP_DIR}/.env"
  SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
  sed -i "s|APP_ENV=development|APP_ENV=production|g" "${APP_DIR}/.env"
  sed -i "s|APP_BASE_URL=.*|APP_BASE_URL=https://${CAR_DOMAIN}|g" "${APP_DIR}/.env"
  sed -i "s|SESSION_SECRET=.*|SESSION_SECRET=${SECRET}|g" "${APP_DIR}/.env"
  echo "Created ${APP_DIR}/.env with a generated SESSION_SECRET."
fi

chown -R www-data:www-data "${APP_DIR}"
chmod 600 "${APP_DIR}/.env"

echo "==> Installing systemd service..."
cp "${APP_DIR}/deploy/shalom-reserve-crm.service" /etc/systemd/system/shalom-reserve-crm.service
systemctl daemon-reload
systemctl enable shalom-reserve-crm
systemctl restart shalom-reserve-crm

echo "==> Configuring Nginx for ${CAR_DOMAIN} and ${ARTIST_DOMAIN}..."
sed -e "s|book.shalomreserve.com|${CAR_DOMAIN}|g" \
    -e "s|danielclermond.com|${ARTIST_DOMAIN}|g" \
    "${APP_DIR}/deploy/nginx-shalomreserve.conf" > "/etc/nginx/sites-available/shalom-daniel-crm"
ln -sf "/etc/nginx/sites-available/shalom-daniel-crm" "/etc/nginx/sites-enabled/shalom-daniel-crm"
nginx -t
systemctl reload nginx

if [ -n "${CERT_EMAIL}" ]; then
  echo "==> Requesting free Let's Encrypt HTTPS certificates for ${CAR_DOMAIN}, ${ARTIST_DOMAIN}, and www.${ARTIST_DOMAIN}..."
  certbot --nginx -d "${CAR_DOMAIN}" -d "${ARTIST_DOMAIN}" -d "www.${ARTIST_DOMAIN}" --non-interactive --agree-tos -m "${CERT_EMAIL}" --redirect || true
fi

echo "==> Done! Verify service status with: systemctl status shalom-reserve-crm"
