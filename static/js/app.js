/**
 * FirmaCheck – frontend aplikační logika
 *
 * Odpovědnosti:
 *  - Ověření firmy přes POST /api/verify
 *  - Zobrazení výsledku, mapy (Leaflet), porovnání názvů
 *  - Uložení / odebrání firmy přes /api/companies
 *  - Načtení a zobrazení uložených firem
 *  - Export CSV a JSON
 *  - Toast notifikace
 */

"use strict";

// ─── Stav aplikace ────────────────────────────────────────────────────────────
const state = {
  currentResult: null,   // poslední výsledek ověření
  map: null,             // Leaflet map instance
  marker: null,          // aktuální marker na mapě
  savedCompanies: [],    // seznam uložených firem
};

// ─── DOM reference ────────────────────────────────────────────────────────────
const $ = id => document.getElementById(id);

const verifyForm   = $("verifyForm");
const icoInput     = $("icoInput");
const nazevInput   = $("nazevInput");
const verifyBtn    = $("verifyBtn");
const resultSection = $("resultSection");
const errorSection  = $("errorSection");
const statusBanner  = $("statusBanner");
const companyName   = $("companyName");
const companyIco    = $("companyIco");
const detailList    = $("detailList");
const sourceBadges  = $("sourceBadges");
const mapMeta       = $("mapMeta");
const nameMatchBox  = $("nameMatchBox");
const saveBtn       = $("saveBtn");
const saveBtnIcon   = $("saveBtnIcon");
const saveBtnLabel  = $("saveBtnLabel");
const savedList     = $("savedList");
const emptyState    = $("emptyState");
const errorMsg      = $("errorMsg");
const toast         = $("toast");

// ─── Init ─────────────────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  initMap();
  loadSavedCompanies();
  bindEvents();
});

// ─── Leaflet mapa ─────────────────────────────────────────────────────────────
function initMap() {
  state.map = L.map("map", {
    center: [49.8, 15.5],  // střed ČR
    zoom: 7,
    zoomControl: true,
  });

  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    maxZoom: 19,
  }).addTo(state.map);
}

function updateMap(coords, label) {
  console.log("[FirmaCheck] updateMap() voláno:", coords);

  if (!coords || !coords.lat || !coords.lon) {
    // Žádné souřadnice – geocoding selhal (Nominatim blokoval nebo adresa nenalezena)
    console.warn("[FirmaCheck] Geocoding selhal – zobrazuji fallback mapu středu ČR");

    // Zobrazíme aspoň mapu ČR bez markeru
    if (state.marker) {
      state.map.removeLayer(state.marker);
      state.marker = null;
    }
    state.map.setView([49.8, 15.5], 7);

    mapMeta.innerHTML = `
      <span style="color:#d97706">
        ⚠️ Souřadnice se nepodařilo načíst – geocoding nedostupný.
        Zkuste adresu vyhledat ručně:
      </span>
      <a href="https://mapy.cz/zakladni?q=${encodeURIComponent(label)}"
         target="_blank" rel="noopener">Otevřít adresu v Mapy.cz</a>`;
    return;
  }

  const { lat, lon } = coords;

  // Obnovíme Leaflet mapu pokud byl container přepsán
  if (!state.map._container.classList.contains("leaflet-container")) {
    initMap();
  }

  // Marker
  if (state.marker) {
    state.map.removeLayer(state.marker);
  }

  state.marker = L.marker([lat, lon])
    .addTo(state.map)
    .bindPopup(`<strong>${escHtml(label)}</strong><br>📍 ${lat.toFixed(5)}, ${lon.toFixed(5)}`)
    .openPopup();

  state.map.setView([lat, lon], 15);

  // Meta pod mapou
  const gmUrl = `https://www.google.com/maps?q=${lat},${lon}`;
  const smUrl = `https://mapy.cz/zakladni?x=${lon}&y=${lat}&z=16`;
  mapMeta.innerHTML = `
    <span>📍 ${lat.toFixed(6)}, ${lon.toFixed(6)}</span>
    <span>
      Otevřít v:
      <a href="${gmUrl}" target="_blank" rel="noopener">Google Maps</a>
      &bull;
      <a href="${smUrl}" target="_blank" rel="noopener">Mapy.cz</a>
    </span>`;
}

