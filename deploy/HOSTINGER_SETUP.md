# Connecting Shalom Reserve CRM to Hostinger (`shalomreserve.com`)

This guide connects your new CRM, Black Car Booking, and Multi-Instrumentalist Portfolio to **`shalomreserve.com`** on Hostinger **without disturbing your existing website or QR code destinations** until you explicitly authorize a cutover.

---

## Recommended Architecture: Subdomain (`book.shalomreserve.com`)

Using a dedicated subdomain (`book.shalomreserve.com` or `crm.shalomreserve.com`) is the safest way to go live:
- Your existing `shalomreserve.com` website and printed QR codes stay 100% intact.
- You can link buttons or embed the live booking forms directly inside your Hostinger website pages.
- Later, if you want the CRM to become the primary site at `shalomreserve.com`, you simply update the domain in Nginx + DNS.

---

## Step 1: Choose Your Hosting Path

### Path A — Hostinger VPS (Full Control, Single Vendor)
1. Upload the `shalom-reserve-crm` folder to your Hostinger VPS (via `scp` or `git`).
2. In **Hostinger hPanel → Domains → `shalomreserve.com` → DNS / Nameservers**, add an **A Record**:
   - **Type:** `A`
   - **Name:** `book` (creates `book.shalomreserve.com`)
   - **Points to:** Your Hostinger VPS IPv4 address
   - **TTL:** `300`
3. SSH into your Hostinger VPS and run the turnkey installer:
   ```bash
   cd /path/to/shalom-reserve-crm
   sudo bash deploy/install-vps.sh book.shalomreserve.com your-email@shalomreserve.com
   ```
   This installs the `systemd` background service (`shalom-reserve-crm`), configures Nginx reverse proxy, generates a secure `SESSION_SECRET`, and provisions a free Let's Encrypt SSL certificate.

### Path B — Hostinger Shared Hosting / Hostinger Website Builder / WordPress (No VPS)
Hostinger Shared Hosting and Hostinger Website Builder do not run persistent Python/SQLite backend servers directly, so pair them cleanly:
1. Deploy `shalom-reserve-crm` to any lightweight Python host (**Render**, **Railway**, or **Fly.io**, or upgrade to a **Hostinger KVM VPS**).
2. In **Hostinger hPanel → Domains → `shalomreserve.com` → DNS / Nameservers**, add a **CNAME Record**:
   - **Type:** `CNAME`
   - **Name:** `book`
   - **Target:** Your hosted app's domain (e.g., `shalom-reserve-crm.onrender.com`)
   - **TTL:** `300`
3. In your host's environment variables (`.env`), set:
   ```env
   APP_ENV=production
   APP_BASE_URL=https://book.shalomreserve.com
   EMBED_ALLOWED_ORIGINS=https://shalomreserve.com https://www.shalomreserve.com
   SESSION_SECRET=<generate-a-64-char-random-hex-string>
   ```

---

## Step 2: Link or Embed on `shalomreserve.com` (Hostinger Website Builder or WordPress)

Open **CRM → Settings & Integrations → Hostinger & `shalomreserve.com` Connection** to copy ready-to-paste links and embed codes anytime:

### Direct Navigation Buttons (Fastest on Mobile)
- **Book a Ride:** `https://book.shalomreserve.com/book-ride`
- **Musician Portfolio (All 4 Instruments):** `https://book.shalomreserve.com/artist`
- **Book the Musician:** `https://book.shalomreserve.com/book-music`
- **Private Owner & Driver CRM:** `https://book.shalomreserve.com/crm`

### Seamless Embedded Sections (`?embed=1` hides duplicate headers/footers)
In Hostinger Website Builder (**Add Elements → Embed Code**) or WordPress (**Custom HTML Block**), paste:

**Book a Black Car Ride:**
```html
<iframe src="https://book.shalomreserve.com/book-ride?embed=1" title="Book a Black Car Ride — Shalom Reserve" style="width:100%;min-height:1080px;border:0;border-radius:12px;" loading="lazy"></iframe>
```

**Artist Portfolio (Keyboards, Bass Guitar, Lead Guitar, Drums):**
```html
<iframe src="https://book.shalomreserve.com/artist?embed=1" title="Multi-Instrumentalist Portfolio — Shalom Reserve" style="width:100%;min-height:1350px;border:0;border-radius:12px;" loading="lazy"></iframe>
```

**Book the Musician:**
```html
<iframe src="https://book.shalomreserve.com/book-music?embed=1" title="Book the Musician — Shalom Reserve" style="width:100%;min-height:1120px;border:0;border-radius:12px;" loading="lazy"></iframe>
```

---

## Step 3: Post-Launch Security Checklist
1. Change the demo Owner and Driver passwords immediately (or create new staff accounts and deactivate demo users).
2. Replace sample phone numbers, emails, artist name, bio, and portfolio media in **CRM → Settings** and **CRM → Portfolio Editor**, then uncheck **"Show Sample Branding Active Notice Banner"**.
3. Supply live provider keys in `.env` on the server (never in frontend code) when ready to enable **Google Calendar**, **SMTP Email**, **Twilio SMS**, **Stripe**, and **Google Maps**.


---

## Step 4: Transferring & Forwarding Hostinger Email to `srdanielclermond@gmail.com`

