/*
 * Wrestling Tracker card for Home Assistant.
 *
 * Shows the upcoming wrestling shows of the Wrestling Tracker integration as
 * glassy dark tiles: promotion logo, broadcast time, viewing links and
 * the announced matches. It reads the integration's sensors by their
 * attributes (docs/DATA_CONTRACT.md), never by hard-coded entity IDs, and it
 * skips result fields and match descriptions flagged as spoilers.
 *
 * Served by the integration itself (no separate install). No dependencies.
 */

const CARD_VERSION = "0.5.2";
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
const STATUS_MESSAGES = {
  loading: "Reading the schedule from TheSportsDB…",
  rate_limited: "TheSportsDB has paused requests. Wrestling Tracker will retry automatically.",
  error: "Wrestling Tracker couldn’t refresh the schedule from TheSportsDB.",
  invalid_key: "TheSportsDB rejected the API key. Open the Wrestling Tracker integration to reconnect.",
};
const SAFE_IMAGE = /^https:\/\/(r2|www)\.thesportsdb\.com\/images\/media\/[A-Za-z0-9_/.\-]+$/;

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const safeImage = (url) => (typeof url === "string" && SAFE_IMAGE.test(url) ? url : null);
const SAFE_LOGO = /^https:\/\/commons\.wikimedia\.org\/wiki\/Special:FilePath\/[A-Za-z0-9_%().!\-]+\?width=\d{2,4}$/;
const BUNDLED_LOGO = /^\/wrestling_events_static\/(logos\/wwe_(?:raw|smackdown|nxt)\.png)$/;

function safeLogo(url) {
  if (typeof url !== "string") return null;
  const bundled = BUNDLED_LOGO.exec(url);
  return bundled ? new URL(bundled[1], import.meta.url).href : SAFE_LOGO.test(url) ? url : null;
}

function externalLink(url, label, className = "") {
  if (typeof url !== "string") return "";
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== "https:" || parsed.username || parsed.password) return "";
    return `<a class="${className}" href="${esc(parsed.href)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`;
  } catch {
    return "";
  }
}

/** Every upcoming_shows sensor of the integration, found by its attributes. */
function findSources(hass) {
  return Object.values(hass?.states || {}).filter(
    (s) =>
      s.entity_id.startsWith("sensor.") &&
      s.state !== "unavailable" &&
      s.attributes?.wrestling_events_schema === SCHEMA &&
      s.attributes?.role === "upcoming_shows",
  );
}

