# eink-dashboard

E-Ink-Dashboard für OpenEPaperLink: Kalender, Wetter, Tibber und Müllabfuhr per GitHub Action.

Dieses Repo erzeugt per GitHub Actions regelmäßig drei Bilder für die OpenEPaperLink-Schilder
(Schwarz/Weiß/Rot) und stellt sie über GitHub Pages bereit:

| Schild | Datei | Größe | Inhalt |
|---|---|---|---|
| 7,5″ Küche | `kueche.jpg` | 800×480 | Termine (Google Kalender), Wetter, Strompreis (Tibber), Müllabfuhr |
| 3,5″ Haustür | `haustuer.jpg` | 384×184 | Schultage 6:45–7:15: Straßenbahn-Abfahrten + Mütze/Schirm, 7:15–10:30: Fahrzeit zur Arbeit; sonst tagsüber Wetter + Strompreis; ab 18 Uhr bis 6:45 Müll bzw. Wetter für den Morgen |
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

Ab 13 Uhr zeigt das Küchen-Schild unter dem Strompreis-Diagramm statt der Legende die Tiefstpreise
von morgen: günstigstes Zwei-Stunden-Fenster und niedrigster Stundenpreis. Tibber veröffentlicht die
Preise für morgen gegen 13 Uhr; solange sie fehlen, bleibt die Legende. Andere Uhrzeit: Variable
`TIBBER_MORGEN_AB` (volle Stunde, z. B. `14`).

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

### 7. Haustür: Schulweg mit Straßenbahn

Das Haustür-Schild hat vier Modi:

| Modus | Wann | Inhalt |
|---|---|---|
| Schulweg | Schultage 6:45–7:15 Uhr | Nächste Abfahrt der Linie 6 ab Stadtbergen groß, die vier danach in zwei Spalten, mit Echtzeit (Verspätung in Rot, ausfallende Bahnen rot und durchgestrichen), unten Kleidungshinweis („Mütze + Handschuhe!“, „Schirm!“) und Temperatur, oben „Stand“-Uhrzeit |
| Arbeitsweg | Schultage 7:15–10:30 Uhr (sobald eingerichtet, siehe Abschnitt 8) | Fahrzeit mit dem Auto bei aktuellem Verkehr, Abweichung von der üblichen Zeit, deutlich länger = rot; unten Kleidungshinweis und Temperatur |
| Tag | 6:45 (bzw. 10:30) bis 18 Uhr | Links Wetter, rechts Tibber-Strompreis jetzt mit Minimum und Maximum des Tages, unten Regenhinweis |
| Abend | ab 18 Uhr bis 6:45 am nächsten Morgen | Müll fürs Rausstellen (bzw. am Abholtag „HEUTE“) groß in Rot; sonst das Wetter für den nächsten Morgen um 7 Uhr mit Kleidungshinweis, unten die nächste Abholung |

