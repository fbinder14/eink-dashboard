"""Tesla-Display über die Tessie-API – ausschließlich gecachte Daten, kein Aufwecken."""
from __future__ import annotations

from datetime import datetime, timedelta

from . import NichtEingerichtet
from .zeichnen import ROT, SCHWARZ, WEISS, WOCHENTAGE_KURZ, Leinwand, zahl

TITEL = "Tesla"
SECRETS = ["TESSIE_TOKEN"]
_API = "https://api.tessie.com"
_MEILE = 1.609344


def holen(cfg: dict, env: dict, jetzt: datetime, alt: dict | None):
    """Liest den letzten bei Tessie gespeicherten Zustand.

    Es wird nur GET /vehicles verwendet. Dieser Aufruf liefert `last_state` aus
    dem Tessie-Cache und weckt das Auto nicht. Es gibt hier bewusst keinen
    Aufruf mit use_cache=false und keinen Wake-Befehl.
    """
    import requests

    token = env.get("TESSIE_TOKEN", "").strip()
    if not token:
        raise NichtEingerichtet("Secret TESSIE_TOKEN fehlt")
    name = (env.get("TESSIE_FAHRZEUG") or cfg["tesla"].get("fahrzeug") or "").strip().lower()
    vin = (env.get("TESSIE_VIN") or "").strip().upper()
    kopf = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    try:
        antwort = requests.get(f"{_API}/vehicles", params={"only_active": "false"},
                               headers=kopf, timeout=30)
        antwort.raise_for_status()
        fahrzeuge = antwort.json().get("results", [])
    except Exception as fehler:
        raise RuntimeError(f"Tessie nicht erreichbar ({type(fehler).__name__})") from None

    def passt(f: dict) -> bool:
        z = f.get("last_state") or {}
        namen = {str(z.get("display_name") or "").lower(),
                 str((z.get("vehicle_state") or {}).get("vehicle_name") or "").lower()}
        return (vin and str(f.get("vin", "")).upper() == vin) or (name and name in namen)

    treffer = [f for f in fahrzeuge if passt(f)]
    if not treffer and len(fahrzeuge) == 1 and not vin:
        treffer = fahrzeuge  # nur ein Auto im Konto: Name muss nicht exakt stimmen
    if not treffer:
        raise RuntimeError(f"Fahrzeug nicht gefunden ({len(fahrzeuge)} im Konto)")
    z = treffer[0].get("last_state") or {}
    c = z.get("charge_state") or {}
    if c.get("battery_level") is None:
        raise RuntimeError("Tessie liefert keinen Ladezustand")
    ts = c.get("timestamp") or (z.get("vehicle_state") or {}).get("timestamp")
    roh = {
        "name": z.get("display_name") or (z.get("vehicle_state") or {}).get("vehicle_name")
                or cfg["tesla"].get("fahrzeug", "Tesla"),
        "akku": c.get("battery_level"),
        "reichweite_mi": c.get("battery_range"),
        "reichweite_est_mi": c.get("est_battery_range"),
        "ladestatus": c.get("charging_state"),
        "limit": c.get("charge_limit_soc"),
        "leistung_kw": c.get("charger_power"),
        "min_bis_voll": c.get("minutes_to_full_charge"),
        "geplant": c.get("scheduled_charging_start_time"),
        "zeit": datetime.fromtimestamp(ts / 1000, jetzt.tzinfo).isoformat() if ts else None,
    }
    return roh, []


def datenzeit(roh: dict) -> datetime | None:
    return datetime.fromisoformat(roh["zeit"]) if roh.get("zeit") else None


