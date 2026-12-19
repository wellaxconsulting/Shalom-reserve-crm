import { api, badge, esc, navigate, state, toast } from "./api.js?v=20261219b";
import { renderPublicShell } from "./public-views.js?v=20261219b";
import { openBusinessCardModal } from "./widgets.js?v=20261219b";

// ==================== 1. INTERACTIVE DEMO SANDBOX HUB (/demo) ====================
export async function renderDemoHubPage() {
  const info = await api("/api/demo/info", { rawPath: true });
  const origin = window.location.origin;
  const accounts = info.accounts || [];

  const body = `
    <section class="hero-dark" style="padding:44px 0 50px">
      <div class="container stack-md">
        <div class="row-between">
          <div class="stack-sm">
            <div class="eyebrow">Interactive Sandbox &bull; Isolated Demo Database</div>
            <h1 class="hero-title" style="font-size:clamp(30px,4vw,46px);margin:0">Live Demo Version &amp; Credentials Hub</h1>
            <p style="margin:0;color:var(--ink-on-dark-muted);max-width:720px">
              Explore all four portals (<strong>Super Admin</strong>, <strong>Admin</strong>, <strong>Driver</strong>, and <strong>Rider</strong>) with pre-loaded sample bookings, quotes, calendar buffers, and contacts. Everything you do here stays 100% isolated in <code>demo_sandbox.db</code> and never touches real customer records.
            </p>
          </div>
          <div class="row">
            <a href="/tutorials" data-nav="/tutorials" class="btn btn-primary">Watch Tutorial Videos</a>
            <button type="button" class="btn btn-outline-gold btn-sm" id="demo-reset-btn">Reset Demo Data</button>
          </div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container stack-lg">
        <div>
          <h2 class="section-title">1-Click Demo Logins (All 4 Roles)</h2>
          <p class="section-subtitle">Click <strong>Launch Demo</strong> on any role below to sign straight into the interactive sandbox, or copy credentials to test manually.</p>
          <div class="grid-4">
            ${accounts.map((a, idx) => `
              <article class="card stack-sm">
                <div class="row-between">
                  ${badge(a.role, a.role === "super_admin" ? "badge-warn" : a.role === "admin" ? "badge-info" : a.role === "driver" ? "badge-ok" : "badge-music")}
                  <span style="font-size:11px;color:var(--ink-muted)">Sandbox</span>
                </div>
                <h3 style="margin:4px 0 0;font-size:17px">${esc(a.label)}</h3>
                <div style="font-size:12.5px;background:var(--bg-ivory);padding:10px;border-radius:8px;word-break:break-all">
                  <div><strong>Email:</strong> <code>${esc(a.email)}</code></div>
                  <div><strong>Pass:</strong> <code>${esc(a.password)}</code></div>
                </div>
                <div class="row" style="margin-top:auto;padding-top:6px">
                  <button type="button" class="btn btn-primary btn-sm" style="flex:1" data-demo-login="${idx}">Launch Demo &rarr;</button>
                  <button type="button" class="btn btn-outline btn-sm" data-demo-copy="${idx}">Copy</button>
                </div>
              </article>
            `).join("")}
          </div>
        </div>

        <div class="grid-2">
          <section class="card stack-md">
            <h2 style="margin:0;font-family:var(--font-serif);font-size:24px">Manual Demo Sign-In</h2>
            <p style="margin:0;font-size:13.5px;color:var(--ink-secondary)">Test the login experience using any of the sandbox credentials above.</p>
            <div id="demo-login-err"></div>
            <form id="demo-manual-login" class="stack-sm">
              <div class="field"><label for="demo-em">Demo Email</label><input class="input" type="email" id="demo-em" required placeholder="demo-superadmin@shalomreserve.demo" /></div>
              <div class="field"><label for="demo-pw">Demo Password</label><input class="input" type="password" id="demo-pw" required placeholder="DemoSuper!2026" /></div>
              <button type="submit" class="btn btn-dark">Sign In to Demo Sandbox</button>
            </form>
          </section>

          <section class="card stack-md">
            <h2 style="margin:0;font-family:var(--font-serif);font-size:24px">All Live Platform &amp; QR Links</h2>
            <div class="stack-sm" style="font-size:13.5px">
              <div class="row-between"><span><strong>Public Black Car Site:</strong></span><a href="/" data-nav="/">${esc(origin)}/</a></div>
              <div class="row-between"><span><strong>Ride Booking Form:</strong></span><a href="/book-ride" data-nav="/book-ride">${esc(origin)}/book-ride</a></div>
              <div class="row-between"><span><strong>Daniel Clermond (All 4 Instruments):</strong></span><a href="/artist" data-nav="/artist">${esc(origin)}/artist</a></div>
              <div class="row-between"><span><strong>Book the Musician:</strong></span><a href="/book-music" data-nav="/book-music">${esc(origin)}/book-music</a></div>
              <div class="row-between"><span><strong>QR Business Card Popup:</strong></span><a href="/card" data-nav="/card">${esc(origin)}/card</a></div>
              <div class="row-between"><span><strong>Direct Contact Card (.vcf):</strong></span><a href="/api/public/vcard">${esc(origin)}/api/public/vcard</a></div>
              <div class="row-between"><span><strong>Rider Portal:</strong></span><a href="/rider" data-nav="/rider">${esc(origin)}/rider</a></div>
              <div class="row-between"><span><strong>Tutorial Videos:</strong></span><a href="/tutorials" data-nav="/tutorials">${esc(origin)}/tutorials</a></div>
              <div class="row-between"><span><strong>Live Production CRM:</strong></span><a href="/crm" data-nav="/crm">${esc(origin)}/crm</a></div>
            </div>
            <div class="row">
              <button type="button" class="btn btn-outline btn-sm" id="demo-open-card-btn">Preview QR Business Card Popup</button>
              <a href="/tutorials" data-nav="/tutorials" class="btn btn-dark btn-sm">Open Video Tutorials &rarr;</a>
            </div>
          </section>
        </div>
      </div>
    </section>
  `;
  return renderPublicShell("/demo", body);
}

