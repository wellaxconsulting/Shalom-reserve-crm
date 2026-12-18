import { api, navigate, state } from "./api.js";
import {
  bindCustomerPortalEvents,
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
} from "./public-views.js";
import { bindCrmEvents, bindCrmLoginEvents, renderCrmApp } from "./crm-views.js";

async function renderRoute() {
  const appEl = document.getElementById("app");
  const params = new URLSearchParams(window.location.search);
  const siteParam = params.get("site") || "";
  if (!state.bootstrap || state.lastSiteParam !== siteParam) {
    state.bootstrap = await api(`/api/public/bootstrap${siteParam ? `?site=${encodeURIComponent(siteParam)}` : ""}`);
    state.lastSiteParam = siteParam;
  }

  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  const activeSite = state.bootstrap.active_site || "car";
  const s = state.bootstrap.settings;
  document.title =
    activeSite === "music" || path === "/artist" || path === "/book-music"
      ? `${s.artist_name} — Multi-Instrumentalist & Live Booking`
      : `${s.company_name} — Black Car & Live Music CRM`;

  if (path === "/") {
    appEl.innerHTML = activeSite === "music" ? renderArtistPortfolioPage() : renderHomePage();
  } else if (path === "/book-ride") {
    appEl.innerHTML = renderRideBookingPage();
    bindRideBookingEvents();
  } else if (path === "/artist") {
    appEl.innerHTML = renderArtistPortfolioPage();
  } else if (path === "/book-music") {
    appEl.innerHTML = renderMusicBookingPage();
    bindMusicBookingEvents();
  } else if (path === "/rider") {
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
  } else if (path === "/crm" || path.startsWith("/crm/") || path === "/super-admin" || path === "/admin" || path === "/driver") {
    const me = await api("/api/auth/me");
    state.user = me.user;
    state.csrfToken = me.csrf_token;
    if (state.user && state.user.role === "rider") {
      navigate("/rider");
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
}

window.addEventListener("popstate", renderRoute);
window.addEventListener("sr:navigate", renderRoute);
window.addEventListener("DOMContentLoaded", renderRoute);
