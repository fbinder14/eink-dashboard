"""Wetter von Open-Meteo (kostenlos, ohne Schlüssel)."""
import requests

from .util import env, now

# WMO-Wettercode -> (Symbol, Beschreibung)
CODES = {
    0: ("sun", "sonnig"), 1: ("sun", "überwiegend sonnig"), 2: ("partly", "teils bewölkt"),
    3: ("cloud", "bewölkt"), 45: ("fog", "Nebel"), 48: ("fog", "Reifnebel"),
    51: ("rain", "Nieselregen"), 53: ("rain", "Nieselregen"), 55: ("rain", "Nieselregen"),
    56: ("rain", "gefrierender Niesel"), 57: ("rain", "gefrierender Niesel"),
    61: ("rain", "leichter Regen"), 63: ("rain", "Regen"), 65: ("rain", "starker Regen"),
    66: ("rain", "Eisregen"), 67: ("rain", "Eisregen"),
    71: ("snow", "leichter Schnee"), 73: ("snow", "Schnee"), 75: ("snow", "starker Schnee"),
    77: ("snow", "Schneegriesel"), 80: ("rain", "Regenschauer"), 81: ("rain", "Regenschauer"),
    82: ("rain", "heftige Schauer"), 85: ("snow", "Schneeschauer"), 86: ("snow", "Schneeschauer"),
    95: ("storm", "Gewitter"), 96: ("storm", "Gewitter mit Hagel"), 99: ("storm", "Gewitter mit Hagel"),
}
RICHTUNG = ["Nord", "Nordost", "Ost", "Südost", "Süd", "Südwest", "West", "Nordwest"]


def _deg(v):
    return f"{round(v)}°".replace("-", "−")


def demo():
    return {
        "ort": env("ORT") or "Musterstadt", "temp": "2°", "icon": "partly",
        "hilo": "5° / −1°", "desc": "bewölkt", "wind": "Wind 12 km/h aus West",
        "hours": [("7", "1°", "0 %"), ("10", "3°", "0 %"), ("13", "5°", "10 %"),
                  ("16", "4°", "40 %"), ("19", "3°", "60 %"), ("22", "0°", "30 %")],
        "warn": "Glätte möglich bis 9 Uhr", "rain_from": 15, "umbrella": True,
        "kurz": "Regen ab 15 Uhr", "demo": True,
    }


def fetch():
    lat, lon = env("BREITE"), env("LAENGE")
    if not (lat and lon):
        return demo()
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=20, params={
            "latitude": lat, "longitude": lon, "timezone": "Europe/Berlin", "forecast_days": 2,
            "current": "temperature_2m,weather_code,wind_speed_10m,wind_direction_10m",
            "hourly": "temperature_2m,precipitation_probability,weather_code",
            "daily": "temperature_2m_max,temperature_2m_min,weather_code",
        })
        r.raise_for_status()
        d = r.json()
    except Exception as e:  # noqa: BLE001
        print("Wetter: Abruf fehlgeschlagen, nutze Demodaten:", e)
        return demo()

    t = now()
    cur = d["current"]
    icon, desc = CODES.get(cur["weather_code"], ("cloud", "bewölkt"))
    hourly = d["hourly"]
    times = hourly["time"]
    # Index der aktuellen Stunde
    stamp = t.strftime("%Y-%m-%dT%H:00")
    i0 = times.index(stamp) if stamp in times else 0
    hours = []
    for k in range(6):
        i = i0 + 1 + k * 3
        if i >= len(times):
            break
        hours.append((str(int(times[i][11:13])), _deg(hourly["temperature_2m"][i]),
                      f"{hourly['precipitation_probability'][i] or 0} %"))

    # Regen in den nächsten 12 Stunden?
    rain_from = None
    for i in range(i0, min(i0 + 12, len(times))):
        if (hourly["precipitation_probability"][i] or 0) >= 50:
            rain_from = int(times[i][11:13])
            break
    # Glätte: Frost plus Niederschlag oder Frost am Morgen
    warn = ""
    temps_next = hourly["temperature_2m"][i0:i0 + 12]
    if min(temps_next) <= 1 and any((p or 0) >= 30 for p in hourly["precipitation_probability"][i0:i0 + 12]):
        warn = "Glätte möglich"
    elif cur["wind_speed_10m"] >= 50:
        warn = "Sturmböen möglich"
    elif rain_from is not None:
        warn = f"Regen ab {rain_from} Uhr"

    daily = d["daily"]
    wind_dir = RICHTUNG[round(cur["wind_direction_10m"] / 45) % 8]
    if rain_from is not None:
        kurz = "Regen jetzt" if rain_from == t.hour else f"Regen ab {rain_from} Uhr"
    else:
        kurz = CODES.get(daily["weather_code"][0], ("", desc))[1]
    return {
        "ort": env("ORT") or "", "temp": _deg(cur["temperature_2m"]), "icon": icon,
        "hilo": f"{_deg(daily['temperature_2m_max'][0])} / {_deg(daily['temperature_2m_min'][0])}",
        "desc": desc, "wind": f"Wind {round(cur['wind_speed_10m'])} km/h aus {wind_dir}",
        "hours": hours, "warn": warn, "rain_from": rain_from, "umbrella": rain_from is not None,
        "kurz": kurz, "demo": False,
    }
