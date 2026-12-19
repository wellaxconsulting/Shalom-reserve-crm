import { api, esc, navigate, state, toast } from "./api.js";

// ==================== 1. QR DIGITAL BUSINESS CARD POPUP ====================
export function openBusinessCardModal() {
  const root = document.getElementById("modal-root");
  if (!root || !state.bootstrap) return;
  const s = state.bootstrap.settings;
  const phoneDigits = String(s.phone_car || "(516) 673-3557").replace(/[^0-9]/g, "");
  const e164 = phoneDigits.length === 10 ? `+1${phoneDigits}` : `+${phoneDigits}`;
  const cardUrl = `${window.location.origin}/card`;

  root.innerHTML = `
    <div class="modal-backdrop" id="vcard-backdrop" style="align-items:center;justify-content:center;padding:16px">
      <div class="vcard-modal-card stack-md" role="dialog" aria-modal="true" aria-label="Save Business Card — ${esc(s.company_name)}">
        <button type="button" class="vcard-close" id="vcard-close-btn" aria-label="Close business card">&times;</button>
        <div style="text-align:center">
          <img src="${esc(s.logo_dark_url)}" alt="${esc(s.company_name)}" class="vcard-crest" />
          <div style="font-size:11px;letter-spacing:0.16em;text-transform:uppercase;color:var(--gold-bright);font-weight:700">Official Digital Business Card</div>
          <h2 style="margin:4px 0 0;font-family:var(--font-serif);font-size:28px;color:#fff">${esc(s.artist_name)}</h2>
          <div style="font-size:13.5px;color:var(--ink-on-dark-muted)">${esc(s.company_name)} &bull; Executive Black Car &amp; Multi-Instrumentalist</div>
        </div>

        <div class="vcard-divider"></div>

        <div class="stack-sm" style="font-size:13.5px;text-align:center;color:#e7e1d5">
          <div><strong>Direct / iMessage:</strong> ${esc(s.phone_car)}</div>
          <div><strong>Email:</strong> ${esc(s.email_car)}</div>
          <div style="font-size:12px;color:var(--gold)">Keyboards &bull; Bass Guitar &bull; Lead Guitar &bull; Drums</div>
        </div>

        <div class="stack-sm">
          <a href="/api/public/vcard" download="Shalom-Reserve-Daniel-Clermond.vcf" class="btn btn-primary btn-lg" id="vcard-download-btn" style="width:100%">
            Download Contact Card (.vcf)
          </a>
          <div class="grid-2" style="gap:10px">
            <a href="tel:${esc(e164)}" class="btn btn-outline-gold btn-sm">Call Now</a>
            <a href="sms:${esc(e164)}?&body=${encodeURIComponent("Hello Shalom Reserve / Daniel Clermond, I scanned your business card!")}" class="btn btn-outline-gold btn-sm">iMessage / Text</a>
          </div>
          <div class="grid-2" style="gap:10px">
            <a href="/book-ride" data-vcard-nav="/book-ride" class="btn btn-dark btn-sm" style="border-color:rgba(255,255,255,0.2)">Book a Ride</a>
            <a href="/artist" data-vcard-nav="/artist" class="btn btn-dark btn-sm" style="border-color:rgba(255,255,255,0.2)">Book the Musician</a>
          </div>
        </div>

        <div class="row-between" style="font-size:11.5px;color:var(--ink-on-dark-muted);padding-top:4px">
          <span>Works natively on iPhone &amp; Android Contacts</span>
          <button type="button" class="btn btn-ghost btn-sm" id="vcard-copy-url" style="color:var(--gold-bright);min-height:28px;padding:2px 8px">Copy Card Link</button>
        </div>
      </div>
    </div>
  `;

  const close = () => { root.innerHTML = ""; };
  document.getElementById("vcard-close-btn")?.addEventListener("click", close);
  document.getElementById("vcard-backdrop")?.addEventListener("click", (e) => {
    if (e.target.id === "vcard-backdrop") close();
  });
  document.getElementById("vcard-download-btn")?.addEventListener("click", () => {
    toast("Downloading Shalom Reserve contact card (.vcf)...", "success");
  });
  document.getElementById("vcard-copy-url")?.addEventListener("click", () => {
    navigator.clipboard?.writeText(cardUrl);
    toast("Business card QR URL copied!", "success");
  });
  root.querySelectorAll("[data-vcard-nav]").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      close();
      navigate(a.getAttribute("data-vcard-nav"));
    });
  });
}

// ==================== 2. MOBILE BOTTOM NAVIGATION DOCK ====================
export function renderMobileDock(activeRoute) {
  return `
    <nav class="mobile-dock" aria-label="Mobile Quick Navigation">
      <a href="/" data-nav="/" class="mobile-dock-item ${activeRoute === "/" ? "active" : ""}">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 10.5L12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/></svg>
        <span>Home</span>
      </a>
      <a href="/book-ride" data-nav="/book-ride" class="mobile-dock-item ${activeRoute === "/book-ride" ? "active" : ""}">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M5 17h14v-5l-2-5H7l-2 5v5z"/><circle cx="7.5" cy="17.5" r="1.5"/><circle cx="16.5" cy="17.5" r="1.5"/></svg>
        <span>Ride</span>
      </a>
      <a href="/artist" data-nav="/artist" class="mobile-dock-item ${activeRoute === "/artist" || activeRoute === "/book-music" ? "active" : ""}">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>
        <span>Music</span>
      </a>
      <button type="button" class="mobile-dock-item" data-open-vcard="1">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M15 9h3M15 13h3M7 16c.8-1.3 3.2-1.3 4 0"/></svg>
        <span>Save Card</span>
      </button>
      <a href="/crm" data-nav="/crm" class="mobile-dock-item ${activeRoute === "/crm" || activeRoute === "/demo" ? "active" : ""}">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg>
        <span>Portal</span>
      </a>
    </nav>
  `;
}

