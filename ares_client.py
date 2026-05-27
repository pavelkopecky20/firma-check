"""
Klient pro ARES REST API.

Dokumentace: https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/v3/api-docs
Hlavní endpoint: GET /ekonomicke-subjekty/{ico}
"""

import httpx

BASE_URL = "https://ares.gov.cz/ekonomicke-subjekty-v-be/rest"
TIMEOUT = 12.0  # sekund

# Mapování kódů právních forem na česky čitelné názvy
LEGAL_FORMS: dict[str, str] = {
    "101": "Fyzická osoba – živnostník",
    "105": "Zemědělský podnikatel (FO)",
    "111": "Veřejná obchodní společnost (v.o.s.)",
    "112": "Sdružení (v.o.s.)",
    "113": "Komanditní společnost (k.s.)",
    "117": "Společnost s ručením omezeným (s.r.o.)",
    "118": "Akciová společnost se zahraničním podílem",
    "121": "Akciová společnost (a.s.)",
    "141": "Obecně prospěšná společnost",
    "145": "Nadace",
    "147": "Nadační fond",
    "151": "Zájmové sdružení právnických osob",
    "161": "Příspěvková organizace",
    "162": "Státní podnik",
    "165": "Státní příspěvková organizace",
    "166": "Kraj",
    "167": "Obec",
    "261": "Příspěvková org. územního samosprávného celku",
    "301": "Státní orgán",
    "302": "Organizační složka státu",
    "421": "Spolek",
    "422": "Pobočný spolek",
    "431": "Ústav",
    "521": "Zdravotní pojišťovna",
    "601": "Školská právnická osoba",
    "641": "Společenství vlastníků jednotek",
    "706": "Výrobní družstvo",
    "707": "Spotřební družstvo",
    "745": "Banka",
    "751": "Spořitelní a úvěrní družstvo",
    "804": "Evropská společnost (SE)",
    "906": "FO – zemědělský podnikatel",
}

HEADERS = {
    "Accept": "application/json",
    "User-Agent": "FirmaCheck/1.0 (educational project; pavelkopecky20@gmail.com)",
}


async def fetch_company_from_ares(ico: str) -> dict:
    """
    Načte data firmy z ARES API podle IČO.

    Returns:
        dict s daty firmy obohacenými o `pravniFormaNazev`.

    Raises:
        httpx.HTTPStatusError: při HTTP chybě (včetně 404).
        httpx.TimeoutException: při vypršení časového limitu.
    """
    url = f"{BASE_URL}/ekonomicke-subjekty/{ico}"

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.get(url, headers=HEADERS)
        response.raise_for_status()
        data: dict = response.json()

    # Přidáme čitelný název právní formy
    code = str(data.get("pravniForma", ""))
    data["pravniFormaNazev"] = LEGAL_FORMS.get(code, f"Kód {code}" if code else "Neuvedeno")

    # Normalizujeme datum vzniku/zániku na YYYY-MM-DD
    for field in ("datumVzniku", "datumZaniku"):
        val = data.get(field)
        if val and "T" in str(val):
            data[field] = str(val)[:10]

    return data


async def search_companies(query: str, start: int = 0, pocet: int = 10) -> list[dict]:
    """
    Fulltextové vyhledávání firem podle názvu v ARES.
    Vrací seznam nalezených subjektů.
    """
    url = f"{BASE_URL}/ekonomicke-subjekty/vyhledat"
    payload = {
        "obchodniJmeno": query,
        "start": start,
        "pocet": pocet,
    }

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(url, json=payload, headers=HEADERS)
        response.raise_for_status()
        return response.json().get("ekonomickeSubjekty", [])