### A. Forward All New Incoming Hostinger Emails to Gmail (Instant, Zero Downtime)
1. Log into **Hostinger hPanel** → **Emails** → select **`shalomreserve.com`**.
2. Click **Forwarders** in the left sidebar → **Create a forwarder**.
3. Select your Hostinger mailbox (e.g., `info@shalomreserve.com`, `dispatch@shalomreserve.com`, or set a Catch-All) and set **Forward to:** **`srdanielclermond@gmail.com`**.
4. Repeat for any additional `@shalomreserve.com` addresses you want routed into `srdanielclermond@gmail.com`.

### B. Import Existing / Past Hostinger Emails into `srdanielclermond@gmail.com`
1. Open Gmail signed in as **`srdanielclermond@gmail.com`** → click the **Gear icon → See all settings → Accounts and Import**.
2. Under **Check mail from other accounts**, click **Add a mail account** (or **Import mail and contacts**).
3. Enter your Hostinger email address and choose **Import emails from my other account (POP3)** using Hostinger's server settings:
   - **POP Server:** `pop.hostinger.com` | **Port:** `995` | **SSL:** Checked (`Always use a secure connection`)
   - **Username:** Your full `@shalomreserve.com` email address
   - **Password:** Your Hostinger email mailbox password
4. *(Optional)* To reply *from* `@shalomreserve.com` directly inside Gmail, under **Send mail as**, click **Add another email address** using:
   - **SMTP Server:** `smtp.hostinger.com` | **Port:** `465` (SSL) or `587` (TLS)

### C. Enable Live Automated Emails from the CRM via `srdanielclermond@gmail.com`
1. Enable 2-Step Verification on `srdanielclermond@gmail.com`, then create a 16-character **Google App Password** at `https://myaccount.google.com/apppasswords`.
2. Add these lines to your server `.env` file and restart the CRM:
   ```env
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USERNAME=srdanielclermond@gmail.com
   SMTP_PASSWORD=xxxx-xxxx-xxxx-xxxx
   SMTP_FROM_EMAIL=srdanielclermond@gmail.com
   SMTP_FROM_NAME=Shalom Reserve
   ```

---

## Step 5: Driver Reserve iMessage / SMS Alerts to `(516) 673-3557`

- **1-Tap Apple iMessage (Active Right Now — Zero Cost):**
  - The CRM's Chauffeur Dispatch phone is set to **`(516) 673-3557`**.
  - Inside any ride booking in the CRM, click **`iMessage (516) 673-3557`** to open Apple Messages on Mac or iPhone pre-filled with the booking reference, passenger name/phone, date/time, pickup/drop-off, flight info, and notes.
- **24/7 Automatic Background SMS to `+15166733557` (Optional Server Upgrade):**
  - Apple does not provide a cloud web API for headless iMessage sending, so for unattended 24/7 alerts straight to your iPhone Messages app when a customer submits a ride while your Mac is asleep, add Twilio credentials in `.env`:
    ```env
    TWILIO_ACCOUNT_SID=AC...
    TWILIO_AUTH_TOKEN=...
    TWILIO_FROM_NUMBER=+1...
    ```
  - Every new ride request will automatically text **`+15166733557`** with the full reservation summary and expiring Accept/Decline link.

---

## Step 6: Google Calendar Setup (`srdanielclermond@gmail.com`)

- **1-Click Add to Google Calendar (Active Right Now):**
  - Every booking drawer and every item in the **Unified Calendar** now includes a **`+ Google Cal`** / **`Add to Google Calendar`** button that opens Google Calendar pre-populated with the exact blocked time window (including travel/setup/soundcheck buffers), pickup/venue location, and client details.
- **Two-Way Automated Google Calendar API Sync (Optional Server Upgrade):**
  - Create a Google Cloud OAuth Client (Desktop/Web) with the Google Calendar API enabled, generate a refresh token for `srdanielclermond@gmail.com`, and add `GOOGLE_CALENDAR_ID=srdanielclermond@gmail.com`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REFRESH_TOKEN` to `.env`.


---

## Step 7: Connecting BOTH `shalomreserve.com` AND `danielclermond.com` on Hostinger

One CRM backend powers **both** domains automatically via the incoming `Host` header:
- **`shalomreserve.com` / `book.shalomreserve.com`** → Serves the **Shalom Reserve** Black Car homepage, `/book-ride`, `/rider`, and `/crm` (Super Admin, Admin, Driver).
- **`danielclermond.com` / `www.danielclermond.com`** → Automatically lands visitors directly on **Daniel Clermond's Multi-Instrumentalist Showcase** (all 4 instruments: Keyboards, Bass Guitar, Lead Guitar, Drums) and `/book-music`!

### Hostinger DNS Records (Add in hPanel → Domains → DNS / Nameservers)
1. **For `shalomreserve.com`** (keeps your existing homepage & QR codes untouched until you switch):
   - Add **A Record** (VPS) or **CNAME** (Cloud host): Name `book` → your server IP / host target (`book.shalomreserve.com`).
2. **For `danielclermond.com`**:
   - Add **A Record**: Name `@` → your server IPv4 address (for `danielclermond.com`).
   - Add **A Record** (or CNAME to `danielclermond.com`): Name `www` → your server IPv4 address (for `www.danielclermond.com`).
3. Run the dual-domain VPS installer:
   ```bash
   sudo bash deploy/install-vps.sh book.shalomreserve.com danielclermond.com srdanielclermond@gmail.com
   ```
4. Both domains are pre-whitelisted in `EMBED_ALLOWED_ORIGINS` (`https://shalomreserve.com https://www.shalomreserve.com https://danielclermond.com https://www.danielclermond.com`) so iframe embeds also work seamlessly on either Hostinger Website Builder / WordPress site.