/** The shows to draw: from the configured sensor, or the combined one. */
export function collectShows(hass, config) {
  const sources = findSources(hass);
  const combined = sources.filter((s) => s.attributes.scope === "all");
  const showKeys = config.shows || [];
  const promotions = config.promotions || [];
  const scoped = sources.filter(({ attributes: { scope } }) =>
    scope !== "all" &&
    (promotions.length || showKeys.length || config.kinds?.length) &&
    (!promotions.length || promotions.includes(scope)) &&
    (!showKeys.length || showKeys.some((key) => key.startsWith(`${scope}_`))),
  );
  const preferred = [...scoped, ...combined];
  const chosen = config.entity
    ? sources.filter((s) => s.entity_id === config.entity)
    : preferred.length ? preferred : sources;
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
  const scheduleKey = (show) => ymdOfBroadcast(show, hass) + (show.broadcast_start || "~");
  shows.sort((a, b) => scheduleKey(a).localeCompare(scheduleKey(b)));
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
function ymdOfBroadcast(show, hass) {
  const instant = new Date(show.broadcast_start || NaN);
  return Number.isFinite(instant.valueOf()) ? ymd(instant, zoneOf(hass)) : show.date;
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
  .top { display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: center; gap: 8px; min-height: 84px; }
  .logo { width: 72px; height: 72px; object-fit: contain; filter: drop-shadow(0 6px 12px rgba(0,0,0,.55)); }
  .logo.show { width: 104px; height: 72px; }
  .badge { width: 20px; height: 20px; object-fit: contain; flex: none; filter: drop-shadow(0 1px 2px rgba(0,0,0,.6)); }
  .logo.text { display: grid; place-items: center; border-radius: 20px; font-weight: 800; font-size: 18px;
    background: color-mix(in srgb, var(--accent) 30%, #1b1d26); border: 1px solid rgba(255,255,255,.12); }
  [hidden] { display: none !important; }
  .thumb { grid-area: 1 / 3; width: 64px; height: 64px; justify-self: end; border-radius: 16px; object-fit: cover; box-shadow: 0 6px 16px rgba(0,0,0,.5); border: 1px solid rgba(255,255,255,.1); }
  .when { text-align: center; line-height: 1.15; }
  .day { font-size: clamp(1.2em, 6.6cqi, 1.7em); font-weight: 500; overflow-wrap: anywhere; }
  .time { font-size: 1.1em; opacity: .9; margin-top: 6px; font-variant-numeric: tabular-nums; }
  .time.tba { font-size: .95em; opacity: .82; letter-spacing: .02em; }
  @container (max-width: 280px) {
    .logo.show { width: 78px; }
    .top .thumb { display: none; }
  }
  .name { font-size: 1.45em; font-weight: 600; margin-top: 8px; line-height: 1.2; text-wrap: balance; }
  .sub { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 6px; font-size: .9em; opacity: .85; }
  .chip { padding: 3px 10px; border-radius: 999px; font-size: .8em; font-weight: 600; letter-spacing: .02em;
    background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.1); }
  .chip.special { background: color-mix(in srgb, #f2c94c 22%, transparent); border-color: color-mix(in srgb, #f2c94c 45%, transparent); color: #ffe39a; }
  .divider { height: 2px; margin: 16px 0 14px; border-radius: 2px;
    background: linear-gradient(90deg, color-mix(in srgb, var(--accent) 85%, white), rgba(255,255,255,.55) 40%, rgba(255,255,255,.08)); }
  .count { font-size: 1.25em; font-weight: 500; }
  .venue { margin-top: 6px; font-size: 1em; opacity: .9; }
  .city { font-size: .95em; opacity: .8; }
  .schedule-detail { margin-top: 8px; font-size: .9em; }
  .schedule-links { display: flex; flex-wrap: wrap; gap: 6px 9px; margin-top: 8px; }
  .schedule-detail a, .schedule-links a { color: inherit; text-underline-offset: 3px; }
  .schedule-links a { padding: 5px 10px; border-radius: 10px; border: 1px solid rgba(255,255,255,.23); }
  .attendance { margin-top: 14px; padding-top: 10px; border-top: 1px solid rgba(255,255,255,.16); font-size: .9em; }
  .attendance summary { cursor: pointer; }
  .person { font: inherit; color: inherit; background: none; border: 0; padding: 0;
    text-decoration: underline; text-underline-offset: 3px; cursor: pointer; text-align: left; }
  dialog { width: min(390px, calc(100vw - 52px)); box-sizing: border-box;
    color: var(--primary-text-color, #f4f5f8); background: var(--card-background-color, #22242e);
    padding: 22px; border: 1px solid var(--divider-color, #515360); border-radius: 18px; }
  dialog::backdrop { background: rgba(0,0,0,.56); }
  .profile-header { display: flex; gap: 14px; justify-content: space-between; align-items: start; }
  .profile-header h2 { margin: 2px 0 8px; font-size: 1.35em; }
  .profile-header button { font: inherit; cursor: pointer; color: inherit; background: none;
    border: 1px solid var(--divider-color, #777); border-radius: 8px; padding: 5px 8px; }
  .profile-photo { margin: 10px 0; }
  .profile-photo img { display: block; max-width: 100%; max-height: 240px; border-radius: 10px; }
  .profile-photo figcaption { font-size: .8em; margin-top: 6px; overflow-wrap: anywhere; }
  .profile-content a { color: var(--primary-color, #a9caff); }
  .matches { list-style: none; margin: 14px 0 0; padding: 0; display: flex; flex-direction: column; gap: 10px; }
  .match { padding-left: 12px; border-left: 3px solid color-mix(in srgb, var(--accent) 75%, transparent); }
  .mt { display: block; font-size: .78em; text-transform: uppercase; letter-spacing: .06em; opacity: .8; margin-bottom: 2px; }
  .mp { font-size: .98em; line-height: 1.3; }
  .vs { opacity: .8; font-size: .85em; margin: 0 4px; }
  .note { margin-top: 14px; font-size: .92em; opacity: .8; line-height: 1.35; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
  .more { margin-top: 10px; font-size: .85em; opacity: .8; }
  .muted { font-style: italic; }
  .empty { padding: 28px; border-radius: 28px; text-align: center; color: #c9ccd6;
    background: linear-gradient(160deg, rgba(46,50,64,.92), rgba(18,20,28,.94)); border: 1px solid rgba(255,255,255,.08); }
  .notice { margin: 10px 6px 0; color: var(--primary-text-color, #424650); }
  .footer { margin: 10px 6px 0; font-size: .75em; color: var(--secondary-text-color, #545d67); text-align: right; }
`;

function renderMatches(show, config) {
  if (config.show_matches === false) return "";
  if (show.card_hidden_spoiler || show.card_contains_results) {
    return `<div class="note muted">Card hidden · it looks like it contains results</div>`;
  }
  const max = config.max_matches ?? 3;
  const matches = show.matches || [];
  if (matches.length) {
    const items = matches.slice(0, max).map((m) => {
      const people = (m.participants || []).map((name) =>
        !name || name.length > 120 || /[&+]/.test(name) ? esc(name)
          : `<button type="button" class="person" data-wrestler="${esc(name)}"
              aria-label="${esc(`View wrestler profile for ${name}`)}">${esc(name)}</button>`,
      ).join(`<span class="vs">vs</span>`) || esc(m.text);
      return `<li class="match">${m.title ? `<span class="mt">${esc(m.title)}</span>` : ""}<span class="mp">${people}</span></li>`;
    });
    const rest = matches.length - max;
    return `<ul class="matches">${items.join("")}</ul>${rest > 0 ? `<div class="more">+${rest} more match${rest === 1 ? "" : "es"}</div>` : ""}`;
  }
  if (show.notes?.length) return `<div class="note">${esc(show.notes.join(" "))}</div>`;
  return `<div class="note muted">Card not announced yet</div>`;
}

function renderViewing(show) {
  const watchLabel = show.watch_provider === "WWE viewing guide"
    ? show.watch_provider : `Watch guide · ${show.watch_provider}`;
  const watch = show.watch_provider ? externalLink(show.watch_url, watchLabel) : "";
  const channels = show.broadcast_channels || [];
  const source = show.broadcast_source;
  const sourceLabel = /^https:\/\/(?:www\.)?tvmaze\.com\//.test(source) ? "TVmaze" : "TheSportsDB";
  return `
    ${channels.length ? `<div class="schedule-detail">${esc(channels.join(" · "))}</div>` : ""}
    ${show.watch_schedule && !show.broadcast_start ? `<div class="schedule-detail">${esc(show.watch_schedule)}</div>` : ""}
    ${watch ? `<div class="schedule-links">${watch}</div>` : ""}
    ${source ? `<div class="schedule-detail">Airtime source · ${externalLink(source, sourceLabel)}</div>` : ""}
  `;
}

function renderAttendance(show, hass, open) {
  const onHold = show.postponed || ["cancelled", "postponed"].includes(show.venue_status);
  const tickets = onHold ? "" : externalLink(show.ticket_url, "Tickets");
  const place = [show.city, show.country].filter(Boolean).join(", ");
  const start = !onHold && (show.venue_time || (show.start ? `${timeLabel(show, hass)} · dashboard time zone` : ""));
  if (!show.venue && !place && !start && !show.venue_status && !tickets && !show.venue_source) return "";
  return `
    <details class="attendance" data-event-id="${esc(show.id)}"${open ? " open" : ""}>
      <summary>Attending in person</summary>
      ${show.venue ? `<div class="venue">${esc(show.venue)}</div>` : ""}
      ${place ? `<div class="city">${esc(place)}</div>` : ""}
      ${start ? `<div class="schedule-detail">Event time · ${esc(start)}</div>` : ""}
      ${show.venue_status ? `<div class="schedule-detail">${esc(capitalize(show.venue_status))}</div>` : ""}
      <div class="schedule-links">${externalLink(show.venue_source, "Organizer listing")}${tickets}</div>
    </details>
  `;
}

export function renderWrestlerProfile(profile) {
  if (profile?.status === "not_found") return "<p>No matching wrestler profile found.</p>";
  if (profile?.status !== "ok") return "<p>Wrestler profiles are temporarily unavailable.</p>";
  const portrait = profile.portrait;
  const photo = /^https:\/\/(?:upload|thumb)\.wikimedia\.org\/wikipedia\/commons\//.test(portrait?.url)
    && portrait.author && portrait.license && portrait.source && portrait.license_url
    ? `<figure class="profile-photo">
        <img src="${esc(portrait.url)}" alt="${esc(profile.name)}" referrerpolicy="no-referrer">
        <figcaption>${externalLink(portrait.source, portrait.title || "Photo")} by ${esc(portrait.author)} · ${externalLink(portrait.license_url, portrait.license)}</figcaption>
      </figure>` : "";
  return `${photo}
    ${profile.aliases?.length ? `<p>Also billed as ${esc(profile.aliases.join(", "))}</p>` : ""}
    ${profile.debut_year ? `<p>Debut · ${esc(profile.debut_year)}</p>` : ""}
    <p>${externalLink(profile.source, "Open Wrestling Database profile")}</p>`;
}

function broadcastLabels(show, hass, now) {
  const broadcast = show.postponed
    ? { date: show.date, start: null }
    : { date: ymdOfBroadcast(show, hass), start: show.broadcast_start };
  const day = dayLabel(broadcast, hass, now);
  const time = timeLabel(broadcast, hass);
  const count = time && Date.parse(broadcast.start) > now.getTime()
    ? countdown(broadcast, hass, now).replace(/^Bell/, "Airs") : "";
  return { day, time, count, label: `${show.promotion_name} ${show.name}, ${day}${time ? ` ${time}` : ""}` };
}

export function renderTile(show, hass, config, now = new Date(), attendanceOpen = false) {
  const accent = /^#[0-9a-f]{6}$/i.test(show.show_accent) ? show.show_accent : ACCENTS[show.promotion] || "#e11d2e";
  const badge = safeImage(show.promotion_logo);
  const showLogo = config.show_logos === false ? null : safeLogo(show.show_logo_local) || safeLogo(show.show_logo);
  const logo = showLogo || badge;
  const art = safeImage(show.image_medium) || safeImage(show.image);
  const thumb = safeImage(show.thumb ? `${show.thumb}/small` : null) || safeImage(show.image);
  const { day, time, count, label } = broadcastLabels(show, hass, now);
  const kind = KIND_LABELS[show.kind] || show.kind;
  const link = config.tap_action === "source" && /^https:\/\/www\.thesportsdb\.com\//.test(show.url) ? show.url : null;
  return `
    <article class="tile${link ? " link" : ""}" style="--accent:${accent}" ${link ? `data-url="${esc(link)}" role="link" tabindex="0"` : ""}
      aria-label="${esc(label)}" data-event-id="${esc(show.id)}">
      <div class="glow"></div>
      ${art ? `<div class="art" style="background-image:url('${esc(art)}')"></div>` : badge ? `<img class="watermark" src="${esc(badge)}" alt="">` : ""}
      <div class="top">
        ${logo ? `<img class="logo${showLogo ? " show" : ""}" src="${esc(logo)}" alt="${esc(showLogo ? show.series || show.name : show.promotion_name)}"
          referrerpolicy="no-referrer"${showLogo && badge ? ` data-fallback="${esc(badge)}"` : ""}>` : ""}
        <div class="logo text${showLogo ? " show" : ""}"${logo ? " hidden" : ""}>${esc(show.promotion_name)}</div>
        <div class="when">
          <div class="day">${esc(day)}</div>
          ${time ? `<div class="time">${esc(time)} <small>broadcast</small></div>`
            : show.kind !== "tour" && !show.postponed ? `<div class="time tba">BROADCAST TBA</div>` : ""}
        </div>
        ${thumb && art ? `<img class="thumb" src="${esc(thumb)}" alt="">` : ""}
      </div>
      <div class="name">${esc(show.name)}</div>
      <div class="sub">
        ${showLogo && badge ? `<img class="badge" src="${esc(badge)}" alt="">` : ""}
        <span>${esc(show.promotion_name)}</span>
        <span class="chip${show.kind === "special" ? " special" : ""}">${esc(kind)}</span>
        ${show.postponed ? `<span class="chip">Postponed</span>` : ""}
        ${!show.postponed && ["cancelled", "postponed"].includes(show.venue_status)
          ? `<span class="chip">Venue ${esc(show.venue_status)}</span>` : ""}
      </div>
      <div class="divider"></div>
      ${time ? `<div class="count"${count ? "" : " hidden"}>${esc(count)}</div>` : ""}
      ${show.postponed ? "" : renderViewing(show)}
      ${renderMatches(show, config)}
      ${renderAttendance(show, hass, attendanceOpen)}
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
      this.shadowRoot.innerHTML = `<style>${STYLE}</style><div id="schedule"></div>
        <dialog aria-labelledby="profile-name">
          <div class="profile-header"><h2 id="profile-name"></h2>
            <form method="dialog"><button type="submit" autofocus>Close</button></form>
          </div>
          <div class="profile-content" aria-live="polite"></div>
        </dialog>`;
      this._schedule = this.shadowRoot.querySelector("#schedule");
      this._profile = this.shadowRoot.querySelector("dialog");
      this._profile.addEventListener("close", () => {
        this._restoreFocus(this._profileTrigger);
        this._profileTrigger = null;
        this._profileRequest = null;
      });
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
        } else if (img.matches(".profile-photo img")) {
          img.closest("figure").hidden = true;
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
    this._updateScheduleTime();
    this._timer = setInterval(() => this._updateScheduleTime(), 60000);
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
    const path = event.composedPath();
    const person = path.find((el) => el?.dataset?.wrestler);
    if (person && event.type === "click") {
      void this._openProfile(person);
      return;
    }
    if (path.some((el) => ["A", "BUTTON", "SUMMARY", "DETAILS"].includes(el?.tagName))) return;
    const tile = path.find((el) => el?.dataset?.url);
    if (tile) window.open(tile.dataset.url, "_blank", "noopener");
  }

  async _openProfile(button) {
    const name = button.dataset.wrestler;
    const request = Symbol();
    this._profileRequest = request;
    this._profileTrigger = button;
    const heading = this._profile.querySelector("h2");
    const body = this._profile.querySelector(".profile-content");
    heading.textContent = name;
    body.textContent = "Loading wrestler profile…";
    if (!this._profile.open) this._profile.showModal();
    let profile;
    try {
      const result = await this._hass.callWS({
        type: "call_service", domain: "wrestling_events", service: "get_wrestler",
        service_data: { name }, return_response: true,
      });
      profile = result.response;
    } catch {
      profile = { status: "unavailable" };
    }
    if (!this._profile.open || this._profileRequest !== request) return;
    heading.textContent = profile?.name || name;
    body.innerHTML = renderWrestlerProfile(profile);
  }

  _restoreFocus(element) {
    const tile = element?.closest(".tile");
    if (!tile) return;
    if (element.isConnected) {
      element.focus();
      return;
    }
    const replacement = [...this._schedule.querySelectorAll(".tile")].find(
      (candidate) => candidate.dataset.eventId === tile.dataset.eventId,
    );
    if (tile === element) {
      replacement?.focus();
      return;
    }
    [...(replacement?.querySelectorAll("a, button, summary") || [])].find(
      (candidate) => candidate.tagName === element.tagName &&
        candidate.textContent === element.textContent &&
        candidate.getAttribute("href") === element.getAttribute("href"),
    )?.focus();
  }

  _updateScheduleTime() {
    if (!this._visibleShows?.length) return;
    const now = new Date();
    this._schedule.querySelectorAll(".tile").forEach((tile, index) => {
      const { day, count, label } = broadcastLabels(this._visibleShows[index], this._hass, now);
      setText(tile.querySelector(".day"), day);
      if (tile.getAttribute("aria-label") !== label) tile.setAttribute("aria-label", label);
      const countdown = tile.querySelector(".count");
      if (countdown) {
        setText(countdown, count);
        countdown.hidden = !count;
      }
    });
  }

  _render() {
    if (!this._schedule || !this._config) return;
    const hass = this._hass;
    const { shows, sources } = collectShows(hass, this._config);
    const key = JSON.stringify([shows, this._config, hass?.locale, hass?.language, hass?.config?.time_zone, Boolean(hass)]);
    if (key !== this._key) {
      this._key = key;
      this._visibleShows = shows;
      const focused = this.shadowRoot.activeElement;
      const expanded = new Set(
        [...this._schedule.querySelectorAll("details[open]")].map((el) => el.dataset.eventId),
      );
      const heading = this._config.title ? `<div class="heading">${esc(this._config.title)}</div>` : "";
      const now = new Date();
      const body = shows.length ? `<div class="grid">${shows.map((show) =>
        renderTile(show, hass, this._config, now, expanded.has(String(show.id))),
      ).join("")}</div>` : `<div class="empty" role="status"${hass ? "" : " hidden"}></div>`;
      this._schedule.innerHTML = `<ha-card>${heading}${body}
        <div class="notice" role="status" hidden></div><div class="footer"></div></ha-card>`;
      this._restoreFocus(focused);
    }
    if (!hass) return;
    const status = Object.values(hass.states || {}).find(
      (s) => s.attributes?.wrestling_events_schema === SCHEMA && s.attributes?.role === "status",
    )?.state;
    const message = STATUS_MESSAGES[status];
    const empty = this._schedule.querySelector(".empty");
    if (empty) {
      let text = message || "No upcoming shows.";
      if (!sources.length && this._config.entity) {
        text = `The selected upcoming-shows sensor is unavailable (${this._config.entity}).`;
      } else if (!sources.length && !message) {
        text = "No Wrestling Tracker sensors found. Set up the Wrestling Tracker integration first.";
      }
      setText(empty, text);
    }
    const notice = this._schedule.querySelector(".notice");
    notice.hidden = !shows.length || !message || status === "loading";
    setText(notice, notice.hidden ? "" : message);
    const stale = sources.some((s) => s.attributes.data_stale);
    setText(this._schedule.querySelector(".footer"), stale ? "Data: TheSportsDB · not updated recently" : "Data: TheSportsDB");
  }
}

function setText(element, value) {
  if (element.textContent !== value) element.textContent = value;
}

if (!customElements.get("wrestling-events-card")) {
  customElements.define("wrestling-events-card", WrestlingEventsCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "wrestling-events-card",
    name: "Wrestling Tracker",
    description: "Upcoming WWE Raw, SmackDown, NXT, AEW and other wrestling shows with logos, countdowns and matches.",
    preview: true,
    documentationURL: "https://github.com/power-geek-tech/ha-wrestling-tracker/blob/main/docs/DASHBOARD.md",
  });
  console.info(`%c WRESTLING TRACKER %c ${CARD_VERSION} `, "color:#111;background:#f2c94c;font-weight:700", "color:#f2c94c;background:#111");
}
