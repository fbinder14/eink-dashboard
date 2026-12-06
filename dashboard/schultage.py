"""Schultage: Montag bis Freitag ohne Schulferien und Feiertage (OpenHolidays API)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

_API = "https://openholidaysapi.org"


def freie_zeiten(bundesland: str, heute: date) -> list[list[str]]:
    """Ferien- und Feiertagszeiträume der nächsten zwei Wochen als [[von, bis], ...]."""
    import requests

    zeiten = []
    for art in ("SchoolHolidays", "PublicHolidays"):
        antwort = requests.get(f"{_API}/{art}", timeout=20, headers={"accept": "application/json"}, params={
            "countryIsoCode": bundesland.split("-")[0], "subdivisionCode": bundesland,
            "validFrom": heute.isoformat(), "validTo": (heute + timedelta(days=14)).isoformat()})
        antwort.raise_for_status()
        zeiten += [[e["startDate"], e["endDate"]] for e in antwort.json()]
    return zeiten


def ist_schultag(tag: date, frei: list[list[str]], zusaetzlich: list[str]) -> bool:
    if tag.weekday() >= 5 or tag.isoformat() in {str(z) for z in zusaetzlich}:
        return False
    return not any(von <= tag.isoformat() <= bis for von, bis in frei)


def heute_anzeigen(acfg: dict, jetzt: datetime, cache: dict | None, demo: bool) -> tuple[bool, dict | None]:
    """Gibt (anzeigen, neuer Cache) zurück. Der Cache wird einmal pro Tag erneuert."""
    tage = acfg.get("tage", "schultage")
    heute = jetzt.date()
    if tage == "taeglich":
        return True, cache
    if tage == "werktage" or demo:
        return heute.weekday() < 5, cache
    if not cache or cache.get("geholt") != heute.isoformat():
        try:
            cache = {"geholt": heute.isoformat(),
                     "frei": freie_zeiten(acfg.get("bundesland", "DE-BY"), heute)}
        except Exception as fehler:
            print(f"  Ferienkalender nicht erreichbar ({type(fehler).__name__}) – nehme letzten Stand")
    frei = (cache or {}).get("frei", [])  # ohne jede Auskunft: Mo–Fr gilt als Schultag
    return ist_schultag(heute, frei, acfg.get("zusaetzlich_frei") or []), cache
