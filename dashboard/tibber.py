"""Tibber-Display: Preiskurve heute/morgen, aktueller Preis, günstigstes Ladefenster."""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from . import NichtEingerichtet
from .zeichnen import ROT, SCHWARZ, WOCHENTAGE_KURZ, Leinwand, zahl

TITEL = "Tibber"
SECRETS = ["TIBBER_TOKEN"]
_API = "https://api.tibber.com/v1-beta/gql"
_ABFRAGE = """{ viewer { homes { id appNickname address { address1 postalCode city }
  currentSubscription { priceInfo%s { today { total startsAt } tomorrow { total startsAt } } }
  %s } } }"""
_VERBRAUCH = "consumption(resolution: DAILY, last: 2) { nodes { from consumption } }"


# --------------------------------------------------------------------------
# Daten holen
# --------------------------------------------------------------------------
def _abfragen(token: str, text: str) -> dict:
    import requests

    antwort = requests.post(_API, json={"query": text}, timeout=30, headers={
        "Authorization": f"Bearer {token}", "User-Agent": "eink-dashboard/1.0"})
    antwort.raise_for_status()
    inhalt = antwort.json()
    if not (inhalt.get("data") or {}).get("viewer"):
        raise RuntimeError("Tibber-Antwort ohne Daten")
    return inhalt["data"]["viewer"]


def holen(cfg: dict, env: dict, jetzt: datetime, alt: dict | None):
    token = env.get("TIBBER_TOKEN", "").strip()
    if not token:
        raise NichtEingerichtet("Secret TIBBER_TOKEN fehlt")
    tcfg = cfg["tibber"]
    verbrauch = _VERBRAUCH if tcfg.get("verbrauch_gestern", True) else ""
    viewer = None
    # Erst Viertelstundenpreise anfragen; ältere/abweichende Schemata: Stundenpreise.
    for aufloesung, extra in (("(resolution: QUARTER_HOURLY)", verbrauch), ("", verbrauch), ("", "")):
        try:
            viewer = _abfragen(token, _ABFRAGE % (aufloesung, extra))
            break
        except Exception as fehler:
            print(f"  Tibber: Abfrage fehlgeschlagen ({type(fehler).__name__})")
    if viewer is None:
        raise RuntimeError("Tibber nicht erreichbar")

    haeuser = [h for h in viewer.get("homes") or [] if h]
    wahl = (env.get("TIBBER_HAUS") or tcfg.get("haus") or "").strip().lower()

    def passt(h: dict) -> bool:
        a = h.get("address") or {}
        felder = [h.get("id"), h.get("appNickname"), a.get("address1"), a.get("postalCode"), a.get("city")]
        return any(wahl in str(f).lower() for f in felder if f)

    treffer = [h for h in haeuser if passt(h)] if wahl else haeuser
    if len(treffer) != 1:  # keine Adressen ins (öffentliche) Log schreiben
        raise RuntimeError(f"Hausauswahl nicht eindeutig: {len(treffer)} Treffer bei {len(haeuser)} Häusern")
    haus = treffer[0]
    info = ((haus.get("currentSubscription") or {}).get("priceInfo")) or {}
    neu = {p["startsAt"]: p["total"] for p in (info.get("today") or []) + (info.get("tomorrow") or [])
           if p and p.get("total") is not None}
    if not neu:
        raise RuntimeError("Tibber liefert keine Preise")
    # Gestrige Preise behalten (für Ladefenster, die vor Mitternacht beginnen)
    tz = jetzt.tzinfo
    grenze = datetime(jetzt.year, jetzt.month, jetzt.day, tzinfo=tz) - timedelta(days=1)
    slots = {datetime.fromisoformat(s["s"]): s["p"] for s in (alt or {}).get("slots", [])}
    slots.update({datetime.fromisoformat(k).astimezone(tz): v for k, v in neu.items()})
    liste = [{"s": k.astimezone(tz).isoformat(), "p": v} for k, v in sorted(slots.items()) if k >= grenze]

    gestern = None
    for knoten in ((haus.get("consumption") or {}).get("nodes")) or []:
        if knoten and knoten.get("consumption") is not None:
            tag = datetime.fromisoformat(knoten["from"]).astimezone(tz).date().isoformat()
            gestern = {"tag": tag, "kwh": knoten["consumption"]}
    return {"slots": liste, "verbrauch": gestern}, []


