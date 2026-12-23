"""Abfahrten mit Echtzeit aus der Fahrplanauskunft Bayern (EFA, kostenlos, ohne Schlüssel).

Einstellungen (Variablen, alle optional):
  TRAM_HALTESTELLE  Name der Haltestelle für die Suche          (Standard "Stadtbergen")
  TRAM_HALT_ID      genaue Haltestellen-ID, falls die Suche danebenliegt (steht im Log)
  TRAM_LINIE        Liniennummer                                (Standard "6")
  TRAM_RICHTUNG     Text auf dem Schild                         (Standard "Hauptbahnhof")
  TRAM_ZIEL         nur Fahrten, deren Ziel diesen Text enthält (Standard: alle außer Ankünfte)
  TRAM_FUSSWEG      Minuten bis zur Haltestelle; frühere Bahnen werden ausgelassen (Standard 1)
  TRAM_EFA          Adresse der EFA-Schnittstelle (Standard Bayern: https://bahnland-bayern.de/efa/)
"""
import json
from datetime import datetime, timedelta

import requests

from .util import TZ, env, now

UA = {"User-Agent": "eink-dashboard (OpenEPaperLink)", "Accept": "application/json"}

ANZAHL = 5    # die nächste groß, vier unter „danach“
VERSUCHE = 5  # Abrufe, falls die Liste zu kurz ist


def _cfg():
    return {
        "halt": env("TRAM_HALTESTELLE") or "Stadtbergen",
        "halt_id": env("TRAM_HALT_ID"),
        "linie": env("TRAM_LINIE") or "6",
        "richtung": env("TRAM_RICHTUNG") or "Hauptbahnhof",
        "ziel": env("TRAM_ZIEL").lower(),
        "fussweg": int(env("TRAM_FUSSWEG") or 1),
        "efa": (env("TRAM_EFA") or "https://bahnland-bayern.de/efa/").rstrip("/") + "/",
    }


def _get(url, params):
    r = requests.get(url, params={**params, "outputFormat": "rapidJSON"}, headers=UA, timeout=20)
    r.raise_for_status()
    # Manche EFA-Server liefern JSON mit falschem Content-Type
    return json.loads(r.text)


def _halt_id(c):
    if c["halt_id"]:
        return c["halt_id"], c["halt"]
    d = _get(c["efa"] + "XML_STOPFINDER_REQUEST", {
        "type_sf": "any", "name_sf": c["halt"], "anyObjFilter_sf": 2, "anyMaxSizeHitList": 15})
    stops = [x for x in d.get("locations", []) if x.get("type") == "stop"]
    if not stops:
        raise ValueError(f"Haltestelle „{c['halt']}“ nicht gefunden")
    # Bevorzugt Haltestellen mit Straßenbahn (Verkehrsmittelklasse 4), dann beste Trefferqualität
    stops.sort(key=lambda x: (4 in (x.get("productClasses") or []), x.get("isBest", False),
                              x.get("matchQuality", 0)), reverse=True)
    best = stops[0]
    print(f"Tram: Haltestelle „{best.get('name')}“ (ID {best.get('id')}). "
          "Falls falsch: Variable TRAM_HALT_ID setzen. Weitere Treffer:",
          ", ".join(f"{x.get('name')} ({x.get('id')})" for x in stops[1:5]) or "keine")
    return best["id"], best.get("disassembledName") or best.get("name") or c["halt"]