export function bindDemoHubEvents(rerender) {
  let cachedAccounts = [];
  api("/api/demo/info", { rawPath: true }).then((d) => { cachedAccounts = d.accounts || []; });

  const performDemoLogin = async (email, password) => {
    state.demoMode = true;
    const res = await api("/api/demo/auth/login", { method: "POST", body: { email, password }, rawPath: true });
    state.user = res.user;
    state.csrfToken = res.csrf_token;
    state.crmTab = res.user.role === "super_admin" ? "super_admin" : res.user.role === "driver" ? "driver_rides" : "dashboard";
    toast(`Entered Demo Sandbox as ${res.user.full_name}`, "success");
    if (res.user.role === "rider") {
      navigate("/demo/rider");
    } else {
      navigate("/demo/crm");
    }
  };

  document.querySelectorAll("[data-demo-login]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const acc = cachedAccounts[Number(btn.getAttribute("data-demo-login"))];
      if (!acc) return;
      btn.disabled = true;
      btn.textContent = "Launching...";
      try {
        await performDemoLogin(acc.email, acc.password);
      } catch (err) {
        toast(err.message, "error");
        btn.disabled = false;
        btn.textContent = "Launch Demo →";
      }
    });
  });

  document.querySelectorAll("[data-demo-copy]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const acc = cachedAccounts[Number(btn.getAttribute("data-demo-copy"))];
      if (!acc) return;
      navigator.clipboard?.writeText(`${acc.label}\nURL: ${window.location.origin}/demo\nEmail: ${acc.email}\nPassword: ${acc.password}`);
      toast(`Copied ${acc.label} credentials!`, "success");
    });
  });

  document.getElementById("demo-manual-login")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("demo-login-err");
    errEl.innerHTML = "";
    try {
      await performDemoLogin(document.getElementById("demo-em").value, document.getElementById("demo-pw").value);
    } catch (err) {
      errEl.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  });

  document.getElementById("demo-reset-btn")?.addEventListener("click", async () => {
    await api("/api/demo/reset", { method: "POST", rawPath: true });
    toast("Demo sandbox reset to fresh sample bookings!", "success");
    await rerender();
  });

  document.getElementById("demo-open-card-btn")?.addEventListener("click", openBusinessCardModal);
}

