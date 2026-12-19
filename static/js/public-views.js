import { api, badge, esc, formatInstrument, money, navigate, newIdempotencyKey, state, statusLabel, toast } from "./api.js?v=20261219c";
import { renderMobileDock } from "./widgets.js?v=20261219c";

const INSTRUMENT_PROFILES = [
  {
    code: "keyboards",
    num: "01",
    name: "Keyboards & Piano",
    shortName: "Keyboards",
    role: "Yamaha Montage • MOX8 • Piano & Synth",
    desc: "Rich harmonic voicings, lush pads, and lead synth work for luxury receptions, gospel/R&B live sets, weddings, and studio sessions.",
    tags: ["Yamaha Montage / MOX8", "Solo & Full Band", "Chart & Ear"],
    image: "/assets/daniel/daniel-keyboards.jpg",
    iconSvg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="2" y="5" width="20" height="14" rx="2"/><path d="M6 5v8M10 5v8M14 5v8M18 5v8"/></svg>`,
  },
  {
    code: "bass_guitar",
    num: "02",
    name: "Bass Guitar",
    shortName: "Bass Guitar",
    role: "Electric Bass • Groove • Band Anchor",
    desc: "Deep, locked-in low end and articulate fingerstyle or slap grooves built for live ensembles, touring substitutions, and tight studio tracking.",
    tags: ["4 & 5-String Electric", "Neo-Soul / Funk / Jazz", "MD Ready"],
    image: "/assets/daniel/daniel-bass-guitar.jpg",
    iconSvg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M19 5l-7 7"/><circle cx="8.5" cy="15.5" r="4.5"/><path d="M16 3l5 5"/></svg>`,
  },
  {
    code: "lead_guitar",
    num: "03",
    name: "Lead Guitar",
    shortName: "Lead Guitar",
    role: "Melodic Lead • Jazz / Soul / Contemporary",
    desc: "Expressive clean and driven guitar tones spanning smooth jazz, R&B, gospel, and modern pop—from intimate ceremony sets to concert stages.",
    tags: ["Electric & Hollow-Body", "Melodic Solos", "Rhythm & Looper"],
    image: "/assets/daniel/daniel-lead-guitar.jpg",
    iconSvg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M18.5 3.5l2 2-8.5 8.5"/><path d="M6 14a4 4 0 1 0 4 4l2-2-4-4-2 2z"/></svg>`,
  },
  {
    code: "drums",
    num: "04",
    name: "Drums & Percussion",
    shortName: "Drums",
    role: "Acoustic Kit • Hybrid Rig • Click-Tight Feel",
    desc: "Dynamic, pocket-first drumming with full musical sensitivity—equally comfortable driving high-energy receptions or locking to click tracks.",
    tags: ["Acoustic & Hybrid Kit", "Click / Tracks", "Live & Studio"],
    image: "/assets/daniel/daniel-drums.jpg",
    iconSvg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><ellipse cx="12" cy="9" rx="8" ry="3.5"/><path d="M4 9v6c0 1.9 3.6 3.5 8 3.5s8-1.6 8-3.5V9"/><path d="M7 4l5 5M17 4l-5 5"/></svg>`,
  },
];

export function renderPublicShell(activeRoute, innerHtml) {
  const s = state.bootstrap.settings;
  const activeSite = state.bootstrap.active_site || "car";
  const isMusicSite = activeSite === "music" || activeRoute === "/artist" || activeRoute === "/book-music";
  const isEmbed = new URLSearchParams(window.location.search).get("embed") === "1";
  if (isEmbed) {
    return `<main id="main-content">${innerHtml}</main>`;
  }
  const sampleBanner = s.is_sample_content
    ? `<div class="sample-banner"><strong>Sample Content Mode:</strong> Clearly labeled sample demo content is active.</div>`
    : "";

  const socials = s.social_links || {};
  const socialLinksHtml = Object.entries(socials)
    .filter(([, url]) => url)
    .map(([k, url]) => `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer" class="nav-link" style="padding:4px 8px;text-transform:capitalize">${esc(k)}</a>`)
    .join("");

  const brandTitle = isMusicSite ? s.artist_name : s.company_name;
  const brandSub = isMusicSite
    ? "Multi-Instrumentalist"
    : "Executive Black Car";
  const isCarNavActive = !isMusicSite && (activeRoute === "/" || activeRoute === "/book-ride");
  const isArtistNavActive = isMusicSite || activeRoute === "/artist" || activeRoute === "/book-music";
  const isLocalHost = ["127.0.0.1", "localhost"].includes(window.location.hostname);
  const carDomain = (s.black_car_domain || "shalomreserve.com").replace(/^https?:\/\//, "").replace(/\/+$/, "");
  const carHref = activeSite === "music" ? (isLocalHost ? "/?site=car" : `https://${carDomain}/`) : "/";
  const carNavAttr = activeSite === "music" && !isLocalHost ? "" : `data-nav="${esc(carHref)}"`;
  const musicHref = activeSite === "music" ? "/" : "/artist";

  return `
    ${sampleBanner}
    <header class="site-header">
      <div class="container site-header-inner">
        <a href="${activeSite === "music" ? "/" : "/"}" data-nav="/" class="brand-lockup" aria-label="${esc(brandTitle)} Home">
          <img src="${esc(s.logo_dark_url)}" alt="${esc(brandTitle)} Logo" />
          <div class="brand-lockup-text">
            <span class="brand-lockup-title">${esc(brandTitle)}</span>
            <span class="brand-lockup-sub">${esc(brandSub)}</span>
          </div>
        </a>
        <nav class="site-nav" aria-label="Primary Navigation">
          <a href="${esc(carHref)}" ${carNavAttr} class="nav-link ${isCarNavActive ? "active" : ""}">Black Car</a>
          <a href="${esc(musicHref)}" data-nav="${esc(musicHref)}" class="nav-link ${isArtistNavActive ? "active" : ""}">Daniel Clermond</a>
        </nav>
      </div>
    </header>
    <main id="main-content">${innerHtml}</main>
    <footer class="site-footer">
      <div class="container grid-3">
        <div>
          <img src="${esc(s.logo_dark_url)}" alt="${esc(brandTitle)}" style="height:48px;border-radius:6px;margin-bottom:10px" />
          <h3>${esc(isMusicSite ? s.artist_name : s.company_name)}</h3>
          <p style="font-size:14px;margin:0">${esc(isMusicSite ? s.tagline_music : s.tagline_car)}</p>
          <p style="font-size:13px;margin:6px 0 0">${esc(s.service_area)}</p>
        </div>
        <div>
          <h3>Navigation</h3>
          <div class="stack-sm" style="font-size:14px">
            <a href="${esc(carHref)}" ${carNavAttr} style="color:var(--gold-bright)">Black Car</a>
            <a href="${esc(musicHref)}" data-nav="${esc(musicHref)}" style="color:var(--gold-bright)">Daniel Clermond</a>
          </div>
        </div>
        <div>
          <h3>Contact &amp; Hours</h3>
          <div class="stack-sm" style="font-size:13px">
            <div><strong>Direct:</strong> ${esc(isMusicSite ? s.phone_music : s.phone_car)} &bull; ${esc(isMusicSite ? s.email_music : s.email_car)}</div>
            <div><strong>Hours:</strong> ${esc(s.business_hours)}</div>
            <div><strong>Time Zone:</strong> ${esc(s.timezone)}</div>
            <div class="row" style="margin-top:6px">${socialLinksHtml}</div>
          </div>
        </div>
      </div>
    </footer>
    ${renderMobileDock(activeRoute)}
  `;
}

// ==================== 1. PUBLIC HOME (BLACK CAR — RIDESHARE EXPERIENCE) ====================
export function renderHomePage() {
  const s = state.bootstrap.settings;
  const html = `
    <section class="hero-dark">
      <div class="container hero-grid">
        <div class="stack-md">
          <div>
            <div class="eyebrow">${esc(s.company_name)} &bull; Executive Ground Transport</div>
            <h1 class="hero-title" style="margin-bottom:14px">Private Black Car &amp; Executive Chauffeur Service</h1>
            <p class="hero-lead" style="margin-bottom:22px">Airport transfers, private rides, and hourly chauffeur service—punctual, discreet, and effortless to reserve from your phone with no account required.</p>
            <div class="row">
              <a href="/book-ride" data-nav="/book-ride" class="btn btn-primary btn-lg" id="hero-book-ride-btn">Book a Ride</a>
              <a href="tel:${esc(String(s.phone_car || "").replace(/[^0-9+]/g, ""))}" class="btn btn-outline-gold btn-lg">Call ${esc(s.phone_car)}</a>
            </div>
          </div>
          <dl class="hero-meta-strip">
            <div><dt>Service Area</dt><dd>${esc(s.service_area)}</dd></div>
            <div><dt>Reservation Flow</dt><dd>${s.instant_ride_confirmation ? "Instant Confirmation Active" : "Personal Review & Tailored Quote"}</dd></div>
            <div><dt>Flight Tracking</dt><dd>JFK, LGA &amp; EWR terminal pickup &amp; round-trip legs</dd></div>
          </dl>
        </div>

        <form class="rideshare-card stack-md" id="home-quick-ride-form">
          <div class="row-between">
            <div style="display:flex;align-items:center;gap:10px">
              <img src="${esc(s.logo_dark_url)}" alt="${esc(s.company_name)} Crest" style="height:40px;border-radius:6px" />
              <div>
                <div style="font-weight:700;font-size:15px;color:#fff">Where to?</div>
                <div style="font-size:12px;color:var(--gold)">Reserve your private black car</div>
              </div>
            </div>
            <span class="badge badge-warn">Executive Class</span>
          </div>

          <div class="rideshare-route">
            <div class="rideshare-input-row">
              <span class="rideshare-dot" aria-hidden="true"></span>
              <input class="rideshare-input" id="home-pickup" name="pickup_address" placeholder="Pickup address or airport (e.g., JFK Terminal 4)" aria-label="Pickup address" />
            </div>
            <div class="rideshare-input-row">
              <span class="rideshare-dot dest" aria-hidden="true"></span>
              <input class="rideshare-input" id="home-dropoff" name="dropoff_address" placeholder="Drop-off destination (e.g., Midtown Manhattan)" aria-label="Drop-off destination" />
            </div>
          </div>

          <input type="hidden" id="home-service-type" name="ride_service_type" value="airport_transfer" />
          <div class="rideshare-chip-row" role="radiogroup" aria-label="Choose ride service">
            <button type="button" class="rideshare-chip active" data-home-svc="airport_transfer"><span>Airport Transfer</span><span>&#9992;</span></button>
            <button type="button" class="rideshare-chip" data-home-svc="point_to_point"><span>Private Ride</span><span>&rarr;</span></button>
            <button type="button" class="rideshare-chip" data-home-svc="hourly_chauffeur"><span>Hourly Chauffeur</span><span>&#9201;</span></button>
            <button type="button" class="rideshare-chip" data-home-svc="event_transportation"><span>Event Car</span><span>&#9733;</span></button>
          </div>

          <button type="submit" class="btn btn-primary btn-lg" style="width:100%">Book a Ride &rarr;</button>
          <div style="font-size:12px;color:var(--ink-on-dark-muted);text-align:center">
            No account required &bull; Instant booking reference &amp; private status link
          </div>
        </form>
      </div>
    </section>

    <section class="section">
      <div class="container">
        <div class="row-between" style="margin-bottom:18px">
          <div>
            <h2 class="section-title">Chauffeured Black Car Services</h2>
            <p class="section-subtitle" style="margin:0">Tailored executive ground transportation with transparent quoting, flight tracking, and private status links.</p>
          </div>
          <a href="/book-ride" data-nav="/book-ride" class="btn btn-dark">Book a Ride</a>
        </div>
        <div class="grid-4">
          <article class="card stack-sm">
            <span class="badge badge-warn">Most Requested</span>
            <h3 style="margin:4px 0 0">Airport Transfers</h3>
            <p style="margin:0;font-size:14px;color:var(--ink-secondary)">Flight number &amp; terminal tracking, curbside or meet-and-greet pickup, one-way or round-trip.</p>
            <a href="/book-ride?service=airport_transfer" data-nav="/book-ride?service=airport_transfer" style="font-weight:600;font-size:14px;margin-top:auto">Book Airport Transfer &rarr;</a>
          </article>
          <article class="card stack-sm">
            <span class="badge badge-neutral">Direct</span>
            <h3 style="margin:4px 0 0">Point-to-Point</h3>
            <p style="margin:0;font-size:14px;color:var(--ink-secondary)">Direct private transfers between offices, hotels, residences, and regional venues with optional stops.</p>
            <a href="/book-ride?service=point_to_point" data-nav="/book-ride?service=point_to_point" style="font-weight:600;font-size:14px;margin-top:auto">Book Private Ride &rarr;</a>
          </article>
          <article class="card stack-sm">
            <span class="badge badge-info">Flexible</span>
            <h3 style="margin:4px 0 0">Hourly Chauffeur</h3>
            <p style="margin:0;font-size:14px;color:var(--ink-secondary)">Dedicated chauffeur on standby for executive roadshows, multi-stop itineraries, and VIP evenings.</p>
            <a href="/book-ride?service=hourly_chauffeur" data-nav="/book-ride?service=hourly_chauffeur" style="font-weight:600;font-size:14px;margin-top:auto">Book Hourly Chauffeur &rarr;</a>
          </article>
          <article class="card stack-sm">
            <span class="badge badge-ok">Special Occasions</span>
            <h3 style="margin:4px 0 0">Event Transportation</h3>
            <p style="margin:0;font-size:14px;color:var(--ink-secondary)">Galas, weddings, concerts, and corporate hospitality with coordinated arrival and return timing.</p>
            <a href="/book-ride?service=event_transportation" data-nav="/book-ride?service=event_transportation" style="font-weight:600;font-size:14px;margin-top:auto">Book Event Car &rarr;</a>
          </article>
        </div>
      </div>
    </section>
  `;
  return renderPublicShell("/", html);
}

export function bindHomeEvents() {
  const form = document.getElementById("home-quick-ride-form");
  if (!form) return;
  const svcInput = document.getElementById("home-service-type");
  form.querySelectorAll("[data-home-svc]").forEach((btn) => {
    btn.addEventListener("click", () => {
      form.querySelectorAll("[data-home-svc]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      svcInput.value = btn.getAttribute("data-home-svc");
    });
  });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const svc = svcInput.value || "airport_transfer";
    const pickup = (document.getElementById("home-pickup")?.value || "").trim();
    const dropoff = (document.getElementById("home-dropoff")?.value || "").trim();
    if (pickup || dropoff) {
      state.prefillRide = {
        ride_service_type: svc,
        pickup_address: pickup,
        dropoff_address: dropoff,
      };
    }
    navigate(`/book-ride?service=${encodeURIComponent(svc)}`);
  });
}

// ==================== 2. RIDE BOOKING FORM ====================
export function renderRideBookingPage() {
  const s = state.bootstrap.settings;
  const params = new URLSearchParams(window.location.search);
  const initialService = params.get("service") || "airport_transfer";
  const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);

  const html = `
    <section class="section">
      <div class="container-narrow stack-lg">
        <div>
          <div class="eyebrow" style="color:var(--gold-deep)">${esc(s.company_name)} &bull; Chauffeur Request</div>
          <h1 class="section-title">Book a Black Car Ride</h1>
          <p class="section-subtitle" style="margin-bottom:0">
            No account required. ${s.instant_ride_confirmation
              ? "Instant confirmation is currently enabled when slots are open."
              : "Submit your itinerary and our owner-operator will review availability and send a tailored quote."}
          </p>
        </div>

        <div id="ride-booking-result"></div>

        <form id="ride-booking-form" class="card stack-lg" novalidate>
          <input type="hidden" name="idempotency_key" value="${esc(newIdempotencyKey())}" />
          <input type="hidden" name="ride_service_type" id="ride_service_type" value="${esc(initialService)}" />
          <input type="hidden" name="trip_type" id="trip_type" value="one_way" />

          <div class="stack-sm">
            <label style="font-size:13px;font-weight:700">1. Service Type</label>
            <div class="pill-group" role="radiogroup" aria-label="Ride Service Type">
              ${[
                ["airport_transfer", "Airport Transfer"],
                ["point_to_point", "Point-to-Point"],
                ["hourly_chauffeur", "Hourly Chauffeur"],
                ["event_transportation", "Event Transportation"],
              ].map(([val, lbl]) => `
                <button type="button" class="pill-option ${initialService === val ? "active" : ""}" data-service-pill="${val}">${lbl}</button>
              `).join("")}
            </div>
          </div>

          <div class="stack-sm">
            <label style="font-size:13px;font-weight:700">2. Trip Format</label>
            <div class="pill-group" role="radiogroup" aria-label="Trip Format">
              <button type="button" class="pill-option active" data-trip-pill="one_way">One-Way</button>
              <button type="button" class="pill-option" data-trip-pill="round_trip">Round-Trip (Two Timed Legs)</button>
            </div>
          </div>

          <div class="form-grid">
            <div class="field full">
              <label for="pickup_address">Pickup Address / Airport *</label>
              <input class="input" id="pickup_address" name="pickup_address" required placeholder="e.g., JFK International Airport or 432 Park Ave, New York, NY" />
            </div>
            <div class="field full">
              <label for="dropoff_address">Drop-off Address *</label>
              <input class="input" id="dropoff_address" name="dropoff_address" required placeholder="e.g., The Plaza Hotel, New York, NY" />
            </div>

            <div class="field full" id="airport-fields" style="display:${initialService === "airport_transfer" ? "grid" : "none"};grid-template-columns:1fr 1fr;gap:14px">
              <div class="field">
                <label for="flight_number">Flight Number *</label>
                <input class="input" id="flight_number" name="flight_number" placeholder="e.g., DL 412 or AA 108" />
              </div>
              <div class="field">
                <label for="airport_terminal">Terminal / Arrival Gate</label>
                <input class="input" id="airport_terminal" name="airport_terminal" placeholder="e.g., Terminal 4" />
              </div>
            </div>

            <div class="field">
              <label for="pickup_date">Pickup Date (${esc(s.timezone)}) *</label>
              <input class="input" type="date" id="pickup_date" name="pickup_date" value="${tomorrow}" required />
            </div>
            <div class="field">
              <label for="pickup_time">Pickup Time *</label>
              <input class="input" type="time" id="pickup_time" name="pickup_time" value="10:00" required />
            </div>

            <div class="field full" id="return-fields" style="display:none;grid-template-columns:1fr 1fr;gap:14px;padding:14px;background:var(--gold-tint);border-radius:10px">
              <div class="field">
                <label for="return_date">Return Date *</label>
                <input class="input" type="date" id="return_date" name="return_date" value="${tomorrow}" />
              </div>
              <div class="field">
                <label for="return_time">Return Pickup Time *</label>
                <input class="input" type="time" id="return_time" name="return_time" value="16:00" />
              </div>
            </div>

            <div class="field">
              <label for="passengers">Passengers *</label>
              <input class="input" type="number" min="1" max="20" id="passengers" name="passengers" value="1" required />
            </div>
            <div class="field">
              <label for="luggage">Luggage Pieces</label>
              <input class="input" type="number" min="0" max="30" id="luggage" name="luggage" value="1" />
            </div>

            <div class="field full">
              <label for="stops">Optional Stops (one address per line)</label>
              <textarea class="textarea" id="stops" name="stops" placeholder="Optional intermediate stop(s)"></textarea>
            </div>
            <div class="field full">
              <label for="special_instructions">Special Instructions</label>
              <textarea class="textarea" id="special_instructions" name="special_instructions" placeholder="Child seat, meet-and-greet sign name, preferred beverage, quiet ride, etc."></textarea>
            </div>
          </div>

          <hr style="border:none;border-top:1px solid var(--border-light);margin:4px 0" />
          <div class="form-grid">
            <div class="field">
              <label for="customer_name">Full Name *</label>
              <input class="input" id="customer_name" name="customer_name" required placeholder="Your full name" />
            </div>
            <div class="field">
              <label for="customer_phone">Mobile Phone *</label>
              <input class="input" type="tel" id="customer_phone" name="customer_phone" required placeholder="(555) 123-4567" />
            </div>
            <div class="field full">
              <label for="customer_email">Email Address *</label>
              <input class="input" type="email" id="customer_email" name="customer_email" required placeholder="you@example.com" />
              <span class="hint">We will send your booking reference and secure quote link to this email.</span>
            </div>
          </div>

          <div class="row-between">
            <a href="/" data-nav="/" style="font-size:14px">&larr; Back to Black Car</a>
            <button type="submit" class="btn btn-primary btn-lg" id="ride-submit-btn">Book a Ride</button>
          </div>
        </form>
      </div>
    </section>
  `;
  return renderPublicShell("/book-ride", html);
}

