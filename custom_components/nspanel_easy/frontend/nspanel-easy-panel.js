/*
 * NSPanels sidebar page of the NSPanel Easy integration.
 *
 * One bundle, edited directly (no build step), see docs/adr/0010. Checked in CI
 * with `node --check`. Data comes from the websocket commands in websocket.py:
 *   nspanel_easy/subscribe     all panels, again after every change
 *   nspanel_easy/panel/resync  send the settings again (admin)
 */

const VERSION = "0.2.1";

const TEXTS = {
  en: {
    title: "NSPanels",
    tab_overview: "Overview",
    tab_attention: "Needs attention",
    search: "Search a panel, area or profile",
    panels_one: "{n} panel",
    panels: "{n} panels",
    online: "{n} online",
    attention_one: "{n} needs attention",
    attention: "{n} need attention",
    all_ok: "Everything is fine",
    no_panels: "No panels set up yet. Add an NSPanel under Settings \u2192 Devices & services \u2192 NSPanel Easy.",
    no_match: "No panel matches your search.",
    no_attention: "All panels are online and compatible.",
    no_profile: "No profile",
    no_floor: "No floor",
    tab_general: "General",
    admin_only: "Only administrators see this page",
    admin_only_hint: "Off: every user sees the overview; only administrators can change settings. On: the page disappears from the sidebar of other users.",
    saved: "Saved",
    version: "Integration {v}",
    no_area: "No area",
    by_profile: "Per profile",
    by_floor: "Per floor",
    select_all: "Select all",
    select_none: "Select none",
    resync: "Send settings again",
    resync_n: "Send settings again ({n})",
    resync_done: "Settings sent again to {ok} of {n} panels.",
    resync_failed: "Could not send the settings: {error}",
    device: "Device",
    settings: "Settings",
    online_state: "Online",
    offline_state: "Offline",
    not_loaded: "Not loaded",
    firmware: "Firmware",
    last_sent: "Settings sent",
    never: "not yet",
    overrides_one: "{n} own setting",
    overrides: "{n} own settings",
    just_now: "just now",
    minutes_ago: "{n} min ago",
    hours_ago: "{n} h ago",
    days_ago: "{n} d ago",
    loading: "Loading\u2026",
    result_ok: "sent",
    result_not_connected: "not connected",
    result_not_loaded: "not loaded",
    result_not_found: "not found",
    compat_unknown: "Waiting for panel",
    compat_compatible: "Compatible",
    compat_firmware_unknown: "Firmware unknown",
    compat_firmware_outdated: "Firmware outdated",
    compat_integration_outdated: "Integration outdated",
  },
  nl: {
    title: "NSPanels",
    tab_overview: "Overzicht",
    tab_attention: "Aandacht nodig",
    search: "Zoek een paneel, ruimte of profiel",
    panels_one: "{n} paneel",
    panels: "{n} panelen",
    online: "{n} online",
    attention_one: "{n} vraagt aandacht",
    attention: "{n} vragen aandacht",
    all_ok: "Alles in orde",
    no_panels: "Nog geen panelen ingesteld. Voeg een NSPanel toe via Instellingen \u2192 Apparaten & diensten \u2192 NSPanel Easy.",
    no_match: "Geen paneel gevonden voor je zoekopdracht.",
    no_attention: "Alle panelen zijn online en compatibel.",
    no_profile: "Geen profiel",
    no_floor: "Geen etage",
    tab_general: "Algemeen",
    admin_only: "Alleen beheerders zien deze pagina",
    admin_only_hint: "Uit: iedere gebruiker ziet het overzicht; alleen beheerders kunnen instellingen wijzigen. Aan: de pagina verdwijnt uit de zijbalk van andere gebruikers.",
    saved: "Opgeslagen",
    version: "Integratie {v}",
    no_area: "Geen ruimte",
    by_profile: "Per profiel",
    by_floor: "Per etage",
    select_all: "Alles selecteren",
    select_none: "Niets selecteren",
    resync: "Instellingen opnieuw sturen",
    resync_n: "Instellingen opnieuw sturen ({n})",
    resync_done: "Instellingen opnieuw gestuurd naar {ok} van {n} panelen.",
    resync_failed: "Instellingen sturen mislukt: {error}",
    device: "Apparaat",
    settings: "Instellingen",
    online_state: "Online",
    offline_state: "Offline",
    not_loaded: "Niet geladen",
    firmware: "Firmware",
    last_sent: "Instellingen gestuurd",
    never: "nog niet",
    overrides_one: "{n} eigen instelling",
    overrides: "{n} eigen instellingen",
    just_now: "zojuist",
    minutes_ago: "{n} min geleden",
    hours_ago: "{n} uur geleden",
    days_ago: "{n} d geleden",
    loading: "Laden\u2026",
    result_ok: "gestuurd",
    result_not_connected: "niet verbonden",
    result_not_loaded: "niet geladen",
    result_not_found: "niet gevonden",
    compat_unknown: "Wacht op paneel",
    compat_compatible: "Compatibel",
    compat_firmware_unknown: "Firmware onbekend",
    compat_firmware_outdated: "Firmware verouderd",
    compat_integration_outdated: "Integratie verouderd",
  },
};

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** A panel needs attention when it is not loaded, offline or not compatible. */
const needsAttention = (p) => !p.loaded || !p.available || !["compatible", "unknown"].includes(p.compatibility);

