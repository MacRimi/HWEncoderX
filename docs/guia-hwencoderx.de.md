# HWEncoderX · Benutzer- und Administratorhandbuch

HWEncoderX verarbeitet Videos und Blu-ray oder UHD ISO-Images im Eingabeordner. Es behält das Original, überprüft das Ergebnis und speichert es im Ausgabeordner. Verwenden Sie den Browser, um die Warteschlange zu verwalten und verarbeitete Videos zu überprüfen.

[Server einrichten](#server-einrichten) · [HWEncoderX aktualisieren](#hwencoderx-aktualisieren) · [Sprachen](#sprachen) · [Konvertierungsregeln](#konvertierungsregeln) · [Qualität und Größe](#qualität-und-größe) · [ISO-Abbilder](#iso-abbilder) · [Katalog und Metadaten](#katalog-und-metadaten) · [Fehlerbehebung](#fehlerbehebung)

## Server einrichten

HWEncoderX ist für Linux amd64 auf [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) und in der [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) verfügbar. Verwenden Sie Docker Compose oder installieren Sie einen nativen LXC mit **OCI manager Apps von ProxMenux** auf Proxmox VE ab Version 9.1.

Beide Registries bieten dasselbe Image an. Die Beispiele verwenden `macrimi/hwencoderx:latest`. Für GitHub verwenden Sie `ghcr.io/macrimi/hwencoderx:latest`. Die Weboberfläche startet auch ohne GPU. Sie können Dateien durchsuchen und Einstellungen ändern. Für die Videoverarbeitung benötigen Sie eine kompatible GPU. Prüfen Sie vor dem Start die NAS-Einbindung, falls vorhanden.

Beim ersten Start erstellt HWEncoderX das Konto `admin` mit dem in `HWENCODERX_ADMIN_PASSWORD` festgelegten Passwort. Es muss 8 bis 256 Zeichen lang sein. Mit `openssl rand -hex 32` können Sie ein Passwort erzeugen.

| Funktion | Pfad im Container | Beispiel auf dem Host |
| --- | --- | --- |
| Originale | `/input`, schreibgeschützt | `./data/input` |
| Ergebnisse | `/output`, Lese- und Schreibzugriff | `./data/output` |
| Konfiguration, Warteschlange und Cache | `/config`, Lese- und Schreibzugriff | `./data/config` |

Der Anwendungsbenutzer (UID 10001) benötigt Zugriff auf die GPU und die in der Tabelle angegebenen Rechte. Behalten Sie `/config` bei Aktualisierungen bei. Es enthält die Warteschlange in `/config/queue.sqlite3`, Zugangsdaten in `/config/providers.json` und Bilder in `/config/artwork`.

### Docker Compose

Kopieren Sie im Projektverzeichnis [.env.example](https://github.com/MacRimi/HWEncoderX/blob/main/.env.example) nach `.env`. Setzen Sie `HWENCODERX_ADMIN_PASSWORD`, `INPUT_PATH`, `OUTPUT_PATH` und `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. Für den Zugriff von einem anderen Gerät tragen Sie die lokale IP-Adresse des Servers unter `BIND_ADDRESS` ein.

Für Intel oder AMD fügen Sie `COMPOSE_FILE=compose.yaml:compose.dri.yaml` in `.env` ein und legen die Gruppen video und render fest. Für die Weboberfläche allein genügt die Basiskonfiguration.

```bash
docker compose pull
docker compose up -d --no-build
```

Richten Sie für NVIDIA das NVIDIA Container Toolkit, die NVIDIA-Laufzeit und eine CDI-Spezifikation auf dem Host ein. Verwenden Sie zusätzlich [compose.nvidia.yaml](https://github.com/MacRimi/HWEncoderX/blob/main/compose.nvidia.yaml).

```bash
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### ProxMenux · OCI manager Apps

Öffnen Sie auf dem Proxmox-Knoten [OCI manager Apps](https://proxmenux.com/de/docs/oci-manager/) und wählen Sie die Installation eines Images außerhalb des Katalogs. Wählen Sie die Option zum Einfügen einer Compose-Datei im Terminal, fügen Sie diesen Block ein und drücken Sie Strg+D.

```yaml
services:
  hwencoderx:
    image: macrimi/hwencoderx:latest
    user: "10001:10001"
    ports:
      - "8098:8098"
    environment:
      HWENCODERX_ADMIN_PASSWORD: ${HWENCODERX_ADMIN_PASSWORD}
```

1. Lassen Sie den Pfad zu `.env` leer und geben Sie bei der Abfrage von `HWENCODERX_ADMIN_PASSWORD` das erste Passwort ein. Wählen Sie die **erweiterte Installation**.
2. Binden Sie unter **zusätzliche Pfade** die Verzeichnisse des Knotens unter `/input` und `/output` ein. Aktivieren Sie den Schreibschutz für `/input`. Erstellen Sie ein dauerhaftes Volume für `/config`.
3. Für die Weboberfläche allein überspringen Sie die Gerätezuweisung. Fügen Sie unter [Geräte](https://proxmenux.com/de/docs/oci-manager/hardware/) den Intel- oder AMD-Renderknoten hinzu (z. B. `/dev/dri/renderD128`) oder wählen Sie die NVIDIA-Laufzeit mit den Treiberbibliotheken des Hosts. Prüfen Sie vor dem Erstellen des LXC die Berechtigungen.

Öffnen Sie im Browser Port `8098` unter `BIND_ADDRESS` für Docker oder unter der IP-Adresse des LXC für ProxMenux. Melden Sie sich an und prüfen Sie die GPU im Bereich GPU-Beschleunigung. Verwenden Sie für den externen Zugriff HTTPS über einen Reverse-Proxy.

### Administratoren

Melden Sie sich als `admin` mit dem ersten Passwort an. Wählen Sie unter **Einstellungen → Administratoren** neben Ihrem Namen **Passwort ändern**, geben Sie das neue Passwort zweimal ein und speichern Sie. Alle Sitzungen dieses Kontos enden. Melden Sie sich mit dem neuen Passwort erneut an.

Sie können Administratoren hinzufügen und andere Konten entfernen. Nutzen Sie **Abmelden** in der Seitenleiste. Die Passwort-Hashes stehen in `/config/admins.json`. Sobald die Datei existiert, können Sie das erste Passwort aus `.env` entfernen.

## HWEncoderX aktualisieren

<span id="upgrade-auf-hwencoderx-40"></span>

Um bei Version 3 zu bleiben, legen Sie in der bisherigen Konfiguration `macrimi/hwencoderx:3.0` fest.

### Von Version 3

1. Pausieren Sie bei Verwendung von `latest` die automatischen Updates. Sichern Sie Ihre bisherige Compose-Datei oder den Startbefehl und notieren Sie die Pfade für `/input` und `/output`. Warten Sie auf das Ende des laufenden Auftrags und stoppen Sie Version 3. `docker compose stop` (Compose) · `docker stop hwencoderx` (Docker).
2. Installieren Sie 4.0 in einem neuen Verzeichnis gemäß [Server einrichten](#server-einrichten). Binden Sie die Originale schreibgeschützt unter `/input` ein. Wählen Sie ein separates Ausgabeverzeichnis außerhalb des Eingabeverzeichnisses. Wenn beide Pfade identisch waren, halten Sie vorhandene `_HEVC`-Kopien außerhalb der Eingabe, um sie nicht erneut zu verarbeiten.
3. Erstellen Sie ein dauerhaftes Volume für `/config` und setzen Sie das erste Passwort in `HWENCODERX_ADMIN_PASSWORD`. Verwenden Sie für Compose die Dateien der Version 4.0 und setzen Sie `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` in `.env`. Wählen Sie bei [`docker run`](https://github.com/MacRimi/HWEncoderX#docker-run) einen neuen Namen wie `hwencoderx-v4`, um den bisherigen Container zu behalten.
4. Melden Sie sich über Port `8098` an und prüfen Sie die GPU. Erstellen Sie Ihre Regeln im **Konvertierungsprofil** neu und konfigurieren Sie Telegram in den **Einstellungen**. Testen Sie ein Video vor dem Aktivieren des Automatikmodus.

Halten Sie für die Rückkehr zu Version 3 die Version 4.0 an. Starten Sie den alten Container mit `docker compose start` im ursprünglichen Projekt oder mit `docker start hwencoderx`, sofern Sie diesen Namen verwendet haben.

### Von einem früheren 4.0-Image

Warten Sie auf das Ende der Aufträge, stoppen Sie den Dienst und sichern Sie `/config`. Behalten Sie Einbindungen und GPU-Einstellungen bei. Falls `/config/admins.json` bereits existiert, behalten Sie Ihre Konten. Wenn Sie den gemeinsamen Schlüssel verwendet haben, ersetzen Sie `HWENCODERX_TOKEN` durch `HWENCODERX_ADMIN_PASSWORD` und legen Sie vor dem Start ein neues Passwort fest.

Verwenden Sie die aktualisierten Compose-Dateien und wiederholen Sie die Befehle zum Herunterladen und Starten aus [Server einrichten](#server-einrichten). Erstellen Sie bei `docker run` den Container mit denselben Einbindungen neu. Ändern Sie in ProxMenux vor dem Update die Umgebung des LXC.

## Sprachen

Verwenden Sie den Selektor oben rechts, um die Schnittstellensprache ohne erneutes Laden zu ändern. Das Menü hebt die aktive Sprache hervor. Verwenden Sie die Pfeiltasten zum Navigieren, Enter zum Bestätigen und Escape zum Schließen. Daten, Dezimaltrennzeichen, Ländernamen und Sprachnamen passen sich ebenfalls an. Der Browser erinnert sich an die Wahl. Bei Ihrem ersten Besuch verwendet HWEncoderX die erste unterstützte Browsersprache und fällt auf Spanisch zurück.

| Sprache | Schnittstellencode | TMDB-Gebietsschema |
| --- | --- | --- |
| Español | es | es-ES |
| English | en | en-US |
| Deutsch | de | de-DE |
| Français | fr | fr-FR |
| Italiano | it | it-IT |
| Português | pt | pt-PT |
| Slovenčina | sk | sk-SK |
| Svenska | sv | sv-SE |

### Was sich ändert, wenn Sie eine Sprache auswählen

- **Schnittstelle: Menüs, Bedienelemente und Nachrichten ändern sich, wenn Übersetzungen verfügbar sind.** Datei-, Regel- und Gerätenamen sind Daten. Externe Tools können technische Nachrichten in ihrer Originalsprache zurückgeben.
- **Verarbeitet.** TMDB-Suchen und Metadaten verwenden die Browsersprache. Die Bibliothek ruft bestätigte Übereinstimmungen mit der TMDB-ID ab. Sie können den gespeicherten Datensatz sehen, während die Übersetzung geladen wird. Der Cache verhindert wiederholte Abfragen beim Aktualisieren.
- **Neue Jobs.** Manuelle Auswahl und Browser-Scans verwenden die Sprache, die beim Hinzufügen des Jobs ausgewählt wurde. Automatische Scans verwenden die Sprache, die aktiv ist, wenn Sie den automatischen Modus aktivieren. Neue bestätigte Datensätze verwenden die Sprache der Abfrage.
- **Bestehende Dateien.** Das Ändern der Benutzeroberfläche bewahrt Pfade, bestätigte Übereinstimmungen, NFO-Dateien und Grafiken. Zwei Browser können verschiedene Titel für denselben Film anzeigen. Persönliche Metadaten und lokale NFO-Dateien behalten ihren Originaltext.
- **Audio und Untertitel.** Jede Regel wählt diese Tracks separat aus. Sie können die Benutzeroberfläche in Englisch verwenden und nur spanisches Audio behalten.

Wenn TMDB keine Übersetzung hat, kann der Datensatz den Originaltitel, eine leere Beschreibung oder vorhandene Daten anzeigen.

## Erster Auftrag

1. Öffnen Sie die GPU-Beschleunigung und überprüfen Sie, ob die Karte fertig ist, und wiederholen Sie die Tests nach der Aktualisierung des Treibers oder des Bildes.
2. Erstellen Sie im Konvertierungsprofil eine Regel und wählen Sie die Eingabeformate und Codecs aus.
3. Gehen Sie zu Dateien und wählen Sie Refresh. Öffnen Sie ein Video, um die Details zu überprüfen. Verwenden Sie Testeinstellungen, um einen Clip zu vergleichen oder Prozess, um die Datei in die Warteschlange zu stellen.
4. Folgen Sie dem Job in Aktivität. Wenn er beendet ist, öffnen Sie die Zeile unter Abgeschlossen, um die Datensatz- und Verarbeitungsdetails zu sehen.
5. Überprüfen Sie unter Verarbeitet das Ergebnis, die Einsparungen und den Identifikationsstatus. Laden Sie die Datei herunter oder starten Sie eine neue Version.

Scannen Sie den Ordner in Aktivitätswarteschlangen für berechtigte Dateien. Aktualisieren in Dateien aktualisiert das Inventar. Automatischer Modus überprüft alle 30 Sekunden auf neue Dateien. Wenn Sie es ausschalten, werden neue Scans gestoppt und in Warteschlangen stehende Jobs können abgeschlossen werden.

In der Warteschlange werden die Jobs in Aktiv, Abgeschlossen, Probleme und Übersprungen zusammengefasst. Probleme zeigen Fehler und Stornierungen an. Übersprungen enthält Dateien, die durch Regeln oder Sparkriterien ausgeschlossen sind.

## Konvertierungsregeln

Aktive Regeln laufen von oben nach unten. Es gilt die erste Regel, die dem Eingabeformat, dem Codec, dem Dynamikbereich, der Größe und den Bitratengrenzen entspricht. Wenn keine übereinstimmen, verwendet HWEncoderX das Standardprofil oder überspringt die Datei nach Ihren Wünschen.

| Betrieb | Ergebnis | Beispiel |
| --- | --- | --- |
| Video konvertieren | Codieren Sie mit dem ausgewählten Codec und konfigurieren Sie Filter, Auflösung und Farbe | H.264 a H.265 |
| Video komprimieren | Re-encodieren mit dem ursprünglichen Codec und Video-Eigenschaften | HEVC 4K a HEVC 4K |
| Videoaufbewahren | Kopieren Sie das Video mit den ausgewählten Tracks und Containern | Entfernen Sie unerwünschte Audiospuren aus einer MKV-Datei |

### Beispielregeln

| Regel | Input | Betrieb |
| --- | --- | --- |
| H.264 a H.265 | MKV mit H.264 | Konvertieren in HEVC in MKV bei der ursprünglichen Auflösung |
| Blu-ray AVC | ISO mit H.264 | Konvertieren in HEVC in MKV mit ausgewählten Audio- und Untertiteln |
| UHD | ISO oder MKV mit HEVC | Rekomprimieren und Bewahren des dynamischen Bereichs |
| Wählen Sie Sprachen | MKV mit dem Codec, den Sie behalten möchten | Video- und Filterspuren behalten |

Legen Sie die Ausgabeauflösung unter Konvertieren von Video fest. Das Original behält die Videodimensionen bei. Die Auflösungsgrenzen respektieren das Seitenverhältnis. Beim Interlaced-Material prüfen Sie das Deinterlacing und testen Sie einen Clip, bevor Sie die Serie verarbeiten.

### Spuren und Container

MKV unterstützt mehr Arten von Audio und Untertiteln. Ein inkompatibler MP4-Track erfordert möglicherweise MKV. HWEncoderX kopiert ausgewählte Tracks in ihren ursprünglichen Codecs. Wenn ein Filter jede gültige Audiospur entfernt, fordert die App Sie auf, die Auswahl zu überprüfen.

Jede Spur wird nach ihrer deklarierten Sprache gefiltert. Spuren mit einer unbekannten Sprache werden beibehalten. Sie können Sprachcodes in das Profil einfügen. Wenn die Standard-Audiodatei ausgeschlossen wird, kann die erste gespeicherte Audiodatei mit einer bekannten Sprache zur Standarddatei werden.

## Qualität und Größe

**Automatic · Standard verwendet die Startwerte für den Encoder und den Videotyp**. Prioritize Qualität begünstigt Details. Prioritize Kompression sucht größere Einsparungen. Manual lässt Sie den Encoderwert auswählen. Die gleiche Zahl hat unterschiedliche Bedeutungen in Intel QSV, NVIDIA NVENC und AMD VAAPI.

Die Einsparungen hängen vom Material, der vorherigen Kompression, der GPU und den zurückgehaltenen Spuren ab.

### Perzeptueller Modus

Der perzeptuelle Modus von HWEncoderX nutzt VMAF, um die Konvertierung oder erneute Komprimierung an deinen Bildschirm und Sitzabstand anzupassen. Die GPU codiert Szenen aus dem Original mit mehreren Einstellungen. Die Codierungsengine vergleicht die Ausschnitte und sucht die Einstellung, die innerhalb der Qualitätsgrenzen am meisten Speicherplatz spart.

**[Sitzabstand berechnen und Qualitätsgrenzen prüfen](modo-perceptual.md)**

Wenn keine Einstellung das H.265-Video innerhalb der Qualitätsgrenzen verkleinert, prüft HWEncoderX den Audiofilter. Entfernt er Spuren, kopiert das Programm das Originalvideo und speichert die gewählten Spuren nur bei einer kleineren Ausgabedatei. Bleiben alle Audiospuren erhalten, wird der Auftrag übersprungen.

### Verdichtungsziele

- **Original-Bitratenreduktion: Eine 25%ige Reduktion bei einem 20 Mbit/s Video setzt ein 15 Mbit/s Videoziel.**
- **Maximale durchschnittliche Bitrate.** Setzen Sie ein Videoziel in Mbps.
- **Maximale Gesamtgröße: Einschließlich Video, gespeicherte Spuren und den Container.**

Die Anwendung misst das Ergebnis und protokolliert, ob das Ziel erreicht wurde. Bei einzelnen Videos verwirft sie die Ausgabe, wenn Dateigröße oder Videobitrate steigen. Der perzeptuelle Modus erfordert außerdem eine kleinere Datei und die Zielqualität in den Stichproben. Für ISO-Titel gelten die Regeln im nächsten Abschnitt.

### Vergleich

Öffnen Sie ein Video in Dateien und wählen Sie die Testeinstellungen. Wählen Sie die Szene, die Dauer und den Vorgang. Beide Versionen verwenden den gleichen Video-Only-Clip. Der Schnitt kann mit Keyframes übereinstimmen. Vergleichen Sie Frames, spielen Sie die Clips ab oder laden Sie sie herunter. Einsparungen für ein Sample können vom vollständigen Film abweichen.

## ISO-Abbilder

1. Legen Sie die Blu-ray oder UHD ISO in den Eingabeordner und aktivieren Sie ISO in der geltenden Regel.

    !!! note "Hinweis"
        **HWEncoderX** unterstützt nur unverschlüsselte ISO-Abbilder. Es entschlüsselt keine Discs und entfernt keinen Kopierschutz.

2. Für eine HEVC-ISO ist eine Regel erforderlich, die HEVC akzeptiert.
3. Öffnen Sie die unverschlüsselte ISO in Dateien. Überprüfen Sie die vorgeschlagenen Titel, Audio- und Untertitel. Sie können auch alle Titel anzeigen und auswählen, welche zu verarbeiten sind.
4. Wählen Sie Prozess mit Profil aus. Automatisches Scannen wählt vorgeschlagene Titel aus, die mit den aktivierten Codecs übereinstimmen.

Die Engine extrahiert jeden Titel in eine temporäre Datei und wendet die erste Übereinstimmungsregel an. Videokopien des Originalstroms aufbewahren. Konvertieren und Rekomprimieren erzeugen einen verifizierten Code, selbst wenn die Ausgabe wächst oder das Wahrnehmungsziel verfehlt. Der Job meldet die Warnung.

Die Wahrnehmungsanalyse bevorzugt die kleinste Option, die das Ziel erreicht und Platz spart. Wenn nur größere Ergebnisse das Ziel erreichen, wählt sie die kleinsten aus. Wenn keines das Ziel erreicht, bevorzugt es die höchste gemessene Qualität unter kleineren Outputs. Wenn alle wachsen, wählt es die höchste gemessene Qualität. Wenn die Analyse ausläuft, meldet der Job, dass es Prioritize Qualität verwendet hat.

### Episodenidentifizierung

Das System interpretiert den Disc-Namen, fragt TMDB ab, liest Titel auf dem Bildschirm und kann einen editionsspezifischen Index verwenden. Der Index passt Playlist, Größe und Dauer einer Staffel und Episode an. Die Disc-Reihenfolge kann von der Sendungsreihenfolge abweichen.

Eine identifizierte Serie wird nach Show und Saison organisiert.

```text
Series/Serie 01/
  Staffel 01/
    Serie 01 S01E06.mkv
```

Wenn eine Übereinstimmung unsicher ist, wartet der Titel auf die Identifizierung in Processed. Öffne die Aufzeichnung und bestätige die Episode. Editionsindizes werden in `/config/disc-index/` gespeichert.

## Katalog und Metadaten

Die offiziellen Images beider Registries enthalten den TMDB-Anwendungsschlüssel von HWEncoderX. Sie können ohne eigenes TMDB-Konto oder persönlichen Schlüssel Filme und Folgen suchen sowie Metadaten und Bilder abrufen. Der Projektschlüssel ist öffentlich und kann aus dem Image ausgelesen werden. Der Server fragt TMDB in der gewählten Sprache ab und verwendet gespeicherte Bilder erneut. Unter **Einstellungen → Katalog und Metadaten** sehen Sie den TMDB-Status und **Verbindung prüfen**. Das Schlüsselfeld erscheint nur, wenn der Server keinen Zugriff hat.

- **Automatisch · Genauer Titel und Jahr.** Verifizierte Übereinstimmungen ermöglichen die Ausgabeorganisation und den Metadatenexport. Mehrdeutige Ergebnisse erfordern eine Überprüfung.
- **Die Aufzeichnung öffnen, nach dem Titel suchen, das Jahr überprüfen und die Jahreszeit und Episode für eine Serie angeben.**

Metadaten exportieren erzeugt NFO-Dateien und Bilder neben dem Video. Organisieren Sie Ausgabegruppen nach Inhalten und exportieren Sie den Datensatz. Kompatible Bibliotheken können diese separaten Dateien lesen.

Die App bewahrt vorhandene NFO-Dateien und Bilder, speichert und verwendet Poster und Episoden-Stills. Metadaten auffrischen sucht nach ausstehenden Übereinstimmungen und aktualisiert Datensätze, die eine neue Katalogüberprüfung erfordern.

Daten und Kunstwerke stammen von TMDB. HWEncoderX verwendet die TMDB-API und wird von TMDB nicht unterstützt oder zertifiziert.

### KI-Unterstützung

AI ist optional. In Einstellungen konfigurieren Sie einen HTTPS Chat Completions Provider, sein Modell und den API-Schlüssel. Speichern Sie die Einstellungen, überprüfen Sie die Verbindung und aktivieren Sie die KI-Unterstützung. Wählen Sie unter **Modell** ein Modell des Anbieters aus. Ist die Liste nicht verfügbar, geben Sie den Namen manuell ein.

AI schlägt einen Titel und ein Jahr aus dem Dateinamen vor. Es unterstützt die manuelle Suche und ISO-Identifikation, wenn die reguläre Suche fehlschlägt. TMDB liefert den bestätigten Datensatz. Die Texterkennung läuft lokal auf dem Bildschirm. Die AI-Anfrage sendet den Dateinamen.

### Telegram

In Einstellungen → Telegrammbenachrichtigungen geben Sie das Bot-Token und die Chat- oder Kanal-ID ein. Wählen Sie Ereignisse aus, aktivieren Sie Benachrichtigungen und speichern Sie. Beim ersten Aktivieren der Benachrichtigungen sendet der Bot eine Willkommensnachricht mit dem HWEncoderX-Logo. Sie können es speichern und in @BotFather als Profilbild des Bots verwenden. Mit **Test senden** erhalten Sie es erneut.

Eine Vervollständigungsnachricht kann Artwork, Formate, GPU, Input- und Output-Größen und die Größenänderung enthalten. Eine Reihe von ISO-Titeln erzeugt eine Zusammenfassung, wenn sie fertig ist. Benachrichtigungen verwenden die Serverdatensätze und Telegrammnachrichten sind in Spanisch.

## GPU-Beschleunigung und HDR

HWEncoderX testet jede GPU mit dem installierten Treiber und Encoder. Verfügbare Optionen hängen vom Gerät und der Datei ab. Wählen Sie in den Einstellungen eine GPU aus oder verwenden Sie die automatische Zuweisung. Jede physische GPU kann einen Videojob gleichzeitig verarbeiten. Intel QSV und VAAPI können sich die gleiche Karte teilen.

Die Konvertierung erfordert kompatibles Decodieren, Filtern und Kodieren. Der Kopiermodus behält das Video ohne erneute Kodierung. Die GPU-Beschleunigung zeigt Aktivität, Ressourcen und Kompatibilitätsdetails an. Die optionale Kalibrierung verwendet Clips aus der Bibliothek.

Für HDR10, HDR10+ und Dolby Vision überprüfen Sie den verfügbaren Konservierungspfad. Dolby Vision 8.1 und HDR10+ erfordern verifizierte 10-Bit HEVC im MKV. Profile mit Erweiterungsschichten erfordern möglicherweise Keep-Video. Wählen Sie für die SDR-Konvertierung eine Tone-Mapping-Methode. Überprüfen Sie den Ausgabebereich in den Ergebnisdetails.

## Fehlerbehebung

| Symptom | Überprüfung |
| --- | --- |
| Der Ordner erscheint leer | Überprüfen Sie das NAS-Halter, den Eingabepfad und die Berechtigungen. |
| Ein Video kommt nicht in die Warteschlange | Überprüfen Sie die erste Übereinstimmungsregel, Codecs, Formate, Reichweite und Schwellenwerte. |
| Eine ISO wird nicht verarbeitet | Überprüfen Sie, ob ISO und der Codec für jeden Titel aktiviert sind, und überprüfen Sie die vorgeschlagenen Titel. |
| Der Datensatz erscheint in einer anderen Sprache | Warten Sie, bis die Übersetzung geladen ist. Überprüfen Sie TMDB und Datenverfügbarkeit für diese Sprache. |
| Ein Film braucht noch Identifikation | Bestätigen Sie den Titel und das Jahr in Processed. Für eine serie, überprüfen sie auch die saison und episode. |
| Ein Job scheitert beim Erhalt von HDR | Überprüfen Sie die verfügbaren Pfad- und Fehlerdetails unter Probleme. |
| Einsparungen erscheinen ohne zusätzlichen freien Speicherplatz | Die Reduktion vergleicht die Ausgabegrößen mit den beibehaltenen Originalen. |
| Die Charts zeigen Null | Transcoding-Metriken spiegeln die aktuelle Aktivität wider. |

## Sprachpflege

Die Sprachauswahl befindet sich in `hwencoderx/static/index.html`. Das Skript `i18n.js` lädt JSON-Wörterbücher aus `static/locales/` und nutzt Spanisch als Ausgangssprache. Behalten Sie Platzhalter wie `{v1}` bei und prüfen Sie die barrierefreien Beschriftungen.

Die API empfängt `X-HWEncoderX-Language`. Das Modul `catalog.py` ordnet den Sprachcode dem TMDB-Gebietsschema zu. Das Modul `library.py` speichert Übersetzungen in `localized_catalog` getrennt von bestätigten Treffern. Der Abruf erfolgt im Hintergrund. Bei vorübergehenden Fehlern wird er nach fünf Minuten wiederholt.

Ergänzen Sie für eine neue Sprache die Auswahl, ein JSON-Wörterbuch und das Gebietsschema in `catalog.LANGUAGES`. Prüfen Sie Sprachwechsel, Speicherung, dynamische Meldungen und die mobile Ansicht. Testen Sie einen Film und eine Folge mit TMDB und lokalen Metadaten.

```bash
python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

Die GPU-Profilvalidierung umfasst Tests und Qualitätsmessungen, in der technischen Referenz werden Bereitstellung, Abhängigkeiten und Konfigurationsvariablen erläutert. [Validierung des GPU-Profils](validacion-perfiles-gpu.md) [Technischer Bezugspunkt](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md)