def _zeit(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(TZ) if s else None


def _hm(t):
    return f"{t.hour}:{t.minute:02d}"


def parse(d, c, t):
    """EFA-Antwort (stopEvents) -> Liste der passenden Abfahrten ab t + Fußweg."""
    out = []
    ab = t + timedelta(minutes=c["fussweg"])
    for ev in d.get("stopEvents", []):
        tr = ev.get("transportation") or {}
        nummer = str(tr.get("disassembledName") or tr.get("number") or "").strip()
        if nummer.split()[-1:] != [c["linie"]]:
            continue
        ziel = ((tr.get("destination") or {}).get("name") or "")
        if c["ziel"] and c["ziel"] not in ziel.lower():
            continue
        if not c["ziel"] and c["halt"].lower() in ziel.lower():
            continue  # Ankünfte an der Endhaltestelle
        plan = _zeit(ev.get("departureTimePlanned"))
        if plan is None:
            continue
        echt = _zeit(ev.get("departureTimeEstimated"))
        status = ev.get("realtimeStatus") or []
        faellt_aus = bool(ev.get("isCancelled")) or "TRIP_CANCELLED" in status
        zeit = echt or plan
        if zeit < ab and not faellt_aus:
            continue
        if faellt_aus and plan < ab:
            continue
        verspaetung = round((echt - plan).total_seconds() / 60) if echt else 0
        out.append({"zeit": _hm(zeit), "plan": _hm(plan), "plus": verspaetung, "aus": faellt_aus,
                    "echtzeit": echt is not None, "ziel": ziel, "_t": zeit})
    out.sort(key=lambda x: x["_t"])
    for x in out:
        del x["_t"]
    return out


def demo():
    t = now()
    basis = t.replace(second=0, microsecond=0)
    m = [4, 14, 24, 34, 44]
    return {"linie": _cfg()["linie"], "richtung": _cfg()["richtung"], "fehler": "", "demo": True,
            "abfahrten": [
                {"zeit": _hm(basis + timedelta(minutes=m[0] + 2)), "plan": _hm(basis + timedelta(minutes=m[0])),
                 "plus": 2, "aus": False, "echtzeit": True, "ziel": "Friedberg West"},
                {"zeit": _hm(basis + timedelta(minutes=m[1])), "plan": _hm(basis + timedelta(minutes=m[1])),
                 "plus": 0, "aus": True, "echtzeit": True, "ziel": "Friedberg West"},
                {"zeit": _hm(basis + timedelta(minutes=m[2])), "plan": _hm(basis + timedelta(minutes=m[2])),
                 "plus": 0, "aus": False, "echtzeit": False, "ziel": "Friedberg West"},
                {"zeit": _hm(basis + timedelta(minutes=m[3] + 3)), "plan": _hm(basis + timedelta(minutes=m[3])),
                 "plus": 3, "aus": False, "echtzeit": True, "ziel": "Friedberg West"},
                {"zeit": _hm(basis + timedelta(minutes=m[4])), "plan": _hm(basis + timedelta(minutes=m[4])),
                 "plus": 0, "aus": False, "echtzeit": False, "ziel": "Friedberg West"},
            ]}


def fetch():
    if env("TRAM_DEMO"):
        return demo()
    c, t = _cfg(), now()
    res = {"linie": c["linie"], "richtung": c["richtung"], "abfahrten": [], "fehler": "", "demo": False}
    try:
        hid, _name = _halt_id(c)
        params = {
            "type_dm": "stop", "name_dm": hid, "mode": "direct", "useRealtime": 1,
            "depType": "stopEvents", "limit": 30, "useAllStops": 1,
            "itdDate": t.strftime("%Y%m%d"), "itdTime": t.strftime("%H%M"),
        }
        # Die Auskunft liefert gelegentlich nur eine stark gekürzte Liste. Dann erneut fragen
        # und die längste Antwort nehmen.
        for _ in range(VERSUCHE):
            try:
                neu = parse(_get(c["efa"] + "XML_DM_REQUEST", params), c, t)[:ANZAHL]
            except Exception:  # noqa: BLE001
                if not res["abfahrten"]:
                    raise
                break
            if len(neu) > len(res["abfahrten"]):
                res["abfahrten"] = neu
            if len(res["abfahrten"]) >= ANZAHL:
                break
        print("Tram: Abfahrten", ", ".join(x["zeit"] + (" (fällt aus)" if x["aus"] else "")
                                             for x in res["abfahrten"]) or "keine")
        if not res["abfahrten"]:
            res["fehler"] = "Keine Abfahrten gefunden"
    except Exception as e:  # noqa: BLE001
        print("Tram: Abruf fehlgeschlagen:", e)
        res["fehler"] = "Abfahrten gerade nicht abrufbar"
    return res
