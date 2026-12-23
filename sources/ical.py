"""Google Kalender und Müllkalender über iCal-Adressen.

GCAL_ICS_URLS: eine oder mehrere „Privatadressen im iCal-Format“ aus Google Kalender,
               eine pro Zeile. Optional mit Kürzel davor: "Lena|https://…".
WASTE_ICS_URL: iCal-Adresse des Abfallkalenders der Gemeinde (oder ein Google-Kalender).

Abfallkalender im System „C-Trace“ (z. B. AWB Landkreis Augsburg) haben keine feste iCal-Adresse:
der exportierte Link enthält eine Sitzungskennung, die abläuft. Dafür stattdessen setzen:
MUELL_ORT, MUELL_STRASSE, MUELL_HAUSNR  (Pflicht)
MUELL_GEMEINDE, MUELL_ORTSTEIL          (optional, Gemeinde = Ort, falls leer)
MUELL_DIENST                            (optional, Standard „augsburglandkreis“)
MUELL_IGNORIEREN                        (optional, Standard „container,vereine“)
Jeder Lauf holt sich dann eine neue Sitzung und lädt den Kalender frisch.
"""
import re
from datetime import date, datetime, time, timedelta

import icalendar
import recurring_ical_events
import requests

from .util import TZ, env, kurzdatum, now


def _load(url):
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    if not r.content.lstrip().startswith(b"BEGIN:VCALENDAR"):
        raise ValueError("keine iCal-Datei, sondern eine Webseite. Falscher Link? Gebraucht wird die "
                         "„Privatadresse im iCal-Format“ (endet auf basic.ics)")
    return icalendar.Calendar.from_ical(r.content)


CTRACE_BASE = "https://web.c-trace.de"


def ctrace_params():
    """Adresse für C-Trace aus den Secrets, oder None, wenn nicht vollständig gesetzt."""
    ort, strasse, nr = env("MUELL_ORT"), env("MUELL_STRASSE"), env("MUELL_HAUSNR")
    if not (ort and strasse and nr):
        return None
    p = {"Ort": ort, "Gemeinde": env("MUELL_GEMEINDE") or ort, "Strasse": strasse, "Hausnr": nr,
         "Abfall": "|".join(str(i) for i in range(300))}  # alle Abfallarten
    if env("MUELL_ORTSTEIL"):
        p["Ortsteil"] = env("MUELL_ORTSTEIL")
    return p


def _load_ctrace(params):
    """Neue Sitzung holen (Weiterleitung auf …/(S(xyz))/…) und damit den iCal-Export laden.

    C-Trace liefert pro Abruf nur ein Kalenderjahr. Gegen Jahresende wird das Folgejahr
    zusätzlich geholt, sofern es schon veröffentlicht ist. Ergebnis: Liste von Kalendern.
    """
    dienst = env("MUELL_DIENST") or "augsburglandkreis"
    s = requests.Session()
    r = s.get(f"{CTRACE_BASE}/{dienst}/Abfallkalender", allow_redirects=False, timeout=30)
    m = re.search(r"\(S\([^)]+\)\)", r.headers.get("location", ""))
    sitzung = f"/{m.group(0)}" if m else ""

    def jahr(j):
        r = s.get(f"{CTRACE_BASE}/{dienst}{sitzung}/abfallkalender/cal", params={**params, "Jahr": j}, timeout=30)
        r.raise_for_status()
        if b"BEGIN:VCALENDAR" not in r.content[:200]:
            raise ValueError("C-Trace lieferte keinen Kalender (Ort, Straße oder Hausnummer prüfen)")
        cal = icalendar.Calendar.from_ical(r.content.decode("utf-8-sig"))
        if not cal.walk("VEVENT"):
            raise ValueError(f"C-Trace lieferte keine Termine für {j} (Ort, Straße oder Hausnummer prüfen)")
        return cal

    t = now()
    cals = [jahr(t.year)]
    if t.month >= 11:
        try:
            cals.append(jahr(t.year + 1))
        except Exception as e:  # noqa: BLE001
            print(f"Müll: Kalender {t.year + 1} noch nicht verfügbar:", e)
    return cals


def _ignoriert(title):
    """Termine für Container, Vereinssammlungen o. Ä. auslassen (Variable MUELL_IGNORIEREN).

    Ein Titel, der zusätzlich „tonne“ oder „sack“ enthält, bleibt (z. B. „Wertstofftonne / Gelber Container“).
    """
    worte = [w.strip().lower() for w in (env("MUELL_IGNORIEREN") or "container,vereine").split(",") if w.strip()]
    low = title.lower()
    return any(w in low for w in worte) and not ("tonne" in low or "sack" in low)


