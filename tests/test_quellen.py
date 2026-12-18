"""Tests mit nachgebauten Antworten von Tibber, Open-Meteo und iCal (ohne Netzzugriff).

Aufruf:  python -m pytest -q
"""
from datetime import datetime, timedelta

import icalendar
import pytest
from PIL import Image

from sources import ical, tibber, weather
from sources.util import TZ

JETZT = "2026-12-17T15:10"


@pytest.fixture(autouse=True)
def feste_zeit(monkeypatch):
    monkeypatch.setenv("JETZT", JETZT)
    for name in ("TIBBER_TOKEN", "GCAL_ICS_URLS", "WASTE_ICS_URL", "BREITE", "LAENGE",
                 "MUELL_ORT", "MUELL_GEMEINDE", "MUELL_ORTSTEIL", "MUELL_STRASSE", "MUELL_HAUSNR", "MUELL_DIENST",
                 "MUELL_IGNORIEREN"):
        monkeypatch.delenv(name, raising=False)


class Antwort:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


# ------------------------------------------------------------------ Tibber
def _viertelstunden(tag, preis):
    start = datetime(2026, 12, tag, tzinfo=TZ)
    return [{"total": preis(i / 4), "startsAt": (start + timedelta(minutes=15 * i)).isoformat()}
            for i in range(96)]


def test_tibber_viertelstundenpreise(monkeypatch):
    heute = _viertelstunden(17, lambda h: 0.30 if 17 <= h < 20 else 0.22)
    morgen = _viertelstunden(18, lambda h: 0.18 if 11 <= h < 15 else 0.25)
    data = {"data": {"viewer": {"homes": [{"currentSubscription": {"priceInfo": {
        "current": {"total": 0.2234, "level": "CHEAP", "startsAt": heute[60]["startsAt"]},
        "today": heute, "tomorrow": morgen}}}]}}}
    monkeypatch.setenv("TIBBER_TOKEN", "x")
    monkeypatch.setattr(tibber.requests, "post", lambda *a, **k: Antwort(data))
    d = tibber.fetch()
    assert d["demo"] is False
    assert d["now"] == "22,3"
    assert d["level"] == "günstig"
    assert len(d["bars"]) == 24
    assert d["expensive"] == "17–20 Uhr"
    assert d["rec"] == "Besser morgen ab 11 Uhr"


def test_tibber_ohne_preise_fuer_morgen(monkeypatch):
    heute = _viertelstunden(17, lambda h: 0.25)
    data = {"data": {"viewer": {"homes": [{"currentSubscription": {"priceInfo": {
        "current": {"total": 0.25, "level": "NORMAL", "startsAt": heute[0]["startsAt"]},
        "today": heute, "tomorrow": []}}}]}}}
    monkeypatch.setenv("TIBBER_TOKEN", "x")
    monkeypatch.setattr(tibber.requests, "post", lambda *a, **k: Antwort(data))
    d = tibber.fetch()
    assert d["demo"] is False and d["rec"] == "Jetzt ist gut"


def test_tibber_fehler_gibt_demodaten(monkeypatch):
    monkeypatch.setenv("TIBBER_TOKEN", "falsch")

    def kaputt(*a, **k):
        raise RuntimeError("401")
    monkeypatch.setattr(tibber.requests, "post", kaputt)
    assert tibber.fetch()["demo"] is True


# ------------------------------------------------------------------ Wetter
def test_wetter_open_meteo(monkeypatch):
    zeiten = [f"2026-12-{17 + h // 24}T{h % 24:02d}:00" for h in range(48)]
    data = {
        "current": {"temperature_2m": -0.4, "weather_code": 61, "wind_speed_10m": 14, "wind_direction_10m": 265},
        "hourly": {"time": zeiten, "temperature_2m": [0.5] * 48,
                   "precipitation_probability": [70 if h == 18 else 10 for h in range(48)],
                   "weather_code": [61] * 48},
        "daily": {"temperature_2m_max": [3.2, 4], "temperature_2m_min": [-2.6, 0], "weather_code": [61, 3]},
    }
    monkeypatch.setenv("BREITE", "48.1")
    monkeypatch.setenv("LAENGE", "11.5")
    monkeypatch.setattr(weather.requests, "get", lambda *a, **k: Antwort(data))
    d = weather.fetch()
    assert d["demo"] is False
    assert d["temp"] == "0°" and d["hilo"] == "3° / −3°"
    assert d["rain_from"] == 18 and d["umbrella"] is True
    assert d["warn"] == "Glätte möglich"
    assert d["wind"] == "Wind 14 km/h aus West"
    assert d["hours"][0][0] == "16"


