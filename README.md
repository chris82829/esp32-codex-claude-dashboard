# ESP32 Codex Claude Dashboard

Ein minimalistisches Dashboard für die verbleibenden **Codex- und Claude-Abo-Kontingente**. Für macOS und Windows – auf dem Desktop und optional auf einem **LILYGO T-Display-S3 per USB**.

![Dashboard mit Beispieldaten](docs/screenshots/dashboard.png)

## Download

**[Downloads und Releases](https://github.com/chris82829/esp32-codex-claude-dashboard/releases)**

| System | Paket |
| --- | --- |
| macOS, Apple Silicon | `ESP32-Codex-Claude-Dashboard-macOS.zip` |
| Windows 10/11, x64 | `ESP32-Codex-Claude-Dashboard-Windows.zip` |
| Optionales ESP32-Display | `ESP32-Codex-Claude-Dashboard-Firmware.zip` |

**Beta:** Mac-App und ESP32 wurden praktisch geprüft. Das Windows-Paket wurde gebaut und auf Dateistruktur geprüft, aber noch nicht auf einem echten Windows-Rechner getestet. Die App-Builds sind nicht mit einem kommerziellen Entwicklerzertifikat signiert/notarisiert.

## Design

Im Dashboard unter **Design** zwischen **Vault Boy** und **Klassisch** wechseln. Die Auswahl wird gespeichert und direkt an das ESP32 übertragen.

Unter **ESP-Hintergrund** eine beliebige Farbe auswählen. **↺** stellt die Standardfarbe des Designs wieder her. Die Farbe wird am Rechner und auf dem ESP gespeichert; auch die weißen Bildhintergründe passen sich an. Beschriftung und Statusleiste bleiben auf hellen und dunklen Farben lesbar. Die Desktop-Karten behalten ihr eigenes Design.

![ESP32 mit dunklem Hintergrund](docs/screenshots/esp32-dark.png)

![ESP32 mit cremefarbenem Hintergrund](docs/screenshots/esp32-cream.png)

Ein einzelner Statuspunkt bedeutet **grün: aktuell**, **rot: pausiert, veraltet oder keine aktuellen Daten**. Die Kontoauswahl erscheint nur, wenn beim Anbieter mehrere Konten vorhanden sind.

Vault-Boy-Figur und eine Leiste mit **sechs Punkten** zeigen das verbleibende Kontingent. Die Punkte werden inklusive Teilfüllungen dynamisch gezeichnet; die Prozentwerte stehen in den kompakten Limit-Zeilen. Im Vault-Boy-Design gibt es keine große Prozentzahl.

- **67–100 % übrig:** fröhliche Figur.
- **34–unter 67 % übrig:** nachdenkliche Figur.
- **Unter 34 % übrig:** traurige Figur.

Im Vault-Boy-Design zeigen die großen, bereits im Bild mit **Wochenlimit** beschrifteten Figuren das Wochenlimit. Codex zeigt nur diese Grafik und klein rechts unten die Reset-Zeit. Claude zeigt zusätzlich rechts unten eine kleine **5 h**-Grafik mit eigenem Füllstand und eigener Figur; weitere Textzeilen entfallen. Fehlende Zeitfenster werden nicht durch Werte anderer Zeitfenster ersetzt.

Im klassischen Design bleiben die Zahlen und Limit-Zeilen sichtbar.

![Drei Füllstände mit Beispieldaten](docs/screenshots/levels.png)

Klassische Ansicht:

![Klassisches Dashboard mit Beispieldaten](docs/screenshots/classic.png)

Direkt vom ESP32 ausgelesene Ansicht mit Beispieldaten:

![ESP32 mit Limit-Reset](docs/screenshots/esp32.png)

## Eigene PNG-Designs

**Bilder …** öffnet die Bildauswahl. Je Bildsatz drei PNGs wählen:

- **Viel:** 67–100 % Restkontingent.
- **Mittel:** 34–unter 67 %.
- **Wenig:** unter 34 %.

Codex und Claude · Woche brauchen jeweils drei Bilder. Für Claude · 5 h lässt sich optional ein eigener Dreiersatz wählen; fehlende Bilder dieses Satzes verwenden die entsprechende Claude-Wochengrafik. Mit **Speichern und verwenden** wird **Eigenes Design** aktiviert. Später lässt es sich über das Design-Dropdown wechseln und über **Bilder …** bearbeiten.

![Bildauswahl mit Beispielbildern](docs/screenshots/custom-design.png)

PNG-Transparenz bleibt erhalten. Die Bilder werden mit unverändertem Seitenverhältnis eingepasst und vollständig als gewähltes Zustandsbild angezeigt; zusätzliche dynamische Punkte werden bei eigenen Bildern nicht darübergezeichnet. Bis 16 MB und 16 Megapixel je PNG.

Die App speichert private Kopien unter `custom-design/` im lokalen App-Datenverzeichnis. Die Originaldateien können danach verschoben werden. Eigene Bilder werden nicht auf GitHub oder einen Server hochgeladen.

Die erste Übertragung auf den ESP dauert je nach Bildsatz etwa 20–30 Sekunden. Der Fortschritt erscheint oben in der App. Änderungen benötigen **kein erneutes Flashen**. Die neue USB-Bildschnittstelle benötigt Firmware **usage-2.5 oder neuer**. Nach einem Neustart des ESP lädt das Hintergrundprogramm die Bilder automatisch erneut; beim bloßen erneuten Verbinden werden vorhandene Bilder wiederverwendet. Die Bilder liegen auf dem ESP im RAM.

![Eigenes Zustandsbild auf dem ESP mit Beispieldaten](docs/screenshots/esp32-custom.png)

## Funktionen

- Codex und Claude nebeneinander: verbleibendes Kontingent, Verbrauch und Reset-Zeit.
- Mehrere getrennte Konten; Auswahl per Dropdown.
- Pause/Fortsetzen und manuelle Aktualisierung.
- Update-Intervall: **1, 2, 5, 10 oder 15 Minuten**.
- Automatischer Start im Hintergrund; Updates laufen bei geschlossenem Fenster weiter.
- Optionales Display per USB-C – keine WLAN-Einrichtung am ESP und kein Relay-Server.

**Auch ohne ESP32 verwendbar.** Der Rechner benötigt für aktuelle Kontodaten eine Internetverbindung.

## Starten

### Mac

1. Das macOS-ZIP entpacken.
2. **ESP32 Codex Claude Dashboard.app** in einen festen Ordner, beispielsweise „Programme“, verschieben und öffnen.
3. Vorhandene Standard-Anmeldungen werden übernommen. Andernfalls auf **Anmelden** oder **+ Konto** klicken.

Der Download ist für Apple Silicon. Auf Intel-Macs lässt sich die App mit der passenden Python-/Qt-Installation aus dem Quellcode starten oder bauen.

### Windows

1. Das Windows-ZIP **vollständig entpacken**.
2. **ESP32 Codex Claude Dashboard.exe** öffnen.
3. Alle mitgelieferten Ordner neben der EXE belassen. Python und Qt sind im Paket enthalten.

Beim ersten Start wird der Hintergrunddienst für den aktuellen Benutzer eingerichtet. Nach einem Umzug des App-Ordners die App erneut öffnen, damit der Autostartpfad aktualisiert wird.

### Konten hinzufügen

**+ Konto → Anbieter auswählen → Namen vergeben → Anmelden.** Die Anmeldung erfolgt im Browser beim jeweiligen Anbieter, mit demselben Konto wie in der Desktop-App.

![Konto hinzufügen](docs/screenshots/account.png)

Die Screenshots zeigen **Beispieldaten**, keine persönlichen Konten.

Neue Konten bekommen getrennte Konfigurationsverzeichnisse. Ein fehlender offizieller Anmeldehelfer wird bei Bedarf direkt von OpenAI bzw. Anthropic geladen. Die App erfasst kein Passwort. Die Auswahl im Kontodropdown bestimmt, welche Werte in der Karte und auf dem USB-Display erscheinen.

## Optional: ESP32 anschließen

Unterstützt: **LILYGO T-Display-S3, normales 1,9-Zoll-Display ohne Touch, ESP32-S3, 16 MB Flash und 8 MB PSRAM.** Andere Boards, Touch- und AMOLED-Varianten brauchen eine angepasste Firmware.

1. Vor dem Flashen vorhandene Firmware und Einstellungen sichern.
2. Das Firmware-ZIP aus den Releases herunterladen und entpacken.
3. Python und die Flash-Werkzeuge installieren:

   ```sh
   python -m pip install pyserial==3.5 esptool==4.14.0
   python flash.py
   ```

   Falls mehrere Geräte angeschlossen sind: `python flash.py --port COM5` unter Windows bzw. `--port /dev/cu.usbmodem…` auf dem Mac.

4. Das Display mit einem **USB-Datenkabel** verbinden. Die App erkennt den Anschluss automatisch und verbindet sich nach Abziehen und Wiederanstecken erneut.

Bei USB links:

| Taste | Funktion |
| --- | --- |
| Vorne oben, kurz | Nächstes Dashboard |
| Vorne unten, kurz | Vorheriges Dashboard |
| Vorne oben, ca. 2 Sekunden | Kontingente erneut abfragen |
| Oben am Gehäuse | Hardware-Neustart |

Pause hält die letzte Anzeige fest; der Statuspunkt wird rot. Auch bei längeren Update-Intervallen wird der Messwert nicht vorschnell als veraltet markiert.

## Welche Daten werden angezeigt?

**Echte Abo-Kontingente in Prozent, keine geschätzte absolute Tokenanzahl.** Diese Schnittstellen liefern keine vollständige Tokenbilanz aller Desktop-Chats.

- **Codex:** `account/rateLimits/read` der vorhandenen Codex-Installation, über lokales Stdio.
- **Claude:** authentifizierte Abo-Usage-Schnittstelle, nach Anmeldung mit dem offiziellen Claude-Anmeldehelfer.
- Die Abfragen erzeugen **keine Modellanfragen**.
- Es werden nur die tatsächlich gelieferten Zeitfenster angezeigt. Ein Konto mit ausschließlich Wochenlimit bekommt kein erfundenes 5-Stunden-Limit.
- Fehler behalten den letzten Messwert als alten Stand. Ein abgelaufener Reset-Zeitpunkt allein wird nicht als volles Kontingent ausgegeben.
- Bei Abfragefehlern wartet die App länger, bevor sie erneut versucht.

Die Schnittstellen und Anbieterregeln können sich ändern. Eine erneute Anmeldung kann notwendig werden.

## Lokal gespeicherte Daten

| System | Verzeichnis |
| --- | --- |
| macOS | `~/Library/Application Support/USB AI Dashboard/` |
| Windows | `%LOCALAPPDATA%\USB AI Dashboard\` |

Der interne Verzeichnisname bleibt aus Kompatibilitätsgründen erhalten. `settings.json` enthält Pause, Intervall und Kontonamen. Neue Konten liegen getrennt unter `accounts/<Profil-ID>/`. Claude verwendet auf macOS den Schlüsselbund, auf Windows die lokale Anmeldedatei.

Keine Zugangstokens werden an den ESP gesendet oder in diesem Repository mitgeliefert. Die USB-Verbindung überträgt aufbereitete Anzeigedaten. Es gibt keinen externen Dashboard-Server.

Das Schließen des Fensters beendet nur die Oberfläche. Den Autostart entfernt man unter macOS über `~/Library/LaunchAgents/local.usb-ai-dashboard.plist`, unter Windows über die Verknüpfung **USB AI Dashboard** im Benutzer-Autostart.

## Aus dem Quellcode

Python **3.10 oder neuer**:

```sh
python -m venv .venv
# macOS: source .venv/bin/activate
# Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```

Tests ohne persönliche Anmeldung:

```sh
python -m unittest discover -s tests -v
```

Native App **auf dem jeweiligen Zielsystem** bauen:

```sh
python -m pip install -r requirements-build.txt
python packaging/build_app.py
```

Die Mac-App enthält einen getrennten, kleinen Hintergrundprozess, der kein Qt lädt. Auf Windows wird die GUI erst beim Öffnen geladen. Firmware aus dem Quellcode bauen:

```sh
python -m pip install platformio
python packaging/build_artwork.py  # Nur nötig, wenn die Bilder geändert wurden
python -m platformio run -d firmware
```

## Technischer Aufbau

```text
Codex / Claude → lokaler Hintergrunddienst → Desktop-App
                                         ↘ USB → ESP32-Display
```

GUI: PySide6 / Qt Widgets. USB: pyserial. Firmware: PlatformIO, Arduino-ESP32, TFT_eSPI und ArduinoJson. GUI und Hintergrunddienst tauschen lokale Statusdateien aus und starten keine HTTP-Schnittstelle.

## Lizenz und Quellen

Eigener Anwendungscode: [MIT](LICENSE). Die bereitgestellten Illustrationen und daraus erzeugten Firmware-Ressourcen sind **nicht** Teil der MIT-Lizenz; siehe [Artwork-Hinweis](gui/assets/ARTWORK.md). Mitgelieferte Bibliotheken und Werkzeuge behalten ihre jeweiligen Lizenzen.

- [Codex App Server](https://developers.openai.com/codex/app-server)
- [Claude-Anmeldung](https://code.claude.com/docs/en/authentication)
- [LILYGO T-Display-S3](https://github.com/Xinyuan-LilyGO/T-Display-S3)
- [Qt for Python](https://doc.qt.io/qtforpython-6/)
- [TFT_eSPI](https://github.com/Bodmer/TFT_eSPI)
- [ArduinoJson](https://github.com/bblanchon/ArduinoJson)
- Anregung für die Kontingentanzeige: [trmnl-ai-usage-plugin](https://github.com/mcreenan/trmnl-ai-usage-plugin). Diese Umsetzung verwendet eine lokale USB-Verbindung statt des TRMNL-Webhooks.

Kein offizielles Produkt von OpenAI, Anthropic oder LILYGO.
