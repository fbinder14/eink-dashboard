# eink-dashboard

E-Ink-Dashboard für OpenEPaperLink: Kalender, Wetter, Tibber und Müllabfuhr per GitHub Action.

Dieses Repo erzeugt per GitHub Actions regelmäßig drei Bilder für die OpenEPaperLink-Schilder
(Schwarz/Weiß/Rot) und stellt sie über GitHub Pages bereit:

| Schild | Datei | Größe | Inhalt |
|---|---|---|---|
| 7,5″ Küche | `kueche.jpg` | 800×480 | Termine (Google Kalender), Wetter, Strompreis (Tibber), Müllabfuhr |
| 3,5″ Haustür | `haustuer.jpg` | 384×184 | Schultage 6:50–7:20: Straßenbahn-Abfahrten + Mütze/Schirm; sonst Müll + Wetter, ab 18 Uhr Müll für morgen bzw. Wetter morgen früh |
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

### 7. Haustür: Schulweg mit Straßenbahn

Das Haustür-Schild hat drei Modi:

| Modus | Wann | Inhalt |
|---|---|---|
| Schulweg | Schultage 6:50–7:20 Uhr | Nächste Abfahrten der Linie 6 ab Stadtbergen mit Echtzeit (Verspätung/Ausfall in Rot), unten Kleidungshinweis („Mütze + Handschuhe!“, „Schirm!“) und Temperatur, oben „Stand“-Uhrzeit |
| Tag | sonst | Links Wetter, rechts Müll (rot nur, wenn etwas zu tun ist), unten Regenhinweis |
| Abend | ab 18 Uhr | Müll fürs Rausstellen groß in Rot; ist morgen keine Abholung, das Wetter für morgen früh 7 Uhr mit Kleidungshinweis |

**Schultage** = Montag bis Freitag ohne bayerische Feiertage, Buß- und Bettag und Schulferien.
Die Ferien kommen von [OpenHolidays](https://openholidaysapi.org) (Rückfallebene: Tabelle in `sources/schultag.py`).
Weitere schulfreie Tage der eigenen Schule (bewegliche Ferientage): Variable `SCHULFREI`, z. B. `2027-01-11,2027-05-07`.

**Abfahrten** kommen ohne Anmeldung aus der Fahrplanauskunft Bayern (EFA, `bahnland-bayern.de`).
Alles über Variablen einstellbar (keine Secrets nötig):

| Variable | Standard | Bedeutung |
|---|---|---|
| `SCHULWEG_VON` / `SCHULWEG_BIS` | `6:50` / `7:20` | Zeitfenster des Schulweg-Modus |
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
   Ein Lauf dauert etwa 2 bis 3 Minuten, daher beginnen die Läufe vor 6:50. Der Lauf um 7:23 schaltet zurück
   auf den Tagesmodus. In den Ferien laufen sie auch, ändern dann aber nichts.
2. **Access Point**: beim Haustür-Schild das Intervall von `-30` auf **`3`** (Minimum) stellen. Das kostet kaum
   Batterie, denn das Schild zeichnet nur neu, wenn sich das Bild geändert hat (außerhalb des Fensters selten).

### 8. Displaygröße (nur falls nötig)

Ist das 7,5″ ein älteres Modell mit 640×384, Variable `KUECHE_GROESSE` = `640x384` setzen.
Das Layout wird dann passend verkleinert.

### 9. Küche: Stundenpläne (zweite Ansicht)

Zusätzlich zu `kueche.jpg` entsteht immer `kueche-stundenplan.jpg` (800×480): die Stundenpläne von zwei
Personen nebeneinander, mit gemeinsamem Zeitraster. Bis 13 Uhr steht dort der heutige Tag, ab 13 Uhr
(und am Wochenende, an Feiertagen und in den Ferien) der nächste Schultag. Pro Person steht oben, wann
der Schultag beginnt und endet; Freistunden stehen als „frei“ da, ausgefallene Stunden (iCal `STATUS:CANCELLED`,
z. B. aus WebUntis) rot durchgestrichen, ganztägige Einträge (z. B. „Wandertag“) rot unter dem Namen.

Secret `STUNDENPLAN_ICS_URLS`: zwei iCal-Adressen, eine pro Zeile, jeweils mit Namen davor:

```
Franz|https://…/stundenplan-franz.ics
Raphaela|https://…/stundenplan-raphaela.ics
```

Jeder Termin im Kalender ist eine Stunde: Titel (z. B. „BwR 7b“) groß, Ort (Raum) klein rechts daneben.

| Variable | Standard | Bedeutung |
|---|---|---|
| `STUNDENPLAN_WECHSEL` | `13:00` | ab dieser Uhrzeit zeigt die Ansicht den nächsten Schultag |
| `KUECHE_STUNDENPLAN_ZEITEN` | – | Zeitfenster, in denen `kueche.jpg` statt der Hauptansicht die Stundenpläne zeigt, z. B. `6:00-7:30,13:00-15:00` (nur, wenn heute oder morgen Schule ist) |

Zum Umschalten per Hand am Access Point beim Küchen-Schild die Image URL von `kueche.jpg` auf
`kueche-stundenplan.jpg` ändern (und zurück).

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

Mit `JETZT=2026-12-07T18:30` lässt sich eine andere Uhrzeit simulieren, mit `HAUSTUER_MODUS=schulweg` (bzw. `tag`, `abend`)
ein Modus erzwingen und mit `TRAM_DEMO=1` Beispiel-Abfahrten statt der echten verwenden.

## Aufbau

- `render.py` sammelt die Daten, füllt die HTML-Vorlagen und rechnet das Ergebnis auf exakt drei Farben herunter.
- `sources/` holt Wetter, Tibber-Preise, Kalender, Müllkalender, Straßenbahn-Abfahrten und Schultage. Fällt eine Quelle aus, kommen Demodaten.
- `templates/` enthält das Layout der drei Schilder (HTML/CSS, Schrift Barlow Semi Condensed, OFL-Lizenz).