// ─── Události ─────────────────────────────────────────────────────────────────
function bindEvents() {
  verifyForm.addEventListener("submit", handleVerify);
  saveBtn.addEventListener("click", handleSave);
  $("exportCsvBtn").addEventListener("click", exportCsv);
  $("exportJsonBtn").addEventListener("click", exportJson);
  $("copyJsonBtn").addEventListener("click", copyJson);

  // Validace IČO v reálném čase
  icoInput.addEventListener("input", () => {
    icoInput.value = icoInput.value.replace(/\D/g, "").slice(0, 8);
    icoInput.classList.remove("error");
  });
}

// ─── Ověření firmy ────────────────────────────────────────────────────────────
async function handleVerify(e) {
  e.preventDefault();

  const ico   = icoInput.value.trim();
  const nazev = nazevInput.value.trim();

  if (!ico) {
    icoInput.classList.add("error");
    showToast("Zadejte IČO firmy.", "error");
    return;
  }

  setLoading(true);
  hideError();
  resultSection.classList.add("hidden");

  try {
    const res = await apiFetch("/api/verify", {
      method: "POST",
      body: JSON.stringify({ ico, nazev: nazev || null }),
    });

    state.currentResult = res;

    // ── DŮLEŽITÉ: nejdřív zobrazit sekci, pak vykreslit mapu ──
    // Leaflet musí vidět viditelný kontejner, jinak nezná rozměry
    renderResult(res);
    resultSection.classList.remove("hidden");

    // Počkáme jeden frame, pak řekneme Leafletu ať přepočítá rozměry
    requestAnimationFrame(() => {
      if (state.map) {
        state.map.invalidateSize();
        console.log("[FirmaCheck] map.invalidateSize() voláno");
      }
    });

    resultSection.scrollIntoView({ behavior: "smooth", block: "start" });

    // LOG: co přišlo z API
    console.log("[FirmaCheck] /api/verify response:", {
      ares_source: res.ares_source,
      geo_source:  res.geo_source,
      coords:      res.coords,
      company_ico: res.company?.ico,
    });

  } catch (err) {
    showError(err.message || "Nepodařilo se ověřit firmu.");
  } finally {
    setLoading(false);
  }
}

// ─── Vykreslení výsledku ──────────────────────────────────────────────────────
function renderResult(res) {
  const c = res.company || {};
  const sidlo = c.sidlo || {};
  const address = sidlo.textovaAdresa || "Adresa není k dispozici";

  // ── Jméno a IČO ──
  companyName.textContent = c.obchodniJmeno || "Název neznámý";
  companyIco.textContent  = `IČO: ${c.ico || "—"}`;

  // ── Status banner ──
  statusBanner.className = "status-banner ok";
  statusBanner.innerHTML = `
    ✅ <strong>Firma nalezena</strong>
    &mdash; ${c.obchodniJmeno || ""}`;

  // ── Detailní seznam ──
  const stav = c.stavSubjektu || "";
  const stavClass = stav.includes("AKTIVNÍ") ? "stav-aktivni" : (stav ? "stav-zaniklý" : "");

  const fields = [
    ["IČO",          escHtml(c.ico || "—")],
    ["DIČ",          escHtml(c.dic || "Není k dispozici")],
    ["Název",        escHtml(c.obchodniJmeno || "—")],
    ["Právní forma", escHtml(c.pravniFormaNazev || c.pravniForma || "—")],
    ["Stav",         stavClass
                       ? `<span class="${stavClass}">${escHtml(stav)}</span>`
                       : escHtml(stav || "—")],
    ["Sídlo",        escHtml(address)],
    ["Datum vzniku", escHtml(formatDate(c.datumVzniku))],
    ["Datum zániku", escHtml(formatDate(c.datumZaniku))],
  ];

  detailList.innerHTML = fields
    .map(([label, val]) => `<dt>${label}</dt><dd>${val}</dd>`)
    .join("");

  // ── Zdroje dat ──
  sourceBadges.innerHTML = `
    <span class="badge ${res.ares_source === 'api' ? 'badge-api' : 'badge-cache'}">
      📡 ARES: ${res.ares_source === 'api' ? 'API' : 'SQLite cache'}
    </span>
    ${res.geo_source
      ? `<span class="badge ${res.geo_source === 'api' ? 'badge-api' : 'badge-cache'}">
           🗺️ Geocoding: ${res.geo_source === 'api' ? 'API' : 'SQLite cache'}
         </span>`
      : '<span class="badge badge-cache">🗺️ Geocoding: nedostupný</span>'}
  `;

  // ── Porovnání názvu ──
  if (res.name_match) {
    const nm = res.name_match;
    const labels = {
      shoda:          { icon: "✅", text: `Zadaný název „${nm.input}" odpovídá firmě „${nm.ares}".` },
      castecna_shoda: { icon: "🔶", text: `Zadaný název „${nm.input}" částečně odpovídá firmě „${nm.ares}".` },
      neshoda:        { icon: "❌", text: `Zadaný název „${nm.input}" se liší od názvu v ARESu „${nm.ares}".` },
      nezjisteno:     { icon: "❓", text: `Název se nepodařilo porovnat.` },
    };
    const l = labels[nm.type] || labels.nezjisteno;
    nameMatchBox.className = `name-match ${nm.type}`;
    nameMatchBox.innerHTML = `${l.icon} ${escHtml(l.text)}`;
    nameMatchBox.classList.remove("hidden");
  } else {
    nameMatchBox.classList.add("hidden");
  }

  // ── Mapa ──
  updateMap(res.coords, address);

  // ── Tlačítko uložit ──
  updateSaveButton(res.is_saved);
}