**Schultage** = Montag bis Freitag ohne bayerische Feiertage, Buß- und Bettag und Schulferien.
Die Ferien kommen von [OpenHolidays](https://openholidaysapi.org) (Rückfallebene: Tabelle in `sources/schultag.py`).
Weitere schulfreie Tage der eigenen Schule (bewegliche Ferientage): Variable `SCHULFREI`, z. B. `2027-01-11,2027-05-07`.

**Abfahrten** kommen ohne Anmeldung aus der Fahrplanauskunft Bayern (EFA, `bahnland-bayern.de`).
Alles über Variablen einstellbar (keine Secrets nötig):

| Variable | Standard | Bedeutung |
|---|---|---|
| `SCHULWEG_VON` / `SCHULWEG_BIS` | `6:45` / `7:15` | Zeitfenster des Schulweg-Modus |
| `ABEND_AB` | `18:00` | Beginn des Abendmodus |
| `TRAM_HALTESTELLE` | `Stadtbergen` | Name für die Haltestellensuche (das Log zeigt, welche gefunden wurde) |
| `TRAM_HALT_ID` | – | genaue Haltestellen-ID, falls die Suche die falsche findet |
| `TRAM_LINIE` | `6` | Liniennummer |
| `TRAM_RICHTUNG` | `Hauptbahnhof` | Text auf dem Schild |
| `TRAM_ZIEL` | – | nur Fahrten mit diesem Ziel (Endhaltestelle: nicht nötig) |
| `TRAM_FUSSWEG` | `1` | Bahnen, die früher als in so vielen Minuten fahren, werden ausgelassen |
| `MUETZE_AB` / `HANDSCHUHE_AB` | `5` / `0` | Temperaturgrenzen in °C |

Die Abfahrtszeiten stehen als Uhrzeit da (nicht „in 5 min“), weil zwischen Erzeugen und Anzeigen
einige Minuten liegen können. Die „Stand“-Uhrzeit oben zeigt, wie frisch die Daten sind.
Sind keine Abfahrten abrufbar, steht das in Rot da, es werden nie erfundene Zeiten angezeigt.

**Damit sich das Schild im Schulweg-Fenster wirklich alle paar Minuten erneuert**, braucht es zwei Einstellungen:

1. **cron-job.org**: zusätzlich zum 30-Minuten-Auslöser zwei weitere Cronjobs mit derselben URL und denselben
   Headern wie unten unter „Verlässlich aktualisieren“, nur montags bis freitags:
   - „Schulweg 1“: Stunde 6, Minuten 44, 47, 50, 53, 56, 59
   - „Schulweg 2“: Stunde 7, Minuten 2, 5, 8, 11, 14, 17, 20, 23
   Ein Lauf dauert etwa 2 bis 3 Minuten, daher beginnen die Läufe vor 6:45. Der Lauf um 7:14 schaltet auf
   die Fahrzeit zur Arbeit um. In den Ferien laufen sie auch, ändern dann aber nichts.
2. **Access Point**: beim Haustür-Schild das Intervall von `-30` auf **`3`** (Minimum) stellen. Das kostet kaum
   Batterie, denn das Schild zeichnet nur neu, wenn sich das Bild geändert hat (außerhalb des Fensters selten).

### 8. Haustür: Fahrzeit zur Arbeit (TomTom)

1. Kostenloses Konto auf <https://developer.tomtom.com> anlegen (keine Kreditkarte nötig) und den API-Schlüssel kopieren.
   Frei sind laut [Preisliste](https://docs.tomtom.com/pricing) 20.000 Routenabfragen im Monat, gebraucht werden rund 1.000.
2. Drei **Secrets** anlegen (nicht als Variable, das Repo ist öffentlich):

| Secret | Inhalt |
|---|---|
| `TOMTOM_KEY` | der API-Schlüssel |
| `ARBEIT_START` | Koordinaten der Abfahrt, z. B. `48.1234, 10.1234` (Google Maps: Rechtsklick auf den Ort, Zahlen anklicken = kopiert) |
| `ARBEIT_ZIEL` | Koordinaten der Arbeit, gleiches Format |

3. **cron-job.org**: ein weiterer Cronjob „Arbeitsweg“ mit derselben URL und denselben Headern wie unten unter
   „Verlässlich aktualisieren“, Zeitplan montags bis freitags alle 5 Minuten von 7 bis 10 Uhr (Crontab `*/5 7-10 * * 1-5`).

Bis alle drei Secrets gesetzt sind, bleibt ab 7:15 Uhr der Tagesmodus. Zum Testen:
*Actions → Bilder erzeugen → Run workflow* → Haustür-Ansicht `arbeit`.

| Variable (optional) | Standard | Bedeutung |
|---|---|---|
| `ARBEIT_BIS` | `10:30` | Ende der Anzeige (Beginn = `SCHULWEG_BIS`) |
| `ARBEIT_NORMAL` | `17` | übliche Fahrzeit in Minuten |
| `ARBEIT_ROT_AB` | `5` | ab so vielen Minuten mehr als üblich wird die Anzeige rot |

### 9. Displaygröße (nur falls nötig)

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

Mit `JETZT=2026-12-07T18:30` lässt sich eine andere Uhrzeit simulieren, mit `HAUSTUER_MODUS=schulweg` (bzw. `arbeit`, `tag`, `abend`)
ein Modus erzwingen und mit `TRAM_DEMO=1` Beispiel-Abfahrten statt der echten, mit `ARBEIT_DEMO=26` eine Beispiel-Fahrzeit verwenden.

## Aufbau

- `render.py` sammelt die Daten, füllt die HTML-Vorlagen und rechnet das Ergebnis auf exakt drei Farben herunter.
- `sources/` holt Wetter, Tibber-Preise, Kalender, Müllkalender, Straßenbahn-Abfahrten und Schultage. Fällt eine Quelle aus, kommen Demodaten.
- `templates/` enthält das Layout der drei Schilder (HTML/CSS, Schrift Barlow Semi Condensed, OFL-Lizenz).
