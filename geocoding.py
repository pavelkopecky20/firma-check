"""
Geocodingový klient – OpenStreetMap Nominatim.

Proč Nominatim místo Mapy.cz?
  Mapy.cz Geocoding API vyžaduje registraci a API klíč.
  Nominatim je zcela zdarma, bez klíče, funguje dobře pro české
  adresy a je vhodný pro nekomerční/vzdělávací projekty.
  Výsledky se cachují v SQLite, takže limit 1 req/s Nominatim
  pravidel je snadné dodržet.

Podmínky použití Nominatim: https://operations.osmfoundation.org/policies/nominatim/
"""

import httpx
from typing import Optional

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
TIMEOUT = 10.0

HEADERS = {
    "User-Agent": "FirmaCheck/1.0 (educational project; pavelkopecky20@gmail.com)",
    "Accept-Language": "cs,en",
}


async def geocode_address(address: str) -> Optional[dict]:
    """
    Převede textovou adresu na zeměpisné souřadnice.

    Args:
        address: Textová adresa (např. „Jankovcova 1522/53, Praha 7, 170 00").

    Returns:
        Dict s klíči `lat`, `lon`, `display_name` nebo None při neúspěchu.
    """
    if not address or not address.strip():
        return None

    params = {
        "q": address,
        "format": "json",
        "limit": 1,
        "countrycodes": "cz",
        "addressdetails": 0,
    }

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.get(NOMINATIM_URL, params=params, headers=HEADERS)
        response.raise_for_status()
        results: list = response.json()

    if not results:
        # Zkusíme bez country filter – pro zahraniční sídla
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            params_no_country = {**params, "countrycodes": ""}
            response = await client.get(NOMINATIM_URL, params=params_no_country, headers=HEADERS)
            response.raise_for_status()
            results = response.json()

    if not results:
        return None

    hit = results[0]
    return {
        "lat": float(hit["lat"]),
        "lon": float(hit["lon"]),
        "display_name": hit.get("display_name", address),
    }
