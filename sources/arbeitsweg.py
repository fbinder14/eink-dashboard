"""Fahrzeit zur Arbeit mit aktuellem Verkehr (TomTom Routing API, kostenloses Kontingent).

Secrets (alle drei nötig, sonst zeigt das Schild weiter den Tagesmodus):
  TOMTOM_KEY     API-Schlüssel von developer.tomtom.com
  ARBEIT_START   Koordinaten der Abfahrt "Breite, Länge" (Google Maps: Rechtsklick, Zahlen anklicken)
  ARBEIT_ZIEL    Koordinaten der Arbeit, gleiches Format
Variablen (optional):
  ARBEIT_NORMAL  übliche Fahrzeit in Minuten               (Standard 17)
  ARBEIT_ROT_AB  ab so vielen Minuten mehr wird es rot     (Standard 5)

Das Log dieses Repos ist öffentlich: Die Adresse der Abfrage enthält Schlüssel und Koordinaten,
deshalb werden Fehlermeldungen von requests hier nie im Wortlaut ausgegeben.
"""
import requests

from .util import env

URL = "https://api.tomtom.com/routing/1/calculateRoute/{}:{}/json"


def eingerichtet() -> bool:
    return all(env(k) for k in ("TOMTOM_KEY", "ARBEIT_START", "ARBEIT_ZIEL"))


def _zahl(name, std):
    try:
        return int(env(name) or std)
    except ValueError:
        print(f"{name}: keine ganze Zahl, nutze {std}")
        return std


def _punkt(name):
    """"48.1, 10.8" (auch mit Klammern) -> "48.1,10.8"."""
    try:
        breite, laenge = (float(x) for x in env(name).strip("()").split(","))
    except ValueError:
        raise ValueError(f'{name} nicht lesbar, erwartet "Breite, Länge" wie 48.1234, 10.1234') from None
    if not (-90 <= breite <= 90 and -180 <= laenge <= 180):
        raise ValueError(f"{name}: Koordinaten außerhalb des gültigen Bereichs")
    return f"{breite},{laenge}"


def _minuten():
    ort = URL.format(_punkt("ARBEIT_START"), _punkt("ARBEIT_ZIEL"))
    params = {"key": env("TOMTOM_KEY"), "traffic": "true", "travelMode": "car", "routeType": "fastest"}
    for versuch in (1, 2):
        try:
            r = requests.get(ort, params=params, timeout=15)
        except requests.RequestException as e:
            grund = type(e).__name__  # Meldung selbst enthält die Adresse
        else:
            if r.status_code == 200:
                return round(r.json()["routes"][0]["summary"]["travelTimeInSeconds"] / 60)
            grund = f"HTTP {r.status_code}"
            if r.status_code in (401, 403):
                grund += " (TOMTOM_KEY prüfen)"
            if r.status_code < 500:
                break
    raise ValueError(f"TomTom antwortet nicht wie erwartet: {grund}")


def bewerten(minuten):
    normal = _zahl("ARBEIT_NORMAL", 17)
    plus = minuten - normal
    return {"minuten": minuten, "normal": normal, "plus": plus,
            "rot": plus >= _zahl("ARBEIT_ROT_AB", 5), "fehler": ""}


def fetch():
    if env("ARBEIT_DEMO"):  # Beispiel-Fahrzeit in Minuten, zum Testen
        return bewerten(int(env("ARBEIT_DEMO")))
    try:
        res = bewerten(_minuten())
        print(f"Arbeitsweg: Fahrzeit abgerufen, {'verzögert' if res['rot'] else 'im üblichen Rahmen'}")
        return res
    except ValueError as e:  # eigene Meldungen, ohne Adresse
        print("Arbeitsweg: Abruf fehlgeschlagen:", e)
    except Exception as e:  # noqa: BLE001
        print("Arbeitsweg: Abruf fehlgeschlagen:", type(e).__name__)
    return {"minuten": None, "fehler": "Fahrzeit gerade nicht abrufbar"}
