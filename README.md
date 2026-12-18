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

**Abfallkalender mit C-Trace** (z. B. AWB Landkreis Augsburg): Dort gibt es keinen dauerhaften
iCal-Link, der exportierte Link läuft nach kurzer Zeit ab. Statt `WASTE_ICS_URL` diese Secrets setzen,
genau so geschrieben wie im Abfuhrkalender auf der Website:

| Secret | Beispiel | Pflicht |
|---|---|---|
| `MUELL_ORT` | `Königsbrunn` | ja |
| `MUELL_STRASSE` | `Marktplatz` | ja |
| `MUELL_HAUSNR` | `7` | ja |
| `MUELL_GEMEINDE` | (nur falls abweichend vom Ort) | nein |
| `MUELL_ORTSTEIL` | (nur falls der Kalender danach fragt) | nein |

Termine für Container (Mehrfamilienhäuser) und Vereinssammlungen werden ausgelassen.
Wer Container statt Tonnen hat: Variable `MUELL_IGNORIEREN` z. B. auf `tonne 2w,vereine` setzen
(kommagetrennte Wortteile; leer = Standard `container,vereine`).
Anderer C-Trace-Betrieb als Landkreis Augsburg: Variable `MUELL_DIENST` (z. B. `bremenabfallkalender`).
Ist `WASTE_ICS_URL` gesetzt, hat sie Vorrang.
Erkannt werden Papier, Gelber Sack/Wertstoff, Restmüll und Bio anhand des Termintitels.
Ab 12 Uhr am Vortag steht auf der Haustür „HEUTE ABEND“ in Rot.

### 7. Displaygröße (nur falls nötig)

Ist das 7,5″ ein älteres Modell mit 640×384, Variable `KUECHE_GROESSE` = `640x384` setzen.
Das Layout wird dann passend verkleinert.

## Am Access Point eintragen

In der Weboberfläche des Access Points beim jeweiligen Schild den Inhalt **„Image URL“** wählen,
die Bildadresse eintragen und als Intervall `-30` setzen (negativ = immer zur vollen und halben Stunde;
`30` = alle 30 Minuten ab jetzt; Minimum 3 Minuten).
Der Access Point holt das JPEG ab und schickt es per Funk ans Schild. Hat sich das Bild seit dem letzten
Abruf nicht geändert, antwortet GitHub Pages mit „304“ und das Schild wird nicht neu gezeichnet (schont den Akku).

Wichtig: Die Bildgröße muss **exakt** der Auflösung des Schilds entsprechen. Die Auflösung steht in der
Weboberfläche des Access Points beim Schild (Tagtyp). Typische Werte laut OpenEPaperLink:

| Schild | Tagtyp | Auflösung |
|---|---|---|
| Solum M3 7,5″ s/w/rot | `M3 7.5"` | 800×480 (Standard) |
| Solum M2 7,5″ (älter) | `M2 7.4"` / `Opticon 7.5"` | 640×384 → Variable `KUECHE_GROESSE` = `640x384` |
| 3,5″ s/w/rot (Hanshow) | `HS BWR 3.5"` | 384×184 (Standard) |

Weicht ein Schild ab, die passende Variable (`KUECHE_GROESSE`, `HAUSTUER_GROESSE`, `WASCHKUECHE_GROESSE`) setzen.

## Wann wird aktualisiert?

Geplant ist tagsüber alle 30 Minuten (siehe `.github/workflows/bilder.yml`).

### Nur bei echten Änderungen

Die Bilder enthalten bewusst keine Uhrzeit. So ist ein Bild nur dann anders, wenn sich der Inhalt ändert
(Termin vorbei, neuer Strompreis, anderes Wetter). Der Lauf vergleicht die neuen Bilder mit den veröffentlichten
und veröffentlicht nur, wenn sich mindestens eins geändert hat. Zusätzlich prüft der Access Point selbst, ob das
Bild für ein Schild gleich geblieben ist, und schickt es dann nicht noch einmal. Das schont die Batterien.

### Nachtruhe

Zwischen **22 und 6 Uhr** (deutsche Zeit) werden keine neuen Bilder veröffentlicht. Läufe in dieser Zeit
(Zeitplan, cron-job.org) enden sofort, die Bilder auf GitHub Pages bleiben gleich, der Access Point bekommt
„304“ und kein Schild zeichnet neu. Der erste Lauf ab 6 Uhr bringt wieder aktuelle Bilder.

- Zeitfenster ändern: *Settings → Secrets and variables → Actions → Variables* → `NACHTRUHE_VON` und
  `NACHTRUHE_BIS` (volle Stunden, z. B. `21` und `7`). Gleicher Wert bei beiden schaltet die Nachtruhe aus.
- Nachts trotzdem aktualisieren: *Actions → Bilder erzeugen → Run workflow* → Haken bei
  „Auch während der Nachtruhe neue Bilder veröffentlichen“.
- Noch mehr Batterie sparen: In der Weboberfläche des Access Points unter **AP config** bei
  **„No updates between“** dieselben Uhrzeiten eintragen (und die Zeitzone prüfen). Dann fragen die
  Schilder nachts gar nicht erst nach, sondern schlafen bis zum Morgen.
**In der Praxis startet GitHub geplante Läufe oft nur alle paar Stunden** (im Dezember 2026 waren es
3 bis 5 Läufe pro Tag statt 36). Für eine verlässliche Tagesansicht deshalb einen externen Auslöser einrichten:

### Verlässlich aktualisieren (empfohlen)

1. GitHub → Profilbild → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
   Name `bilder-ausloeser`, Ablauf 1 Jahr, *Repository access*: **Only select repositories** → `eink-dashboard`,
   *Permissions* → **Actions: Read and write** (sonst nichts). Token kopieren.
2. Kostenloses Konto bei <https://cron-job.org> anlegen → **Create cronjob**:
   - URL: `https://api.github.com/repos/<github-name>/eink-dashboard/actions/workflows/bilder.yml/dispatches`
   - Zeitplan: alle 30 Minuten (z. B. Minute 5 und 35); nachts darf er weiterlaufen, die Nachtruhe greift trotzdem
   - *Advanced*: Methode **POST**, Header `Authorization: Bearer <Token>`, `Accept: application/vnd.github+json`,
     Body `{"ref":"main"}`
3. **Test run** → erwartete Antwort **204**. Unter *Actions* erscheint ein Lauf „workflow_dispatch“.

Die Zeitpläne in der Workflow-Datei bleiben als Rückfallebene aktiv.
Von Hand: **Actions → Bilder erzeugen → Run workflow**.

Welche Quellen echte Daten liefern, steht nach jedem Lauf in der Zusammenfassung des Laufs („Datenquellen“).

## Lokal testen

```
pip install -r requirements.txt pytest
python -m playwright install chromium
python render.py out
python -m pytest -q        # Tests mit nachgebauten Antworten von Tibber, Open-Meteo und iCal
```

Mit `JETZT=2026-12-07T18:30` lässt sich eine andere Uhrzeit simulieren.

## Aufbau

- `render.py` sammelt die Daten, füllt die HTML-Vorlagen und rechnet das Ergebnis auf exakt drei Farben herunter.
- `sources/` holt Wetter, Tibber-Preise, Kalender und Müllkalender. Fällt eine Quelle aus, kommen Demodaten.
- `templates/` enthält das Layout der drei Schilder (HTML/CSS, Schrift Barlow Semi Condensed, OFL-Lizenz).
