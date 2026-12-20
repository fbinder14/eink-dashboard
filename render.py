#!/usr/bin/env python3
"""Erzeugt die Bilder für die drei OpenEPaperLink-Schilder.

Aufruf:  python render.py [ausgabeordner]
Ohne gesetzte Zugangsdaten (Umgebungsvariablen) werden Demodaten verwendet.
"""
import os
import sys
from datetime import timedelta
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from PIL import Image
from playwright.sync_api import sync_playwright

from sources import ical, schultag, stundenplan, tibber, tram, weather
from sources.util import MONATE, WOCHENTAGE, env, now

ROOT = Path(__file__).resolve().parent
TPL = ROOT / "templates"

# Name -> (Vorlage, Größe). Größen per Umgebungsvariable überschreibbar, z. B. KUECHE_GROESSE=640x384
DISPLAYS = {
    "kueche": ("kueche.html", env("KUECHE_GROESSE") or "800x480", "Küche"),
    # Zweite Ansicht fürs Küchen-Schild: beide Stundenpläne nebeneinander
    "kueche-stundenplan": ("stundenplan.html", env("KUECHE_GROESSE") or "800x480", "Küche"),
    "haustuer": ("haustuer.html", env("HAUSTUER_GROESSE") or "384x184", "Haustür"),
    "waschkueche": ("waschkueche.html", env("WASCHKUECHE_GROESSE") or "384x184", "Waschküche"),
}
BASE = {"kueche.html": 800, "stundenplan.html": 800, "haustuer.html": 384, "waschkueche.html": 384}

PALETTE = [(255, 255, 255), (0, 0, 0), (255, 0, 0)]


def to_three_colors(img: Image.Image) -> Image.Image:
    """Jedes Pixel auf Weiß, Schwarz oder Rot runden (ohne Rastern)."""
    img = img.convert("RGB")
    px = img.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r > 150 and g < 110 and b < 110:
                px[x, y] = PALETTE[2]
            elif (r + g + b) / 3 >= 140:
                px[x, y] = PALETTE[0]
            else:
                px[x, y] = PALETTE[1]
    return img


def _uhrzeit(text, std):
    try:
        h, m = (int(x) for x in (text or std).split(":"))
        return h * 60 + m
    except ValueError:
        print(f"Uhrzeit „{text}“ nicht lesbar, nutze {std}")
        h, m = (int(x) for x in std.split(":"))
        return h * 60 + m


def haustuer_modus(t):
    """schulweg (Schultag, SCHULWEG_VON bis SCHULWEG_BIS), abend (ab ABEND_AB) oder tag.
    HAUSTUER_MODUS erzwingt einen Modus (zum Testen)."""
    fest = env("HAUSTUER_MODUS").lower()
    if fest in ("schulweg", "tag", "abend"):
        return fest
    minute = t.hour * 60 + t.minute
    if (_uhrzeit(env("SCHULWEG_VON"), "6:50") <= minute < _uhrzeit(env("SCHULWEG_BIS"), "7:20")
            and schultag.ist_schultag(t.date())):
        return "schulweg"
    if minute >= _uhrzeit(env("ABEND_AB"), "18:00"):
        return "abend"
    return "tag"


def stundenplan_zeit(t):
    """True, wenn kueche.jpg gerade die Stundenpläne zeigen soll.

    Variable KUECHE_STUNDENPLAN_ZEITEN, z. B. "6:00-7:30,13:00-15:00". Gilt nur an Tagen, an denen
    heute oder morgen Schule ist (also nicht am Samstag oder mitten in den Ferien). Leer: kueche.jpg zeigt immer die Hauptansicht;
    die Stundenpläne gibt es unabhängig davon immer als kueche-stundenplan.jpg.
    """
    zeiten = env("KUECHE_STUNDENPLAN_ZEITEN")
    if not zeiten or not (schultag.ist_schultag(t.date()) or schultag.ist_schultag(t.date() + timedelta(days=1))):
        return False
    minute = t.hour * 60 + t.minute
    for teil in zeiten.replace(";", ",").split(","):
        if "-" not in teil:
            continue
        von, bis = (x.strip() for x in teil.split("-", 1))
        if _uhrzeit(von, "0:00") <= minute < _uhrzeit(bis, "0:00"):
            return True
    return False