// ─── Tlačítko Uložit / Odebrat ────────────────────────────────────────────────
function updateSaveButton(isSaved) {
  if (isSaved) {
    saveBtn.classList.add("saved");
    saveBtnIcon.textContent  = "✅";
    saveBtnLabel.textContent = "Odebrat z uložených";
  } else {
    saveBtn.classList.remove("saved");
    saveBtnIcon.textContent  = "🔖";
    saveBtnLabel.textContent = "Uložit firmu";
  }
}

async function handleSave() {
  if (!state.currentResult) return;

  const isSaved = saveBtn.classList.contains("saved");
  const c = state.currentResult.company;
  const ico = c.ico;

  if (isSaved) {
    // Odebrat
    try {
      await apiFetch(`/api/companies/${ico}`, { method: "DELETE" });
      updateSaveButton(false);
      showToast("Firma odebrána ze seznamu.", "");
      loadSavedCompanies();
    } catch {
      showToast("Nepodařilo se odebrat firmu.", "error");
    }
  } else {
    // Uložit
    const sidlo = c.sidlo || {};
    const payload = {
      ico,
      name:        c.obchodniJmeno || "",
      address:     sidlo.textovaAdresa || "",
      lat:         state.currentResult.coords?.lat || null,
      lon:         state.currentResult.coords?.lon || null,
      data:        c,
      data_source: state.currentResult.ares_source || "api",
    };

    try {
      await apiFetch("/api/companies", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      updateSaveButton(true);
      showToast(`Firma „${c.obchodniJmeno}" uložena.`, "success");
      loadSavedCompanies();
    } catch {
      showToast("Nepodařilo se uložit firmu.", "error");
    }
  }
}

// ─── Uložené firmy ────────────────────────────────────────────────────────────
async function loadSavedCompanies() {
  try {
    const companies = await apiFetch("/api/companies");
    state.savedCompanies = companies;
    renderSavedCompanies(companies);
  } catch {
    // Neblokující chyba – seznam jednoduše zůstane prázdný
  }
}

function renderSavedCompanies(companies) {
  if (!companies || companies.length === 0) {
    savedList.innerHTML = "";
    savedList.appendChild(emptyState);
    emptyState.classList.remove("hidden");
    return;
  }

  emptyState.classList.add("hidden");

  savedList.innerHTML = companies.map(c => {
    const lastVerified = c.last_verified
      ? new Date(c.last_verified).toLocaleDateString("cs-CZ", { day: "2-digit", month: "2-digit", year: "numeric" })
      : "—";
    const sourceLabel = c.data_source === "api" ? "API" : "cache";

    return `
      <div class="saved-item" data-ico="${escHtml(c.ico)}">
        <div class="saved-item-icon">🏢</div>
        <div class="saved-item-info">
          <div class="saved-item-name">${escHtml(c.name || "Neznámá firma")}</div>
          <div class="saved-item-meta">
            IČO: ${escHtml(c.ico)} &bull;
            ${escHtml(c.address || "Adresa neuvedena")} &bull;
            Ověřeno: ${lastVerified} &bull;
            Zdroj: ${sourceLabel}
          </div>
        </div>
        <div class="saved-item-actions">
          <button class="btn btn-danger" onclick="removeSaved(event, '${escHtml(c.ico)}')">
            🗑️ Odebrat
          </button>
        </div>
      </div>`;
  }).join("");

  // Kliknutí na řádek → znovu načíst detail firmy
  savedList.querySelectorAll(".saved-item").forEach(el => {
    el.addEventListener("click", e => {
      if (e.target.closest(".btn-danger")) return;
      const ico = el.dataset.ico;
      icoInput.value = ico;
      nazevInput.value = "";
      window.scrollTo({ top: 0, behavior: "smooth" });
      setTimeout(() => verifyForm.requestSubmit(), 300);
    });
  });
}

async function removeSaved(e, ico) {
  e.stopPropagation();
  try {
    await apiFetch(`/api/companies/${ico}`, { method: "DELETE" });
    showToast("Firma odebrána.", "");

    // Pokud je tato firma právě zobrazena, aktualizujeme tlačítko
    if (state.currentResult?.company?.ico === ico) {
      updateSaveButton(false);
    }

    loadSavedCompanies();
  } catch {
    showToast("Nepodařilo se odebrat firmu.", "error");
  }
}

// ─── Export ───────────────────────────────────────────────────────────────────
function exportCsv() {
  if (state.savedCompanies.length === 0) {
    showToast("Žádné uložené firmy k exportu.", "error");
    return;
  }
  window.location.href = "/api/export/csv";
}

async function exportJson() {
  if (state.savedCompanies.length === 0) {
    showToast("Žádné uložené firmy k exportu.", "error");
    return;
  }

  try {
    const data = await apiFetch("/api/export/json-data");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = "firmacheck_export.json";
    a.click();
    URL.revokeObjectURL(url);
  } catch {
    showToast("Export JSON selhal.", "error");
  }
}

async function copyJson() {
  if (state.savedCompanies.length === 0) {
    showToast("Žádné uložené firmy ke kopírování.", "error");
    return;
  }

  try {
    const data = await apiFetch("/api/export/json-data");
    await navigator.clipboard.writeText(JSON.stringify(data, null, 2));
    showToast("JSON zkopírován do schránky ✅", "success");
  } catch {
    showToast("Kopírování selhalo.", "error");
  }
}

// ─── Pomocné funkce ───────────────────────────────────────────────────────────

/** Fetch wrapper – automaticky nastaví hlavičky a deserializuje JSON. */
async function apiFetch(url, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const res = await fetch(url, { ...options, headers });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {}
    throw new Error(detail);
  }

  return res.json();
}

function setLoading(on) {
  if (on) {
    verifyBtn.disabled = true;
    verifyBtn.innerHTML = `<span class="spinner"></span> <span>Ověřuji…</span>`;
  } else {
    verifyBtn.disabled = false;
    verifyBtn.innerHTML = `<span class="btn-icon">🔎</span><span class="btn-label">Ověřit firmu</span>`;
  }
}

function showError(msg) {
  errorMsg.textContent = msg;
  errorSection.classList.remove("hidden");
  errorSection.scrollIntoView({ behavior: "smooth", block: "center" });
}

function hideError() {
  errorSection.classList.add("hidden");
}

let toastTimer;
function showToast(message, type = "") {
  toast.textContent = message;
  toast.className   = `toast show ${type}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 3200);
}

function escHtml(str) {
  if (str == null) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatDate(dateStr) {
  if (!dateStr) return "—";
  try {
    const d = new Date(dateStr);
    if (isNaN(d)) return dateStr;
    return d.toLocaleDateString("cs-CZ", { day: "2-digit", month: "2-digit", year: "numeric" });
  } catch {
    return dateStr;
  }
}

// Globální exponování pro inline onclick handlery
window.removeSaved = removeSaved;