// ==================== 2. INTERACTIVE VIDEO TUTORIALS HUB (/tutorials) — ENGLISH + ANIMATED POINTER ====================
const TUTORIAL_VIDEOS = [
  {
    id: "ride-ai",
    duration: 32,
    durationLabel: "0:32",
    badge: "English • Client Flow",
    title: "1. Black Car Booking & AI Concierge (English)",
    summary: "Watch the pointer walk through booking an airport transfer or private ride on mobile and using the AI Concierge.",
    tryRoute: "/book-ride",
    tryLabel: "Open Ride Form",
    scenes: [
      {
        t: 0, end: 8,
        heading: "Step 1 · Open Black Car & Tap Book a Ride",
        sub: "https://shalomreserve.com — Clean Rideshare Experience",
        uiTitle: "Private Black Car & Executive Chauffeur Service",
        buttons: [
          { x: 96, y: 268, w: 230, h: 48, label: "Book a Ride", primary: true },
          { x: 344, y: 268, w: 240, h: 48, label: "Call (516) 673-3557", primary: false },
          { x: 640, y: 268, w: 235, h: 48, label: "AI Booking Concierge", primary: false },
        ],
        path: [{ x: 690, y: 390 }, { x: 210, y: 292 }],
        clickAt: 0.62,
        caption: "Step one: Open shalomreserve.com on your phone or computer and click the gold Book a Ride button right at the top—or tap the AI Concierge to auto-fill your trip.",
      },
      {
        t: 8, end: 16,
        heading: "Step 2 · Choose Airport Transfer & Enter Flight",
        sub: "One-Way or Round-Trip Two-Leg Scheduling",
        uiTitle: "Pickup: JFK Terminal 4  →  Drop-off: Midtown Manhattan",
        buttons: [
          { x: 96, y: 268, w: 210, h: 48, label: "✈ Airport Transfer", primary: true },
          { x: 322, y: 268, w: 195, h: 48, label: "Flight: DL 412", primary: false },
          { x: 534, y: 268, w: 175, h: 48, label: "Terminal 4", primary: false },
          { x: 724, y: 268, w: 150, h: 48, label: "Round-Trip", primary: false },
        ],
        path: [{ x: 200, y: 292 }, { x: 420, y: 292 }, { x: 620, y: 292 }],
        clickAt: 0.55,
        caption: "Step two: Select Airport Transfer to reveal Flight Number and Terminal fields. You can also toggle Round-Trip to schedule both outbound and return pickup times.",
      },
      {
        t: 16, end: 24,
        heading: "Step 3 · Submit Without Creating an Account",
        sub: "Instant Booking Reference & Private Status Link",
        uiTitle: "Confirmed Request: SR-R-2026-1001  •  Pending Quote Review",
        buttons: [
          { x: 96, y: 268, w: 260, h: 48, label: "Open Secure Booking Link", primary: true },
          { x: 374, y: 268, w: 190, h: 48, label: "Copy Private Link", primary: false },
          { x: 582, y: 268, w: 240, h: 48, label: "Download Invoice PDF", primary: false },
        ],
        path: [{ x: 520, y: 360 }, { x: 226, y: 292 }],
        clickAt: 0.6,
        caption: "Step three: Submit your ride with no account required. You immediately receive your booking reference and a secure, private link to track your quote and status.",
      },
      {
        t: 24, end: 32,
        heading: "Step 4 · Owner Reviews, Quotes & Confirms",
        sub: "Automatic CRM Routing & Driver Dispatch",
        uiTitle: "New Ride Arrived in CRM  →  Quote Sent  →  Confirmed",
        buttons: [
          { x: 96, y: 268, w: 235, h: 48, label: "Save & Send Quote", primary: true },
          { x: 348, y: 268, w: 245, h: 48, label: "iMessage (516) 673-3557", primary: false },
          { x: 610, y: 268, w: 225, h: 48, label: "+ Google Calendar", primary: false },
        ],
        path: [{ x: 210, y: 292 }, { x: 470, y: 292 }],
        clickAt: 0.64,
        caption: "Step four: Your request lands immediately in the private CRM even when the owner's computer is off, ready to quote, confirm, and dispatch to 516-673-3557.",
      },
    ],
  },
  {
    id: "music-epk",
    duration: 32,
    durationLabel: "0:32",
    badge: "English • Musician Flow",
    title: "2. Daniel Clermond (All 4 Instruments) & Book a Session (English)",
    summary: "Pointer walkthrough of Daniel Clermond's 4-instrument showcase, audio previews, and Book a Session form.",
    tryRoute: "/artist",
    tryLabel: "Open Daniel Clermond",
    scenes: [
      {
        t: 0, end: 8,
        heading: "Step 1 · Open Daniel Clermond's Musician Page",
        sub: "Live performances, studio sessions, and private events",
        uiTitle: "Daniel Clermond — Multi-Instrumentalist Showcase",
        buttons: [
          { x: 96, y: 268, w: 185, h: 48, label: "01 Keyboards", primary: false },
          { x: 296, y: 268, w: 185, h: 48, label: "02 Bass Guitar", primary: true },
          { x: 496, y: 268, w: 185, h: 48, label: "03 Lead Guitar", primary: false },
          { x: 696, y: 268, w: 175, h: 48, label: "04 Drums", primary: false },
        ],
        path: [{ x: 180, y: 292 }, { x: 388, y: 292 }, { x: 588, y: 292 }, { x: 780, y: 292 }],
        clickAt: 0.45,
        caption: "Step one: Click Daniel Clermond in the top menu to explore all four instruments—Keyboards, Bass Guitar, Lead Guitar, and Drums—each with playable audio previews.",
      },
      {
        t: 8, end: 16,
        heading: "Step 2 · Click Book a Session",
        sub: "Opens /book-music with Your Instrument Ready",
        uiTitle: "Audition Audio Clips & Tap Book a Session",
        buttons: [
          { x: 96, y: 268, w: 225, h: 48, label: "▶ Play Bass Sample", primary: false },
          { x: 340, y: 268, w: 245, h: 48, label: "Book a Session", primary: true },
          { x: 604, y: 268, w: 240, h: 48, label: "Filter by Instrument", primary: false },
        ],
        path: [{ x: 205, y: 292 }, { x: 462, y: 292 }],
        clickAt: 0.65,
        caption: "Step two: Listen to live samples on any instrument, then click the gold Book a Session button to request a live performance, studio session, or private event.",
      },
      {
        t: 16, end: 24,
        heading: "Step 3 · Pick Instrument, Event Type & Venue",
        sub: "Weddings • Studio • Band Substitution • Corporate",
        uiTitle: "Selected: Bass Guitar  •  Venue: Harbor Ballroom  •  7–10 PM",
        buttons: [
          { x: 96, y: 268, w: 210, h: 48, label: "🎸 Bass Guitar ✓", primary: true },
          { x: 322, y: 268, w: 235, h: 48, label: "Live / Private Event", primary: false },
          { x: 574, y: 268, w: 260, h: 48, label: "Book a Session →", primary: true },
        ],
        path: [{ x: 200, y: 292 }, { x: 704, y: 292 }],
        clickAt: 0.7,
        caption: "Step three: Select the instrument you need, choose your date, start and end times, venue, and backline notes, then click Book a Session to submit.",
      },
      {
        t: 24, end: 32,
        heading: "Step 4 · Travel, Setup & Soundcheck Protected",
        sub: "Automatic Buffers on Unified CRM Calendar",
        uiTitle: "Prep Buffer (-120m)  •  Show (3 hrs)  •  Load-Out (+75m)",
        buttons: [
          { x: 96, y: 268, w: 230, h: 48, label: "Travel & Setup -120m", primary: false },
          { x: 344, y: 268, w: 250, h: 48, label: "Music Pipeline: SR-M", primary: true },
          { x: 612, y: 268, w: 235, h: 48, label: "Portfolio Editor", primary: false },
        ],
        path: [{ x: 468, y: 292 }, { x: 728, y: 292 }],
        clickAt: 0.58,
        caption: "Step four: Every music booking automatically blocks travel, setup, soundcheck, and load-out windows on your calendar so rides never collide with a gig.",
      },
    ],
  },
  {
    id: "crm-ops",
    duration: 32,
    durationLabel: "0:32",
    badge: "English • Owner & Admin",
    title: "3. Private CRM, Quoting, Conflict Guard & iMessage (English)",
    summary: "Pointer guide to Super Admin & Admin pipelines, quote templates, double-booking protection, and 516-673-3557 iMessage dispatch.",
    tryRoute: "/demo",
    tryLabel: "Launch Demo CRM",
    scenes: [
      {
        t: 0, end: 8,
        heading: "Step 1 · Sign Into Private /crm Dashboard",
        sub: "Super Admin • Operations Admin • Chauffeur Roles",
        uiTitle: "New Inquiries  •  Quotes Waiting  •  Today's Rides  •  Gigs",
        buttons: [
          { x: 96, y: 268, w: 225, h: 48, label: "Super Admin Control", primary: true },
          { x: 338, y: 268, w: 195, h: 48, label: "Rides Pipeline", primary: false },
          { x: 550, y: 268, w: 195, h: 48, label: "Music Pipeline", primary: false },
        ],
        path: [{ x: 208, y: 292 }, { x: 435, y: 292 }],
        clickAt: 0.62,
        caption: "Step one: Open shalomreserve.com/crm to sign in securely. Super Admins control both domains and staff roles; Admins run daily bookings, quotes, and contacts.",
      },
      {
        t: 8, end: 16,
        heading: "Step 2 · Build Line-Item Quote & Review Total",
        sub: "Apply Saved Templates for Rides or Music",
        uiTitle: "Base Fare $150  +  Tolls $18  +  Meet & Greet $15  =  $183",
        buttons: [
          { x: 96, y: 268, w: 220, h: 48, label: "Apply Quote Template", primary: false },
          { x: 334, y: 268, w: 245, h: 48, label: "Save & Send Quote", primary: true },
          { x: 596, y: 268, w: 220, h: 48, label: "Download Invoice", primary: false },
        ],
        path: [{ x: 206, y: 292 }, { x: 456, y: 292 }],
        clickAt: 0.68,
        caption: "Step two: Open any booking drawer, apply an editable quote template, review the exact subtotal, deposit, and balance, then click Save and Send Quote.",
      },
      {
        t: 16, end: 24,
        heading: "Step 3 · Conflict Guard Blocks Overlaps",
        sub: "Protects Owner & Assigned Chauffeurs Automatically",
        uiTitle: "⚠ Conflict Warning: Overlaps Confirmed Bass Gig Buffer",
        buttons: [
          { x: 96, y: 268, w: 245, h: 48, label: "Assign Driver: Devon", primary: true },
          { x: 358, y: 268, w: 225, h: 48, label: "Confirm Booking ✓", primary: true },
          { x: 600, y: 268, w: 215, h: 48, label: "Unified Calendar", primary: false },
        ],
        path: [{ x: 218, y: 292 }, { x: 470, y: 292 }],
        clickAt: 0.66,
        caption: "Step three: If a ride overlaps a confirmed gig or its travel buffer, the CRM blocks double-booking. Simply reschedule or assign another driver to clear the conflict.",
      },
      {
        t: 24, end: 32,
        heading: "Step 4 · 1-Tap iMessage & Google Calendar",
        sub: "Instant Dispatch to (516) 673-3557",
        uiTitle: "Ready to Dispatch  •  srdanielclermond@gmail.com Synced",
        buttons: [
          { x: 96, y: 268, w: 265, h: 48, label: "iMessage (516) 673-3557", primary: true },
          { x: 378, y: 268, w: 235, h: 48, label: "Add to Google Calendar", primary: false },
          { x: 630, y: 268, w: 195, h: 48, label: "Export CSV Report", primary: false },
        ],
        path: [{ x: 228, y: 292 }, { x: 495, y: 292 }],
        clickAt: 0.55,
        caption: "Step four: Tap iMessage 516-673-3557 to open Apple Messages pre-filled with the ride details, add bookings to Google Calendar, and export CSV revenue reports anytime.",
      },
    ],
  },
  {
    id: "qr-portals",
    duration: 28,
    durationLabel: "0:28",
    badge: "English • QR & Mobile",
    title: "4. Business Card QR Download (.vcf), Driver & Rider Portals (English)",
    summary: "Pointer walkthrough showing the QR card download popup, isolated Driver Portal, and Rider Portal.",
    tryRoute: "/card",
    tryLabel: "Preview QR Card",
    scenes: [
      {
        t: 0, end: 7,
        heading: "Step 1 · Scan Printed QR → Card Pops Up",
        sub: "https://shalomreserve.com/card",
        uiTitle: "Daniel Clermond — Shalom Reserve Digital Business Card",
        buttons: [
          { x: 96, y: 268, w: 300, h: 48, label: "Download Contact Card (.vcf)", primary: true },
          { x: 414, y: 268, w: 195, h: 48, label: "Call (516) 673-3557", primary: false },
          { x: 626, y: 268, w: 195, h: 48, label: "iMessage / Text", primary: false },
        ],
        path: [{ x: 560, y: 380 }, { x: 246, y: 292 }],
        clickAt: 0.62,
        caption: "Step one: When a client scans the QR code on your business card pointing to shalomreserve.com/card, the digital card pops up so they can save your contact in one tap.",
      },
      {
        t: 7, end: 14,
        heading: "Step 2 · Driver Portal (Strict Role Privacy)",
        sub: "Assigned Rides Only — Zero Private Notes or Music",
        uiTitle: "My Assigned Rides: SR-R-2026-1001  •  JFK Terminal 4",
        buttons: [
          { x: 96, y: 268, w: 245, h: 48, label: "Navigate (Google Maps)", primary: true },
          { x: 358, y: 268, w: 230, h: 48, label: "Start Ride (In Progress)", primary: false },
          { x: 604, y: 268, w: 225, h: 48, label: "Opt-In Live Location", primary: false },
        ],
        path: [{ x: 218, y: 292 }, { x: 472, y: 292 }],
        clickAt: 0.58,
        caption: "Step two: Drivers sign into /crm and see strictly their assigned rides, passenger phone, flight number, and one-tap navigation—never other drivers' rides or owner notes.",
      },
      {
        t: 14, end: 21,
        heading: "Step 3 · Rider Portal & Private Status Link",
        sub: "https://shalomreserve.com/rider",
        uiTitle: "My Reservations  •  Quotes  •  Printable Invoices",
        buttons: [
          { x: 96, y: 268, w: 235, h: 48, label: "Quick Lookup (Ref + Email)", primary: true },
          { x: 348, y: 268, w: 235, h: 48, label: "View Quote & Balance", primary: false },
          { x: 600, y: 268, w: 220, h: 48, label: "Download Invoice", primary: false },
        ],
        path: [{ x: 212, y: 292 }, { x: 465, y: 292 }],
        clickAt: 0.6,
        caption: "Step three: Riders can track their booking via their secure confirmation link or at shalomreserve.com/rider to review itemized quotes and download invoices.",
      },
      {
        t: 21, end: 28,
        heading: "Step 4 · Mobile & Website Real-Time Sync",
        sub: "Add to iPhone / Android Home Screen (PWA)",
        uiTitle: "● Live Sync Active Across Phone & Desktop",
        buttons: [
          { x: 96, y: 268, w: 250, h: 48, label: "Add to Home Screen", primary: true },
          { x: 364, y: 268, w: 215, h: 48, label: "Live Sync Active", primary: false },
          { x: 596, y: 268, w: 225, h: 48, label: "Open Live Demo", primary: false },
        ],
        path: [{ x: 220, y: 292 }, { x: 470, y: 292 }],
        clickAt: 0.62,
        caption: "Step four: Add Shalom Reserve to your iPhone or Android home screen so mobile and web stay synchronized automatically twenty-four seven.",
      },
    ],
  },
];

