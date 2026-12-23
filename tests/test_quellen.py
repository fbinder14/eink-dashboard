"""Tests mit nachgebauten Antworten von Tibber, Open-Meteo und iCal (ohne Netzzugriff).

Aufruf:  python -m pytest -q
"""
import json
from datetime import datetime, timedelta

import icalendar
import pytest
from PIL import Image

from sources import arbeitsweg, ical, schultag, tibber, tram, weather
from sources.util import TZ

JETZT = "2026-12-17T15:10"


@pytest.fixture(autouse=True)
def feste_zeit(monkeypatch):
    monkeypatch.setenv("JETZT", JETZT)
    for name in ("TIBBER_TOKEN", "GCAL_ICS_URLS", "WASTE_ICS_URL", "BREITE", "LAENGE",
                 "MUELL_ORT", "MUELL_GEMEINDE", "MUELL_ORTSTEIL", "MUELL_STRASSE", "MUELL_HAUSNR", "MUELL_DIENST",
                 "MUELL_IGNORIEREN", "SCHULFREI", "HAUSTUER_MODUS", "SCHULWEG_VON", "SCHULWEG_BIS",
                 "ABEND_AB", "TRAM_DEMO", "TRAM_HALT_ID", "TRAM_ZIEL", "TRAM_FUSSWEG", "TRAM_LINIE"):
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
    assert d["min"] == "22,0" and d["max"] == "30,0" and d["max_h"] == 17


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
    # Schulweg jetzt (15 Uhr: Heimweg vorbei, aber Regenwetter-Code) und morgen früh um 7
    assert d["jetzt"]["text"] == "Mütze + Handschuhe + Schirm!" and d["jetzt"]["rot"] is True
    assert d["morgen"]["temp"] == "0°" and d["morgen"]["hilo"] == "4° / 0°"
    assert d["morgen"]["wann"] == "Morgen früh"


def test_kleidung():
    assert weather.kleidung(8, 10, 1) == {"text": "Alles gut", "rot": False, "symbol": ""}
    assert weather.kleidung(4, 10, 3)["text"] == "Mütze!"
    assert weather.kleidung(10, 60, 3)["text"] == "Schirm!"
    assert weather.kleidung(-2, 80, 73)["text"] == "Mütze + Handschuhe + Stiefel!"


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


# ------------------------------------------------------------------ Schultage
def test_schultage_bayern(monkeypatch):
    from datetime import date

    def offline(j):
        raise OSError("kein Netz")
    monkeypatch.setattr(schultag, "_ferien_online", offline)
    assert schultag.ist_schultag(date(2026, 12, 21))        # Montag vor Weihnachten
    assert not schultag.ist_schultag(date(2026, 12, 24))    # Weihnachtsferien
    assert not schultag.ist_schultag(date(2027, 1, 8))
    assert schultag.ist_schultag(date(2027, 1, 11))
    assert not schultag.ist_schultag(date(2026, 12, 19))    # Samstag
    assert not schultag.ist_schultag(date(2026, 11, 18))    # Buß- und Bettag
    assert not schultag.ist_schultag(date(2027, 5, 6))      # Christi Himmelfahrt
    assert not schultag.ist_schultag(date(2027, 3, 26))     # Karfreitag (Osterferien)
    assert schultag._ostersonntag(2027) == date(2027, 3, 28)
    monkeypatch.setenv("SCHULFREI", "2027-01-11")
    assert not schultag.ist_schultag(date(2027, 1, 11))


def test_schultage_online(monkeypatch):
    from datetime import date
    schultag._ferien_online.cache_clear()
    data = [{"startDate": "2026-12-21", "endDate": "2027-01-08"}]
    monkeypatch.setattr(schultag.requests, "get", lambda *a, **k: Antwort(data))
    assert not schultag.ist_schultag(date(2026, 12, 21))
    schultag._ferien_online.cache_clear()


def test_haustuer_modus(monkeypatch):
    import render
    monkeypatch.setattr(schultag, "_ferien_online", lambda j: schultag.FERIEN_TABELLE)
    def modus(s):
        return render.haustuer_modus(datetime.fromisoformat(s).replace(tzinfo=TZ))
    assert modus("2026-12-21T06:43") == "abend"     # Müll bis zum Schulweg-Fenster
    assert modus("2026-12-26T06:30") == "abend"
    assert modus("2026-12-26T06:45") == "tag"
    assert modus("2026-12-21T06:44") == "schulweg"
    assert modus("2026-12-21T07:13") == "schulweg"
    assert modus("2026-12-21T07:14") == "tag"      # TomTom nicht eingerichtet
    for k, v in {"TOMTOM_KEY": "k", "ARBEIT_START": "48.1, 10.1", "ARBEIT_ZIEL": "48.2, 10.2"}.items():
        monkeypatch.setenv(k, v)
    assert modus("2026-12-21T07:13") == "schulweg"
    assert modus("2026-12-21T07:14") == "arbeit"
    assert modus("2026-12-21T10:28") == "arbeit"
    assert modus("2026-12-21T10:30") == "tag"
    assert modus("2026-12-28T08:00") == "tag"      # Ferien
    assert modus("2026-12-26T07:05") == "tag"      # Samstag/Feiertag
    assert modus("2026-12-28T07:05") == "tag"      # Ferien
    assert modus("2026-12-21T18:00") == "abend"
    monkeypatch.setenv("SCHULWEG_BIS", "7:30")
    assert modus("2026-12-21T07:25") == "schulweg"


# ------------------------------------------------------------------ Straßenbahn
def _ev(plan, echt=None, linie="6", ziel="Friedberg West P+R", **extra):
    e = {"departureTimePlanned": plan, "transportation": {"number": f"Tram {linie}", "disassembledName": linie,
         "destination": {"name": ziel}}, **extra}
    if echt:
        e["departureTimeEstimated"] = echt
    return e


