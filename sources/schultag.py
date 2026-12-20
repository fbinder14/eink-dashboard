"""Schultage in Bayern: Montag bis Freitag ohne Feiertage und Schulferien.

Ferien kommen von OpenHolidays (openholidaysapi.org, kostenlos, ohne Schlüssel).
Fällt der Abruf aus, gilt die eingebaute Tabelle (Kultusministerium Bayern).
Zusätzliche schulfreie Tage der eigenen Schule (z. B. bewegliche Ferientage):
Variable SCHULFREI, kommagetrennt, z. B. "2027-01-11,2027-05-07".
"""
from datetime import date, timedelta
from functools import lru_cache

import requests

from .util import env

# Bayerische Schulferien laut km.bayern.de (erster und letzter freier Tag).
# Nur Rückfallebene, falls OpenHolidays nicht erreichbar ist.
FERIEN_TABELLE = [
    (date(2026, 8, 3), date(2026, 9, 14)),     # Sommer 2026
    (date(2026, 11, 2), date(2026, 11, 6)),    # Herbst
    (date(2026, 12, 24), date(2027, 1, 8)),    # Weihnachten
    (date(2027, 2, 8), date(2027, 2, 12)),     # Frühjahr
    (date(2027, 3, 22), date(2027, 4, 2)),     # Ostern
    (date(2027, 5, 18), date(2027, 5, 28)),    # Pfingsten
    (date(2027, 8, 2), date(2027, 9, 13)),     # Sommer 2027
]


def _ostersonntag(j: int) -> date:
    """Gaußsche Osterformel (gregorianisch)."""
    a, b, c = j % 19, j // 100, j % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7  # noqa: E741
    m = (a + 11 * h + 22 * l) // 451
    monat = (h + l - 7 * m + 114) // 31
    tag = (h + l - 7 * m + 114) % 31 + 1
    return date(j, monat, tag)


def feiertage(j: int) -> set:
    """Gesetzliche Feiertage in Bayern plus Buß- und Bettag (in Bayern schulfrei)."""
    o = _ostersonntag(j)
    buss = date(j, 11, 22)
    while buss.weekday() != 2:  # Mittwoch vor dem 23. November
        buss -= timedelta(days=1)
    return {
        date(j, 1, 1), date(j, 1, 6), o - timedelta(2), o + timedelta(1), date(j, 5, 1),
        o + timedelta(39), o + timedelta(50), o + timedelta(60), date(j, 8, 15),
        date(j, 10, 3), date(j, 11, 1), date(j, 12, 25), date(j, 12, 26), buss,
    }


@lru_cache(maxsize=4)
def _ferien_online(j: int):
    r = requests.get("https://openholidaysapi.org/SchoolHolidays", timeout=15, params={
        "countryIsoCode": "DE", "subdivisionCode": "DE-BY", "languageIsoCode": "DE",
        "validFrom": f"{j}-01-01", "validTo": f"{j}-12-31",
    }, headers={"Accept": "application/json"})
    r.raise_for_status()
    return [(date.fromisoformat(x["startDate"]), date.fromisoformat(x["endDate"])) for x in r.json()]


def ferien(j: int):
    """Liste (von, bis) der Ferien, die das Jahr j berühren."""
    try:
        liste = _ferien_online(j)
        if liste:
            return liste
    except Exception as e:  # noqa: BLE001
        print("Schulferien: OpenHolidays nicht erreichbar, nutze eingebaute Tabelle:", e)
    if not any(v.year == j or b.year == j for v, b in FERIEN_TABELLE):
        print(f"Schulferien: keine Daten für {j}, Ferien werden nicht erkannt (Tabelle in sources/schultag.py ergänzen).")
    return FERIEN_TABELLE


def _schulfrei_extra():
    tage = set()
    for teil in env("SCHULFREI").replace(";", ",").split(","):
        teil = teil.strip()
        if teil:
            try:
                tage.add(date.fromisoformat(teil))
            except ValueError:
                print("SCHULFREI: Datum nicht lesbar (Format JJJJ-MM-TT):", teil)
    return tage


def ist_schultag(d: date) -> bool:
    if d.weekday() >= 5 or d in feiertage(d.year) or d in _schulfrei_extra():
        return False
    return not any(von <= d <= bis for von, bis in ferien(d.year))
