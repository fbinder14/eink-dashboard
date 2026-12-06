"""Zeichenhilfen: echte 3-Farb-Palette (Weiß/Schwarz/Rot), kein Antialiasing."""
from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WEISS, SCHWARZ, ROT = 0, 1, 2
_PALETTE = [255, 255, 255, 0, 0, 0, 255, 0, 0]
_FONTS = Path(__file__).resolve().parent.parent / "fonts"

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WOCHENTAGE_KURZ = ["Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So."]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]


def zahl(wert: float, stellen: int = 1) -> str:
    """Deutsche Zahl mit Komma als Dezimaltrennzeichen."""
    return f"{wert:.{stellen}f}".replace(".", ",")


@lru_cache(maxsize=None)
def schrift(groesse: int, fett: bool = False) -> ImageFont.FreeTypeFont:
    datei = "DejaVuSans-Bold.ttf" if fett else "DejaVuSans.ttf"
    return ImageFont.truetype(str(_FONTS / datei), max(6, int(groesse)))


class Leinwand:
    """Zeichenfläche in logischer Ausrichtung; Ausgabe exakt breite x hoehe."""

    def __init__(self, breite: int, hoehe: int, drehung: int = 0):
        self.phys = (int(breite), int(hoehe))
        self.drehung = int(drehung) % 360
        if self.drehung not in (0, 90, 180, 270):
            raise ValueError("drehung muss 0, 90, 180 oder 270 sein")
        self.w, self.h = self.phys[::-1] if self.drehung in (90, 270) else self.phys
        self.img = Image.new("P", (self.w, self.h), WEISS)
        self.img.putpalette(_PALETTE)
        self.d = ImageDraw.Draw(self.img)
        self.d.fontmode = "1"  # 1-Bit-Schrift: kein Antialiasing, kein Dithering

    # -- Text ---------------------------------------------------------------
    def breite(self, text: str, groesse: int, fett: bool = False) -> int:
        return int(self.d.textlength(text, font=schrift(groesse, fett)))

    def kuerzen(self, text: str, max_breite: int, groesse: int, fett: bool = False) -> str:
        if self.breite(text, groesse, fett) <= max_breite:
            return text
        while text and self.breite(text.rstrip() + "…", groesse, fett) > max_breite:
            text = text[:-1]
        return text.rstrip() + "…" if text else ""

    def text(self, x: float, y: float, text: str, groesse: int, *, fett: bool = False,
             farbe: int = SCHWARZ, anker: str = "la", max_breite: int | None = None) -> int:
        """Zeichnet Text, gibt die Textbreite zurück. anker wie in Pillow (la, ra, ma, ls ...)."""
        if max_breite is not None:
            text = self.kuerzen(text, max_breite, groesse, fett)
        self.d.text((int(x), int(y)), text, font=schrift(groesse, fett), fill=farbe, anchor=anker)
        return self.breite(text, groesse, fett)

    # -- Formen -------------------------------------------------------------
    def rechteck(self, x0, y0, x1, y1, *, fuellung=None, rand=None, staerke=1):
        if x1 < x0 or y1 < y0:
            return
        self.d.rectangle((int(x0), int(y0), int(x1), int(y1)), fill=fuellung, outline=rand, width=staerke)

    def linie(self, x0, y0, x1, y1, farbe=SCHWARZ, staerke=1):
        self.d.line((int(x0), int(y0), int(x1), int(y1)), fill=farbe, width=staerke)

    def marke(self, x: float, y: float, kuerzel: str, groesse: int, farbe: int) -> int:
        """Kleines gefülltes Kästchen mit Kürzel (Personen-Marke). Gibt die Breite zurück."""
        b = max(self.breite(kuerzel, groesse, True) + groesse // 2, int(groesse * 1.35))
        h = int(groesse * 1.35)
        self.rechteck(x, y, x + b, y + h, fuellung=farbe)
        self.text(x + b / 2 + 1, y + h / 2, kuerzel, groesse, fett=True, farbe=WEISS, anker="mm")
        return b

    # -- Ausgabe ------------------------------------------------------------
    def _fertig(self) -> Image.Image:
        img = self.img
        if self.drehung == 90:
            img = img.transpose(Image.Transpose.ROTATE_270)
        elif self.drehung == 180:
            img = img.transpose(Image.Transpose.ROTATE_180)
        elif self.drehung == 270:
            img = img.transpose(Image.Transpose.ROTATE_90)
        assert img.size == self.phys, (img.size, self.phys)
        return img

    def jpeg(self, qualitaet: int = 100) -> bytes:
        """Baseline-JPEG, 24 Bit RGB, 4:4:4, maximale Qualität (OpenEPaperLink-Vorgabe)."""
        puffer = io.BytesIO()
        self._fertig().convert("RGB").save(
            puffer, "JPEG", quality=int(qualitaet), subsampling=0, progressive=False, optimize=False)
        return puffer.getvalue()

    def png(self) -> bytes:
        puffer = io.BytesIO()
        self._fertig().save(puffer, "PNG")
        return puffer.getvalue()


def hinweiskarte(cfg: dict, titel: str, zeilen: list[str]) -> Leinwand:
    """Ersatzbild, wenn es für ein Display noch gar keine Daten gibt."""
    lw = Leinwand(cfg["breite"], cfg["hoehe"], cfg.get("drehung", 0))
    u = lw.h / 184 if lw.h < 300 else lw.h / 480 * 2.2
    lw.rechteck(0, 0, lw.w - 1, lw.h - 1, rand=SCHWARZ, staerke=2)
    lw.text(lw.w / 2, lw.h * 0.22, titel, int(20 * u), fett=True, anker="ma", max_breite=lw.w - 16)
    y = lw.h * 0.48
    for z in zeilen:
        lw.text(lw.w / 2, y, z, int(12 * u), farbe=ROT, anker="ma", max_breite=lw.w - 16)
        y += 17 * u
    return lw