let activeVideoIdx = 0;
let playingTimer = null;
let videoTime = 0;
let narrateEnabled = true;
let playbackSpeed = 1;
let lastSpokenScene = -1;

function pickEnglishVoice() {
  if (!window.speechSynthesis) return null;
  const voices = window.speechSynthesis.getVoices() || [];
  return (
    voices.find((v) => /en[-_]US/i.test(v.lang) && /Samantha|Google US English|Alex|Aria|Jenny|Daniel/i.test(v.name)) ||
    voices.find((v) => /en[-_]US/i.test(v.lang)) ||
    voices.find((v) => /^en/i.test(v.lang)) ||
    null
  );
}

export function stopTutorialPlayer() {
  if (playingTimer) {
    clearInterval(playingTimer);
    playingTimer = null;
  }
  window.speechSynthesis?.cancel?.();
}

export function renderTutorialsPage() {
  const body = `
    <section class="hero-dark" style="padding:42px 0 48px">
      <div class="container row-between">
        <div class="stack-sm">
          <div class="eyebrow">English Version &bull; Guided Pointer Walkthroughs</div>
          <h1 class="hero-title" style="font-size:clamp(30px,4vw,46px);margin:0">Tutorial Videos (English)</h1>
          <p style="margin:0;color:var(--ink-on-dark-muted);max-width:680px">Interactive English video tutorials with an animated pointer cursor, click highlights, English voiceover, and closed captions covering every booking and CRM workflow.</p>
        </div>
        <div class="row">
          <a href="/demo" data-nav="/demo" class="btn btn-primary">Open Interactive Demo</a>
          <button type="button" class="btn btn-outline-gold btn-sm" data-open-vcard="1">Preview QR Card</button>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="container stack-lg">
        <div class="grid-2" style="grid-template-columns:1.45fr 0.85fr;align-items:start">
          <div class="stack-md">
            <div class="video-stage">
              <canvas id="tut-canvas" width="960" height="540" aria-label="Interactive English Tutorial Video Player with Pointer"></canvas>
              <div class="video-controls">
                <button type="button" class="btn btn-primary btn-sm" id="tut-play-btn">▶ Play</button>
                <input type="range" class="video-scrubber" id="tut-scrub" min="0" max="32" step="0.1" value="0" aria-label="Video timeline" />
                <span id="tut-time" style="font-size:12px;font-family:monospace;min-width:74px">0:00 / 0:32</span>
                <select id="tut-speed" aria-label="Playback speed" style="background:#232833;color:#fff;border:1px solid rgba(197,162,93,0.4);border-radius:6px;padding:4px 8px;font-size:12px">
                  <option value="1">1x</option>
                  <option value="1.25">1.25x</option>
                  <option value="1.5">1.5x</option>
                </select>
                <label class="row" style="font-size:12px;cursor:pointer;gap:5px">
                  <input type="checkbox" id="tut-narrate" checked /> English Voiceover
                </label>
              </div>
              <div class="video-caption" id="tut-caption">Press Play to start the English pointer walkthrough.</div>
            </div>
            <div class="row" id="tut-chapter-bar"></div>
            <div class="card row-between" id="tut-meta-card"></div>
          </div>

          <div class="stack-sm">
            <h2 style="margin:0 0 6px;font-family:var(--font-serif);font-size:24px">English Tutorial Playlist (4 Videos)</h2>
            ${TUTORIAL_VIDEOS.map((v, idx) => `
              <button type="button" class="card stack-sm" data-tut-select="${idx}" style="text-align:left;cursor:pointer;width:100%;border-color:${idx === activeVideoIdx ? "var(--gold)" : "var(--border-light)"};background:${idx === activeVideoIdx ? "var(--gold-tint)" : "#fff"}">
                <div class="row-between" style="width:100%">
                  <span class="badge badge-neutral">${esc(v.badge)}</span>
                  <span style="font-size:12px;color:var(--ink-muted);font-weight:700">${esc(v.durationLabel)}</span>
                </div>
                <strong style="font-size:15px;color:var(--ink-primary)">${esc(v.title)}</strong>
                <span style="font-size:13px;color:var(--ink-secondary)">${esc(v.summary)}</span>
              </button>
            `).join("")}
          </div>
        </div>
      </div>
    </section>
  `;
  return renderPublicShell("/tutorials", body);
}

