# HWEncoderX · Benutzer- und Administratorhandbuch

HWEncoderX konvertiert Videos sowie Blu-ray- und UHD-ISO-Abbilder mit der GPU des Servers. Die Originale werden aus einem Ordner gelesen, jedes Ergebnis wird geprüft und in einem anderen Ordner gespeichert. Originale werden nie verändert oder gelöscht.

Das Handbuch folgt dem Ablauf der Nutzung: Anwendung installieren, das erste Video konvertieren, Regeln anlegen und die Warteschlange mit einer oder mehreren GPUs arbeiten lassen. Hilfe zu einer bestimmten Meldung steht unter [Fehlerbehebung](#fehlerbehebung).

## Server einrichten

Am Ende dieses Abschnitts antwortet die Anwendung auf Port 8098, liest die Originale und kann Ergebnisse speichern. Es gibt zwei Installationswege:

- **Unter Proxmox VE 9.1 oder neuer** über den Katalog von [OCI manager Apps in ProxMenux](#proxmenux-oci-manager-apps). Dabei entsteht ein LXC-Container, Docker ist nicht nötig.
- **Auf einem Linux-Server (amd64) mit Docker** über [Docker Compose](#docker-compose).

In beiden Fällen werden drei Ordner verwendet:

| Inhalt | Pfad im Container | Zugriff |
| --- | --- | --- |
| Originale | `/input` | Nur Lesen |
| Ergebnisse | `/output` | Lesen und Schreiben |
| Konfiguration, Warteschlange, Konten und Cover | `/config` | Lesen und Schreiben |

Eingabe und Ausgabe müssen voneinander unabhängige Ordner sein: Keiner darf im anderen liegen. Der Ordner `/config` bleibt bei Aktualisierungen erhalten und sollte in die Backups aufgenommen werden.

Die Oberfläche funktioniert auch ohne GPU. Dateien lassen sich ansehen, Einstellungen ändern und Aufträge mit **Video beibehalten** ausführen. Zum Konvertieren und Neukomprimieren ist eine GPU erforderlich, die Intel Quick Sync, NVIDIA NVENC oder VAAPI unterstützt.

### ProxMenux OCI manager Apps

HWEncoderX ist eine Anwendung des Katalogs. Der Assistent schlägt alle Werte vor und fragt nur nach Ordnern, Netzwerk und GPU.

**Voraussetzungen**

- Der Ordner mit den Videos muss auf dem Proxmox-Knoten erreichbar sein. Liegt er auf einem NAS, die Freigabe zuerst auf dem Knoten einbinden.
- Für NVIDIA-Karten den Treiber und das NVIDIA Container Toolkit auf dem Knoten installieren. Das [NVIDIA-Installationsprogramm von ProxMenux](https://proxmenux.com/de/docs/oci-manager/hardware/) richtet beides ein.

**Installation**

1. Im ProxMenux-Menü **OCI manager Apps (Technology Preview)** öffnen und **Suchanwendungen** wählen. `HWEncoderX` eingeben und die Anwendung auswählen. Sie ist auch unter **Alle Anwendungen** in der Kategorie **Medien und Streaming** zu finden. Falls sie fehlt, **Katalog aktualisieren** verwenden.
2. **Installieren mit Standardeinstellungen** wählen.
3. Die Fragen des Assistenten beantworten:

    | Frage | Angabe |
    | --- | --- |
    | **Speicher für den Container und seine Daten** | Der Proxmox-Speicher, in dem der Container angelegt wird. Erscheint nur, wenn es mehrere gibt. |
    | **Host Path für /input** | Der Ordner des Knotens mit den Originalen. Vorgeschlagen wird `/mnt/oci-shared/hwencoderx/input`. Er wird schreibgeschützt eingebunden. |
    | **Wo zu lagern /output** | **Containervolumen (in Backups enthalten)** legt eine Festplatte mit 128 GB an, deren Größe sich ändern lässt. **Hostverzeichnis (nicht in Proxmox-Backups enthalten)** speichert die Ergebnisse in einem Ordner des Knotens, zum Beispiel auf dem NAS. |
    | IPv4-Adresse | DHCP oder eine feste Adresse. |
    | **GPU für die Videoverarbeitung** | Die Karten, die der Container erhält, gemäß der folgenden Tabelle. |
    | **Beginnen Sie mit Proxmox** und **Start nach Abschluss** | Ob der Container mit dem Knoten und nach der Installation startet. |
    | Watchdog | Ob ProxMenux die Anwendung bei einem Ausfall neu startet. |

4. Bietet der Assistent an, den Zugriff auf den Ausgabeordner einzurichten, zustimmen. Meldet er, dass HWEncoderX die Originale nicht lesen kann, den Pfad notieren und die [Ordnerberechtigungen](#ordnerberechtigungen) setzen.
5. Die **Zusammenfassung der Installation** prüfen und bestätigen.

Zum Schluss werden die Adresse der Anwendung, der Benutzer `admin` und sein zufällig erzeugtes **Passwort** angezeigt. Es wird für die [erste Anmeldung](#administratoren) benötigt und sollte notiert werden.

**Auswahl der GPU**

Der Assistent bietet nur die Optionen an, die auf dem Knoten möglich sind, und schlägt die umfassendste vor.

| Option | Karten, die der Container erhält |
| --- | --- |
| **Intel Quick Sync / AMD VA-API** | Alle Karten von Intel und AMD |
| **NVIDIA NVENC** | Alle NVIDIA-Karten des Knotens |
| **Intel / AMD + NVIDIA** | Alle oben genannten |
| **Nur Weboberfläche (ohne GPU)** | Keine. Karten können später hinzugefügt werden. |

Soll eine NVIDIA-Karte für eine andere Anwendung frei bleiben, sie [in HWEncoderX reservieren](#gpu-reservieren).

Mit **Installieren mit erweiterten Einstellungen** lassen sich zusätzlich das Anfangspasswort, die CPU-Kerne, der Arbeitsspeicher, die Größe der Festplatten, das Netzwerk und die zugewiesenen Intel- oder AMD-Karten festlegen. Standardmäßig entsteht ein unprivilegierter Container mit 2 Kernen, 2 GB Arbeitsspeicher, 8 GB Systemfestplatte und einem Volume von 8 GB für `/config`.

Dieselbe Anwendung kann auch im Tab **Menux** von ProxMenux Monitor installiert werden.

### Docker Compose

Das Image wird auf [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) als `macrimi/hwencoderx:latest` und in der [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) als `ghcr.io/macrimi/hwencoderx:latest` veröffentlicht. In beiden Registries ist es identisch.

**Installationsverzeichnis anlegen**

```bash
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

Der Befehl speichert das erste Passwort für `admin` in `.env`. In dieser Datei lassen sich auch Pfade und Gruppen-IDs für den Server festlegen. Bei einem anderen Ausgabeordner benötigt Benutzer 10001 dort Schreibrechte.

| Variable | Wert |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Anfangspasswort von `admin`, 8 bis 256 Zeichen |
| `BIND_ADDRESS` | IP-Adresse des Servers im lokalen Netzwerk. Mit `127.0.0.1` ist der Zugriff nur vom Server selbst möglich. |
| `INPUT_PATH`, `OUTPUT_PATH` | Ordner für die Originale und für die Ergebnisse |
| `MEDIA_GID` | Numerische Gruppe, die die Originale lesen darf |
| `RENDER_GID`, `VIDEO_GID` | Numerische Gruppen der Intel- und AMD-Geräte, zu ermitteln mit `stat -c '%n %g' /dev/dri/*` |

Um vorhandene Videoordner zu verwenden, diese Zeilen in `.env` einfügen und die Pfade anpassen.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

Den Reiter für die eigene Hardware wählen und das vollständige Beispiel als `compose.yaml` im selben Verzeichnis wie `.env` speichern.

=== "Intel / AMD"

    ```yaml
    --8<-- "intel-amd.yaml"
    ```

=== "NVIDIA"

    ```yaml
    --8<-- "nvidia.yaml"
    ```

=== "Intel / AMD + NVIDIA"

    ```yaml
    --8<-- "mixed.yaml"
    ```

=== "Nur Weboberfläche (ohne GPU)"

    ```yaml
    --8<-- "web.yaml"
    ```

Für NVIDIA werden auf dem Server der Treiber, das NVIDIA Container Toolkit und dessen CDI-Spezifikation benötigt. Compose begrenzt die Anwendung auf 2 Kerne und 2 GB Arbeitsspeicher. Bei mehreren GPUs `HWENCODERX_CPUS` und `HWENCODERX_MEMORY` erhöhen.

**Das Image herunterladen und die Anwendung starten**

```bash
docker compose pull
docker compose up -d
```

### Ordnerberechtigungen

HWEncoderX läuft unter einem Benutzer ohne besondere Rechte, der die Originale lesen und in die Ausgabe schreiben können muss. Seine Nummer hängt von der Installation ab:

| Installation | Benutzer aus Sicht des Servers |
| --- | --- |
| Docker | `10001` |
| ProxMenux, unprivilegierter Container | `110001` |

Bei einem unprivilegierten Container addiert Proxmox 100000 zur Nummer jedes Benutzers. Deshalb ist der Benutzer 10001 der Anwendung auf dem Knoten der Benutzer 110001.

ACL-Regeln geben diesem Benutzer Zugriff, ohne den Eigentümer oder die Rechte anderer zu ändern. Die Pfade anpassen und diese Befehle auf dem Proxmox-Knoten ausführen. Falls `setfacl` fehlt, das Paket `acl` installieren.

```bash
# Originale lesen
setfacl -R -m u:110001:rX /mnt/videos
setfacl -R -d -m u:110001:rX /mnt/videos

# Ausgabe lesen und schreiben
setfacl -R -m u:110001:rwX /mnt/konvertiert
setfacl -R -d -m u:110001:rwX /mnt/konvertiert
```

Die zweite Zeile jedes Paars überträgt dieselbe Berechtigung auf später hinzugefügte Dateien. Bei Docker `10001` statt `110001` verwenden.

Folgende Fälle sind zu beachten:

- **Übergeordnete Ordner.** Der Benutzer muss alle Ordner des Pfads durchlaufen können. Ist einer davon gesperrt, `setfacl -m u:110001:x` auf diesen Ordner anwenden.
- **CIFS/SMB-Freigaben.** Die Berechtigungen werden beim Einbinden der Freigabe festgelegt, mit den Optionen `uid=110001,gid=110001` oder mit `file_mode` und `dir_mode`.
- **NFS-Freigaben.** Die Berechtigungen werden auf dem NAS vergeben.
- **ZFS.** Das Dataset benötigt `acltype=posixacl`.

Ordner, die ProxMenux während der Installation anlegt, haben bereits den richtigen Eigentümer.

### Administratoren

Im Browser `http://` gefolgt von der Serveradresse und Port `8098` öffnen und als `admin` mit dem Anfangspasswort anmelden.

Unter **Einstellungen → Administratoren**:

- Neben dem eigenen Konto **Passwort ändern** wählen. Das neue Passwort (8–256 Zeichen) zweimal eingeben und mit **Speichern** bestätigen. Alle Sitzungen dieses Kontos enden. Mit demselben Benutzernamen und dem neuen Passwort erneut anmelden.
- **Administrator hinzufügen** legt ein weiteres Konto mit denselben Rechten an.
- **Löschen** entfernt ein Konto und beendet seine Sitzungen. Beim eigenen, gerade angemeldeten Konto erscheint die Schaltfläche nicht.

Das Anfangspasswort gilt nur, solange `/config/admins.json` nicht existiert. Die Sitzung endet 30 Minuten nach dem Schließen oder Ausblenden der Seite, spätestens aber nach 12 Stunden.

### Zugriff über HTTPS

Für den Zugriff von außerhalb des lokalen Netzwerks die Anwendung über einen Reverse-Proxy mit HTTPS veröffentlichen und `HWENCODERX_SECURE_COOKIES=1` setzen. Mit dieser Variable sendet der Browser die Sitzung nur über verschlüsselte Verbindungen. Eine Anmeldung direkt über `http://` ist dann nicht mehr möglich.

- **ProxMenux.** **Verwalten installierter OCI-Anwendungen** öffnen, HWEncoderX wählen und dann **Ändern: Ressourcen, Netzwerk, Pfade und GPU bearbeiten** und **Variablen**.
- **Docker Compose.** Die Variable in `.env` eintragen und `docker compose up -d` erneut ausführen.

`FORWARDED_ALLOW_IPS` gibt die Adresse des Proxys an. Bei Docker ist die Adresse anzugeben, die der Container sieht: das Gateway seines Docker-Netzwerks, wenn der Proxy auf dem Server läuft, oder die IP-Adresse des Proxy-Containers. So erkennt die Anwendung beim Begrenzen der Anmeldeversuche die tatsächliche Adresse jedes Besuchers.

<span id="erster-auftrag"></span>

## Das erste Video verarbeiten

Bei diesem Ablauf wird eine einzelne Datei konvertiert, sodass sich das Ergebnis beurteilen lässt, bevor die gesamte Bibliothek verarbeitet wird.

1. Unter **GPU-Beschleunigung** prüfen, ob die Karte als **Frei** angezeigt wird. **GPU prüfen** wiederholt die Tests, zum Beispiel nach einem Treiberwechsel.
2. Unter **Konvertierungsprofil** das Standardprofil überprüfen: Ausgabecodec, Qualität und Spuren. Nach Änderungen **Profil speichern** wählen.
3. Unter **Dateien** auf **Aktualisieren** klicken und ein Video öffnen.
4. Mit **Einstellungen testen** [eine Szene vergleichen](#vergleich) oder mit **Verarbeiten** das gesamte Video konvertieren.
5. Den Fortschritt unter **Aktivität** verfolgen. Danach erscheint das Video unter **Abgeschlossen**.
6. Unter **Verarbeitet** das Ergebnis öffnen, um Einsparung, Spuren und Titeldaten zu sehen. Dort lässt es sich herunterladen oder mit **Erneut verarbeiten** noch einmal konvertieren.

Der Name der Ausgabedatei nennt das Format, zum Beispiel `Film_HEVC_SDR.mkv`. Haben zwei Originale denselben Namen, etwa `Film.avi` und `Film.mkv`, wird das zweite Ergebnis nummeriert. Auch eine neue Version ersetzt die vorherige nicht.

Stimmen Titel und Jahr exakt mit TMDB überein, wird das Ergebnis im Ordner seines Films oder seiner Serie unter dem Namen aus dem [Katalog](#katalog-und-metadaten) gespeichert.

**Nettoreduzierung** vergleicht die Größe der Ergebnisse mit der ihrer Originale. Solange beide aufbewahrt werden, wird auf der Festplatte kein Platz frei.

## Konvertierungsregeln

Mit Regeln wird jede Art von Video unterschiedlich behandelt, zum Beispiel H.264 konvertiert und HEVC unverändert gelassen. Angelegt werden sie unter **Konvertierungsprofil** mit **+ Neue Regel**.

Jede Datei durchläuft die aktiven Regeln von oben nach unten und verwendet die erste, die zutrifft. **Wenn keine Regel zutrifft** legt fest, was mit den übrigen Dateien geschieht: **Standardprofil verwenden** oder **Datei überspringen**.

Eine Regel besteht aus zwei Teilen:

1. **Zu verarbeitende Dateien.** Eingabecontainer und Eingabecodecs, Dynamikumfang, Größe und Bitrate. **Videos überspringen, die dem Profil bereits entsprechen** verhindert, dass Videos im gewählten Format noch einmal kodiert werden. Mit dem perzeptuellen Modus oder einem Kompressionsziel hat die Option keine Wirkung: In diesen Fällen unter **Videocodecs der Eingabe** die Codecs abwählen, die nicht verarbeitet werden sollen.
2. **Verarbeitung.** Vorgang, Ausgabeformat, Qualität, Spuren und [GPUs](#mehrere-gpus-gleichzeitig).

| Vorgang | Ergebnis | Beispiel |
| --- | --- | --- |
| **Video konvertieren** | Kodiert in den gewählten Codec und erlaubt Änderungen an Auflösung, Farbe und Filtern | H.264 in H.265 |
| **Video neu komprimieren** | Kodiert erneut mit dem Codec und den Eigenschaften des Originals | HEVC 4K in HEVC 4K |
| **Video beibehalten** | Kopiert das Video ohne erneute Kodierung und wendet die Auswahl von Spuren und Container an | Audiospuren aus einer MKV entfernen |

Änderungen gelten für künftige Aufträge und Wiederholungen. Ein Video, das bereits in der Warteschlange steht, behält die Regel und die GPUs, die beim Hinzufügen galten. Bei den Titeln einer ISO werden die Regel und die GPUs beim Extrahieren gewählt. Um die neuen zu übernehmen, zuerst **Wartende abbrechen** und danach **In die Warteschlange zurücksetzen** unter **Probleme** wählen.

### Beispielregeln

| Regel | Eingabe | Vorgang und Ausgabe |
| --- | --- | --- |
| H.264 in H.265 | MKV mit H.264 | **Video konvertieren**, HEVC, MKV, ursprüngliche Auflösung |
| Blu-ray | ISO mit H.264 | **Video konvertieren**, HEVC, MKV, gewählte Sprachen |
| UHD | ISO oder MKV mit HEVC | **Video neu komprimieren**, der Dynamikumfang bleibt erhalten |
| Sprachen auswählen | MKV mit beliebigem Codec | **Video beibehalten** und Spuren filtern |

**Eine Regel testen: H.265-MKV mit der gewünschten Audiosprache**

1. Unter **Konvertierungsprofil** → **+ Neue Regel** einen Namen vergeben. Als Eingabe nur MKV und H.265 / HEVC auswählen. Die Regel vor allgemeineren Regeln mit denselben Treffern einordnen.
2. **Video neu komprimieren** wählen, **Perzeptueller Modus** aktivieren und Bildschirm und Sitzabstand einstellen. Unter Audio **Nach Sprachen filtern** und die gewünschte Sprache wählen. Untertitel separat einstellen. Mit **Regel speichern** speichern.
3. Unter **Dateien** die Liste aktualisieren, eine passende MKV öffnen und den Regelnamen prüfen. Mit **Einstellungen testen** eine bewegte Szene vergleichen. Details und Größe prüfen, die einzelne Datei verarbeiten und vor dem Aktivieren der Automatik die Tonspuren der Ausgabe kontrollieren.

Findet die Analyse bei einer vollständigen HEVC-MKV keine Einstellung für Qualität und Einsparung, entfernt der Filter aber eine Tonspur, wird das Originalvideo mit den gewählten Spuren kopiert. Nur eine kleinere Ausgabe wird gespeichert. Entfällt keine Tonspur, wird die Datei übersprungen. Für ISO-Titel gilt der Abschnitt zu Disc-Abbildern.

| Ziel | Vorgang | Qualität und Größe |
| --- | --- | --- |
| Auf den Bildschirm abstimmen | **Video konvertieren** / **Video neu komprimieren** | **Perzeptueller Modus** bestimmt die Qualität und deaktiviert Qualitätsmodus und Kompressionslimit. |
| Qualität vorgeben | **Video konvertieren** / **Video neu komprimieren** | Automatische Vorgabe oder manueller Qualitätswert, optional mit kompatiblem Kompressionsziel. |
| Video-Bitrate um 25 % senken | **Video konvertieren** / **Video neu komprimieren** | Perzeptuellen Modus ausschalten, Bitratenreduktion wählen, 25 eintragen und für dieses Ziel allein den Qualitätsmodus ausschalten. |
| Spuren ohne Neukodierung entfernen | **Video beibehalten** | Container und Sprachen wählen. Qualität und Bitrate werden nicht eingestellt. |

Die verfügbaren Optionen hängen von GPU, Codec und Farbtiefe ab. Ein manueller Qualitätswert lässt sich nur mit einem Ziel kombinieren, wenn die GPU dies unterstützt.

**Ausgabeauflösung** steht bei **Video konvertieren** zur Verfügung. **Original** behält die Abmessungen bei, und Obergrenzen wie 1080p wahren das Seitenverhältnis. Wird die Auflösung eines HDR-Videos verringert, wird es in SDR konvertiert. Bei Fernsehaufnahmen oder DVDs mit horizontalen Linien in Bewegungen **Deinterlacing** aktivieren und einen Ausschnitt testen.

### Spuren und Container

Unter **Audio und Untertitel** können alle Spuren beibehalten oder mit **Nach Sprachen filtern** ausgewählt werden. Der Filter richtet sich nach der in der Datei angegebenen Sprache und behält Spuren ohne bekannte Sprache immer bei. Wird die Standard-Audiospur ausgeschlossen, tritt die erste beibehaltene Audiospur mit erkannter Sprache an ihre Stelle.

Beibehaltene Spuren werden ohne erneute Kodierung kopiert. Welche möglich sind, hängt vom Container ab:

| Container | Audio | Untertitel |
| --- | --- | --- |
| **MKV** | Fast alle Formate. LPCM-Audio von Blu-ray und DVD wird verlustfrei als Standard-PCM gespeichert. | Textuntertitel sowie grafische Untertitel von Blu-ray und DVD. Textuntertitel aus MP4 werden als SRT gespeichert. |
| **MP4** | AAC, AC-3, E-AC-3, MP3 und ALAC | MP4-Text |

MKV unterstützt weder Teletext noch CEA-608, TTML oder XSUB. Passt eine gewählte Spur nicht in den Container, wird der Auftrag nicht fortgesetzt, und die Meldung nennt die Spur. Abhilfe schafft es, MKV zu wählen oder die Sprache der Spur auszuschließen.

### Übersprungene Videos

Ein übersprungenes Video ist kein Fehler: Die Anwendung hat festgestellt, dass es nicht verarbeitet werden soll oder dass es sich nicht lohnt. Unter **Dateien** zeigt der Filter **Übersprungen** für jedes Video den Grund an. **Aktivität → Übersprungen** enthält nur Videos, die erst nach der Aufnahme in die Warteschlange verworfen werden, zum Beispiel weil die Ausgabe größer als das Original ist.

| Grund | Was zu prüfen ist |
| --- | --- |
| Container, Eingabecodec oder Dynamikumfang deaktiviert | **Zu verarbeitende Dateien** in der Regel oder im Profil |
| Eingabegröße oder Videobitrate der Eingabe erfüllt die Bedingung nicht | Die Grenzen unter **Größe und Bitrate der Eingabe** |
| **Video neu komprimieren** ist für den Codec nicht verfügbar | **Video konvertieren** für diesen Codec verwenden. Unter **Videocodecs der Eingabe** ist er ausgegraut. |
| Keine Regel trifft auf die Datei zu | **Wenn keine Regel zutrifft** |
| Entspricht bereits dem Ausgabeprofil | **Videos überspringen, die dem Profil bereits entsprechen** |
| Die Datei enthält bereits nur die gewählten Spuren | Es gibt keine Spuren zu entfernen |
| Die Ausgabe ist größer oder überschreitet die Videobitrate des Originals | Die gewählte Qualität ist für diese Datei zu hoch. **Kompression bevorzugen** oder den perzeptuellen Modus testen. |
| Keine Einstellung erfüllt das Qualitätsziel und verkleinert die Datei | Das Original ist für diesen Bildschirm und Abstand bereits stark komprimiert |

Um eine Datei zu verarbeiten, die von den Regeln ausgeschlossen wird, die Regel oder das Profil ändern, unter **Dateien** auf **Aktualisieren** klicken und danach **Verarbeiten** wählen. Wurde das Video erst nach der Aufnahme in die Warteschlange übersprungen, heißt die Schaltfläche **Erneut versuchen**.

<span id="gpu-beschleunigung-und-hdr"></span>

## Mehrere GPUs gleichzeitig

Sind mehrere Karten vorhanden, konvertiert HWEncoderX auf jeder ein Video. Einzurichten ist dafür nichts: **GPU-Beschleunigung** erkennt und testet alle Karten, die der Container erhält, auch wenn sie von verschiedenen Herstellern stammen.

**Videos gleichzeitig** erscheint, sobald es mehr als eine Karte gibt. **Automatisch · Eines pro GPU** nutzt alle aktivierten Karten. Eine kleinere Zahl begrenzt die Last des Servers. Jede GPU konvertiert nur ein Video, daher bringt eine Zahl über der Anzahl der Karten keine weiteren Aufträge.

| Status | Bedeutung |
| --- | --- |
| **Frei** | Wartet auf einen passenden Auftrag. |
| **Wird konvertiert** | Verarbeitet ein Video. |
| **Reserviert** | Erhält keine neuen Aufträge. |
| **Nicht verfügbar** | Antwortet nicht oder besteht den Kodierungstest nicht. |
| **Wird geprüft…** | Die Funktionen werden gerade getestet, oder eine Kalibrierung läuft. |

Eine frei werdende GPU übernimmt den ältesten Auftrag, den sie ausführen kann. Ein Video, das eine belegte Karte benötigt, hält die übrigen nicht auf. **Video beibehalten** und die Extraktion von ISO-Titeln nutzen keine GPU und laufen nacheinander.

### GPU reservieren

Eine reservierte Karte bleibt für eine andere Anwendung frei, zum Beispiel für einen Medienserver. Dazu unter **GPU-Beschleunigung** ihren Schalter ausschalten. Läuft auf ihr gerade eine Konvertierung, wird diese abgeschlossen, danach folgen keine weiteren.

Die Reservierung bleibt bestehen, bis der Schalter wieder eingeschaltet wird. Sind alle Karten reserviert, wartet die Warteschlange.

### GPUs eines Profils auswählen

Standardmäßig verwendet jedes Video die erste freie und kompatible GPU. Um eine Art von Video bestimmten Karten zuzuweisen, die Regel oder das Standardprofil öffnen und **GPUs für die Verarbeitung** auf **GPUs auswählen** umstellen. Eine oder mehrere Karten markieren.

So lassen sich zum Beispiel HDR-Videos an die leistungsstärkste Karte schicken, während für den Rest **Automatisch · Jede aktivierte GPU** gilt. Die Videos einer Regel verwenden nur die markierten GPUs. Sind diese reserviert oder antworten sie nicht, warten die Videos.

Die Option erscheint ab zwei Karten und wird bei **Video beibehalten** nicht angezeigt.

### Wenn eine GPU nicht mehr antwortet

Schlägt eine Konvertierung fehl, testet die Anwendung die Karte mit einem erzeugten Video:

- **Die Karte antwortet nicht.** Der Auftrag kehrt in die Warteschlange zurück und läuft auf einer anderen kompatiblen GPU weiter. Die Karte wechselt zu **Nicht verfügbar**, wird alle paar Minuten geprüft und erhält wieder Aufträge, sobald sie antwortet. Telegram meldet beide Wechsel, wenn **Probleme** aktiviert ist.
- **Die Karte funktioniert.** Die Ursache liegt in der Datei oder in den Einstellungen. Tritt der Fehler beim Vorbereiten der Konvertierung auf, wird ein anderer kompatibler Pfad versucht. Eignet sich keiner, erscheint das Video unter **Probleme**. Tritt der Fehler während der Konvertierung auf, erscheint es direkt unter **Probleme**.

Derselbe Auftrag kehrt aus diesem Grund höchstens zweimal in die Warteschlange zurück.

### Karten hinzufügen oder entfernen

Werden Karten im Server ausgetauscht, müssen sie auch dem Container zugewiesen werden:

- **ProxMenux.** **Verwalten installierter OCI-Anwendungen** öffnen, HWEncoderX und **Ändern: Ressourcen, Netzwerk, Pfade und GPU bearbeiten** wählen. Unter **Beschleunigung** die passende Option auswählen, dann **Prüfen und anwenden** wählen und bestätigen. Auf derselben Seite geben **CPU-Kerne** und **RAM in MiB** einem Container mit mehreren GPUs mehr Ressourcen.
- **Docker Compose.** Bei einem GPU-Wechsel `compose.yaml` anpassen und `docker compose up -d` ausführen.

## Warteschlange

Die Warteschlange enthält die ausstehenden Videos und verteilt sie auf die GPUs. Gesteuert wird sie unter **Aktivität**, wo die Aufträge in **Aktiv**, **Abgeschlossen**, **Probleme** und **Übersprungen** unterteilt sind.

### Videos hinzufügen

| Weg | Wann er sich eignet |
| --- | --- |
| **Dateien → Verarbeiten** | Für ein bestimmtes Video |
| **Ordner scannen** | Um alles, was zu den Regeln passt, auf einmal hinzuzufügen |
| **Automatikmodus** | Um neue Videos ohne Eingriff zu verarbeiten. Gesucht wird alle 30 Sekunden. |

**Ordner scannen** öffnet ein Bestätigungsfenster mit dem Ordner, der Anzahl der Dateien und den Profilen, die angewendet werden. **Zur Warteschlange hinzufügen** startet den Scan. Videos, die bereits im Verlauf stehen, werden nicht erneut hinzugefügt.

Eine Datei, die noch kopiert wird, kommt hinzu, sobald sie sich 30 Sekunden lang nicht geändert hat. Wird der Automatikmodus ausgeschaltet, endet die Suche, und die Aufträge in der Warteschlange laufen weiter.

### Anhalten, abbrechen und wiederholen

- **Warteschlange anhalten.** Laufende Videos werden abgeschlossen, neue beginnen nicht. Die Pause bleibt nach einem Neustart bestehen. **Warteschlange fortsetzen** hebt sie auf. Vergleiche mit **Einstellungen testen** werden auch während der Pause erstellt.
- **Wartende abbrechen.** Entfernt nach einer Bestätigung alle wartenden Aufträge. Laufende werden fortgesetzt. Um einen davon zu beenden, in seiner Zeile **Abbrechen** wählen.
- **Fehlgeschlagene wiederholen.** Fügt unter **Probleme** die fehlgeschlagenen und unterbrochenen Aufträge wieder hinzu, deren Original sich nicht geändert hat.
- **In die Warteschlange zurücksetzen.** Holt unter **Probleme** die abgebrochenen Aufträge zurück, deren Original sich nicht geändert hat.

### Wartende Aufträge

Kann ein Auftrag nicht beginnen, erscheint unter **Aktivität** der Hinweis **Die Warteschlange wartet.** oder, wenn gerade andere Videos konvertiert werden, **Einige Videos warten.** Darunter steht der Grund für den ersten Auftrag, der nicht beginnen kann: Der Speicherplatz reicht nicht, die GPUs sind reserviert oder antworten nicht, oder auf der Karte ist kein Speicher frei. Die übrigen Aufträge laufen weiter.

Ist der Eingabeordner leer oder nicht verfügbar oder antwortet der Ausgabeordner nicht, wartet die gesamte Warteschlange. In allen Fällen beginnen die Aufträge von selbst, sobald der Grund entfällt.

### Freier Speicherplatz

Vor dem Start prüft jeder Auftrag den Speicherplatz des Ausgabeordners:

| Auftrag | Ungefähr benötigter freier Speicherplatz |
| --- | --- |
| Übliche Konvertierung | Das 1,2-Fache der Originalgröße |
| HEVC in MKV mit Erhalt von HDR10, HDR10+ oder Dolby Vision | Das 3,5-Fache der Originalgröße |
| Titel einer ISO | Die Größe des Titels, zusätzlich zu den obigen Werten |

Der perzeptuelle Modus benötigt außerdem temporären Speicherplatz in `/tmp` auf der Festplatte des Containers: rund 3 GB pro Analyse und bis zu 5 GB bei 4K-Videos mit 50 oder 60 Frames pro Sekunde. Die Analysen laufen nacheinander, daher steigt diese Menge nicht mit der Anzahl der GPUs. Die von ProxMenux vorgeschlagene Festplatte mit 8 GB berücksichtigt diesen Bedarf.

Reicht der Platz nicht, wartet der Auftrag. Er schlägt nur fehl, wenn er mehr benötigt, als auf die gesamte Ausgabefestplatte passt.

### Neustarts und Stromausfälle

Wartende Aufträge bleiben nach einem Neustart des Containers oder einem Stromausfall in der Warteschlange. Was mit den laufenden geschieht, hängt vom Modus ab:

| Automatikmodus | Unterbrochene Konvertierung |
| --- | --- |
| Aktiviert | Kehrt in die Warteschlange zurück und beginnt von vorn, höchstens zweimal |
| Deaktiviert | Erscheint unter **Probleme**, wo **Fehlgeschlagene wiederholen** zur Verfügung steht |

Unvollständige Dateien werden beim Start gelöscht. Ein vor der Unterbrechung gespeichertes Ergebnis gilt als abgeschlossen. Testausschnitte aus **Einstellungen testen** werden nicht fortgesetzt.

### Prüfungen vor dem Speichern

Ein Ergebnis erscheint erst im Ausgabeordner, wenn es vollständig ist. Vorher wird geprüft, ob:

- Dauer, Ende des Videos und Anzahl der Frames dem Original entsprechen;
- alle gewählten Spuren vorhanden sind;
- die HDR-Metadaten erhalten sind, sofern das Profil es verlangt;
- sich das Original während der Konvertierung nicht geändert hat.

Vorhandene Dateien werden nie überschrieben, auch nicht auf exFAT-Datenträgern oder Netzwerkfreigaben ohne Hardlinks.

## Qualität und Größe

Ziel ist es, die Größe ohne sichtbaren Verlust zu verringern. Die Qualität lässt sich auf drei Arten festlegen, geordnet nach zunehmender Kontrolle:

| Art | Wirkung |
| --- | --- |
| **Perzeptueller Modus** | Misst Szenen jedes Videos und sucht die Einstellung für den angegebenen Bildschirm |
| **Automatisch** | Wendet eine Ausgangseinstellung passend zu GPU, Codec und Auflösung an. **Standard** hält Qualität und Größe im Gleichgewicht, **Qualität bevorzugen** erhält mehr Details, **Kompression bevorzugen** verkleinert stärker. |
| **Manuell · Qualitätssteuerung** | Erlaubt es, den Wert des Encoders selbst zu wählen. Dieselbe Zahl wirkt sich bei Intel, NVIDIA und AMD unterschiedlich aus. |

Die Einsparung hängt vom Original, seiner bisherigen Kompression, der GPU und den beibehaltenen Spuren ab. Ein einzelnes Video wird übersprungen, wenn das Ergebnis größer als das Original ist oder die Videobitrate steigt.

### Ausgabecodecs

**Ausgabecodec** bietet beim Konvertieren eines Videos drei Formate:

| Codec | Wann geeignet | Erforderliche GPU |
| --- | --- | --- |
| H.264 | Für ältere Wiedergabegeräte und Fernseher | Intel, AMD oder NVIDIA mit H.264-Encoder |
| HEVC (H.265) | Ausgewogenes Verhältnis von Größe und Kompatibilität. Nur dieser Codec erhält HDR. | Intel, AMD oder NVIDIA mit HEVC-Encoder |
| AV1 | Stärkere Kompression, mit einer aktuellen GPU und einem aktuellen Wiedergabegerät. HDR bleibt nicht erhalten: Ein HDR-Original muss in SDR umgewandelt werden. | Intel Arc oder Core Ultra · NVIDIA RTX 40 oder neuer · AMD Radeon RX 7000 oder neuer sowie integrierte Grafik wie die Radeon 780M |

HWEncoderX prüft jeden Codec mit einem echten Test und weicht nie auf die CPU aus. Kann die GPU ein Format nicht erzeugen, ist die Option deaktiviert. Viele GPUs können AV1 abspielen, aber nicht erzeugen. **Video neu komprimieren** behält den Codec des Originals bei und ist für H.264, HEVC und AV1 verfügbar, sofern die GPU sie erzeugen kann. Bei einem anderen Codec gilt die Regel nicht für dieses Video und die nächste wird verwendet. Lässt keine es zu, wird es übersprungen. Zum Verarbeiten dient **Video konvertieren**. **GPU-Beschleunigung** zeigt für jeden Codec **Getestet** oder **Nicht verfügbar** an.

Die GPUs des Prüfstands können kein AV1 erzeugen. Vor dem Konvertieren einer Sammlung in dieses Format empfiehlt es sich, Größe und Bild einer Szene mit **Einstellungen testen** zu prüfen.

### Vergleich

**Einstellungen testen** zeigt die Wirkung eines Profils an einer Szene, bevor das Video verarbeitet wird. Das Video muss mindestens 3 Sekunden lang sein, und eine nicht reservierte GPU ist erforderlich.

1. Unter **Dateien** ein Video öffnen und **Einstellungen testen** wählen. Das Fenster öffnet sich mit den Einstellungen der zutreffenden Regel oder des Standardprofils. **Neu beginnen** leert sie, **Zurück zu den gespeicherten Einstellungen** stellt sie wieder her. Bei einer Regel mit **Video beibehalten** muss der Vorgang gewählt werden.
2. Die **Szene** und eine Dauer von 3 bis 45 Sekunden wählen. Am anspruchsvollsten sind Szenen, die dunkel sind, Filmkorn enthalten oder viel Bewegung zeigen.
3. **Vergleich erstellen** wählen. Original und Ergebnis werden am selben Ausschnitt ohne Ton gezeigt.
4. Überzeugt das Ergebnis, konvertiert **Verarbeiten** das gesamte Video mit diesen Einstellungen. Um andere zu testen, **Ausgabeprofil einrichten** öffnen und einen weiteren Vergleich erstellen. Ist der Testausschnitt größer als das Original oder verfehlt er das Qualitätsziel, öffnet **Einstellungen ändern** denselben Bereich.

Die angezeigte Einsparung gilt für diese Szene und kann beim gesamten Video abweichen. Testausschnitte sind temporär und zählen nicht zur Gesamteinsparung.

### Perzeptueller Modus

Der perzeptuelle Modus beantwortet eine Frage: Wie stark lässt sich dieses Video komprimieren, ohne dass es auf einem bestimmten Bildschirm und aus einem bestimmten Abstand auffällt? Er vergleicht per VMAF Szenen des Originals mit mehreren komprimierten Versionen und wählt die kleinste, die die Qualitätsgrenzen einhält.

Dazu den Modus in der Regel aktivieren und den **Zielbildschirm** angeben. Solange er aktiv ist, wählt er die Qualität selbst und ersetzt die Kompressionsziele.

Auf der Seite [Perzeptueller Modus](modo-perceptual.md) lässt sich der Abstand berechnen. Sie nennt die Grenzwerte und erklärt, was geschieht, wenn keine Einstellung sie einhält.

<span id="verdichtungsziele"></span>

### Kompressionsziele

**Kompressionsziel (optional)** legt eine Grenze fest, wenn die Größe wichtiger ist als die Qualität:

- **Reduzierung der Videobitrate (%).** 25 % ergeben bei einem Video mit 20 Mbps ein Ziel von 15 Mbps.
- **Durchschnittliche Zielbitrate (Mbps).** Legt die Bitrate des Videos fest.
- **Gesamtzielgröße (GB).** Umfasst das Video, die beibehaltenen Spuren und den Container.

Beim Ergebnis wird angegeben, ob das Ziel erreicht wurde.

### HDR und Dolby Vision

**Farbe und Dynamikumfang** legt fest, ob das HDR des Originals erhalten bleibt oder für Bildschirme ohne HDR in SDR konvertiert wird.

| Original | Erhalt beim Konvertieren oder Neukomprimieren | Weitere Optionen |
| --- | --- | --- |
| HDR10 und HLG | Mit HEVC in 10 Bit und ursprünglicher Auflösung | In SDR konvertieren |
| HDR10+ und Dolby Vision 8.1 | Mit HEVC in 10 Bit, MKV und ursprünglicher Auflösung | In SDR konvertieren oder nur HDR10 beibehalten |
| Dolby Vision 5 und Profile 8 außer 8.1, etwa 8.4 | Nicht verfügbar | In SDR konvertieren oder **Video beibehalten** |
| Dolby Vision 7 und andere Profile | Nicht verfügbar | **Video beibehalten** |

Jede GPU wird einzeln getestet, und die Optionen richten sich nach den bestandenen Tests. Einzelheiten zeigt **GPU-Beschleunigung → Kompatibilität und Diagnose**.

## ISO-Abbilder

Ein ISO-Abbild einer Blu-ray oder UHD enthält mehrere Titel: den Film, die Episoden einer Serie oder Extras. HWEncoderX extrahiert die ausgewählten Titel und verarbeitet sie als eigenständige Videos.

!!! note "Hinweis"
    **HWEncoderX** unterstützt nur unverschlüsselte ISO-Abbilder. Discs werden nicht entschlüsselt, und Kopierschutz wird nicht entfernt.

1. In der Regel oder im Profil **ISO** bei den Eingabecontainern aktivieren und den Codec der Titel markieren. Eine UHD verwendet meist HEVC, eine Blu-ray H.264.
2. Die ISO in den Eingabeordner kopieren. Unter **Dateien** auf ihren Namen klicken, um das Fenster **ISO analysieren** zu öffnen. Die Schaltfläche **Verarbeiten** in der Liste fügt die vorgeschlagenen Titel direkt hinzu.
3. Die vorgeschlagenen Titel mit Dauer, Audiospuren und Untertiteln überprüfen. **Alle … Titel anzeigen** blendet auch die übrigen ein.
4. **Nach Profil verarbeiten** wählen.

Beim Scannen und im Automatikmodus werden die vorgeschlagenen Titel hinzugefügt, deren Codec aktiviert ist.

Das Ergebnis einer ISO wird immer gespeichert, wenn es die Prüfungen besteht, auch wenn es größer als das Original ist oder das Qualitätsziel verfehlt. Der Auftrag zeigt den entsprechenden Hinweis an. Um das Video ohne erneute Kodierung zu kopieren, **Video beibehalten** verwenden.

<span id="episodenidentifizierung"></span>

### Episoden identifizieren

Auf der Disc einer Serie kann die Reihenfolge der Titel von der Ausstrahlung abweichen. Für die Zuordnung nutzt die Anwendung den Namen der Disc, TMDB, die Texteinblendungen im Video und, falls vorhanden, ein Verzeichnis der Ausgabe in `/config/disc-index/`.

Identifizierte Episoden werden nach Serie und Staffel abgelegt. Der Staffelordner behält seinen spanischen Namen `Temporada`:

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Ohne sichere Übereinstimmung bleibt der Titel unter **Verarbeitet** offen. Dann seine Titeldaten öffnen und die Episode bestätigen.

## Katalog und Metadaten

Der Katalog ergänzt jedes Ergebnis um Titel, Beschreibung und Cover und kann den Ausgabeordner für einen Medienserver ordnen. Die Daten stammen von TMDB. In den offiziellen Images ist der Zugang enthalten, ein eigenes Konto oder ein eigener Schlüssel ist nicht nötig. **Verbindung prüfen** unter **Einstellungen → Katalog und Metadaten** bestätigt, dass er funktioniert.

**Identifizierung von Videos nach der Konvertierung** bietet zwei Optionen. Nach der Auswahl **Einstellungen speichern** wählen:

- **Automatisch · Titel und Jahr exakt.** Dies ist die Standardeinstellung. Bei einer sicheren Übereinstimmung wird das Ergebnis einsortiert und mit seinen Titeldaten gespeichert. Zweifelsfälle bleiben zur Überprüfung offen.
- **Unter „Verarbeitet“ überprüfen.** Jede Zuordnung wird von Hand bestätigt, ausgenommen sicher erkannte Titel einer ISO und Videos, die bereits eine NFO-Datei haben.

Um ein Video zu identifizieren, es unter **Verarbeitet** öffnen, den Titel suchen und das Jahr prüfen. Bei einer Serie auch Staffel und Episode angeben. Sind die Titeldaten bestätigt:

- **Metadaten exportieren** legt die NFO-Datei und die Bilder neben dem Video an.
- **Ausgabe einsortieren** verschiebt es zusätzlich in den Ordner seines Films oder seiner Serie.

Vorhandene NFO-Dateien und Bilder bleiben erhalten. **Metadaten aktualisieren** wiederholt die Suche für die offenen Videos.

HWEncoderX verwendet die TMDB-API, wird aber von TMDB weder zertifiziert noch gefördert.

### KI-Unterstützung

Die KI ist optional und hilft bei schwierigen Dateinamen: Sie schlägt Titel und Jahr für die Suche in TMDB vor, das die Titeldaten liefert. Verwendet wird sie beim Identifizieren einer ISO, wenn die normale Suche fehlschlägt, und bei der manuellen Suche: unter **Verarbeitet** das Video öffnen, **Titeldaten zuordnen oder ändern** aufklappen und **KI-Unterstützung** wählen. Die automatische Identifizierung der übrigen Videos nutzt sie nicht.

1. Unter **Einstellungen** → **Katalog und Metadaten** den Punkt **KI-Anbieter einrichten** öffnen. Für Gemini einen Schlüssel in [Google AI Studio](https://aistudio.google.com/apikey) erstellen, in **API-Schlüssel** einfügen und `https://generativelanguage.googleapis.com/v1beta/openai` als URL eintragen. HWEncoderX ergänzt die Pfade für Modelle und Chat Completions.
2. **Modelle aktualisieren** wählen und ein für den Schlüssel freigegebenes Textmodell auswählen. Liefert der Anbieter keine Liste, unter **Modell manuell eingeben** die genaue Modell-ID des Anbieters eintragen.
3. **Anbieter speichern** und dann **KI prüfen** wählen. Bei Fehlern Basis-URL, Schlüssel und Modellzugriff prüfen. Nach erfolgreichem Test **KI-Unterstützung** aktivieren und **Einstellungen speichern** wählen.
4. Unter **Verarbeitet** ein Video mit schwer lesbarem Dateinamen öffnen, **Titeldaten zuordnen oder ändern** aufklappen und **KI-Unterstützung** wählen. Die Suche zeigt den vorgeschlagenen Titel und etwaige TMDB-Treffer. Vor der Auswahl das Jahr prüfen.

Andere HTTPS-Anbieter mit Chat-Completions-Schnittstelle sind ebenfalls möglich. Fehlt die KI-Schaltfläche unter Verarbeitet, die TMDB-Konfiguration prüfen und die aktivierte KI-Unterstützung speichern.

Bei jeder Anfrage wird der Dateiname an den Anbieter gesendet. Das Video verlässt den Server nicht.

### Telegram

Mit den Benachrichtigungen lässt sich die Warteschlange verfolgen, ohne die Anwendung zu öffnen.

**Bot erstellen und Empfänger auswählen**

1. In Telegram [@BotFather](https://t.me/BotFather) öffnen, `/newbot` senden und einen Namen sowie einen Benutzernamen für den Bot wählen. Den von BotFather ausgegebenen Token für HWEncoderX aufbewahren.
2. **Privater Chat:** Den neuen Bot öffnen und `/start` senden. **Kanal:** Den Bot als Administrator mit Schreibrecht hinzufügen und einen neuen Kanalbeitrag veröffentlichen. Bei öffentlichen Kanälen kann direkt der Benutzername wie `@mein_kanal` in HWEncoderX eingetragen werden.

Für die numerische Chat- oder Kanal-ID den folgenden Block in einem Terminal mit Python 3 ausführen und den Token eingeben. Neben dem gewünschten Ziel steht die vollständige ID einschließlich eines eventuellen Minuszeichens. Fehlt das Ziel, eine neue Nachricht dorthin senden und die Abfrage wiederholen. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

```bash
--8<-- "telegram-chat-id.sh"
```

**HWEncoderX verbinden und Zustellung prüfen**

1. Unter **Einstellungen → Telegram-Benachrichtigungen** den Bereich **Bot und Benachrichtigungen einrichten** öffnen.
2. **Token des Bots** und **ID des Chats oder Kanals** eingeben.
3. Die Benachrichtigungen auswählen: **Abgeschlossen**, **Probleme** und **Identifizierung ausstehend**.
4. Die Benachrichtigungen aktivieren, **Telegram speichern** und danach **Test senden** wählen.

Die Testnachricht muss im gewählten Chat oder Kanal ankommen. Andernfalls die ID prüfen und sicherstellen, dass der private Chat gestartet wurde bzw. der Bot im Kanal Beiträge veröffentlichen darf.

Die Benachrichtigung über ein abgeschlossenes Video enthält Formate, GPU, Größe und Einsparung. Mehrere Titel einer ISO ergeben eine gemeinsame Zusammenfassung. **Probleme** umfasst auch Videos, die erst nach der Aufnahme in die Warteschlange übersprungen werden, und meldet, wenn eine GPU nicht mehr antwortet und wenn sie wieder verfügbar ist. Die Benachrichtigungen werden auf Spanisch gesendet. Für die Begrüßungsnachricht und die Testnachricht gilt die Sprache der Oberfläche.

Die Begrüßungsnachricht enthält das Logo von HWEncoderX, das sich in @BotFather als Bild des Bots verwenden lässt.

## Sprachen

Die Auswahl oben rechts ändert die Sprache der Oberfläche, der Datumsangaben und der Titeldaten im Katalog. Sie wird in jedem Browser einzeln gespeichert. Beim ersten Besuch gilt die erste unterstützte Sprache des Browsers oder, falls es keine gibt, Englisch.

Verfügbar sind Spanisch, Englisch, Deutsch, Französisch, Italienisch, Portugiesisch, Slowakisch und Schwedisch.

<span id="was-sich-ändert-wenn-sie-eine-sprache-auswählen"></span>

### Was sich mit der Sprache ändert

- **Oberfläche.** Menüs und Meldungen ändern sich. Namen von Dateien, Regeln und Geräten bleiben gleich, ebenso einige technische Meldungen externer Werkzeuge.
- **Verarbeitet.** Die Titeldaten von TMDB erscheinen in der gewählten Sprache. Fehlt die Übersetzung, werden der Originaltitel oder die vorhandenen Daten angezeigt.
- **Neue Aufträge.** Die Titeldaten werden in der Sprache des Browsers gespeichert, der den Auftrag hinzufügt. Der Automatikmodus verwendet die Sprache, mit der er aktiviert wurde.
- **Vorhandene Dateien.** Gespeicherte Pfade, NFO-Dateien und Cover ändern sich nicht.
- **Audio und Untertitel.** Sie hängen von der jeweiligen Regel ab, nicht von der Sprache der Oberfläche.

## HWEncoderX aktualisieren

Bei einer Aktualisierung wird die Anwendung ersetzt. Konfiguration, Warteschlange, Konten und Videos bleiben erhalten. Der Container wird dabei angehalten: vorher **Warteschlange anhalten** wählen und warten, bis die laufenden Videos fertig sind. Danach geht es mit **Warteschlange fortsetzen** weiter. Für die Rückkehr zu einem früheren Image muss das vor der Aktualisierung erstellte Backup von `/config` wiederhergestellt werden.

**Mit ProxMenux**

1. Unter **OCI manager Apps (Technology Preview)** den Punkt **Verwalten installierter OCI-Anwendungen** öffnen und HWEncoderX wählen.
2. **Aktualisieren Sie das Bild mit der gespeicherten Konfiguration** auswählen und bestätigen.

ProxMenux erstellt ein Backup, ersetzt das System des Containers und prüft, ob die Anwendung startet. Schlägt das fehl, wird die vorherige Version wiederhergestellt. Verfügbare Aktualisierungen erscheinen auch in ProxMenux Monitor.

**Mit Docker Compose**

Eine Kopie von `data/config` anlegen und im Projektverzeichnis ausführen:

```bash
docker compose pull
docker compose up -d
```

<span id="upgrade-auf-hwencoderx-40"></span>

### Von Version 3

Version 4 ist eine andere Anwendung mit Weboberfläche und eigener Konfiguration. Sie wird getrennt installiert, sodass eine Rückkehr zu Version 3 möglich bleibt.

1. Die von Version 3 verwendeten Ordner notieren und ihre Compose-Datei oder den Startbefehl sichern. Sobald das laufende Video fertig ist, den Container stoppen.
2. In einem neuen Verzeichnis wie unter [Server einrichten](#server-einrichten) vorgehen. Dieselben Originale und einen Ausgabeordner außerhalb der Eingabe verwenden. Hat Version 3 die `_HEVC`-Dateien neben den Originalen gespeichert, diese aus der Eingabe verschieben, damit sie nicht erneut verarbeitet werden.
3. Die Regeln unter **Konvertierungsprofil** neu anlegen und Telegram in den **Einstellungen** einrichten. Ein Video testen, bevor der **Automatikmodus** aktiviert wird.

Für die Rückkehr zu Version 3 den Container von Version 4 stoppen und den alten starten. Um dauerhaft bei Version 3 zu bleiben, das Image `macrimi/hwencoderx:3.0` festlegen.

### Von einem früheren 4.0-Image

Die Aktualisierung verläuft wie bei jeder anderen Version. Verwendet die Installation die Variable `HWENCODERX_TOKEN`, sie vorher durch `HWENCODERX_ADMIN_PASSWORD` mit einem Passwort von mindestens 8 Zeichen ersetzen. Die Konten in `/config/admins.json` bleiben erhalten.

## Fehlerbehebung

Fehler stehen unter **Aktivität → Probleme**. Bei langen Meldungen zeigt **Details anzeigen** den vollständigen Text.

### Anmeldung und Ordner

| Meldung oder Symptom | Lösung |
| --- | --- |
| Benutzername oder Passwort falsch | Bei der ersten Installation `admin` und das Anfangspasswort verwenden. Sind in `/config` bereits Konten vorhanden, ist das Anfangspasswort wirkungslos. |
| Zu viele Versuche. Vor dem nächsten Versuch warten | Je nach Anzahl der Versuche 1 bis 15 Minuten warten. |
| Das Passwort stimmt, die Anmeldung erscheint aber erneut | Mit `HWENCODERX_SECURE_COOKIES=1` ist der Zugriff nur über HTTPS möglich. |
| Der Eingabeordner ist nicht verfügbar oder erscheint leer | Die Einbindung des NAS und die [Berechtigungen](#ordnerberechtigungen) prüfen. Danach **Aktualisieren** wählen. |
| Neue Datei: nach dem letzten Schreibvorgang mindestens 30 Sekunden warten | Die Datei wird noch kopiert. Warten, bis der Vorgang abgeschlossen ist. |
| Analyse fehlgeschlagen | Prüfen, ob sich die Datei abspielen lässt und die Anwendung sie lesen kann. Die Analyse wird wiederholt, wenn sich die Datei ändert oder seit dem Fehler eine Stunde vergangen ist. Dann unter **Dateien** auf **Aktualisieren** klicken. |

### Wartende Warteschlange

| Meldung | Lösung |
| --- | --- |
| Der Eingabeordner ist leer oder nicht verfügbar | Die Einbindung des NAS und die [Berechtigungen](#ordnerberechtigungen) prüfen. Die Warteschlange läuft von selbst weiter, sobald der Ordner die Originale wieder anzeigt. |
| Der Ausgabeordner ist nicht verfügbar | Die Einbindung der Ausgabe prüfen. Die Warteschlange läuft von selbst weiter, sobald der Ordner antwortet. |
| Zu wenig Speicherplatz im Ausgabeordner | [Speicherplatz](#freier-speicherplatz) freigeben. Die Meldung nennt den Bedarf. |
| Der freie Speicherplatz reicht nicht für die perzeptuelle Analyse | Speicherplatz auf der Festplatte des Containers freigeben oder sie vergrößern. |
| Alle GPUs sind reserviert, oder die mit dem Auftrag kompatiblen GPUs sind reserviert | Unter **GPU-Beschleunigung** den Schalter einer Karte einschalten. Um eine andere zu verwenden, in der Regel **GPUs für die Verarbeitung** ändern und [das Video in die Warteschlange zurücksetzen](#konvertierungsregeln). |
| Die für den Auftrag gewählten GPUs werden nicht erkannt | Die in der Regel angegebene Karte ist im Container nicht vorhanden. [Die Karte zuweisen](#karten-hinzufügen-oder-entfernen) oder in der Regel eine andere wählen und [das Video in die Warteschlange zurücksetzen](#konvertierungsregeln). |
| Die GPU antwortet nicht. Sie wird alle paar Minuten geprüft | Erholt sie sich nicht, den Treiber auf dem Server überprüfen und den Container neu starten. |
| Die GPU hat nicht genug freien Speicher für den Auftrag | Eine andere Anwendung belegt den Speicher der Karte. Der Auftrag beginnt, sobald er frei wird. |

### Fehlgeschlagene Konvertierungen

| Meldung | Lösung |
| --- | --- |
| Zum Verarbeiten von Videos ist eine kompatible GPU erforderlich | Prüfen, ob der Container die Karte erhält, und **GPU prüfen** verwenden. |
| Keine GPU besteht den Test des vollständigen Videopfads | Die Karte unterstützt diese Kombination aus Format, Filtern und Codec nicht. Einen anderen Ausgabecodec oder die Verarbeitung ohne Filter versuchen. |
| Keine Audiospur entspricht den ausgewählten Sprachen | In der Regel eine der Sprachen der Datei hinzufügen. |
| MKV unterstützt die Untertitel der Spur … nicht | Diese Untertitelsprache in der Regel ausschließen. |
| MP4: Die Audiospur … ist nicht für eine kompatible Kopie freigegeben | **MKV** als Container wählen. |
| Das Original hat sich seit dem Hinzufügen zur Warteschlange geändert | Die Datei erneut hinzufügen, sobald sie sich nicht mehr ändert. |
| Das Ausgabevideo ist unvollständig | Prüfen, ob sich das Original bis zum Ende abspielen lässt, und den Auftrag wiederholen. |
| Die Ausgabe existiert bereits. Sie wird nicht überschrieben | In der Ausgabe gibt es bereits eine Datei mit diesem Namen. Sie verschieben oder umbenennen. |
| Der Auftrag benötigt … freien Speicherplatz, der Ausgabeordner hat insgesamt … | Eine größere Festplatte für `/output` verwenden. |
| Das Beibehalten von HDR erfordert HEVC/H.265, 10 Bit oder MKV | Das Ausgabeformat gemäß [HDR und Dolby Vision](#hdr-und-dolby-vision) anpassen. |
| Das Abbild ist verschlüsselt | Eine unverschlüsselte ISO verwenden. |
| Ein ausgewählter Titel verwendet einen Codec, der für ISO deaktiviert ist | Diesen Eingabecodec in der Regel markieren, die ISO zulässt. |
| Durch einen Neustart unterbrochen; Wiederholung möglich | **Fehlgeschlagene wiederholen** verwenden. |

### Katalog

| Symptom | Lösung |
| --- | --- |
| Ein Film ist weiterhin nicht identifiziert | Titel und Jahr unter **Verarbeitet** bestätigen. Bei einer Serie auch Staffel und Episode. |
| Die Titeldaten erscheinen in einer anderen Sprache | Warten, bis die Übersetzung geladen ist. Möglicherweise ist sie bei TMDB nicht vorhanden. |

## Weitere Informationen

- [Perzeptueller Modus](modo-perceptual.md): Abstand, Grenzwerte und Messungen.
- [GPU-Validierung](validacion-perfiles-gpu.md): Ergebnisse mit drei Karten.
- [Technische Referenz](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) (auf Englisch): Variablen, Bereitstellung und Entwicklung.
