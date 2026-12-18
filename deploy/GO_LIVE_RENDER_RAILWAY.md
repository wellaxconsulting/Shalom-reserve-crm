# Go Live on `shalomreserve.com` & `danielclermond.com` (Render.com or Railway.app + Hostinger DNS)

Follow these 3 steps to replace the Hostinger parked page on **`shalomreserve.com`** and activate **`danielclermond.com`** live on the internet with automatic free HTTPS.

---

## Step 1: Push This Project to a Private GitHub Repository
Your project folder at `/Users/gardyjean/.gemini/antigravity/scratch/shalom-reserve-crm` is already initialized as a clean Git repo (with `.gitignore` excluding `.env` and local SQLite files).

1. Create a new **Private** repository on GitHub (e.g., `shalom-reserve-crm`) at https://github.com/new.
2. Run these two commands in Terminal:
   ```bash
   cd /Users/gardyjean/.gemini/antigravity/scratch/shalom-reserve-crm
   git remote add origin https://github.com/<YOUR-GITHUB-USERNAME>/shalom-reserve-crm.git
   git push -u origin main
   ```

---

## Step 2: Deploy to Render.com (Recommended) or Railway.app

### Option A — Render.com (1-Click Blueprint via `render.yaml`)
1. Sign in at https://dashboard.render.com → click **New + → Blueprint**.
2. Connect your GitHub account and select **`shalom-reserve-crm`**.
3. Render automatically reads `render.yaml`, mounts a **persistent disk at `/var/data`** (so your SQLite database & uploaded photos/audio persist across deploys), generates a secure `SESSION_SECRET`, and deploys your Docker container in ~30 seconds.
4. Once status says **Live**, open **Settings → Custom Domains** on your Render service and click **Add Custom Domain** four times:
   - `shalomreserve.com`
   - `www.shalomreserve.com`
   - `danielclermond.com`
   - `www.danielclermond.com`
5. Render will show you the exact **A record IP address** (typically `216.24.57.1`) and **CNAME target** (`shalom-reserve-crm.onrender.com`).

### Option B — Railway.app
1. Sign in at https://railway.app → **New Project → Deploy from GitHub Repo** → select **`shalom-reserve-crm`**.
2. Add a **Volume** mounted at `/var/data` (so your SQLite DB & uploads persist).
3. In **Variables**, add:
   - `APP_ENV=production`
   - `APP_BASE_URL=https://shalomreserve.com`
   - `DATA_DIR=/var/data`
   - `BUSINESS_TIMEZONE=America/New_York`
   - `SESSION_SECRET=<paste a random 64-character string>`
4. Under **Settings → Networking → Custom Domains**, add `shalomreserve.com`, `www.shalomreserve.com`, `danielclermond.com`, and `www.danielclermond.com`.

---

## Step 3: Update DNS in Hostinger hPanel (Activates Both Domains!)
Log into **https://hpanel.hostinger.com** → **Domains** and update **DNS / Nameservers** for BOTH domains:

### 1. For `shalomreserve.com`
- Delete any existing parked `A` record for `@` (Hostinger parking IP) if present.
- Add **A Record**: Name `@` → Points to Render's IP (e.g., `216.24.57.1`) | TTL `300`
- Add **CNAME Record**: Name `www` → Target your Render/Railway hostname (e.g., `shalom-reserve-crm.onrender.com`) | TTL `300`

### 2. For `danielclermond.com`
- Delete any existing parked `A` record for `@` if present.
- Add **A Record**: Name `@` → Points to the **exact same** Render IP (e.g., `216.24.57.1`) | TTL `300`
- Add **CNAME Record**: Name `www` → Target the **exact same** Render/Railway hostname (e.g., `shalom-reserve-crm.onrender.com`) | TTL `300`

*(DNS updates usually propagate in 2–15 minutes, and Render/Railway automatically issues free HTTPS SSL certificates for all four hostnames!)*

---

## What Goes Live Automatically Once DNS Propagates
- **`https://shalomreserve.com`** → **Shalom Reserve** Executive Black Car Homepage, `/book-ride`, `/rider` (Rider Portal), and `/crm` (Super Admin, Admin, Driver Portals)
- **`https://danielclermond.com`** → **Daniel Clermond** Multi-Instrumentalist Showcase (Keyboards, Bass Guitar, Lead Guitar, Drums) and `/book-music`!

### First-Day Launch Security Steps
1. Sign into `https://shalomreserve.com/crm` as Super Admin (`owner@shalomreserve.local` / `OwnerDemo!2026`), create your permanent Super Admin account or change all demo passwords immediately.
2. Add your 16-character Gmail App Password for `srdanielclermond@gmail.com` as `SMTP_PASSWORD` in Render/Railway Environment Variables to activate automatic customer & quote emails.
3. Keep your Hostinger email forwarder pointing `@shalomreserve.com` → `srdanielclermond@gmail.com`.
