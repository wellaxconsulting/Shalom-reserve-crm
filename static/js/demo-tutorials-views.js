import { api, badge, esc, navigate, state, toast } from "./api.js";
import { renderPublicShell } from "./public-views.js";
import { openBusinessCardModal } from "./widgets.js";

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

// ==================== 2. INTERACTIVE VIDEO TUTORIALS HUB (/tutorials) ====================
const TUTORIAL_VIDEOS = [
  {
    id: "ride-ai",
    duration: 28,
    durationLabel: "0:28",
    badge: "Client Flow",
    title: "1. Black Car Booking & AI Concierge Assistant",
    summary: "How riders request airport transfers, round trips, or hourly charters on mobile—or let the AI Concierge auto-fill the form.",
    tryRoute: "/book-ride",
    tryLabel: "Try Ride Form",
    scenes: [
      { t: 0, end: 7, heading: "Step 1 · Tap AI Booking Concierge or Book a Ride", sub: "No account required on phone or desktop", highlight: "JFK Terminal 4 → Manhattan • Flight DL 412", caption: "Clients open shalomreserve.com on their phone and either tap Book a Ride or chat with the AI Concierge to auto-fill their itinerary." },
      { t: 7, end: 15, heading: "Step 2 · Airport Flight Tracking & Round-Trip Legs", sub: "One-Way or Two Timed Legs", highlight: "Flight DL 412 • Terminal 4 • 2 Pax • 3 Bags", caption: "Selecting Airport Transfer reveals Flight Number & Terminal fields. Choosing Round-Trip schedules both outbound and return legs automatically." },
      { t: 15, end: 22, heading: "Step 3 · Instant Booking Reference & Secure Portal", sub: "SR-R-2026-1001 • Private Status Link", highlight: "https://shalomreserve.com/booking/<token>", caption: "Submitting generates a unique booking reference and a private, token-scoped status link where only that client can view quotes and invoices." },
      { t: 22, end: 28, heading: "Step 4 · Owner Notified & Quote Prepared", sub: "Default Owner Review Mode", highlight: "iMessage Dispatch → (516) 673-3557", caption: "New requests land straight in the CRM New Inquiries queue so you review availability, send a line-item quote, and confirm with confidence." },
    ],
  },
  {
    id: "music-epk",
    duration: 26,
    durationLabel: "0:26",
    badge: "Musician Flow",
    title: "2. Daniel Clermond Portfolio (All 4 Instruments) & Gig Inquiry",
    summary: "Showcasing Keyboards, Bass Guitar, Lead Guitar, and Drums with playable audio clips and interactive gig booking.",
    tryRoute: "/artist",
    tryLabel: "Open Portfolio",
    scenes: [
      { t: 0, end: 7, heading: "Step 1 · Executive 4-Instrument Showcase", sub: "danielclermond.com & shalomreserve.com/artist", highlight: "01 Keyboards • 02 Bass • 03 Lead Guitar • 04 Drums", caption: "Event planners immediately see all four instruments Daniel Clermond plays side-by-side with live playable audio previews." },
      { t: 7, end: 14, heading: "Step 2 · Interactive Instrument Picker", sub: "Weddings • Corporate • Band Sub • Studio", highlight: "Selected: Bass Guitar • 3-Hour Reception", caption: "Clicking Book Bass Guitar pre-selects Bass Guitar on the booking page and collects venue, start/end times, music style, budget, and backline notes." },
      { t: 14, end: 21, heading: "Step 3 · Automatic Prep & Soundcheck Buffers", sub: "Travel + Setup + Soundcheck + Load-Out", highlight: "-120m Prep/Travel Before • +75m Load-Out After", caption: "Every music inquiry automatically calculates realistic travel, setup, soundcheck, and load-out buffers on your unified calendar." },
      { t: 21, end: 26, heading: "Step 4 · Manage Clips Live in CRM Portfolio Editor", sub: "Upload Audio, Video, or Press Photos", highlight: "Toggle Public / Hidden Visibility Anytime", caption: "Upload new clips or press portraits inside the CRM Portfolio Editor and toggle which items appear publicly on the artist site." },
    ],
  },
  {
    id: "crm-ops",
    duration: 30,
    durationLabel: "0:30",
    badge: "Super Admin & Admin",
    title: "3. CRM Pipelines, Quoting, Conflict Guard & iMessage Dispatch",
    summary: "Managing both businesses on one unified calendar, preventing double-bookings, sending quotes, and dispatching to 516-673-3557.",
    tryRoute: "/demo",
    tryLabel: "Launch Demo CRM",
    scenes: [
      { t: 0, end: 8, heading: "Step 1 · Super Admin & Admin Dashboards", sub: "Separate Ride & Music Pipelines", highlight: "New Inquiries • Quotes Waiting • Today's Rides • Gigs", caption: "Super Admin controls both domains, user roles, and global audit logs. Operations Admins manage daily rides, gigs, quotes, and contacts." },
      { t: 8, end: 16, heading: "Step 2 · Line-Item Quote Builder & Templates", sub: "Base • Hourly • Tolls • Parking • Discounts • Deposits", highlight: "Reviewed Total → Printable Invoice + Status Link", caption: "Apply a reusable quote template, adjust line items and deposit, review the final total, and save or send straight to the client's portal." },
      { t: 16, end: 23, heading: "Step 3 · Atomic Conflict Protection", sub: "Blocks Overlapping Rides & Gig Buffers", highlight: "409 Conflict Guard Active • Assign Another Driver", caption: "If a ride overlaps a confirmed gig or its travel buffer, the CRM warns you and blocks confirmation unless rescheduled or assigned to another driver." },
      { t: 23, end: 30, heading: "Step 4 · 1-Tap iMessage & Google Calendar Sync", sub: "Mobile-Ready Dispatch", highlight: "iMessage (516) 673-3557 • + Google Cal • .ics", caption: "Tap iMessage (516) 673-3557 inside any ride drawer to launch Apple Messages pre-filled with the full itinerary, or add directly to Google Calendar." },
    ],
  },
  {
    id: "qr-portals",
    duration: 24,
    durationLabel: "0:24",
    badge: "Mobile & QR Card",
    title: "4. Business Card QR Popup (.vcf), Driver Portal & Rider Portal",
    summary: "How scanning your printed business card downloads your contact card, plus mobile-synced Driver and Rider dashboards.",
    tryRoute: "/card",
    tryLabel: "Preview QR Card",
    scenes: [
      { t: 0, end: 7, heading: "Step 1 · Scan Business Card QR → Instant Card Popup", sub: "https://shalomreserve.com/card", highlight: "1-Tap Download Contact Card (.vcf)", caption: "When someone scans your printed business card QR pointing to /card, a luxury digital business card pops up with 1-tap Save to Contacts (.vcf)." },
      { t: 7, end: 13, heading: "Step 2 · Driver Portal Strict Isolation", sub: "Assigned Rides Only", highlight: "Pickup • Flight • Google/Apple Maps • Progress", caption: "Drivers see ONLY their assigned rides and passenger phone/route—never other drivers' rides, private owner notes, revenue, or music bookings." },
      { t: 13, end: 19, heading: "Step 3 · Rider Portal & Live Lookup", sub: "https://shalomreserve.com/rider", highlight: "Quick Ref + Email Lookup OR Rider Account", caption: "Passengers can look up a trip with their reference and email or sign into their Rider Portal to view all bookings and downloadable invoices." },
      { t: 19, end: 24, heading: "Step 4 · Add to iPhone/Android Home Screen", sub: "Synchronized Mobile + Web PWA", highlight: "Live Auto-Sync Across Phone & Desktop", caption: "Tap Share → Add to Home Screen on iPhone or Android to run Shalom Reserve like a native mobile app synced in real time with the website." },
    ],
  },
];