// ==================== 3. FLOATING AI BOOKING CONCIERGE ====================
let aiOpen = false;
let aiHistory = [
  {
    sender: "bot",
    text: "Welcome to Shalom Reserve & Daniel Clermond! Tell me about the black car ride or live music engagement you're planning, and I'll estimate options and pre-fill your booking form in one tap.",
    suggestions: [
      "JFK Terminal 4 pickup tomorrow at 2pm, flight DL 412",
      "Book Bass Guitar for a wedding reception",
      "Book Keyboards for a corporate gala",
      "Download Business Card (.vcf)",
    ],
    action: null,
    extracted: null,
  },
];

export function mountAiConciergeWidget() {
  const root = document.getElementById("ai-concierge-root");
  if (!root) return;
  const path = window.location.pathname;
  const isEmbed = new URLSearchParams(window.location.search).get("embed") === "1";
  if (isEmbed || path.startsWith("/crm") || path.startsWith("/super-admin") || path.startsWith("/admin")) {
    root.innerHTML = "";
    return;
  }

  const renderWidget = () => {
    const msgsHtml = aiHistory.map((m, idx) => `
      <div class="ai-msg ${m.sender}">
        <div>${esc(m.text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/\*(.+?)\*/g, "<em>$1</em>")}</div>
        ${m.action ? `<div style="margin-top:8px"><button type="button" class="btn btn-primary btn-sm" data-ai-action="${idx}">${esc(m.action.label)}</button></div>` : ""}
        ${m.suggestions?.length ? `<div class="ai-chips">${m.suggestions.map((sg) => `<button type="button" class="ai-chip" data-ai-chip="${esc(sg)}">${esc(sg)}</button>`).join("")}</div>` : ""}
      </div>
    `).join("");

    root.innerHTML = `
      ${aiOpen ? `
        <section class="ai-panel" role="dialog" aria-label="AI Booking Concierge">
          <div class="ai-panel-hdr">
            <div>
              <div style="font-weight:700;font-size:14.5px;color:var(--gold-bright)">AI Booking Concierge</div>
              <div style="font-size:11.5px;color:#ccc">Instant Ride &amp; Musician Form Assistant</div>
            </div>
            <button type="button" id="ai-close-btn" style="background:none;border:none;color:#fff;font-size:20px;cursor:pointer" aria-label="Close AI Concierge">&times;</button>
          </div>
          <div class="ai-messages" id="ai-messages-box">${msgsHtml}</div>
          <form class="ai-input-bar" id="ai-chat-form">
            <input class="input" id="ai-chat-input" placeholder="e.g., Airport ride from JFK or Bass for wedding..." style="min-height:40px;font-size:13.5px" autocomplete="off" />
            <button type="submit" class="btn btn-primary btn-sm">Send</button>
          </form>
        </section>
      ` : ""}
      <button type="button" class="ai-fab" id="ai-fab-btn" aria-expanded="${aiOpen ? "true" : "false"}">
        <span class="ai-fab-dot" aria-hidden="true"></span>
        <span>${aiOpen ? "Close Concierge" : "AI Booking Concierge"}</span>
      </button>
    `;

    const box = document.getElementById("ai-messages-box");
    if (box) box.scrollTop = box.scrollHeight;

    document.getElementById("ai-fab-btn")?.addEventListener("click", () => {
      aiOpen = !aiOpen;
      renderWidget();
    });
    document.getElementById("ai-close-btn")?.addEventListener("click", () => {
      aiOpen = false;
      renderWidget();
    });

    const sendPrompt = async (text) => {
      const clean = (text || "").trim();
      if (!clean) return;
      aiHistory.push({ sender: "user", text: clean });
      renderWidget();
      try {
        const res = await api("/api/public/ai-assistant", { method: "POST", body: { message: clean }, rawPath: true });
        aiHistory.push({
          sender: "bot",
          text: res.reply,
          suggestions: res.suggestions || [],
          action: res.action || null,
          extracted: res.extracted || {},
        });
      } catch (err) {
        aiHistory.push({ sender: "bot", text: `Sorry, I hit a quick snag: ${err.message}` });
      }
      renderWidget();
    };

    document.getElementById("ai-chat-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      const inp = document.getElementById("ai-chat-input");
      const val = inp?.value || "";
      if (inp) inp.value = "";
      sendPrompt(val);
    });

    root.querySelectorAll("[data-ai-chip]").forEach((btn) => {
      btn.addEventListener("click", () => sendPrompt(btn.getAttribute("data-ai-chip")));
    });

    root.querySelectorAll("[data-ai-action]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = aiHistory[Number(btn.getAttribute("data-ai-action"))];
        if (!item?.action) return;
        if (item.action.type === "open_card") {
          aiOpen = false;
          renderWidget();
          openBusinessCardModal();
        } else if (item.action.type === "fill_ride") {
          state.prefillRide = item.extracted || {};
          aiOpen = false;
          renderWidget();
          navigate("/book-ride");
          toast("AI Concierge pre-filled your ride details!", "success");
        } else if (item.action.type === "fill_music") {
          state.prefillMusic = item.extracted || {};
          aiOpen = false;
          renderWidget();
          const inst = item.extracted?.instrument_requested ? `?instrument=${encodeURIComponent(item.extracted.instrument_requested)}` : "";
          navigate(`/book-music${inst}`);
          toast("AI Concierge pre-filled your musician booking!", "success");
        }
      });
    });
  };

  renderWidget();
}
