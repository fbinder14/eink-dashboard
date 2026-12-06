"""Abfahrten einer Linie an einer Haltestelle (EFA-Fahrplanserver, mit Echtzeit)."""
from __future__ import annotations

from datetime import datetime, time, timedelta

from .zeichnen import ROT, SCHWARZ, WEISS, WOCHENTAGE_KURZ, Leinwand

TITEL = "Abfahrten"
SECRETS: list[str] = []


def _uhr(text: str) -> time:
    stunde, minute = str(text).split(":")
    return time(int(stunde), int(minute))


def _fenster(acfg: dict, jetzt: datetime) -> tuple[datetime, datetime]:
    tag = jetzt.date()
    return (datetime.combine(tag, _uhr(acfg.get("von", "06:00")), jetzt.tzinfo),
            datetime.combine(tag, _uhr(acfg.get("bis", "08:00")), jetzt.tzinfo))


def im_zeitfenster(acfg: dict, jetzt: datetime) -> bool:
    von, bis = _fenster(acfg, jetzt)
    return von - timedelta(minutes=int(acfg.get("vorlauf_minuten", 20))) <= jetzt < bis


def auswerten(antwort: dict, acfg: dict, jetzt: datetime) -> list[dict]:
    """Filtert die EFA-Antwort (rapidJSON) auf Linie, Richtung und Zeitfenster."""
    von, bis = _fenster(acfg, jetzt)
    linie, richtung = str(acfg["linie"]).strip(), str(acfg.get("richtung") or "").lower()
    fahrten = []
    for e in antwort.get("stopEvents") or []:
        t = e.get("transportation") or {}
        nummer = str(t.get("number") or t.get("disassembledName") or "").split()
        ziel = (t.get("destination") or {}).get("name") or ""
        if not nummer or nummer[-1] != linie or richtung not in ziel.lower() or not e.get("departureTimePlanned"):
            continue
        plan = datetime.fromisoformat(e["departureTimePlanned"].replace("Z", "+00:00")).astimezone(jetzt.tzinfo)
        if not (von <= plan < bis):
            continue
        echt = e.get("departureTimeEstimated")
        if echt:
            echt = datetime.fromisoformat(echt.replace("Z", "+00:00")).astimezone(jetzt.tzinfo).isoformat()
        fahrten.append({"plan": plan.isoformat(), "echt": echt or None, "ziel": ziel,
                        "ausfall": bool(e.get("isCancelled"))})
    return sorted(fahrten, key=lambda f: f["plan"])


def holen(cfg: dict, env: dict, jetzt: datetime, alt: dict | None):
    import requests

    acfg = cfg["abfahrten"]
    von, _ = _fenster(acfg, jetzt)
    parameter = {"outputFormat": "rapidJSON", "type_dm": "any", "name_dm": acfg["haltestelle_id"],
                 "mode": "direct", "useRealtime": 1, "depType": "stopEvents", "limit": 80,
                 "itdDate": f"{von:%Y%m%d}", "itdTime": f"{von:%H%M}"}
    for server in acfg.get("server") or []:
        try:
            antwort = requests.get(server.rstrip("/") + "/XML_DM_REQUEST", params=parameter, timeout=20,
                                   headers={"User-Agent": "eink-dashboard/1.0", "accept": "application/json"})
            antwort.raise_for_status()
            fahrten = auswerten(antwort.json(), acfg, jetzt)
            if fahrten:
                return {"tag": jetzt.date().isoformat(), "fahrten": fahrten}, []
            print("  Fahrplanserver liefert keine passenden Abfahrten")
        except Exception as fehler:
            print(f"  Fahrplanserver nicht erreichbar ({type(fehler).__name__})")
    raise RuntimeError("Kein Fahrplanserver liefert Abfahrten")


def modell(roh: dict, cfg: dict, dcfg: dict, jetzt: datetime) -> dict:
    acfg = cfg["abfahrten"]
    schwelle = int(acfg.get("verspaetung_ab", 2))
    eintraege = []
    for f in roh["fahrten"] if roh.get("tag") == jetzt.date().isoformat() else []:
        plan = datetime.fromisoformat(f["plan"])
        echt = datetime.fromisoformat(f["echt"]) if f.get("echt") else plan
        spaet = (echt - plan).total_seconds() >= schwelle * 60
        zeit = echt if spaet else plan
        eintraege.append((zeit, {"m": f"{zeit:%M}", "rot": spaet or f["ausfall"], "aus": f["ausfall"]}))
    stunden: dict[int, list[dict]] = {}
    for zeit, eintrag in sorted(eintraege, key=lambda x: x[0]):
        stunden.setdefault(zeit.hour, []).append(eintrag)
    return {
        "titel": f"Tram {acfg['linie']}", "haltestelle": acfg.get("haltestelle", ""),
        "ziel": acfg.get("ziel_text", ""), "tag": WOCHENTAGE_KURZ[jetzt.weekday()],
        "stunden": [{"h": h, "min": m} for h, m in sorted(stunden.items())],
    }


