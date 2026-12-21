/*
 * Wrestling Tracker card for Home Assistant.
 *
 * Shows the upcoming wrestling shows of the Wrestling Tracker integration as
 * glassy dark tiles: promotion logo, day and bell time, countdown, venue and
 * the announced matches. It reads the integration's sensors by their
 * attributes (docs/DATA_CONTRACT.md), never by hard-coded entity IDs, and it
 * never shows results: it only reads the spoiler-safe fields.
 *
 * Served by the integration itself (no separate install). No dependencies.
 */

const CARD_VERSION = "0.4.2";
const SCHEMA = 1;

// Accent colours per promotion (tint of the glow and the divider).
const ACCENTS = {
  wwe: "#e11d2e", aew: "#c9a227", tna: "#3b6fe0", njpw: "#d4d4d8", roh: "#a3233a",
  aaa: "#ef4444", cmll: "#2b7de9", stardom: "#ec4899", ajpw: "#f97316", ddt: "#8b5cf6",
  dragon_gate: "#eab308", gcw: "#a1a1aa", revpro: "#dc2626", mlp: "#e11d48",
};
const SHOW_LABELS = {
  wwe_raw: "WWE Raw",
  wwe_smackdown: "WWE SmackDown",
  wwe_nxt: "WWE NXT",
  wwe_main_event: "WWE Main Event",
  wwe_wrestlemania: "WrestleMania",
  aew_dynamite: "AEW Dynamite",
  aew_collision: "AEW Collision",
  tna_impact: "TNA iMPACT!",
};
const KIND_LABELS = { weekly: "Weekly TV", tour: "Tour", special: "Major event" };
const SAFE_IMAGE = /^https:\/\/(r2|www)\.thesportsdb\.com\/images\/media\/[A-Za-z0-9_/.\-]+$/;

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const safeImage = (url) => (typeof url === "string" && SAFE_IMAGE.test(url) ? url : null);
const SAFE_LOGO = /^(?:\/wrestling_events_static\/logos\/wwe_(?:raw|smackdown|nxt)\.png|https:\/\/commons\.wikimedia\.org\/wiki\/Special:FilePath\/[A-Za-z0-9_%().!\-]+\?width=\d{2,4})$/;
const safeLogo = (url) => (typeof url === "string" && SAFE_LOGO.test(url) ? url : null);

/** Every upcoming_shows sensor of the integration, found by its attributes. */
function findSources(hass) {
  return Object.values(hass?.states || {}).filter(
    (s) =>
      s.entity_id.startsWith("sensor.") &&
      s.attributes?.wrestling_events_schema === SCHEMA &&
      s.attributes?.role === "upcoming_shows",
  );
}

/** The shows to draw: from the configured sensor, or the combined one. */
export function collectShows(hass, config) {
  const sources = findSources(hass);
  const explicit = sources.filter((s) => s.entity_id === config.entity);
  const combined = sources.filter((s) => s.attributes.scope === "all");
  const showKeys = config.shows || [];
  const scoped = sources.filter((s) => showKeys.some((key) => key.startsWith(`${s.attributes.scope}_`)));
  let chosen = explicit.length ? explicit : [...combined, ...scoped];
  if (!chosen.length) chosen = sources;
  const seen = new Set();
  const shows = [];
  for (const source of chosen) {
    const listed = source.attributes.shows || [];
    const candidates = showKeys.length ? [...listed, ...Object.values(source.attributes.next_by_show || {})] : listed;
    for (const show of candidates) {
      if (!show || seen.has(show.id)) continue;
      if (config.promotions?.length && !config.promotions.includes(show.promotion)) continue;
      if (config.kinds?.length && !config.kinds.includes(show.kind)) continue;
      if (showKeys.length && !showKeys.includes(show.show_key)) continue;
      seen.add(show.id);
      shows.push(show);
    }
  }
  shows.sort((a, b) => (a.date + (a.start || "~")).localeCompare(b.date + (b.start || "~")));
  return { shows: shows.slice(0, config.max_shows ?? 4), sources: chosen };
}

/* --- dates ------------------------------------------------------------- */

