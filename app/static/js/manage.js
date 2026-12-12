(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  let state = null;

  function toast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.add("show");
    setTimeout(() => el.classList.remove("show"), 2000);
  }

  async function api(url, method = "GET", body = null) {
    const opts = { method, headers: { "Content-Type": "application/json" } };
    if (body !== null) opts.body = JSON.stringify(body);
    const resp = await fetch(url, opts);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    return resp.json();
  }

  async function loadAll() {
    const [dash, cfg] = await Promise.all([api("/api/dashboard"), api("/api/settings")]);
    state = { dash, prefs: cfg.preferences };
    render();
  }

  const WIDGET_META = [
    ["markets", "📈 Markets & Stocks"],
    ["weekend_events", "🎉 Weekend Events"],
    ["tasks", "✓ Tasks & Chores"],
    ["parcels", "📦 Parcel Tracker"],
    ["weather", "⛅ Weather & Commute"],
    ["dinner", "🍽 What's for Dinner"],
    ["calendar", "📅 Today's Agenda"],
    ["news", "📰 Local News"],
    ["smarthome", "⚡ Home & Energy"],
    ["ticker", "📜 Bottom Ticker"],
  ];

  function render() {
    const { dash, prefs } = state;

    // Widget Show/Hide Toggles
    const vis = prefs.visible_widgets || {};
    $("widget-toggles").innerHTML = WIDGET_META.map(([key, label]) => {
      const on = vis[key] !== false;
      return `<button type="button" class="btn widget-toggle ${on ? "on" : "off"}" data-widget-key="${key}">
        <span>${label}</span>
        <span>${on ? "ON" : "OFF"}</span>
      </button>`;
    }).join("");

    // Local City News Toggle
    const localOn = prefs.local_news_enabled !== false;
    $("toggle-local-news").textContent = `📰 Local City News (${prefs.city_name || "City"}): ${localOn ? "ON" : "OFF"}`;
    $("toggle-local-news").className = `btn ${localOn ? "success" : ""}`;

    // Stock Watchlist Chips
    const watchlist = prefs.watchlist || [];
    $("watchlist-chips").innerHTML = watchlist
      .map(
        (sym) =>
          `<span class="chip">${sym} <button type="button" data-remove-stock="${sym}" title="Remove">✕</button></span>`
      )
      .join("");

    // Custom User Widgets
    const customWidgets = dash.custom_widgets || [];
    $("manage-custom-widgets").innerHTML = customWidgets
      .map(
        (w) => `
      <div class="row-item">
        <div>
          <div class="row-title">${w.title}</div>
          <div class="row-sub">${w.type.toUpperCase()} • ${w.column} column ${w.content ? "• " + w.content : ""}</div>
        </div>
        <button class="btn danger" data-del-cw="${w.id}">Remove</button>
      </div>`
      )
      .join("");

    // Suggested Local Weekend Events (1-click pin)
    const suggestions = dash.weekend_events?.suggestions || [];
    $("suggested-we-list").innerHTML = suggestions
      .slice(0, 5)
      .map(
        (ev, idx) => `
      <div class="row-item">
        <div>
          <div class="row-title">✨ ${ev.title}</div>
          <div class="row-sub">${ev.when} • ${ev.venue}</div>
        </div>
        <button type="button" class="btn success" data-pin-suggestion="${idx}">+ Pin</button>
      </div>`
      )
      .join("");

    // Custom Pinned Weekend Events
    const customWe = (dash.weekend_events?.items || []).filter((e) => e.source === "custom");
    $("manage-we-list").innerHTML = customWe
      .map(
        (ev) => `
      <div class="row-item">
        <div>
          <div class="row-title">📌 ${ev.title}</div>
          <div class="row-sub">${ev.when} • ${ev.venue}</div>
        </div>
        <button class="btn danger" data-del-we="${ev.id}">✕</button>
      </div>`
      )
      .join("");

    // Daypart buttons
    document.querySelectorAll("#daypart-buttons [data-mode]").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-mode") === (prefs.daypart_override || "auto"));
    });

    $("toggle-screensaver").textContent = prefs.screensaver_active
      ? "☀ Wake TV from Screensaver"
      : "🖼 Start Ambient Screensaver";
    $("toggle-pixel-shift").textContent = `🛡 Pixel Shift: ${prefs.pixel_shift_enabled ? "ON" : "OFF"}`;

    // Tasks
    const allTasks = [...(dash.tasks.daily || []), ...(dash.tasks.winddown || [])].filter(
      (t) => t.source === "local"
    );
    $("manage-task-list").innerHTML = allTasks
      .map(
        (t) => `
      <div class="row-item ${t.completed ? "done" : ""}">
        <div>
          <div class="row-title">${t.title}</div>
          <div class="row-sub">${t.assignee} • ${t.due} • ${t.category === "winddown" ? "Wind-Down" : "Daily"}</div>
        </div>
        <div class="row-actions">
          <button class="btn success" data-toggle-task="${t.id}">${t.completed ? "Undo" : "Done"}</button>
          <button class="btn danger" data-del-task="${t.id}">✕</button>
        </div>
      </div>`
      )
      .join("");

    // Parcels
    $("manage-parcel-list").innerHTML = (dash.parcels.items || [])
      .map(
        (p) => `
      <div class="row-item">
        <div>
          <div class="row-title">${p.carrier}: ${p.title}</div>
          <div class="row-sub">${p.status_label} • ${p.eta}</div>
        </div>
        <div class="row-actions">
          <button class="btn" data-out-parcel="${p.id}">Out Now</button>
          <button class="btn danger" data-del-parcel="${p.id}">✕</button>
        </div>
      </div>`
      )
      .join("");

    // Meal & Timers
    if (dash.kitchen.today_meal) {
      $("meal-title").value = dash.kitchen.today_meal.title || "";
      $("meal-prep").value = dash.kitchen.today_meal.prep_time || "30 min";
      $("meal-notes").value = dash.kitchen.today_meal.notes || "";
    }
    $("manage-timer-list").innerHTML = (dash.kitchen.timers || [])
      .map(
        (t) => `
      <div class="row-item">
        <div>
          <div class="row-title">⏱ ${t.label}</div>
          <div class="row-sub">${Math.ceil(t.remaining_seconds / 60)} min remaining</div>
        </div>
        <button class="btn danger" data-del-timer="${t.id}">Cancel</button>
      </div>`
      )
      .join("");

    // Smart Home
    const sh = dash.smarthome;
    $("toggle-front-door").textContent = sh.front_door_locked ? "🔒 Front Door: Locked" : "🔓 Front Door: Unlocked";
    $("toggle-front-door").className = `btn ${sh.front_door_locked ? "success" : "danger"}`;
    $("toggle-garage").textContent = sh.garage_closed ? "🏠 Garage: Closed" : "⚠ Garage: Open";
    $("toggle-garage").className = `btn ${sh.garage_closed ? "success" : "danger"}`;

    // Settings
    $("set-household").value = prefs.household_name || "";
    $("set-city").value = prefs.city_name || "";
    $("set-zip").value = prefs.zip_code || "";
    $("set-lat").value = prefs.latitude ?? "";
    $("set-lon").value = prefs.longitude ?? "";
    $("set-unit").value = prefs.temp_unit || "fahrenheit";
    $("set-clock").value = prefs.clock_format || "12h";

    bindDynamicButtons();
  }

  function bindDynamicButtons() {
    document.querySelectorAll("[data-widget-key]").forEach((btn) => {
      btn.onclick = async () => {
        const key = btn.getAttribute("data-widget-key");
        const cur = state.prefs.visible_widgets?.[key] !== false;
        await api("/api/settings", "PATCH", { visible_widgets: { [key]: !cur } });
        toast(`${!cur ? "Shown" : "Hidden"} on TV`);
        loadAll();
      };
    });
    document.querySelectorAll("[data-remove-stock]").forEach((btn) => {
      btn.onclick = async () => {
        const sym = btn.getAttribute("data-remove-stock");
        const next = (state.prefs.watchlist || []).filter((s) => s !== sym);
        await api("/api/settings", "PATCH", { watchlist: next });
        toast(`Removed ${sym}`);
        loadAll();
      };
    });
    document.querySelectorAll("[data-del-we]").forEach((btn) => {
      btn.onclick = async () => {
        await api(`/api/weekend-events/${btn.getAttribute("data-del-we")}`, "DELETE");
        toast("Weekend event removed");
        loadAll();
      };
    });
    document.querySelectorAll("[data-pin-suggestion]").forEach((btn) => {
      btn.onclick = async () => {
        const idx = Number(btn.getAttribute("data-pin-suggestion"));
        const ev = (state.dash.weekend_events?.suggestions || [])[idx];
        if (!ev) return;
        await api("/api/weekend-events", "POST", {
          title: ev.title,
          when: ev.when || "This Weekend",
          venue: ev.venue || "",
          category: ev.category || "Weekend",
          url: ev.url || "",
        });
        toast(`Pinned "${ev.title}" to TV!`);
        loadAll();
      };
    });
    document.querySelectorAll("[data-del-cw]").forEach((btn) => {
      btn.onclick = async () => {
        await api(`/api/widgets/${btn.getAttribute("data-del-cw")}`, "DELETE");
        toast("Custom widget removed from TV");
        loadAll();
      };
    });
    document.querySelectorAll("[data-toggle-task]").forEach((btn) => {
      btn.onclick = async () => {
        await api(`/api/tasks/${btn.getAttribute("data-toggle-task")}`, "PATCH", {});
        toast("Task updated on TV");
        loadAll();
      };
    });
    document.querySelectorAll("[data-del-task]").forEach((btn) => {
      btn.onclick = async () => {
        await api(`/api/tasks/${btn.getAttribute("data-del-task")}`, "DELETE");
        toast("Task removed");
        loadAll();
      };
    });
    document.querySelectorAll("[data-out-parcel]").forEach((btn) => {
      btn.onclick = async () => {
        await api(`/api/parcels/${btn.getAttribute("data-out-parcel")}`, "PATCH", {
          status: "out_for_delivery",
          eta: "Today",
          last_location: "Out for delivery with local courier",
        });
        toast("Parcel marked Out for Delivery!");
        loadAll();
      };
    });
    document.querySelectorAll("[data-del-parcel]").forEach((btn) => {
      btn.onclick = async () => {
        await api(`/api/parcels/${btn.getAttribute("data-del-parcel")}`, "DELETE");
        toast("Parcel removed");
        loadAll();
      };
    });
    document.querySelectorAll("[data-del-timer]").forEach((btn) => {
      btn.onclick = async () => {
        await api(`/api/timers/${btn.getAttribute("data-del-timer")}`, "DELETE");
        toast("Timer cancelled");
        loadAll();
      };
    });
  }

  // Static listeners
  document.querySelectorAll("#daypart-buttons [data-mode]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const mode = btn.getAttribute("data-mode");
      await api("/api/settings", "PATCH", { daypart_override: mode });
      toast(`Daypart set to ${mode}`);
      loadAll();
    });
  });

  $("toggle-screensaver").addEventListener("click", async () => {
    const next = !state.prefs.screensaver_active;
    await api("/api/settings", "PATCH", { screensaver_active: next });
    toast(next ? "Ambient screensaver started" : "Dashboard awake");
    loadAll();
  });

  $("toggle-pixel-shift").addEventListener("click", async () => {
    const next = !state.prefs.pixel_shift_enabled;
    await api("/api/settings", "PATCH", { pixel_shift_enabled: next });
    toast(`Pixel shift ${next ? "enabled" : "disabled"}`);
    loadAll();
  });

  $("task-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/tasks", "POST", {
      title: $("task-title").value,
      assignee: $("task-assignee").value,
      due: $("task-due").value,
      category: $("task-category").value,
    });
    $("task-title").value = "";
    toast("Added task to TV!");
    loadAll();
  });

  $("parcel-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/parcels", "POST", {
      title: $("parcel-title").value,
      carrier: $("parcel-carrier").value,
      tracking_number: $("parcel-tracking").value,
      status: $("parcel-status").value,
      eta: $("parcel-eta").value,
    });
    $("parcel-title").value = "";
    $("parcel-tracking").value = "";
    toast("Parcel added to TV!");
    loadAll();
  });

  $("meal-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/kitchen/today", "PUT", {
      title: $("meal-title").value,
      prep_time: $("meal-prep").value,
      notes: $("meal-notes").value,
    });
    toast("Dinner plan updated!");
    loadAll();
  });

  document.querySelectorAll("[data-quick-timer]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await api("/api/timers", "POST", {
        label: btn.getAttribute("data-timer-name"),
        minutes: Number(btn.getAttribute("data-quick-timer")),
      });
      toast("Cooking timer started on TV!");
      loadAll();
    });
  });

  $("toggle-front-door").addEventListener("click", async () => {
    const next = !state.dash.smarthome.front_door_locked;
    await api("/api/smarthome", "PATCH", { front_door_locked: next });
    toast(next ? "Front door locked" : "Front door unlocked");
    loadAll();
  });

  $("toggle-garage").addEventListener("click", async () => {
    const next = !state.dash.smarthome.garage_closed;
    await api("/api/smarthome", "PATCH", { garage_closed: next });
    toast(next ? "Garage closed" : "Garage open alert");
    loadAll();
  });

  $("city-lookup-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const loc = await api("/api/location/lookup", "POST", { query: $("city-query").value });
      await api("/api/settings", "PATCH", {
        city_name: loc.city_name,
        zip_code: loc.zip_code || "",
        latitude: loc.latitude,
        longitude: loc.longitude,
      });
      $("city-query").value = "";
      toast(`Switched TV to ${loc.city_name}!`);
      loadAll();
    } catch (err) {
      toast("City/ZIP not found — try e.g. 15108");
    }
  });

  $("toggle-local-news").addEventListener("click", async () => {
    const next = state.prefs.local_news_enabled === false;
    await api("/api/settings", "PATCH", { local_news_enabled: next });
    toast(`Local city news ${next ? "enabled" : "disabled"}`);
    loadAll();
  });

  $("stock-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const sym = $("stock-symbol").value.trim().toUpperCase();
    if (!sym) return;
    const list = Array.from(new Set([...(state.prefs.watchlist || []), sym]));
    await api("/api/settings", "PATCH", { watchlist: list });
    $("stock-symbol").value = "";
    toast(`Added ${sym} to Markets!`);
    loadAll();
  });

  $("custom-widget-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/widgets", "POST", {
      type: $("cw-type").value,
      title: $("cw-title").value,
      column: $("cw-column").value,
      content: $("cw-content").value,
      target_date: $("cw-date").value,
      url: $("cw-url").value,
    });
    $("cw-title").value = "";
    $("cw-content").value = "";
    $("cw-url").value = "";
    toast("Added widget to TV screen!");
    loadAll();
  });

  $("weekend-event-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/weekend-events", "POST", {
      title: $("we-title").value,
      when: $("we-when").value,
      venue: $("we-venue").value,
    });
    $("we-title").value = "";
    $("we-venue").value = "";
    toast("Pinned weekend event to TV!");
    loadAll();
  });

  $("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/settings", "PATCH", {
      household_name: $("set-household").value,
      city_name: $("set-city").value,
      zip_code: $("set-zip").value,
      latitude: Number($("set-lat").value),
      longitude: Number($("set-lon").value),
      temp_unit: $("set-unit").value,
      clock_format: $("set-clock").value,
    });
    toast("Preferences saved!");
    loadAll();
  });

  loadAll();
})();
