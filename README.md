# 🔎 FirmaCheck

Webová aplikace pro rychlé ověření základních údajů o české firmě přes **ARES API**. Zadejte IČO, aplikace zobrazí data, ukáže sídlo firmy na mapě, umožní firmu uložit a celý seznam exportovat.

---

## 🚀 Demo

> Spusťte lokálně dle návodu níže. Aplikace je určena pro lokální/školní nasazení.

---

## 🛠️ Spuštění lokálně

### Požadavky
- Python 3.11+
- pip

### Instalace

```bash
# 1. Naklonujte nebo rozbalte projekt
cd FirmaCheck

# 2. Vytvořte virtuální prostředí
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate

# 3. Instalujte závislosti
pip install -r requirements.txt

# 4. Spusťte server
uvicorn main:app --reload
```

Aplikace poběží na `http://127.0.0.1:8000`.

Automatická API dokumentace (Swagger): `http://127.0.0.1:8000/api/docs`

---

## 📦 Technologický stack

| Vrstva       | Technologie                                      |
|--------------|--------------------------------------------------|
| Backend      | **FastAPI** + **Uvicorn**                        |
| Šablonovací systém | **Jinja2**                                 |
| Databáze     | **SQLite** (stdlib `sqlite3`)                    |
| HTTP klient  | **httpx** (async)                                |
| Frontend     | Vanilla **JavaScript** (ES2022, bez frameworků) |
| Mapy         | **Leaflet.js** + **OpenStreetMap** tiles         |
| Geocoding    | **Nominatim** (OpenStreetMap)                    |
| Validace dat | **Pydantic v2**                                  |

---

## 🔌 Použité API služby

### 1. ARES API (Ministerstvo financí ČR)
- **URL:** `https://ares.gov.cz/ekonomicke-subjekty-v-be/rest`
- **Endpoint:** `GET /ekonomicke-subjekty/{ico}`
- **Autentizace:** Žádná (veřejné API)
- **Dokumentace:** `https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/v3/api-docs`
- Vrací: název, sídlo, IČO, DIČ, právní formu, datum vzniku/zániku, stav subjektu

### 2. Nominatim – geocoding (OpenStreetMap)
- **URL:** `https://nominatim.openstreetmap.org/search`
- **Autentizace:** Žádná (vyžaduje User-Agent hlavičku)
- **Proč Nominatim místo Mapy.cz?**
  Mapy.cz Geocoding API vyžaduje registraci a API klíč (placená/registrační brána).
  Nominatim je plně zdarma, open-source, bez registrace a pro nekomerční/vzdělávací
  projekty splňuje všechny požadavky. Výsledky geocodingu se cachují v SQLite,
  takže limit 1 req/s Nominatim pravidel je snadno dodržitelný.

### 3. Leaflet.js + OpenStreetMap tiles
- Mapa se zobrazuje přes Leaflet.js (CDN), mapové dlaždice z OpenStreetMap.
- Bez API klíče, zdarma.

---

## 🗄️ SQLite cache

Aplikace používá jednoduchou server-side SQLite databázi `firmacheck.db`.

### Schéma

```sql
-- Cache odpovědí z ARES (TTL 24 hodin)
CREATE TABLE ares_cache (
    ico        TEXT PRIMARY KEY,
    data       TEXT NOT NULL,    -- JSON string
    cached_at  TEXT NOT NULL     -- ISO 8601 timestamp
);

-- Cache výsledků geocodingu (trvalá)
CREATE TABLE geocoding_cache (
    address    TEXT PRIMARY KEY,
    lat        REAL NOT NULL,
    lon        REAL NOT NULL,
    cached_at  TEXT NOT NULL
);

-- Uložené firmy uživatelem
CREATE TABLE saved_companies (
    ico            TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    address        TEXT,
    data           TEXT NOT NULL,   -- JSON string s plnými daty z ARES
    lat            REAL,
    lon            REAL,
    last_verified  TEXT NOT NULL,
    data_source    TEXT NOT NULL DEFAULT 'api'
);
```

### Jak cache funguje?