def modell(roh: dict, cfg: dict, dcfg: dict, jetzt: datetime) -> dict:
    est = cfg["tesla"].get("reichweite", "rated") == "est"
    meilen = roh.get("reichweite_est_mi") if est and roh.get("reichweite_est_mi") else roh.get("reichweite_mi")
    status = (roh.get("ladestatus") or "").lower()
    zeit = datenzeit(roh)
    laedt = status in ("charging", "starting")
    zeile1, zeile2 = "Nicht angesteckt", ""
    if laedt:
        kw = roh.get("leistung_kw") or 0
        zeile1 = f"Lädt · {zahl(kw, 0)} kW" if kw else "Lädt"
        minuten = roh.get("min_bis_voll")
        if minuten and zeit:
            fertig = zeit + timedelta(minutes=minuten)
            fertig = fertig.replace(minute=fertig.minute // 15 * 15, second=0, microsecond=0)  # ruhigere Anzeige
            tag = "" if fertig.date() == zeit.date() else WOCHENTAGE_KURZ[fertig.weekday()] + " "
            zeile2 = f"fertig ca. {tag}{fertig:%H:%M}"
    elif status == "complete":
        zeile1, zeile2 = "Angesteckt", "Laden beendet"
    elif status in ("stopped", "nopower"):
        zeile1, zeile2 = "Angesteckt", "lädt nicht"
        geplant = roh.get("geplant")
        if isinstance(geplant, (int, float)) and geplant > 0:
            start = datetime.fromtimestamp(geplant, jetzt.tzinfo)
            zeile2 = f"Start geplant {start:%H:%M}"
    elif status and status != "disconnected":
        zeile1 = "Angesteckt"
    return {
        "name": roh.get("name") or "Tesla",
        "akku": int(roh["akku"]),
        "km": round(meilen * _MEILE) if meilen is not None else None,
        "limit": int(roh["limit"]) if roh.get("limit") else None,
        "laedt": laedt, "zeile1": zeile1, "zeile2": zeile2,
    }


def zeichnen(m: dict, stand: datetime | None, hinweis: str | None, dcfg: dict) -> Leinwand:
    lw = Leinwand(dcfg["breite"], dcfg["hoehe"], dcfg.get("drehung", 0))
    w, h = lw.w, lw.h
    u = min(w / 384, h / 184)
    rand = int(8 * u)

    # Kopfzeile
    stand_txt = f"Stand: {WOCHENTAGE_KURZ[stand.weekday()]} {stand:%H:%M}" if stand else ""
    sb = lw.text(w - rand, rand, stand_txt, int(11 * u), anker="ra")
    lw.text(rand, rand - int(2 * u), m["name"], int(14 * u), fett=True, max_breite=w - 3 * rand - sb)

    # Akkustand groß
    y = int(26 * u)
    farbe = ROT if m["akku"] < 20 else SCHWARZ
    b = lw.text(rand - int(3 * u), y, str(m["akku"]), int(76 * u), fett=True, farbe=farbe)
    lw.text(rand + b, y + int(38 * u), "%", int(30 * u), fett=True, farbe=farbe)

    # Rechte Spalte: Reichweite und Ladestatus
    x = max(int(w * 0.52), rand + b + int(40 * u))
    if m["km"] is not None:
        kb = lw.text(x, y + int(8 * u), str(m["km"]), int(34 * u), fett=True)
        lw.text(x + kb + int(5 * u), y + int(22 * u), "km", int(18 * u))
    lw.text(x, y + int(52 * u), m["zeile1"], int(15 * u), fett=True,
            farbe=ROT if m["laedt"] else SCHWARZ, max_breite=w - x - rand)
    # Bei einem Ausfall ersetzt der Hinweis die zweite Statuszeile (ohne Quellennamen: Platz)
    zweite = "⚠ " + hinweis.split(": ", 1)[-1] if hinweis else m["zeile2"]
    lw.text(x, y + int(72 * u), zweite, int(11 * u) if hinweis else int(12 * u),
            farbe=ROT if hinweis else SCHWARZ, max_breite=w - x - rand)

    # Akkubalken mit Ladelimit
    by1 = h - rand - int(14 * u)
    by0 = by1 - int(24 * u)
    bx0, bx1 = rand, w - rand - int(6 * u)
    st = max(2, int(2 * u))
    lw.rechteck(bx0, by0, bx1, by1, rand=SCHWARZ, staerke=st)
    lw.rechteck(bx1, by0 + int(7 * u), bx1 + int(5 * u), by1 - int(7 * u), fuellung=SCHWARZ)
    innen0, innen1 = bx0 + st + 2, bx1 - st - 2
    fuell = innen0 + (innen1 - innen0) * m["akku"] / 100
    if m["akku"] > 0:
        lw.rechteck(innen0, by0 + st + 2, fuell, by1 - st - 2, fuellung=ROT if m["akku"] < 20 else SCHWARZ)
    if m["limit"]:
        lx = innen0 + (innen1 - innen0) * m["limit"] / 100
        lw.rechteck(lx - 1, by0 - int(4 * u), lx + 1, by1 + int(3 * u), fuellung=ROT)
        txt = f"Limit {m['limit']} %"
        tb = lw.breite(txt, int(11 * u))
        lw.text(min(max(lx - tb / 2, bx0), bx1 - tb), by1 + int(4 * u), txt, int(11 * u), farbe=ROT)
    return lw


def demo(cfg: dict, jetzt: datetime) -> dict:
    return {"name": cfg["tesla"].get("fahrzeug", "Tesla"), "akku": 64, "reichweite_mi": 201.5,
            "reichweite_est_mi": 176.0, "ladestatus": "Charging", "limit": 80, "leistung_kw": 11,
            "min_bis_voll": 95, "geplant": None,
            "zeit": (jetzt - timedelta(minutes=4)).isoformat()}
