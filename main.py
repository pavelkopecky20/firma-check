"""
FirmaCheck – FastAPI backend.

Spuštění:
    uvicorn main:app --reload

Endpointy:
    GET  /                        – hlavní stránka
    POST /api/verify              – ověření firmy (ARES + geocoding)
    GET  /api/companies           – seznam uložených firem
    POST /api/companies           – uložení firmy
    DELETE /api/companies/{ico}   – smazání firmy
    GET  /api/companies/{ico}/saved – zjistí, zda je firma uložena
    GET  /api/export/csv          – export do CSV
    GET  /api/export/json-data    – export do JSON
"""

import csv
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, field_validator

import database as db
from ares_client import fetch_company_from_ares
from geocoding import geocode_address

# ─── Cesty – absolutní, aby fungovaly i na Vercelu ───────────────────────────
BASE_DIR = Path(__file__).parent

# ─── Inicializace aplikace ────────────────────────────────────────────────────

app = FastAPI(title="FirmaCheck", version="1.0.0", docs_url="/api/docs")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@app.on_event("startup")
async def on_startup() -> None:
    db.init_db()


# ─── Pydantic modely ─────────────────────────────────────────────────────────

class VerifyRequest(BaseModel):
    ico: str
    nazev: Optional[str] = None

    @field_validator("ico")
    @classmethod
    def normalize_ico(cls, v: str) -> str:
        v = v.strip().lstrip("0")          # odstraní mezery a přebytečné nuly
        return v.zfill(8)                  # doplní na 8 číslic zleva


class SaveRequest(BaseModel):
    ico: str
    name: str
    address: str
    lat: Optional[float] = None
    lon: Optional[float] = None
    data: dict
    data_source: str = "api"


# ─── Hlavní stránka ───────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("index.html", {"request": request})


# ─── Ověření firmy ────────────────────────────────────────────────────────────

@app.post("/api/verify")
async def verify(body: VerifyRequest) -> dict:
    ico = body.ico

    # Validace IČO (formát + kontrolní součet)
    if not _validate_ico(ico):
        raise HTTPException(
            status_code=400,
            detail="Neplatné IČO – musí mít 8 číslic a splňovat kontrolní součet.",
        )

    # ── ARES ──────────────────────────────────────────────────────────────────
    cached_ares = db.get_ares_cache(ico)
    if cached_ares:
        company = cached_ares
        ares_source = "cache"
    else:
        try:
            company = await fetch_company_from_ares(ico)
            db.set_ares_cache(ico, company)
            ares_source = "api"
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                raise HTTPException(
                    status_code=404,
                    detail=f"Firma s IČO {ico} nebyla v ARESu nalezena.",
                )
            raise HTTPException(status_code=502, detail="Chyba při komunikaci s ARES API.")
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail="ARES API neodpovídá – zkuste to za chvíli.")
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Neočekávaná chyba: {exc}")

    # ── Geocoding ─────────────────────────────────────────────────────────────
    address: str = (company.get("sidlo") or {}).get("textovaAdresa", "")
    coords: Optional[dict] = None
    geo_source: Optional[str] = None

    if address:
        cached_geo = db.get_geocoding_cache(address)
        if cached_geo:
            coords = cached_geo
            geo_source = "cache"
        else:
            try:
                coords = await geocode_address(address)
                if coords:
                    db.set_geocoding_cache(address, coords["lat"], coords["lon"])
                    geo_source = "api"
            except Exception:
                pass  # Geocoding není kritický – pokračujeme bez souřadnic

    # ── Porovnání názvu ───────────────────────────────────────────────────────
    name_match: Optional[dict] = None
    if body.nazev:
        name_match = _compare_names(body.nazev, company.get("obchodniJmeno", ""))

    # ── Uložena firma? ────────────────────────────────────────────────────────
    is_saved = db.is_company_saved(ico)

    return {
        "status": "nalezena",
        "ares_source": ares_source,
        "geo_source": geo_source,
        "company": company,
        "coords": coords,
        "name_match": name_match,
        "is_saved": is_saved,
    }


