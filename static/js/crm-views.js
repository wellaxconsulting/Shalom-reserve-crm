import { api, badge, esc, formatInstrument, money, navigate, state, statusLabel, toast } from "./api.js?v=20261219b";
import { openBookingDrawer } from "./crm-booking-drawer.js?v=20261219b";

// ==================== LOGIN VIEW ====================
export function renderCrmLoginPage() {
  const s = state.bootstrap.settings;
  const isProd = Boolean(state.bootstrap.is_production);
  return `
    <div style="min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px;background:linear-gradient(155deg,#0d0f12,#1d1a14)">
      <div class="card stack-md" style="width:min(500px,100%)">
        <div style="text-align:center">
          <img src="${esc(s.logo_light_url)}" alt="${esc(s.company_name)}" style="max-height:76px;margin-bottom:8px" />
          <h1 style="margin:0;font-family:var(--font-serif);font-size:28px">Multi-Portal Sign In</h1>
          <p style="margin:4px 0 0;font-size:14px;color:var(--ink-secondary)">Super Admin &bull; Admin &bull; Driver &bull; Rider Portals</p>
        </div>
        <div id="login-error"></div>
        <form id="crm-login-form" class="stack-md">
          <div class="field">
            <label for="login-email">Email</label>
            <input class="input" type="email" id="login-email" name="email" required autocomplete="username" placeholder="you@shalomreserve.com" value="${isProd ? "" : "owner@shalomreserve.local"}" />
          </div>
          <div class="field">
            <label for="login-password">Password</label>
            <input class="input" type="password" id="login-password" name="password" required autocomplete="current-password" placeholder="Enter your password" value="${isProd ? "" : "OwnerDemo!2026"}" />
          </div>
          <button type="submit" class="btn btn-primary btn-lg" style="width:100%">Sign In</button>
        </form>
        ${isProd ? "" : `
        <div class="card-champagne stack-sm" style="font-size:12px">
          <strong>Local Demo Accounts (Development Only — Hidden in Production):</strong>
          <div class="row">
            <button type="button" class="btn btn-dark btn-sm" data-fill-login="owner@shalomreserve.local|OwnerDemo!2026">Super Admin</button>
            <button type="button" class="btn btn-outline btn-sm" data-fill-login="admin@shalomreserve.local|AdminDemo!2026">Admin</button>
            <button type="button" class="btn btn-outline btn-sm" data-fill-login="driver1@shalomreserve.local|DriverDemo!2026">Driver 1 (Devon)</button>
            <button type="button" class="btn btn-outline btn-sm" data-fill-login="driver2@shalomreserve.local|DriverDemo!2026">Driver 2 (Andre)</button>
            <button type="button" class="btn btn-outline btn-sm" data-fill-login="elena.vance@example.com|RiderDemo!2026">Rider Portal (Elena)</button>
          </div>
        </div>
        `}
        <div class="row-between" style="font-size:13px">
          <a href="/" data-nav="/">&larr; Shalom Reserve (Black Car)</a>
          <a href="/artist" data-nav="/artist">${esc(s.artist_name)} (Music) &rarr;</a>
        </div>
      </div>
    </div>
  `;
}

export function bindCrmLoginEvents(onSuccess) {
  document.querySelectorAll("[data-fill-login]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const [em, pw] = btn.getAttribute("data-fill-login").split("|");
      document.getElementById("login-email").value = em;
      document.getElementById("login-password").value = pw;
    });
  });

  document.getElementById("crm-login-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("login-error");
    errEl.innerHTML = "";
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        body: {
          email: document.getElementById("login-email").value,
          password: document.getElementById("login-password").value,
        },
      });
      state.user = res.user;
      state.csrfToken = res.csrf_token;
      toast(`Welcome, ${res.user.full_name}`, "success");
      await onSuccess();
    } catch (err) {
      errEl.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  });
}

// ==================== CRM SHELL ====================
export async function renderCrmApp() {
  if (!state.user) return renderCrmLoginPage();

  const role = state.user.role;
  const isSuperAdmin = role === "super_admin" || role === "owner";
  const isAdmin = role === "admin";
  const isStaffAdmin = isSuperAdmin || isAdmin;
  const s = state.bootstrap.settings;

  const superAdminNav = [
    ["super_admin", "Super Admin Control"],
    ["dashboard", "Operations Dashboard"],
    ["rides", "Rides Pipeline"],
    ["music", "Music Pipeline"],
    ["calendar", "Unified Calendar"],
    ["contacts", "Contacts"],
    ["portfolio", "Portfolio Editor"],
    ["templates", "Quote Templates"],
    ["reports", "Reports & CSV"],
    ["settings", "Settings & Domains"],
  ];
  const adminNav = [
    ["dashboard", "Admin Dashboard"],
    ["rides", "Rides Pipeline"],
    ["music", "Music Pipeline"],
    ["calendar", "Unified Calendar"],
    ["contacts", "Contacts"],
    ["portfolio", "Portfolio Editor"],
    ["templates", "Quote Templates"],
    ["reports", "Reports & CSV"],
  ];
  const driverNav = [
    ["driver_rides", "My Assigned Rides"],
    ["calendar", "My Schedule"],
  ];

  const navItems = isSuperAdmin ? superAdminNav : isAdmin ? adminNav : driverNav;
  if (!navItems.some(([id]) => id === state.crmTab)) {
    state.crmTab = navItems[0][0];
  }

  let tabHtml = "";
  if (state.crmTab === "super_admin" && isSuperAdmin) {
    tabHtml = await renderSuperAdminTab();
  } else if (!isStaffAdmin && state.crmTab === "driver_rides") {
    tabHtml = await renderDriverRidesTab();
  } else if (state.crmTab === "dashboard") {
    tabHtml = await renderDashboardTab();
  } else if (state.crmTab === "rides") {
    tabHtml = await renderPipelineTab("ride");
  } else if (state.crmTab === "music") {
    tabHtml = await renderPipelineTab("music");
  } else if (state.crmTab === "calendar") {
    tabHtml = await renderCalendarTab();
  } else if (state.crmTab === "contacts") {
    tabHtml = await renderContactsTab();
  } else if (state.crmTab === "portfolio") {
    tabHtml = await renderPortfolioTab();
  } else if (state.crmTab === "templates") {
    tabHtml = await renderTemplatesTab();
  } else if (state.crmTab === "reports") {
    tabHtml = await renderReportsTab();
  } else if (state.crmTab === "settings" && isSuperAdmin) {
    tabHtml = await renderSettingsTab();
  }

  const portalBadge = isSuperAdmin ? "Super Admin" : isAdmin ? "Admin Dashboard" : "Driver Portal";
  const demoBanner = state.demoMode
    ? `<div class="demo-sandbox-banner">
         <div><strong>DEMO SANDBOX MODE:</strong> Isolated sample data (<code>demo_sandbox.db</code>) — real production bookings are completely separate.</div>
         <div class="row">
           <button type="button" class="btn btn-outline-gold btn-sm" id="crm-demo-reset-btn">Reset Demo Data</button>
           <button type="button" class="btn btn-primary btn-sm" id="crm-demo-exit-btn">Switch Role / Exit Demo</button>
         </div>
       </div>`
    : "";

  return `
    ${demoBanner}
    <div class="crm-layout">
      <aside class="crm-sidebar" aria-label="CRM Navigation">
        <a href="/" data-nav="/" class="brand-lockup" style="padding:4px 6px">
          <img src="${esc(s.logo_dark_url)}" alt="${esc(s.company_name)}" style="height:40px" />
          <div class="brand-lockup-text">
            <span class="brand-lockup-title" style="font-size:17px">${esc(s.company_name)}</span>
            <span class="brand-lockup-sub">${state.demoMode ? `DEMO • ${portalBadge}` : portalBadge}</span>
          </div>
        </a>
        <nav class="crm-nav">
          ${navItems.map(([id, label]) => `
            <button type="button" class="crm-nav-btn ${state.crmTab === id ? "active" : ""}" data-crm-tab="${id}">${label}</button>
          `).join("")}
        </nav>
        <div style="margin-top:auto;padding-top:14px;border-top:1px solid rgba(255,255,255,0.1);font-size:12px">
          <div style="color:#fff;font-weight:600">${esc(state.user.full_name)}</div>
          <div style="color:var(--gold);text-transform:uppercase;letter-spacing:0.08em">${esc(statusLabel(role))}</div>
          <div class="row" style="margin-top:10px">
            <a href="/" data-nav="/" class="btn btn-outline-gold btn-sm">Public Site</a>
            <button type="button" class="btn btn-ghost btn-sm" id="crm-logout-btn" style="color:#ddd">Sign Out</button>
          </div>
        </div>
      </aside>
      <div class="crm-main">
        <header class="crm-topbar">
          <div class="row">
            <h1 style="margin:0;font-family:var(--font-serif);font-size:24px">${esc(navItems.find(([id]) => id === state.crmTab)?.[1] || "CRM")}</h1>
            <span class="sync-pill" title="Synchronized across mobile and web"><span class="sync-dot"></span>Live Sync</span>
          </div>
          <div class="row">
            <span style="font-size:12px;color:var(--ink-muted)">TZ: ${esc(s.timezone)}</span>
            <button type="button" class="btn btn-outline btn-sm" id="crm-sync-now-btn">Sync Now</button>
            ${isStaffAdmin ? `<a href="/book-ride" data-nav="/book-ride" class="btn btn-outline btn-sm">+ Ride</a><a href="/book-music" data-nav="/book-music" class="btn btn-outline btn-sm">+ Music</a>` : ""}
          </div>
        </header>
        <main id="main-content" class="crm-content">${tabHtml}</main>
      </div>
    </div>
  `;
}

