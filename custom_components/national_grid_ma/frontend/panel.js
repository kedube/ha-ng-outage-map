import * as L from "./vendor/leaflet.js";

const paths = {
  settings:
    "M3 7h5m4 0h9M3 17h10m4 0h4M12 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  menu: "M3 6h18M3 12h18M3 18h18",
  bolt: "M14 2 4 14h7l-1 8 10-12h-7z",
  refresh: "M20 11a8 8 0 1 0-2 6M20 4v7h-7",
  open: "M14 4h6v6M20 4 10 14M10 5H5a1 1 0 0 0-1 1v13a1 1 0 0 0 1 1h13a1 1 0 0 0 1-1v-5",
  center:
    "M12 2v4m0 12v4M2 12h4m12 0h4M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  home: "M3 10 12 3l9 7v10h-6v-7H9v7H3z",
  check: "m5 12 5 5 9-10",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2",
  down: "m6 9 6 6 6-6",
  plus: "M5 12h14M12 5v14",
  minus: "M5 12h14",
  pin: "M19 10c0 5-7 12-7 12S5 15 5 10a7 7 0 1 1 14 0M14.5 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
};
const icon = (name) =>
  `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name]}"/></svg>`;
const escape = (s) =>
  String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
const date = (iso, options) =>
  new Date(iso).toLocaleString("en-US", {
    timeZone: "America/New_York",
    hour: "numeric",
    minute: "2-digit",
    ...options,
  });
const fullTime = (iso) => date(iso, { month: "short", day: "numeric" });
const eta = (iso) => {
  if (!iso) return "Pending";
  if (Date.parse(iso) <= Date.now()) return "Awaiting update";
  return fullTime(iso);
};
const distance = (miles) => (miles < 0.1 ? "&lt;0.1 mi" : `${miles.toFixed(1)} mi`);
const customers = (info) =>
  info.customers == null
    ? "Customers unknown"
    : `${escape(info.customers)} customer${info.customers === "1" ? "" : "s"}`;
const town = (m) => {
  const names = new Set(m.incidents.map((i) => i.town).filter(Boolean));
  const label = m.info.town || [...names].join(", ") || "Area outage";
  return escape(label.replace(/,\s*/g, ", "));
};

// National Grid MA's public location layer colors by affected customers.
const areaColors = [
  [50, "1–50", "#01a75a"],
  [500, "51–500", "#007ea8"],
  [1000, "501–1,000", "#a23dd9"],
  [5000, "1,001–5,000", "#bf8808"],
  [Infinity, "5,001+", "#be281e"],
];

function areaColor(marker) {
  const customers = Number(marker.info.customers?.replace(/^</, ""));
  if (marker.count > 1 || !customers) return "#0000ff";
  return areaColors.find(([limit]) => customers <= limit)[2];
}

function details(m) {
  const group = m.incidents.length > 0;
  const items = group ? m.incidents : [m.info];
  return items
    .map(
      (info, index) => `
    <div class="details">
      ${
        group
          ? `<b>Outage ${index + 1} · ${escape(info.town || "Area outage")}</b>
        <span>${customers(info)} · Est. restoration <b data-etr="${info.etr || ""}">${eta(info.etr)}</b></span>`
          : ""
      }
      <dl>
        <dt>Crew</dt><dd>${escape(info.crew || "Not reported")}</dd>
        <dt>Cause</dt><dd>${escape(info.cause || "Not reported")}</dd>
        <dt>Started</dt><dd>${info.started ? fullTime(info.started) : "Not reported"}</dd>
      </dl>
    </div>`,
    )
    .join("");
}

