# E-Ink-Dashboard

Drei E-Ink-Preisschilder (Solum M3 mit [OpenEPaperLink](https://github.com/OpenEPaperLink/OpenEPaperLink)) als Dashboard – ohne Server zuhause. Eine GitHub Action rendert per Zeitplan drei Bilder und veröffentlicht sie auf GitHub Pages unter einem geheimen Pfad. Der Access Point holt sie über die Content-Art **Image URL** ab.

| Kalender (7,5") | Tesla (3,5") | Tibber (3,5") |
|---|---|---|
| ![Kalender](docs/kalender.png) | ![Tesla](docs/tesla.png) | ![Tibber](docs/tibber.png) |

*Die Bilder oben sind Beispieldaten (`python render.py --demo`).*

## Was angezeigt wird

- **Kalender:** heute groß, danach vier Folgetage. Person 1 schwarz, Person 2 rot, jeweils mit Kürzel; gemeinsame Termine tragen beide Kürzel. Ganztägige Termine stehen als Balken oben.
- **Tesla:** Akkustand, Reichweite, Ladestatus (lädt / angesteckt / nicht angesteckt, Ladeleistung, voraussichtliches Ende), Ladelimit. Es werden nur die bei Tessie gespeicherten Daten gelesen – das Auto wird nie aufgeweckt.
- **Tibber:** aktueller Preis, Preiskurve heute + morgen, günstigstes zusammenhängendes Ladefenster über Nacht (Standard 4 h) mit Durchschnittspreis und geschätzten Kosten, Verbrauch von gestern.

- **Abfahrten (morgens statt Tesla):** An bayerischen Schultagen zeigt das Tesla-Display von 5:40 bis 8:00 Uhr die Abfahrten der Tram 6 ab Stadtbergen zwischen 6 und 8 Uhr, danach wieder die Tesla-Daten. Verspätungen ab 2 Minuten erscheinen rot mit der tatsächlichen Minute, Ausfälle rot durchgestrichen. Haltestelle, Linie, Zeiten und Tage stehen unter `abfahrten` in der `config.yaml`; dafür sind keine Zugangsdaten nötig.

![Abfahrten](docs/abfahrten.png)

**„Stand"** ist der Zeitpunkt, zu dem sich der Inhalt eines Displays zuletzt geändert hat (beim Tesla: Zeitstempel der Fahrzeugdaten). Die Uhrzeit läuft absichtlich nicht bei jedem Lauf weiter – sonst würde sich jedes Bild alle 15 Minuten ändern und die Knopfzellen wären schnell leer.

**Fällt eine Quelle aus**, bleibt der letzte Stand stehen und es erscheint ein roter Hinweis („⚠ Tibber: kein Abruf seit So. 15:10").

## Einrichtung – diese Schritte musst du selbst erledigen

### 1. Auflösungen eintragen

Öffne die Weboberfläche des Access Points, klicke jedes Display an und lies die Auflösung ab. Trage Breite, Höhe und ggf. Drehung in [`config.yaml`](config.yaml) unter `displays` ein. **Die Werte dort sind Platzhalter.** Das Bild muss exakt die Auflösung des Displays haben, der Access Point skaliert nicht.

In `config.yaml` stellst du außerdem ein: Fahrzeugname, Tibber-Haus (`haus: Stadtbergen` – oder `Ingolstadt`), Länge des Ladefensters, Ladeleistung, Zahl der Folgetage.

### 2. Secrets anlegen

Repository → **Settings → Secrets and variables → Actions → New repository secret**

| Secret | Woher |
|---|---|
| `PAGES_SECRET_PATH` | Selbst erzeugen: eine zufällige UUID, z. B. mit `python -c "import uuid; print(uuid.uuid4())"` oder `uuidgen`. Erlaubt sind 20–100 Zeichen aus Buchstaben, Ziffern, `-` und `_`. |
| `TESSIE_TOKEN` | [dash.tessie.com](https://dash.tessie.com) → Einstellungen → API → Access Token erzeugen. |
| `TIBBER_TOKEN` | [developer.tibber.com](https://developer.tibber.com) → anmelden → Access Token kopieren. |
| `KALENDER_1_ICS` | Google Kalender (Browser) → Zahnrad → Einstellungen → links den Kalender wählen → **Kalender integrieren** → **Privatadresse im iCal-Format** kopieren. |
| `KALENDER_2_ICS` | Dasselbe im Google-Konto der zweiten Person. |

Optional:

| Secret | Zweck |
|---|---|
| `KALENDER_NAMEN` | Namen der beiden Personen, z. B. `Anna,Ben`. Dann stehen sie nicht in der öffentlichen `config.yaml`. Die Kürzel sind die Anfangsbuchstaben. |
| `TESSIE_VIN` | VIN des Fahrzeugs, falls die Suche über den Namen nicht reicht. |
| `TIBBER_HAUS` | Überschreibt `tibber.haus` aus der `config.yaml`. |

Die Privatadresse eines Kalenders ist wie ein Passwort: Wer sie kennt, kann alle Termine lesen. Sie lässt sich in den Google-Einstellungen jederzeit zurücksetzen.

### 3. GitHub Pages einschalten

Repository → **Settings → Pages → Build and deployment → Source: „GitHub Actions"**.

### 4. Ersten Lauf starten

Repository → **Actions → Dashboard → Run workflow**. Danach sind die Bilder hier erreichbar (Adresse im Browser testen):

```
https://<dein-github-name>.github.io/eink-dashboard/<PAGES_SECRET_PATH>/kalender.jpg
https://<dein-github-name>.github.io/eink-dashboard/<PAGES_SECRET_PATH>/tesla.jpg
https://<dein-github-name>.github.io/eink-dashboard/<PAGES_SECRET_PATH>/tibber.jpg
```

Fehlt ein Secret, zeigt das betroffene Bild „Nicht eingerichtet" und der Lauf meldet eine Warnung.

### 5. Access Point einrichten

In der Weboberfläche des Access Points für jedes der drei Displays:

1. Display anklicken, als **Content** „Image URL" wählen.
2. Die passende Adresse von oben eintragen.
3. Als **Intervall** 15 Minuten eintragen (kürzer bringt nichts, die Action läuft höchstens alle 15 Minuten).
4. Falls eine Dithering-Option angeboten wird: ausschalten. Die Bilder enthalten nur reines Schwarz, Weiß und Rot.

## Lokal testen

```bash
pip install -r requirements.txt
python render.py --demo                              # Beispieldaten, keine Tokens nötig
python render.py --demo --jetzt 2026-12-06T02:30     # anderen Zeitpunkt simulieren
```

Die Vorschau liegt danach als PNG in `vorschau/`. Mit echten Daten: die Secrets als Umgebungsvariablen setzen und `python render.py` ohne `--demo` aufrufen. Tests: `pip install pytest && python -m pytest`.

## Abfahrten: Grenzen

- Die Liste zeigt feste Abfahrtsminuten, keinen Countdown. Die Action läuft nur alle 15 Minuten und der Access Point holt das Bild ebenfalls nur in Abständen, ein Countdown wäre immer veraltet.
- Echtzeit gibt es erst kurz vor der Abfahrt. Eine rote Minute kann deshalb bis zu etwa 30 Minuten alt sein („Stand" in der Kopfzeile beachten).
- Schultag heißt: Montag bis Freitag, keine bayerischen Schulferien, kein Feiertag (Quelle: [OpenHolidays API](https://www.openholidaysapi.org)). Einzelne schulfreie Tage, die dort fehlen, trägst du unter `zusaetzlich_frei` ein. Ist der Ferienkalender nicht erreichbar und kein früherer Stand vorhanden, gilt Montag bis Freitag als Schultag.
- Fahrplandaten kommen vom Auskunftsserver des MVV (bayernweite Daten mit Echtzeit der Augsburger Tram), ersatzweise von Bahnland Bayern. Der Server des AVV selbst ist von GitHub aus nicht erreichbar.
- Eine andere Haltestelle findest du über die Haltestellensuche des Servers; die Kennung hat die Form `de:09772:659`.

## Zeitplan

- Tagsüber alle 15 Minuten, nachts stündlich. cron läuft bei GitHub in UTC und kennt keine Sommerzeit: „tagsüber" ist 05–23 Uhr im Winter und 06–24 Uhr im Sommer. Geplante Läufe starten bei GitHub oft einige Minuten verspätet.
- Veröffentlicht wird nur, wenn sich mindestens ein Bild wirklich geändert hat (Hash-Vergleich mit dem zuletzt veröffentlichten Stand).
- Der aktuelle Strompreis wird standardmäßig als Stundenmittel gezeigt, damit sich das Tibber-Display einmal pro Stunde ändert statt alle 15 Minuten (`tibber.aktueller_preis` in der `config.yaml`).
- **60-Tage-Regel:** GitHub schaltet Zeitpläne in öffentlichen Repositories nach 60 Tagen ohne Repository-Aktivität ab. Der Workflow aktiviert sich deshalb nachts selbst neu über die GitHub-API (Schritt „Keepalive"), was die Frist zurücksetzt. Sollte GitHub trotzdem eine Mail „scheduled workflow disabled" schicken: Actions → Dashboard → **Enable workflow**.

## Sicherheit und Privatsphäre

Dieses Repository ist öffentlich. Deshalb gilt:

- Zugangsdaten stehen nur in GitHub Secrets. Der Code gibt keine Adressen, Tokens, Termine oder Fehlermeldungen mit Adressen ins Log aus – die Logs öffentlicher Repositories kann jeder lesen.
- Die Bilder liegen unter dem geheimen Pfad. Es gibt kein Verzeichnis-Listing und keinen Link dorthin; Suchmaschinen werden per `robots.txt` ausgesperrt. Der Schutz besteht allein darin, dass niemand den Pfad kennt. Neben den Bildern liegt dort `state.json` mit dem letzten Datenstand (auch Kalendertermine), damit bei einem Ausfall etwas angezeigt werden kann.
- **Artefakte öffentlicher Repositories kann jeder angemeldete GitHub-Nutzer herunterladen.** Deshalb:
  - Das Artefakt `vorschau-demo` enthält nur Beispieldaten.
  - Eine Vorschau mit echten Daten gibt es nur, wenn du beim manuellen Start „echte_vorschau" ankreuzt; sie wird nach einem Tag gelöscht.
  - Das technische Pages-Artefakt (enthält geheimen Pfad und Bilder) wird direkt nach dem Veröffentlichen gelöscht. Für die wenigen Sekunden dazwischen ist es abrufbar. Wem das zu viel ist: `PAGES_SECRET_PATH` gelegentlich wechseln oder die Bilder woanders hosten.
- Den geheimen Pfad wechseln: neues Secret setzen, Workflow mit „erzwingen" starten, Adressen im Access Point anpassen. Der alte Pfad verschwindet mit der nächsten Veröffentlichung.

## iCal oder Service-Account?

iCal-Privatadressen reichen hier aus: kein OAuth, keine ablaufenden Tokens, wiederkehrende Termine werden korrekt aufgelöst. Ein Google-Service-Account wäre nur dann robuster, wenn du einzelne Kalender gezielt freigeben und den Zugriff getrennt widerrufen willst; er braucht ein Google-Cloud-Projekt und einen Schlüssel als Secret. Empfehlung: bei iCal bleiben.

## Aufbau

```
render.py                 Einstiegspunkt (Demo und Echtbetrieb)
config.yaml               Auflösungen und Einstellungen
dashboard/kalender.py     iCal lesen, Kalenderbild
dashboard/tesla.py        Tessie (nur gecachte Daten), Teslabild
dashboard/tibber.py       Tibber GraphQL, Ladefenster, Preisdiagramm
dashboard/abfahrten.py    Abfahrten einer Linie (EFA-Fahrplanserver)
dashboard/schultage.py    Schultage aus Ferien- und Feiertagskalender
dashboard/zeichnen.py     Palette Schwarz/Weiß/Rot, Schrift ohne Kantenglättung, JPEG-Ausgabe
fonts/                    DejaVu Sans (Lizenz liegt bei)
site-root/                leere Startseite und robots.txt für GitHub Pages
.github/workflows/        Zeitplan, Veröffentlichung, Keepalive
```

Bildformat nach den OpenEPaperLink-Vorgaben: JPEG, baseline (nicht progressiv), 24 Bit RGB, exakt in Display-Auflösung, Farbunterabtastung 4:4:4, Schrift ohne Kantenglättung.
