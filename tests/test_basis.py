"""Grundtests: laufen ohne Netz und ohne Tokens (python -m pytest)."""
import io
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from PIL import Image

from dashboard import kalender, tesla, tibber
from dashboard.zeichnen import hinweiskarte

WURZEL = Path(__file__).resolve().parent.parent
TZ = ZoneInfo("Europe/Berlin")
CFG = yaml.safe_load((WURZEL / "config.yaml").read_text(encoding="utf-8"))
JETZT = datetime(2026, 12, 6, 14, 47, tzinfo=TZ)

ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//test//DE
BEGIN:VEVENT
UID:1
DTSTART;TZID=Europe/Berlin:20261201T180000
DTEND;TZID=Europe/Berlin:20261201T190000
RRULE:FREQ=DAILY;COUNT=20
SUMMARY:Täglich
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART;VALUE=DATE:20261206
DTEND;VALUE=DATE:20261208
SUMMARY:Zwei Tage
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART:20261207T080000Z
DTEND:20261207T093000Z
SUMMARY:UTC-Termin
END:VEVENT
BEGIN:VEVENT
UID:4
DTSTART;TZID=Europe/Berlin:20261206T100000
DTEND;TZID=Europe/Berlin:20261206T110000
STATUS:CANCELLED
SUMMARY:Abgesagt
END:VEVENT
END:VCALENDAR
"""


def _pruefe_bild(lw, dcfg):
    bild = Image.open(io.BytesIO(lw.jpeg()))
    assert bild.format == "JPEG" and bild.mode == "RGB"
    assert bild.size == (dcfg["breite"], dcfg["hoehe"])
    assert not bild.info.get("progressive")  # baseline
    assert bild.layer[0][1:3] == (1, 1) and bild.layer[1][1:3] == (1, 1)  # 4:4:4
    # Nur drei echte Farben in der Vorlage
    farben = Image.open(io.BytesIO(lw.png())).convert("RGB").getcolors()
    assert {f for _, f in farben} <= {(255, 255, 255), (0, 0, 0), (255, 0, 0)}


def test_ics_und_kalender():
    termine = kalender._ics_termine(ICS, JETZT.date() - timedelta(days=1), JETZT.date() + timedelta(days=10), TZ)
    titel = [t["t"] for t in termine]
    assert "Abgesagt" not in titel and titel.count("Täglich") >= 5
    utc = next(t for t in termine if t["t"] == "UTC-Termin")
    assert utc["s"].startswith("2026-12-07T09:00")  # nach Berlin umgerechnet
    dcfg = CFG["displays"]["kalender"]
    m = kalender.modell({"termine": [termine, termine]}, CFG, dcfg, JETZT)
    assert [e["t"] for e in m["tage"][0]["ganz"]] == ["Zwei Tage"]
    assert m["tage"][0]["zeit"][0]["p"] == [0, 1]  # gleicher Termin bei beiden: zusammengefasst
    assert m["tage"][2]["ganz"] == []  # Enddatum ist exklusiv
    _pruefe_bild(kalender.zeichnen(m, JETZT, "Kalender 2: kein Abruf seit So. 13:07", dcfg), dcfg)


def test_alle_displays_und_drehung():
    for modul, name in ((kalender, "kalender"), (tesla, "tesla"), (tibber, "tibber")):
        for drehung in (0, 90, 180, 270):
            dcfg = {**CFG["displays"][name], "drehung": drehung}
            m = modul.modell(modul.demo(CFG, JETZT), CFG, dcfg, JETZT)
            _pruefe_bild(modul.zeichnen(m, JETZT, None, dcfg), dcfg)
        _pruefe_bild(hinweiskarte(dcfg, modul.TITEL, ["Keine Daten"]), dcfg)


def test_tesla_status():
    dcfg = CFG["displays"]["tesla"]
    roh = tesla.demo(CFG, JETZT)
    m = tesla.modell(roh, CFG, dcfg, JETZT)
    assert m["km"] == 324 and m["laedt"] and m["zeile2"] == "fertig ca. 16:15"
    assert tesla.modell({**roh, "ladestatus": "Disconnected"}, CFG, dcfg, JETZT)["zeile1"] == "Nicht angesteckt"
    assert tesla.modell({**roh, "ladestatus": "Complete"}, CFG, dcfg, JETZT)["zeile1"] == "Angesteckt"


def test_tibber_ladefenster():
    dcfg = CFG["displays"]["tibber"]
    roh = tibber.demo(CFG, JETZT)
    m = tibber.modell(roh, CFG, dcfg, JETZT)
    assert len(m["balken"]) == 48 and m["morgen_da"]
    f = m["fenster"]
    assert f["tag"] == "Mo. " and not f["vorlaeufig"]
    assert f["pos"][1] - f["pos"][0] == 4 and 20 <= f["pos"][0] and f["pos"][1] <= 32
    # Mitten in der Nacht bleibt das Fenster stehen, solange es läuft
    nachts = tibber.modell(roh, CFG, dcfg, JETZT.replace(hour=2, minute=5))
    assert nachts["fenster"]["tag"] == "" and nachts["fenster"]["von"] <= "02:05"
    # Vormittags ohne Preise für morgen: vorläufiges Fenster am Abend
    nur_heute = {**roh, "slots": [s for s in roh["slots"] if s["s"] < "2026-12-07"]}
    v = tibber.modell(nur_heute, CFG, dcfg, JETZT.replace(hour=10))
    assert not v["morgen_da"] and v["fenster"]["vorlaeufig"] and v["fenster"]["von"] == "20:00"
    # Stundenpreise funktionieren genauso
    stuendlich = {**roh, "slots": [s for s in roh["slots"] if s["s"][14:16] == "00"]}
    assert tibber.modell(stuendlich, CFG, dcfg, JETZT)["fenster"]["von"].endswith(":00")
    # Viertelstunden-Balken
    cfg15 = {**CFG, "tibber": {**CFG["tibber"], "balken": "viertelstunde"}}
    assert len(tibber.modell(roh, cfg15, dcfg, JETZT)["balken"]) == 192


def test_unveraendert_und_ausfall(tmp_path):
    """Zweiter Lauf ohne neue Daten erzeugt identische Bilder; Ausfall zeigt letzten Stand."""
    def lauf(ziel, alt=None, demo=True, jetzt="2026-12-06T14:47"):
        cmd = [sys.executable, str(WURZEL / "render.py"), "--config", str(WURZEL / "config.yaml"),
               "--out", str(ziel), "--vorschau", str(tmp_path / "v"), "--jetzt", jetzt]
        cmd += ["--demo"] if demo else []
        cmd += ["--alt", str(alt)] if alt else []
        env = {"PATH": "/usr/bin:/bin", "GITHUB_OUTPUT": str(tmp_path / "ausgabe")}
        if not demo:  # Dummy-Zugangsdaten und ein toter Proxy: jeder Abruf scheitert sofort
            tot = "http://127.0.0.1:9"
            env.update(TESSIE_TOKEN="x", TIBBER_TOKEN="x", KALENDER_1_ICS="https://example.invalid/a.ics",
                       KALENDER_2_ICS="https://example.invalid/b.ics", HTTPS_PROXY=tot, HTTP_PROXY=tot)
        (tmp_path / "ausgabe").write_text("")
        subprocess.run(cmd, check=True, cwd=WURZEL, env=env)
        return (tmp_path / "ausgabe").read_text().strip()

    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    assert lauf(a) == "geaendert=true"
    # Kalender bleibt gleich, der "Stand" wird nicht hochgezählt
    assert lauf(b, alt=a, jetzt="2026-12-06T14:55") == "geaendert=false"
    for name in ("kalender", "tesla", "tibber"):
        assert (a / f"{name}.jpg").read_bytes() == (b / f"{name}.jpg").read_bytes()
    # Zur nächsten vollen Stunde ändert sich der aktuelle Preis
    assert lauf(b, alt=a, jetzt="2026-12-06T15:02") == "geaendert=true"
    # Alle Quellen fallen aus: letzter Stand plus Hinweis, nichts wird leer
    lauf(c, alt=a, demo=False, jetzt="2026-12-06T15:10")
    zustand = json.loads((c / "state.json").read_text())
    assert zustand["quellen"]["tibber"]["roh"]["slots"]
    assert zustand["quellen"]["tibber"]["fehler_seit"].startswith("2026-12-06T15:10")


def test_abfahrten_und_schultage():
    from dashboard import abfahrten, schultage
    acfg = CFG["abfahrten"]
    frueh = datetime(2026, 12, 7, 6, 10, tzinfo=TZ)

    def fahrt(plan, echt=None, nummer="6", ziel="Friedberg, West P+R"):
        return {"departureTimePlanned": plan, "departureTimeEstimated": echt,
                "transportation": {"number": nummer, "destination": {"name": ziel}}}

    antwort = {"stopEvents": [
        fahrt("2026-12-07T04:55:00Z"),                          # 05:55 – vor dem Fenster
        fahrt("2026-12-07T05:13:00Z", "2026-12-07T05:17:00Z"),  # 06:13, +4 Minuten
        fahrt("2026-12-07T05:21:00Z", nummer="641"),            # anderer Bus
        fahrt("2026-12-07T06:58:00Z", "2026-12-07T06:59:00Z"),  # 07:58, +1 Minute
        fahrt("2026-12-07T07:06:00Z"),                          # 08:06 – nach dem Fenster
    ]}
    fahrten = abfahrten.auswerten(antwort, acfg, frueh)
    assert [f["plan"][11:16] for f in fahrten] == ["06:13", "07:58"]
    m = abfahrten.modell({"tag": "2026-12-07", "fahrten": fahrten}, CFG, CFG["displays"]["tesla"], frueh)
    assert m["stunden"][0] == {"h": 6, "min": [{"m": "17", "rot": True, "aus": False}]}
    assert m["stunden"][1]["min"] == [{"m": "58", "rot": False, "aus": False}]  # +1 gilt nicht als verspätet
    # Fahrplan von gestern wird nicht als heutiger ausgegeben
    assert abfahrten.modell({"tag": "2026-12-06", "fahrten": fahrten}, CFG, CFG["displays"]["tesla"], frueh)["stunden"] == []
    dcfg = CFG["displays"]["tesla"]
    _pruefe_bild(abfahrten.zeichnen(abfahrten.modell(abfahrten.demo(CFG, frueh), CFG, dcfg, frueh), frueh, None, dcfg), dcfg)

    # Zeitfenster: 20 Minuten Vorlauf, Ende um 8 Uhr
    assert not abfahrten.im_zeitfenster(acfg, frueh.replace(hour=5, minute=39))
    assert abfahrten.im_zeitfenster(acfg, frueh.replace(hour=5, minute=40))
    assert abfahrten.im_zeitfenster(acfg, frueh.replace(hour=7, minute=59))
    assert not abfahrten.im_zeitfenster(acfg, frueh.replace(hour=8, minute=0))

    # Schultage: Wochenende, Ferien, Feiertage und Zusatztage zählen nicht
    frei = [["2026-12-24", "2027-01-08"], ["2027-05-13", "2027-05-13"]]
    tag = lambda s: datetime.fromisoformat(s).date()
    assert schultage.ist_schultag(tag("2026-12-07"), frei, [])
    assert not schultage.ist_schultag(tag("2026-12-12"), frei, [])       # Samstag
    assert not schultage.ist_schultag(tag("2026-12-24"), frei, [])       # erster Ferientag
    assert not schultage.ist_schultag(tag("2027-01-08"), frei, [])       # letzter Ferientag
    assert schultage.ist_schultag(tag("2027-01-11"), frei, [])
    assert not schultage.ist_schultag(tag("2027-05-13"), frei, [])       # Feiertag
    assert not schultage.ist_schultag(tag("2027-11-17"), frei, ["2027-11-17"])


def test_umschalten_tesla_abfahrten(tmp_path):
    def lauf(jetzt):
        ziel = tmp_path / jetzt.replace(":", "")
        subprocess.run([sys.executable, str(WURZEL / "render.py"), "--demo", "--config", str(WURZEL / "config.yaml"),
                        "--out", str(ziel), "--vorschau", str(tmp_path / "v"), "--jetzt", jetzt],
                       check=True, cwd=WURZEL, capture_output=True)
        return json.loads((ziel / "state.json").read_text())["quellen"]

    assert "abfahrten" in lauf("2026-12-07T06:30")          # Montagmorgen
    assert "abfahrten" not in lauf("2026-12-07T08:05")      # danach wieder Tesla
    assert "abfahrten" not in lauf("2026-12-06T06:30")      # Sonntag