// ==================== SUPER ADMIN CONTROL TAB ====================
async function renderSuperAdminTab() {
  const ov = await api("/api/crm/super-admin/overview");
  const rc = ov.role_counts || {};
  const dCar = ov.domains.shalom_reserve;
  const dMus = ov.domains.daniel_clermond;

  return `
    <div class="stack-lg">
      <div class="card-champagne row-between">
        <div>
          <strong style="font-size:16px">Super Admin Master Control</strong>
          <div style="font-size:13px;color:var(--ink-secondary)">Full executive control over both connected brands (<strong>${esc(dCar.domain)}</strong> &amp; <strong>${esc(dMus.domain)}</strong>), staff &amp; portal accounts, and global security logs.</div>
        </div>
        <div class="row">
          <a href="/" data-nav="/" class="btn btn-dark btn-sm">Preview ${esc(dCar.domain)}</a>
          <a href="/?site=music" data-nav="/?site=music" class="btn btn-primary btn-sm">Preview ${esc(dMus.domain)}</a>
        </div>
      </div>

      <div class="grid-4">
        <div class="kpi-card"><div class="kpi-label">Super Admins / Admins</div><div class="kpi-value">${(rc.super_admin || 0) + (rc.owner || 0)} / ${rc.admin || 0}</div></div>
        <div class="kpi-card"><div class="kpi-label">Drivers / Riders</div><div class="kpi-value">${rc.driver || 0} / ${rc.rider || 0}</div></div>
        <div class="kpi-card"><div class="kpi-label">Active Sessions</div><div class="kpi-value">${ov.active_sessions}</div></div>
        <div class="kpi-card"><div class="kpi-label">Combined Collected</div><div class="kpi-value" style="color:var(--status-ok-ink)">${money(dCar.revenue_cents + dMus.revenue_cents)}</div></div>
      </div>

      <div class="grid-2">
        <article class="card stack-sm">
          <div class="row-between">
            <span class="badge badge-neutral">Black Car Domain</span>
            <strong>${esc(dCar.domain)}</strong>
          </div>
          <h3 style="margin:4px 0 0;font-family:var(--font-serif);font-size:24px">${esc(dCar.brand)}</h3>
          <div style="font-size:14px;color:var(--ink-secondary)">Rides: <strong>${dCar.bookings}</strong> &bull; Collected: <strong>${money(dCar.revenue_cents)}</strong></div>
          <div class="row" style="margin-top:6px">
            <button type="button" class="btn btn-outline btn-sm" data-crm-tab="rides">Open Rides Pipeline</button>
            <button type="button" class="btn btn-outline btn-sm" data-crm-tab="settings">Domain &amp; Hostinger Setup</button>
          </div>
        </article>

        <article class="card stack-sm">
          <div class="row-between">
            <span class="badge badge-music">Musician Domain</span>
            <strong>${esc(dMus.domain)}</strong>
          </div>
          <h3 style="margin:4px 0 0;font-family:var(--font-serif);font-size:24px">${esc(dMus.brand)}</h3>
          <div style="font-size:14px;color:var(--ink-secondary)">Gigs: <strong>${dMus.bookings}</strong> &bull; Public Clips: <strong>${dMus.public_clips}</strong> &bull; Collected: <strong>${money(dMus.revenue_cents)}</strong></div>
          <div class="row" style="margin-top:6px">
            <button type="button" class="btn btn-outline btn-sm" data-crm-tab="music">Open Music Pipeline</button>
            <button type="button" class="btn btn-outline btn-sm" data-crm-tab="portfolio">Edit Portfolio</button>
          </div>
        </article>
      </div>

      <section class="card stack-md">
        <div class="row-between">
          <div>
            <h2 style="margin:0;font-size:18px">User &amp; Role Management (All 4 Portals)</h2>
            <p style="margin:2px 0 0;font-size:13px;color:var(--ink-secondary)">Create, promote, or deactivate Super Admin, Admin, Driver, and Rider accounts. Only Super Admins can modify roles or deactivate sessions.</p>
          </div>
        </div>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Phone</th><th>Quick Control</th></tr></thead>
            <tbody>
              ${(ov.users || []).map((u) => `
                <tr>
                  <td><strong>${esc(u.full_name)}</strong></td>
                  <td style="font-size:13px">${esc(u.email)}</td>
                  <td>
                    <select class="select" data-sa-role="${u.id}" style="min-height:34px;font-size:13px;width:auto" ${u.id === state.user.id ? "disabled" : ""}>
                      ${["super_admin", "admin", "driver", "rider"].map((r) => `<option value="${r}" ${u.role === r ? "selected" : ""}>${esc(statusLabel(r))}</option>`).join("")}
                    </select>
                  </td>
                  <td>${badge(u.is_active ? "Active" : "Disabled", u.is_active ? "badge-ok" : "badge-danger")}</td>
                  <td style="font-size:13px">${esc(u.phone || "—")}</td>
                  <td>
                    ${u.id !== state.user.id
                      ? `<button type="button" class="btn btn-outline btn-sm" data-sa-toggle-active="${u.id}|${u.is_active ? "0" : "1"}">${u.is_active ? "Deactivate" : "Reactivate"}</button>`
                      : `<span style="font-size:12px;color:var(--ink-muted)">Current Session</span>`}
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>

        <form id="sa-add-user-form" class="form-grid" style="padding-top:8px;border-top:1px solid var(--border-light)">
          <div class="field"><label>Full Name *</label><input class="input" name="full_name" required placeholder="New Staff or Rider Name" /></div>
          <div class="field"><label>Email *</label><input class="input" type="email" name="email" required placeholder="user@shalomreserve.com" /></div>
          <div class="field"><label>Phone</label><input class="input" name="phone" placeholder="(516) 555-0199" /></div>
          <div class="field"><label>Password (8+ chars) *</label><input class="input" type="password" name="password" required minlength="8" /></div>
          <div class="field">
            <label>Portal Role *</label>
            <select class="select" name="role">
              <option value="admin">Admin (Operations Manager)</option>
              <option value="driver">Driver (Assigned Rides Only)</option>
              <option value="rider">Rider (Passenger Portal)</option>
              <option value="super_admin">Super Admin (Full Platform Control)</option>
            </select>
          </div>
          <div class="field" style="justify-content:flex-end"><button type="submit" class="btn btn-primary">Create Account</button></div>
        </form>
      </section>

      <section class="card stack-sm">
        <h2 style="margin:0;font-size:18px">Global Security &amp; Audit Log (Latest 40 Events)</h2>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>Time (UTC)</th><th>Actor</th><th>Action</th><th>Entity</th><th>Details</th></tr></thead>
            <tbody>
              ${(ov.recent_audit_logs || []).map((a) => `
                <tr>
                  <td style="font-size:12px;white-space:nowrap">${esc(a.created_at.replace("T", " ").replace("Z", ""))}</td>
                  <td style="font-size:13px"><strong>${esc(a.actor_label)}</strong></td>
                  <td><code>${esc(a.action)}</code></td>
                  <td style="font-size:12px">${esc(a.entity_type)} #${esc(a.entity_id)}</td>
                  <td style="font-size:12px;color:var(--ink-secondary);max-width:340px;word-break:break-word">${esc(JSON.stringify(a.changes))}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  `;
}

// ==================== DRIVER PORTAL TAB ====================
async function renderDriverRidesTab() {
  const data = await api("/api/crm/dashboard");
  const rides = data.assigned_rides || [];
  const consent = Boolean(data.driver_tracking_consent);

  if (!rides.length) {
    return `<div class="card"><p style="margin:0">You currently have no rides assigned. Only rides assigned to you appear here.</p></div>`;
  }

  return `
    <div class="stack-md">
      <div class="alert alert-info">
        <strong>Driver Access Scope:</strong> You only see your assigned black car rides and the passenger logistics needed for pickup &amp; drop-off. Private owner notes, financials, and artist bookings are restricted.
      </div>
      ${rides.map((r) => `
        <article class="card stack-md">
          <div class="row-between">
            <div>
              <h2 style="margin:0;font-family:var(--font-serif);font-size:24px">${esc(r.reference_code)} &mdash; ${esc(r.customer_name)}</h2>
              <div style="font-size:14px">Passenger Phone: <a href="tel:${esc(r.customer_phone)}"><strong>${esc(r.customer_phone)}</strong></a></div>
            </div>
            ${badge(r.status)}
          </div>
          <div class="grid-2" style="font-size:14px">
            <div><strong>When:</strong> ${esc(r.primary_start_local)}</div>
            <div><strong>Service:</strong> ${esc(statusLabel(r.ride_service_type))} (${esc(statusLabel(r.trip_type))})</div>
            <div><strong>Pickup:</strong> ${esc(r.pickup_address)}</div>
            <div><strong>Drop-off:</strong> ${esc(r.dropoff_address)}</div>
            ${r.flight_number ? `<div><strong>Flight:</strong> ${esc(r.flight_number)} ${esc(r.airport_terminal)}</div>` : ""}
            <div><strong>Passengers / Bags:</strong> ${esc(r.passengers)} pax / ${esc(r.luggage)} luggage</div>
            ${(r.stops || []).length ? `<div style="grid-column:1/-1"><strong>Stops:</strong> ${esc(r.stops.join(" → "))}</div>` : ""}
            ${r.special_instructions ? `<div style="grid-column:1/-1"><strong>Special Instructions:</strong> ${esc(r.special_instructions)}</div>` : ""}
          </div>
          <div class="row">
            <a href="${esc(r.navigation.google_maps_url)}" target="_blank" rel="noopener" class="btn btn-primary btn-sm">Navigate (Google Maps)</a>
            <a href="${esc(r.navigation.apple_maps_url)}" target="_blank" rel="noopener" class="btn btn-outline btn-sm">Apple Maps</a>
            <a href="/api/crm/bookings/${r.id}/ics" class="btn btn-outline btn-sm">.ics</a>
            ${r.status === "driver_assigned" ? `<button type="button" class="btn btn-dark btn-sm" data-drv-status="${r.id}|in_progress">Start Ride (In Progress)</button>` : ""}
            ${r.status === "in_progress" ? `<button type="button" class="btn btn-dark btn-sm" data-drv-status="${r.id}|completed">Mark Completed</button>` : ""}
          </div>
          ${r.status === "in_progress" ? `
            <div class="card-champagne row-between" style="font-size:13px">
              <label class="row" style="cursor:pointer">
                <input type="checkbox" data-drv-track="${r.id}" ${r.driver_live_tracking_enabled && consent ? "checked" : ""} />
                <span>Share live location with passenger (active ride only, requires your consent)</span>
              </label>
              <span style="font-size:12px;color:var(--ink-secondary)">${r.driver_live_tracking_enabled ? "Sharing Active" : "Off"}</span>
            </div>
          ` : `<div style="font-size:12px;color:var(--ink-muted)">Live tracking is only available while a ride is In Progress with driver consent.</div>`}
        </article>
      `).join("")}
    </div>
  `;
}

// ==================== OWNER DASHBOARD TAB ====================
async function renderDashboardTab() {
  const d = await api("/api/crm/dashboard");
  const k = d.kpis;
  const integ = d.integrations || {};

  const miniRow = (item, sub) => `
    <div class="row-between" style="padding:10px 0;border-bottom:1px solid #eee">
      <div>
        <button type="button" class="btn btn-ghost btn-sm" style="padding:0;min-height:auto;font-weight:700;color:var(--ink-primary)" data-open-booking="${item.id}">${esc(item.reference_code)} &mdash; ${esc(item.customer_name)}</button>
        <div style="font-size:12px;color:var(--ink-secondary)">${esc(sub)}</div>
      </div>
      ${badge(item.status)}
    </div>
  `;

  return `
    <div class="stack-lg">
      <div class="grid-4">
        <div class="kpi-card"><div class="kpi-label">New Inquiries</div><div class="kpi-value">${k.new_inquiries_count}</div></div>
        <div class="kpi-card"><div class="kpi-label">Quotes Waiting</div><div class="kpi-value">${k.quotes_waiting_count}</div></div>
        <div class="kpi-card"><div class="kpi-label">Today's Rides / Upcoming Gigs</div><div class="kpi-value">${k.todays_rides_count} / ${k.upcoming_gigs_count}</div></div>
        <div class="kpi-card"><div class="kpi-label">Outstanding / Collected</div><div class="kpi-value" style="font-size:22px">${money(k.outstanding_balance_cents)} <span style="font-size:14px;color:var(--status-ok-ink)">/ ${money(k.revenue_collected_cents)}</span></div></div>
      </div>

      <div class="grid-2">
        <section class="card stack-sm">
          <h2 style="margin:0;font-size:17px">New Inquiries (${d.new_inquiries.length})</h2>
          ${d.new_inquiries.map((i) => miniRow(i, `${i.booking_type.toUpperCase()} • ${i.primary_start_local} • ${i.venue_name || i.pickup_address}`)).join("") || `<p style="font-size:14px;color:var(--ink-muted)">All inquiries reviewed.</p>`}
        </section>

        <section class="card stack-sm">
          <h2 style="margin:0;font-size:17px">Quotes Waiting for Response (${d.quotes_waiting.length})</h2>
          ${d.quotes_waiting.map((i) => miniRow(i, `${i.booking_type.toUpperCase()} • Quoted ${money(i.total_cents)} • ${i.primary_start_local}`)).join("") || `<p style="font-size:14px;color:var(--ink-muted)">No pending quotes.</p>`}
        </section>

        <section class="card stack-sm">
          <h2 style="margin:0;font-size:17px">Today's Rides (${d.todays_rides.length})</h2>
          ${d.todays_rides.map((i) => miniRow(i, `${i.primary_start_local} • ${i.pickup_address} → ${i.dropoff_address} • Driver: ${i.assigned_driver_name || "Owner"}`)).join("") || `<p style="font-size:14px;color:var(--ink-muted)">No rides scheduled for today.</p>`}
        </section>

        <section class="card stack-sm">
          <h2 style="margin:0;font-size:17px">Upcoming Music Gigs (${d.upcoming_gigs.length})</h2>
          ${d.upcoming_gigs.map((i) => miniRow(i, `${formatInstrument(i.instrument_requested)} at ${i.venue_name} • ${i.primary_start_local}`)).join("") || `<p style="font-size:14px;color:var(--ink-muted)">No upcoming gigs.</p>`}
        </section>

        <section class="card stack-sm">
          <h2 style="margin:0;font-size:17px">Outstanding Balances (${d.outstanding_balances.length})</h2>
          ${d.outstanding_balances.map((i) => miniRow(i, `Total ${money(i.total_cents)} • Paid ${money(i.amount_paid_cents)} • Due ${money(i.balance_due_cents)}`)).join("") || `<p style="font-size:14px;color:var(--ink-muted)">No unpaid balances.</p>`}
        </section>

        <section class="card stack-sm">
          <div class="row-between">
            <h2 style="margin:0;font-size:17px">Follow-Up Tasks (${d.follow_up_tasks.length})</h2>
          </div>
          <form id="quick-task-form" class="row">
            <input class="input" id="quick-task-title" placeholder="Add follow-up task..." style="flex:1;min-height:38px" required />
            <button type="submit" class="btn btn-dark btn-sm">Add</button>
          </form>
          ${d.follow_up_tasks.map((t) => `
            <div class="row-between" style="padding:8px 0;border-bottom:1px solid #eee;font-size:13px">
              <div>
                <strong>${esc(t.title)}</strong>
                ${t.reference_code ? `<span class="badge badge-neutral" style="margin-left:6px">${esc(t.reference_code)}</span>` : ""}
              </div>
              <button type="button" class="btn btn-outline btn-sm" data-done-task="${t.id}">Done</button>
            </div>
          `).join("") || `<p style="font-size:14px;color:var(--ink-muted)">No open follow-up tasks.</p>`}
        </section>
      </div>

      <section class="card stack-sm">
        <div class="row-between">
          <h2 style="margin:0;font-size:16px">Optional Integrations Status</h2>
          ${["super_admin", "owner"].includes(state.user.role) ? `<button type="button" class="btn btn-outline btn-sm" data-crm-tab="settings">Configure in Settings</button>` : `<span class="badge badge-neutral">Managed by Super Admin</span>`}
        </div>
        <div class="grid-3">
          ${Object.values(integ).map((ig) => `
            <div style="padding:12px;background:var(--bg-ivory);border-radius:8px;font-size:13px">
              <div class="row-between">
                <strong>${esc(ig.label)}</strong>
                ${badge(ig.connected ? "connected" : "provider_disconnected", ig.connected ? "badge-ok" : "badge-warn")}
              </div>
              <div style="color:var(--ink-secondary);margin-top:4px">${esc(ig.fallback)}</div>
            </div>
          `).join("")}
        </div>
      </section>
    </div>
  `;
}

// ==================== RIDES / MUSIC PIPELINE TAB ====================
async function renderPipelineTab(btype) {
  const f = state.crmBookingsFilter;
  const qs = new URLSearchParams({ type: btype });
  if (f.status) qs.set("status", f.status);
  if (f.search) qs.set("search", f.search);
  const data = await api(`/api/crm/bookings?${qs.toString()}`);
  const rows = data.bookings || [];
  const statuses = btype === "ride"
    ? ["", "new_request", "quoted", "confirmed", "driver_assigned", "in_progress", "completed", "cancelled", "declined"]
    : ["", "new_inquiry", "quoted", "agreement_sent", "confirmed", "completed", "cancelled", "declined"];

  return `
    <div class="stack-md">
      <div class="card stack-md">
        <div class="row-between">
          <div class="pill-group">
            ${statuses.map((st) => `
              <button type="button" class="pill-option ${(f.status || "") === st ? "active" : ""}" data-pipe-status="${st}">${st ? esc(statusLabel(st)) : "All"}</button>
            `).join("")}
          </div>
          <div class="row">
            <input class="input" id="pipe-search" value="${esc(f.search || "")}" placeholder="Search ref, client, venue, address..." style="width:240px;min-height:40px" />
            <button type="button" class="btn btn-dark btn-sm" id="pipe-search-btn">Filter</button>
          </div>
        </div>
      </div>

      <div class="card table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>Ref &amp; Client</th>
              <th>Schedule</th>
              <th>${btype === "ride" ? "Route &amp; Driver" : "Instrument &amp; Venue"}</th>
              <th>Booking Status</th>
              <th>Payment Status</th>
              <th style="text-align:right">Total / Due</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map((b) => `
              <tr>
                <td>
                  <strong>${esc(b.reference_code)}</strong>
                  ${b.conflicts?.length ? `<span class="badge badge-danger" style="margin-left:4px">Conflict</span>` : ""}
                  <div style="font-size:13px;color:var(--ink-secondary)">${esc(b.customer_name)}</div>
                </td>
                <td style="font-size:13px">
                  ${esc(b.primary_start_local)}
                  ${b.legs?.length > 1 ? `<div style="color:var(--gold-deep);font-weight:600">Round-Trip (${b.legs.length} timed legs)</div>` : ""}
                </td>
                <td style="font-size:13px">
                  ${btype === "ride"
                    ? `${esc(b.pickup_address)} &rarr; ${esc(b.dropoff_address)}<div style="color:var(--ink-muted)">Driver: ${esc(b.assigned_driver_name || "Owner-Operator")}</div>`
                    : `<strong>${esc(formatInstrument(b.instrument_requested))}</strong><div style="color:var(--ink-muted)">${esc(b.venue_name)} (${esc(statusLabel(b.music_event_type))})</div>`}
                </td>
                <td>${badge(b.status)}</td>
                <td>${badge(b.payment_status)}</td>
                <td style="text-align:right;font-size:13px">
                  <strong>${money(b.total_cents)}</strong>
                  <div style="color:var(--ink-muted)">Due: ${money(b.balance_due_cents)}</div>
                </td>
                <td><button type="button" class="btn btn-outline btn-sm" data-open-booking="${b.id}">Open</button></td>
              </tr>
            `).join("") || `<tr><td colspan="7" style="text-align:center;color:var(--ink-muted);padding:24px">No bookings match this filter.</td></tr>`}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

// ==================== UNIFIED CALENDAR TAB ====================
async function renderCalendarTab() {
  const isOwner = ["super_admin", "admin", "owner"].includes(state.user.role);
  const filterType = state.crmCalendarFilter.type || "all";
  const data = await api(`/api/crm/calendar?type=${encodeURIComponent(filterType)}`);
  const events = data.events || [];

  return `
    <div class="stack-md">
      <div class="card row-between">
        <div>
          <strong>Unified Schedule (${esc(data.timezone)})</strong>
          <div style="font-size:13px;color:var(--ink-secondary)">Displays ride legs (round trips as 2 separate legs), music travel/setup/soundcheck/load-out buffers, and staff assignment.</div>
        </div>
        ${isOwner ? `
          <div class="pill-group">
            ${[["all", "All Commitments"], ["ride", "Rides Only"], ["music", "Music Only"]].map(([v, lbl]) => `
              <button type="button" class="pill-option ${filterType === v ? "active" : ""}" data-cal-filter="${v}">${lbl}</button>
            `).join("")}
          </div>
        ` : ""}
      </div>

      <div class="stack-md">
        ${events.map((ev) => {
          const isMusic = ev.booking_type === "music";
          return `
            <article class="cal-event ${isMusic ? "type-music" : "type-ride"}">
              <div class="row-between">
                <div class="row">
                  <span class="badge ${isMusic ? "badge-music" : "badge-neutral"}">${isMusic ? "Music Gig" : `Ride (${ev.leg_type})`}</span>
                  <strong>${esc(ev.reference_code)} &mdash; ${esc(ev.customer_name)}</strong>
                  ${badge(ev.status)}
                </div>
                <div class="row">
                  <span style="font-size:12px;color:var(--ink-muted)">Assigned: <strong>${esc(ev.assigned_user_name)}</strong></span>
                  ${ev.google_calendar_link ? `<a href="${esc(ev.google_calendar_link)}" target="_blank" rel="noopener" class="btn btn-outline btn-sm">+ Google Cal</a>` : ""}
                  <a href="/api/crm/bookings/${ev.booking_id}/ics" class="btn btn-outline btn-sm">.ics</a>
                  ${isOwner ? `<button type="button" class="btn btn-dark btn-sm" data-open-booking="${ev.booking_id}">Manage</button>` : ""}
                </div>
              </div>
              <div style="margin-top:8px;font-size:14px">
                <strong>Event Window:</strong> ${esc(ev.start_local)} &rarr; ${esc(ev.end_local)}
              </div>
              <div style="font-size:13px;color:var(--ink-secondary);margin-top:2px">
                ${isMusic
                  ? `${esc(formatInstrument(ev.instrument_requested))} at ${esc(ev.venue_name)} (${esc(ev.dropoff_address)})`
                  : `${esc(ev.pickup_address)} &rarr; ${esc(ev.dropoff_address)}`}
              </div>
              <div class="buffer-bar">
                <span class="buffer-chip">Blocked Window: ${esc(ev.blocked_start_local)} &rarr; ${esc(ev.blocked_end_local)}</span>
                ${isMusic ? `
                  <span class="buffer-chip">Travel -${ev.travel_before_min}m</span>
                  <span class="buffer-chip">Setup ${ev.setup_min}m</span>
                  <span class="buffer-chip">Soundcheck ${ev.soundcheck_min}m</span>
                  <span class="buffer-chip">Load-out ${ev.loadout_min}m</span>
                  <span class="buffer-chip">Travel +${ev.travel_after_min}m</span>
                ` : `
                  <span class="buffer-chip">Buffer -${ev.buffer_before_min}m / +${ev.buffer_after_min}m</span>
                `}
                ${ev.gcal_sync_status ? `<span class="buffer-chip">GCal: ${esc(statusLabel(ev.gcal_sync_status))}</span>` : ""}
              </div>
            </article>
          `;
        }).join("") || `<div class="card"><p style="margin:0;color:var(--ink-muted)">No scheduled commitments in this view.</p></div>`}
      </div>
    </div>
  `;
}

// ==================== CONTACTS TAB ====================
async function renderContactsTab() {
  const search = state.crmContactSearch || "";
  const data = await api(`/api/crm/contacts?search=${encodeURIComponent(search)}`);
  const contacts = data.contacts || [];
  return `
    <div class="stack-md">
      <div class="card row-between">
        <div class="row">
          <input class="input" id="contact-search-input" value="${esc(search)}" placeholder="Search name, email, phone, company/venue..." style="width:280px;min-height:40px" />
          <button type="button" class="btn btn-dark btn-sm" id="contact-search-btn">Search</button>
        </div>
        <button type="button" class="btn btn-primary btn-sm" id="new-contact-toggle-btn">+ Add Contact</button>
      </div>

      <form id="new-contact-form" class="card form-grid" style="display:none">
        <div class="field"><label>Full Name *</label><input class="input" name="full_name" required /></div>
        <div class="field"><label>Company / Venue</label><input class="input" name="company_or_venue" /></div>
        <div class="field"><label>Email</label><input class="input" type="email" name="email" /></div>
        <div class="field"><label>Phone</label><input class="input" name="phone" /></div>
        <div class="field full"><label>Private Notes (Owner Only)</label><textarea class="textarea" name="private_notes"></textarea></div>
        <div class="field full"><button type="submit" class="btn btn-dark">Save Contact</button></div>
      </form>

      <div class="card table-wrap">
        <table class="table">
          <thead>
            <tr><th>Contact</th><th>Company / Venue</th><th>Email &amp; Phone</th><th>Ride / Music History</th><th>Lifetime Paid</th><th>Action</th></tr>
          </thead>
          <tbody>
            ${contacts.map((c) => `
              <tr>
                <td>
                  <strong>${esc(c.full_name)}</strong>
                  ${c.potential_duplicate_ids?.length ? `<span class="badge badge-warn" style="margin-left:6px">Duplicate Match</span>` : ""}
                </td>
                <td>${esc(c.company_or_venue || "—")}</td>
                <td style="font-size:13px">${esc(c.email)}<br><span style="color:var(--ink-muted)">${esc(c.phone)}</span></td>
                <td><span class="badge badge-neutral">${c.ride_count} Rides</span> <span class="badge badge-music">${c.music_count} Music</span></td>
                <td><strong>${money(c.total_paid_cents)}</strong></td>
                <td><button type="button" class="btn btn-outline btn-sm" data-open-contact="${c.id}">View History</button></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
      <div id="contact-detail-panel"></div>
    </div>
  `;
}

// ==================== PORTFOLIO EDITOR TAB ====================
async function renderPortfolioTab() {
  const data = await api("/api/crm/portfolio");
  const items = data.items || [];
  return `
    <div class="stack-lg">
      <div class="card stack-md">
        <div class="row-between">
          <div>
            <h2 style="margin:0;font-size:18px">Add Portfolio Clip / Press Photo</h2>
            <p style="margin:2px 0 0;font-size:13px;color:var(--ink-secondary)">Upload local audio/video/photos or link a YouTube/Vimeo embed. Control which items appear publicly on <code>/artist</code>.</p>
          </div>
          <a href="/artist" data-nav="/artist" class="btn btn-outline btn-sm">Preview Public Portfolio &rarr;</a>
        </div>
        <form id="portfolio-add-form" class="form-grid">
          <div class="field">
            <label for="pf-inst">Instrument / Category</label>
            <select class="select" id="pf-inst" name="instrument">
              <option value="keyboards">Keyboards</option>
              <option value="bass_guitar">Bass Guitar</option>
              <option value="lead_guitar">Lead Guitar</option>
              <option value="drums">Drums</option>
              <option value="press">Press Photo</option>
            </select>
          </div>
          <div class="field">
            <label for="pf-mtype">Media Type</label>
            <select class="select" id="pf-mtype" name="media_type">
              <option value="audio">Audio Sample</option>
              <option value="video">Performance Video</option>
              <option value="photo">Press / Stage Photo</option>
            </select>
          </div>
          <div class="field"><label for="pf-title">Title *</label><input class="input" id="pf-title" name="title" required placeholder="e.g., Live 5-String Bass Solo at Jazz Gala" /></div>
          <div class="field"><label for="pf-sub">Subtitle</label><input class="input" id="pf-sub" name="subtitle" placeholder="e.g., Bass Guitar • Live Clip" /></div>
          <div class="field"><label for="pf-url">Media URL (or Upload Below) *</label><input class="input" id="pf-url" name="media_url" required placeholder="/uploads/... or YouTube embed URL" /></div>
          <div class="field"><label for="pf-file">Upload File (Image/Audio/Video)</label><input class="input" type="file" id="pf-file" accept="image/*,audio/*,video/*" /></div>
          <div class="field"><label for="pf-venue">Venue / Context</label><input class="input" id="pf-venue" name="venue_or_context" placeholder="e.g., The Mercer Ballroom" /></div>
          <div class="field"><label for="pf-dur">Duration Label</label><input class="input" id="pf-dur" name="duration_label" placeholder="e.g., 1:45" /></div>
          <div class="field full"><label for="pf-desc">Description</label><textarea class="textarea" id="pf-desc" name="description"></textarea></div>
          <div class="field full row-between">
            <label class="row"><input type="checkbox" name="is_public" checked /> Visible on Public Artist Portfolio</label>
            <button type="submit" class="btn btn-primary">Add to Portfolio</button>
          </div>
        </form>
      </div>

      <div class="grid-3">
        ${items.map((it) => `
          <article class="media-card">
            <div class="media-body">
              <div class="row-between">
                <span class="badge badge-music">${esc(formatInstrument(it.instrument))}</span>
                ${badge(it.is_public ? "Public" : "Hidden", it.is_public ? "badge-ok" : "badge-neutral")}
              </div>
              <h3 style="margin:4px 0 0;font-size:16px">${esc(it.title)}</h3>
              <div style="font-size:12px;color:var(--ink-secondary)">${esc(it.media_type.toUpperCase())} &bull; ${esc(it.venue_or_context || "")}</div>
              <p style="margin:4px 0;font-size:13px;color:var(--ink-secondary)">${esc(it.description)}</p>
              <div class="row-between" style="margin-top:auto;padding-top:10px;border-top:1px solid #eee">
                <button type="button" class="btn btn-outline btn-sm" data-pf-toggle="${it.id}|${it.is_public ? "0" : "1"}">${it.is_public ? "Hide from Public" : "Publish Publicly"}</button>
                <button type="button" class="btn btn-ghost btn-sm" style="color:#b91c1c" data-pf-del="${it.id}">Delete</button>
              </div>
            </div>
          </article>
        `).join("")}
      </div>
    </div>
  `;
}

// ==================== QUOTE TEMPLATES TAB ====================
async function renderTemplatesTab() {
  const data = await api("/api/crm/quote-templates");
  const templates = data.templates || [];
  return `
    <div class="stack-lg">
      <div class="card stack-md">
        <h2 style="margin:0;font-size:18px">Create Editable Quote Template</h2>
        <form id="tpl-create-form" class="form-grid">
          <div class="field"><label>Template Name *</label><input class="input" name="name" required placeholder="e.g., Wedding Reception Band Set" /></div>
          <div class="field">
            <label>Business Pipeline</label>
            <select class="select" name="booking_type"><option value="ride">Black Car Ride</option><option value="music">Live Music</option></select>
          </div>
          <div class="field"><label>Default Base Charge ($)</label><input class="input" type="number" step="0.01" name="base_dollars" value="150.00" /></div>
          <div class="field"><label>Default Deposit (%)</label><input class="input" type="number" min="0" max="100" name="default_deposit_pct" value="25" /></div>
          <div class="field full"><label>Description</label><input class="input" name="description" placeholder="Short summary of included items" /></div>
          <div class="field full"><button type="submit" class="btn btn-primary">Save Quote Template</button></div>
        </form>
      </div>

      <div class="grid-2">
        ${templates.map((t) => `
          <div class="card stack-sm">
            <div class="row-between">
              <span class="badge ${t.booking_type === "music" ? "badge-music" : "badge-neutral"}">${esc(t.booking_type)}</span>
              <span style="font-size:12px;color:var(--ink-muted)">Default Deposit: ${t.default_deposit_pct}%</span>
            </div>
            <h3 style="margin:4px 0 0">${esc(t.name)}</h3>
            <p style="margin:0;font-size:13px;color:var(--ink-secondary)">${esc(t.description)}</p>
            <ul style="margin:4px 0 0 18px;font-size:13px">
              ${(t.items || []).map((i) => `<li>${esc(i.description)} (${esc(i.category)}): ${i.quantity} &times; ${money(i.unit_price_cents)}</li>`).join("")}
            </ul>
            <div style="margin-top:8px"><button type="button" class="btn btn-ghost btn-sm" style="color:#b91c1c" data-del-tpl="${t.id}">Archive Template</button></div>
          </div>
        `).join("")}
      </div>
    </div>
  `;
}

// ==================== REPORTS & CSV TAB ====================
async function renderReportsTab() {
  const scope = state.crmReportScope || "all";
  const r = await api(`/api/crm/reports?scope=${encodeURIComponent(scope)}`);
  const active = scope === "ride" ? r.ride : scope === "music" ? r.music : r.combined;

  return `
    <div class="stack-lg">
      <div class="card row-between">
        <div class="pill-group">
          ${[["all", "Combined Businesses"], ["ride", "Black Car Rides Only"], ["music", "Live Music Only"]].map(([v, lbl]) => `
            <button type="button" class="pill-option ${scope === v ? "active" : ""}" data-rep-scope="${v}">${lbl}</button>
          `).join("")}
        </div>
        <div class="row">
          <a href="/api/crm/reports/csv?kind=bookings&scope=${scope}" class="btn btn-outline btn-sm">Export Bookings CSV</a>
          <a href="/api/crm/reports/csv?kind=revenue&scope=${scope}" class="btn btn-outline btn-sm">Export Revenue CSV</a>
          <a href="/api/crm/reports/csv?kind=outstanding&scope=${scope}" class="btn btn-outline btn-sm">Export Outstanding CSV</a>
          <a href="/api/crm/reports/csv?kind=lead_sources&scope=${scope}" class="btn btn-outline btn-sm">Export Lead Sources CSV</a>
        </div>
      </div>

      <div class="grid-4">
        <div class="kpi-card"><div class="kpi-label">Total Bookings</div><div class="kpi-value">${active.summary.total_bookings}</div></div>
        <div class="kpi-card"><div class="kpi-label">Confirmed / Completed</div><div class="kpi-value">${active.summary.confirmed_or_completed}</div></div>
        <div class="kpi-card"><div class="kpi-label">Revenue Collected</div><div class="kpi-value" style="color:var(--status-ok-ink)">${money(active.summary.revenue_collected_cents)}</div></div>
        <div class="kpi-card"><div class="kpi-label">Outstanding Invoices</div><div class="kpi-value" style="color:var(--gold-deep)">${money(active.summary.outstanding_cents)}</div></div>
      </div>

      <div class="grid-2">
        <div class="card stack-sm">
          <h3 style="margin:0;font-size:16px">Side-by-Side Business Split</h3>
          <table class="table">
            <thead><tr><th>Business</th><th>Bookings</th><th>Revenue Collected</th><th>Outstanding</th></tr></thead>
            <tbody>
              <tr><td><strong>Black Car Rides</strong></td><td>${r.ride.summary.total_bookings}</td><td>${money(r.ride.summary.revenue_collected_cents)}</td><td>${money(r.ride.summary.outstanding_cents)}</td></tr>
              <tr><td><strong>Live Music</strong></td><td>${r.music.summary.total_bookings}</td><td>${money(r.music.summary.revenue_collected_cents)}</td><td>${money(r.music.summary.outstanding_cents)}</td></tr>
              <tr style="background:var(--gold-tint)"><td><strong>Combined Total</strong></td><td><strong>${r.combined.summary.total_bookings}</strong></td><td><strong>${money(r.combined.summary.revenue_collected_cents)}</strong></td><td><strong>${money(r.combined.summary.outstanding_cents)}</strong></td></tr>
            </tbody>
          </table>
        </div>

        <div class="card stack-sm">
          <h3 style="margin:0;font-size:16px">Lead Sources</h3>
          <table class="table">
            <thead><tr><th>Source</th><th>Bookings</th><th>Revenue</th></tr></thead>
            <tbody>
              ${active.by_lead_source.map((ls) => `
                <tr><td style="text-transform:capitalize">${esc(statusLabel(ls.lead_source))}</td><td>${ls.count}</td><td>${money(ls.revenue_cents)}</td></tr>
              `).join("") || `<tr><td colspan="3">No data yet.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card stack-sm">
        <h3 style="margin:0;font-size:16px">Outstanding Invoices</h3>
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>Reference</th><th>Type</th><th>Client</th><th>Status</th><th>Total</th><th>Paid</th><th>Balance Due</th></tr></thead>
            <tbody>
              ${active.outstanding_invoices.map((inv) => `
                <tr>
                  <td><button type="button" class="btn btn-ghost btn-sm" style="padding:0;min-height:auto;font-weight:700" data-open-booking="${inv.id}">${esc(inv.reference_code)}</button></td>
                  <td>${esc(inv.booking_type)}</td>
                  <td>${esc(inv.customer_name)}</td>
                  <td>${badge(inv.payment_status)}</td>
                  <td>${money(inv.total_cents)}</td>
                  <td>${money(inv.amount_paid_cents)}</td>
                  <td><strong style="color:var(--gold-deep)">${money(inv.balance_due_cents)}</strong></td>
                </tr>
              `).join("") || `<tr><td colspan="7" style="text-align:center;color:var(--ink-muted)">No outstanding invoices.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `;
}

// ==================== SETTINGS & INTEGRATIONS TAB ====================
async function renderSettingsTab() {
  const data = await api("/api/crm/settings");
  const s = data.settings;
  const integ = data.integrations || {};
  const staff = data.staff || [];

  return `
    <div class="stack-lg">
      <form id="settings-form" class="card stack-lg">
        <div class="row-between">
          <div>
            <h2 style="margin:0;font-size:20px">Brand Identity, Contact &amp; Scheduling Settings</h2>
            <p style="margin:2px 0 0;font-size:13px;color:var(--ink-secondary)">Update your black car brand, artist profile, logos, contact info, timezone, and default buffers.</p>
          </div>
          <button type="submit" class="btn btn-primary">Save Settings</button>
        </div>

        <div class="form-grid">
          <div class="field"><label>Black Car Company Name</label><input class="input" name="company_name" value="${esc(s.company_name)}" /></div>
          <div class="field"><label>Artist / Musician Name</label><input class="input" name="artist_name" value="${esc(s.artist_name)}" /></div>
          <div class="field"><label>Black Car Domain (Hostinger)</label><input class="input" name="black_car_domain" value="${esc(s.black_car_domain || "shalomreserve.com")}" /></div>
          <div class="field"><label>Musician / Artist Domain (Hostinger)</label><input class="input" name="artist_domain" value="${esc(s.artist_domain || "danielclermond.com")}" /></div>
          <div class="field"><label>Black Car Tagline</label><input class="input" name="tagline_car" value="${esc(s.tagline_car)}" /></div>
          <div class="field"><label>Artist Tagline</label><input class="input" name="tagline_music" value="${esc(s.tagline_music)}" /></div>
          <div class="field">
            <label>Light Logo URL (Invoices / Light Headers)</label>
            <input class="input" id="set-logo-light" name="logo_light_url" value="${esc(s.logo_light_url)}" />
            <input type="file" accept="image/*" data-upload-target="set-logo-light" style="font-size:12px;margin-top:4px" />
          </div>
          <div class="field">
            <label>Dark Logo URL (Hero / Dark Headers)</label>
            <input class="input" id="set-logo-dark" name="logo_dark_url" value="${esc(s.logo_dark_url)}" />
            <input type="file" accept="image/*" data-upload-target="set-logo-dark" style="font-size:12px;margin-top:4px" />
          </div>
          <div class="field"><label>Black Car Phone</label><input class="input" name="phone_car" value="${esc(s.phone_car)}" /></div>
          <div class="field"><label>Black Car Email</label><input class="input" name="email_car" value="${esc(s.email_car)}" /></div>
          <div class="field"><label>Music Booking Phone</label><input class="input" name="phone_music" value="${esc(s.phone_music)}" /></div>
          <div class="field"><label>Music Booking Email</label><input class="input" name="email_music" value="${esc(s.email_music)}" /></div>
          <div class="field full"><label>Service Area</label><input class="input" name="service_area" value="${esc(s.service_area)}" /></div>
          <div class="field"><label>Business Hours</label><input class="input" name="business_hours" value="${esc(s.business_hours)}" /></div>
          <div class="field">
            <label>Business Time Zone</label>
            <select class="select" name="timezone">
              ${["America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles", "America/Toronto", "Europe/London", "UTC"].map((tz) => `<option value="${tz}" ${s.timezone === tz ? "selected" : ""}>${tz}</option>`).join("")}
            </select>
          </div>
          <div class="field"><label>Instagram URL</label><input class="input" name="social_instagram" value="${esc(s.social_links?.instagram || "")}" /></div>
          <div class="field"><label>YouTube URL</label><input class="input" name="social_youtube" value="${esc(s.social_links?.youtube || "")}" /></div>
          <div class="field"><label>Spotify / Audio Link</label><input class="input" name="social_spotify" value="${esc(s.social_links?.spotify || "")}" /></div>
          <div class="field"><label>LinkedIn / Website</label><input class="input" name="social_linkedin" value="${esc(s.social_links?.linkedin || "")}" /></div>
        </div>

        <hr style="border:none;border-top:1px solid var(--border-light)" />
        <div class="form-grid">
          <div class="field"><label>EPK Headline</label><input class="input" name="epk_headline" value="${esc(s.epk_headline)}" /></div>
          <div class="field"><label>EPK Base Location</label><input class="input" name="epk_location" value="${esc(s.epk_location)}" /></div>
          <div class="field full"><label>Artist Bio</label><textarea class="textarea" name="epk_bio">${esc(s.epk_bio)}</textarea></div>
          <div class="field full"><label>Stage / Technical Rider Summary</label><textarea class="textarea" name="epk_stage_rider_summary">${esc(s.epk_stage_rider_summary)}</textarea></div>
        </div>

        <hr style="border:none;border-top:1px solid var(--border-light)" />
        <div class="form-grid">
          <div class="field"><label>Default Ride Buffer (min)</label><input class="input" type="number" name="default_ride_buffer_min" value="${esc(s.default_ride_buffer_min)}" /></div>
          <div class="field"><label>Default Ride Duration (min)</label><input class="input" type="number" name="default_ride_duration_min" value="${esc(s.default_ride_duration_min)}" /></div>
          <div class="field"><label>Music Travel Buffer (min)</label><input class="input" type="number" name="default_music_travel_min" value="${esc(s.default_music_travel_min)}" /></div>
          <div class="field"><label>Music Setup (min)</label><input class="input" type="number" name="default_music_setup_min" value="${esc(s.default_music_setup_min)}" /></div>
          <div class="field"><label>Music Soundcheck (min)</label><input class="input" type="number" name="default_music_soundcheck_min" value="${esc(s.default_music_soundcheck_min)}" /></div>
          <div class="field"><label>Music Load-out (min)</label><input class="input" type="number" name="default_music_loadout_min" value="${esc(s.default_music_loadout_min)}" /></div>
          <div class="field full">
            <label class="row"><input type="checkbox" name="instant_ride_confirmation" ${s.instant_ride_confirmation ? "checked" : ""} /> Enable Instant Ride Confirmation (Default OFF: Owner reviews &amp; quotes first)</label>
          </div>
          <div class="field full">
            <label class="row"><input type="checkbox" name="is_sample_content" ${s.is_sample_content ? "checked" : ""} /> Show "Sample Branding Active" Notice Banner</label>
          </div>
        </div>
      </form>

      <div class="card stack-md">
        <div class="row-between">
          <div>
            <h2 style="margin:0;font-size:18px">Hostinger Dual-Domain Connection (shalomreserve.com &amp; danielclermond.com)</h2>
            <p style="margin:2px 0 0;font-size:13px;color:var(--ink-secondary)">Connect this single CRM server to BOTH <code>shalomreserve.com</code> (Black Car) and <code>danielclermond.com</code> (Multi-Instrumentalist Portfolio &amp; Booking). Incoming <code>Host</code> headers route visitors automatically!</p>
          </div>
          <span class="badge badge-ok">Dual-Domain Ready</span>
        </div>
        <div class="form-grid">
          <div class="field">
            <label for="hostinger-crm-origin">Shalom Reserve Black Car &amp; CRM URL</label>
            <input class="input" id="hostinger-crm-origin" value="https://shalomreserve.com" placeholder="https://shalomreserve.com" />
          </div>
          <div class="field">
            <label for="hostinger-artist-origin">Daniel Clermond Musician URL</label>
            <input class="input" id="hostinger-artist-origin" value="https://danielclermond.com" placeholder="https://danielclermond.com" />
          </div>
        </div>
        <div class="grid-2" id="hostinger-snippets-grid"></div>
      </div>

      <div class="card stack-md">
        <h2 style="margin:0;font-size:18px">Integrations Status (Server-Side Keys Only)</h2>
        <p style="margin:0;font-size:13px;color:var(--ink-secondary)">Provider credentials are never exposed in browser code. Supply keys in <code>.env</code> and restart the server to activate live providers.</p>
        <div class="grid-2">
          ${Object.values(integ).map((ig) => `
            <div style="padding:14px;border:1px solid var(--border-light);border-radius:10px" class="stack-sm">
              <div class="row-between">
                <strong>${esc(ig.label)}</strong>
                ${badge(ig.connected ? "connected" : "provider_disconnected", ig.connected ? "badge-ok" : "badge-warn")}
              </div>
              <div style="font-size:13px;color:var(--ink-secondary)">${esc(ig.fallback)}</div>
              ${ig.missing_env?.length ? `<div style="font-size:12px;color:var(--ink-muted)"><strong>Env vars needed:</strong> <code>${esc(ig.missing_env.join(", "))}</code></div>` : ""}
            </div>
          `).join("")}
        </div>
      </div>

      <div class="card stack-md">
        <h2 style="margin:0;font-size:18px">Staff &amp; Chauffeur Accounts</h2>
        <table class="table">
          <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Phone</th></tr></thead>
          <tbody>
            ${staff.map((u) => `<tr><td><strong>${esc(u.full_name)}</strong></td><td>${esc(u.email)}</td><td>${badge(u.role)}</td><td>${esc(u.phone)}</td></tr>`).join("")}
          </tbody>
        </table>
        <form id="add-staff-form" class="form-grid" style="margin-top:8px">
          <div class="field"><label>Full Name *</label><input class="input" name="full_name" required placeholder="Driver Name" /></div>
          <div class="field"><label>Email *</label><input class="input" type="email" name="email" required placeholder="driver@shalomreserve.local" /></div>
          <div class="field"><label>Phone</label><input class="input" name="phone" placeholder="(555) 010-2499" /></div>
          <div class="field"><label>Temp Password (8+ chars) *</label><input class="input" type="password" name="password" required minlength="8" /></div>
          <div class="field"><label>Role</label><select class="select" name="role"><option value="driver">Driver (Assigned Rides Only)</option><option value="owner">Owner / Admin</option></select></div>
          <div class="field" style="justify-content:flex-end"><button type="submit" class="btn btn-dark">Add Staff Member</button></div>
        </form>
      </div>
    </div>
  `;
}

// ==================== BIND CRM INTERACTIVE EVENTS ====================
export function bindCrmEvents(rerender) {
  document.querySelectorAll("[data-crm-tab]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.crmTab = btn.getAttribute("data-crm-tab");
      state.crmBookingsFilter.status = "";
      await rerender();
    });
  });

  document.getElementById("crm-logout-btn")?.addEventListener("click", async () => {
    const wasDemo = state.demoMode;
    await api("/api/auth/logout", { method: "POST" });
    state.user = null;
    state.csrfToken = null;
    state.demoMode = false;
    toast("Signed out.", "info");
    if (wasDemo) {
      navigate("/demo");
    } else {
      await rerender();
    }
  });
  document.getElementById("crm-sync-now-btn")?.addEventListener("click", async () => {
    await rerender();
    toast("Synchronized with live server.", "success");
  });
  document.getElementById("crm-demo-reset-btn")?.addEventListener("click", async () => {
    await api("/api/demo/reset", { method: "POST", rawPath: true });
    toast("Demo sandbox reset!", "success");
    await rerender();
  });
  document.getElementById("crm-demo-exit-btn")?.addEventListener("click", () => {
    state.demoMode = false;
    navigate("/demo");
  });

  document.querySelectorAll("[data-open-booking]").forEach((btn) => {
    btn.addEventListener("click", () => openBookingDrawer(Number(btn.getAttribute("data-open-booking")), rerender));
  });

  // Dashboard tasks
  document.getElementById("quick-task-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const title = document.getElementById("quick-task-title").value.trim();
    if (!title) return;
    await api("/api/crm/tasks", { method: "POST", body: { title } });
    toast("Follow-up task added.", "success");
    await rerender();
  });
  document.querySelectorAll("[data-done-task]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api(`/api/crm/tasks/${btn.getAttribute("data-done-task")}`, { method: "PATCH", body: { status: "done" } });
      toast("Task marked done.", "success");
      await rerender();
    });
  });

  // Pipeline filters
  document.querySelectorAll("[data-pipe-status]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.crmBookingsFilter.status = btn.getAttribute("data-pipe-status");
      await rerender();
    });
  });
  document.getElementById("pipe-search-btn")?.addEventListener("click", async () => {
    state.crmBookingsFilter.search = document.getElementById("pipe-search").value;
    await rerender();
  });

  // Calendar filters
  document.querySelectorAll("[data-cal-filter]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.crmCalendarFilter.type = btn.getAttribute("data-cal-filter");
      await rerender();
    });
  });

  // Driver status & active-ride live tracking opt-in
  document.querySelectorAll("[data-drv-status]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const [id, st] = btn.getAttribute("data-drv-status").split("|");
      await api(`/api/crm/bookings/${id}/driver-status`, { method: "POST", body: { status: st } });
      toast(`Ride marked ${statusLabel(st)}.`, "success");
      await rerender();
    });
  });
  document.querySelectorAll("[data-drv-track]").forEach((chk) => {
    chk.addEventListener("change", async () => {
      const id = chk.getAttribute("data-drv-track");
      const enabled = chk.checked;
      await api(`/api/crm/bookings/${id}/driver-status`, {
        method: "POST",
        body: {
          status: "in_progress",
          driver_tracking_consent: enabled,
          driver_live_tracking_enabled: enabled,
          lat: enabled ? 40.758 : null,
          lng: enabled ? -73.9855 : null,
        },
      });
      toast(enabled ? "Active-ride live location sharing enabled." : "Live location sharing turned off.", "info");
      await rerender();
    });
  });

  // Contacts
  document.getElementById("contact-search-btn")?.addEventListener("click", async () => {
    state.crmContactSearch = document.getElementById("contact-search-input").value;
    await rerender();
  });
  document.getElementById("new-contact-toggle-btn")?.addEventListener("click", () => {
    const f = document.getElementById("new-contact-form");
    f.style.display = f.style.display === "none" ? "grid" : "none";
  });
  document.getElementById("new-contact-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = Object.fromEntries(new FormData(e.target).entries());
    await api("/api/crm/contacts", { method: "POST", body: payload });
    toast("Contact created.", "success");
    await rerender();
  });
  document.querySelectorAll("[data-open-contact]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const cid = btn.getAttribute("data-open-contact");
      const c = await api(`/api/crm/contacts/${cid}`);
      const panel = document.getElementById("contact-detail-panel");
      panel.innerHTML = `
        <div class="card stack-md">
          <div class="row-between">
            <div>
              <h3 style="margin:0;font-family:var(--font-serif);font-size:24px">${esc(c.full_name)}</h3>
              <div style="font-size:13px;color:var(--ink-secondary)">${esc(c.company_or_venue)} &bull; ${esc(c.email)} &bull; ${esc(c.phone)}</div>
            </div>
            <button type="button" class="btn btn-outline btn-sm" onclick="document.getElementById('contact-detail-panel').innerHTML=''">Close</button>
          </div>
          ${c.potential_duplicates?.length ? `<div class="alert alert-warn"><strong>Potential Duplicate Contacts Detected:</strong> ${c.potential_duplicates.map((d) => `${esc(d.full_name)} (${esc(d.email || d.phone)})`).join(", ")}</div>` : ""}
          <form id="edit-contact-notes-form" class="stack-sm">
            <label style="font-size:13px;font-weight:700">Private Notes (Owner Only)</label>
            <textarea class="textarea" id="contact-private-notes">${esc(c.private_notes || "")}</textarea>
            <div><button type="submit" class="btn btn-dark btn-sm">Save Private Notes</button></div>
          </form>
          <div class="grid-2">
            <div>
              <h4 style="margin:0 0 8px">Ride History (${c.ride_history.length})</h4>
              ${c.ride_history.map((r) => `<div style="padding:8px 0;border-bottom:1px solid #eee;font-size:13px"><strong>${esc(r.reference_code)}</strong> ${badge(r.status)}<br>${esc(r.pickup_address)} &rarr; ${esc(r.dropoff_address)}</div>`).join("") || `<p style="font-size:13px;color:var(--ink-muted)">No ride bookings.</p>`}
            </div>
            <div>
              <h4 style="margin:0 0 8px">Music History (${c.music_history.length})</h4>
              ${c.music_history.map((m) => `<div style="padding:8px 0;border-bottom:1px solid #eee;font-size:13px"><strong>${esc(m.reference_code)}</strong> ${badge(m.status)}<br>${esc(formatInstrument(m.instrument_requested))} at ${esc(m.venue_name)}</div>`).join("") || `<p style="font-size:13px;color:var(--ink-muted)">No music bookings.</p>`}
            </div>
          </div>
        </div>
      `;
      document.getElementById("edit-contact-notes-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        await api(`/api/crm/contacts/${cid}`, { method: "PATCH", body: { private_notes: document.getElementById("contact-private-notes").value } });
        toast("Contact notes saved.", "success");
      });
    });
  });

  // Portfolio upload & CRUD
  document.getElementById("pf-file")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const b64 = await readFileAsBase64(file);
    try {
      const up = await api("/api/crm/upload", { method: "POST", body: { filename: file.name, data_base64: b64 } });
      document.getElementById("pf-url").value = up.url;
      toast(`Uploaded ${file.name}`, "success");
    } catch (err) {
      toast(err.message, "error");
    }
  });
  document.getElementById("portfolio-add-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const payload = Object.fromEntries(fd.entries());
    payload.is_public = fd.get("is_public") === "on";
    await api("/api/crm/portfolio", { method: "POST", body: payload });
    state.bootstrap = await api("/api/public/bootstrap");
    toast("Portfolio item added.", "success");
    await rerender();
  });
  document.querySelectorAll("[data-pf-toggle]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const [id, pub] = btn.getAttribute("data-pf-toggle").split("|");
      await api(`/api/crm/portfolio/${id}`, { method: "PATCH", body: { is_public: pub === "1" } });
      state.bootstrap = await api("/api/public/bootstrap");
      toast(pub === "1" ? "Published to public portfolio." : "Hidden from public portfolio.", "success");
      await rerender();
    });
  });
  document.querySelectorAll("[data-pf-del]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api(`/api/crm/portfolio/${btn.getAttribute("data-pf-del")}`, { method: "DELETE" });
      state.bootstrap = await api("/api/public/bootstrap");
      toast("Portfolio item deleted.", "info");
      await rerender();
    });
  });

  // Quote templates
  document.getElementById("tpl-create-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = Object.fromEntries(new FormData(e.target).entries());
    await api("/api/crm/quote-templates", {
      method: "POST",
      body: {
        name: fd.name,
        booking_type: fd.booking_type,
        description: fd.description,
        default_deposit_pct: Number(fd.default_deposit_pct || 25),
        items: [{ category: "base", description: fd.name, quantity: 1, unit_price_cents: Math.round(Number(fd.base_dollars || 0) * 100) }],
      },
    });
    toast("Quote template saved.", "success");
    await rerender();
  });
  document.querySelectorAll("[data-del-tpl]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api(`/api/crm/quote-templates/${btn.getAttribute("data-del-tpl")}`, { method: "DELETE" });
      toast("Template archived.", "info");
      await rerender();
    });
  });

  // Reports scope
  document.querySelectorAll("[data-rep-scope]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      state.crmReportScope = btn.getAttribute("data-rep-scope");
      await rerender();
    });
  });

  // Super Admin user role & status controls
  document.querySelectorAll("[data-sa-role]").forEach((sel) => {
    sel.addEventListener("change", async () => {
      const uid = sel.getAttribute("data-sa-role");
      try {
        await api(`/api/crm/staff/${uid}`, { method: "PATCH", body: { role: sel.value } });
        toast("User role updated.", "success");
        await rerender();
      } catch (err) {
        toast(err.message, "error");
        await rerender();
      }
    });
  });
  document.querySelectorAll("[data-sa-toggle-active]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const [uid, act] = btn.getAttribute("data-sa-toggle-active").split("|");
      try {
        await api(`/api/crm/staff/${uid}`, { method: "PATCH", body: { is_active: act === "1" } });
        toast(act === "1" ? "Account reactivated." : "Account deactivated & signed out.", "info");
        await rerender();
      } catch (err) {
        toast(err.message, "error");
      }
    });
  });
  document.getElementById("sa-add-user-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = Object.fromEntries(new FormData(e.target).entries());
    try {
      await api("/api/crm/staff", { method: "POST", body: payload });
      toast("Account created successfully.", "success");
      await rerender();
    } catch (err) {
      toast(err.message, "error");
    }
  });

  // Settings logo uploads & save
  const originInp = document.getElementById("hostinger-crm-origin");
  const artistOriginInp = document.getElementById("hostinger-artist-origin");
  const snippetsGrid = document.getElementById("hostinger-snippets-grid");
  if (originInp && snippetsGrid) {
    const renderHostingerSnippets = () => {
      const base = (originInp.value || "https://book.shalomreserve.com").replace(/\/+$/, "");
      const artistBase = (artistOriginInp?.value || "https://danielclermond.com").replace(/\/+$/, "");
      const blocks = [
        {
          title: "Direct Links for shalomreserve.com (Black Car + QR Card + Portals)",
          code: `Book a Ride: ${base}/book-ride\nQR Business Card Popup (.vcf): ${base}/card\nRider Portal: ${base}/rider\nLive Demo & Tutorials: ${base}/demo | ${base}/tutorials\nPrivate CRM: ${base}/crm`,
        },
        {
          title: "Direct Links for danielclermond.com (All 4 Instruments + Booking)",
          code: `Musician Portfolio Home: ${artistBase}/ (or ${base}/artist)\nBook Daniel Clermond: ${artistBase}/book-music (or ${base}/book-music)`,
        },
        {
          title: "Embed on shalomreserve.com: Book a Ride (Hostinger HTML)",
          code: `<iframe src="${base}/book-ride?embed=1" title="Book a Black Car Ride — Shalom Reserve" style="width:100%;min-height:1080px;border:0;border-radius:12px;" loading="lazy"></iframe>`,
        },
        {
          title: "Embed on danielclermond.com: All 4 Instruments + Booking",
          code: `<iframe src="${base}/artist?embed=1" title="Daniel Clermond — Multi-Instrumentalist Portfolio & Booking" style="width:100%;min-height:1400px;border:0;border-radius:12px;" loading="lazy"></iframe>`,
        },
      ];
      snippetsGrid.innerHTML = blocks.map((b, idx) => `
        <div style="padding:14px;background:var(--bg-ivory);border:1px solid var(--border-light);border-radius:10px" class="stack-sm">
          <div class="row-between">
            <strong style="font-size:13.5px">${esc(b.title)}</strong>
            <button type="button" class="btn btn-outline btn-sm" data-copy-snippet="${idx}">Copy</button>
          </div>
          <textarea class="textarea" readonly style="min-height:84px;font-family:monospace;font-size:12px" id="hostinger-snip-${idx}">${esc(b.code)}</textarea>
        </div>
      `).join("");
      snippetsGrid.querySelectorAll("[data-copy-snippet]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const val = document.getElementById(`hostinger-snip-${btn.getAttribute("data-copy-snippet")}`)?.value || "";
          navigator.clipboard?.writeText(val);
          toast("Copied Hostinger snippet to clipboard!", "success");
        });
      });
    };
    renderHostingerSnippets();
    originInp.addEventListener("input", renderHostingerSnippets);
    artistOriginInp?.addEventListener("input", renderHostingerSnippets);
  }

  document.querySelectorAll("[data-upload-target]").forEach((inp) => {
    inp.addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const b64 = await readFileAsBase64(file);
      const up = await api("/api/crm/upload", { method: "POST", body: { filename: file.name, data_base64: b64 } });
      document.getElementById(inp.getAttribute("data-upload-target")).value = up.url;
      toast("Logo uploaded! Click Save Settings to apply.", "success");
    });
  });
  document.getElementById("settings-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const raw = Object.fromEntries(fd.entries());
    raw.instant_ride_confirmation = fd.get("instant_ride_confirmation") === "on";
    raw.is_sample_content = fd.get("is_sample_content") === "on";
    raw.social_links = {
      instagram: raw.social_instagram || "",
      youtube: raw.social_youtube || "",
      spotify: raw.social_spotify || "",
      linkedin: raw.social_linkedin || "",
    };
    await api("/api/crm/settings", { method: "PATCH", body: raw });
    state.bootstrap = await api("/api/public/bootstrap");
    toast("Business & artist settings saved.", "success");
    await rerender();
  });
  document.getElementById("add-staff-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = Object.fromEntries(new FormData(e.target).entries());
    try {
      await api("/api/crm/staff", { method: "POST", body: payload });
      toast("Staff member added.", "success");
      await rerender();
    } catch (err) {
      toast(err.message, "error");
    }
  });
}

function readFileAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
