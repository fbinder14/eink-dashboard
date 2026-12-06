#!/usr/bin/env python3
"""Rendert die drei E-Ink-Bilder (Kalender, Tesla, Tibber).

Lokal testen (ohne Tokens):   python render.py --demo
Echtbetrieb (GitHub Action):  python render.py --alt alt --out site/<pfad> --vorschau vorschau
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from dashboard import NichtEingerichtet, abfahrten, kalender, schultage, tesla, tibber
from dashboard.zeichnen import WOCHENTAGE_KURZ, hinweiskarte

DISPLAYS = ["kalender", "tesla", "tibber"]
MODULE = {"kalender": kalender, "tesla": tesla, "tibber": tibber, "abfahrten": abfahrten}
QUELLE = {"kalender": "Kalender", "tesla": "Tessie", "tibber": "Tibber", "abfahrten": "Fahrplan"}


def sha(daten: bytes) -> str:
    return hashlib.sha256(daten).hexdigest()


def warnung(text: str) -> None:
    print(f"::warning::{text}" if os.environ.get("GITHUB_ACTIONS") else f"WARNUNG: {text}")


def konfig_laden(pfad: Path, env: dict) -> dict:
    cfg = yaml.safe_load(pfad.read_text(encoding="utf-8"))
    for name in DISPLAYS:
        d = cfg["displays"][name]
        if not (isinstance(d.get("breite"), int) and isinstance(d.get("hoehe"), int)):
            sys.exit(f"config.yaml: displays.{name} braucht breite und hoehe als ganze Zahlen")
    namen = [n.strip() for n in env.get("KALENDER_NAMEN", "").split(",") if n.strip()]
    if namen:  # Namen aus dem Secret, damit sie nicht im öffentlichen Repo stehen
        kuerzel = [n[0].upper() for n in namen]
        if len(set(kuerzel)) < len(kuerzel):
            kuerzel = [n[:2].capitalize() for n in namen]
        cfg["kalender"]["personen"] = [{"name": n, "kuerzel": k} for n, k in zip(namen, kuerzel)]
    return cfg


def ein_display(name: str, dcfg: dict, cfg: dict, env: dict, jetzt: datetime, q_alt: dict, demo: bool):
    """Rendert das Modul `name` für ein Display. Gibt (Leinwand, Quellen-Zustand) zurück – wirft nie."""
    modul = MODULE[name]
    roh, probleme, karte = None, [], None
    try:
        if demo:
            roh = modul.demo(cfg, jetzt)
        else:
            roh, probleme = modul.holen(cfg, env, jetzt, q_alt.get("roh"))
    except NichtEingerichtet as fehler:
        warnung(f"{name}: {fehler}")
        karte = ["Nicht eingerichtet", str(fehler)]
    except Exception as fehler:
        # Bewusst nur der eigene, bereinigte Fehlertext – keine URLs, keine Tokens.
        warnung(f"{name}: {fehler if isinstance(fehler, RuntimeError) else type(fehler).__name__}")
        roh, probleme = q_alt.get("roh"), [QUELLE[name]]
        if roh is None:
            karte = ["Keine Daten", "Quelle nicht erreichbar"]

    zustand = {"roh": roh, "fehler_seit": None, "stand": None, "modell_hash": None}
    hinweis = None
    if probleme:
        seit = datetime.fromisoformat(q_alt["fehler_seit"]) if q_alt.get("fehler_seit") else jetzt
        zustand["fehler_seit"] = seit.isoformat()
        hinweis = f"{', '.join(probleme)}: kein Abruf seit {WOCHENTAGE_KURZ[seit.weekday()]} {seit:%H:%M}"

    if karte is None:
        try:
            m = modul.modell(roh, cfg, dcfg, jetzt)
            m_hash = sha(json.dumps([m, hinweis], sort_keys=True, ensure_ascii=False).encode())
            if q_alt.get("stand") and (m_hash == q_alt.get("modell_hash") or probleme):
                stand = datetime.fromisoformat(q_alt["stand"])  # nichts Neues: alter Stand bleibt
            else:
                datenzeit = getattr(modul, "datenzeit", lambda r: None)(roh)
                stand = datenzeit or jetzt
            zustand.update(stand=stand.isoformat(), modell_hash=m_hash)
            return modul.zeichnen(m, stand, hinweis, dcfg), zustand
        except Exception as fehler:
            warnung(f"{name}: Darstellung fehlgeschlagen ({type(fehler).__name__})")
            if demo:
                raise
            karte = ["Fehler bei der Darstellung", "Bitte Action-Log prüfen"]
    zustand["roh"] = q_alt.get("roh") if roh is None else roh
    return hinweiskarte(dcfg, modul.TITEL, karte), zustand


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo", action="store_true", help="Beispieldaten statt echter Quellen (keine Tokens nötig)")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--alt", help="Ordner mit dem zuletzt veröffentlichten Stand (state.json, *.jpg)")
    p.add_argument("--out", help="Zielordner für kalender.jpg, tesla.jpg, tibber.jpg, state.json")
    p.add_argument("--vorschau", default="vorschau", help="Zielordner für PNG-Vorschauen")
    p.add_argument("--jetzt", help="Zeitpunkt simulieren, z. B. 2026-12-06T14:47")
    a = p.parse_args()

    env = dict(os.environ)
    cfg = konfig_laden(Path(a.config), env)
    tz = ZoneInfo(cfg.get("zeitzone", "Europe/Berlin"))
    jetzt = (datetime.fromisoformat(a.jetzt).replace(tzinfo=tz) if a.jetzt else datetime.now(tz))
    jetzt = jetzt.replace(second=0, microsecond=0)

    alt_ordner = Path(a.alt) if a.alt else None
    state_alt = {}
    if alt_ordner and (alt_ordner / "state.json").is_file():
        try:
            state_alt = json.loads((alt_ordner / "state.json").read_text(encoding="utf-8"))
        except ValueError:
            warnung("Alter Zustand unlesbar – wird ignoriert")
    if not isinstance(state_alt, dict) or state_alt.get("version") != 1:
        state_alt = {}

    out = Path(a.out) if a.out else None
    vorschau = Path(a.vorschau)
    vorschau.mkdir(parents=True, exist_ok=True)
    if out:
        out.mkdir(parents=True, exist_ok=True)

    # Quellen, die in diesem Lauf nicht gezeigt werden, behalten ihren letzten Stand
    state_neu = {"version": 1, "erzeugt": jetzt.isoformat(), "bilder": {},
                 "quellen": dict(state_alt.get("quellen") or {}), "ferien": state_alt.get("ferien")}
    acfg = cfg.get("abfahrten") or {}
    tram = False
    if acfg.get("aktiv") and abfahrten.im_zeitfenster(acfg, jetzt):
        tram, state_neu["ferien"] = schultage.heute_anzeigen(acfg, jetzt, state_alt.get("ferien"), a.demo)
    geaendert = False
    for name in DISPLAYS:
        quelle = "abfahrten" if tram and acfg.get("display", "tesla") == name else name
        q_alt = state_alt.get("quellen", {}).get(quelle) or {}
        lw, zustand = ein_display(quelle, cfg["displays"][name], cfg, env, jetzt, q_alt, a.demo)
        jpg = lw.jpeg(cfg.get("jpeg_qualitaet", 100))
        state_neu["quellen"][quelle] = zustand
        state_neu["bilder"][name] = sha(jpg)
        (vorschau / f"{name}.png").write_bytes(lw.png())
        alt_datei = alt_ordner / f"{name}.jpg" if alt_ordner else None
        gleich = bool(alt_datei and alt_datei.is_file() and sha(alt_datei.read_bytes()) == sha(jpg))
        geaendert |= not gleich
        if out:
            (out / f"{name}.jpg").write_bytes(jpg)
        d = cfg["displays"][name]
        print(f"{name}{' (Abfahrten)' if quelle != name else ''}: {d['breite']}x{d['hoehe']} px, {len(jpg) // 1024} kB, "
              f"{'unverändert' if gleich else 'geändert'}")
    if a.demo and acfg.get("aktiv"):  # Abfahrten immer zusätzlich als Vorschau
        ziel = cfg["displays"][acfg.get("display", "tesla")]
        lw, _ = ein_display("abfahrten", ziel, cfg, env, jetzt, {}, True)
        (vorschau / "abfahrten.png").write_bytes(lw.png())
    if out:
        (out / "state.json").write_text(json.dumps(state_neu, ensure_ascii=False), encoding="utf-8")

    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"geaendert={'true' if geaendert else 'false'}\n")
    print(f"Vorschau: {vorschau}/" + (" (Beispieldaten)" if a.demo else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