export function bindTutorialsEvents() {
  stopTutorialPlayer();
  const canvas = document.getElementById("tut-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const playBtn = document.getElementById("tut-play-btn");
  const scrub = document.getElementById("tut-scrub");
  const timeEl = document.getElementById("tut-time");
  const capEl = document.getElementById("tut-caption");
  const metaEl = document.getElementById("tut-meta-card");
  const chapBar = document.getElementById("tut-chapter-bar");
  const narrateChk = document.getElementById("tut-narrate");
  const speedSel = document.getElementById("tut-speed");

  narrateEnabled = narrateChk ? narrateChk.checked : true;
  playbackSpeed = Number(speedSel?.value || 1);
  const currentVideo = () => TUTORIAL_VIDEOS[activeVideoIdx];

  const easeInOut = (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);

  const interpolatePath = (pts, p) => {
    if (!pts || !pts.length) return { x: 480, y: 290 };
    if (pts.length === 1) return pts[0];
    const scaled = Math.min(0.999, Math.max(0, p)) * (pts.length - 1);
    const seg = Math.floor(scaled);
    const localT = easeInOut(scaled - seg);
    const a = pts[seg];
    const b = pts[Math.min(pts.length - 1, seg + 1)];
    return { x: a.x + (b.x - a.x) * localT, y: a.y + (b.y - a.y) * localT };
  };

  const drawPointerCursor = (x, y, clickWave) => {
    // Champagne click ripple rings when pointer clicks!
    if (clickWave > 0 && clickWave < 1) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(x, y, 10 + clickWave * 34, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(223, 190, 120, ${(1 - clickWave) * 0.95})`;
      ctx.lineWidth = 3.5;
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(x, y, 4 + clickWave * 18, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(197, 162, 93, ${(1 - clickWave) * 0.45})`;
      ctx.fill();
      ctx.restore();
    }

    // Crisp arrow cursor with shadow
    ctx.save();
    ctx.translate(x, y);
    ctx.shadowColor = "rgba(0,0,0,0.65)";
    ctx.shadowBlur = 10;
    ctx.shadowOffsetX = 2;
    ctx.shadowOffsetY = 4;
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(0, 28);
    ctx.lineTo(7.5, 21.5);
    ctx.lineTo(13, 33);
    ctx.lineTo(17.5, 30.8);
    ctx.lineTo(12, 19.2);
    ctx.lineTo(22, 19.2);
    ctx.closePath();
    ctx.fillStyle = "#ffffff";
    ctx.fill();
    ctx.lineWidth = 2.2;
    ctx.strokeStyle = "#0d0f12";
    ctx.stroke();
    ctx.restore();
  };

  const drawFrame = () => {
    const v = currentVideo();
    let sIdx = v.scenes.findIndex((sc) => videoTime >= sc.t && videoTime < sc.end);
    if (sIdx === -1) sIdx = v.scenes.length - 1;
    const scene = v.scenes[sIdx];
    const progress = Math.min(1, Math.max(0, (videoTime - scene.t) / Math.max(1, scene.end - scene.t)));

    // Dark luxury stage background
    const g = ctx.createLinearGradient(0, 0, 960, 540);
    g.addColorStop(0, "#0b0d11");
    g.addColorStop(0.58, "#151922");
    g.addColorStop(1, "#241d13");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 960, 540);

    // Subtle champagne spotlight
    const rg = ctx.createRadialGradient(780, 100, 20, 780, 100, 340);
    rg.addColorStop(0, "rgba(197,162,93,0.28)");
    rg.addColorStop(1, "rgba(197,162,93,0)");
    ctx.fillStyle = rg;
    ctx.fillRect(0, 0, 960, 540);

    // Simulated Browser Frame Top Bar
    ctx.fillStyle = "rgba(255,255,255,0.06)";
    ctx.fillRect(40, 28, 880, 44);
    ctx.strokeStyle = "rgba(197,162,93,0.42)";
    ctx.lineWidth = 1;
    ctx.strokeRect(40, 28, 880, 44);
    // Window dots
    ["#ef4444", "#eab308", "#22c55e"].forEach((col, i) => {
      ctx.beginPath();
      ctx.arc(62 + i * 16, 50, 4.5, 0, Math.PI * 2);
      ctx.fillStyle = col;
      ctx.fill();
    });
    ctx.fillStyle = "#dfbe78";
    ctx.font = "bold 13.5px -apple-system, sans-serif";
    ctx.fillText("SHALOM RESERVE  •  ENGLISH TUTORIAL (EN)", 118, 55);
    ctx.fillStyle = "#c2bcb0";
    ctx.font = "13px monospace";
    ctx.fillText(`STEP ${sIdx + 1} / ${v.scenes.length}`, 820, 55);

    // Scene Heading & Subtitle
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 32px Georgia, serif";
    ctx.fillText(scene.heading, 56, 126);

    ctx.fillStyle = "#dfbe78";
    ctx.font = "600 18px -apple-system, sans-serif";
    ctx.fillText(scene.sub, 56, 160);

    // Interactive Mockup Screen Panel
    ctx.fillStyle = "rgba(14, 17, 23, 0.88)";
    ctx.fillRect(56, 184, 848, 234);
    ctx.strokeStyle = "rgba(197,162,93,0.55)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(56, 184, 848, 234);

    // Gold top progress sweep
    ctx.fillStyle = "#c5a25d";
    ctx.fillRect(56, 184, 848 * progress, 4);

    // Mockup Headline inside screen
    ctx.fillStyle = "#f7f5f0";
    ctx.font = "bold 21px -apple-system, sans-serif";
    ctx.fillText(scene.uiTitle, 84, 232);

    // Compute pointer position & click wave
    const pointer = interpolatePath(scene.path, Math.min(1, progress / 0.72));
    const clickAt = scene.clickAt || 0.6;
    const clickWave = progress >= clickAt && progress <= clickAt + 0.25 ? (progress - clickAt) / 0.25 : 0;

    // Render clickable UI buttons inside the mockup screen
    (scene.buttons || []).forEach((btn) => {
      const hovered =
        pointer.x >= btn.x && pointer.x <= btn.x + btn.w && pointer.y >= btn.y && pointer.y <= btn.y + btn.h;
      ctx.fillStyle = btn.primary
        ? hovered ? "#dfbe78" : "#c5a25d"
        : hovered ? "rgba(197,162,93,0.28)" : "rgba(255,255,255,0.08)";
      ctx.fillRect(btn.x, btn.y, btn.w, btn.h);
      ctx.strokeStyle = hovered ? "#ffffff" : "rgba(197,162,93,0.55)";
      ctx.lineWidth = hovered ? 2.2 : 1.2;
      ctx.strokeRect(btn.x, btn.y, btn.w, btn.h);
      ctx.fillStyle = btn.primary ? "#0d0f12" : "#f7f5f0";
      ctx.font = "bold 14.5px -apple-system, sans-serif";
      ctx.fillText(btn.label, btn.x + 14, btn.y + 29);
    });

    // Step indicator pills along bottom of mockup
    v.scenes.forEach((sc, i) => {
      const px = 84 + i * 200;
      ctx.fillStyle = i === sIdx ? "rgba(197,162,93,0.9)" : "rgba(255,255,255,0.1)";
      ctx.fillRect(px, 356, 184, 34);
      ctx.fillStyle = i === sIdx ? "#0d0f12" : "#d8d1c4";
      ctx.font = "bold 13px -apple-system, sans-serif";
      ctx.fillText(`Step ${i + 1}`, px + 14, 378);
    });

    // Draw animated cursor pointer + champagne click ripple ON TOP of UI!
    drawPointerCursor(pointer.x, pointer.y, clickWave);

    // Bottom timeline bar
    ctx.fillStyle = "rgba(255,255,255,0.12)";
    ctx.fillRect(56, 466, 848, 8);
    ctx.fillStyle = "#dfbe78";
    ctx.fillRect(56, 466, 848 * (videoTime / v.duration), 8);

    // Update HTML controls & English captions
    scrub.max = String(v.duration);
    scrub.value = String(videoTime.toFixed(1));
    const fmt = (sec) => `0:${String(Math.floor(sec)).padStart(2, "0")}`;
    timeEl.textContent = `${fmt(videoTime)} / ${v.durationLabel}`;
    capEl.textContent = scene.caption;

    // English voiceover (en-US)
    if (narrateEnabled && playingTimer && sIdx !== lastSpokenScene && window.speechSynthesis) {
      lastSpokenScene = sIdx;
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(scene.caption);
      u.lang = "en-US";
      const enVoice = pickEnglishVoice();
      if (enVoice) u.voice = enVoice;
      u.rate = Math.min(1.4, 1.0 * playbackSpeed);
      window.speechSynthesis.speak(u);
    }
  };

  const renderChapters = () => {
    const v = currentVideo();
    chapBar.innerHTML = v.scenes.map((sc, i) => `
      <button type="button" class="btn btn-outline btn-sm" data-tut-chap="${sc.t}">Step ${i + 1}: ${esc(sc.heading.replace(/^Step \d+\s*·\s*/, ""))}</button>
    `).join("");
    chapBar.querySelectorAll("[data-tut-chap]").forEach((btn) => {
      btn.addEventListener("click", () => {
        videoTime = Number(btn.getAttribute("data-tut-chap"));
        lastSpokenScene = -1;
        drawFrame();
      });
    });
  };

  const renderMeta = () => {
    const v = currentVideo();
    metaEl.innerHTML = `
      <div>
        <strong>${esc(v.title)}</strong>
        <div style="font-size:13px;color:var(--ink-secondary)">${esc(v.summary)}</div>
      </div>
      <a href="${esc(v.tryRoute)}" data-nav="${esc(v.tryRoute)}" class="btn btn-dark btn-sm">${esc(v.tryLabel)} &rarr;</a>
    `;
    metaEl.querySelector("[data-nav]")?.addEventListener("click", (e) => {
      e.preventDefault();
      stopTutorialPlayer();
      navigate(v.tryRoute);
    });
  };

  const togglePlay = () => {
    const v = currentVideo();
    if (playingTimer) {
      stopTutorialPlayer();
      playBtn.textContent = "▶ Play";
      return;
    }
    if (videoTime >= v.duration) videoTime = 0;
    lastSpokenScene = -1;
    playBtn.textContent = "❚❚ Pause";
    playingTimer = setInterval(() => {
      videoTime += 0.05 * playbackSpeed;
      if (videoTime >= v.duration) {
        videoTime = v.duration;
        drawFrame();
        stopTutorialPlayer();
        playBtn.textContent = "↻ Replay";
        return;
      }
      drawFrame();
    }, 50);
    drawFrame();
  };

  playBtn.addEventListener("click", togglePlay);
  scrub.addEventListener("input", () => {
    videoTime = Number(scrub.value);
    lastSpokenScene = -1;
    drawFrame();
  });
  speedSel?.addEventListener("change", () => {
    playbackSpeed = Number(speedSel.value || 1);
  });
  narrateChk?.addEventListener("change", () => {
    narrateEnabled = narrateChk.checked;
    if (!narrateEnabled) window.speechSynthesis?.cancel?.();
    lastSpokenScene = -1;
  });

  document.querySelectorAll("[data-tut-select]").forEach((btn) => {
    btn.addEventListener("click", () => {
      stopTutorialPlayer();
      activeVideoIdx = Number(btn.getAttribute("data-tut-select"));
      videoTime = 0;
      lastSpokenScene = -1;
      playBtn.textContent = "▶ Play";
      document.querySelectorAll("[data-tut-select]").forEach((b, i) => {
        b.style.borderColor = i === activeVideoIdx ? "var(--gold)" : "var(--border-light)";
        b.style.background = i === activeVideoIdx ? "var(--gold-tint)" : "#fff";
      });
      renderChapters();
      renderMeta();
      drawFrame();
    });
  });

  renderChapters();
  renderMeta();
  drawFrame();
}