class OutagePanel extends HTMLElement {
  constructor() {
    super();
    this.root = this.attachShadow({ mode: "open" });
    this.selected = -1;
    this.pins = [];
    this.boundaries = [];
    this.root.innerHTML = `
      <link rel="stylesheet" href="${new URL("vendor/leaflet.css", import.meta.url)}">
      <link rel="stylesheet" href="${new URL("panel.css", import.meta.url)}">
      <header>
        <button id="menu" aria-label="Toggle sidebar">${icon("menu")}</button>
        <div class="brand">${icon("bolt")}</div>
        <div><h1>Outage map</h1><div class="utility">National Grid <span>· Massachusetts</span></div></div>
        <div id="status" role="status">Checking map…</div>
        <button id="refresh" aria-label="Check for updates" title="Check for updates">${icon("refresh")}</button>
        <a href="https://outagemap.ma.nationalgridus.com/" target="_blank" rel="noopener noreferrer"
           aria-label="Open National Grid’s Massachusetts map"><span>Official map</span>${icon("open")}</a>
      </header>
      <main>
        <aside>
          <section id="summary" aria-live="polite"></section>
          <div id="reports"></div>
          <footer>Locations and shaded outage areas are approximate. All times are Eastern. Restoration estimates can change.</footer>
        </aside>
        <div class="canvas">
          <!-- Position before Leaflet initializes, even when the CSS is still loading. -->
          <div id="map" style="position:absolute" aria-label="Neighborhood outage map"></div>
          <div class="controls">
            <button id="center" title="Fit neighborhood" aria-label="Fit neighborhood">${icon("center")}</button>
            <button id="in" aria-label="Zoom in">${icon("plus")}</button>
            <button id="out" aria-label="Zoom out">${icon("minus")}</button>
          </div>
          <div class="legend"><i></i> Center <i></i> Outage <i></i> Radius
            <details id="area-key" hidden>
              <summary>Areas</summary>
              <div class="area-colors">
                <b>Customers affected</b>
                ${areaColors.map(([, label, color]) => `<span><i style="background:${color}"></i>${label}</span>`).join("")}
                <span><i style="background:#0000ff"></i>Grouped or unknown</span>
              </div>
            </details>
          </div>
          <div id="tile-error" hidden>Street map unavailable</div>
        </div>
      </main>`;
    this.$ = (id) => this.root.getElementById(id);
    this.$("menu").onclick = () =>
      this.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true }));
    this.$("refresh").onclick = () => this.load(true);
    this.$("center").onclick = () => this.fit();
    this.$("in").onclick = () => this.map.zoomIn();
    this.$("out").onclick = () => this.map.zoomOut();
    this.$("reports").onclick = (event) => {
      const row = event.target.closest("button[data-index]");
      if (row) this.select(Number(row.dataset.index), false);
    };
  }

  set hass(hass) {
    const changed = this._hass?.connection !== hass.connection;
    this._hass = hass;
    if (this.isConnected && changed) this.load();
  }

  connectedCallback() {
    if (!this.map) {
      this.map = L.map(this.$("map"), {
        zoomControl: false,
        zoomSnap: 0.25,
        minZoom: 7,
        maxZoom: 18,
      });
      this.map.attributionControl.setPrefix(false);
      const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
      }).addTo(this.map);
      tiles.on("tileerror", () => {
        this.$("tile-error").hidden = false;
      });
      tiles.on("tileload", () => {
        this.$("tile-error").hidden = true;
      });
      this.resize = new ResizeObserver(() => {
        this.map.invalidateSize();
        this.fit();
      });
    }
    this.resize.observe(this.$("map"));
    this.timer = setInterval(() => {
      if (!document.hidden) this.load();
    }, 30000);
    this.onVisible = () => {
      if (!document.hidden) this.load();
    };
    document.addEventListener("visibilitychange", this.onVisible);
    this.load();
  }

  disconnectedCallback() {
    clearInterval(this.timer);
    this.resize.disconnect();
    document.removeEventListener("visibilitychange", this.onVisible);
  }

  async load(refresh = false) {
    if (!this._hass || this.busy) return;
    this.busy = true;
    this.$("refresh").disabled = true;
    let data;
    try {
      data = await this._hass.callWS({ type: "national_grid_ma/outages", refresh });
    } catch {
      data = { ...this.data, available: false };
    } finally {
      this.busy = false;
      this.$("refresh").disabled = false;
    }
    if (!this.isConnected) return;
    if (!data.updated || Date.now() - Date.parse(data.updated) > 20 * 60 * 1000)
      data.available = false;
    const previous = this.data;
    this.data = data;
    if (
      data.lat != null &&
      (data.lat !== previous?.lat || data.lon !== previous?.lon || data.radius !== previous?.radius)
    ) {
      this.area?.remove();
      this.home?.remove();
      const point = [data.lat, data.lon];
      this.map.setView(point, 12, { animate: false });
      this.area = L.circle(point, {
        radius: data.radius * 1609.344,
        color: "#1471cf",
        weight: 2,
        dashArray: "7 6",
        fillOpacity: 0.08,
        interactive: false,
      }).addTo(this.map);
      this.home = L.marker(point, {
        interactive: false,
        keyboard: false,
        icon: L.divIcon({
          className: "home",
          html: icon("home"),
          iconSize: [34, 34],
        }),
      }).addTo(this.map);
      this.fit();
    }
    if (
      data.updated !== previous?.updated ||
      data.available !== previous?.available ||
      data.radius !== previous?.radius ||
      data.lat !== previous?.lat ||
      data.lon !== previous?.lon
    ) {
      const old = previous?.markers?.[this.selected];
      this.selected = old
        ? data.markers.findIndex((m) => m.lat === old.lat && m.lon === old.lon)
        : -1;
      this.draw();
    } else {
      this.root.querySelectorAll("[data-etr]").forEach((el) => {
        el.textContent = eta(el.dataset.etr);
      });
    }
  }

  fit() {
    if (this.area && this.$("map").clientWidth)
      this.map.fitBounds(this.area.getBounds(), { padding: [28, 28], animate: false });
  }

  draw() {
    const { available, updated, radius, count, markers } = this.data;
    const status = this.$("status");
    status.classList.toggle("error", !available);
    status.innerHTML = available ? `<span>Updated </span>${date(updated)} ET` : "Unavailable";
    this.pins.forEach((p) => p.remove());
    this.pins = [];
    this.boundaries.forEach((shape) => shape?.remove());
    this.boundaries = [];
    this.$("area-key").hidden = true;
    this.$("area-key").open = false;
    this.$("reports").innerHTML = "";
    this.$("summary").innerHTML = `
      <div class="overview ${available ? "" : "offline"}">
        <div class="eyebrow">${icon("pin")} My neighborhood</div>
        <h2>${
          !available
            ? "Updates unavailable"
            : count === 0
              ? "No outages reported"
              : `${count} active outage${count === 1 ? "" : "s"}`
        }</h2>
        <div>${radius ? `Within ${radius} mi of center` : "Cannot reach Home Assistant"}</div>
        ${this._hass.user?.is_admin ? `<a class="settings" href="/config/integrations/integration/national_grid_ma" aria-label="Configure neighborhood" title="Configure neighborhood">${icon("settings")}</a>` : ""}
      </div>`;
    if (!available || !count) {
      this.$("reports").innerHTML = `
        <section class="empty">
          <div>${icon(available ? "check" : "refresh")}</div>
          <h3>${available ? "No nearby reports" : "Couldn’t check for outages"}</h3>
          <p>${
            available
              ? "National Grid has no outage markers in this area. The map checks for updates every five minutes."
              : `The monitor will try again automatically. ${updated ? "Last map update " + fullTime(updated) + " ET." : ""}`
          }</p>
        </section>`;
      return;
    }
    this.$("reports").innerHTML = `
      <div class="list-title"><h3>Outage locations</h3><span>Nearest first</span></div>
      ${markers
        .map(
          (m, index) => `
        <article>
          <button data-index="${index}" aria-expanded="false">
            <span class="row"><span class="number">${index + 1}</span>
            <strong>${town(m)}</strong><span class="distance">${distance(m.miles)}</span>${icon("down")}</span>
            <span class="impact">${m.count > 1 ? m.count + " outages · " : ""}${customers(m.info)}</span>
            <span class="eta">${icon("clock")} Est. restoration
              <b data-etr="${m.info.etr || ""}">${eta(m.info.etr)}</b></span>
          </button>
          <div hidden>
            ${m.boundaries?.length ? "" : '<p class="no-area">National Grid provided a pin only for this report.</p>'}
            ${details(m)}
          </div>
        </article>`,
        )
        .join("")}`;
    this.boundaries = markers.map((marker, index) => {
      if (!marker.boundaries?.length) return null;
      return L.polygon(marker.boundaries, {
        className: "outage-boundary",
        color: "#000",
        opacity: 0.8,
        weight: 1,
        fillColor: areaColor(marker),
        fillOpacity: 0.4,
      }).addTo(this.map).on("click", () => this.select(index, true));
    });
    this.$("area-key").hidden = !this.boundaries.some(Boolean);
    this.pins = markers.map((m, index) => {
      const pin = L.marker([m.lat, m.lon], {
        title: `Outage location ${index + 1}`,
        riseOnHover: true,
        icon: L.divIcon({
          className: "pin",
          html: `<span>${index + 1}</span>`,
          iconSize: [30, 30],
          iconAnchor: [15, 31],
        }),
      }).addTo(this.map);
      pin.on("click", () => this.select(index, true));
      return pin;
    });
    this.highlight();
  }

  select(index, fromMap) {
    this.selected = this.selected === index ? -1 : index;
    this.highlight();
    const row = this.$("reports").querySelectorAll("article")[index];
    if (this.selected !== -1)
      row.scrollIntoView({
        block:
          row.offsetHeight > this.$("reports").parentElement.clientHeight ? "start" : "nearest",
      });
    if (this.selected !== -1 && !fromMap) {
      const pin = this.pins[index].getLatLng();
      const shape = this.boundaries[index];
      if (shape) {
        const bounds = L.latLngBounds([shape.getBounds(), pin]);
        this.map.fitBounds(bounds, { padding: [44, 44], maxZoom: 17 });
      } else {
        this.map.setView(pin, Math.max(14, this.map.getZoom()));
      }
    }
  }

  highlight() {
    this.$("reports")
      .querySelectorAll("article")
      .forEach((row, i) => {
        const active = i === this.selected;
        row.classList.toggle("active", active);
        row.querySelector("button").setAttribute("aria-expanded", String(active));
        row.lastElementChild.hidden = !active;
        this.pins[i].getElement().classList.toggle("active", active);
        this.pins[i].setZIndexOffset(active ? 1000 : 0);
        const shape = this.boundaries[i];
        if (shape) {
          shape.setStyle({ weight: active ? 3 : 1, fillOpacity: active ? 0.55 : 0.4 });
          if (active) shape.bringToFront();
        }
      });
  }
}

if (!customElements.get("national-grid-ma-panel"))
  customElements.define("national-grid-ma-panel", OutagePanel);
