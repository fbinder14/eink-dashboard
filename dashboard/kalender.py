"""Kalender-Display: Termine zweier Personen aus geheimen iCal-Adressen."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from . import NichtEingerichtet
from .zeichnen import (MONATE, ROT, SCHWARZ, WEISS, WOCHENTAGE, WOCHENTAGE_KURZ, Leinwand)

TITEL = "Kalender"
SECRETS = ["KALENDER_1_ICS", "KALENDER_2_ICS"]
_VORRAT_TAGE = 10  # so viele Tage werden für den Ausfall-Fall vorgehalten


# --------------------------------------------------------------------------
# Daten holen
# --------------------------------------------------------------------------
def _ics_termine(text: str, von: date, bis: date, tz) -> list[dict]:
    import icalendar
    import recurring_ical_events

    cal = icalendar.Calendar.from_ical(text)
    termine = []
    for ev in recurring_ical_events.of(cal).between(von, bis):
        if str(ev.get("STATUS", "")).upper() == "CANCELLED":
            continue
        s = ev["DTSTART"].dt
        e = ev["DTEND"].dt if ev.get("DTEND") else None
        if e is None and ev.get("DURATION"):
            e = s + ev["DURATION"].dt
        ganztags = not isinstance(s, datetime)
        if ganztags:
            if isinstance(e, datetime):
                e = e.date()
            if e is None or e <= s:
                e = s + timedelta(days=1)
        else:
            s = s.replace(tzinfo=tz) if s.tzinfo is None else s.astimezone(tz)
            if e is None:
                e = s
            elif not isinstance(e, datetime):
                e = datetime(e.year, e.month, e.day, tzinfo=tz)
            else:
                e = e.replace(tzinfo=tz) if e.tzinfo is None else e.astimezone(tz)
        titel = " ".join(str(ev.get("SUMMARY", "")).split()) or "(ohne Titel)"
        termine.append({"t": titel, "s": s.isoformat(), "e": e.isoformat(), "g": ganztags})
    return termine


def holen(cfg: dict, env: dict, jetzt: datetime, alt: dict | None):
    """Gibt (roh, probleme) zurück. Fällt je Kalender auf den letzten Stand zurück."""
    import requests

    urls = [env.get(name, "").strip() for name in SECRETS]
    if not any(urls):
        raise NichtEingerichtet("Secrets KALENDER_1_ICS / KALENDER_2_ICS fehlen")
    alt_listen = (alt or {}).get("termine", [None, None])
    heute = jetzt.date()
    listen, probleme = [], []
    for i, url in enumerate(urls):
        if not url:
            listen.append([])  # nur ein Kalender eingerichtet: ist in Ordnung
            continue
        try:
            if url.startswith("webcal://"):
                url = "https://" + url[len("webcal://"):]
            antwort = requests.get(url, timeout=30)
            antwort.raise_for_status()
            listen.append(_ics_termine(antwort.text, heute - timedelta(days=1),
                                       heute + timedelta(days=_VORRAT_TAGE), jetzt.tzinfo))
        except Exception as fehler:  # niemals die URL ausgeben – sie ist geheim
            print(f"  Kalender {i + 1}: Abruf fehlgeschlagen ({type(fehler).__name__})")
            if alt_listen[i] is None:
                raise RuntimeError("Kalender nicht erreichbar") from None
            listen.append(alt_listen[i])
            probleme.append(f"Kalender {i + 1}")
    return {"termine": listen}, probleme


# --------------------------------------------------------------------------
# Layout (gemeinsam für Modell und Zeichnung)
# --------------------------------------------------------------------------
def _layout(dcfg: dict, folgetage: int) -> dict:
    w, h = dcfg["breite"], dcfg["hoehe"]
    if dcfg.get("drehung", 0) in (90, 270):
        w, h = h, w
    hoch = h > w
    u = min(w / 480, h / 800) if hoch else min(w / 800, h / 480)
    rand, fuss = int(14 * u), int(30 * u)
    if hoch:
        heute = (0, 0, w, int(h * 0.42))
        tage = (0, heute[3], w, h - fuss)
    else:
        heute = (0, 0, int(w * 0.46), h - fuss)
        tage = (heute[2], 0, w, h - fuss)
    kopf = int(92 * u)
    zeile_heute, zeile_ganz = int(50 * u), int(30 * u)
    block = (tage[3] - tage[1] - rand) / max(1, folgetage)
    return {
        "w": w, "h": h, "u": u, "rand": rand, "fuss": fuss, "hoch": hoch,
        "heute": heute, "tage": tage, "kopf": kopf,
        "zeile_heute": zeile_heute, "zeile_ganz": zeile_ganz,
        "heute_platz": heute[3] - heute[1] - kopf - rand // 2,
        "block": block, "block_zeilen": max(1, int((block - 30 * u) // (21 * u))),
    }


# --------------------------------------------------------------------------
# Modell: alles, was gezeichnet wird (ohne "Stand")
# --------------------------------------------------------------------------
def _tag(d: date, listen: list[list[dict]], tz) -> tuple[list[dict], list[dict]]:
    anfang = datetime(d.year, d.month, d.day, tzinfo=tz)
    ende = anfang + timedelta(days=1)
    gesammelt: dict[tuple, dict] = {}
    for person, termine in enumerate(listen):
        for t in termine or []:
            if t["g"]:
                if not (date.fromisoformat(t["s"]) <= d < date.fromisoformat(t["e"])):
                    continue
                eintrag = {"g": True, "t": t["t"], "z": "", "b": "", "sort": "", "ende": ""}
            else:
                s, e = datetime.fromisoformat(t["s"]), datetime.fromisoformat(t["e"])
                if not ((s < ende and e > anfang) or (s == e and anfang <= s < ende)):
                    continue
                if s <= anfang and e >= ende:  # läuft den ganzen Tag durch
                    eintrag = {"g": True, "t": t["t"], "z": "", "b": "", "sort": "", "ende": ""}
                else:
                    eintrag = {
                        "g": False, "t": t["t"],
                        "z": s.astimezone(tz).strftime("%H:%M") if s >= anfang else "…",
                        "b": (e.astimezone(tz).strftime("%H:%M") if e <= ende else "…") if e > s else "",
                        "sort": max(s, anfang).isoformat(), "ende": e.isoformat(),
                    }
            schluessel = (eintrag["g"], eintrag["t"].lower(), eintrag["z"], eintrag["b"])
            gesammelt.setdefault(schluessel, {**eintrag, "p": []})
            if person not in gesammelt[schluessel]["p"]:
                gesammelt[schluessel]["p"].append(person)
    alle = sorted(gesammelt.values(), key=lambda x: (x["sort"], x["t"].lower()))
    return [x for x in alle if x["g"]], [x for x in alle if not x["g"]]


def _sauber(eintraege: list[dict]) -> list[dict]:
    return [{k: e[k] for k in ("t", "z", "b", "p")} for e in eintraege]


def modell(roh: dict, cfg: dict, dcfg: dict, jetzt: datetime) -> dict:
    kcfg = cfg["kalender"]
    folgetage = int(kcfg.get("folgetage", 4))
    lay = _layout(dcfg, folgetage)
    heute = jetzt.date()
    tage = []
    for i in range(folgetage + 1):
        d = heute + timedelta(days=i)
        ganz, zeit = _tag(d, roh["termine"], jetzt.tzinfo)
        mehr = 0
        if i == 0:
            def bedarf():
                return len(ganz) * lay["zeile_ganz"] + len(zeit) * lay["zeile_heute"]
            # Bei Platzmangel zuerst bereits beendete Termine weglassen
            while bedarf() > lay["heute_platz"] and zeit and \
                    datetime.fromisoformat(zeit[0]["ende"]) <= jetzt:
                zeit.pop(0)
            while bedarf() > lay["heute_platz"] - (int(22 * lay["u"]) if mehr else 0) and zeit:
                zeit.pop()
                mehr += 1
        else:
            platz = lay["block_zeilen"]
            if len(ganz) + len(zeit) > platz:
                behalten = max(0, platz - 1)
                mehr = len(ganz) + len(zeit) - behalten
                ganz, zeit = ganz[:behalten], zeit[:max(0, behalten - len(ganz))]
        tage.append({"datum": d.isoformat(), "ganz": _sauber(ganz), "zeit": _sauber(zeit), "mehr": mehr})
    return {"tage": tage, "personen": kcfg["personen"][:2]}


# --------------------------------------------------------------------------
# Zeichnen
# --------------------------------------------------------------------------
def _farbe(personen: list[int]) -> int:
    return ROT if personen == [1] else SCHWARZ


def _marken(lw: Leinwand, x_rechts: float, y: float, personen: list[int], kuerzel: list[str],
            groesse: int) -> float:
    """Zeichnet Personen-Marken rechtsbündig, gibt die neue rechte Kante zurück."""
    x = x_rechts
    for p in sorted(personen, reverse=True):
        b = max(lw.breite(kuerzel[p], groesse, True) + groesse // 2, int(groesse * 1.35))
        x -= b
        lw.marke(x, y, kuerzel[p], groesse, ROT if p == 1 else SCHWARZ)
        x -= max(2, groesse // 4)
    return x


def zeichnen(m: dict, stand: datetime | None, hinweis: str | None, dcfg: dict) -> Leinwand:
    lw = Leinwand(dcfg["breite"], dcfg["hoehe"], dcfg.get("drehung", 0))
    lay = _layout(dcfg, len(m["tage"]) - 1)
    u, rand = lay["u"], lay["rand"]
    kuerzel = [str(p.get("kuerzel", i + 1)) for i, p in enumerate(m["personen"])]
    while len(kuerzel) < 2:
        kuerzel.append(str(len(kuerzel) + 1))

    # ---- Heute -----------------------------------------------------------
    hx0, hy0, hx1, hy1 = lay["heute"]
    heute = m["tage"][0]
    d = date.fromisoformat(heute["datum"])
    b = lw.text(hx0 + rand, hy0 + rand - int(10 * u), str(d.day), int(78 * u), fett=True, farbe=ROT)
    tx = hx0 + rand + b + int(12 * u)
    lw.text(tx, hy0 + rand + int(2 * u), WOCHENTAGE[d.weekday()], int(32 * u), fett=True,
            max_breite=hx1 - tx - rand)
    lw.text(tx, hy0 + rand + int(42 * u), f"{MONATE[d.month - 1]} {d.year}", int(20 * u),
            max_breite=hx1 - tx - rand)
    y = hy0 + lay["kopf"]
    lw.linie(hx0 + rand, y - int(6 * u), hx1 - rand, y - int(6 * u), staerke=max(1, int(2 * u)))
    innen = hx1 - rand
    for e in heute["ganz"]:
        hoehe = lay["zeile_ganz"] - int(5 * u)
        lw.rechteck(hx0 + rand, y, innen, y + hoehe, fuellung=_farbe(e["p"]))
        rechts = innen - int(4 * u)
        if len(e["p"]) > 1:  # beide Personen: schwarzer Balken mit weißem Hinweis
            txt = "+".join(kuerzel[p] for p in sorted(e["p"]))
            rechts -= lw.text(rechts, y + hoehe / 2, txt, int(14 * u), fett=True, farbe=WEISS, anker="rm")
            rechts -= int(6 * u)
        lw.text(hx0 + rand + int(7 * u), y + hoehe / 2, e["t"], int(17 * u), fett=True, farbe=WEISS,
                anker="lm", max_breite=rechts - (hx0 + rand + int(7 * u)))
        y += lay["zeile_ganz"]
    if heute["ganz"]:
        y += int(4 * u)
    for e in heute["zeit"]:
        farbe = _farbe(e["p"])
        zeit = e["z"] + (f"–{e['b']}" if e["b"] else "")
        lw.text(hx0 + rand, y, zeit, int(16 * u), fett=True, farbe=farbe)
        _marken(lw, innen, y, e["p"], kuerzel, int(12 * u))
        lw.text(hx0 + rand, y + int(20 * u), e["t"], int(21 * u), farbe=farbe,
                max_breite=innen - hx0 - rand)
        y += lay["zeile_heute"]
    if heute["mehr"]:
        lw.text(hx0 + rand, y, f"+ {heute['mehr']} weitere", int(15 * u))
    elif not heute["ganz"] and not heute["zeit"]:
        lw.text(hx0 + rand, y + int(6 * u), "Keine Termine", int(20 * u))

    # ---- Folgetage -------------------------------------------------------
    tx0, ty0, tx1, ty1 = lay["tage"]
    if lay["hoch"]:
        lw.linie(tx0 + rand, ty0, tx1 - rand, ty0, staerke=max(1, int(2 * u)))
    else:
        lw.linie(tx0, ty0 + rand, tx0, ty1 - int(6 * u))
    links, rechts = tx0 + rand, tx1 - rand
    zeitspalte = lw.breite("00:00", int(15 * u), True) + int(8 * u)
    for i, tag in enumerate(m["tage"][1:]):
        y = ty0 + rand + int(i * lay["block"])
        d = date.fromisoformat(tag["datum"])
        kopf = f"{WOCHENTAGE[d.weekday()]}, {d.day}. {MONATE[d.month - 1]}"
        if i == 0:
            kopf = "Morgen · " + kopf
        lw.text(links, y, kopf, int(16 * u), fett=True, max_breite=rechts - links)
        y += int(22 * u)
        lw.linie(links, y, rechts, y)
        y += int(5 * u)
        eintraege = [(True, e) for e in tag["ganz"]] + [(False, e) for e in tag["zeit"]]
        for ganz, e in eintraege:
            farbe = _farbe(e["p"])
            kante = _marken(lw, rechts, y + int(2 * u), e["p"], kuerzel, int(10 * u))
            if ganz:
                lw.rechteck(links, y + int(4 * u), links + zeitspalte - int(10 * u), y + int(15 * u),
                            fuellung=farbe)
            else:
                lw.text(links, y, e["z"], int(15 * u), fett=True, farbe=farbe)
            lw.text(links + zeitspalte, y, e["t"], int(15 * u), farbe=farbe,
                    max_breite=int(kante - links - zeitspalte - 4 * u))
            y += int(21 * u)
        if tag["mehr"]:
            lw.text(links + zeitspalte, y, f"+ {tag['mehr']} weitere", int(14 * u))
        elif not eintraege:
            lw.text(links + zeitspalte, y, "–", int(15 * u))

    # ---- Fußzeile --------------------------------------------------------
    fy = lay["h"] - lay["fuss"]
    lw.linie(0, fy, lay["w"], fy)
    my = fy + lay["fuss"] / 2
    x = rand
    for i, p in enumerate(m["personen"]):
        x += lw.marke(x, my - int(8 * u), kuerzel[i], int(12 * u), ROT if i == 1 else SCHWARZ)
        x += int(6 * u)
        x += lw.text(x, my, str(p.get("name", "")), int(14 * u), anker="lm",
                     farbe=ROT if i == 1 else SCHWARZ) + int(16 * u)
    stand_txt = f"Stand: {WOCHENTAGE_KURZ[stand.weekday()]} {stand:%H:%M}" if stand else ""
    sb = lw.text(lay["w"] - rand, my, stand_txt, int(14 * u), anker="rm")
    if hinweis:
        lw.text(x + int(4 * u), my, "⚠ " + hinweis, int(13 * u), fett=True, farbe=ROT, anker="lm",
                max_breite=int(lay["w"] - rand - sb - x - 12 * u))
    return lw


# --------------------------------------------------------------------------
# Beispieldaten
# --------------------------------------------------------------------------
def demo(cfg: dict, jetzt: datetime) -> dict:
    h = jetzt.date()

    def t(tag, von, bis, titel):
        d = h + timedelta(days=tag)
        s = datetime(d.year, d.month, d.day, *von, tzinfo=jetzt.tzinfo)
        e = datetime(d.year, d.month, d.day, *bis, tzinfo=jetzt.tzinfo)
        return {"t": titel, "s": s.isoformat(), "e": e.isoformat(), "g": False}

    def g(tag, tage, titel):
        d = h + timedelta(days=tag)
        return {"t": titel, "s": d.isoformat(), "e": (d + timedelta(days=tage)).isoformat(), "g": True}

    eins = [g(0, 1, "Müllabfuhr: Papiertonne"), t(0, (8, 0), (9, 30), "Zahnarzt"),
            t(0, (16, 30), (18, 0), "Elternabend Grundschule"), t(0, (19, 30), (21, 0), "Abendessen bei Oma"),
            t(1, (7, 45), (13, 0), "Fortbildung Dillingen"), t(1, (18, 0), (19, 0), "Schwimmkurs"),
            t(2, (10, 0), (11, 0), "Werkstatt: Reifenwechsel"), g(3, 2, "Besuch aus Hamburg"),
            t(3, (20, 0), (22, 0), "Kino"), t(4, (9, 0), (9, 30), "Schornsteinfeger")]
    zwei = [t(0, (12, 15), (13, 0), "Mittagessen mit Team"), t(0, (19, 30), (21, 0), "Abendessen bei Oma"),
            t(1, (15, 0), (16, 30), "Eiskunstlauf-Training"), t(1, (18, 0), (19, 0), "Schwimmkurs"),
            t(1, (19, 30), (20, 30), "Yoga"), t(2, (14, 0), (15, 0), "Kinderarzt U-Untersuchung mit langem Titel"),
            g(2, 1, "Homeoffice"), t(3, (17, 0), (18, 0), "Friseur"), t(4, (11, 0), (12, 30), "Brunch")]
    return {"termine": [eins, zwei]}