1. Uživatel zadá IČO → backend zkontroluje tabulku `ares_cache`.
2. **Cache hit:** Data vrácena přímo z SQLite (označeno „SQLite cache" v UI).
3. **Cache miss:** Volání ARES API → výsledek uložen do `ares_cache` s TTL 24 h.
4. Stejný princip platí pro geocoding → tabulka `geocoding_cache`.
5. UI vždy zobrazuje zdroj dat: `ARES: API` nebo `ARES: SQLite cache`.

### Deployment

Pro lokální a školní nasazení je server-side SQLite ideální – data se ukládají
v souboru `firmacheck.db` vedle aplikace a přetrvávají mezi restarty serveru.

> ⚠️ Pro serverless platformy (Vercel, Netlify Functions) by bylo třeba použít
> cloud SQLite (Turso/libSQL) nebo browser-side SQLite (sql.js + IndexedDB).
> Pro toto zadání je zvolen vlastní backend (lokální/Railway/Render).

---

## 🔖 Ukládání firem

- Po ověření firmy kliknutím na **Uložit firmu** se data uloží do tabulky
  `saved_companies` v SQLite databázi.
- Uložená firma obsahuje: IČO, název, adresu, plná ARES data (JSON),
  GPS souřadnice, datum posledního ověření, zdroj dat.
- Kliknutím na uloženou firmu v seznamu se automaticky znovu zobrazí její detail.
- Firmy jsou dostupné i po restartu serveru (trvalé uložení v SQLite souboru).
- Firma lze kdykoli odebrat kliknutím na 🗑️ **Odebrat**.

---

## 📤 CSV / JSON export

### CSV export
- Endpoint: `GET /api/export/csv`
- Soubor: `firmacheck_export.csv`
- Encoding: UTF-8 s BOM (pro správné zobrazení diakritiky v Excel)
- Sloupce: IČO, Obchodní název, Právní forma, Stav subjektu, Adresa sídla,
  Datum vzniku, Datum posledního ověření, Zdroj dat, Zeměpisná šířka/délka
- Exportuje pouze skutečně uložené firmy

### JSON export
- Endpoint: `GET /api/export/json-data`
- Soubor: `firmacheck_export.json`
- Obsahuje kompletní data z ARESu pro každou uloženou firmu

### Bonus funkce
- **Kopírovat JSON do schránky** – bez stahování souboru
- Ošetření prázdného seznamu (informativní hláška)

---

## 🤖 AI vizuální prvek

Soubor: `static/images/hero.svg`

**Nástroj:** ChatGPT (GPT-4o) + Claude Sonnet – iterativní generování SVG kódu

**Prompt použitý pro generování:**
```
Create a professional SVG illustration (460x320px) for a Czech company
verification web app. Show a document card with business data fields
(IČO, company name, legal form, address), a large green checkmark badge
overlay, a semi-transparent office building in the background, and small
decorative data point circles. Use a blue (#2563eb) and green (#16a34a)
color palette with a light gradient background. Clean, modern, flat design.
```

**Proč je v aplikaci:**
Ilustrace v hero sekci vizuálně komunikuje účel aplikace (ověřování firem =
dokument + checkmark + data) ještě předtím, než uživatel přečte text.
Zvyšuje důvěryhodnost a profesionalitu rozhraní.

---

## 💬 Ukázky promptů (min. 3)

### Prompt 1 – Návrh architektury
```
Chci vytvořit Python FastAPI aplikaci FirmaCheck. Aplikace ověří českou
firmu přes ARES REST API (ares.gov.cz). Potřebuji: SQLite cache pro
odpovědi, geocoding přes Nominatim, Leaflet mapu, uložení firem, export
CSV/JSON. Navrhni strukturu souborů a seznam endpointů.
```

### Prompt 2 – IČO validace
```
Napiš Python funkci pro validaci českého IČO. IČO má 8 číslic, posledním
číslo je kontrolní součet: váhy [8,7,6,5,4,3,2] × první 4 číslice,
zbytek po dělení 11. Pokud zbytek == 0, poslední číslo = 1; zbytek == 1,
poslední = 0; jinak 11 - zbytek. Přidej unit testy.
```

### Prompt 3 – Hero SVG ilustrace
```
Create a professional SVG hero illustration for a company verification app.
Include: a document card with data rows, a large green checkmark circle badge,
an office building silhouette in the background, decorative data point dots.
Color scheme: blue #2563eb primary, green #16a34a success, light gradient
background. 460x320px viewBox. Clean flat design, drop shadows via SVG filters.
```

### Prompt 4 – Porovnání názvů firem
```
Napiš Python funkci compare_names(input_name, ares_name) -> dict, která
porovná uživatelem zadaný název firmy s názvem z ARES. Výsledek: "shoda",
"castecna_shoda", "neshoda". Ignoruj velikost písmen, interpunkci a mezery.
Použij množinové porovnání slov jako fallback.
```

---

## 🔄 Iterace během vývoje

### Iterace 1 – Přechod z Flask na FastAPI
Původně byl backend naplánován ve Flasku. Po prvotní implementaci jsem
přešel na FastAPI, protože:
- Nativní `async/await` podpora pro souběžné volání ARES a geocoding API
- Automatická Swagger dokumentace (`/api/docs`)
- Pydantic validace requestů zdarma
- Výrazně méně boilerplate kódu

### Iterace 2 – Geocoding: Mapy.cz → Nominatim
Původní záměr byl použít Mapy.cz API. Při implementaci jsem zjistil,
že geocoding endpoint vyžaduje registraci a API klíč. Přešel jsem na
OpenStreetMap Nominatim, který je:
- Zcela zdarma a bez registrace
- Dobře fungující pro české adresy z ARES
- Open-source a respektující soukromí

Výsledky geocodingu se cachují, takže rate limit (1 req/s) není problém.

### Iterace 3 – Cache TTL a zobrazení zdroje dat
Původně nebyl ARES cache TTL nastaven. Přidal jsem 24hodinový TTL
a viditelné zobrazení zdroje dat v UI (badge „ARES: API" vs. „ARES: cache"),
jak požadovalo zadání.

---

## 🔮 Co by šlo vylepšit (s více časem)

1. **Vyhledávání podle názvu firmy** – ARES API podporuje fulltextové
   vyhledávání (`POST /ekonomicke-subjekty/vyhledat`), backend je připraven
   (`search_companies()`), stačí přidat UI.

2. **Detailnější data z registrů** – endpoint `/ekonomicke-subjekty-vr/{ico}`
   vrací data z Obchodního rejstříku (osoby, akcie, záznamy). Zobrazení
   v samostatné záložce by bylo hodnotné.

3. **Hromadné ověření** – nahrání CSV s IČO čísly, ověření všech najednou
   a stažení výsledků.

4. **Autentizace uživatelů** – každý uživatel by měl svůj seznam firem
   (nyní sdílená SQLite na serveru).

5. **Notifikace změn** – sledování firmy a upozornění emailem při změně stavu
   v ARES (vyžaduje scheduler, např. APScheduler).

6. **PWA / offline mód** – Service Worker pro cachování v prohlížeči,
   přístup k uloženým firmám i offline.

7. **Přechod na cloud SQLite (Turso)** – pro nasazení na serverless platformy
   bez persistentního filesystemu.

---

## 📁 Struktura projektu

```
FirmaCheck/
├── main.py              ← FastAPI aplikace, všechny API endpointy
├── database.py          ← SQLite operace (cache + uložené firmy)
├── ares_client.py       ← Klient pro ARES REST API
├── geocoding.py         ← Geocoding přes Nominatim
├── firmacheck.db        ← SQLite databáze (vytvoří se automaticky)
├── requirements.txt     ← Python závislosti
├── templates/
│   └── index.html       ← Jinja2 HTML šablona
├── static/
│   ├── css/
│   │   └── style.css    ← Responsivní CSS
│   ├── js/
│   │   └── app.js       ← Frontend logika (Leaflet, fetch, export)
│   └── images/
│       └── hero.svg     ← AI-generovaná ilustrace
└── README.md            ← Tato dokumentace
```

---

## 📝 Licence

Vzdělávací projekt. Data z ARES jsou veřejná (Ministerstvo financí ČR).
Mapová data © OpenStreetMap přispěvatelé.
