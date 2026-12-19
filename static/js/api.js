// Core API client, state store, formatting, and toast utilities

export const state = {
  bootstrap: null,
  user: null,
  csrfToken: null,
  demoMode: false,
  prefillRide: null,
  prefillMusic: null,
  crmTab: "dashboard",
  crmBookingsFilter: { type: "all", status: "", search: "" },
  crmCalendarFilter: { type: "all" },
  crmReportScope: "all",
  activeBookingId: null,
};

export function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function money(cents) {
  const n = Number(cents || 0) / 100;
  return n.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export function statusLabel(s) {
  return String(s || "").replace(/_/g, " ");
}

export function statusBadgeClass(s) {
  if (["confirmed", "completed", "paid", "connected", "sent", "synced", "succeeded"].includes(s)) return "badge-ok";
  if (["quoted", "agreement_sent", "deposit_due", "deposit_paid", "partially_paid", "pending", "manual_logged"].includes(s)) return "badge-warn";
  if (["driver_assigned", "in_progress", "new_request", "new_inquiry"].includes(s)) return "badge-info";
  if (["cancelled", "declined", "failed", "refunded", "provider_disconnected", "sync_failed"].includes(s)) return "badge-danger";
  return "badge-neutral";
}

export function badge(text, cls) {
  return `<span class="badge ${cls || statusBadgeClass(text)}">${esc(statusLabel(text))}</span>`;
}

export function newIdempotencyKey() {
  if (window.crypto && typeof window.crypto.randomUUID === "function") {
    return window.crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function toast(message, kind = "info") {
  const region = document.getElementById("toast-region");
  if (!region) return;
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.textContent = message;
  region.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4600);
}

export function resolveApiPath(path) {
  if (state.demoMode && path.startsWith("/api/") && !path.startsWith("/api/demo/") && !path.startsWith("/api/public/")) {
    return "/api/demo/" + path.slice("/api/".length);
  }
  return path;
}

export async function api(path, options = {}) {
  const targetPath = options.rawPath ? path : resolveApiPath(path);
  const method = (options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (method !== "GET" && state.csrfToken) {
    headers["X-CSRF-Token"] = state.csrfToken;
  }
  const resp = await fetch(targetPath, {
    method,
    headers,
    body: options.body && typeof options.body !== "string" ? JSON.stringify(options.body) : options.body,
    credentials: "same-origin",
  });
  let data = null;
  const ct = resp.headers.get("Content-Type") || "";
  if (ct.includes("application/json")) {
    data = await resp.json();
  } else {
    data = await resp.text();
  }
  if (!resp.ok) {
    const err = new Error((data && data.error) || `Request failed (${resp.status})`);
    err.status = resp.status;
    err.data = data;
    throw err;
  }
  return data;
}

export function navigate(path) {
  if (window.location.pathname + window.location.search !== path) {
    window.history.pushState({}, "", path);
  }
  window.dispatchEvent(new CustomEvent("sr:navigate"));
}

export function formatInstrument(code) {
  const map = {
    keyboards: "Keyboards & Piano",
    bass_guitar: "Bass Guitar",
    lead_guitar: "Lead Guitar",
    drums: "Drums & Percussion",
    multi_instrument: "Multi-Instrument / MD",
    press: "Press & Photos",
  };
  return map[code] || statusLabel(code);
}
