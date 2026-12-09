import os
from datetime import date, datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo(os.environ.get("ZEITZONE", "Europe/Berlin"))

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WT_KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
          "August", "September", "Oktober", "November", "Dezember"]


def now() -> datetime:
    fake = os.environ.get("JETZT")  # z. B. "2026-12-07T06:45" zum Testen
    if fake:
        return datetime.fromisoformat(fake).replace(tzinfo=TZ)
    return datetime.now(TZ)


def env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def kurzdatum(d: date) -> str:
    return f"{WT_KURZ[d.weekday()]} {d.day}.{d.month}."


def ct(v: float) -> str:
    return f"{v:.1f}".replace(".", ",")