let activeVideoIdx = 0;
let playingTimer = null;
let videoTime = 0;
let narrateEnabled = false;
let lastSpokenScene = -1;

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
          <div class="eyebrow">Guided Video Walkthroughs &bull; Interactive Training</div>
          <h1 class="hero-title" style="font-size:clamp(30px,4vw,46px);margin:0">Tutorial Videos &amp; Quick Start Guides</h1>
          <p style="margin:0;color:var(--ink-on-dark-muted);max-width:680px">Watch step-by-step animated tutorials covering black car booking, AI Concierge, the 4-instrument musician portfolio, CRM operations, and your QR business card.</p>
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
              <canvas id="tut-canvas" width="960" height="540" aria-label="Interactive Tutorial Video Player"></canvas>
              <div class="video-controls">
                <button type="button" class="btn btn-primary btn-sm" id="tut-play-btn">▶ Play</button>
                <input type="range" class="video-scrubber" id="tut-scrub" min="0" max="30" step="0.2" value="0" aria-label="Video timeline" />
                <span id="tut-time" style="font-size:12px;font-family:monospace;min-width:74px">0:00 / 0:28</span>
                <label class="row" style="font-size:12px;cursor:pointer;gap:5px">
                  <input type="checkbox" id="tut-narrate" /> Voiceover
                </label>
              </div>
              <div class="video-caption" id="tut-caption">Press Play to start the interactive walkthrough video.</div>
            </div>
            <div class="card row-between" id="tut-meta-card"></div>
          </div>

          <div class="stack-sm">
            <h2 style="margin:0 0 6px;font-family:var(--font-serif);font-size:24px">Tutorial Playlist (4 Videos)</h2>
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
  const narrateChk = document.getElementById("tut-narrate");

  const currentVideo = () => TUTORIAL_VIDEOS[activeVideoIdx];

  const drawFrame = () => {
    const v = currentVideo();
    const sIdx = Math.max(0, v.scenes.findIndex((sc) => videoTime >= sc.t && videoTime < sc.end));
    const scene = v.scenes[sIdx === -1 ? v.scenes.length - 1 : sIdx];
    const progress = Math.min(1, Math.max(0, (videoTime - scene.t) / Math.max(1, scene.end - scene.t)));

    // Background gradient
    const g = ctx.createLinearGradient(0, 0, 960, 540);
    g.addColorStop(0, "#0b0d11");
    g.addColorStop(0.6, "#151922");
    g.addColorStop(1, "#241d13");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 960, 540);

    // Subtle champagne spotlight
    const rg = ctx.createRadialGradient(780, 110, 20, 780, 110, 320);
    rg.addColorStop(0, "rgba(197,162,93,0.28)");
    rg.addColorStop(1, "rgba(197,162,93,0)");
    ctx.fillStyle = rg;
    ctx.fillRect(0, 0, 960, 540);

    // Top bar
    ctx.fillStyle = "rgba(255,255,255,0.06)";
    ctx.fillRect(42, 34, 876, 44);
    ctx.strokeStyle = "rgba(197,162,93,0.4)";
    ctx.lineWidth = 1;
    ctx.strokeRect(42, 34, 876, 44);
    ctx.fillStyle = "#dfbe78";
    ctx.font = "bold 14px -apple-system, sans-serif";
    ctx.fillText("SHALOM RESERVE & DANIEL CLERMOND  •  INTERACTIVE TUTORIAL", 62, 61);
    ctx.fillStyle = "#c2bcb0";
    ctx.font = "13px monospace";
    ctx.fillText(`SCENE ${sIdx + 1} / ${v.scenes.length}`, 810, 61);

    // Heading
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 34px Georgia, serif";
    ctx.fillText(scene.heading, 56, 162);

    ctx.fillStyle = "#dfbe78";
    ctx.font = "600 20px -apple-system, sans-serif";
    ctx.fillText(scene.sub, 56, 204);

    // Interactive Mockup Card
    const cardY = 236;
    ctx.fillStyle = "rgba(255,255,255,0.07)";
    ctx.fillRect(56, cardY, 848, 178);
    ctx.strokeStyle = "rgba(197,162,93,0.65)";
    ctx.lineWidth = 2;
    ctx.strokeRect(56, cardY, 848, 178);

    // Animated gold accent bar
    ctx.fillStyle = "#c5a25d";
    ctx.fillRect(56, cardY, 848 * progress, 5);

    ctx.fillStyle = "#f7f5f0";
    ctx.font = "bold 24px -apple-system, sans-serif";
    ctx.fillText(scene.highlight, 84, cardY + 76);

    // Scene step pills
    v.scenes.forEach((sc, i) => {
      const px = 84 + i * 200;
      ctx.fillStyle = i === sIdx ? "#c5a25d" : "rgba(255,255,255,0.12)";
      ctx.fillRect(px, cardY + 118, 184, 34);
      ctx.fillStyle = i === sIdx ? "#0d0f12" : "#d8d1c4";
      ctx.font = "bold 13px -apple-system, sans-serif";
      ctx.fillText(`Step ${i + 1}`, px + 14, cardY + 140);
    });

    // Bottom progress bar
    ctx.fillStyle = "rgba(255,255,255,0.12)";
    ctx.fillRect(56, 468, 848, 8);
    ctx.fillStyle = "#dfbe78";
    ctx.fillRect(56, 468, 848 * (videoTime / v.duration), 8);

    // Update UI controls & captions
    scrub.max = String(v.duration);
    scrub.value = String(videoTime.toFixed(1));
    const fmt = (sec) => `0:${String(Math.floor(sec)).padStart(2, "0")}`;
    timeEl.textContent = `${fmt(videoTime)} / ${v.durationLabel}`;
    capEl.textContent = scene.caption;

    if (narrateEnabled && playingTimer && sIdx !== lastSpokenScene && window.speechSynthesis) {
      lastSpokenScene = sIdx;
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(scene.caption);
      u.rate = 1.02;
      window.speechSynthesis.speak(u);
    }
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
      videoTime += 0.2;
      if (videoTime >= v.duration) {
        videoTime = v.duration;
        drawFrame();
        stopTutorialPlayer();
        playBtn.textContent = "↻ Replay";
        return;
      }
      drawFrame();
    }, 200);
    drawFrame();
  };

  playBtn.addEventListener("click", togglePlay);
  scrub.addEventListener("input", () => {
    videoTime = Number(scrub.value);
    lastSpokenScene = -1;
    drawFrame();
  });
  narrateChk.addEventListener("change", () => {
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
      renderMeta();
      drawFrame();
    });
  });

  renderMeta();
  drawFrame();
}
