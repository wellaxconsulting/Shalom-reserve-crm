import { api, badge, esc, formatInstrument, money, resolveApiPath, statusLabel, toast } from "./api.js?v=20261219b";

const RIDE_STATUSES = [
  "new_request", "quoted", "confirmed", "driver_assigned", "in_progress", "completed", "cancelled", "declined",
];
const MUSIC_STATUSES = [
  "new_inquiry", "quoted", "agreement_sent", "confirmed", "completed", "cancelled", "declined",
];
const PAY_STATUSES = ["unpaid", "deposit_due", "deposit_paid", "partially_paid", "paid", "refunded"];

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (root) root.innerHTML = "";
}

export async function openBookingDrawer(bookingId, onChanged) {
  const root = document.getElementById("modal-root");
  if (!root) return;
  root.innerHTML = `<div class="modal-backdrop"><div class="modal-drawer"><p>Loading booking details...</p></div></div>`;

  try {
    const [b, settingsData, tplData] = await Promise.all([
      api(`/api/crm/bookings/${bookingId}`),
      api("/api/crm/settings"),
      api("/api/crm/quote-templates"),
    ]);
    const isRide = b.booking_type === "ride";
    const statuses = isRide ? RIDE_STATUSES : MUSIC_STATUSES;
    const drivers = (settingsData.staff || []).filter((u) => u.is_active);
    const templates = (tplData.templates || []).filter((t) => t.booking_type === b.booking_type);
    const integrations = settingsData.integrations || {};

    let draftItems = (b.line_items || []).map((i) => ({
      category: i.category,
      description: i.description,
      quantity: Number(i.quantity),
      unit_price_cents: Number(i.unit_price_cents),
    }));
    if (!draftItems.length) {
      draftItems = [{ category: "base", description: isRide ? "Executive Black Car Service" : "Live Music Performance Fee", quantity: 1, unit_price_cents: isRide ? 15000 : 65000 }];
    }

    const renderConflictBox = (conflicts) => {
      if (!conflicts || !conflicts.length) {
        return `<div class="alert alert-ok" style="font-size:13px"><strong>Schedule Clear:</strong> No overlapping confirmed commitments detected (including buffers).</div>`;
      }
      return `
        <div class="alert alert-danger stack-sm" role="alert">
          <strong>Scheduling Conflict Detected (${conflicts.length}):</strong>
          <ul style="margin:4px 0 0 18px;padding:0">
            ${conflicts.map((c) => `<li>${esc(c.summary)}<br><small>Blocked: ${esc(c.blocked_window_local)}</small></li>`).join("")}
          </ul>
          <small>Confirmation is blocked while this overlap exists. Reschedule or assign a different driver before confirming.</small>
        </div>
      `;
    };

    const returnLeg = (b.legs || []).find((l) => l.leg_type === "return");
    const outLeg = (b.legs || [])[0];

    root.innerHTML = `
      <div class="modal-backdrop" id="drawer-backdrop">
        <div class="modal-drawer stack-lg" role="dialog" aria-modal="true" aria-label="Booking ${esc(b.reference_code)}">
          <div class="row-between">
            <div>
              <div class="row">
                <span class="badge ${isRide ? "badge-neutral" : "badge-music"}">${isRide ? "Black Car Ride" : "Music Booking"}</span>
                ${badge(b.status)}
                ${badge(b.payment_status)}
              </div>
              <h2 style="margin:6px 0 0;font-family:var(--font-serif);font-size:28px">${esc(b.reference_code)} &mdash; ${esc(b.customer_name)}</h2>
              <div style="font-size:13px;color:var(--ink-secondary)">${esc(b.customer_email)} &bull; ${esc(b.customer_phone)}</div>
            </div>
            <button type="button" class="btn btn-outline btn-sm" id="close-drawer-btn" aria-label="Close">Close &times;</button>
          </div>

          <div id="drawer-conflict-box">${renderConflictBox(b.conflicts)}</div>

          <!-- Quick Links Bar -->
          <div class="row">
            <a href="${esc(b.portal_url)}" target="_blank" class="btn btn-outline btn-sm">Customer Portal Link</a>
            <a href="${esc(resolveApiPath(`/api/crm/bookings/${b.id}/invoice`))}" target="_blank" class="btn btn-outline btn-sm">Download Invoice</a>
            <a href="${esc(resolveApiPath(`/api/crm/bookings/${b.id}/ics`))}" class="btn btn-outline btn-sm">Download .ics</a>
            ${b.google_calendar_link ? `<a href="${esc(b.google_calendar_link)}" target="_blank" rel="noopener" class="btn btn-outline btn-sm">Add to Google Calendar</a>` : ""}
            <button type="button" class="btn btn-outline btn-sm" id="gen-quick-link-btn">Phone Quick-Action Link</button>
            ${b.navigation?.google_maps_url ? `<a href="${esc(b.navigation.google_maps_url)}" target="_blank" rel="noopener" class="btn btn-outline btn-sm">Open Maps Nav</a>` : ""}
          </div>
          ${b.imessage_dispatch?.imessage_url ? `
            <div class="card-champagne row-between" style="padding:12px 16px">
              <div style="font-size:13px">
                <strong>Driver Reserve iMessage / SMS Dispatch</strong>
                <div style="color:var(--ink-secondary)">Opens Apple Messages pre-addressed to <strong>${esc(b.imessage_dispatch.phone)}</strong> with full ride itinerary.</div>
              </div>
              <div class="row">
                <a href="${esc(b.imessage_dispatch.imessage_url)}" class="btn btn-primary btn-sm">iMessage ${esc(b.imessage_dispatch.phone)}</a>
                <button type="button" class="btn btn-outline btn-sm" id="copy-imessage-dispatch-btn">Copy Text</button>
              </div>
            </div>
          ` : ""}
          <div id="quick-link-output"></div>

          <!-- Itinerary & Details -->
          <div class="card stack-sm">
            <h3 style="margin:0;font-size:16px">Booking Summary</h3>
            <div class="grid-2" style="font-size:14px">
              ${isRide ? `
                <div><strong>Service:</strong> ${esc(statusLabel(b.ride_service_type))} (${esc(statusLabel(b.trip_type))})</div>
                <div><strong>Passengers / Luggage:</strong> ${esc(b.passengers)} pax / ${esc(b.luggage)} bags</div>
                <div><strong>Pickup:</strong> ${esc(b.pickup_address)}</div>
                <div><strong>Drop-off:</strong> ${esc(b.dropoff_address)}</div>
                ${b.flight_number ? `<div><strong>Flight:</strong> ${esc(b.flight_number)} ${esc(b.airport_terminal)}</div>` : ""}
                ${(b.stops || []).length ? `<div><strong>Stops:</strong> ${esc(b.stops.join(" → "))}</div>` : ""}
                ${b.special_instructions ? `<div style="grid-column:1/-1"><strong>Special Instructions:</strong> ${esc(b.special_instructions)}</div>` : ""}
              ` : `
                <div><strong>Instrument:</strong> ${esc(formatInstrument(b.instrument_requested))}</div>
                <div><strong>Event Type:</strong> ${esc(statusLabel(b.music_event_type))}</div>
                <div><strong>Venue:</strong> ${esc(b.venue_name)}</div>
                <div><strong>Address:</strong> ${esc(b.venue_address)}</div>
                <div><strong>Style:</strong> ${esc(b.music_style || "—")}</div>
                <div><strong>Budget Range:</strong> ${esc(b.budget_range || "—")}</div>
                ${b.production_backline_notes ? `<div style="grid-column:1/-1"><strong>Backline / Production:</strong> ${esc(b.production_backline_notes)}</div>` : ""}
              `}
            </div>
            <div class="stack-sm" style="margin-top:8px">
              ${(b.legs || []).map((l) => `
                <div style="padding:10px;background:var(--bg-ivory);border-radius:8px;font-size:13px">
                  <strong>${esc(statusLabel(l.leg_type).toUpperCase())}</strong> (${esc(l.assigned_user_name)}):
                  ${esc(l.start_local)} &rarr; ${esc(l.end_local)}
                  <div style="color:var(--ink-muted)">Total Blocked Window (incl. -${l.buffer_before_min}m / +${l.buffer_after_min}m buffer): ${esc(l.blocked_start_local)} to ${esc(l.blocked_end_local)}</div>
                </div>
              `).join("")}
            </div>
            <div style="font-size:12px;color:var(--ink-muted)">Google Calendar Sync: ${badge(b.gcal_sync_status)}</div>
          </div>

          <!-- Pipeline, Driver Assignment, Notes & Reschedule -->
          <form id="drawer-update-form" class="card stack-md">
            <h3 style="margin:0;font-size:16px">Pipeline Status, Assignment &amp; Rescheduling</h3>
            <div class="form-grid">
              <div class="field">
                <label for="upd-status">Booking Pipeline Status</label>
                <select class="select" id="upd-status" name="status">
                  ${statuses.map((st) => `<option value="${st}" ${b.status === st ? "selected" : ""}>${esc(statusLabel(st))}</option>`).join("")}
                </select>
              </div>
              <div class="field">
                <label for="upd-pay-status">Payment Status (Separate)</label>
                <select class="select" id="upd-pay-status" name="payment_status">
                  ${PAY_STATUSES.map((st) => `<option value="${st}" ${b.payment_status === st ? "selected" : ""}>${esc(statusLabel(st))}</option>`).join("")}
                </select>
              </div>
              ${isRide ? `
                <div class="field">
                  <label for="upd-driver">Assigned Driver / Owner</label>
                  <select class="select" id="upd-driver" name="assigned_driver_id">
                    <option value="">Owner-Operator (Unassigned Default)</option>
                    ${drivers.map((d) => `<option value="${d.id}" ${Number(b.assigned_driver_id) === Number(d.id) ? "selected" : ""}>${esc(d.full_name)} (${esc(d.role)})</option>`).join("")}
                  </select>
                </div>
                <div class="field">
                  <label for="upd-dur">Estimated Duration (min)</label>
                  <input class="input" type="number" id="upd-dur" name="estimated_duration_min" value="${esc(b.estimated_duration_min || 60)}" min="15" />
                </div>
                <div class="field">
                  <label for="upd-pdate">Outbound Pickup Date</label>
                  <input class="input" type="date" id="upd-pdate" name="pickup_date" value="${esc(outLeg?.start_date_local || b.start_date_local)}" />
                </div>
                <div class="field">
                  <label for="upd-ptime">Outbound Pickup Time</label>
                  <input class="input" type="time" id="upd-ptime" name="pickup_time" value="${esc(outLeg?.start_time_local || b.start_time_local)}" />
                </div>
                ${b.trip_type === "round_trip" ? `
                  <div class="field">
                    <label for="upd-rdate">Return Date</label>
                    <input class="input" type="date" id="upd-rdate" name="return_date" value="${esc(returnLeg?.start_date_local || "")}" />
                  </div>
                  <div class="field">
                    <label for="upd-rtime">Return Time</label>
                    <input class="input" type="time" id="upd-rtime" name="return_time" value="${esc(returnLeg?.start_time_local || "")}" />
                  </div>
                ` : ""}
              ` : `
                <div class="field">
                  <label for="upd-edate">Event Date</label>
                  <input class="input" type="date" id="upd-edate" name="event_date" value="${esc(b.start_date_local)}" />
                </div>
                <div class="field" style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
                  <div class="field"><label for="upd-st">Start</label><input class="input" type="time" id="upd-st" name="start_time" value="${esc(b.start_time_local)}" /></div>
                  <div class="field"><label for="upd-et">End</label><input class="input" type="time" id="upd-et" name="end_time" value="${esc(b.end_time_local)}" /></div>
                </div>
                <div class="field"><label for="upd-tb">Travel Before (m)</label><input class="input" type="number" id="upd-tb" name="travel_before_min" value="${esc(b.travel_before_min)}" /></div>
                <div class="field"><label for="upd-su">Setup (m)</label><input class="input" type="number" id="upd-su" name="setup_min" value="${esc(b.setup_min)}" /></div>
                <div class="field"><label for="upd-sc">Soundcheck (m)</label><input class="input" type="number" id="upd-sc" name="soundcheck_min" value="${esc(b.soundcheck_min)}" /></div>
                <div class="field"><label for="upd-lo">Load-out (m)</label><input class="input" type="number" id="upd-lo" name="loadout_min" value="${esc(b.loadout_min)}" /></div>
              `}
              <div class="field full">
                <label for="upd-notes">Private Internal Notes (Owner Only — Hidden from Drivers &amp; Clients)</label>
                <textarea class="textarea" id="upd-notes" name="internal_notes">${esc(b.internal_notes || "")}</textarea>
              </div>
            </div>
            <div class="row-between">
              <div class="row">
                <button type="button" class="btn btn-outline btn-sm" id="quick-confirm-btn">Confirm Booking</button>
                <button type="button" class="btn btn-danger btn-sm" id="quick-cancel-btn">Cancel Booking</button>
              </div>
              <button type="submit" class="btn btn-dark">Save Changes</button>
            </div>
          </form>

          <!-- Line-Item Quote Builder -->
          <div class="card stack-md">
            <div class="row-between">
              <h3 style="margin:0;font-size:16px">Line-Item Quote Builder</h3>
              ${templates.length ? `
                <select class="select" id="apply-tpl-select" style="width:auto;min-height:36px;font-size:13px" aria-label="Apply Quote Template">
                  <option value="">Apply Quote Template...</option>
                  ${templates.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join("")}
                </select>
              ` : ""}
            </div>
            <div id="quote-items-list" class="stack-sm"></div>
            <div class="row-between">
              <button type="button" class="btn btn-outline btn-sm" id="add-quote-item-btn">+ Add Line Item</button>
              <div id="quote-totals-preview" style="font-size:14px;font-weight:700"></div>
            </div>
            <div class="form-grid">
              <div class="field">
                <label for="quote-deposit-dollars">Deposit Required ($)</label>
                <input class="input" type="number" step="0.01" min="0" id="quote-deposit-dollars" value="${(b.deposit_cents / 100).toFixed(2)}" />
              </div>
              <div class="field">
                <label for="quote-notes-input">Quote Notes (Visible to Customer)</label>
                <input class="input" id="quote-notes-input" value="${esc(b.quote_notes || "")}" placeholder="Included amenities, wait time policy, terms..." />
              </div>
            </div>
            <label class="row" style="font-size:13px;font-weight:600">
              <input type="checkbox" id="quote-reviewed-check" checked />
              I have reviewed the final total before saving / sending to the customer.
            </label>
            <div class="row">
              <button type="button" class="btn btn-outline" id="save-quote-btn">Save Draft Quote</button>
              <button type="button" class="btn btn-primary" id="send-quote-btn">Save &amp; Send Quote</button>
            </div>
            <div id="quote-feedback"></div>
          </div>

          <!-- Payments -->
          <div class="card stack-md">
            <div class="row-between">
              <h3 style="margin:0;font-size:16px">Payments &amp; Balance</h3>
              <span style="font-size:14px">Paid: <strong>${money(b.amount_paid_cents)}</strong> &bull; Balance: <strong style="color:var(--gold-deep)">${money(b.balance_due_cents)}</strong></span>
            </div>
            <div class="form-grid">
              <div class="field">
                <label for="pay-type">Payment Type</label>
                <select class="select" id="pay-type">
                  <option value="deposit">Deposit</option>
                  <option value="balance">Remaining Balance</option>
                  <option value="full">Full Payment</option>
                  <option value="refund">Refund</option>
                </select>
              </div>
              <div class="field">
                <label for="pay-amount">Amount ($)</label>
                <input class="input" type="number" step="0.01" id="pay-amount" value="${((b.balance_due_cents || b.deposit_cents || 0) / 100).toFixed(2)}" />
              </div>
              <div class="field full">
                <label for="pay-ref">Manual Reference / Method (Zelle, Cash, Check, Card Terminal)</label>
                <input class="input" id="pay-ref" placeholder="e.g., Zelle #9921 or Cash Receipt" />
              </div>
            </div>
            <div class="row">
              <button type="button" class="btn btn-dark btn-sm" id="record-manual-pay-btn">Record Manual Payment</button>
              <button type="button" class="btn btn-outline btn-sm" id="create-stripe-pay-btn">
                Create Stripe Checkout ${integrations.stripe?.connected ? "" : "(Not Connected)"}
              </button>
            </div>
            <div id="pay-feedback"></div>
            ${(b.payments || []).length ? `
              <table class="table">
                <thead><tr><th>Date</th><th>Type</th><th>Provider</th><th>Status</th><th>Amount</th></tr></thead>
                <tbody>
                  ${b.payments.map((p) => `
                    <tr>
                      <td style="font-size:12px">${esc(p.created_at.slice(0, 16).replace("T", " "))}</td>
                      <td>${esc(p.payment_type)}</td>
                      <td>${esc(p.provider)}</td>
                      <td>${badge(p.status)}</td>
                      <td><strong>${money(p.amount_cents)}</strong></td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            ` : `<p style="margin:0;font-size:13px;color:var(--ink-muted)">No payments logged yet.</p>`}
          </div>

          <!-- Customer Communication History -->
          <div class="card stack-md">
            <h3 style="margin:0;font-size:16px">Communication History</h3>
            <div class="form-grid">
              <div class="field">
                <label for="comm-channel">Channel</label>
                <select class="select" id="comm-channel">
                  <option value="email">Email ${integrations.email?.connected ? "(Connected)" : "(Not Connected — Draft Log)"}</option>
                  <option value="sms">SMS ${integrations.sms?.connected ? "(Connected)" : "(Not Connected — Draft Log)"}</option>
                  <option value="note">Manual Call / Note Log</option>
                </select>
              </div>
              <div class="field">
                <label for="comm-subject">Subject</label>
                <input class="input" id="comm-subject" value="Update regarding ${esc(b.reference_code)}" />
              </div>
              <div class="field full">
                <label for="comm-body">Message</label>
                <textarea class="textarea" id="comm-body" placeholder="Write customer update or log phone call..."></textarea>
              </div>
            </div>
            <div><button type="button" class="btn btn-outline btn-sm" id="send-comm-btn">Send / Log Communication</button></div>
            <div class="stack-sm">
              ${(b.communications || []).map((c) => `
                <div style="padding:10px;background:var(--bg-ivory);border-radius:8px;font-size:13px">
                  <div class="row-between">
                    <strong>${esc(c.channel.toUpperCase())} &mdash; ${esc(c.subject)}</strong>
                    ${badge(c.delivery_status)}
                  </div>
                  <div style="margin-top:4px;white-space:pre-wrap;color:var(--ink-secondary)">${esc(c.body)}</div>
                  <div style="font-size:11px;color:var(--ink-muted);margin-top:4px">${esc(c.created_at)}</div>
                </div>
              `).join("") || `<p style="margin:0;font-size:13px;color:var(--ink-muted)">No communication history yet.</p>`}
            </div>
          </div>

          <!-- Audit Log -->
          <div class="card stack-sm">
            <h3 style="margin:0;font-size:16px">Audit Log (Who Changed What &amp; When)</h3>
            ${(b.audit_logs || []).map((a) => `
              <div style="font-size:12px;padding:8px 0;border-bottom:1px solid #eee">
                <strong>${esc(a.actor_label)}</strong> &bull; <code>${esc(a.action)}</code> &bull; <span style="color:var(--ink-muted)">${esc(a.created_at)}</span>
                <div style="color:var(--ink-secondary);word-break:break-word">${esc(JSON.stringify(a.changes))}</div>
              </div>
            `).join("")}
          </div>
        </div>
      </div>
    `;

    // Bind Quote Items Renderer
    const renderQuoteItems = () => {
      const listEl = document.getElementById("quote-items-list");
      const totalsEl = document.getElementById("quote-totals-preview");
      listEl.innerHTML = draftItems.map((it, idx) => `
        <div class="row" style="align-items:flex-end;background:var(--bg-ivory);padding:10px;border-radius:8px">
          <div class="field" style="width:115px">
            <label>Type</label>
            <select class="select" data-qi-cat="${idx}" style="min-height:38px">
              ${["base", "hourly", "tolls", "parking", "extra", "discount"].map((c) => `<option value="${c}" ${it.category === c ? "selected" : ""}>${c}</option>`).join("")}
            </select>
          </div>
          <div class="field" style="flex:1;min-width:160px">
            <label>Description</label>
            <input class="input" data-qi-desc="${idx}" value="${esc(it.description)}" style="min-height:38px" />
          </div>
          <div class="field" style="width:70px">
            <label>Qty</label>
            <input class="input" type="number" step="0.5" min="0.5" data-qi-qty="${idx}" value="${it.quantity}" style="min-height:38px" />
          </div>
          <div class="field" style="width:110px">
            <label>Rate ($)</label>
            <input class="input" type="number" step="0.01" data-qi-rate="${idx}" value="${(it.unit_price_cents / 100).toFixed(2)}" style="min-height:38px" />
          </div>
          <button type="button" class="btn btn-ghost btn-sm" data-qi-del="${idx}" aria-label="Remove line">&times;</button>
        </div>
      `).join("");

      let sub = 0, disc = 0;
      draftItems.forEach((it) => {
        const line = Math.round(Number(it.quantity || 1) * Number(it.unit_price_cents || 0));
        if (it.category === "discount") disc += Math.abs(line);
        else sub += line;
      });
      const tot = Math.max(0, sub - disc);
      totalsEl.textContent = `Subtotal ${money(sub)} | Discount -${money(disc)} | Total ${money(tot)}`;

      listEl.querySelectorAll("[data-qi-cat]").forEach((el) => el.addEventListener("change", () => { draftItems[Number(el.dataset.qiCat)].category = el.value; renderQuoteItems(); }));
      listEl.querySelectorAll("[data-qi-desc]").forEach((el) => el.addEventListener("input", () => { draftItems[Number(el.dataset.qiDesc)].description = el.value; }));
      listEl.querySelectorAll("[data-qi-qty]").forEach((el) => el.addEventListener("input", () => { draftItems[Number(el.dataset.qiQty)].quantity = Number(el.value || 1); renderQuoteItems(); }));
      listEl.querySelectorAll("[data-qi-rate]").forEach((el) => el.addEventListener("input", () => { draftItems[Number(el.dataset.qiRate)].unit_price_cents = Math.round(Number(el.value || 0) * 100); renderQuoteItems(); }));
      listEl.querySelectorAll("[data-qi-del]").forEach((el) => el.addEventListener("click", () => { draftItems.splice(Number(el.dataset.qiDel), 1); renderQuoteItems(); }));
    };
    renderQuoteItems();

    document.getElementById("close-drawer-btn").addEventListener("click", closeModal);
    document.getElementById("copy-imessage-dispatch-btn")?.addEventListener("click", () => {
      navigator.clipboard?.writeText(b.imessage_dispatch?.message_text || "");
      toast("Driver dispatch message copied!", "success");
    });
    document.getElementById("drawer-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "drawer-backdrop") closeModal();
    });

    document.getElementById("add-quote-item-btn").addEventListener("click", () => {
      draftItems.push({ category: "extra", description: "Additional Service", quantity: 1, unit_price_cents: 2500 });
      renderQuoteItems();
    });

    document.getElementById("apply-tpl-select")?.addEventListener("change", (e) => {
      const tpl = templates.find((t) => String(t.id) === e.target.value);
      if (!tpl) return;
      draftItems = (tpl.items || []).map((i) => ({ ...i }));
      renderQuoteItems();
      const tot = draftItems.reduce((acc, it) => acc + (it.category === "discount" ? -Math.abs(it.quantity * it.unit_price_cents) : it.quantity * it.unit_price_cents), 0);
      const dep = Math.round((Math.max(0, tot) * (tpl.default_deposit_pct || 25)) / 100);
      document.getElementById("quote-deposit-dollars").value = (dep / 100).toFixed(2);
      toast(`Applied template: ${tpl.name}`, "info");
    });

    const submitQuote = async (send) => {
      const fb = document.getElementById("quote-feedback");
      try {
        const res = await api(`/api/crm/bookings/${b.id}/quote`, {
          method: "POST",
          body: {
            line_items: draftItems,
            deposit_cents: Math.round(Number(document.getElementById("quote-deposit-dollars").value || 0) * 100),
            quote_notes: document.getElementById("quote-notes-input").value,
            quote_reviewed: document.getElementById("quote-reviewed-check").checked,
            send_to_customer: send,
          },
        });
        toast(send ? "Quote saved & status updated." : "Draft quote saved.", "success");
        if (res.delivery_feedback && res.delivery_feedback.delivery_status !== "sent") {
          fb.innerHTML = `<div class="alert alert-warn">${esc(res.delivery_feedback.detail)}</div>`;
        }
        if (onChanged) await onChanged();
        await openBookingDrawer(b.id, onChanged);
      } catch (err) {
        fb.innerHTML = `<div class="alert alert-danger">${esc(err.message)}</div>`;
      }
    };
    document.getElementById("save-quote-btn").addEventListener("click", () => submitQuote(false));
    document.getElementById("send-quote-btn").addEventListener("click", () => submitQuote(true));

    const savePatch = async (overrideObj = null) => {
      const fd = new FormData(document.getElementById("drawer-update-form"));
      const payload = overrideObj || Object.fromEntries(fd.entries());
      try {
        const res = await api(`/api/crm/bookings/${b.id}`, { method: "PATCH", body: payload });
        toast("Booking updated.", "success");
        if (res.gcal_sync_detail && res.gcal_sync_status !== "synced") {
          toast(res.gcal_sync_detail, "info");
        }
        if (onChanged) await onChanged();
        await openBookingDrawer(b.id, onChanged);
      } catch (err) {
        if (err.data?.conflicts) {
          document.getElementById("drawer-conflict-box").innerHTML = renderConflictBox(err.data.conflicts);
        }
        toast(err.message, "error");
      }
    };

    document.getElementById("drawer-update-form").addEventListener("submit", (e) => {
      e.preventDefault();
      savePatch();
    });
    document.getElementById("quick-confirm-btn").addEventListener("click", () => savePatch({ status: "confirmed" }));
    document.getElementById("quick-cancel-btn").addEventListener("click", () => savePatch({ status: "cancelled" }));

    document.getElementById("record-manual-pay-btn").addEventListener("click", async () => {
      try {
        await api(`/api/crm/bookings/${b.id}/payments`, {
          method: "POST",
          body: {
            provider: "manual",
            payment_type: document.getElementById("pay-type").value,
            amount_cents: Math.round(Number(document.getElementById("pay-amount").value || 0) * 100),
            provider_reference: document.getElementById("pay-ref").value,
          },
        });
        toast("Manual payment recorded.", "success");
        if (onChanged) await onChanged();
        await openBookingDrawer(b.id, onChanged);
      } catch (err) {
        toast(err.message, "error");
      }
    });

    document.getElementById("create-stripe-pay-btn").addEventListener("click", async () => {
      const fb = document.getElementById("pay-feedback");
      try {
        const res = await api(`/api/crm/bookings/${b.id}/payments`, {
          method: "POST",
          body: {
            provider: "stripe",
            payment_type: document.getElementById("pay-type").value,
            amount_cents: Math.round(Number(document.getElementById("pay-amount").value || 0) * 100),
          },
        });
        fb.innerHTML = `<div class="alert alert-ok">Stripe Checkout URL: <a href="${esc(res.checkout_url)}" target="_blank">${esc(res.checkout_url)}</a></div>`;
      } catch (err) {
        fb.innerHTML = `<div class="alert alert-warn">${esc(err.data?.detail || err.message)}</div>`;
      }
    });

    document.getElementById("send-comm-btn").addEventListener("click", async () => {
      try {
        const res = await api(`/api/crm/bookings/${b.id}/communications`, {
          method: "POST",
          body: {
            channel: document.getElementById("comm-channel").value,
            subject: document.getElementById("comm-subject").value,
            body: document.getElementById("comm-body").value,
          },
        });
        toast(`${res.delivery_status}: ${res.detail}`, res.delivery_status === "sent" ? "success" : "info");
        await openBookingDrawer(b.id, onChanged);
      } catch (err) {
        toast(err.message, "error");
      }
    });

    document.getElementById("gen-quick-link-btn").addEventListener("click", async () => {
      try {
        const res = await api(`/api/crm/bookings/${b.id}/quick-action-link`, { method: "POST", body: {} });
        const full = `${window.location.origin}${res.url}`;
        document.getElementById("quick-link-output").innerHTML = `
          <div class="alert alert-info stack-sm">
            <div><strong>Expiring Owner Quick-Action Link (24h, Link-Preview Safe):</strong></div>
            <div><a href="${esc(res.url)}" target="_blank">${esc(full)}</a></div>
            <div style="font-size:12px">SMS Status: ${badge(res.sms_result.delivery_status)} &mdash; ${esc(res.sms_result.detail)}</div>
          </div>
        `;
      } catch (err) {
        toast(err.message, "error");
      }
    });
  } catch (err) {
    root.innerHTML = `<div class="modal-backdrop"><div class="modal-center"><div class="alert alert-danger">${esc(err.message)}</div><button class="btn btn-dark" onclick="document.getElementById('modal-root').innerHTML=''">Close</button></div></div>`;
  }
}
