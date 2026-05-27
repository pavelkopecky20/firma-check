"""
SQLite cache a úložiště pro FirmaCheck.

Schéma:
  ares_cache        – cachuje odpovědi z ARES API (TTL 24 h)
  geocoding_cache   – cachuje výsledky geocodingu (trvalé)
  saved_companies   – uložené firmy uživatelem
"""

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

# Na Vercelu je filesystem read-only kromě /tmp – použijeme /tmp pokud existuje
# Na lokálním serveru (Railway, Render, vlastní) se použije složka projektu
import os
_tmp = Path("/tmp")
DB_PATH = (_tmp / "firmacheck.db") if _tmp.exists() and os.access(_tmp, os.W_OK) else (Path(__file__).parent / "firmacheck.db")
ARES_CACHE_TTL_HOURS = 24


# ─── Připojení ────────────────────────────────────────────────────────────────

def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


# ─── Inicializace DB ──────────────────────────────────────────────────────────

def init_db() -> None:
    with _conn() as con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS ares_cache (
                ico        TEXT PRIMARY KEY,
                data       TEXT NOT NULL,
                cached_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS geocoding_cache (
                address    TEXT PRIMARY KEY,
                lat        REAL NOT NULL,
                lon        REAL NOT NULL,
                cached_at  TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS saved_companies (
                ico            TEXT PRIMARY KEY,
                name           TEXT NOT NULL,
                address        TEXT,
                data           TEXT NOT NULL,
                lat            REAL,
                lon            REAL,
                last_verified  TEXT NOT NULL,
                data_source    TEXT NOT NULL DEFAULT 'api'
            );
        """)


# ─── ARES cache ───────────────────────────────────────────────────────────────

def get_ares_cache(ico: str) -> Optional[dict]:
    with _conn() as con:
        row = con.execute(
            "SELECT data, cached_at FROM ares_cache WHERE ico = ?", (ico,)
        ).fetchone()

    if row is None:
        return None

    cached_at = datetime.fromisoformat(row["cached_at"])
    # Pokud je cache starší než TTL, ignorujeme ji
    if datetime.now(timezone.utc) - cached_at > timedelta(hours=ARES_CACHE_TTL_HOURS):
        return None

    return json.loads(row["data"])


def set_ares_cache(ico: str, data: dict) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        con.execute(
            "INSERT OR REPLACE INTO ares_cache (ico, data, cached_at) VALUES (?, ?, ?)",
            (ico, json.dumps(data, ensure_ascii=False), now),
        )


# ─── Geocoding cache ──────────────────────────────────────────────────────────

def get_geocoding_cache(address: str) -> Optional[dict]:
    with _conn() as con:
        row = con.execute(
            "SELECT lat, lon FROM geocoding_cache WHERE address = ?", (address,)
        ).fetchone()

    if row is None:
        return None
    return {"lat": row["lat"], "lon": row["lon"]}


def set_geocoding_cache(address: str, lat: float, lon: float) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        con.execute(
            "INSERT OR REPLACE INTO geocoding_cache (address, lat, lon, cached_at) VALUES (?, ?, ?, ?)",
            (address, lat, lon, now),
        )


# ─── Uložené firmy ────────────────────────────────────────────────────────────

def list_saved_companies() -> list[dict]:
    with _conn() as con:
        rows = con.execute(
            "SELECT * FROM saved_companies ORDER BY last_verified DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_saved_company(payload: dict) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as con:
        con.execute(
            """
            INSERT OR REPLACE INTO saved_companies
                (ico, name, address, data, lat, lon, last_verified, data_source)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["ico"],
                payload.get("name", ""),
                payload.get("address", ""),
                json.dumps(payload.get("data", {}), ensure_ascii=False),
                payload.get("lat"),
                payload.get("lon"),
                payload.get("last_verified", now),
                payload.get("data_source", "api"),
            ),
        )


def delete_saved_company(ico: str) -> None:
    with _conn() as con:
        con.execute("DELETE FROM saved_companies WHERE ico = ?", (ico,))


def is_company_saved(ico: str) -> bool:
    with _conn() as con:
        row = con.execute(
            "SELECT 1 FROM saved_companies WHERE ico = ?", (ico,)
        ).fetchone()
    return row is not None