def zeichnen(m: dict, stand: datetime | None, hinweis: str | None, dcfg: dict) -> Leinwand:
    lw = Leinwand(dcfg["breite"], dcfg["hoehe"], dcfg.get("drehung", 0))
    w, h = lw.w, lw.h
    u = min(w / 384, h / 184)
    rand = int(8 * u)

    # Kopfzeile als schwarzer Balken
    kopf = int(26 * u)
    lw.rechteck(0, 0, w, kopf, fuellung=SCHWARZ)
    b = lw.text(rand, kopf / 2, m["titel"], int(16 * u), fett=True, farbe=WEISS, anker="lm")
    stand_txt = f"Stand: {stand:%H:%M}" if stand else ""
    sb = lw.text(w - rand, kopf / 2, stand_txt, int(11 * u), farbe=WEISS, anker="rm")
    strecke = m["haltestelle"] + (f" → {m['ziel']}" if m["ziel"] else "")
    lw.text(rand + b + int(10 * u), kopf / 2, strecke, int(12 * u), farbe=WEISS, anker="lm",
            max_breite=int(w - 3 * rand - b - sb - 10 * u))

    fuss = int(16 * u)
    oben, unten = kopf + int(6 * u), h - fuss - int(2 * u)
    if not m["stunden"]:
        lw.text(w / 2, (oben + unten) / 2, "Kein Fahrplan verfügbar", int(16 * u), fett=True, anker="mm")
    else:
        x0 = rand + int(40 * u)
        luft = int(6 * u) * (len(m["stunden"]) - 1)
        for spalten in range(7, 13):  # möglichst wenige Spalten = möglichst große Ziffern
            zeilen = sum(-(-len(s["min"]) // spalten) for s in m["stunden"])
            if zeilen * 24 * u + luft <= unten - oben:
                break
        zelle = (w - rand - x0) / spalten
        zh = min(int(40 * u), (unten - oben - luft) / zeilen)
        gr = int(min(zelle * 0.6, zh * 0.78, 28 * u))
        y = oben
        for nr, s in enumerate(m["stunden"]):
            if nr:
                lw.linie(rand, y - int(3 * u), w - rand, y - int(3 * u))
            hb = lw.text(rand, y + zh / 2, f"{s['h']}", int(min(30 * u, zh * 0.9)), fett=True, anker="lm")
            lw.text(rand + hb + int(2 * u), y + zh / 2 + int(3 * u), "h", int(11 * u), anker="lm")
            for i, e in enumerate(s["min"]):
                zx = x0 + (i % spalten) * zelle + zelle / 2
                zy = y + (i // spalten) * zh + zh / 2
                farbe = ROT if e["rot"] else SCHWARZ
                tb = lw.text(zx, zy, e["m"], gr, fett=True, farbe=farbe, anker="mm")
                if e["aus"]:  # Ausfall: durchgestrichen
                    lw.rechteck(zx - tb / 2 - 2, zy - 1, zx + tb / 2 + 2, zy + 1, fuellung=ROT)
            y += -(-len(s["min"]) // spalten) * zh + int(6 * u)

    fy = h - int(4 * u)
    if hinweis:
        lw.text(rand, fy, "⚠ " + hinweis, int(10 * u), fett=True, farbe=ROT, anker="ls", max_breite=w - 2 * rand)
    else:
        lw.text(rand, fy, f"{m['tag']} · Abfahrtsminuten laut Fahrplan · rot = verspätet/Ausfall (Echtzeit)",
                int(10 * u), anker="ls", max_breite=w - 2 * rand)
    return lw


def demo(cfg: dict, jetzt: datetime) -> dict:
    tag = jetzt.date()
    zeiten = ["06:13", "06:21", "06:28", "06:36", "06:44", "06:50", "06:55", "07:03", "07:09", "07:15",
              "07:20", "07:25", "07:30", "07:35", "07:39", "07:45", "07:51", "07:54", "07:58"]
    fahrten = []
    for z in zeiten:
        plan = datetime.combine(tag, _uhr(z), jetzt.tzinfo)
        fahrten.append({"plan": plan.isoformat(), "echt": None, "ziel": "Friedberg, West P+R", "ausfall": False})
    fahrten[3]["echt"] = (datetime.fromisoformat(fahrten[3]["plan"]) + timedelta(minutes=4)).isoformat()
    fahrten[9]["ausfall"] = True
    return {"tag": tag.isoformat(), "fahrten": fahrten}