def _events(cal, start, end):
    out = []
    for ev in recurring_ical_events.of(cal).between(start, end):
        s = ev.get("DTSTART").dt
        e = ev.get("DTEND").dt if ev.get("DTEND") else None
        allday = not isinstance(s, datetime)
        if not allday:
            s = s.astimezone(TZ) if s.tzinfo else s.replace(tzinfo=TZ)
            e = (e.astimezone(TZ) if e.tzinfo else e.replace(tzinfo=TZ)) if e else s
        out.append({"start": s, "end": e, "allday": allday,
                    "title": str(ev.get("SUMMARY", "")).strip(),
                    "where": str(ev.get("LOCATION", "") or "").split(",")[0].strip()})
    return out


# ---------------------------------------------------------------- Familienkalender
def demo_calendar():
    return {
        "today": [
            {"t": "07:15", "w": "Lena: Sportzeug mitnehmen", "s": "Erinnerung", "done": True, "nx": False},
            {"t": "14:30", "w": "Max Fußballtraining", "s": "Sportplatz Nord · bringt Papa", "done": False, "nx": True},
            {"t": "16:00", "w": "Lena Klavierstunde", "s": "Musikschule", "done": False, "nx": False},
            {"t": "18:30", "w": "Abendessen bei Müllers", "s": "alle", "done": False, "nx": False},
            {"t": "19:30", "w": "Elternabend 7b", "s": "Mama · Raum 112", "done": False, "nx": False},
        ],
        "allday": ["Adventskalender auffüllen"],
        "birthday": "Do: Oma Rosi wird 75",
        "tomorrow": "08:00 Lena Mathe-Schulaufgabe",
        "demo": True,
    }


def _bday_name(title):
    """„Geburtstag: Oma Rosi“, „Oma Rosi hat Geburtstag“, „Geburtstag von Max“ -> Name."""
    name = re.sub(r"(?i)\b(hat\s+)?geburtstag(\s+von)?\b", " ", title)
    return " ".join(name.split()).strip(" :-–'’")


def fetch_calendar(max_items=6):
    urls = [u.strip() for u in env("GCAL_ICS_URLS").splitlines() if u.strip()]
    if not urls:
        return demo_calendar()
    t = now()
    day0 = datetime.combine(t.date(), time.min, TZ)
    evs, ok = [], 0
    for nr, line in enumerate(urls, 1):
        who, url = (line.split("|", 1) if "|" in line and not line.startswith("http") else ("", line))
        url = url.strip()
        # Adresse nicht ausgeben (geheim), nur Hinweise zur Form
        hinweis = "" if url.endswith(".ics") else " (Adresse endet nicht auf .ics)"
        try:
            gefunden = _events(_load(url), day0, day0 + timedelta(days=8))
            for e in gefunden:
                e["who"] = who.strip()
                evs.append(e)
            ok += 1
            heute = sum(1 for e in gefunden if (e["start"] if e["allday"] else e["start"].date()) == t.date())
            print(f"Kalender Zeile {nr}{' (' + who.strip() + ')' if who.strip() else ''}: gelesen, "
                  f"{len(gefunden)} Termine in den nächsten 8 Tagen, davon {heute} heute")
        except Exception as e:  # noqa: BLE001
            # Die Adresse ist geheim: Fehlertexte von requests enthalten sie, darum nur Art und Statuscode
            if isinstance(e, requests.RequestException):
                code = getattr(e.response, "status_code", None)
                text = f"HTTP {code}" if code else "keine Verbindung"
            else:
                text = str(e)[:200]
            print(f"Kalender Zeile {nr}{hinweis}: Abruf fehlgeschlagen: {type(e).__name__}: {text}")
    if not ok:
        print("Kalender: kein Kalender lesbar, nutze Demodaten")
        return demo_calendar()

    def label(e):
        return f"{e['who']}: {e['title']}" if e["who"] else e["title"]

    def day_of(e):
        return e["start"] if e["allday"] else e["start"].date()

    today, allday, birthdays, tomorrow = [], [], [], []
    for e in sorted(evs, key=lambda e: (day_of(e), not e["allday"],
                                         e["start"] if not e["allday"] else datetime.min.replace(tzinfo=TZ))):
        d = day_of(e)
        # Mehrtägige ganztägige Termine (z. B. Urlaub, Ferien) auch an den Folgetagen zeigen
        if e["allday"] and d < t.date() and e["end"] and e["end"] > t.date():
            d = t.date()
        is_bday = "geburtstag" in e["title"].lower()
        if is_bday and t.date() <= d <= t.date() + timedelta(days=6):
            when = "Heute" if d == t.date() else ("Morgen" if d == t.date() + timedelta(1) else kurzdatum(d).split()[0])
            name = _bday_name(e["title"])
            birthdays.append(f"{when}: {name}")
            continue
        if d == t.date():
            if e["allday"]:
                allday.append(label(e))
            else:
                today.append(e)
        elif d == t.date() + timedelta(days=1) and not e["allday"]:
            tomorrow.append(f"{e['start']:%H:%M} {label(e)}")

    items, nx_set = [], False
    for e in today:
        done = e["end"] <= t
        nx = (not done) and (not nx_set)
        nx_set = nx_set or nx
        sub = " · ".join(x for x in [e["where"], f"bis {e['end']:%H:%M}" if (e["end"] - e["start"]) > timedelta(hours=1) else ""] if x)
        items.append({"t": f"{e['start']:%H:%M}", "w": label(e), "s": sub, "done": done, "nx": nx})
    # Zu viele Termine: erledigte zuerst weglassen
    while len(items) > max_items and any(i["done"] for i in items):
        items.remove(next(i for i in items if i["done"]))
    hidden = max(0, len(items) - max_items)
    items = items[:max_items]
    return {"today": items, "hidden": hidden, "allday": allday[:2],
            "birthday": birthdays[0] if birthdays else "",
            "tomorrow": tomorrow[0] if tomorrow else "", "demo": False}


