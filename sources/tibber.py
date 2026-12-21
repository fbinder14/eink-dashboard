"""Strompreise von Tibber (Secret TIBBER_TOKEN)."""
from datetime import datetime

import requests

from .util import ct, env, now

QUERY = """{ viewer { homes { currentSubscription { priceInfo {
  current { total level startsAt }
  today { total startsAt }
  tomorrow { total startsAt }
} } } } }"""

LEVEL = {"VERY_CHEAP": "sehr günstig", "CHEAP": "günstig", "NORMAL": "normal",
         "EXPENSIVE": "teuer", "VERY_EXPENSIVE": "sehr teuer"}


def _window(prices, start, length, best=min, day_only=False):
    """Bestes zusammenhängendes Fenster (Stunden) ab start, gibt (Stunde, Mittelpreis).
    day_only: nur Startzeiten zwischen 6 und 21 Uhr (niemand wäscht um 2 Uhr nachts)."""
    cands = []
    for h in range(start, len(prices) - length + 1):
        if day_only and not 6 <= h % 24 <= 21 and h != start:
            continue
        cands.append((sum(prices[h:h + length]) / length, h))
    if not cands:
        return None, None
    avg, h = best(cands)
    return h, avg


def analyse(prices, hour, level=None, morgen_ab=13):
    """prices: Liste ct/kWh je Stunde ab 0 Uhr heute (24 oder 48 Werte)."""
    cur = prices[hour]
    today = prices[:24]
    cheap_h, cheap_avg = _window(today, 0, 2, min)
    exp_h, _ = _window(today, 0, 3, max)
    # Empfehlung Waschküche: günstigstes 3-Stunden-Fenster tagsüber in den nächsten 24 Stunden
    horizon = prices[: min(len(prices), hour + 24)]
    wash_h, wash_avg = _window(horizon, hour, 3, min, day_only=True)
    now_avg = sum(prices[hour:hour + 3]) / len(prices[hour:hour + 3])
    if wash_h is None or wash_h == hour or now_avg - wash_avg < 2.0:
        rec, rec_sub = "Jetzt ist gut", f"die nächsten Stunden um {ct(now_avg)} ct"
    else:
        tag = "" if wash_h < 24 else "morgen "
        rec = f"Besser {tag}ab {wash_h % 24} Uhr"
        rec_sub = f"dann {ct(wash_avg)} ct, also {ct(now_avg - wash_avg)} ct/kWh günstiger"
    if level is None:
        avg = sum(today) / len(today)
        level = "teuer" if cur > avg * 1.15 else "günstig" if cur < avg * 0.85 else "normal"
    lo = min(today) - 2
    hi = max(today) + 2
    bars = []
    for i, v in enumerate(today):
        kind = ""
        if i == hour:
            kind = "c"
        elif cheap_h is not None and cheap_h <= i < cheap_h + 2:
            kind = "g"
        elif exp_h is not None and exp_h <= i < exp_h + 3:
            kind = "x"
        bars.append({"h": max(4, round((v - lo) / (hi - lo) * 100)), "k": kind})
    # Ab 13 Uhr (Tibber veröffentlicht dann die Preise für morgen): Tiefstpreise des Folgetages
    morgen = None
    if hour >= morgen_ab and len(prices) >= 48:
        tm = prices[24:48]
        m_h, m_avg = _window(tm, 0, 2, min)
        tief = min(tm)
        morgen = {"fenster": f"{m_h}–{m_h + 2} Uhr", "schnitt": ct(m_avg),
                  "tief": ct(tief), "tief_h": tm.index(tief)}
    return {
        "now": ct(cur), "level": level, "morgen": morgen,
        "cheap": f"{cheap_h}–{cheap_h + 2} Uhr" if cheap_h is not None else "–",
        "expensive": f"{exp_h}–{exp_h + 3} Uhr" if exp_h is not None else "–",
        "bars": bars, "rec": rec, "rec_sub": rec_sub,
        # Tagesspanne (Stundenmittel) für die Haustür
        "min": ct(min(today)), "min_h": today.index(min(today)),
        "max": ct(max(today)), "max_h": today.index(max(today)),
        "teuer": level in ("teuer", "sehr teuer"),
    }


def _morgen_ab():
    """Variable TIBBER_MORGEN_AB: ab dieser vollen Stunde die Preise für morgen zeigen (Standard 13)."""
    try:
        return int(env("TIBBER_MORGEN_AB") or 13)
    except ValueError:
        return 13


def demo():
    pr = [24.1, 23.6, 23.2, 23.0, 23.4, 25.9, 28.4, 33.8, 35.2, 32.0, 29.1, 26.4,
          24.0, 22.3, 21.9, 22.6, 27.5, 34.9, 38.6, 36.1, 31.2, 28.0, 26.3, 25.1]
    morgen = [p - 3.5 if 11 <= i <= 15 else p + 1.0 for i, p in enumerate(pr)]
    d = analyse(pr + morgen, now().hour, morgen_ab=_morgen_ab())
    d["demo"] = True
    return d


def fetch():
    token = env("TIBBER_TOKEN")
    if not token:
        return demo()
    try:
        r = requests.post("https://api.tibber.com/v1-beta/gql", timeout=20,
                          headers={"Authorization": f"Bearer {token}"}, json={"query": QUERY})
        r.raise_for_status()
        homes = r.json()["data"]["viewer"]["homes"]
        home_idx = int(env("TIBBER_HOME") or 0)
        pi = homes[home_idx]["currentSubscription"]["priceInfo"]
    except Exception as e:  # noqa: BLE001
        print("Tibber: Abruf fehlgeschlagen, nutze Demodaten:", e)
        return demo()

    def hourly(entries):
        # Tibber liefert stündlich (oder viertelstündlich): auf Stunden mitteln
        buckets = {}
        for e in entries:
            h = datetime.fromisoformat(e["startsAt"]).hour
            buckets.setdefault(h, []).append(e["total"] * 100)
        return [sum(buckets[h]) / len(buckets[h]) for h in sorted(buckets)]

    prices = hourly(pi["today"]) + hourly(pi["tomorrow"] or [])
    if len(prices) < 24:
        return demo()
    t = now()
    d = analyse(prices, t.hour, LEVEL.get(pi["current"]["level"]), morgen_ab=_morgen_ab())
    d["now"] = ct(pi["current"]["total"] * 100)
    d["demo"] = False
    return d