# ─── Uložené firmy ────────────────────────────────────────────────────────────

@app.get("/api/companies")
async def list_companies() -> list:
    return db.list_saved_companies()


@app.get("/api/companies/{ico}/saved")
async def check_saved(ico: str) -> dict:
    return {"saved": db.is_company_saved(ico.zfill(8))}


@app.post("/api/companies", status_code=201)
async def save_company(body: SaveRequest) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    db.upsert_saved_company({
        "ico": body.ico,
        "name": body.name,
        "address": body.address,
        "lat": body.lat,
        "lon": body.lon,
        "data": body.data,
        "data_source": body.data_source,
        "last_verified": now,
    })
    return {"ok": True, "ico": body.ico}


@app.delete("/api/companies/{ico}")
async def remove_company(ico: str) -> dict:
    db.delete_saved_company(ico.zfill(8))
    return {"ok": True}


# ─── Export ───────────────────────────────────────────────────────────────────

@app.get("/api/export/csv")
async def export_csv() -> StreamingResponse:
    companies = db.list_saved_companies()

    if not companies:
        raise HTTPException(status_code=404, detail="Žádné uložené firmy k exportu.")

    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    writer.writerow([
        "IČO", "Obchodní název", "Právní forma", "Stav subjektu",
        "Adresa sídla", "Datum vzniku", "Datum posledního ověření",
        "Zdroj dat", "Zeměpisná šířka", "Zeměpisná délka",
    ])

    for c in companies:
        raw: dict = json.loads(c.get("data") or "{}")
        writer.writerow([
            c.get("ico", ""),
            c.get("name", ""),
            raw.get("pravniFormaNazev", ""),
            raw.get("stavSubjektu", ""),
            c.get("address", ""),
            raw.get("datumVzniku", ""),
            c.get("last_verified", "")[:10],
            c.get("data_source", ""),
            c.get("lat") or "",
            c.get("lon") or "",
        ])

    # UTF-8 BOM – Excel v Čechách ho potřebuje pro správné zobrazení diakritiky
    content = "﻿" + output.getvalue()
    return StreamingResponse(
        iter([content.encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=firmacheck_export.csv"},
    )


@app.get("/api/export/json-data")
async def export_json() -> JSONResponse:
    companies = db.list_saved_companies()
    result = []
    for c in companies:
        c["data"] = json.loads(c.get("data") or "{}")
        result.append(c)
    return JSONResponse(content=result)


# ─── Pomocné funkce ───────────────────────────────────────────────────────────

def _validate_ico(ico: str) -> bool:
    """Validuje IČO pomocí formátu a kontrolního součtu dle české legislativy."""
    if len(ico) != 8 or not ico.isdigit():
        return False

    weights = [8, 7, 6, 5, 4, 3, 2]
    total = sum(w * int(d) for w, d in zip(weights, ico[:7]))
    remainder = total % 11

    if remainder == 0:
        expected = 1
    elif remainder == 1:
        expected = 0
    else:
        expected = 11 - remainder

    return expected == int(ico[7])


def _compare_names(input_name: str, ares_name: str) -> dict:
    """Porovná zadaný název firmy s názvem z ARESu."""

    def normalize(s: str) -> str:
        s = s.lower().strip()
        s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
        s = re.sub(r"\s+", " ", s).strip()
        return s

    n_in = normalize(input_name)
    n_ar = normalize(ares_name)

    if not n_ar:
        match_type = "nezjisteno"
    elif n_in == n_ar:
        match_type = "shoda"
    elif n_in in n_ar or n_ar.startswith(n_in):
        match_type = "castecna_shoda"
    else:
        # Zkusíme, zda jsou všechna slova vstupu obsažena v názvu
        words_in = set(n_in.split())
        words_ar = set(n_ar.split())
        if words_in and words_in.issubset(words_ar):
            match_type = "castecna_shoda"
        else:
            match_type = "neshoda"

    return {
        "type": match_type,
        "input": input_name,
        "ares": ares_name,
    }


# ─── Spuštění ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
