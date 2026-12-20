"""Stundenpläne zweier Lehrkräfte nebeneinander (Küchen-Schild, zweite Ansicht).

STUNDENPLAN_ICS_URLS: eine iCal-Adresse pro Person und Zeile, mit Namen davor:
                      "Franz|https://…"  (Secret, die Adressen sind geheim)
STUNDENPLAN_WECHSEL:  ab dieser Uhrzeit zeigt die Ansicht den nächsten Schultag (Standard 13:00)

Welche Tage Schultage sind, kommt aus sources/schultag.py (Wochenende, Feiertage, Ferien, SCHULFREI).
Ohne Secret: Demodaten.
"""
from datetime import date, datetime, time, timedelta

import requests

from . import ical, schultag
from .util import MONATE, TZ, WOCHENTAGE, env, now

ZUSAMMEN_MIN = 10  # Stunden, die höchstens so viele Minuten auseinander beginnen, stehen in einer Zeile


def _minuten(text, std):
    try:
        h, m = (int(x) for x in (text or std).split(":"))
        return h * 60 + m
    except ValueError:
        print(f"STUNDENPLAN_WECHSEL „{text}“ nicht lesbar, nutze {std}")
        h, m = (int(x) for x in std.split(":"))
        return h * 60 + m


def zieltag(t: datetime) -> date:
    """Heute, wenn Schultag und vor dem Wechsel (13 Uhr); sonst der nächste Schultag."""
    if t.hour * 60 + t.minute < _minuten(env("STUNDENPLAN_WECHSEL"), "13:00") and schultag.ist_schultag(t.date()):
        return t.date()
    d = t.date() + timedelta(days=1)
    for _ in range(60):
        if schultag.ist_schultag(d):
            return d
        d += timedelta(days=1)
    return d


def tag_text(d: date, heute: date):
    """("Heute"/"Morgen"/Wochentag, "21. Dezember")"""
    if d == heute:
        rel = "Heute"
    elif d == heute + timedelta(days=1):
        rel = "Morgen"
    else:
        rel = WOCHENTAGE[d.weekday()]
    return rel, f"{WOCHENTAGE[d.weekday()]}, {d.day}. {MONATE[d.month - 1]}"


def _stunde(e):
    abgesagt = e.get("status", "") == "CANCELLED"
    return {"start": e["start"], "end": e["end"], "t": f"{e['start']:%H:%M}", "bis": f"{e['end']:%H:%M}",
            "w": e["title"], "raum": e["where"], "aus": abgesagt}


def _zeilen(personen):
    """Gemeinsames Zeitraster: eine Zeile je Stundenbeginn (Beginne bis 10 Minuten auseinander zusammengefasst).

    Zelle: eine Stunde (mit "weiter", wenn eine Doppelstunde noch läuft), {"frei": True} (Freistunde) oder None.
    """
    beginne = []
    for s in sorted({s["start"] for p in personen for s in p["stunden"]}):
        if not beginne or s - beginne[-1] > timedelta(minutes=ZUSAMMEN_MIN):
            beginne.append(s)
    zeilen = [{"t": f"{b:%H:%M}", "zellen": []} for b in beginne]
    for p in personen:
        for i, b in enumerate(beginne):
            ende = beginne[i + 1] if i + 1 < len(beginne) else None
            treffer = [s for s in p["stunden"] if b <= s["start"] and (ende is None or s["start"] < ende)]
            if treffer:
                zelle = treffer[0]
            elif laufend := [s for s in p["stunden"] if s["start"] < b < s["end"]]:
                zelle = {**laufend[0], "weiter": True}
            else:
                zelle = None
            zeilen[i]["zellen"].append(zelle)
    # Leere Zellen zwischen der ersten und letzten Stunde einer Person sind Freistunden
    for k in range(len(personen)):
        belegt = [i for i, z in enumerate(zeilen) if z["zellen"][k]]
        for i, z in enumerate(zeilen):
            if z["zellen"][k] is None and belegt and belegt[0] < i < belegt[-1]:
                z["zellen"][k] = {"frei": True}
    return zeilen


