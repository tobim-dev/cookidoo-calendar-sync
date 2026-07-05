# cookidoo-calendar-sync

Synchronisiert den **Cookidoo®-Wochenplan** (Thermomix®) automatisch in einen
**Google Calendar** — z.B. euren Gemeinschaftskalender. Jedes geplante Rezept
wird so eingetragen, dass es pünktlich zur Servierzeit (Standard: **18:00 Uhr**)
fertig gekocht ist. Mehrere Rezepte an einem Tag werden sequentiell rückwärts
geplant: das letzte endet um 18:00, die davor entsprechend früher.

Läuft als schlanker Docker-Container (kein Browser, nur API-Aufrufe — wenige MB
RAM) und eignet sich damit ideal für einen Unraid-Server.

## Funktionsweise

- **Cookidoo**: Login mit E-Mail/Passwort über die inoffizielle API
  ([cookidoo-api](https://github.com/miaucl/cookidoo-api), wird auch von der
  Home-Assistant-Integration genutzt). Die Session wird als Cookie-Datei
  gespeichert, sodass nicht bei jedem Lauf ein neuer Login nötig ist.
- **Google Calendar**: Zugriff über einen Service Account — läuft dauerhaft
  headless, ohne dass Tokens ablaufen.
- **Voll-Sync**: Die App verwaltet ausschließlich Events, die sie selbst
  angelegt hat (erkennbar an einem unsichtbaren Marker im Event). Neue Rezepte
  werden angelegt, verschobene/geänderte aktualisiert, aus Cookidoo entfernte
  auch im Kalender gelöscht. **Manuell erstellte Termine bleiben unberührt.**
- **Zeitplanung**: Die Gesamtdauer jedes Rezepts kommt aus Cookidoo. Rezepte
  ohne Zeitangabe bekommen eine Standarddauer (30 Min., konfigurierbar).
- **Portionen & Kalorien**: Die Event-Beschreibung enthält die Portionsanzahl
  und die Kalorien je Portion aus den Cookidoo-Rezeptdetails (z.B.
  „Portionen: 4" / „Kalorien: 360 kcal pro Portion"). Dafür wird je Rezept
  einmalig ein Detail-Abruf gemacht; einzeln abschaltbar über
  `INCLUDE_SERVINGS=false` bzw. `INCLUDE_CALORIES=false`. Rezepte ohne diese
  Angaben (z.B. eigene Rezepte) bleiben einfach ohne die jeweilige Zeile.
- **Zuverlässigkeit**: Läuft standardmäßig alle 6 Stunden. Schlägt ein Lauf
  fehl (z.B. Cookidoo nicht erreichbar), wird nach 30 Minuten erneut versucht.
  Ein Docker-Healthcheck meldet den Container als `unhealthy`, wenn der letzte
  erfolgreiche Sync zu lange her ist.
- **Yazio-Tracking (optional)**: Zusätzlich können die geplanten Gerichte als
  Mahlzeit (Standard: Abendessen) in [yazio-web](https://github.com/tobim-dev/yazio-web)
  eingetragen werden — mit kcal, Kohlenhydraten, Protein und Fett. Siehe
  [Yazio-Integration](#yazio-integration-optional).

## Einrichtung

### 1. Google Service Account anlegen (einmalig, ~10 Minuten)

1. In der [Google Cloud Console](https://console.cloud.google.com/) ein
   Projekt erstellen (oder ein bestehendes nutzen).
2. Unter **APIs & Dienste → Bibliothek** die **Google Calendar API** aktivieren.
3. Unter **APIs & Dienste → Anmeldedaten → Anmeldedaten erstellen →
   Dienstkonto** einen Service Account anlegen (Rollen werden keine benötigt).
4. Beim Service Account unter **Schlüssel → Schlüssel hinzufügen → JSON** einen
   Schlüssel erstellen und die Datei als `service-account.json` speichern.
5. In Google Calendar den Zielkalender öffnen: **Einstellungen → Für bestimmte
   Personen freigeben** → die E-Mail-Adresse des Service Accounts
   (`...@...iam.gserviceaccount.com`) hinzufügen mit der Berechtigung
   **„Änderungen an Terminen vornehmen"**.
6. Die **Kalender-ID** aus den Kalendereinstellungen kopieren (Abschnitt
   „Kalender integrieren", z.B. `abc123...@group.calendar.google.com`).

### 2. Container starten

```bash
mkdir -p data
cp /pfad/zu/service-account.json data/service-account.json
cp .env.example .env   # und ausfüllen (Cookidoo-Zugangsdaten, Kalender-ID)
docker compose up -d
```

### 3. Unraid

1. **Docker → Add Container**, Repository:
   `ghcr.io/tobim-dev/cookidoo-calendar-sync:latest`
2. Einen Pfad mappen: Host z.B. `/mnt/user/appdata/cookidoo-calendar-sync` →
   Container `/data`. Dort die `service-account.json` ablegen.
3. Die Umgebungsvariablen aus der Tabelle unten als „Variable" hinzufügen
   (mindestens `COOKIDOO_EMAIL`, `COOKIDOO_PASSWORD`, `GOOGLE_CALENDAR_ID`).
4. Starten — fertig. Der Container läuft dauerhaft und synchronisiert alle
   6 Stunden (konfigurierbar). Der Unraid-Standardbenutzer `nobody` (99:100)
   wird verwendet, Berechtigungen auf `appdata` passen also out of the box.

Alternativ mit `RUN_ONCE=true` als kurzlebiger Container, den das Unraid-Plugin
„User Scripts" o.ä. per Zeitplan startet.

## Konfiguration

| Variable | Pflicht | Standard | Beschreibung |
|---|---|---|---|
| `COOKIDOO_EMAIL` | ✅ | – | Cookidoo-Login |
| `COOKIDOO_PASSWORD` | ✅ | – | Cookidoo-Passwort |
| `GOOGLE_CALENDAR_ID` | ✅ | – | ID des Zielkalenders |
| `COOKIDOO_COUNTRY` | | `de` | Cookidoo-Länderkürzel |
| `COOKIDOO_LANGUAGE` | | `de-DE` | Cookidoo-Sprache |
| `GOOGLE_SERVICE_ACCOUNT_FILE` | | `/data/service-account.json` | Pfad zum Service-Account-JSON |
| `SERVE_TIME` | | `18:00` | Uhrzeit, zu der das Essen fertig sein soll |
| `TIMEZONE` | | `Europe/Berlin` | Zeitzone der Planung |
| `SYNC_DAYS_AHEAD` | | `14` | Wie viele Tage im Voraus synchronisiert wird |
| `SYNC_INTERVAL_HOURS` | | `6` | Abstand zwischen Sync-Läufen |
| `RETRY_DELAY_MINUTES` | | `30` | Wartezeit nach fehlgeschlagenem Lauf |
| `RUN_ONCE` | | `false` | `true`: ein Lauf, dann Exit (für externe Scheduler) |
| `DEFAULT_RECIPE_DURATION_MINUTES` | | `30` | Dauer für Rezepte ohne Zeitangabe |
| `ROUND_TO_MINUTES` | | `5` | Rundung der Rezeptdauer aufs Minutenraster |
| `INCLUDE_CALORIES` | | `true` | Kalorien je Portion in die Event-Beschreibung übernehmen |
| `INCLUDE_SERVINGS` | | `true` | Portionsanzahl in die Event-Beschreibung übernehmen |
| `EVENT_TITLE_PREFIX` | | `🍳 ` | Präfix im Event-Titel |
| `COOKIE_FILE` | | `/data/cookies.json` | Gespeicherte Cookidoo-Session |
| `HEARTBEAT_FILE` | | `/data/heartbeat` | Zeitstempel des letzten erfolgreichen Syncs |
| `LOG_LEVEL` | | `INFO` | `DEBUG`, `INFO`, `WARNING`, … |
| `YAZIO_WEB_URL` | | leer | Basis-URL der yazio-web-Instanz; leer = Yazio-Sync aus |
| `YAZIO_WEB_TOKEN` | | leer | Muss dem `API_TOKEN` von yazio-web entsprechen |
| `YAZIO_DAYTIME` | | `dinner` | Mahlzeit: `breakfast`, `lunch`, `dinner`, `snack` |
| `YAZIO_PORTION_DIVISOR` | | `2` | Gegessene Portionen = Rezeptportionen ÷ Divisor |

## Yazio-Integration (optional)

Trägt die geplanten Cookidoo-Gerichte automatisch als Mahlzeit in
[yazio-web](https://github.com/tobim-dev/yazio-web) ein (dort landen sie als
Schnelleinträge mit dem Zusatz „(Cookidoo)" im echten Yazio-Diary).

1. In yazio-web die Env-Variable `API_TOKEN` setzen (z.B. `openssl rand -hex 32`).
2. Hier `YAZIO_WEB_URL` (z.B. `http://192.168.1.10:8770`) und
   `YAZIO_WEB_TOKEN` (derselbe Wert) setzen.

**Getrackt werden** Kalorien, Kohlenhydrate, Protein und Fett aus den
Cookidoo-Nährwertangaben. **Portionslogik**: Gekocht wird die volle
Rezeptmenge, getrackt wird `Portionen ÷ YAZIO_PORTION_DIVISOR` (Standard 2 —
bei 4 Portionen isst du 2). Die Synchronisation ist wie beim Kalender ein
Voll-Sync über den Planungshorizont: Neue Gerichte werden eingetragen,
geänderte ersetzt, aus dem Wochenplan entfernte auch in Yazio gelöscht —
manuell geloggte Einträge bleiben unberührt. Rezepte ohne Nährwertangaben
(z.B. eigene Rezepte) werden mit Warnung übersprungen; fehlt die
Portionsangabe, wird 1 Portion getrackt.

## Entwicklung

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check . && pytest
```

Lokal ausführen (ohne Docker):

```bash
export COOKIDOO_EMAIL=... COOKIDOO_PASSWORD=... GOOGLE_CALENDAR_ID=...
export GOOGLE_SERVICE_ACCOUNT_FILE=./data/service-account.json
export COOKIE_FILE=./data/cookies.json HEARTBEAT_FILE=./data/heartbeat RUN_ONCE=true
cookidoo-calendar-sync
```

## CI/CD

Die GitHub-Actions-Pipeline ([.github/workflows/ci.yml](.github/workflows/ci.yml))
lintet und testet bei jedem Push/PR. Auf `main` und bei `v*`-Tags wird
zusätzlich ein Multi-Arch-Image (amd64/arm64) gebaut und nach
`ghcr.io/tobim-dev/cookidoo-calendar-sync` gepusht.

> Hinweis: Damit das Image ohne Anmeldung gepullt werden kann, das Package auf
> GitHub unter **Packages → cookidoo-calendar-sync → Package settings** auf
> „Public" stellen.

## Hinweise

- Cookidoo bietet **keine offizielle API**. Dieses Projekt nutzt die
  inoffiziellen Endpunkte der Plattform; Vorwerk kann diese jederzeit ändern.
  Dank Healthcheck fällt so ein Ausfall aber sofort auf.
- Dieses Projekt steht in keiner Verbindung zu Vorwerk. Thermomix® und
  Cookidoo® sind Marken der Vorwerk-Gruppe.