export function bindRideBookingEvents() {
  const form = document.getElementById("ride-booking-form");
  if (!form) return;

  const serviceInput = document.getElementById("ride_service_type");
  const tripInput = document.getElementById("trip_type");
  const airportFields = document.getElementById("airport-fields");
  const returnFields = document.getElementById("return-fields");

  form.querySelectorAll("[data-service-pill]").forEach((btn) => {
    btn.addEventListener("click", () => {
      form.querySelectorAll("[data-service-pill]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const v = btn.getAttribute("data-service-pill");
      serviceInput.value = v;
      airportFields.style.display = v === "airport_transfer" ? "grid" : "none";
    });
  });

  form.querySelectorAll("[data-trip-pill]").forEach((btn) => {
    btn.addEventListener("click", () => {
      form.querySelectorAll("[data-trip-pill]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const v = btn.getAttribute("data-trip-pill");
      tripInput.value = v;
      returnFields.style.display = v === "round_trip" ? "grid" : "none";
    });
  });

  // Apply AI Booking Concierge prefill if present
  if (state.prefillRide) {
    const pf = state.prefillRide;
    state.prefillRide = null;
    if (pf.ride_service_type) {
      form.querySelector(`[data-service-pill="${pf.ride_service_type}"]`)?.click();
    }
    if (pf.trip_type) {
      form.querySelector(`[data-trip-pill="${pf.trip_type}"]`)?.click();
    }
    if (pf.pickup_address) document.getElementById("pickup_address").value = pf.pickup_address;
    if (pf.dropoff_address) document.getElementById("dropoff_address").value = pf.dropoff_address;
    if (pf.flight_number) document.getElementById("flight_number").value = pf.flight_number;
    if (pf.airport_terminal) document.getElementById("airport_terminal").value = pf.airport_terminal;
    if (pf.date) document.getElementById("pickup_date").value = pf.date;
    if (pf.time) document.getElementById("pickup_time").value = pf.time;
    if (pf.passengers) document.getElementById("passengers").value = pf.passengers;
    if (pf.luggage !== undefined) document.getElementById("luggage").value = pf.luggage;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const submitBtn = document.getElementById("ride-submit-btn");
    const resultEl = document.getElementById("ride-booking-result");
    const fd = new FormData(form);
    const payload = Object.fromEntries(fd.entries());
    payload.passengers = Number(payload.passengers || 1);
    payload.luggage = Number(payload.luggage || 0);

    submitBtn.disabled = true;
    submitBtn.textContent = "Submitting Request...";
    resultEl.innerHTML = "";
    try {
      const res = await api("/api/public/rides", { method: "POST", body: payload });
      const fullPortal = `${window.location.origin}${res.portal_url}`;
      resultEl.innerHTML = `
        <div class="card card-champagne stack-md" role="alert">
          <div class="row-between">
            <div>
              <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.1em;font-weight:700;color:var(--gold-deep)">Booking Reference</div>
              <div style="font-size:28px;font-family:var(--font-serif);font-weight:700">${esc(res.reference_code)}</div>
            </div>
            ${badge(res.status)}
          </div>
          <p style="margin:0">${esc(res.next_steps)}</p>
          <div class="stack-sm">
            <div style="font-size:13px;font-weight:700">Your Secure Booking &amp; Quote Link:</div>
            <div class="row">
              <a href="${esc(res.portal_url)}" data-nav="${esc(res.portal_url)}" class="btn btn-dark">Open Secure Booking Status Page</a>
              <button type="button" class="btn btn-outline btn-sm" id="copy-ride-link">Copy Link</button>
            </div>
            <code style="font-size:12px;word-break:break-all;color:var(--ink-secondary)">${esc(fullPortal)}</code>
          </div>
        </div>
      `;
      document.getElementById("copy-ride-link")?.addEventListener("click", () => {
        navigator.clipboard?.writeText(fullPortal);
        toast("Secure booking link copied!", "success");
      });
      form.style.display = "none";
      window.scrollTo({ top: 0, behavior: "smooth" });
      toast(`Ride request ${res.reference_code} received!`, "success");
    } catch (err) {
      resultEl.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
      submitBtn.disabled = false;
      submitBtn.textContent = "Book a Ride";
    }
  });
}

// ==================== 3. ARTIST PORTFOLIO / EPK ====================
export function renderArtistPortfolioPage() {
  const s = state.bootstrap.settings;
  const items = state.bootstrap.portfolio || [];
  const params = new URLSearchParams(window.location.search);
  const activeInst = params.get("instrument") || "all";

  const instruments = [
    ["all", "All Showcase"],
    ["keyboards", "Keyboards"],
    ["bass_guitar", "Bass Guitar"],
    ["lead_guitar", "Lead Guitar"],
    ["drums", "Drums"],
    ["press", "Press Photos"],
  ];

  const filtered = activeInst === "all" ? items : items.filter((i) => i.instrument === activeInst);
  const cardsHtml = filtered.length
    ? filtered.map((item) => {
        const mediaVisual =
          item.media_type === "video" && item.media_url.includes("embed")
            ? `<div class="media-thumb"><iframe src="${esc(item.media_url)}" title="${esc(item.title)}" allowfullscreen loading="lazy"></iframe></div>`
            : item.media_type === "video"
            ? `<div class="media-thumb"><video controls preload="metadata" poster="${esc(item.thumbnail_url || "")}" style="width:100%;height:100%"><source src="${esc(item.media_url)}" /></video></div>`
            : `<div class="media-thumb"><img src="${esc(item.thumbnail_url || item.media_url)}" alt="${esc(item.title)}" /></div>`;

        const audioPlayer =
          item.media_type === "audio"
            ? `<audio controls preload="none" aria-label="Play ${esc(item.title)}"><source src="${esc(item.media_url)}" /></audio>`
            : "";

        const bookInst = item.instrument === "press" ? "multi_instrument" : item.instrument;
        return `
          <article class="media-card">
            ${mediaVisual}
            <div class="media-body">
              <div class="row-between">
                <span class="badge badge-music">${esc(formatInstrument(item.instrument))}</span>
                <span style="font-size:12px;color:var(--ink-muted)">${esc(item.duration_label || item.media_type)}</span>
              </div>
              <h3 style="margin:2px 0 0;font-size:18px">${esc(item.title)}</h3>
              ${item.subtitle ? `<div style="font-size:13px;font-weight:600;color:var(--gold-deep)">${esc(item.subtitle)}</div>` : ""}
              <p style="margin:0;font-size:14px;color:var(--ink-secondary)">${esc(item.description)}</p>
              ${audioPlayer}
              <div class="row-between" style="margin-top:auto;padding-top:10px;border-top:1px solid #f0ebe0">
                <span style="font-size:12px;color:var(--ink-muted)">${esc(item.venue_or_context || "")}</span>
                <a href="/book-music?instrument=${esc(bookInst)}" data-nav="/book-music?instrument=${esc(bookInst)}" class="btn btn-sm btn-dark">Book for ${esc(formatInstrument(bookInst).split(" ")[0])}</a>
              </div>
            </div>
          </article>
        `;
      }).join("")
    : `<div class="card"><p style="margin:0;color:var(--ink-secondary)">No public clips in this category yet. The artist can publish clips anytime in the CRM Portfolio Editor.</p></div>`;

  const instrumentShowcaseHtml = INSTRUMENT_PROFILES.map((inst) => {
    const instClips = items.filter((i) => i.instrument === inst.code);
    const firstAudio = instClips.find((i) => i.media_type === "audio");
    return `
      <article class="instrument-card">
        <div class="instrument-card-visual">
          <img src="${esc(inst.image)}" alt="${esc(inst.name)}" />
          <span class="instrument-card-num">${esc(inst.num)}</span>
        </div>
        <div class="instrument-card-body">
          <div class="instrument-card-role">${esc(inst.role)}</div>
          <h3 class="instrument-card-title">${esc(inst.name)}</h3>
          <p class="instrument-card-desc">${esc(inst.desc)}</p>
          <div class="instrument-tag-row">
            ${inst.tags.map((t) => `<span class="instrument-tag">${esc(t)}</span>`).join("")}
          </div>
          ${firstAudio ? `
            <div style="margin-top:4px">
              <div style="font-size:11px;color:var(--gold-bright);margin-bottom:4px;font-weight:600">Preview: ${esc(firstAudio.title)}</div>
              <audio controls preload="none" aria-label="Audition ${esc(inst.name)}"><source src="${esc(firstAudio.media_url)}" /></audio>
            </div>
          ` : ""}
          <div class="row-between" style="margin-top:auto;padding-top:12px;border-top:1px solid rgba(197,162,93,0.18)">
            <a href="/artist?instrument=${esc(inst.code)}#media-library" data-nav="/artist?instrument=${esc(inst.code)}" style="font-size:12.5px;color:var(--gold-bright);font-weight:600">${instClips.length} ${instClips.length === 1 ? "Clip" : "Clips"} &darr;</a>
            <a href="/book-music?instrument=${esc(inst.code)}" data-nav="/book-music?instrument=${esc(inst.code)}" class="btn btn-primary btn-sm">Book ${esc(inst.shortName)}</a>
          </div>
        </div>
      </article>
    `;
  }).join("");

  const html = `
    <section class="hero-artist">
      <div class="container hero-grid">
        <div class="stack-md">
          <div class="eyebrow">Multi-Instrumentalist &bull; Keyboards &bull; Bass &bull; Guitar &bull; Drums</div>
          <h1 class="hero-title" style="margin-bottom:4px">${esc(s.artist_name)}</h1>
          <p style="margin:0;font-size:18px;color:var(--gold-bright);font-weight:600">Live performances, studio sessions, and private events</p>
          <p style="margin:0;color:var(--ink-on-dark-muted)">${esc(s.epk_bio)}</p>
          <div class="row" style="gap:8px">
            ${INSTRUMENT_PROFILES.map((inst) => `
              <a href="/book-music?instrument=${esc(inst.code)}" data-nav="/book-music?instrument=${esc(inst.code)}" class="instrument-tag" style="padding:6px 12px;font-size:12.5px;font-weight:600;text-decoration:none;display:inline-flex;align-items:center;gap:6px">
                ${inst.iconSvg} ${esc(inst.shortName)}
              </a>
            `).join("")}
          </div>
          <div class="row">
            <a href="/book-music" data-nav="/book-music" class="btn btn-primary btn-lg" id="artist-book-session-btn">Book a Session</a>
          </div>
          <div style="font-size:13px;color:var(--ink-on-dark-muted)">
            <strong>Base:</strong> ${esc(s.epk_location)} &bull; <strong>Direct:</strong> ${esc(s.phone_music)}
          </div>
        </div>
        <div class="artist-photo-frame">
          <img src="${esc(s.epk_press_photo_url)}" alt="${esc(s.artist_name)} Press Portrait" />
        </div>
      </div>
    </section>

    <section class="section-dark" style="padding-top:52px;padding-bottom:56px;border-bottom:1px solid var(--border-dark)">
      <div class="container stack-lg">
        <div class="row-between">
          <div>
            <div class="eyebrow">Four Instruments &bull; One Dedicated Professional</div>
            <h2 class="section-title" style="color:#fff">Instruments Available for Booking</h2>
            <p class="section-subtitle" style="margin:0">Live performances, studio sessions, and private events across keyboards, bass guitar, lead guitar, and drums.</p>
          </div>
          <a href="/book-music" data-nav="/book-music" class="btn btn-outline-gold">Book a Session</a>
        </div>
        <div class="instrument-showcase-grid">${instrumentShowcaseHtml}</div>
      </div>
    </section>

    <section class="section" id="media-library">
      <div class="container stack-lg">
        <div class="row-between">
          <div>
            <h2 class="section-title">Performance Reels, Audio Samples &amp; Press Kit</h2>
            <p class="section-subtitle" style="margin:0">Audition recordings, live clips, and press imagery across keyboards, bass guitar, lead guitar, and drums.</p>
          </div>
          <a href="/book-music" data-nav="/book-music" class="btn btn-dark">Book a Session</a>
        </div>

        <div class="pill-group" role="tablist" aria-label="Filter Portfolio by Instrument">
          ${instruments.map(([code, label]) => `
            <a href="/artist?instrument=${code}" data-nav="/artist?instrument=${code}" class="pill-option ${activeInst === code ? "active" : ""}" style="text-decoration:none;display:inline-flex;align-items:center">${label}</a>
          `).join("")}
        </div>

        <div class="grid-3">${cardsHtml}</div>

        <div class="grid-2" style="margin-top:12px">
          <div class="card stack-sm">
            <h3 style="margin:0;font-family:var(--font-serif);font-size:24px">Engagements Supported</h3>
            <div class="pill-group">
              <span class="badge badge-neutral">Live Performances</span>
              <span class="badge badge-neutral">Band Substitutions</span>
              <span class="badge badge-neutral">Studio Sessions</span>
              <span class="badge badge-neutral">Rehearsals</span>
              <span class="badge badge-neutral">Weddings</span>
              <span class="badge badge-neutral">Private &amp; Corporate Events</span>
            </div>
            <p style="margin:8px 0 0;font-size:14px;color:var(--ink-secondary)">Every confirmed engagement is scheduled with realistic travel, load-in, setup, soundcheck, and load-out buffers so call times are always respected.</p>
          </div>
          <div class="card stack-sm">
            <h3 style="margin:0;font-family:var(--font-serif);font-size:24px">Technical &amp; Backline Summary</h3>
            <p style="margin:0;font-size:14px;color:var(--ink-secondary)">${esc(s.epk_stage_rider_summary)}</p>
          </div>
        </div>
      </div>
    </section>
  `;
  return renderPublicShell("/artist", html);
}

// ==================== 4. MUSIC BOOKING FORM ====================
export function renderMusicBookingPage() {
  const s = state.bootstrap.settings;
  const params = new URLSearchParams(window.location.search);
  const initialInst = params.get("instrument") || "bass_guitar";
  const nextWeek = new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 10);

  const pickerOptions = [
    ...INSTRUMENT_PROFILES.map((i) => ({
      code: i.code,
      name: i.name,
      sub: i.role.split("•")[0].trim(),
      iconSvg: i.iconSvg,
    })),
    {
      code: "multi_instrument",
      name: "Multi-Instrument / MD",
      sub: "2+ Instruments / Direction",
      iconSvg: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>`,
    },
  ];

  const html = `
    <section class="hero-artist" style="padding:36px 0 42px">
      <div class="container-narrow stack-sm">
        <div class="eyebrow">${esc(s.artist_name)} &bull; Multi-Instrumentalist Booking</div>
        <h1 class="hero-title" style="font-size:clamp(30px,4vw,44px);margin:0">Book a Session</h1>
        <p style="margin:4px 0 0;color:var(--gold-bright);font-weight:600;font-size:16px">Live performances, studio sessions, and private events</p>
        <p style="margin:0;color:var(--ink-on-dark-muted);font-size:15px">
          Available on <strong>Keyboards &amp; Piano</strong>, <strong>Bass Guitar</strong>, <strong>Lead Guitar</strong>, and <strong>Drums &amp; Percussion</strong> — submit your date and details with no account required.
        </p>
      </div>
    </section>

    <section class="section" style="padding-top:32px">
      <div class="container-narrow stack-lg">
        <div id="music-booking-result"></div>

        <form id="music-booking-form" class="card stack-lg" novalidate>
          <input type="hidden" name="idempotency_key" value="${esc(newIdempotencyKey())}" />

          <div class="stack-sm">
            <label style="font-size:13px;font-weight:700">1. Select Instrument Needed *</label>
            <div class="instrument-picker-grid" role="radiogroup" aria-label="Select Instrument Requested">
              ${pickerOptions.map((opt) => `
                <button type="button" class="instrument-pick-btn ${initialInst === opt.code ? "active" : ""}" data-inst-pick="${esc(opt.code)}" aria-pressed="${initialInst === opt.code ? "true" : "false"}">
                  <span class="pick-icon">${opt.iconSvg}</span>
                  <span class="pick-name">${esc(opt.name)}</span>
                  <span class="pick-sub">${esc(opt.sub)}</span>
                </button>
              `).join("")}
            </div>
          </div>

          <div class="form-grid">
            <div class="field">
              <label for="instrument_requested">Instrument Confirmed in Request *</label>
              <select class="select" id="instrument_requested" name="instrument_requested" required>
                <option value="keyboards" ${initialInst === "keyboards" ? "selected" : ""}>Keyboards / Piano</option>
                <option value="bass_guitar" ${initialInst === "bass_guitar" ? "selected" : ""}>Bass Guitar</option>
                <option value="lead_guitar" ${initialInst === "lead_guitar" ? "selected" : ""}>Lead Guitar</option>
                <option value="drums" ${initialInst === "drums" ? "selected" : ""}>Drums / Percussion</option>
                <option value="multi_instrument" ${initialInst === "multi_instrument" ? "selected" : ""}>Multi-Instrumentalist / Musical Director</option>
              </select>
            </div>
            <div class="field">
              <label for="music_event_type">Event Type *</label>
              <select class="select" id="music_event_type" name="music_event_type" required>
                <option value="live_performance">Live Performance</option>
                <option value="band_substitution">Band Substitution</option>
                <option value="studio_session">Studio Session</option>
                <option value="rehearsal">Rehearsal</option>
                <option value="wedding">Wedding</option>
                <option value="private_corporate">Private or Corporate Event</option>
              </select>
            </div>

            <div class="field">
              <label for="event_date">Event Date (${esc(s.timezone)}) *</label>
              <input class="input" type="date" id="event_date" name="event_date" value="${nextWeek}" required />
            </div>
            <div class="field" style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
              <div class="field">
                <label for="start_time">Start Time *</label>
                <input class="input" type="time" id="start_time" name="start_time" value="18:00" required />
              </div>
              <div class="field">
                <label for="end_time">End Time *</label>
                <input class="input" type="time" id="end_time" name="end_time" value="21:00" required />
              </div>
            </div>

            <div class="field">
              <label for="venue_name">Venue Name *</label>
              <input class="input" id="venue_name" name="venue_name" required placeholder="e.g., Blue Note Ballroom or Studio B" />
            </div>
            <div class="field">
              <label for="venue_address">Venue Address</label>
              <input class="input" id="venue_address" name="venue_address" placeholder="Street, City, State" />
            </div>

            <div class="field">
              <label for="music_style">Music Style / Genre</label>
              <input class="input" id="music_style" name="music_style" placeholder="e.g., Neo-Soul, Jazz, Gospel, Top 40, R&B" />
            </div>
            <div class="field">
              <label for="budget_range">Estimated Budget Range</label>
              <select class="select" id="budget_range" name="budget_range">
                <option value="$300 - $600">$300 – $600</option>
                <option value="$600 - $1,000" selected>$600 – $1,000</option>
                <option value="$1,000 - $2,000">$1,000 – $2,000</option>
                <option value="$2,000+">$2,000+</option>
                <option value="Flexible / Please Quote">Flexible / Please Quote</option>
              </select>
            </div>

            <div class="field full">
              <label for="production_backline_notes">Production, Backline &amp; Chart Requirements</label>
              <textarea class="textarea" id="production_backline_notes" name="production_backline_notes" placeholder="PA/monitors available, amp/kit backline provided, dress code, charts or setlist notes..."></textarea>
            </div>
          </div>

          <hr style="border:none;border-top:1px solid var(--border-light);margin:4px 0" />
          <div class="form-grid">
            <div class="field">
              <label for="customer_name">Organizer Name *</label>
              <input class="input" id="customer_name" name="customer_name" required placeholder="Your full name" />
            </div>
            <div class="field">
              <label for="company_or_venue">Organization / Band / Planner</label>
              <input class="input" id="company_or_venue" name="company_or_venue" placeholder="Optional company or band name" />
            </div>
            <div class="field">
              <label for="customer_email">Email Address *</label>
              <input class="input" type="email" id="customer_email" name="customer_email" required placeholder="organizer@example.com" />
            </div>
            <div class="field">
              <label for="customer_phone">Phone Number *</label>
              <input class="input" type="tel" id="customer_phone" name="customer_phone" required placeholder="(555) 123-4567" />
            </div>
          </div>

          <div class="row-between">
            <a href="/artist" data-nav="/artist" style="font-size:14px">&larr; Back to Daniel Clermond</a>
            <button type="submit" class="btn btn-primary btn-lg" id="music-submit-btn">Book a Session</button>
          </div>
        </form>
      </div>
    </section>
  `;
  return renderPublicShell("/book-music", html);
}

export function bindMusicBookingEvents() {
  const form = document.getElementById("music-booking-form");
  if (!form) return;

  const instSelect = document.getElementById("instrument_requested");
  const syncPickButtons = (val) => {
    form.querySelectorAll("[data-inst-pick]").forEach((btn) => {
      const active = btn.getAttribute("data-inst-pick") === val;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
  };
  form.querySelectorAll("[data-inst-pick]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const val = btn.getAttribute("data-inst-pick");
      if (instSelect) instSelect.value = val;
      syncPickButtons(val);
    });
  });
  instSelect?.addEventListener("change", () => syncPickButtons(instSelect.value));

  // Apply AI Booking Concierge prefill if present
  if (state.prefillMusic) {
    const pf = state.prefillMusic;
    state.prefillMusic = null;
    if (pf.instrument_requested && instSelect) {
      instSelect.value = pf.instrument_requested;
      syncPickButtons(pf.instrument_requested);
    }
    if (pf.music_event_type) document.getElementById("music_event_type").value = pf.music_event_type;
    if (pf.venue_name) document.getElementById("venue_name").value = pf.venue_name;
    if (pf.date) document.getElementById("event_date").value = pf.date;
    if (pf.time) document.getElementById("start_time").value = pf.time;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const submitBtn = document.getElementById("music-submit-btn");
    const resultEl = document.getElementById("music-booking-result");
    const payload = Object.fromEntries(new FormData(form).entries());

    submitBtn.disabled = true;
    submitBtn.textContent = "Submitting Inquiry...";
    resultEl.innerHTML = "";
    try {
      const res = await api("/api/public/music", { method: "POST", body: payload });
      const fullPortal = `${window.location.origin}${res.portal_url}`;
      resultEl.innerHTML = `
        <div class="card card-champagne stack-md" role="alert">
          <div class="row-between">
            <div>
              <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.1em;font-weight:700;color:var(--gold-deep)">Music Booking Reference</div>
              <div style="font-size:28px;font-family:var(--font-serif);font-weight:700">${esc(res.reference_code)}</div>
            </div>
            ${badge(res.status)}
          </div>
          <p style="margin:0">${esc(res.next_steps)}</p>
          <div class="row">
            <a href="${esc(res.portal_url)}" data-nav="${esc(res.portal_url)}" class="btn btn-dark">Open Secure Inquiry Status Page</a>
            <button type="button" class="btn btn-outline btn-sm" id="copy-music-link">Copy Link</button>
          </div>
          <code style="font-size:12px;word-break:break-all;color:var(--ink-secondary)">${esc(fullPortal)}</code>
        </div>
      `;
      document.getElementById("copy-music-link")?.addEventListener("click", () => {
        navigator.clipboard?.writeText(fullPortal);
        toast("Secure inquiry link copied!", "success");
      });
      form.style.display = "none";
      window.scrollTo({ top: 0, behavior: "smooth" });
      toast(`Music inquiry ${res.reference_code} received!`, "success");
    } catch (err) {
      resultEl.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
      submitBtn.disabled = false;
      submitBtn.textContent = "Book a Session";
    }
  });
}

// ==================== 5. CUSTOMER SECURE PORTAL (/booking/:token) ====================
export async function renderCustomerPortalPage(token) {
  try {
    const b = await api(`/api/public/booking/${encodeURIComponent(token)}`);
    const isRide = b.booking_type === "ride";
    const itemsHtml = (b.line_items || []).length
      ? `<table class="table">
          <thead><tr><th>Item</th><th>Category</th><th style="text-align:right">Qty</th><th style="text-align:right">Total</th></tr></thead>
          <tbody>
            ${b.line_items.map((it) => `
              <tr>
                <td>${esc(it.description)}</td>
                <td style="text-transform:capitalize">${esc(it.category)}</td>
                <td style="text-align:right">${esc(it.quantity)}</td>
                <td style="text-align:right"><strong>${money(it.total_cents)}</strong></td>
              </tr>
            `).join("")}
          </tbody>
        </table>`
      : `<p style="margin:0;color:var(--ink-secondary);font-size:14px">Your custom quote is currently being prepared. Check back here once notified.</p>`;

    const legsHtml = (b.legs || []).map((l) => `
      <div class="card" style="padding:14px">
        <div class="row-between">
          <strong>${esc(statusLabel(l.leg_type).toUpperCase())}</strong>
          <span>${esc(l.start_local)}</span>
        </div>
        <div style="font-size:14px;color:var(--ink-secondary);margin-top:4px">
          ${isRide ? `${esc(l.pickup_address)} &rarr; ${esc(l.dropoff_address)}` : `${esc(b.venue_name)} (${esc(b.venue_address)})`}
        </div>
      </div>
    `).join("");

    const paymentArea = b.balance_due_cents > 0
      ? (b.stripe_connected
          ? `<button type="button" class="btn btn-primary" id="customer-stripe-pay" data-token="${esc(token)}">Pay Now via Stripe Checkout (${money(b.deposit_cents > 0 && b.amount_paid_cents === 0 ? b.deposit_cents : b.balance_due_cents)})</button>`
          : `<div class="alert alert-info"><strong>Online Card Checkout Not Yet Connected:</strong> Stripe credentials are not configured yet. Please coordinate payment directly with ${esc(b.brand.company_name)} (${esc(b.brand.phone)} &bull; ${esc(b.brand.email)}). Your payment status will update here once recorded.</div>`)
      : (b.total_cents > 0 ? `<div class="alert alert-ok">Paid in full. Thank you!</div>` : "");

    const liveTrack = b.driver_live_tracking_enabled
      ? `<div class="alert alert-ok"><strong>Active Ride Live Location Shared:</strong> Lat ${esc(b.driver_last_lat)}, Lng ${esc(b.driver_last_lng)} (updated ${esc(b.driver_last_ping_at)})</div>`
      : "";

    const body = `
      <section class="section">
        <div class="container-narrow stack-lg">
          <div class="card stack-md">
            <div class="row-between">
              <div>
                <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.1em;color:var(--gold-deep);font-weight:700">Private Client Booking Portal</div>
                <h1 class="section-title" style="margin:2px 0">${esc(b.reference_code)}</h1>
                <div style="font-size:14px;color:var(--ink-secondary)">Prepared for <strong>${esc(b.customer_name)}</strong></div>
              </div>
              <div class="stack-sm" style="align-items:flex-end">
                <div>Booking: ${badge(b.status)}</div>
                <div>Payment: ${badge(b.payment_status)}</div>
              </div>
            </div>
            ${liveTrack}
            <div class="stack-sm">
              <h2 style="font-size:16px;margin:4px 0">Schedule &amp; Details (${esc(b.brand.timezone)})</h2>
              ${legsHtml}
              ${isRide && b.flight_number ? `<div style="font-size:14px"><strong>Flight:</strong> ${esc(b.flight_number)} ${b.airport_terminal ? `(${esc(b.airport_terminal)})` : ""} &bull; <strong>Passengers:</strong> ${esc(b.passengers)} &bull; <strong>Luggage:</strong> ${esc(b.luggage)}</div>` : ""}
              ${!isRide ? `<div style="font-size:14px"><strong>Instrument:</strong> ${esc(formatInstrument(b.instrument_requested))} &bull; <strong>Event Type:</strong> ${esc(statusLabel(b.music_event_type))} &bull; <strong>Style:</strong> ${esc(b.music_style || "—")}</div>` : ""}
            </div>
          </div>

          <div class="card stack-md">
            <div class="row-between">
              <h2 style="font-size:18px;margin:0">Quote &amp; Balance Summary</h2>
              <a href="/api/public/booking/${encodeURIComponent(token)}/invoice" target="_blank" class="btn btn-outline btn-sm">Download / Print Invoice</a>
            </div>
            <div class="table-wrap">${itemsHtml}</div>
            <div class="grid-4" style="background:var(--bg-ivory);padding:14px;border-radius:10px">
              <div><div class="kpi-label">Total</div><div style="font-size:20px;font-weight:700">${money(b.total_cents)}</div></div>
              <div><div class="kpi-label">Deposit</div><div style="font-size:20px;font-weight:700">${money(b.deposit_cents)}</div></div>
              <div><div class="kpi-label">Paid</div><div style="font-size:20px;font-weight:700;color:var(--status-ok-ink)">${money(b.amount_paid_cents)}</div></div>
              <div><div class="kpi-label">Balance Due</div><div style="font-size:20px;font-weight:700;color:var(--gold-deep)">${money(b.balance_due_cents)}</div></div>
            </div>
            ${b.quote_notes ? `<div style="font-size:14px;color:var(--ink-secondary)"><strong>Quote Notes:</strong> ${esc(b.quote_notes)}</div>` : ""}
            ${paymentArea}
          </div>
        </div>
      </section>
    `;
    return renderPublicShell("", body);
  } catch (err) {
    return renderPublicShell(
      "",
      `<section class="section"><div class="container-narrow"><div class="card"><div class="alert alert-danger">${esc(err.message)}</div><div style="margin-top:16px"><a href="/" data-nav="/" class="btn btn-dark">Return Home</a></div></div></div></section>`
    );
  }
}

export function bindCustomerPortalEvents() {
  const payBtn = document.getElementById("customer-stripe-pay");
  if (!payBtn) return;
  payBtn.addEventListener("click", async () => {
    const token = payBtn.getAttribute("data-token");
    payBtn.disabled = true;
    try {
      const res = await api(`/api/public/booking/${encodeURIComponent(token)}/pay`, { method: "POST", body: {} });
      if (res.checkout_url) {
        window.location.href = res.checkout_url;
      } else {
        toast(res.detail || "Stripe checkout unavailable.", "error");
        payBtn.disabled = false;
      }
    } catch (err) {
      toast(err.message, "error");
      payBtn.disabled = false;
    }
  });
}

// ==================== 6. OWNER QUICK-ACTION PAGE (/quick-action/:token) ====================
export async function renderQuickActionPage(token) {
  try {
    const data = await api(`/api/quick-action/${encodeURIComponent(token)}`);
    const b = data.booking;
    const conflictHtml = (b.conflicts || []).length
      ? `<div class="alert alert-danger"><strong>Schedule Conflict Warning:</strong><ul>${b.conflicts.map((c) => `<li>${esc(c.summary)}</li>`).join("")}</ul></div>`
      : `<div class="alert alert-ok">No overlapping confirmed commitments found for this time slot.</div>`;

    const body = `
      <section class="section">
        <div class="container-narrow">
          <div class="card stack-md" id="quick-action-card" data-token="${esc(token)}">
            <div class="eyebrow" style="color:var(--gold-deep)">Owner Mobile Quick-Action</div>
            <h1 class="section-title" style="margin:0">${esc(b.reference_code)} &mdash; ${esc(b.customer_name)}</h1>
            <div class="row">
              ${badge(b.booking_type, b.booking_type === "music" ? "badge-music" : "badge-neutral")}
              ${badge(b.status)}
              <span style="font-size:13px;color:var(--ink-muted)">Expires: ${esc(data.expires_at)}</span>
            </div>
            <div class="card-champagne stack-sm" style="font-size:14px">
              <div><strong>When:</strong> ${esc(b.primary_start_local)}</div>
              <div><strong>Details:</strong> ${b.booking_type === "ride" ? `${esc(b.pickup_address)} &rarr; ${esc(b.dropoff_address)}` : `${esc(formatInstrument(b.instrument_requested))} at ${esc(b.venue_name)}`}</div>
              <div><strong>Quoted Total:</strong> ${money(b.total_cents)}</div>
            </div>
            ${conflictHtml}
            <div class="alert alert-info">
              <strong>Link-Preview Safety:</strong> Opening this link does NOT change the booking. Check the confirmation box below and tap an action button to confirm your decision.
            </div>
            <label class="row" style="cursor:pointer;font-weight:600">
              <input type="checkbox" id="qa-human-check" style="width:20px;height:20px" />
              I have reviewed this booking and want to update its status now.
            </label>
            <div class="row" id="qa-actions">
              <button type="button" class="btn btn-primary" data-qa="accept">Accept &amp; Confirm Booking</button>
              <button type="button" class="btn btn-danger" data-qa="decline">Decline Request</button>
            </div>
            <div id="qa-result"></div>
          </div>
        </div>
      </section>
    `;
    return renderPublicShell("", body);
  } catch (err) {
    return renderPublicShell(
      "",
      `<section class="section"><div class="container-narrow"><div class="card"><div class="alert alert-danger">${esc(err.message)}</div></div></div></section>`
    );
  }
}

// ==================== 7. RIDER PORTAL (/rider) ====================
export async function renderRiderPortalPage() {
  const s = state.bootstrap.settings;
  if (state.user && state.user.role === "rider") {
    const data = await api("/api/rider/bookings");
    const bookings = data.bookings || [];
    const cards = bookings.length
      ? bookings.map((b) => `
          <article class="card stack-md">
            <div class="row-between">
              <div>
                <div class="row">
                  <span class="badge ${b.booking_type === "music" ? "badge-music" : "badge-neutral"}">${b.booking_type === "music" ? "Music Booking" : "Black Car Ride"}</span>
                  ${badge(b.status)}
                  ${badge(b.payment_status)}
                </div>
                <h2 style="margin:6px 0 0;font-family:var(--font-serif);font-size:24px">${esc(b.reference_code)}</h2>
              </div>
              <div class="row">
                <a href="${esc(b.portal_url)}" data-nav="${esc(b.portal_url)}" class="btn btn-dark btn-sm">View Full Details &amp; Quote</a>
                <a href="/api/public/booking/${encodeURIComponent(b.portal_token)}/invoice" target="_blank" class="btn btn-outline btn-sm">Invoice</a>
              </div>
            </div>
            <div class="grid-2" style="font-size:14px">
              <div><strong>Schedule:</strong> ${esc(b.primary_start_local)}</div>
              <div><strong>Balance Due:</strong> <strong style="color:var(--gold-deep)">${money(b.balance_due_cents)}</strong> (Total ${money(b.total_cents)})</div>
              ${b.booking_type === "ride"
                ? `<div style="grid-column:1/-1"><strong>Route:</strong> ${esc(b.pickup_address)} &rarr; ${esc(b.dropoff_address)} ${b.flight_number ? `&bull; Flight ${esc(b.flight_number)}` : ""}</div>`
                : `<div style="grid-column:1/-1"><strong>Venue:</strong> ${esc(b.venue_name)} (${esc(formatInstrument(b.instrument_requested))})</div>`}
            </div>
            ${b.driver_live_tracking_enabled ? `<div class="alert alert-ok"><strong>Live Driver Location Active:</strong> ${esc(b.driver_last_lat)}, ${esc(b.driver_last_lng)} (updated ${esc(b.driver_last_ping_at)})</div>` : ""}
          </article>
        `).join("")
      : `<div class="card"><p style="margin:0;color:var(--ink-secondary)">No reservations found under <strong>${esc(state.user.email)}</strong> yet. Submit a ride request using this email and it will appear here automatically.</p></div>`;

    return renderPublicShell(
      "/rider",
      `
      <section class="hero-dark" style="padding:36px 0 42px">
        <div class="container row-between">
          <div>
            <div class="eyebrow">${esc(s.company_name)} &bull; Rider Dashboard</div>
            <h1 class="hero-title" style="font-size:34px;margin:0">Welcome, ${esc(state.user.full_name)}</h1>
            <p style="margin:4px 0 0;color:var(--ink-on-dark-muted);font-size:14px">Signed in as <strong>${esc(state.user.email)}</strong> &bull; Private view of your reservations, quotes, and invoices.</p>
          </div>
          <div class="row">
            <a href="/book-ride" data-nav="/book-ride" class="btn btn-primary">Book a New Ride</a>
            <button type="button" class="btn btn-outline-gold btn-sm" id="rider-logout-btn">Sign Out</button>
          </div>
        </div>
      </section>
      <section class="section">
        <div class="container stack-md">
          <h2 class="section-title">My Reservations (${bookings.length})</h2>
          ${cards}
        </div>
      </section>
      `
    );
  }

  return renderPublicShell(
    "/rider",
    `
    <section class="hero-dark" style="padding:40px 0 46px">
      <div class="container stack-sm">
        <div class="eyebrow">${esc(s.company_name)} &bull; Rider Portal</div>
        <h1 class="hero-title" style="font-size:clamp(30px,4vw,44px);margin:0">Rider Portal &amp; Trip Lookup</h1>
        <p style="margin:0;color:var(--ink-on-dark-muted);max-width:680px">Track your black car reservation, review your quote, download invoices, or sign into your personal Rider Dashboard.</p>
      </div>
    </section>
    <section class="section">
      <div class="container grid-2">
        <div class="card stack-md">
          <div>
            <span class="badge badge-warn">No Account Required</span>
            <h2 style="margin:8px 0 4px;font-family:var(--font-serif);font-size:26px">Quick Reservation Lookup</h2>
            <p style="margin:0;font-size:14px;color:var(--ink-secondary)">Enter your booking reference code and the email address used when booking.</p>
          </div>
          <div id="rider-lookup-msg"></div>
          <form id="rider-lookup-form" class="stack-md">
            <div class="field">
              <label for="lookup-ref">Booking Reference *</label>
              <input class="input" id="lookup-ref" name="reference_code" required placeholder="e.g., SR-R-2026-1001" />
            </div>
            <div class="field">
              <label for="lookup-email">Email Address *</label>
              <input class="input" type="email" id="lookup-email" name="email" required placeholder="you@example.com" />
            </div>
            <button type="submit" class="btn btn-dark">Find My Booking</button>
          </form>
        </div>

        <div class="card stack-md">
          <div class="row-between">
            <h2 style="margin:0;font-family:var(--font-serif);font-size:26px">Rider Account</h2>
            <div class="pill-group">
              <button type="button" class="pill-option active" id="rider-tab-signin" style="min-height:34px;padding:4px 12px;font-size:13px">Sign In</button>
              <button type="button" class="pill-option" id="rider-tab-register" style="min-height:34px;padding:4px 12px;font-size:13px">Create Account</button>
            </div>
          </div>
          <div id="rider-auth-msg"></div>

          <form id="rider-signin-form" class="stack-md">
            <div class="field">
              <label for="rider-login-email">Email</label>
              <input class="input" type="email" id="rider-login-email" required placeholder="you@example.com" value="${state.bootstrap.is_production ? "" : "elena.vance@example.com"}" />
            </div>
            <div class="field">
              <label for="rider-login-pw">Password</label>
              <input class="input" type="password" id="rider-login-pw" required placeholder="Enter your password" value="${state.bootstrap.is_production ? "" : "RiderDemo!2026"}" />
            </div>
            <button type="submit" class="btn btn-primary">Sign In to Rider Dashboard</button>
            ${state.bootstrap.is_production ? "" : `
            <div class="card-champagne" style="padding:10px 12px;font-size:12px">
              <strong>Demo Rider Account (Dev Only):</strong> <code>elena.vance@example.com</code> / <code>RiderDemo!2026</code>
            </div>
            `}
          </form>

          <form id="rider-register-form" class="stack-md" style="display:none">
            <div class="field"><label>Full Name *</label><input class="input" name="full_name" required /></div>
            <div class="field"><label>Email (matches your bookings) *</label><input class="input" type="email" name="email" required /></div>
            <div class="field"><label>Mobile Phone</label><input class="input" name="phone" placeholder="(555) 123-4567" /></div>
            <div class="field"><label>Password (8+ chars) *</label><input class="input" type="password" name="password" required minlength="8" /></div>
            <button type="submit" class="btn btn-primary">Create Rider Account</button>
          </form>
        </div>
      </div>
    </section>
    `
  );
}

export function bindRiderPortalEvents(rerender) {
  document.getElementById("rider-logout-btn")?.addEventListener("click", async () => {
    await api("/api/auth/logout", { method: "POST" });
    state.user = null;
    state.csrfToken = null;
    toast("Signed out of Rider Portal.", "info");
    await rerender();
  });

  document.getElementById("rider-lookup-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = document.getElementById("rider-lookup-msg");
    msg.innerHTML = "";
    try {
      const payload = Object.fromEntries(new FormData(e.target).entries());
      const res = await api("/api/public/rider-lookup", { method: "POST", body: payload });
      navigate(res.portal_url);
    } catch (err) {
      msg.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  });

  const tabSignIn = document.getElementById("rider-tab-signin");
  const tabReg = document.getElementById("rider-tab-register");
  const fSignIn = document.getElementById("rider-signin-form");
  const fReg = document.getElementById("rider-register-form");
  tabSignIn?.addEventListener("click", () => {
    tabSignIn.classList.add("active"); tabReg.classList.remove("active");
    fSignIn.style.display = "flex"; fReg.style.display = "none";
  });
  tabReg?.addEventListener("click", () => {
    tabReg.classList.add("active"); tabSignIn.classList.remove("active");
    fReg.style.display = "flex"; fSignIn.style.display = "none";
  });

  fSignIn?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = document.getElementById("rider-auth-msg");
    msg.innerHTML = "";
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        body: {
          email: document.getElementById("rider-login-email").value,
          password: document.getElementById("rider-login-pw").value,
        },
      });
      state.user = res.user;
      state.csrfToken = res.csrf_token;
      if (res.user.role !== "rider") {
        navigate("/crm");
        return;
      }
      toast(`Welcome back, ${res.user.full_name}`, "success");
      await rerender();
    } catch (err) {
      msg.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  });

  fReg?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const msg = document.getElementById("rider-auth-msg");
    msg.innerHTML = "";
    try {
      const payload = Object.fromEntries(new FormData(e.target).entries());
      const res = await api("/api/auth/register-rider", { method: "POST", body: payload });
      state.user = res.user;
      state.csrfToken = res.csrf_token;
      toast("Rider account created!", "success");
      await rerender();
    } catch (err) {
      msg.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
    }
  });
}

export function bindQuickActionEvents() {
  const card = document.getElementById("quick-action-card");
  if (!card) return;
  const token = card.getAttribute("data-token");
  card.querySelectorAll("[data-qa]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const checked = document.getElementById("qa-human-check")?.checked;
      const resultEl = document.getElementById("qa-result");
      if (!checked) {
        resultEl.innerHTML = `<div class="alert alert-warn">Please check the confirmation box first to prevent accidental status changes.</div>`;
        return;
      }
      const action = btn.getAttribute("data-qa");
      btn.disabled = true;
      try {
        const res = await api(`/api/quick-action/${encodeURIComponent(token)}`, {
          method: "POST",
          body: { action, confirmed_by_human: true },
        });
        resultEl.innerHTML = `<div class="alert alert-ok">Booking <strong>${esc(res.booking.reference_code)}</strong> is now <strong>${esc(statusLabel(res.booking.status))}</strong>.</div>`;
        document.getElementById("qa-actions").style.display = "none";
      } catch (err) {
        resultEl.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
        btn.disabled = false;
      }
    });
  });
}