function zoneOf(hass) {
  return hass?.locale?.time_zone === "local"
    ? Intl.DateTimeFormat().resolvedOptions().timeZone
    : hass?.config?.time_zone || Intl.DateTimeFormat().resolvedOptions().timeZone;
}
function languageOf(hass) {
  return hass?.locale?.language || hass?.language || navigator.language || "en";
}
function hour12(hass) {
  const format = hass?.locale?.time_format;
  if (format === "12") return true;
  if (format === "24") return false;
  return undefined; // language / system default
}
/** YYYY-MM-DD of an instant in a time zone. */
function ymd(date, timeZone) {
  return new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(date);
}
function daysBetween(fromYmd, toYmd) {
  return Math.round((Date.parse(`${toYmd}T00:00:00Z`) - Date.parse(`${fromYmd}T00:00:00Z`)) / 864e5);
}

/** "Today", "Tomorrow", "Friday", or "Sat, Feb 28". */
export function dayLabel(show, hass, now = new Date()) {
  const tz = zoneOf(hass);
  const lang = languageOf(hass);
  const days = daysBetween(ymd(now, tz), show.date);
  const rtf = new Intl.RelativeTimeFormat(lang, { numeric: "auto" });
  if (days === 0 || days === 1) return capitalize(rtf.format(days, "day"));
  const noon = new Date(`${show.date}T12:00:00Z`);
  if (days > 1 && days < 7) return new Intl.DateTimeFormat(lang, { weekday: "long", timeZone: "UTC" }).format(noon);
  return new Intl.DateTimeFormat(lang, { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" }).format(noon);
}

/** "08:00 PM", or null when the time is not announced. */
export function timeLabel(show, hass) {
  if (!show.start) return null;
  return new Intl.DateTimeFormat(languageOf(hass), {
    hour: "2-digit", minute: "2-digit", timeZone: zoneOf(hass), hour12: hour12(hass),
  }).format(new Date(show.start));
}

/** "Bell in 2 days", "Bell in 4 hours", "On now", "Tomorrow · time TBA". */
export function countdown(show, hass, now = new Date()) {
  if (show.live_estimated) return "On now";
  const days = daysBetween(ymd(now, zoneOf(hass)), show.date);
  if (!show.start) {
    if (days <= 1) return "Bell time not announced yet";
    return `In ${days} days · time TBA`;
  }
  const minutes = Math.round((Date.parse(show.start) - now.getTime()) / 6e4);
  if (minutes <= 0) return "Starting now";
  if (minutes < 60) return `Bell in ${minutes} min`;
  if (minutes < 60 * 18) {
    const hours = Math.round(minutes / 60);
    return `Bell in ${hours} hour${hours === 1 ? "" : "s"}`;
  }
  if (days <= 1) return "Bell tomorrow";
  if (days < 60) return `Bell in ${days} day${days === 1 ? "" : "s"}`;
  return `Bell in ${Math.round(days / 30)} months`;
}

const capitalize = (text) => text.charAt(0).toUpperCase() + text.slice(1);

/* --- rendering ---------------------------------------------------------- */

const STYLE = `
  :host { display: block; }
  ha-card { background: none; border: none; box-shadow: none; overflow: visible; }
  .heading { font-size: 1.6em; font-weight: 700; color: var(--primary-text-color); margin: 0 4px 12px; letter-spacing: -0.01em; }
  .grid { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(min(100%, var(--we-tile-min, 300px)), 1fr)); }
  .tile {
    --accent: #e11d2e; container-type: inline-size;
    position: relative; isolation: isolate; overflow: hidden;
    border-radius: 28px; padding: 22px 22px 20px;
    color: #f4f5f8;
    background: linear-gradient(160deg, rgba(46,50,64,.92), rgba(18,20,28,.94));
    border: 1px solid rgba(255,255,255,.08);
    box-shadow: 0 18px 40px rgba(0,0,0,.45), inset 0 1px 0 rgba(255,255,255,.06), 0 0 0 1px rgba(0,0,0,.4);
    display: flex; flex-direction: column; gap: 2px;
    cursor: default; transition: transform .2s ease, box-shadow .2s ease;
  }
  .tile.link { cursor: pointer; }
  .tile.link:hover { transform: translateY(-2px); box-shadow: 0 22px 48px rgba(0,0,0,.5), inset 0 1px 0 rgba(255,255,255,.08); }
  .glow { position: absolute; inset: -40% -20% auto auto; width: 70%; aspect-ratio: 1; border-radius: 50%;
    background: radial-gradient(circle, color-mix(in srgb, var(--accent) 38%, transparent), transparent 70%); z-index: -1; opacity: .55; }
  .art { position: absolute; inset: 0 0 auto 0; height: 62%; z-index: -2; background-size: cover; background-position: center;
    opacity: .2; filter: saturate(1.1) blur(1.5px);
    -webkit-mask-image: linear-gradient(to bottom, #000 30%, transparent); mask-image: linear-gradient(to bottom, #000 30%, transparent); }
  .watermark { position: absolute; right: -6%; top: -8%; width: 58%; z-index: -2; opacity: .07; filter: grayscale(1) brightness(2); transform: rotate(-8deg); }
  .top { display: grid; grid-template-columns: 72px minmax(0, 1fr) 64px; align-items: center; gap: 8px; min-height: 84px; }
  .logo { width: 72px; height: 72px; object-fit: contain; filter: drop-shadow(0 6px 12px rgba(0,0,0,.55)); }
  .top.wide { grid-template-columns: 104px minmax(0, 1fr) 64px; }
  .logo.show { width: 104px; height: 72px; }
  .badge { width: 20px; height: 20px; object-fit: contain; flex: none; filter: drop-shadow(0 1px 2px rgba(0,0,0,.6)); }
  .logo.text { display: grid; place-items: center; border-radius: 20px; font-weight: 800; font-size: 18px;
    background: color-mix(in srgb, var(--accent) 30%, #1b1d26); border: 1px solid rgba(255,255,255,.12); }
  [hidden] { display: none !important; }
  .thumb { width: 64px; height: 64px; justify-self: end; border-radius: 16px; object-fit: cover; box-shadow: 0 6px 16px rgba(0,0,0,.5); border: 1px solid rgba(255,255,255,.1); }
  .when { text-align: center; line-height: 1.15; }
  .day { font-size: clamp(1.2em, 6.6cqi, 1.7em); font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .time { font-size: 1.1em; opacity: .9; margin-top: 6px; font-variant-numeric: tabular-nums; }
  .time.tba { font-size: .95em; opacity: .6; letter-spacing: .02em; }
  .name { font-size: 1.45em; font-weight: 600; margin-top: 8px; line-height: 1.2; text-wrap: balance; }
  .sub { display: flex; gap: 8px; align-items: center; margin-top: 6px; font-size: .9em; opacity: .75; }
  .chip { padding: 3px 10px; border-radius: 999px; font-size: .8em; font-weight: 600; letter-spacing: .02em;
    background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.1); }
  .chip.special { background: color-mix(in srgb, #f2c94c 22%, transparent); border-color: color-mix(in srgb, #f2c94c 45%, transparent); color: #ffe39a; }
  .chip.live { background: #e11d2e; border-color: #ff6b78; color: #fff; }
  .divider { height: 2px; margin: 16px 0 14px; border-radius: 2px;
    background: linear-gradient(90deg, color-mix(in srgb, var(--accent) 85%, white), rgba(255,255,255,.55) 40%, rgba(255,255,255,.08)); }
  .count { font-size: 1.25em; font-weight: 500; }
  .venue { margin-top: 6px; font-size: 1em; opacity: .9; }
  .city { font-size: .95em; opacity: .65; }
  .matches { list-style: none; margin: 14px 0 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }
  .match { padding-left: 12px; border-left: 3px solid color-mix(in srgb, var(--accent) 75%, transparent); }
  .mt { display: block; font-size: .78em; text-transform: uppercase; letter-spacing: .06em; opacity: .6; margin-bottom: 2px; }
  .mp { font-size: .98em; line-height: 1.3; }
  .vs { opacity: .5; font-size: .85em; margin: 0 4px; }
  .note { margin-top: 14px; font-size: .92em; opacity: .65; line-height: 1.35; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
  .more { margin-top: 10px; font-size: .85em; opacity: .55; }
  .muted { opacity: .55; font-style: italic; }
  .empty { padding: 28px; border-radius: 28px; text-align: center; color: #c9ccd6;
    background: linear-gradient(160deg, rgba(46,50,64,.92), rgba(18,20,28,.94)); border: 1px solid rgba(255,255,255,.08); }
  .footer { margin: 10px 6px 0; font-size: .72em; opacity: .5; color: var(--secondary-text-color); text-align: right; }
`;

function renderMatches(show, config) {
  if (config.show_matches === false) return "";
  if (show.card_hidden_spoiler) return `<div class="note muted">Card hidden · it looks like it contains results</div>`;
  const max = config.max_matches ?? 3;
  const matches = show.matches || [];
  if (matches.length) {
    const items = matches.slice(0, max).map((m) => {
      const people = (m.participants || []).map(esc).join(`<span class="vs">vs</span>`) || esc(m.text);
      return `<li class="match">${m.title ? `<span class="mt">${esc(m.title)}</span>` : ""}<span class="mp">${people}</span></li>`;
    });
    const rest = matches.length - max;
    return `<ul class="matches">${items.join("")}</ul>${rest > 0 ? `<div class="more">+${rest} more match${rest === 1 ? "" : "es"}</div>` : ""}`;
  }
  if (show.notes?.length) return `<div class="note">${esc(show.notes.join(" "))}</div>`;
  return `<div class="note muted">Card not announced yet</div>`;
}

export function renderTile(show, hass, config, now = new Date()) {
  const accent = /^#[0-9a-f]{6}$/i.test(show.show_accent) ? show.show_accent : ACCENTS[show.promotion] || "#e11d2e";
  const badge = safeImage(show.promotion_logo);
  const showLogo = config.show_logos === false ? null : safeLogo(show.show_logo_local) || safeLogo(show.show_logo);
  const logo = showLogo || badge;
  const art = safeImage(show.image_medium) || safeImage(show.image);
  const thumb = safeImage(show.thumb ? `${show.thumb}/small` : null) || safeImage(show.image);
  const time = timeLabel(show, hass);
  const kind = KIND_LABELS[show.kind] || show.kind;
  const live = show.live_estimated;
  const place = [show.city, show.country].filter(Boolean).join(", ");
  const link = config.tap_action === "source" && /^https:\/\/www\.thesportsdb\.com\//.test(show.url) ? show.url : null;
  return `
    <article class="tile${link ? " link" : ""}" style="--accent:${accent}" ${link ? `data-url="${esc(link)}" role="link" tabindex="0"` : ""}
      aria-label="${esc(`${show.promotion_name} ${show.name}, ${dayLabel(show, hass, now)} ${time || ""}`)}">
      <div class="glow"></div>
      ${art ? `<div class="art" style="background-image:url('${esc(art)}')"></div>` : badge ? `<img class="watermark" src="${esc(badge)}" alt="">` : ""}
      <div class="top${showLogo ? " wide" : ""}">
        ${logo ? `<img class="logo${showLogo ? " show" : ""}" src="${esc(logo)}" alt="${esc(showLogo ? show.series || show.name : show.promotion_name)}"
          referrerpolicy="no-referrer"${showLogo && badge ? ` data-fallback="${esc(badge)}"` : ""}>` : ""}
        <div class="logo text${showLogo ? " show" : ""}"${logo ? " hidden" : ""}>${esc(show.promotion_name)}</div>
        <div class="when">
          <div class="day">${esc(dayLabel(show, hass, now))}</div>
          ${time ? `<div class="time">${esc(time)}</div>` : `<div class="time tba">TIME TBA</div>`}
        </div>
        ${thumb && art ? `<img class="thumb" src="${esc(thumb)}" alt="">` : "<span></span>"}
      </div>
      <div class="name">${esc(show.name)}</div>
      <div class="sub">
        ${showLogo && badge ? `<img class="badge" src="${esc(badge)}" alt="">` : ""}
        <span>${esc(show.promotion_name)}</span>
        <span class="chip${show.kind === "special" ? " special" : ""}">${esc(kind)}</span>
        ${live ? `<span class="chip live">LIVE</span>` : ""}
        ${show.postponed ? `<span class="chip">Postponed</span>` : ""}
      </div>
      <div class="divider"></div>
      <div class="count">${esc(countdown(show, hass, now))}</div>
      ${show.venue ? `<div class="venue">${esc(show.venue)}</div>` : `<div class="venue muted">Venue TBA</div>`}
      ${place ? `<div class="city">${esc(place)}</div>` : ""}
      ${renderMatches(show, config)}
    </article>`;
}

class WrestlingEventsCard extends HTMLElement {
  static getStubConfig() {
    return { max_shows: 4, show_matches: true, show_logos: true, max_matches: 3 };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        { name: "entity", selector: { entity: { filter: { domain: "sensor", integration: "wrestling_events" } } } },
        {
          name: "promotions",
          selector: { select: { multiple: true, mode: "dropdown", options: Object.keys(ACCENTS).map((k) => ({ value: k, label: k.toUpperCase().replace("_", " ") })) } },
        },
        {
          name: "shows",
          selector: { select: { multiple: true, mode: "dropdown", custom_value: true, options: Object.entries(SHOW_LABELS).map(([value, label]) => ({ value, label })) } },
        },
        {
          name: "kinds",
          selector: { select: { multiple: true, options: Object.entries(KIND_LABELS).map(([value, label]) => ({ value, label })) } },
        },
        {
          type: "grid",
          name: "",
          schema: [
            { name: "max_shows", selector: { number: { min: 1, max: 12, mode: "box" } } },
            { name: "max_matches", selector: { number: { min: 0, max: 10, mode: "box" } } },
          ],
        },
        { name: "show_matches", selector: { boolean: {} } },
        { name: "show_logos", selector: { boolean: {} } },
        { name: "tap_action", selector: { select: { options: [{ value: "none", label: "Nothing" }, { value: "source", label: "Open the show on TheSportsDB" }] } } },
      ],
      computeLabel: (s) =>
        ({
          title: "Title", entity: "Sensor (optional, default: all followed promotions)", promotions: "Only these promotions",
          shows: "Only these shows", kinds: "Only these kinds of shows", max_shows: "Shows", max_matches: "Matches per show",
          show_matches: "Show the announced matches", show_logos: "Show logos of the shows (Raw, SmackDown…)", tap_action: "Tap on a show",
        })[s.name],
    };
  }

  setConfig(config) {
    if (!config) throw new Error("Invalid configuration");
    this._config = { max_shows: 4, show_matches: true, show_logos: true, max_matches: 3, tap_action: "none", ...config };
    this._key = null;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (e) => this._open(e));
      this.shadowRoot.addEventListener("keydown", (e) => (e.key === "Enter" ? this._open(e) : null));
      this.shadowRoot.addEventListener("error", (e) => {
        const img = e.target;
        if (img.dataset.fallback) {
          img.src = img.dataset.fallback;
          img.alt = img.nextElementSibling.textContent;
          delete img.dataset.fallback;
        } else if (img.matches(".logo, .badge, .thumb, .watermark")) {
          img.hidden = true;
          if (img.matches(".logo")) img.nextElementSibling.hidden = false;
        }
      }, true);
    }
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  connectedCallback() {
    // Countdowns move on even when no state changes.
    this._timer = setInterval(() => { this._key = null; this._render(); }, 60000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  getCardSize() {
    return 2 + Math.ceil((this._config?.max_shows ?? 4) / 2) * 5;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 6, rows: "auto" };
  }

  _open(event) {
    const tile = event.composedPath().find((el) => el?.dataset?.url);
    if (tile) window.open(tile.dataset.url, "_blank", "noopener");
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;
    const { shows, sources } = this._hass ? collectShows(this._hass, this._config) : { shows: [], sources: [] };
    // Only redraw when something visible changed.
    const key = JSON.stringify([shows, this._config, this._hass?.locale, Math.floor(Date.now() / 60000)]);
    if (key === this._key) return;
    this._key = key;
    const heading = this._config.title ? `<div class="heading">${esc(this._config.title)}</div>` : "";
    let body;
    if (!this._hass) {
      body = "";
    } else if (!sources.length) {
      body = `<div class="empty">No Wrestling Tracker sensors found.<br>Set up the Wrestling Tracker integration first.</div>`;
    } else if (!shows.length) {
      const status = Object.values(this._hass.states).find(
        (s) => s.attributes?.wrestling_events_schema === SCHEMA && s.attributes?.role === "status",
      );
      body = `<div class="empty">${status?.state === "loading" ? "Reading the schedule from TheSportsDB…" : "No upcoming shows."}</div>`;
    } else {
      body = `<div class="grid">${shows.map((s) => renderTile(s, this._hass, this._config)).join("")}</div>`;
    }
    const stale = sources.some((s) => s.attributes.data_stale);
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${heading}${body}
      <div class="footer">Data: TheSportsDB${stale ? " · not updated recently" : ""}</div></ha-card>`;
  }
}

if (!customElements.get("wrestling-events-card")) {
  customElements.define("wrestling-events-card", WrestlingEventsCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "wrestling-events-card",
    name: "Wrestling Tracker",
    description: "Upcoming WWE Raw, SmackDown, NXT, AEW and other wrestling shows with logos, countdowns and matches.",
    preview: true,
    documentationURL: "https://github.com/power-geek-tech/ha-wrestling-events",
  });
  console.info(`%c WRESTLING TRACKER %c ${CARD_VERSION} `, "color:#111;background:#f2c94c;font-weight:700", "color:#f2c94c;background:#111");
}