const tone = (panels) => {
  if (panels.some((p) => p.loaded && !["compatible", "unknown"].includes(p.compatibility))) return "alarm";
  if (panels.some(needsAttention)) return "on";
  return "green";
};

class NSPanelEasyPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._panels = null;
    this._tab = "overview";
    this._search = "";
    this._open = new Set();
    this._groupBy = localStorage.getItem("nspanel_easy.group_by") === "floor" ? "floor" : "profile";
    this._selected = new Set();
    this._busy = false;
    this._results = {};
    this._unsub = null;
    this._built = false;
    this._page = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (this._menu) {
      this._menu.hass = hass;
    }
    if (first) {
      this._build();
      this._subscribe();
    }
  }

  get hass() {
    return this._hass;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._menu) {
      this._menu.narrow = narrow;
      this._menu.style.display = narrow ? "" : "none";
    }
  }

  set panel(panel) {
    this._panel = panel;
  }

  connectedCallback() {
    if (this._hass && !this._unsub) this._subscribe();
    this._timer = setInterval(() => this._renderBody(), 60000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    if (this._unsub) {
      this._unsub.then((unsub) => unsub()).catch(() => {});
      this._unsub = null;
    }
  }

  // ----- texts ----------------------------------------------------------

  _t(key, vars = {}) {
    const lang = (this._hass?.locale?.language || this._hass?.language || "en").startsWith("nl") ? "nl" : "en";
    let text = TEXTS[lang][key] ?? TEXTS.en[key] ?? key;
    for (const [k, v] of Object.entries(vars)) text = text.replaceAll(`{${k}}`, v);
    return text;
  }

  _count(key, n) {
    return this._t(n === 1 && TEXTS.en[`${key}_one`] ? `${key}_one` : key, { n });
  }

  _ago(iso) {
    if (!iso) return this._t("never");
    const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (minutes < 1) return this._t("just_now");
    if (minutes < 60) return this._t("minutes_ago", { n: minutes });
    if (minutes < 60 * 24) return this._t("hours_ago", { n: Math.round(minutes / 60) });
    return this._t("days_ago", { n: Math.round(minutes / 1440) });
  }

  // ----- data -----------------------------------------------------------

  _subscribe() {
    if (!this._hass?.connection || this._unsub) return;
    this._unsub = this._hass.connection.subscribeMessage(
      (msg) => {
        this._panels = msg.panels;
        const ids = new Set(this._panels.map((p) => p.entry_id));
        for (const id of [...this._selected]) if (!ids.has(id)) this._selected.delete(id);
        this._render();
      },
      { type: "nspanel_easy/subscribe" },
    );
  }

  async _resync(entryIds) {
    if (!entryIds.length || this._busy) return;
    this._busy = true;
    this._renderBody();
    try {
      const { results } = await this._hass.connection.sendMessagePromise({
        type: "nspanel_easy/panel/resync",
        entry_ids: entryIds,
      });
      this._results = results;
      const ok = Object.values(results).filter((r) => r === "ok").length;
      this._toast(this._t("resync_done", { ok, n: entryIds.length }));
    } catch (err) {
      this._toast(this._t("resync_failed", { error: err?.message || err?.code || err }));
    } finally {
      this._busy = false;
      this._renderBody();
    }
  }

  _toast(message) {
    this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message }, bubbles: true, composed: true }));
  }

  _navigate(path) {
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  _visible() {
    const query = this._search.trim().toLowerCase();
    return (this._panels || []).filter((p) => {
      if (this._tab === "attention" && !needsAttention(p)) return false;
      if (!query) return true;
      return [p.name, p.area, p.profile_name, p.firmware].some((v) => String(v ?? "").toLowerCase().includes(query));
    });
  }

  // ----- render ---------------------------------------------------------

  _build() {
    this.shadowRoot.innerHTML = `
      <style>${STYLE}</style>
      <div class="head">
        <span class="menu"></span>
        <h1>${esc(this._t("title"))}</h1>
        <span class="status" id="status"></span>
      </div>
      <div class="page">
        <div class="tabs" id="tabs"></div>
        <input class="search" id="search" type="search" placeholder="${esc(this._t("search"))}" />
        <div id="body"><p class="empty">${esc(this._t("loading"))}</p></div>
      </div>`;
    const menu = document.createElement("ha-menu-button");
    menu.hass = this._hass;
    menu.narrow = this._narrow;
    menu.style.display = this._narrow ? "" : "none";
    this.shadowRoot.querySelector(".menu").appendChild(menu);
    this._menu = menu;
    this.shadowRoot.getElementById("search").addEventListener("input", (ev) => {
      this._search = ev.target.value;
      this._renderBody();
    });
    this.shadowRoot.addEventListener("click", (ev) => this._onClick(ev));
    this.shadowRoot.addEventListener("change", (ev) => this._onChange(ev));
    this._built = true;
  }

  _render() {
    if (!this._built) return;
    const panels = this._panels || [];
    const online = panels.filter((p) => p.available).length;
    const attention = panels.filter(needsAttention).length;
    this.shadowRoot.getElementById("status").textContent = panels.length
      ? `${this._count("panels", panels.length)} \u00b7 ${this._t("online", { n: online })}`
      : "";
    this.shadowRoot.getElementById("tabs").innerHTML = `
      <button class="tab ${this._tab === "overview" ? "active" : ""}" data-tab="overview">${esc(this._t("tab_overview"))}</button>
      <button class="tab ${this._tab === "attention" ? "active" : ""}" data-tab="attention">${esc(this._t("tab_attention"))}${
        attention ? ` <span class="badge">${attention}</span>` : ""
      }</button>
      ${this._hass?.user?.is_admin ? `<button class="tab ${this._tab === "general" ? "active" : ""}" data-tab="general">${esc(this._t("tab_general"))}</button>` : ""}
      <span class="seg">
        <button class="${this._groupBy === "profile" ? "on" : ""}" data-groupby="profile">${esc(this._t("by_profile"))}</button>
        <button class="${this._groupBy === "floor" ? "on" : ""}" data-groupby="floor">${esc(this._t("by_floor"))}</button>
      </span>
      <span class="chip ${attention ? "warn" : "ok"}">${esc(attention ? this._count("attention", attention) : this._t("all_ok"))}</span>`;
    this._renderBody();
  }

  _renderBody() {
    if (!this._built || this._panels === null) return;
    const body = this.shadowRoot.getElementById("body");
    this.shadowRoot.getElementById("search").style.display = this._tab === "general" ? "none" : "";
    if (this._tab === "general") {
      body.innerHTML = this._renderGeneral();
      return;
    }
    if (!this._panels.length) {
      body.innerHTML = `<p class="empty">${esc(this._t("no_panels"))}</p>`;
      return;
    }
    const visible = this._visible();
    if (!visible.length) {
      body.innerHTML = `<p class="empty">${esc(this._t(this._search ? "no_match" : "no_attention"))}</p>`;
      return;
    }
    const admin = this._hass?.user?.is_admin;
    const byFloor = this._groupBy === "floor";
    const groups = new Map();
    for (const p of visible) {
      const key = byFloor ? `floor:${p.floor ?? ""}` : p.profile_id || "";
      if (!groups.has(key)) {
        groups.set(key, {
          name: byFloor ? p.floor || this._t("no_floor") : p.profile_name || this._t("no_profile"),
          // Floors by level (lowest first), "no floor" last; profiles by name.
          order: byFloor ? (p.floor ? (p.floor_level ?? 0) : Infinity) : 0,
          panels: [],
        });
      }
      groups.get(key).panels.push(p);
    }
    if (byFloor) {
      for (const g of groups.values()) {
        g.panels.sort((a, b) => (a.area || "\uffff").localeCompare(b.area || "\uffff") || a.name.localeCompare(b.name));
      }
    }
    const searching = Boolean(this._search.trim()) || this._tab === "attention";
    const selected = [...this._selected].filter((id) => visible.some((p) => p.entry_id === id));
    const bulk = admin
      ? `<div class="bulk">
          <button class="link" data-act="select-all">${esc(this._t(selected.length === visible.length ? "select_none" : "select_all"))}</button>
          <button class="primary" data-act="resync-selected" ${selected.length && !this._busy ? "" : "disabled"}>
            <ha-icon icon="mdi:sync"></ha-icon>${esc(selected.length ? this._t("resync_n", { n: selected.length }) : this._t("resync"))}
          </button>
        </div>`
      : "";
    body.innerHTML =
      bulk +
      [...groups.entries()]
        .sort((a, b) => a[1].order - b[1].order || a[1].name.localeCompare(b[1].name))
        .map(([key, group]) => this._renderGroup(key, group, searching || this._open.has(key), admin))
        .join("");
  }

  _renderGeneral() {
    if (!this._page) {
      this._loadPage();
      return `<p class="empty">${esc(this._t("loading"))}</p>`;
    }
    return `
      <div class="grp open">
        <div class="grp-head">
          <span class="tile plain"><ha-icon icon="mdi:shield-account"></ha-icon></span>
          <span class="grp-text"><span class="grp-title">${esc(this._t("admin_only"))}</span>
            <span class="grp-sum">${esc(this._t("admin_only_hint"))}</span></span>
          <input type="checkbox" class="switch" data-setting="admin_only" ${this._page.admin_only ? "checked" : ""} />
        </div>
      </div>
      <p class="empty">${esc(this._t("version", { v: VERSION }))}</p>`;
  }

  async _loadPage() {
    if (this._pageLoading) return;
    this._pageLoading = true;
    try {
      this._page = await this._hass.connection.sendMessagePromise({ type: "nspanel_easy/page/settings" });
    } finally {
      this._pageLoading = false;
    }
    this._renderBody();
  }

  async _savePage(changes) {
    try {
      this._page = await this._hass.connection.sendMessagePromise({ type: "nspanel_easy/page/settings/update", ...changes });
      this._toast(this._t("saved"));
    } catch (err) {
      this._toast(this._t("resync_failed", { error: err?.message || err?.code || err }));
    }
    this._renderBody();
  }

  _renderGroup(key, group, open, admin) {
    const panels = group.panels;
    const online = panels.filter((p) => p.available).length;
    const attention = panels.filter(needsAttention).length;
    const latest = panels.map((p) => p.last_settings_sent).filter(Boolean).sort().pop();
    const summary = [
      this._count("panels", panels.length),
      this._t("online", { n: online }),
      attention ? this._count("attention", attention) : null,
      `${this._t("last_sent")} ${this._ago(latest)}`,
    ]
      .filter(Boolean)
      .join(" \u00b7 ");
    return `
      <div class="grp ${open ? "open" : ""}">
        <button class="grp-head" data-group="${esc(key)}">
          <span class="tile ${tone(panels)}"><ha-icon icon="mdi:tablet-dashboard"></ha-icon></span>
          <span class="grp-text"><span class="grp-title">${esc(group.name)}</span><span class="grp-sum">${esc(summary)}</span></span>
          <ha-icon class="chev" icon="mdi:chevron-down"></ha-icon>
        </button>
        ${open ? `<div class="grp-body">${panels.map((p) => this._renderPanel(p, admin)).join("")}</div>` : ""}
      </div>`;
  }

  _renderPanel(p, admin) {
    const state = !p.loaded ? "not_loaded" : p.available ? "online_state" : "offline_state";
    const dot = !p.loaded ? "off" : p.available ? "ok" : "warn";
    const compatOk = ["compatible", "unknown"].includes(p.compatibility);
    const result = this._results[p.entry_id];
    const meta = [
      this._groupBy === "floor" ? p.area || this._t("no_area") : p.area,
      this._groupBy === "floor" ? p.profile_name || this._t("no_profile") : null,
      p.firmware ? `${this._t("firmware")} ${p.firmware.split(" ")[0]}` : null,
      `${this._t("last_sent")} ${this._ago(p.last_settings_sent)}`,
      p.overrides.length ? this._count("overrides", p.overrides.length) : null,
    ]
      .filter(Boolean)
      .join(" \u00b7 ");
    return `
      <div class="row">
        ${admin ? `<input type="checkbox" data-select="${esc(p.entry_id)}" ${this._selected.has(p.entry_id) ? "checked" : ""} />` : ""}
        <span class="dot ${dot}" title="${esc(this._t(state))}"></span>
        <div class="row-text">
          <div class="row-title">${esc(p.name)}
            <span class="chip ${compatOk ? "ok" : "bad"}">${esc(this._t(`compat_${p.compatibility}`))}</span>
            ${result ? `<span class="chip ${result === "ok" ? "ok" : "warn"}">${esc(this._t(`result_${result}`))}</span>` : ""}
          </div>
          <div class="row-meta">${esc(this._t(state))} \u00b7 ${esc(meta)}</div>
        </div>
        <div class="row-actions">
          ${admin ? `<button class="icon" data-act="resync" data-entry="${esc(p.entry_id)}" title="${esc(this._t("resync"))}" ${p.loaded && !this._busy ? "" : "disabled"}><ha-icon icon="mdi:sync"></ha-icon></button>` : ""}
          <button class="icon" data-nav="/config/devices/device/${esc(p.device_id)}" title="${esc(this._t("device"))}"><ha-icon icon="mdi:devices"></ha-icon></button>
          ${admin ? `<button class="icon" data-nav="/config/integrations/integration/nspanel_easy?config_entry=${esc(p.entry_id)}" title="${esc(this._t("settings"))}"><ha-icon icon="mdi:cog"></ha-icon></button>` : ""}
        </div>
      </div>`;
  }

  // ----- events ---------------------------------------------------------

  _onClick(ev) {
    const el = ev.target.closest("button");
    if (!el || el.disabled) return;
    if (el.dataset.groupby) {
      this._groupBy = el.dataset.groupby;
      localStorage.setItem("nspanel_easy.group_by", this._groupBy);
      this._open.clear();
      this._render();
    } else if (el.dataset.tab) {
      this._tab = el.dataset.tab;
      this._render();
    } else if (el.dataset.group !== undefined) {
      const key = el.dataset.group;
      if (this._open.has(key)) this._open.delete(key);
      else this._open.add(key);
      this._renderBody();
    } else if (el.dataset.nav) {
      this._navigate(el.dataset.nav);
    } else if (el.dataset.act === "resync") {
      this._resync([el.dataset.entry]);
    } else if (el.dataset.act === "resync-selected") {
      this._resync(this._visible().map((p) => p.entry_id).filter((id) => this._selected.has(id)));
    } else if (el.dataset.act === "select-all") {
      const visible = this._visible().map((p) => p.entry_id);
      const all = visible.every((id) => this._selected.has(id));
      for (const id of visible) all ? this._selected.delete(id) : this._selected.add(id);
      this._renderBody();
    }
  }

  _onChange(ev) {
    const setting = ev.target.dataset?.setting;
    if (setting) {
      this._savePage({ [setting]: ev.target.checked });
      return;
    }
    const id = ev.target.dataset?.select;
    if (!id) return;
    if (ev.target.checked) this._selected.add(id);
    else this._selected.delete(id);
    this._renderBody();
  }
}

