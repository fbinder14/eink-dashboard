# eink-dashboard

E-Ink-Dashboard für OpenEPaperLink: Kalender, Wetter, Tibber und Müllabfuhr per GitHub Action.

Dieses Repo erzeugt per GitHub Actions regelmäßig drei Bilder für die OpenEPaperLink-Schilder
(Schwarz/Weiß/Rot) und stellt sie über GitHub Pages bereit:

| Schild | Datei | Größe | Inhalt |
|---|---|---|---|
| 7,5″ Küche | `kueche.jpg` | 800×480 | Termine (Google Kalender), Wetter, Strompreis (Tibber), Müllabfuhr |
| 3,5″ Haustür | `haustuer.jpg` | 384×184 | Welche Tonne raus muss, Temperatur, Schirm ja/nein |
| 3,5″ Waschküche | `waschkueche.jpg` | 384×184 | Strompreis jetzt und Empfehlung, wann sich Waschen lohnt |

Solange keine Zugangsdaten hinterlegt sind, laufen alle Bilder mit **Demodaten** (unten rechts steht dann „DEMO“).
Jede Quelle springt einzeln auf echte Daten um, sobald ihr Secret gesetzt ist.

## Einrichtung (einmalig)

Alle Einstellungen liegen unter **Settings → Secrets and variables → Actions**.
Secrets sind verschlüsselt und tauchen nie im Code oder im Log auf.

### 1. Geheimer Bildpfad (Pflicht)

Secret `BILD_PFAD`: eine lange Zufallsfolge, z. B. `k7Qm2xV9pLr4TzW8nB3s`.
Die Bilder liegen dann unter
`https://<github-name>.github.io/<repo-name>/<BILD_PFAD>/kueche.jpg` (ebenso `haustuer.jpg`, `waschkueche.jpg`).
Wer den Pfad nicht kennt, findet die Bilder nicht.

### 2. GitHub Pages einschalten

**Settings → Pages → Build and deployment → Source: „GitHub Actions“.**

### 3. Wetter

Secrets `BREITE` und `LAENGE` (Koordinaten, z. B. `48.137` und `11.575`; in Google Maps per Rechtsklick ablesbar).
Variable `ORT` (kein Secret): der Name, der auf dem Display steht.
Wetterdaten kommen kostenlos von Open-Meteo.

### 4. Google Kalender

In Google Kalender (Browser) → Einstellungen → gewünschter Kalender → „Kalender integrieren“ →
**„Privatadresse im iCal-Format“** kopieren.
Secret `GCAL_ICS_URLS`: eine Adresse pro Zeile. Optional mit Namen davor, der vor jeden Termin geschrieben wird:

```
https://calendar.google.com/calendar/ical/…/basic.ics
Lena|https://calendar.google.com/calendar/ical/…/basic.ics
```

Termine mit „Geburtstag“ im Titel erscheinen im roten Kasten, ganztägige Termine als „Heute: …“.

### 5. Tibber

Token unter <https://developer.tibber.com> → „Access Token“ erzeugen.
Secret `TIBBER_TOKEN`. Bei mehreren Häusern optional Secret `TIBBER_HOME` (0, 1, …).

### 6. Müllabfuhr

Die meisten Gemeinden bzw. Abfallwirtschaftsbetriebe bieten den Abfuhrkalender als iCal-Abo an
(Stichwort „ICS“, „Kalender abonnieren“). Secret `WASTE_ICS_URL` mit dieser Adresse.
Erkannt werden Papier, Gelber Sack/Wertstoff, Restmüll und Bio anhand des Termintitels.
Ab 12 Uhr am Vortag steht auf der Haustür „HEUTE ABEND“ in Rot.

### 7. Displaygröße (nur falls nötig)

Ist das 7,5″ ein älteres Modell mit 640×384, Variable `KUECHE_GROESSE` = `640x384` setzen.
Das Layout wird dann passend verkleinert.

## Am Access Point eintragen

In der Weboberfläche des Access Points beim jeweiligen Schild den Inhalt **„Image URL“** wählen,
die Bildadresse eintragen und als Intervall z. B. `30` (Minuten) setzen.
Der Access Point holt das JPEG ab und schickt es per Funk ans Schild.

## Wann wird aktualisiert?

Tagsüber alle 30 Minuten, nachts einmal (siehe `.github/workflows/bilder.yml`).
GitHub startet geplante Läufe manchmal ein paar Minuten später.
Von Hand: **Actions → Bilder erzeugen → Run workflow**.

## Lokal testen

```
pip install -r requirements.txt
python -m playwright install chromium
python render.py out
```

Mit `JETZT=2026-12-07T18:30` lässt sich eine andere Uhrzeit simulieren.

## Aufbau

- `render.py` sammelt die Daten, füllt die HTML-Vorlagen und rechnet das Ergebnis auf exakt drei Farben herunter.
- `sources/` holt Wetter, Tibber-Preise, Kalender und Müllkalender. Fällt eine Quelle aus, kommen Demodaten.
- `templates/` enthält das Layout der drei Schilder (HTML/CSS, Schrift Barlow Semi Condensed, OFL-Lizenz).
