import { api, navigate, state } from "./api.js?v=20261219c";
import {
  bindCustomerPortalEvents,
  bindHomeEvents,
  bindMusicBookingEvents,
  bindQuickActionEvents,
  bindRideBookingEvents,
  bindRiderPortalEvents,
  renderArtistPortfolioPage,
  renderCustomerPortalPage,
  renderHomePage,
  renderMusicBookingPage,
  renderQuickActionPage,
  renderRideBookingPage,
  renderRiderPortalPage,
} from "./public-views.js?v=20261219c";
import { bindCrmEvents, bindCrmLoginEvents, renderCrmApp } from "./crm-views.js?v=20261219c";
import {
  bindDemoHubEvents,
  bindTutorialsEvents,
  renderDemoHubPage,
  renderTutorialsPage,
  stopTutorialPlayer,
} from "./demo-tutorials-views.js?v=20261219c";
import { mountAiConciergeWidget, openBusinessCardModal } from "./widgets.js?v=20261219c";

async function renderRoute() {
  stopTutorialPlayer();
  const appEl = document.getElementById("app");
  const params = new URLSearchParams(window.location.search);
  const siteParam = params.get("site") || "";
  if (!state.bootstrap || state.lastSiteParam !== siteParam) {
    state.bootstrap = await api(`/api/public/bootstrap${siteParam ? `?site=${encodeURIComponent(siteParam)}` : ""}`, { rawPath: true });
    state.lastSiteParam = siteParam;
  }

  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  const activeSite = state.bootstrap.active_site || "car";
  const s = state.bootstrap.settings;

  // Toggle isolated Demo Sandbox mode strictly on /demo/crm & /demo/rider routes
  state.demoMode = path === "/demo/crm" || path === "/demo/rider";

  document.title =
    activeSite === "music" || path === "/artist" || path === "/book-music"
      ? `${s.artist_name} — Multi-Instrumentalist & Live Booking`
      : path.startsWith("/demo")
      ? `${s.company_name} — Interactive Demo Sandbox`
      : path === "/tutorials"
      ? `${s.company_name} — Tutorial Videos`
      : `${s.company_name} — Black Car & Live Music CRM`;

  if (path === "/" || path === "/card") {
    appEl.innerHTML = activeSite === "music" ? renderArtistPortfolioPage() : renderHomePage();
    if (activeSite !== "music") bindHomeEvents();
  } else if (path === "/book-ride") {
    appEl.innerHTML = renderRideBookingPage();
    bindRideBookingEvents();
  } else if (path === "/artist") {
    appEl.innerHTML = renderArtistPortfolioPage();
  } else if (path === "/book-music") {
    appEl.innerHTML = renderMusicBookingPage();
    bindMusicBookingEvents();
  } else if (path === "/demo") {
    appEl.innerHTML = await renderDemoHubPage();
    bindDemoHubEvents(renderRoute);
  } else if (path === "/tutorials") {
    appEl.innerHTML = renderTutorialsPage();
    bindTutorialsEvents();
  } else if (path === "/rider" || path === "/demo/rider") {
    const me = await api("/api/auth/me");
    state.user = me.user;
    state.csrfToken = me.csrf_token;
    appEl.innerHTML = await renderRiderPortalPage();
    bindRiderPortalEvents(renderRoute);
  } else if (path.startsWith("/booking/")) {
    const token = path.slice("/booking/".length);
    appEl.innerHTML = await renderCustomerPortalPage(token);
    bindCustomerPortalEvents();
  } else if (path.startsWith("/quick-action/")) {
    const token = path.slice("/quick-action/".length);
    appEl.innerHTML = await renderQuickActionPage(token);
    bindQuickActionEvents();
  } else if (
    path === "/crm" ||
    path.startsWith("/crm/") ||
    path === "/demo/crm" ||
    path === "/super-admin" ||
    path === "/admin" ||
    path === "/driver"
  ) {
    const me = await api("/api/auth/me");
    state.user = me.user;
    state.csrfToken = me.csrf_token;
    if (state.user && state.user.role === "rider") {
      navigate(state.demoMode ? "/demo/rider" : "/rider");
      return;
    }
    if (state.demoMode && !state.user) {
      navigate("/demo");
      return;
    }
    appEl.innerHTML = await renderCrmApp();
    if (!state.user) {
      bindCrmLoginEvents(renderRoute);
    } else {
      bindCrmEvents(renderRoute);
    }
  } else {
    appEl.innerHTML = activeSite === "music" ? renderArtistPortfolioPage() : renderHomePage();
  }

  // Bind SPA navigation links
  appEl.querySelectorAll("[data-nav]").forEach((el) => {
    el.addEventListener("click", (e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      navigate(el.getAttribute("data-nav"));
    });
  });

  // Bind global QR Digital Business Card triggers
  appEl.querySelectorAll("[data-open-vcard]").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      openBusinessCardModal();
    });
  });

  // Auto-open QR Business Card popup when scanning QR (/card or ?qr=1 / ?card=1)
  if (path === "/card" || params.get("qr") === "1" || params.get("card") === "1") {
    openBusinessCardModal();
  }

  mountAiConciergeWidget();
}

// Synchronize CRM automatically when returning to mobile/desktop tab
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    const p = window.location.pathname;
    if (p.startsWith("/crm") || p === "/demo/crm" || p === "/rider" || p === "/demo/rider") {
      if (!document.getElementById("modal-root")?.innerHTML?.trim()) {
        renderRoute();
      }
    }
  }
});

window.addEventListener("popstate", renderRoute);
window.addEventListener("sr:navigate", renderRoute);
window.addEventListener("DOMContentLoaded", renderRoute);