def test_tram_abfahrten(monkeypatch):
    monkeypatch.setenv("JETZT", "2026-12-21T07:01")
    halt = {"locations": [
        {"type": "locality", "name": "Stadtbergen", "id": "x"},
        {"type": "stop", "name": "Stadtbergen, Bahnhof", "id": "de:1", "matchQuality": 900, "productClasses": [5]},
        {"type": "stop", "name": "Stadtbergen, Stadtbergen", "id": "de:2", "matchQuality": 800,
         "productClasses": [4, 5], "disassembledName": "Stadtbergen"}]}
    dm = {"stopEvents": [
        _ev("2026-12-21T06:01:00Z", "2026-12-21T06:01:00Z"),                       # schon weg
        _ev("2026-12-21T06:05:00Z", "2026-12-21T06:07:00Z", realtimeStatus=["MONITORED"]),
        _ev("2026-12-21T06:04:00Z", linie="32"),                                  # falsche Linie
        _ev("2026-12-21T06:03:00Z", ziel="Stadtbergen"),                          # Ankunft
        _ev("2026-12-21T06:15:00Z", "2026-12-21T06:15:00Z", isCancelled=True),
        _ev("2026-12-21T06:25:00Z"),
        _ev("2026-12-21T06:35:00Z"),
        _ev("2026-12-21T06:45:00Z"),
        _ev("2026-12-21T06:55:00Z"),                                              # sechste: zu viel
    ]}
    aufrufe = []

    def get(url, params=None, **k):
        aufrufe.append((url, params))
        return type("R", (), {"raise_for_status": lambda self: None,
                              "text": json.dumps(halt if "STOPFINDER" in url else dm)})()
    monkeypatch.setattr(tram.requests, "get", get)
    d = tram.fetch()
    assert aufrufe[1][1]["name_dm"] == "de:2"           # Haltestelle mit Straßenbahn gewählt
    a = d["abfahrten"]
    assert [x["zeit"] for x in a] == ["7:07", "7:15", "7:25", "7:35", "7:45"]
    assert a[0]["plus"] == 2 and a[0]["plan"] == "7:05"
    assert a[1]["aus"] is True and a[2]["echtzeit"] is False
    assert d["fehler"] == "" and d["linie"] == "6"


def test_tram_fehler(monkeypatch):
    def kaputt(*a, **k):
        raise OSError("kein Netz")
    monkeypatch.setattr(tram.requests, "get", kaputt)
    d = tram.fetch()
    assert d["abfahrten"] == [] and d["fehler"]


def _route(sekunden, status=200):
    return type("R", (), {"status_code": status, "json": lambda self: {
        "routes": [{"summary": {"travelTimeInSeconds": sekunden, "trafficDelayInSeconds": 60}}]}})()


def test_arbeitsweg(monkeypatch, capsys):
    for k, v in {"TOMTOM_KEY": "geheim", "ARBEIT_START": "48.11, 10.12", "ARBEIT_ZIEL": "(48.21,10.22)"}.items():
        monkeypatch.setenv(k, v)
    aufrufe = []

    def get(url, params=None, **k):
        aufrufe.append((url, params))
        return _route(26 * 60 + 10)
    monkeypatch.setattr(arbeitsweg.requests, "get", get)
    d = arbeitsweg.fetch()
    assert aufrufe[0][0].endswith("/calculateRoute/48.11,10.12:48.21,10.22/json")
    assert aufrufe[0][1]["traffic"] == "true"
    assert (d["minuten"], d["plus"], d["rot"]) == (26, 9, True)
    assert not arbeitsweg.bewerten(21)["rot"] and arbeitsweg.bewerten(22)["rot"]
    monkeypatch.setenv("ARBEIT_NORMAL", "25")
    assert arbeitsweg.bewerten(26)["plus"] == 1

    # Fehler: Hinweis statt erfundener Zahl, und nichts Geheimes im öffentlichen Log
    def kaputt(url, params=None, **k):
        raise arbeitsweg.requests.ConnectionError(f"{url}?key={params['key']}")
    for antwort in (kaputt, lambda *a, **k: _route(0, 403), lambda *a, **k: _route(None)):
        monkeypatch.setattr(arbeitsweg.requests, "get", antwort)
        assert arbeitsweg.fetch()["fehler"]
    monkeypatch.setenv("ARBEIT_ZIEL", "Musterstraße 12")
    assert arbeitsweg.fetch()["fehler"]
    log = capsys.readouterr().out
    assert "403" in log and "ARBEIT_ZIEL" in log
    assert not any(x in log for x in ("geheim", "48.11", "48.21", "Musterstraße"))


def test_haustuer_alle_modi(tmp_path, monkeypatch):
    import render
    monkeypatch.setenv("TRAM_DEMO", "1")
    monkeypatch.setenv("ARBEIT_DEMO", "26")
    for m in ("schulweg", "arbeit", "tag", "abend"):
        monkeypatch.setenv("HAUSTUER_MODUS", m)
        render.main(str(tmp_path / m))
        assert Image.open(tmp_path / m / "haustuer.jpg").size == (384, 184)


def test_tibber_morgen_ab_13_uhr():
    heute = [30.0] * 24
    morgen = [25.0] * 24
    morgen[3], morgen[13], morgen[14] = 20.0, 19.0, 21.0
    assert tibber.analyse(heute + morgen, 12)["morgen"] is None
    m = tibber.analyse(heute + morgen, 13)["morgen"]
    assert m == {"fenster": "13–15 Uhr", "schnitt": "20,0", "tief": "19,0", "tief_h": 13}
    assert tibber.analyse(heute, 15)["morgen"] is None  # Preise für morgen noch nicht da