const STYLE = `
  :host { display: block; min-height: 100vh; background: var(--primary-background-color); color: var(--primary-text-color);
    font-family: var(--paper-font-body1_-_font-family, inherit); --tone-on: #f59e0b; --tone-alarm: #ef4444; --tone-green: #22c55e; }
  .head { display: flex; align-items: center; gap: 8px; height: 56px; padding: 0 16px; background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff); position: sticky; top: 0; z-index: 2; }
  .head h1 { font-size: 20px; font-weight: 400; margin: 0; flex: 1; }
  .status { font-size: 14px; opacity: 0.9; }
  .page { max-width: 960px; margin: 0 auto; padding: 16px; container-type: inline-size; }
  .tabs { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; border-bottom: 1px solid var(--divider-color); margin-bottom: 12px; }
  .tab { background: none; border: none; border-bottom: 2px solid transparent; padding: 10px 14px; font: inherit; color: var(--secondary-text-color); cursor: pointer; }
  .tab.active { color: var(--primary-color); border-bottom-color: var(--primary-color); }
  .seg { margin-left: auto; display: inline-flex; border: 1px solid var(--divider-color); border-radius: 16px; overflow: hidden; }
  .seg button { background: none; border: none; padding: 4px 12px; font-size: 13px; color: var(--secondary-text-color); }
  .seg button.on { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .badge { background: var(--tone-on); color: #000; border-radius: 10px; padding: 0 6px; font-size: 12px; }
  .search { width: 100%; box-sizing: border-box; padding: 10px 12px; margin-bottom: 12px; border-radius: 8px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); color: inherit; font: inherit; }
  .bulk { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 12px; flex-wrap: wrap; }
  button { font: inherit; cursor: pointer; }
  button:disabled { opacity: 0.5; cursor: default; }
  .link { background: none; border: none; color: var(--primary-color); padding: 6px 0; }
  .primary { display: inline-flex; align-items: center; gap: 6px; background: var(--primary-color); color: var(--text-primary-color, #fff);
    border: none; border-radius: 8px; padding: 8px 14px; }
  .primary ha-icon { --mdc-icon-size: 18px; }
  .grp { background: var(--card-background-color); border-radius: var(--ha-card-border-radius, 12px); box-shadow: var(--ha-card-box-shadow, none);
    border: 1px solid var(--divider-color); margin-bottom: 12px; overflow: hidden; }
  .grp-head { display: flex; align-items: center; gap: 12px; width: 100%; box-sizing: border-box; padding: 12px 16px; background: none; border: none; color: inherit; text-align: left; }
  .tile { width: 36px; height: 36px; flex: none; border-radius: 10px; display: grid; place-items: center; }
  .tile.plain { background: var(--secondary-background-color); color: var(--secondary-text-color); }
  .switch { width: 20px; height: 20px; flex: none; }
  .tile.green { background: color-mix(in srgb, var(--tone-green) 20%, transparent); color: var(--tone-green); }
  .tile.on { background: color-mix(in srgb, var(--tone-on) 20%, transparent); color: var(--tone-on); }
  .tile.alarm { background: color-mix(in srgb, var(--tone-alarm) 20%, transparent); color: var(--tone-alarm); }
  .grp-text { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  .grp-title { font-weight: 500; }
  .grp-sum { font-size: 13px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .grp.open .grp-sum { white-space: normal; }
  .chev { transition: transform 0.2s; color: var(--secondary-text-color); }
  .grp.open .chev { transform: rotate(180deg); }
  .grp-body { border-top: 1px solid var(--divider-color); }
  .row { display: flex; align-items: center; gap: 12px; padding: 10px 16px; border-bottom: 1px solid var(--divider-color); }
  .row:last-child { border-bottom: none; }
  .row input { width: 18px; height: 18px; flex: none; }
  .dot { width: 10px; height: 10px; border-radius: 50%; flex: none; }
  .dot.ok { background: var(--tone-green); }
  .dot.warn { background: var(--tone-on); }
  .dot.off { background: var(--disabled-text-color, #888); }
  .row-text { flex: 1; min-width: 0; }
  .row-title { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .row-meta { font-size: 13px; color: var(--secondary-text-color); }
  .row-actions { display: flex; gap: 2px; flex: none; }
  .icon { background: none; border: none; color: var(--secondary-text-color); border-radius: 50%; width: 36px; height: 36px; display: grid; place-items: center; }
  .icon:hover:not(:disabled) { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .chip { font-size: 12px; border-radius: 10px; padding: 1px 8px; }
  .chip.ok { background: color-mix(in srgb, var(--tone-green) 18%, transparent); }
  .chip.warn { background: color-mix(in srgb, var(--tone-on) 22%, transparent); }
  .chip.bad { background: color-mix(in srgb, var(--tone-alarm) 22%, transparent); }
  .empty { color: var(--secondary-text-color); text-align: center; padding: 32px 16px; }
  @container (max-width: 520px) { .row-actions .icon[data-nav^="/config/integrations"] { display: none; } }
`;

if (!customElements.get("nspanel-easy-panel")) {
  customElements.define("nspanel-easy-panel", NSPanelEasyPanel);
  console.info(`%c NSPANEL-EASY-PANEL %c ${VERSION} `, "background:#22c55e;color:#000", "");
}