# ------------------------------------------------------------------ Kalender
ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:test
BEGIN:VEVENT
UID:1
DTSTART;TZID=Europe/Berlin:20261203T163000
DTEND;TZID=Europe/Berlin:20261203T173000
RRULE:FREQ=WEEKLY;BYDAY=TH
SUMMARY:Klavierstunde
LOCATION:Musikschule, Hauptstr. 1
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART:20261217T070000Z
DTEND:20261217T073000Z
SUMMARY:Zahnarzt
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART;VALUE=DATE:20261215
DTEND;VALUE=DATE:20261220
SUMMARY:Oma zu Besuch
END:VEVENT
BEGIN:VEVENT
UID:4
DTSTART;VALUE=DATE:20261219
DTEND;VALUE=DATE:20261220
SUMMARY:Oma Rosi hat Geburtstag
END:VEVENT
BEGIN:VEVENT
UID:5
DTSTART;TZID=Europe/Berlin:20261218T080000
DTEND;TZID=Europe/Berlin:20261218T090000
SUMMARY:Mathe-Schulaufgabe
END:VEVENT
END:VCALENDAR
"""


def test_kalender(monkeypatch):
    monkeypatch.setenv("GCAL_ICS_URLS", "Lena|https://example.invalid/a.ics")
    monkeypatch.setattr(ical, "_load", lambda url: icalendar.Calendar.from_ical(ICS))
    d = ical.fetch_calendar()
    assert d["demo"] is False
    assert [(i["t"], i["w"], i["done"], i["nx"]) for i in d["today"]] == [
        ("08:00", "Lena: Zahnarzt", True, False),
        ("16:30", "Lena: Klavierstunde", False, True),
    ]
    assert d["today"][1]["s"] == "Musikschule"
    assert d["allday"] == ["Lena: Oma zu Besuch"]  # mehrtägig, begann vorgestern
    assert d["birthday"] == "Sa: Oma Rosi"
    assert d["tomorrow"] == "08:00 Lena: Mathe-Schulaufgabe"


MUELL = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:test
BEGIN:VEVENT
UID:a
DTSTART;VALUE=DATE:20261218
SUMMARY:Papiertonne
END:VEVENT
BEGIN:VEVENT
UID:b
DTSTART;VALUE=DATE:20261222
SUMMARY:Restmüll
END:VEVENT
BEGIN:VEVENT
UID:c
DTSTART;VALUE=DATE:20261229
SUMMARY:Gelber Sack
END:VEVENT
END:VCALENDAR
"""


def test_muell(monkeypatch):
    monkeypatch.setenv("WASTE_ICS_URL", "https://example.invalid/m.ics")
    monkeypatch.setattr(ical, "_load", lambda url: icalendar.Calendar.from_ical(MUELL))
    d = ical.fetch_waste()
    assert d["demo"] is False
    assert d["door"]["badge"] == "HEUTE ABEND" and d["door"]["main"] == "Papier"
    assert [b["n"] for b in d["bins"]] == ["Papier", "Restmüll", "Gelber Sack"]


class CTraceAntwort:
    def __init__(self, status=200, headers=None, content=b""):
        self.status_code, self.headers, self.content = status, headers or {}, content

    def raise_for_status(self):
        pass


def test_muell_ctrace(monkeypatch):
    """Sitzung aus der Weiterleitung lesen und mit ihr den iCal-Export holen."""
    for k, v in {"MUELL_ORT": "Musterort", "MUELL_STRASSE": "Hauptstraße", "MUELL_HAUSNR": "1"}.items():
        monkeypatch.setenv(k, v)
    aufrufe = []
    ics = ("\ufeff" + MUELL.replace("Papiertonne", "Abfuhr: Papiertonne").replace(
        "END:VCALENDAR", "BEGIN:VEVENT\nUID:b2\nDTSTART;VALUE=DATE:20261219\nSUMMARY:Abfuhr: Restmüll Container\n"
                         "END:VEVENT\nEND:VCALENDAR")
        .replace("SUMMARY:Gelber Sack", "SUMMARY:Abfuhr: Wertstofftonne / Gelber Container")).encode("utf-8")

    def get(self, url, params=None, allow_redirects=True, timeout=None):
        aufrufe.append((url, params))
        if url.endswith("/Abfallkalender"):
            return CTraceAntwort(302, {"location": "/augsburglandkreis/(S(abc123))/Abfallkalender"})
        return CTraceAntwort(content=ics)

    monkeypatch.setattr(ical.requests.Session, "get", get)
    d = ical.fetch_waste()
    assert aufrufe[1][0] == "https://web.c-trace.de/augsburglandkreis/(S(abc123))/abfallkalender/cal"
    assert aufrufe[1][1]["Gemeinde"] == "Musterort" and aufrufe[1][1]["Hausnr"] == "1"
    assert [a[1]["Jahr"] for a in aufrufe[1:]] == [2026, 2027]  # im Dezember auch das Folgejahr
    assert d["demo"] is False
    # Restmüll-Container am 19.12. wird ignoriert, die Tonne am 22.12. zählt
    assert [(b["n"], b["date"].day) for b in d["bins"]] == [("Papier", 18), ("Restmüll", 22), ("Gelber Sack", 29)]


def test_muell_ctrace_falsche_adresse(monkeypatch):
    for k, v in {"MUELL_ORT": "X", "MUELL_STRASSE": "Y", "MUELL_HAUSNR": "1"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(ical.requests.Session, "get",
                        lambda self, url, **kw: CTraceAntwort(content=b"<html>Fehler</html>"))
    assert ical.fetch_waste()["demo"] is True


# ------------------------------------------------------------------ Bildformat
def test_bilder_passen_zum_access_point(tmp_path):
    """Exakte Auflösung, JPEG ohne Progressiv-Modus, nur Weiß/Schwarz/Rot (bis auf JPEG-Rauschen)."""
    import render
    render.main(str(tmp_path))
    erwartet = {"kueche": (800, 480), "haustuer": (384, 184), "waschkueche": (384, 184)}
    palette = [(255, 255, 255), (0, 0, 0), (255, 0, 0)]
    for name, groesse in erwartet.items():
        img = Image.open(tmp_path / f"{name}.jpg")
        assert img.format == "JPEG" and img.size == groesse
        assert not img.info.get("progressive") and not img.info.get("progression")
        farben = img.convert("RGB").getcolors(1 << 20)
        abweichend = sum(n for n, c in farben
                         if min(sum((a - b) ** 2 for a, b in zip(c, p)) for p in palette) > 40 ** 2)
        assert abweichend == 0, f"{name}: {abweichend} Pixel weit weg von der Palette"