# ---------------------------------------------------------------- Müll
BINS = [  # (Anzeigename, Suchbegriffe)
    ("Papier", ["papier", "blaue", "pappe"]),
    ("Gelber Sack", ["gelb", "wertstoff", "verpackung"]),
    ("Restmüll", ["rest", "graue", "schwarze"]),
    ("Bio", ["bio", "braune", "grün"]),
]


def _bin_name(title):
    low = title.lower()
    for name, keys in BINS:
        if any(k in low for k in keys):
            return name
    return None


def summarize_waste(pickups, t):
    """pickups: Liste (date, Name). Ergebnis für beide Displays."""
    nxt = {}
    for d, name in sorted(pickups):
        if d >= t.date() and name not in nxt:
            # Am Abholtag nach 12 Uhr gilt die Abholung als erledigt
            if d == t.date() and t.hour >= 12:
                continue
            nxt[name] = d
    tomorrow = t.date() + timedelta(days=1)
    bins = []
    for name, _ in BINS:
        if name not in nxt:
            continue
        d = nxt[name]
        if d == tomorrow and t.hour >= 12:
            bins.append({"n": name, "d": "heute Abend raus", "hot": True, "date": d})
        elif d == tomorrow:
            bins.append({"n": name, "d": "morgen Abholung", "hot": True, "date": d})
        elif d == t.date():
            bins.append({"n": name, "d": "heute Abholung", "hot": True, "date": d})
        else:
            bins.append({"n": name, "d": kurzdatum(d), "hot": False, "date": d})
    bins.sort(key=lambda b: b["date"])
    hot = [b for b in bins if b["hot"]]
    rest = [b for b in bins if not b["hot"]]
    door = None
    if hot:
        b = hot[0]
        door = {
            "badge": "HEUTE ABEND" if b["d"] == "heute Abend raus" else ("HEUTE" if b["date"] == t.date() else "MORGEN"),
            "head": "Bitte rausstellen" if b["date"] != t.date() else "Wird heute abgeholt",
            "main": " + ".join(x["n"] for x in hot if x["date"] == b["date"]),
            "sub1": f"Abholung {kurzdatum(b['date'])}",
            "sub2": f"Danach: {rest[0]['n']} {rest[0]['d']}" if rest else "",
        }
    elif rest:
        b = rest[0]
        door = {"badge": "", "head": "Nächste Abholung", "main": b["n"], "sub1": b["d"],
                "sub2": f"Danach: {rest[1]['n']} {rest[1]['d']}" if len(rest) > 1 else ""}
    # Küche: nur Abholungen der laufenden Kalenderwoche (Montag bis Sonntag)
    week = [b for b in bins if b["date"].isocalendar()[:2] == t.date().isocalendar()[:2]]
    return {"bins": bins[:4], "week": week, "door": door}


def demo_waste():
    t = now()
    td = t.date()
    pickups = [(td + timedelta(1), "Papier"), (td + timedelta(7), "Gelber Sack"),
               (td + timedelta(4), "Restmüll"), (td + timedelta(10), "Bio")]
    d = summarize_waste(pickups, t.replace(hour=max(t.hour, 18)) if env("DEMO_ABEND") else t)
    d["demo"] = True
    return d


def fetch_waste():
    url, ctrace = env("WASTE_ICS_URL"), ctrace_params()
    if not url and not ctrace:
        return demo_waste()
    t = now()
    day0 = datetime.combine(t.date(), time.min, TZ)
    try:
        cals = [_load(url)] if url else _load_ctrace(ctrace)
        evs = [e for cal in cals for e in _events(cal, day0, day0 + timedelta(days=45))]
    except Exception as e:  # noqa: BLE001
        print("Müll: Abruf fehlgeschlagen, nutze Demodaten:", e)
        return demo_waste()
    pickups = []
    for e in evs:
        if _ignoriert(e["title"]):
            continue
        name = _bin_name(e["title"])
        if name:
            d = e["start"] if e["allday"] else e["start"].date()
            pickups.append((d, name))
    d = summarize_waste(pickups, t)
    d["demo"] = False
    return d