def context():
    t = now()
    wx, el, cal, waste = weather.fetch(), tibber.fetch(), ical.fetch_calendar(), ical.fetch_waste()
    modus = haustuer_modus(t)
    print(f"Haustür: Modus {modus}")
    return {
        "modus": modus, "tram": tram.fetch() if modus == "schulweg" else None,
        "head": {
            "weekday": WOCHENTAGE[t.weekday()],
            "date": f"{t.day}. {MONATE[t.month - 1]} {t.year}",
            "kw": t.isocalendar().week, "tag": f"{WOCHENTAGE[t.weekday()][:2]} {t.day}.{t.month}.",
            # Nur für das Protokoll, nicht im Bild: Eine Uhrzeit im Bild würde jedes Bild bei jedem
            # Lauf verändern, und der Access Point müsste jedes Schild neu zeichnen.
            "stand": t.strftime("%H:%M"),
        },
        "wx": wx, "el": el, "cal": cal, "waste": waste, "sp": stundenplan.fetch(),
        "kueche_stundenplan": stundenplan_zeit(t),
        "demo_hinweis": not env("DEMO_HINWEIS_AUS"),
        "demo": any(x.get("demo") for x in (wx, el, cal, waste)) and not env("DEMO_HINWEIS_AUS"),
    }


def report_sources(ctx):
    """Zeigt im Log (und in der Zusammenfassung des Actions-Laufs), welche Quelle echte Daten liefert."""
    names = {"wx": "Wetter (BREITE/LAENGE)", "el": "Tibber (TIBBER_TOKEN)",
             "cal": "Google Kalender (GCAL_ICS_URLS)", "waste": "Müllabfuhr (MUELL_… oder WASTE_ICS_URL)",
             "sp": "Stundenpläne (STUNDENPLAN_ICS_URLS)"}
    lines = [f"- {label}: {'Demodaten (Secret fehlt oder Abruf fehlgeschlagen)' if ctx[key].get('demo') else 'echte Daten'}" for key, label in names.items()]
    print("Datenquellen:\n" + "\n".join(lines))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"### Datenquellen (Stand {ctx['head']['stand']} Uhr)\n" + "\n".join(lines) + "\n")


def main(out_dir: str = "out"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ctx = context()
    report_sources(ctx)
    jenv = Environment(loader=FileSystemLoader(TPL), autoescape=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.environ.get("CHROME_PATH") or None,
            args=["--font-render-hinting=none", "--disable-lcd-text"])
        for name, (tpl, size, place) in DISPLAYS.items():
            if name == "kueche" and ctx["kueche_stundenplan"]:
                tpl = "stundenplan.html"
                print("Küche: Zeitfenster KUECHE_STUNDENPLAN_ZEITEN, zeige Stundenpläne")
            w, h = (int(v) for v in size.lower().split("x"))
            html = jenv.get_template(tpl).render(
                **{**ctx, "head": {**ctx["head"], "place": f"{place} · {w}×{h}"}}, zoom=w / BASE[tpl])
            tmp = TPL / f"_{name}.html"
            tmp.write_text(html, encoding="utf-8")
            # Doppelt so groß rendern und herunterrechnen: sauberere Schriftkanten nach dem Runden
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
            page.goto(tmp.as_uri())
            page.evaluate("document.fonts.ready")
            page.screenshot(path=str(out / f"{name}_2x.png"))
            page.close()
            tmp.unlink()
            img = Image.open(out / f"{name}_2x.png").resize((w, h), Image.LANCZOS)
            (out / f"{name}_2x.png").unlink()
            img = to_three_colors(img)
            img.save(out / f"{name}.png", optimize=True)
            # Der Access Point erwartet JPEG (nicht progressiv) in exakter Auflösung
            img.save(out / f"{name}.jpg", quality=95, subsampling=0, progressive=False)
            print(f"{name}: {w}×{h} gespeichert")
        browser.close()


if __name__ == "__main__":
    main(*(sys.argv[1:2]))