# --------------------------------------------------------------------------
# Modell
# --------------------------------------------------------------------------
def _fenster(slots, dauer_min, von, bis, anzahl):
    """Günstigstes zusammenhängendes Fenster aus `anzahl` Slots innerhalb [von, bis]."""
    bestes = None
    for i in range(len(slots) - anzahl + 1):
        teil = slots[i:i + anzahl]
        start, ende = teil[0][0], teil[-1][0] + timedelta(minutes=dauer_min)
        if start < von or ende > bis:
            continue
        if ende - start != timedelta(minutes=dauer_min * anzahl):
            continue  # Lücke in den Daten
        mittel = sum(p for _, p in teil) / anzahl
        if bestes is None or mittel < bestes[2] - 1e-9:
            bestes = (start, ende, mittel)
    return bestes


def modell(roh: dict, cfg: dict, dcfg: dict, jetzt: datetime) -> dict:
    tcfg = cfg["tibber"]
    tz = jetzt.tzinfo
    slots = sorted((datetime.fromisoformat(s["s"]).astimezone(tz), s["p"] * 100) for s in roh["slots"])
    abstaende = [(b[0] - a[0]).total_seconds() / 60 for a, b in zip(slots, slots[1:])]
    dauer = int(min([a for a in abstaende if a > 0] or [60]))
    dauer = dauer if dauer in (15, 30, 60) else 60
    heute0 = datetime(jetzt.year, jetzt.month, jetzt.day, tzinfo=tz)

    # ---- Balken ----------------------------------------------------------
    viertel = tcfg.get("balken", "stunde") == "viertelstunde" and dauer < 60
    pro_tag = 24 * 60 // dauer if viertel else 24
    schritt = 24 * 60 // pro_tag
    summen: dict[int, list[float]] = {}
    for start, preis in slots:
        minuten = (start.replace(tzinfo=None) - heute0.replace(tzinfo=None)).total_seconds() / 60
        idx = int(minuten // schritt)
        if 0 <= idx < 2 * pro_tag:
            summen.setdefault(idx, []).append(preis)
    balken = [round(sum(summen[i]) / len(summen[i]), 1) if i in summen else None
              for i in range(2 * pro_tag)]
    jetzt_idx = (jetzt.hour * 60 + jetzt.minute) // schritt

    # ---- Aktueller Preis -------------------------------------------------
    if tcfg.get("aktueller_preis", "stunde") == "viertelstunde":
        treffer = [p for s, p in slots if s <= jetzt < s + timedelta(minutes=dauer)]
    else:
        treffer = [p for s, p in slots if s.date() == jetzt.date() and s.hour == jetzt.hour]
    aktuell = round(sum(treffer) / len(treffer), 1) if treffer else None

    # ---- Ladefenster über Nacht -----------------------------------------
    stunden = float(tcfg.get("ladefenster_stunden", 4))
    anzahl = max(1, round(stunden * 60 / dauer))
    von_h, bis_h = int(tcfg.get("nacht_von", 20)), int(tcfg.get("nacht_bis", 8))
    naechte = []
    if jetzt.hour < bis_h:  # wir sind in der zweiten Nachthälfte
        naechte.append((heute0 - timedelta(days=1) + timedelta(hours=von_h), heute0 + timedelta(hours=bis_h)))
    naechte.append((heute0 + timedelta(hours=von_h), heute0 + timedelta(days=1, hours=bis_h)))
    fenster = None
    letztes_ende = slots[-1][0] + timedelta(minutes=dauer) if slots else heute0
    for von, bis in naechte:
        f = _fenster(slots, dauer, von, bis, anzahl)
        if f and f[1] > jetzt:  # noch nicht vorbei
            kwh = float(tcfg.get("ladeleistung_kw", 10.5)) * stunden
            fenster = {
                "tag": "" if f[0].date() == jetzt.date() else WOCHENTAGE_KURZ[f[0].weekday()] + " ",
                "von": f"{f[0]:%H:%M}", "bis": f"{f[1]:%H:%M}",
                "ct": round(f[2], 1), "kwh": round(kwh), "eur": round(kwh * f[2] / 100, 2),
                "vorlaeufig": letztes_ende < bis,
                "pos": [round((f[0].replace(tzinfo=None) - heute0.replace(tzinfo=None)).total_seconds() / 3600, 2),
                        round((f[1].replace(tzinfo=None) - heute0.replace(tzinfo=None)).total_seconds() / 3600, 2)],
            }
            break

    werte = [b for b in balken if b is not None]
    v = roh.get("verbrauch")
    gestern = (jetzt.date() - timedelta(days=1)).isoformat()
    return {
        "aktuell": aktuell, "balken": balken, "pro_tag": pro_tag, "jetzt": jetzt_idx,
        "tage": [WOCHENTAGE_KURZ[jetzt.weekday()], WOCHENTAGE_KURZ[(jetzt.weekday() + 1) % 7]],
        "morgen_da": any(b is not None for b in balken[pro_tag:]),
        "min": min(werte) if werte else None, "max": max(werte) if werte else None,
        "fenster": fenster,
        "verbrauch": round(v["kwh"], 1) if v and v.get("tag") == gestern else None,
    }


# --------------------------------------------------------------------------
# Zeichnen
# --------------------------------------------------------------------------
def zeichnen(m: dict, stand: datetime | None, hinweis: str | None, dcfg: dict) -> Leinwand:
    lw = Leinwand(dcfg["breite"], dcfg["hoehe"], dcfg.get("drehung", 0))
    w, h = lw.w, lw.h
    u = min(w / 384, h / 184)
    rand = int(8 * u)

    # ---- Aktueller Preis -------------------------------------------------
    lw.text(rand, rand - int(2 * u), "Strom jetzt", int(11 * u))
    preis = zahl(m["aktuell"]) if m["aktuell"] is not None else "–"
    teuer = (m["aktuell"] is not None and m["max"] is not None and m["max"] > m["min"]
             and m["aktuell"] >= m["min"] + 0.8 * (m["max"] - m["min"]))
    b = lw.text(rand - int(2 * u), int(18 * u), preis, int(46 * u), fett=True, farbe=ROT if teuer else SCHWARZ)
    lw.text(rand + b + int(3 * u), int(28 * u), "ct", int(18 * u), fett=True)
    lw.text(rand + b + int(3 * u), int(49 * u), "/kWh", int(10 * u))

    # ---- Ladefenster -----------------------------------------------------
    x = max(int(w * 0.5), rand + b + int(36 * u))
    breite = w - rand - x
    f = m["fenster"]
    lw.text(x, rand - int(2 * u), "Günstig laden" + (" (vorläufig)" if f and f["vorlaeufig"] else ""),
            int(11 * u), max_breite=breite)
    if f:
        txt = f"{f['tag']}{f['von']}–{f['bis']}"
        gr = int(22 * u)
        while gr > 8 and lw.breite(txt, gr, True) > breite:
            gr -= 1
        lw.text(x, int(24 * u), txt, gr, fett=True, farbe=ROT)
        lw.text(x, int(51 * u), f"Ø {zahl(f['ct'])} ct · {f['kwh']} kWh ≈ {zahl(f['eur'], 2)} €",
                int(11 * u), max_breite=breite)
    else:
        lw.text(x, int(26 * u), "noch offen", int(16 * u), fett=True)
        lw.text(x, int(51 * u), "Preise ab ca. 13 Uhr", int(11 * u), max_breite=breite)

    # ---- Balkendiagramm --------------------------------------------------
    cx0, cx1 = rand, w - rand
    cy0, cy1 = int(72 * u), h - int(40 * u)
    n, pro_tag = len(m["balken"]), m["pro_tag"]
    bw = (cx1 - cx0) / n
    luecke = 1 if bw >= 4 else 0
    if m["min"] is not None:
        spanne = max(m["max"] - m["min"], 1.0)
        unten = m["min"] - 0.3 * spanne
        if m["min"] >= 0:
            unten = max(0.0, unten)
        for i, wert in enumerate(m["balken"]):
            if wert is None:
                continue
            x0 = cx0 + math.floor(i * bw)
            x1 = max(x0, cx0 + math.floor((i + 1) * bw) - 1 - luecke)
            y0 = cy1 - max(2, round((wert - unten) / (m["max"] - unten) * (cy1 - cy0)))
            if i == m["jetzt"]:
                lw.rechteck(x0, y0, x1, cy1, fuellung=ROT)
            elif i < m["jetzt"] and x1 - x0 >= 3:
                lw.rechteck(x0, y0, x1, cy1, rand=SCHWARZ)  # Vergangenheit: nur Umriss
            elif i < m["jetzt"]:
                lw.rechteck(x0, y0, x1, y0, fuellung=SCHWARZ)
            else:
                lw.rechteck(x0, y0, x1, cy1, fuellung=SCHWARZ)
    lw.linie(cx0, cy1 + 1, cx1, cy1 + 1)
    mitte = cx0 + (cx1 - cx0) / 2
    for y in range(cy0, cy1, 4):  # gepunktete Trennlinie zwischen den Tagen
        lw.rechteck(mitte - 1, y, mitte - 1, y + 1, fuellung=SCHWARZ)
    if not m["morgen_da"]:
        lw.text(mitte + (cx1 - mitte) / 2, cy0 + (cy1 - cy0) / 2 - int(8 * u), "Preise für morgen",
                int(11 * u), anker="mm")
        lw.text(mitte + (cx1 - mitte) / 2, cy0 + (cy1 - cy0) / 2 + int(7 * u), "ab ca. 13 Uhr",
                int(11 * u), anker="mm")
    if f:  # Ladefenster als roter Strich unter der Achse
        p0, p1 = (max(0.0, min(48.0, p)) for p in f["pos"])
        if p1 > p0:
            lw.rechteck(cx0 + p0 / 48 * (cx1 - cx0), cy1 + int(3 * u),
                        cx0 + p1 / 48 * (cx1 - cx0), cy1 + int(3 * u) + max(2, int(3 * u)), fuellung=ROT)
    ly = cy1 + int(9 * u)
    for tag in range(2):
        for stunde in (0, 6, 12, 18):
            lx = cx0 + (tag * 24 + stunde) / 48 * (cx1 - cx0)
            if stunde == 0:
                lw.text(lx + 1, ly, m["tage"][tag], int(10 * u), fett=True)
            else:
                lw.linie(lx, cy1 + 1, lx, cy1 + int(3 * u))
                lw.text(lx, ly, str(stunde), int(10 * u), anker="ma")

    # ---- Fußzeile --------------------------------------------------------
    fy = h - rand + int(2 * u)
    stand_txt = f"Stand: {WOCHENTAGE_KURZ[stand.weekday()]} {stand:%H:%M}" if stand else ""
    sb = lw.text(w - rand, fy, stand_txt, int(10 * u), anker="rs")
    if hinweis:
        lw.text(rand, fy, "⚠ " + hinweis, int(10 * u), fett=True, farbe=ROT, anker="ls",
                max_breite=w - 3 * rand - sb)
    else:
        teile = []
        if m["verbrauch"] is not None:
            teile.append(f"Gestern {zahl(m['verbrauch'])} kWh")
        if m["min"] is not None:
            teile.append(f"min {zahl(m['min'])} · max {zahl(m['max'])}")
        lw.text(rand, fy, "  |  ".join(teile), int(10 * u), anker="ls", max_breite=w - 3 * rand - sb)
    return lw


# --------------------------------------------------------------------------
# Beispieldaten (Viertelstundenpreise für gestern, heute, morgen)
# --------------------------------------------------------------------------
def demo(cfg: dict, jetzt: datetime) -> dict:
    heute0 = datetime(jetzt.year, jetzt.month, jetzt.day, tzinfo=jetzt.tzinfo)
    slots = []
    for i in range(-96, 192):
        t = heute0 + timedelta(minutes=15 * i)
        st = t.hour + t.minute / 60
        preis = (0.27 + 0.055 * math.exp(-((st - 8) ** 2) / 5) + 0.085 * math.exp(-((st - 18.5) ** 2) / 6)
                 - 0.05 * math.exp(-((st - 3) ** 2) / 8) - 0.03 * math.exp(-((st - 13) ** 2) / 4)
                 + 0.006 * math.sin(i * 1.7) + (0.012 if i >= 96 else 0))
        slots.append({"s": t.isoformat(), "p": round(preis, 4)})
    gestern = (jetzt.date() - timedelta(days=1)).isoformat()
    return {"slots": slots, "verbrauch": {"tag": gestern, "kwh": 13.42}}