def _person(name, evs, tag):
    stunden = sorted((_stunde(e) for e in evs if not e["allday"] and e["start"].date() == tag),
                     key=lambda s: s["start"])
    ganztags = [e["title"] for e in evs if e["allday"] and e["start"] <= tag < (e["end"] or tag + timedelta(1))]
    echte = [s for s in stunden if not s["aus"]] or stunden
    von_bis = f"{echte[0]['t']}–{echte[-1]['bis']}" if echte else "frei"
    return {"name": name, "stunden": stunden, "ganztags": ganztags[:2], "von_bis": von_bis}


def _fertig(personen, tag, t):
    rel, datum = tag_text(tag, t.date())
    return {"rel": rel, "datum": datum, "kw": tag.isocalendar().week, "personen": personen, "zeilen": _zeilen(personen)}


def demo():
    t = now()
    tag = zieltag(t)

    def ev(name, beginn, dauer, titel, raum, status=""):
        h, m = (int(x) for x in beginn.split(":"))
        s = datetime.combine(tag, time(h, m), TZ)
        return {"start": s, "end": s + timedelta(minutes=dauer), "allday": False, "title": titel,
                "where": raum, "status": status}

    franz = [ev("F", "08:00", 45, "BwR 7b", "112"), ev("F", "08:45", 45, "BwR 7b", "112"),
             ev("F", "09:50", 45, "WR 9a", "205"), ev("F", "11:40", 45, "BwR 10c", "Lab"),
             ev("F", "12:25", 45, "BwR 10c", "Lab")]
    raphaela = [ev("R", "08:00", 45, "E 6d", "014"), ev("R", "09:50", 45, "E 8b", "121", "CANCELLED"),
                ev("R", "10:35", 45, "D 8b", "121"), ev("R", "11:40", 45, "D 5a", "003"),
                ev("R", "12:25", 45, "D 5a", "003"), ev("R", "13:55", 45, "Konferenz", "Aula")]
    d = _fertig([_person("Franz", franz, tag), _person("Raphaela", raphaela, tag)], tag, t)
    d["demo"] = True
    return d


def _fehler(e):
    # Die Adresse ist geheim: Fehlertexte von requests enthalten sie, darum nur Art und Statuscode
    if isinstance(e, requests.RequestException):
        code = getattr(e.response, "status_code", None)
        return f"HTTP {code}" if code else "keine Verbindung"
    return str(e)[:200]


def fetch():
    zeilen = [z.strip() for z in env("STUNDENPLAN_ICS_URLS").splitlines() if z.strip()]
    if not zeilen:
        return demo()
    t = now()
    tag = zieltag(t)
    day0 = datetime.combine(tag, time.min, TZ)
    personen, ok = [], 0
    for nr, line in enumerate(zeilen, 1):
        name, url = (line.split("|", 1) if "|" in line and not line.startswith("http") else (f"Plan {nr}", line))
        try:
            cal = ical._load(url.strip())
            # STATUS:CANCELLED (z. B. aus WebUntis) wird als ausgefallene Stunde gezeigt
            evs = ical._events(cal, day0, day0 + timedelta(days=1))
            personen.append(_person(name.strip(), evs, tag))
            ok += 1
        except Exception as e:  # noqa: BLE001
            print(f"Stundenplan Zeile {nr}: Abruf fehlgeschlagen: {type(e).__name__}: {_fehler(e)}")
            personen.append({"name": name.strip(), "stunden": [], "ganztags": [], "von_bis": "nicht lesbar"})
    if not ok:
        print("Stundenplan: kein Plan lesbar, nutze Demodaten")
        return demo()
    d = _fertig(personen[:2], tag, t)
    d["demo"] = False
    return d
