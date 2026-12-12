/**
 * Raspberry Pi Smart TV Ambient Dashboard — Frontend Engine
 * Handles live clock, SSE real-time updates, Context-Aware Dayparting,
 * QR handoff rendering, live cooking timers, OLED Pixel Shift, and Screensaver.
 */
(function () {
  "use strict";

  let dashboardData = null;
  let lastFetchOk = false;
  let pixelShiftTimer = null;
  let screensaverTimer = null;
  let photoCycleTimer = null;
  let photoIdx = 0;
  let localScreensaverOverride = false;
  let lastActivityAt = Date.now();

  const $ = (id) => document.getElementById(id);

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function weatherIconSvg(kind) {
    const icons = {
      sun: `<svg viewBox="0 0 48 48" fill="none"><circle cx="24" cy="24" r="10" fill="#fbbf24"/><g stroke="#fbbf24" stroke-width="3" stroke-linecap="round"><line x1="24" y1="4" x2="24" y2="9"/><line x1="24" y1="39" x2="24" y2="44"/><line x1="4" y1="24" x2="9" y2="24"/><line x1="39" y1="24" x2="44" y2="24"/><line x1="10" y1="10" x2="14" y2="14"/><line x1="34" y1="34" x2="38" y2="38"/><line x1="38" y1="10" x2="34" y2="14"/><line x1="14" y1="34" x2="10" y2="38"/></g></svg>`,
      "sun-cloud": `<svg viewBox="0 0 48 48" fill="none"><circle cx="19" cy="18" r="8" fill="#fbbf24"/><path d="M16 35h19a7 7 0 0 0 1-13.9A10 10 0 0 0 17 19a8 8 0 0 0-1 16Z" fill="#cbd5e1"/></svg>`,
      cloud: `<svg viewBox="0 0 48 48" fill="none"><path d="M13 35h22a8 8 0 0 0 1.2-15.9A11 11 0 0 0 15 17a9 9 0 0 0-2 18Z" fill="#94a3b8"/></svg>`,
      rain: `<svg viewBox="0 0 48 48" fill="none"><path d="M12 30h23a7 7 0 0 0 1-13.9A10 10 0 0 0 16 14a8 8 0 0 0-4 16Z" fill="#94a3b8"/><g stroke="#38bdf8" stroke-width="3" stroke-linecap="round"><line x1="17" y1="34" x2="14" y2="42"/><line x1="25" y1="34" x2="22" y2="42"/><line x1="33" y1="34" x2="30" y2="42"/></g></svg>`,
      "rain-heavy": `<svg viewBox="0 0 48 48" fill="none"><path d="M12 29h23a7 7 0 0 0 1-13.9A10 10 0 0 0 16 13a8 8 0 0 0-4 16Z" fill="#64748b"/><g stroke="#0ea5e9" stroke-width="3.2" stroke-linecap="round"><line x1="15" y1="33" x2="11" y2="43"/><line x1="23" y1="33" x2="19" y2="43"/><line x1="31" y1="33" x2="27" y2="43"/><line x1="38" y1="33" x2="35" y2="41"/></g></svg>`,
      snow: `<svg viewBox="0 0 48 48" fill="none"><path d="M12 30h23a7 7 0 0 0 1-13.9A10 10 0 0 0 16 14a8 8 0 0 0-4 16Z" fill="#cbd5e1"/><g fill="#e0f2fe"><circle cx="16" cy="38" r="2.5"/><circle cx="24" cy="40" r="2.5"/><circle cx="32" cy="38" r="2.5"/></g></svg>`,
      storm: `<svg viewBox="0 0 48 48" fill="none"><path d="M12 29h23a7 7 0 0 0 1-13.9A10 10 0 0 0 16 13a8 8 0 0 0-4 16Z" fill="#64748b"/><polygon points="25,29 18,39 24,39 21,46 31,35 25,35" fill="#fbbf24"/></svg>`,
      fog: `<svg viewBox="0 0 48 48" fill="none"><g stroke="#94a3b8" stroke-width="3.5" stroke-linecap="round"><line x1="8" y1="18" x2="40" y2="18"/><line x1="12" y1="26" x2="36" y2="26"/><line x1="8" y1="34" x2="34" y2="34"/></g></svg>`,
    };
    return icons[kind] || icons["sun-cloud"];
  }

  // -------------------------------------------------------------------------
  // Live Clock & Timer Countdown Tick (1s interval)
  // -------------------------------------------------------------------------
  function updateClockAndTimers() {
    const now = new Date();
    const fmt = dashboardData?.meta?.clock_format || "12h";

    let timeText = "";
    let ampm = "";
    if (fmt === "24h") {
      timeText = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
    } else {
      const h24 = now.getHours();
      const h12 = h24 % 12 || 12;
      const mins = String(now.getMinutes()).padStart(2, "0");
      timeText = `${h12}:${mins}`;
      ampm = h24 < 12 ? "AM" : "PM";
    }

    $("clock-time").textContent = timeText;
    $("clock-ampm").textContent = ampm;
    $("clock-date").textContent = now.toLocaleDateString([], {
      weekday: "long",
      month: "short",
      day: "numeric",
    });

    // Update Screensaver clock
    $("ss-time").textContent = ampm ? `${timeText} ${ampm}` : timeText;

    // Live countdown for active kitchen timers
    const timerNodes = document.querySelectorAll("[data-timer-ends]");
    const nowSec = Date.now() / 1000;
    timerNodes.forEach((node) => {
      const endsAt = Number(node.getAttribute("data-timer-ends"));
      const rem = Math.max(0, Math.ceil(endsAt - nowSec));
      const m = Math.floor(rem / 60);
      const s = rem % 60;
      const label = node.getAttribute("data-timer-label") || "Timer";
      node.textContent = rem > 0
        ? `⏱ ${label}: ${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
        : `🔔 ${label}: DONE!`;
      node.classList.toggle("finished", rem === 0);
    });
  }

  // -------------------------------------------------------------------------
  // Context-Aware Dayparting UI
  // -------------------------------------------------------------------------
  function applyDaypart(daypart) {
    const mode = daypart?.mode || "afternoon";
    document.body.classList.remove("theme-morning", "theme-afternoon", "theme-evening");
    document.body.classList.add(`theme-${mode}`);

    const iconMap = { morning: "🌅", afternoon: "☀", evening: "🌙" };
    $("daypart-icon").textContent = iconMap[mode] || "☀";
    const suffix = daypart?.override && daypart.override !== "auto" ? " (Manual)" : "";
    $("daypart-label").textContent = `${daypart?.label || "Daypart"}${suffix}`;

    // Context-aware center column ordering & emphasis
    const centerCol = $("center-column");
    const weatherCard = $("card-weather");
    const parcelsCard = $("card-parcels");
    const dinnerCalRow = $("card-dinner-cal");

    [weatherCard, parcelsCard, $("card-dinner"), $("card-smarthome"), $("card-tasks")].forEach(
      (el) => el && el.classList.remove("priority-glow")
    );

    if (mode === "morning") {
      centerCol.append(weatherCard, dinnerCalRow, parcelsCard);
      weatherCard.classList.add("priority-glow");
      $("card-tasks").classList.add("priority-glow");
    } else if (mode === "afternoon") {
      centerCol.append(parcelsCard, dinnerCalRow, weatherCard);
      parcelsCard.classList.add("priority-glow");
      $("card-dinner").classList.add("priority-glow");
    } else {
      centerCol.append(weatherCard, parcelsCard, dinnerCalRow);
      $("card-smarthome").classList.add("priority-glow");
    }
  }

  // -------------------------------------------------------------------------
  // Widget Renderers
  // -------------------------------------------------------------------------
  function renderTopBar(data) {
    const w = data.weather;
    const sh = data.smarthome;
    $("household-name").textContent = data.meta.household_name || "Home Command";

    $("top-weather-icon").innerHTML = weatherIconSvg(w.icon);
    $("top-weather-temp").textContent = `${w.temp}${w.unit}`;
    $("top-weather-cond").textContent = `${w.city} • ${w.condition} (Feels ${w.feels_like}${w.unit})`;

    $("top-indoor-temp").textContent = `${sh.indoor_temp_display}${sh.temp_unit}`;
    $("top-indoor-sub").textContent = `Indoor • ${sh.indoor_humidity}% RH`;

    // Active Alert priority: Weather Alert > Security Open > Out for Delivery > All Normal
    const badge = $("top-alert-badge");
    badge.classList.remove("ok", "warn", "danger");
    if (!sh.security_all_ok) {
      badge.classList.add("danger");
      $("top-alert-icon").textContent = "⚠";
      $("top-alert-text").textContent = "Security Check: Open Entry";
    } else if (w.alert) {
      badge.classList.add("warn");
      $("top-alert-icon").textContent = "🌧";
      $("top-alert-text").textContent = w.alert;
    } else if (data.parcels.out_for_delivery_count > 0) {
      badge.classList.add("warn");
      $("top-alert-icon").textContent = "🚚";
      $("top-alert-text").textContent =
        `${data.parcels.out_for_delivery_count} Parcel Out for Delivery`;
    } else {
      badge.classList.add("ok");
      $("top-alert-icon").textContent = "✓";
      $("top-alert-text").textContent = "Home Secure • Clear";
    }

    // Companion Phone Control QR + URL readout
    const manageUrl = data.meta.manage_url || `${window.location.origin}/manage`;
    const subEl = $("companion-url-sub");
    if (subEl) subEl.textContent = manageUrl.replace(/^https?:\/\//, "");
    const urlDisplay = $("drawer-url-display");
    if (urlDisplay) urlDisplay.textContent = manageUrl;
    $("companion-qr").innerHTML = window.TVQR.toSvg(manageUrl, { size: 54 });
  }

  function renderTasks(data) {
    const mode = data.daypart.mode;
    const { daily, winddown, stats } = data.tasks;

    $("tasks-heading").textContent =
      mode === "evening" ? "Evening Wind-Down & Chores" : "Daily Tasks & Family Chores";
    $("tasks-count-badge").textContent = `${stats.completed} / ${stats.total} Done`;
    $("tasks-progress-pct").textContent = `${stats.percent}%`;
    $("tasks-progress-fill").style.width = `${stats.percent}%`;

    const renderRow = (t) => `
      <div class="task-item ${t.completed ? "done" : ""}" style="--task-color:${escapeHtml(t.color)}" data-task-id="${escapeHtml(t.id)}">
        <div class="task-check">${t.completed ? "✓" : ""}</div>
        <div class="task-body">
          <div class="task-title">${escapeHtml(t.title)}</div>
          <div class="task-meta">
            <span class="assignee-dot"></span>
            <span>${escapeHtml(t.assignee)}</span>
          </div>
        </div>
        <span class="task-due">${escapeHtml(t.due)}</span>
      </div>
    `;

    let html = "";
    if (mode === "evening") {
      html += `<div class="winddown-divider">🌙 Wind-Down Checklist (${stats.winddown_completed}/${stats.winddown_total})</div>`;
      html += winddown.slice(0, 4).map(renderRow).join("");
      html += `<div class="winddown-divider">Daily Wrap-Up</div>`;
      html += daily.slice(0, 4).map(renderRow).join("");
    } else {
      html += daily.slice(0, 6).map(renderRow).join("");
      if (winddown.length && daily.length <= 5) {
        html += `<div class="winddown-divider">Tonight's Wind-Down</div>`;
        html += winddown.slice(0, 2).map(renderRow).join("");
      }
    }

    const container = $("task-list");
    container.innerHTML = html || `<div class="metric-sub">All chores completed!</div>`;

    // Allow clicking tasks directly when testing/using touch display
    container.querySelectorAll("[data-task-id]").forEach((el) => {
      el.addEventListener("click", async () => {
        const id = el.getAttribute("data-task-id");
        if (id && !id.startsWith("vk-") && !id.startsWith("td-")) {
          await fetch(`/api/tasks/${encodeURIComponent(id)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({}),
          });
          fetchDashboard();
        }
      });
    });
  }

  function renderWeatherAndCommute(data) {
    const w = data.weather;
    const mode = data.daypart.mode;

    $("weather-card-title").textContent =
      mode === "evening" ? "Weather & Tomorrow's Outlook" : "Hyper-Local Weather & Commute";
    $("weather-uv-badge").textContent =
      `UV ${w.uv_index} (${w.uv_level}) • H ${w.high}${w.unit} / L ${w.low}${w.unit}`;
    $("weather-wind-sub").textContent = `Wind ${w.wind_speed} ${w.wind_unit} • ${w.humidity}% RH`;

    // 4-Hour Rain Probability Bars
    $("rain-bars").innerHTML = (w.rain_next_4h || [])
      .map((h) => {
        const pct = Math.max(0, Math.min(100, Number(h.rain_prob || 0)));
        return `
          <div class="rain-col">
            <div class="rain-pct">${pct}%</div>
            <div class="rain-bar-track">
              <div class="rain-bar-fill" style="height:${Math.max(8, pct)}%"></div>
            </div>
            <div class="rain-hour">${escapeHtml(h.label)} • ${h.temp}°</div>
          </div>
        `;
      })
      .join("");

    // Right side of weather card: Tomorrow's forecast in Evening, Live Commute in Morning/Afternoon
    if (mode === "evening" && w.tomorrow) {
      const tm = w.tomorrow;
      $("commute-heading").textContent = "Tomorrow's Forecast";
      $("commute-status-tag").textContent = `${tm.rain_prob}% rain`;
      $("commute-list").innerHTML = `
        <div class="tomorrow-box">
          <div style="display:flex;align-items:center;gap:0.75rem;">
            <div style="width:2.8rem;height:2.8rem;">${weatherIconSvg(tm.icon)}</div>
            <div>
              <div style="font-size:1.18rem;font-weight:800;">${escapeHtml(tm.condition)}</div>
              <div class="commute-detail">High ${tm.high}${w.unit} • Low ${tm.low}${w.unit}</div>
            </div>
          </div>
          <div style="font-size:1.5rem;font-weight:800;color:var(--accent-violet);">${tm.high}${w.unit}</div>
        </div>
      `;
    } else {
      $("commute-heading").textContent = "Live Commute & Transit";
      $("commute-status-tag").textContent = "Real-time";
      $("commute-list").innerHTML = (data.commute || [])
        .map((r) => {
          const delayed = r.minutes > (r.normal_minutes || r.minutes) + 4;
          const icon = r.mode === "transit" ? "🚌" : "🚗";
          return `
            <div class="commute-row">
              <div>
                <div class="commute-name">${icon} ${escapeHtml(r.label)}</div>
                <div class="commute-detail">${escapeHtml(r.detail)}</div>
              </div>
              <div class="commute-mins ${delayed ? "delayed" : ""}">${r.minutes} min</div>
            </div>
          `;
        })
        .join("");
    }
  }

  function renderParcels(data) {
    const items = data.parcels.items || [];
    const outCount = data.parcels.out_for_delivery_count || 0;
    const badge = $("parcels-badge");
    badge.textContent =
      outCount > 0 ? `${outCount} Out for Delivery` : `${data.parcels.total_active} Active`;
    badge.className = `card-badge ${outCount > 0 ? "amber" : "accent"}`;

    $("parcel-list").innerHTML = items
      .slice(0, 3)
      .map((p) => {
        const isOut = p.status === "out_for_delivery";
        const carrierCls = (p.carrier || "").toLowerCase().replace(/[^a-z]/g, "");
        const qrSvg = window.TVQR.toSvg(p.tracking_url || "https://www.17track.net", { size: 58 });
        return `
          <div class="parcel-item ${isOut ? "out-for-delivery" : ""}">
            <div style="min-width:0;">
              <div class="parcel-top">
                <span class="carrier-tag ${escapeHtml(carrierCls)}">${escapeHtml(p.carrier)}</span>
                <span class="parcel-status-pill">${isOut ? "🚚 " : ""}${escapeHtml(p.status_label)}</span>
              </div>
              <div class="parcel-title">${escapeHtml(p.title)}</div>
              <div class="parcel-meta">
                <span>${escapeHtml(p.last_location)}</span>
                <strong>${escapeHtml(p.eta)}</strong>
              </div>
              <div class="parcel-bar">
                <div class="parcel-bar-fill" style="width:${Math.max(8, Math.min(100, p.progress || 40))}%"></div>
              </div>
            </div>
            <div style="text-align:center;">
              <div class="qr-frame">${qrSvg}</div>
              <div class="news-qr-hint">Track</div>
            </div>
          </div>
        `;
      })
      .join("") || `<div class="metric-sub">No active incoming deliveries.</div>`;
  }

  function renderKitchenAndCalendar(data) {
    const k = data.kitchen;
    const meal = k.today_meal;
    $("dinner-prep-badge").textContent = meal?.prep_time || "Tonight";

    let dinnerHtml = "";
    if (meal) {
      const recipeQr = meal.recipe_url
        ? `<div style="text-align:center;"><div class="qr-frame">${window.TVQR.toSvg(meal.recipe_url, { size: 54 })}</div><div class="news-qr-hint">Recipe</div></div>`
        : "";
      dinnerHtml += `
        <div class="dinner-main">
          <div>
            <div class="dinner-title">${escapeHtml(meal.title)}</div>
            <div class="dinner-sub">${escapeHtml(meal.notes || meal.calories || "Planned for tonight")}</div>
          </div>
          ${recipeQr}
        </div>
      `;
    }

    if (k.expiring && k.expiring.length) {
      dinnerHtml += `<div class="pantry-strip">` +
        k.expiring
          .slice(0, 3)
          .map((item) => {
            const label =
              item.days_left <= 0
                ? "Today"
                : item.days_left === 1
                ? "Tomorrow"
                : `${item.days_left}d`;
            const cls = item.days_left <= 1 ? "" : "soon";
            return `<span class="pantry-pill ${cls}">⚠ ${escapeHtml(item.name)} • ${label}</span>`;
          })
          .join("") +
        `</div>`;
    }

    if (k.timers && k.timers.length) {
      dinnerHtml += `<div class="timers-row">` +
        k.timers
          .map(
            (t) =>
              `<span class="timer-chip" data-timer-ends="${t.ends_at}" data-timer-label="${escapeHtml(t.label)}">⏱ ${escapeHtml(t.label)}</span>`
          )
          .join("") +
        `</div>`;
    }
    $("dinner-content").innerHTML = dinnerHtml;

    // Calendar Agenda
    const cal = data.calendar || [];
    $("cal-count-badge").textContent = `${cal.length} Events`;
    $("calendar-list").innerHTML = cal
      .slice(0, 3)
      .map(
        (ev) => `
        <div class="cal-item" style="--cal-color:${escapeHtml(ev.color || "#38bdf8")}">
          <div class="cal-time">${escapeHtml(ev.time)}</div>
          <div style="min-width:0;">
            <div class="cal-title">${escapeHtml(ev.title)}</div>
            ${ev.location ? `<div class="cal-loc">${escapeHtml(ev.location)}</div>` : ""}
          </div>
        </div>
      `
      )
      .join("") || `<div class="metric-sub">No events remaining today.</div>`;
  }

  function renderNews(data) {
    const city = data.meta?.city_name || "Local";
    const heading = $("news-heading");
    if (heading) heading.textContent = `Local News • ${city.split(",")[0]}`;

    const articles = data.news.articles || [];
    $("news-list").innerHTML = articles
      .slice(0, 3)
      .map((art) => {
        const qrSvg = window.TVQR.toSvg(art.url, { size: 50 });
        return `
          <div class="news-item">
            <div style="min-width:0;">
              <div class="news-source">${escapeHtml(art.source)}</div>
              <div class="news-headline">${escapeHtml(art.title)}</div>
            </div>
            <div>
              <div class="qr-frame">${qrSvg}</div>
              <div class="news-qr-hint">Read</div>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function renderMarkets(data) {
    const m = data.markets || { quotes: [] };
    const badge = $("markets-status-badge");
    if (badge) {
      badge.textContent = m.source === "yahoo-live" ? "Live Market" : "Market Snapshot";
    }
    const quotes = (m.quotes || []).slice(0, 6);
    $("markets-strip").innerHTML = quotes
      .map((q) => {
        const pct = Number(q.change_pct || 0);
        const isUp = pct >= 0;
        const sign = isUp ? "+" : "";
        const priceNum = Number(q.price || 0);
        const priceStr = priceNum >= 1000
          ? priceNum.toLocaleString(undefined, { maximumFractionDigits: 0 })
          : priceNum.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        return `
          <div class="market-pill">
            <div class="market-top">
              <span class="market-name">${escapeHtml(q.name || q.symbol)}</span>
              <span class="market-chg ${isUp ? "up" : "down"}">${isUp ? "▲" : "▼"} ${sign}${pct.toFixed(2)}%</span>
            </div>
            <div class="market-price">${priceStr}</div>
          </div>
        `;
      })
      .join("");
  }

  function renderWeekendEvents(data) {
    const we = data.weekend_events || { items: [] };
    const city = data.meta?.city_name || "Your Area";
    const zip = data.meta?.zip_code ? ` ${data.meta.zip_code}` : "";
    $("weekend-events-heading").textContent = `Weekend Events • ${city.split(",")[0]}`;
    $("weekend-city-badge").textContent = `${city}${zip}`;

    const items = (we.items || []).slice(0, 3);
    $("weekend-events-strip").innerHTML = items
      .map(
        (ev) => `
        <div class="we-pill">
          <div class="we-when">${escapeHtml(ev.when || "This Weekend")}</div>
          <div class="we-title">${escapeHtml(ev.title)}</div>
          <div class="we-venue">📍 ${escapeHtml(ev.venue || city)}</div>
        </div>
      `
      )
      .join("") || `<div class="metric-sub">Add weekend plans in /manage</div>`;
  }

  function applyWidgetVisibility(vis) {
    const v = vis || {};
    const show = (key) => v[key] !== false;

    const toggleEl = (id, visible) => {
      const el = $(id);
      if (el) el.classList.toggle("widget-hidden", !visible);
    };

    toggleEl("card-markets", show("markets"));
    toggleEl("card-weekend-events", show("weekend_events"));
    const strip = $("top-highlights-strip");
    if (strip) {
      const stripCount = (show("markets") ? 1 : 0) + (show("weekend_events") ? 1 : 0);
      strip.classList.toggle("widget-hidden", stripCount === 0);
      strip.classList.toggle("single-panel", stripCount === 1);
    }

    toggleEl("card-tasks", show("tasks"));
    toggleEl("card-parcels", show("parcels"));
    toggleEl("card-weather", show("weather"));
    toggleEl("card-dinner", show("dinner"));
    toggleEl("card-calendar", show("calendar"));
    toggleEl("card-news", show("news"));
    toggleEl("card-smarthome", show("smarthome"));
    toggleEl("ticker-bar", show("ticker"));
    $("tv-shell")?.classList.toggle("no-ticker", !show("ticker"));

    const split = $("card-dinner-cal");
    if (split) {
      const splitCount = (show("dinner") ? 1 : 0) + (show("calendar") ? 1 : 0);
      split.classList.toggle("widget-hidden", splitCount === 0);
      split.classList.toggle("single-panel", splitCount === 1);
    }

    // Auto-reflow 12-column grid if an entire column is hidden
    const customList = dashboardData?.custom_widgets || [];
    const hasCustomIn = (col) => customList.some((w) => w.column === col);
    const leftOn = show("tasks") || hasCustomIn("left");
    const centerOn =
      show("parcels") || show("weather") || show("dinner") || show("calendar") || hasCustomIn("center");
    const rightOn = show("news") || show("smarthome") || hasCustomIn("right");

    toggleEl("col-left", leftOn);
    toggleEl("center-column", centerOn);
    toggleEl("col-right", rightOn);

    const activeCols = [
      leftOn ? { el: $("col-left"), base: 4 } : null,
      centerOn ? { el: $("center-column"), base: 5 } : null,
      rightOn ? { el: $("col-right"), base: 3 } : null,
    ].filter(Boolean);

    if (activeCols.length === 1) {
      activeCols[0].el.style.gridColumn = "span 12";
    } else if (activeCols.length === 2) {
      const total = activeCols[0].base + activeCols[1].base;
      const s0 = Math.round((activeCols[0].base / total) * 12);
      activeCols[0].el.style.gridColumn = `span ${s0}`;
      activeCols[1].el.style.gridColumn = `span ${12 - s0}`;
    } else if (activeCols.length === 3) {
      activeCols[0].el.style.gridColumn = "span 4";
      activeCols[1].el.style.gridColumn = "span 5";
      activeCols[2].el.style.gridColumn = "span 3";
    }
  }

  function renderSmartHome(data) {
    const sh = data.smarthome;
    const iaqBadge = $("sh-iaq-badge");
    iaqBadge.textContent = `IAQ ${sh.iaq_label}`;
    iaqBadge.className = `card-badge ${sh.iaq_level === "good" ? "emerald" : "amber"}`;

    const net = Number(sh.net_solar_kw || 0);
    const energyEl = $("sh-energy-val");
    energyEl.textContent = `${sh.solar_kw} / ${sh.energy_kw} kW`;
    energyEl.className = `sh-val ${net >= 0 ? "good" : "warn"}`;

    const iaqEl = $("sh-iaq-val");
    iaqEl.textContent = `${Math.round(sh.co2_ppm)} ppm • ${sh.pm25} µg`;
    iaqEl.className = `sh-val ${sh.iaq_level}`;

    // Render SVG energy sparkline
    const hist = sh.energy_history && sh.energy_history.length >= 2 ? sh.energy_history : [1.8, 2.2, 2.5, 2.4];
    const maxV = Math.max(...hist, 4);
    const minV = Math.min(...hist, 0);
    const span = Math.max(0.5, maxV - minV);
    const pts = hist.map((v, i) => {
      const x = (i / (hist.length - 1)) * 240;
      const y = 38 - ((v - minV) / span) * 32;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    const areaPts = `0,42 ${pts.join(" ")} 240,42`;
    $("energy-spark").innerHTML = `
      <defs>
        <linearGradient id="sparkGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#38bdf8" stop-opacity="0.42"/>
          <stop offset="100%" stop-color="#38bdf8" stop-opacity="0.02"/>
        </linearGradient>
      </defs>
      <polygon points="${areaPts}" fill="url(#sparkGrad)"/>
      <polyline points="${pts.join(" ")}" fill="none" stroke="#38bdf8" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
    `;

    const secBanner = $("security-banner");
    secBanner.className = `security-banner ${sh.security_all_ok ? "secure" : "open"}`;
    $("security-text").textContent = sh.security_all_ok
      ? `🔒 ${sh.security_summary}`
      : `⚠ ${sh.security_summary}`;
    $("security-mode").textContent = sh.alarm_mode || "Home";
  }

  function renderTicker(data) {
    const items = data.ticker || [];
    if (!items.length) return;
    const renderSet = () =>
      items
        .map((it) => {
          const tagCls = it.tag.toLowerCase();
          return `
            <span class="ticker-item">
              <span class="ticker-tag ${escapeHtml(tagCls)}">${escapeHtml(it.tag)}</span>
              <span>${escapeHtml(it.text)}</span>
            </span>
          `;
        })
        .join("");

    // Duplicate track content for seamless infinite CSS marquee loop
    $("ticker-track").innerHTML = renderSet() + renderSet();
  }

  function renderCustomWidgets(data) {
    // Remove previously rendered custom widgets before re-rendering
    document.querySelectorAll(".custom-widget-card").forEach((el) => el.remove());

    const colMap = {
      left: $("col-left"),
      center: $("center-column"),
      right: $("col-right"),
    };

    const icons = { note: "📝", countdown: "⏳", qr: "🔗", embed: "🌐" };
    const badges = { note: "Note", countdown: "Countdown", qr: "Scan QR", embed: "Live View" };

    (data.custom_widgets || []).forEach((w) => {
      const targetCol = colMap[w.column] || colMap.left;
      if (!targetCol) return;

      let bodyHtml = "";
      if (w.type === "countdown") {
        const targetTs = Date.parse(w.target_date || "");
        const days = Number.isFinite(targetTs)
          ? Math.max(0, Math.ceil((targetTs - Date.now()) / (1000 * 60 * 60 * 24)))
          : 0;
        bodyHtml = `
          <div class="cw-countdown-row">
            <div>
              <div class="cw-countdown-num">${days} ${days === 1 ? "Day" : "Days"}</div>
              <div class="metric-sub">${escapeHtml(w.content || w.target_date || "Upcoming")}</div>
            </div>
            <span class="card-badge accent">${escapeHtml(w.target_date || "")}</span>
          </div>`;
      } else if (w.type === "qr") {
        const qrUrl = w.url || w.content || window.location.origin;
        bodyHtml = `
          <div class="cw-qr-row">
            <div class="cw-note-body">${escapeHtml(w.content || qrUrl)}</div>
            <div class="qr-frame">${window.TVQR.toSvg(qrUrl, { size: 64 })}</div>
          </div>`;
      } else if (w.type === "embed" && w.url) {
        bodyHtml = `<iframe class="cw-embed-frame" src="${escapeHtml(w.url)}" loading="lazy" referrerpolicy="no-referrer"></iframe>`;
      } else {
        bodyHtml = `<div class="cw-note-body">${escapeHtml(w.content || "")}</div>`;
      }

      const card = document.createElement("article");
      card.className = "tv-card custom-widget-card";
      card.innerHTML = `
        <div class="card-header">
          <div class="card-title-group">
            <span class="card-icon">${icons[w.type] || "🧩"}</span>
            <h2 class="card-title">${escapeHtml(w.title)}</h2>
          </div>
          <span class="card-badge">${badges[w.type] || "Custom"}</span>
        </div>
        ${bodyHtml}
      `;
      targetCol.appendChild(card);
    });
  }

  // -------------------------------------------------------------------------
  // OLED Burn-In Protection: Pixel Shift + Ambient Screensaver
  // -------------------------------------------------------------------------
  function configurePixelShift(cfg) {
    if (pixelShiftTimer) clearInterval(pixelShiftTimer);
    if (!cfg || !cfg.enabled) {
      document.documentElement.style.setProperty("--shift-x", "0px");
      document.documentElement.style.setProperty("--shift-y", "0px");
      return;
    }
    const maxPx = Math.max(1, Math.min(8, Number(cfg.max_px || 4)));
    const intervalMs = Math.max(15000, Number(cfg.interval_sec || 180) * 1000);
    const offsets = [
      [0, 0],
      [maxPx, 0],
      [maxPx, maxPx],
      [0, maxPx],
      [-maxPx, maxPx],
      [-maxPx, 0],
      [-maxPx, -maxPx],
      [0, -maxPx],
    ];
    let step = 0;
    pixelShiftTimer = setInterval(() => {
      step = (step + 1) % offsets.length;
      document.documentElement.style.setProperty("--shift-x", `${offsets[step][0]}px`);
      document.documentElement.style.setProperty("--shift-y", `${offsets[step][1]}px`);
    }, intervalMs);
  }

  function setScreensaver(active) {
    const overlay = $("screensaver");
    overlay.classList.toggle("active", Boolean(active));

    if (photoCycleTimer) {
      clearInterval(photoCycleTimer);
      photoCycleTimer = null;
    }

    if (active) {
      const photos = dashboardData?.meta?.screensaver?.photos || [];
      const bg = $("screensaver-bg");
      const earth = $("screensaver-earth");
      const meta = $("ss-meta");
      const w = dashboardData?.weather;
      const weatherSummary = w ? `${w.temp}${w.unit} • ${w.condition}` : "Ambient Mode";

      const updateSlide = () => {
        // Slowly drift screensaver clock to protect OLED pixels
        const dx = Math.round((Math.random() - 0.5) * 90);
        const dy = Math.round((Math.random() - 0.5) * 60);
        $("screensaver-float").style.transform = `translate3d(${dx}px, ${dy}px, 0)`;

        if (photos.length > 0) {
          earth.style.display = "none";
          const photo = photos[photoIdx % photos.length];
          photoIdx++;
          bg.style.backgroundImage = `url('${photo.url}')`;
          meta.textContent = `${weatherSummary} • Family Photo Frame`;
        } else {
          bg.style.backgroundImage = "none";
          earth.style.display = "block";
          meta.textContent = `${weatherSummary} • Ambient Earth • OLED Protection Active`;
        }
      };

      updateSlide();
      photoCycleTimer = setInterval(updateSlide, 18000);
    }
  }

  function checkIdleScreensaver() {
    const cfg = dashboardData?.meta?.screensaver;
    if (!cfg) return;
    if (cfg.active || localScreensaverOverride) {
      setScreensaver(true);
      return;
    }
    const idleMin = Number(cfg.idle_minutes || 30);
    if (idleMin > 0 && Date.now() - lastActivityAt > idleMin * 60 * 1000) {
      setScreensaver(true);
    }
  }

  // -------------------------------------------------------------------------
  // Data Fetching, SSE Push, and Keyboard / Click Controls
  // -------------------------------------------------------------------------
  async function fetchDashboard(force = false) {
    try {
      const resp = await fetch(`/api/dashboard${force ? "?refresh=true" : ""}`, { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      dashboardData = data;
      lastFetchOk = true;

      applyDaypart(data.daypart);
      applyWidgetVisibility(data.meta?.visible_widgets);
      renderTopBar(data);
      renderMarkets(data);
      renderWeekendEvents(data);
      renderTasks(data);
      renderWeatherAndCommute(data);
      renderParcels(data);
      renderKitchenAndCalendar(data);
      renderNews(data);
      renderSmartHome(data);
      renderCustomWidgets(data);
      renderTicker(data);
      updateClockAndTimers();
      configurePixelShift(data.meta.pixel_shift);

      if (data.meta.screensaver.active) {
        setScreensaver(true);
      } else if (!localScreensaverOverride) {
        setScreensaver(false);
      }
    } catch (err) {
      console.error("Dashboard refresh error:", err);
      if (!lastFetchOk) {
        $("top-alert-text").textContent = "Reconnecting to local Pi server...";
      }
    }
  }

  function connectSSE() {
    const es = new EventSource("/api/events");
    es.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        if (msg.type && msg.type !== "connected") {
          fetchDashboard(false);
        }
      } catch (_) {}
    };
    es.onerror = () => {
      es.close();
      setTimeout(connectSSE, 5000);
    };
  }

  async function setDaypartOverride(mode) {
    await fetch("/api/settings", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ daypart_override: mode }),
    });
    fetchDashboard(false);
  }

  // Fullscreen toggle (hides browser URL bar & tabs completely)
  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  }

  function syncFullscreenButton() {
    const isFs = Boolean(document.fullscreenElement);
    const btn = $("fullscreen-btn");
    if (btn) btn.classList.toggle("is-fullscreen", isFs);
    const drawerFsBtn = $("drawer-fullscreen-btn");
    if (drawerFsBtn) drawerFsBtn.textContent = isFs ? "✕ Exit Fullscreen" : "⛶ Fullscreen";
  }

  function setDrawerOpen(open) {
    const backdrop = $("control-drawer-backdrop");
    if (!backdrop) return;
    const iframe = $("drawer-iframe");
    if (open && iframe && !iframe.getAttribute("src")) {
      iframe.setAttribute("src", "/manage");
    }
    backdrop.classList.toggle("open", open);
    backdrop.setAttribute("aria-hidden", open ? "false" : "true");
  }

  $("fullscreen-btn")?.addEventListener("click", toggleFullscreen);
  $("drawer-fullscreen-btn")?.addEventListener("click", toggleFullscreen);
  $("companion-btn")?.addEventListener("click", () => setDrawerOpen(true));
  $("drawer-close-btn")?.addEventListener("click", () => setDrawerOpen(false));
  $("control-drawer-backdrop")?.addEventListener("click", (e) => {
    if (e.target === $("control-drawer-backdrop")) setDrawerOpen(false);
  });
  document.addEventListener("fullscreenchange", syncFullscreenButton);
  syncFullscreenButton();

  // Click Daypart pill to cycle Auto -> Morning -> Afternoon -> Evening
  $("daypart-pill").addEventListener("click", () => {
    const order = ["auto", "morning", "afternoon", "evening"];
    const cur = dashboardData?.daypart?.override || "auto";
    const next = order[(order.indexOf(cur) + 1) % order.length];
    setDaypartOverride(next);
  });

  // Wake screensaver on click
  $("screensaver").addEventListener("click", async () => {
    localScreensaverOverride = false;
    lastActivityAt = Date.now();
    setScreensaver(false);
    if (dashboardData?.meta?.screensaver?.active) {
      await fetch("/api/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ screensaver_active: false }),
      });
    }
  });

  // Keyboard shortcuts for remote/testing: C=Controls Drawer, F=Fullscreen, M=Morning, A=Afternoon, E=Evening, 0=Auto, S=Screensaver, R=Refresh
  document.addEventListener("keydown", (e) => {
    lastActivityAt = Date.now();
    if (e.key === "Escape") {
      setDrawerOpen(false);
      return;
    }
    if (e.key === "c" || e.key === "C") {
      const isOpen = $("control-drawer-backdrop")?.classList.contains("open");
      setDrawerOpen(!isOpen);
      return;
    }
    if (e.key === "f" || e.key === "F") {
      toggleFullscreen();
      return;
    }
    if (e.key === "s" || e.key === "S") {
      localScreensaverOverride = !localScreensaverOverride;
      setScreensaver(localScreensaverOverride);
      return;
    }
    if (localScreensaverOverride) {
      localScreensaverOverride = false;
      setScreensaver(false);
      return;
    }
    if (e.key === "m" || e.key === "M") setDaypartOverride("morning");
    if (e.key === "a" || e.key === "A") setDaypartOverride("afternoon");
    if (e.key === "e" || e.key === "E") setDaypartOverride("evening");
    if (e.key === "0") setDaypartOverride("auto");
    if (e.key === "r" || e.key === "R") fetchDashboard(true);
  });

  // Bootstrap
  updateClockAndTimers();
  setInterval(updateClockAndTimers, 1000);
  fetchDashboard(false);
  setInterval(() => fetchDashboard(false), 60 * 1000);
  screensaverTimer = setInterval(checkIdleScreensaver, 60 * 1000);
  connectSSE();
})();
