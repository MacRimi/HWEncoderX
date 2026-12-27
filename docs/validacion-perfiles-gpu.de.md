# GPU-Profiltests für HWEncoderX

Der Prüfstand umfasste drei GPUs auf zwei Systemen. Das Hauptsystem nutzte eine NVIDIA Quadro P1000 mit NVENC und Intel Alder Lake-P GT1 (UHD Graphics) mit Quick Sync. Das zweite System nutzte eine AMD Rembrandt Radeon 680M mit VAAPI.

## 1. Zusammenfassung

Im Modus Automatisch · Standard wurden drei 4K-HEVC-Videos mit 10 Bit insgesamt siebenmal vollständig neu kodiert. Wir verglichen 36 Kombinationen von GPU und Modus auf Clips von drei UHD-Quellen und 12 auf einem HD-AVC-Clip. Die Ergebnisse bewahrten die Auflösung, die Bildrate, den Dynamikbereich, Audio und Untertitel. Alle sieben bestanden Integritätsprüfungen, einschließlich HDR10 und Dolby Vision 8.1 Erhaltung, wo zutreffend. Sechs Positionen pro Film ergaben 42 Messungen.

- Testvideo 1 wies erhebliche Einsparungen bei geringen Verlusten auf. NVIDIA sparte 65,19% der Dateigröße und Intel 69,47%. Beide Versionen sahen in der visuellen Überprüfung identisch aus.
- Für Testvideo 2 sparte NVIDIA 47,17% und Intel 41,69%. Intel hatte einen niedrigeren maximalen Mittelwertverlust in den sechs Szenen (6,11 versus 7,76).
- Testvideo 3 war die anspruchsvollste Quelle. NVIDIA hat 30,29%, Intel 20,01% und AMD 12,86% gespart. Intel und AMD hatten ähnliche maximale mittlere Verluste von 7,39 und 7,42 Punkten. NVIDIA erreichte 8,49.
- Die Standard UHD SDR-Profile lieferten konsistente Ergebnisse. HDR10 und Dolby Vision erfordern ein Gleichgewicht zwischen Einsparungen und Details, insbesondere bei NVIDIA in anspruchsvollen Szenen.
- Die Validierung identifizierte und korrigierte einen Präzisionsfehler bei der Audiosynchronisationsprüfung, wobei die kopierten Quelldaten intakt blieben.

Die Ergebnisse beschreiben diese GPUs, Treiber, Quellen und Konfigurationen. Abschnitt 9 beschreibt die Einstellungen der Revision 27. Die Messungen in voller Länge entsprechen den Profilen, die für jeden Test aufgeführt sind.

## 2. Testumfang und Methodik

### Hardware und Umgebung

| GPU | Encoder | Treiber | Prüfumgebung |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC mit Input und Output auf NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC mit Input und Output auf NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC mit lokalem Input und Output |

Die Tests verwendeten Jellyfin FFmpeg 7.1.4 mit MKVToolNix, dovi_tool und hdr10plus_tool, um HDR neu zu erstellen und zu verifizieren. AMD bestanden 8-Bit- und 10-Bit-HEVC-Tests mit Hardware QP und VBR. Begrenzte QVBR bleibt nicht verifiziert. Intel bestanden adaptive 10-Bit-HEVC-VBR-Tests. Das Kernelmodul identifiziert den Treiber für Intel und AMD.

NVIDIA und Intel verwendeten Profil 24 für sechs Encodes in voller Länge. AMD verwendete Diagnoseprofil 26. Die AMD-Kalibrierung gilt für Rembrandt / Radeon 680M. Tests verwendeten separate Warteschlangen und Ordner, in denen die Quelldateien schreibgeschützt montiert waren.

### Quellen und Einstellungen

| Quelle | Format | Größe (GiB) | Resolution | Dynamischer Bereich | Dauer des Containers | Original Video Bitrate | Audio- und Untertitel-Tracks | Angeforderter Clip |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Testvideo 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Testvideo 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Testvideo 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Testvideo 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Testvideo 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

Alle Tests behielten MKV, ursprüngliche Auflösung, 10-Bit-Tiefe und jede Spur bei. Bildfilter, Skalierung, Kompressionsgrenzen und Wahrnehmungsmodus wurden deaktiviert. Jeder Encoder verwendete den gleichen Video-Only-Clip. Die Keyframe-Ausrichtung ergab 372, 384 und 408 Frames, die 15,515, 16,058 und 17,141 Sekunden dauerten.

### Qualitätsbewertung

1. Jeder Clip wird mit dem Originalvideo kopiert. Jede GPU verarbeitet den gleichen Block im ausgewählten Modus. Wir überprüfen Dimensionen, Frame Count und Dynamic Range. HDR-Metadaten werden wiederhergestellt und überprüft.
2. Wir dekodieren das Original und die Ausgabe sequentiell und vergleichen identische Frames. Wir messen das Original gegen sich selbst und gegen den Output. Dies ergibt einen relativen Verlust unter Verwendung der SDR- und HDR-VMAF-Modelle des Projekts für 4K bei normaler Betrachtungsentfernung (`3d0h`).
3. Für jeden Film extrahieren wir 24 ausgerichtete Frames an sechs Positionen, 10%, 25%, 40%, 55%, 70% und 85% seiner Dauer. Jeder Vergleich verwendet den gleichen Decoder für beide Versionen, QSV auf dem Hauptsystem und VAAPI auf AMD. Die Dekodierung kann sich zwischen den Systemen leicht unterscheiden. Die HDR-Analyse misst die kompatible Basisschicht und prüft dynamische Metadaten separat.
4. Für jeden Frame berechnen wir `max(0, VMAF_reference - VMAF_result)`. Wir erfassen den Mittelwert und das 95. Perzentil (P95) dieser Verluste. Vergleiche verwenden den schlechtesten Mittelwert und den schlechtesten P95 in sechs Positionen. Geringerer Verlust zeigt eine größere Treue unter dem Modell an. Die Messung umfasst die beprobten Szenen.
5. Für HDR überprüfen wir die SHA-256-Hashes, die Anzahl und das Timing der Pakete für jeden kopierten Track. Für SDR verwenden wir FFmpeg Streamhash für jeden Track. Sprachen, Flags, Bit-Tiefe, Auflösung und Dynamic Range Signalisierung bleiben erhalten.

HWEncoderX verwendet interne Qualitätsziele. Die Standard-UHD-SDR-Referenz ist 4,5 mittlerer Verlust und 7 P95. Für UHD HDR/DV sind die Werte 6 und 9. Normal-Distanz-Wahrnehmungs-Ziele sind 6/9 für SDR und 7,5/11 für HDR. Die automatischen Voreinstellungen verwenden kalibrierte Einstellungen, und diese Kriterien leiten ihre Überprüfung. Der Wahrnehmungsmodus misst die Quelle und wählt Einstellungen basierend auf seinen Szenen aus. H.264 zu HEVC verwendet separate Referenzen.

## 3. Ergebnisse für vollständige Filme

### Größe und Bitrate

| Video | GPU | Standardeinstellung | Original (GiB) | Output (GiB) | Gesamteinsparungen | Videoeinsparungen | Original → Ausgabevideo (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Testvideo 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19 % | 73,21 % | 92,13 → 24,68 |
| Testvideo 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47 % | 78,02 % | 92,13 → 20,25 |
| Testvideo 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17 % | 55,75 % | 64,20 → 28,41 |
| Testvideo 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69 % | 49,26 % | 64,20 → 32,57 |
| Testvideo 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29 % | 32,18 % | 87,46 → 59,31 |
| Testvideo 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01 % | 21,27 % | 87,46 → 68,86 |
| Testvideo 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86 % | 13,67 % | 87,46 → 75,50 |

One GiB equals 2³⁰ bytes and Mbps means 10⁶ bits per second. Die Gesamteinsparungen umfassen Audio, Untertitel und Container-Overhead.

### Qualität, Integrität und Leistung

| Video | GPU | Mittelwert über 6 Szenen | Schlechtester Mittelwert | Schlechtestes P95 | Szenen | Tracks (Audio / Untertitel) | HDR-geprüft | Gesamtzeit (min) | Kodierungsdrehzahl |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Testvideo 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · intakt | SDR | 64,8 | 2,52× |
| Testvideo 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · intakt | SDR | 93,3 | 1,63× |
| Testvideo 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · intakt | Ja · HDR10 | 142,2 | 2,25× |
| Testvideo 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · intakt | Ja · HDR10 | 260,8 | 1,14× |
| Testvideo 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · intakt | Ja · Dolby Vision | 200,8 | 2,08× |
| Testvideo 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · intakt | Ja · Dolby Vision | 181,5 | 1,22× |
| Testvideo 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · intakt | Ja · Dolby Vision | 67,2 | 2,29× |

Die Warteschlangenzeiten umfassen die Erstanalyse, die Kodierung, die HDR-Wiederherstellung und die Verifizierung. Geschwindigkeit kommt vom endgültigen Kodierungsstatus. NVIDIA und Intel Zeiten beinhalten NAS I/O und gleichzeitige GPU-Arbeit. AMD verwendete eine lokale Festplatte. Die erste Übertragung von Testvideo 3 zu AMD dauerte 89 Minuten über eine 100 Mbps-Verbindung. Transfers und zusätzliche Recovery-Checks wurden separat zeitlich festgelegt. Die Tabelle misst den Workflow als Ganzes. Periodische Protokolle verwenden unterschiedliche Uhren auf jedem System. Die gesamte Warteschlangenzeit und die gemeldete Kodierungsgeschwindigkeit sind die zuverlässigsten Maßnahmen.

### Verlust nach Szene für jeden Film

Jede Zelle zeigt Mittelwertverlust / P95 für die gleichen Videopositionen.

#### Testvideo 1

| Position | Zeit (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 761,010 | 2,32 / 2,61 | 2,33 / 2,77 |
| 25 % | 1902,484 | 1,99 / 2,59 | 1,94 / 3,08 |
| 40 % | 3043,958 | 2,74 / 2,98 | 2,85 / 3,54 |
| 55 % | 4185,431 | 2,50 / 2,73 | 2,81 / 3,62 |
| 70 % | 5326,905 | 2,38 / 2,49 | 2,33 / 2,96 |
| 85 % | 6468,379 | 2,81 / 2,92 | 2,85 / 3,64 |

#### Testvideo 2

| Position | Zeit (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 1060,726 | 5,33 / 7,64 | 4,23 / 8,53 |
| 25 % | 2651,774 | 1,76 / 3,68 | 1,05 / 3,28 |
| 40 % | 4242,780 | 4,77 / 5,28 | 2,96 / 3,99 |
| 55 % | 5833,828 | 5,01 / 6,86 | 3,63 / 4,64 |
| 70 % | 7424,876 | 7,76 / 9,00 | 6,11 / 6,75 |
| 85 % | 9015,924 | 5,23 / 5,60 | 3,97 / 4,79 |

#### Testvideo 3

| Position | Zeit (s) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10 % | 540,165 | 8,49 / 8,76 | 7,39 / 9,28 | 7,42 / 7,73 |
| 25 % | 1350,391 | 6,69 / 6,82 | 5,39 / 6,91 | 6,15 / 6,95 |
| 40 % | 2160,575 | 6,61 / 7,09 | 5,41 / 6,89 | 5,59 / 5,76 |
| 55 % | 2970,801 | 6,25 / 6,77 | 5,21 / 6,36 | 5,97 / 6,45 |
| 70 % | 3781,027 | 5,57 / 7,37 | 4,30 / 6,31 | 4,72 / 6,04 |
| 85 % | 4591,212 | 5,42 / 8,12 | 3,81 / 8,29 | 4,55 / 7,67 |

## 4. Vergleich der Modi auf UHD HEVC Clips

CQ (NVIDIA), ICQ (Intel) und QP (AMD) sind encoderspezifische Skalen. VBR ist die Bitrate der Zielvariablen in Mbps, die aus der vollständigen Videobitrate berechnet wird. Einsparungen gelten hier für Videoclips. Die letzten abgestimmten Messungen für jede Einstellung beinhalten Tests vor der endgültigen Profilrevision. Die Ergebnisse von NVIDIA Dolby Vision für CQ 18/20/22 werden nach getestetem Wert gruppiert, entsprechend Qualität, Standard und Kompression in Revision 24.

### Testvideo 1 · 4K SDR

| GPU | Modus | Geprüfte Einstellung | Videoeinsparungen | Maximaler mittlerer Verlust | P95 | Wahrnehmungsziel |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualität | CQ 20 | 60,22 % | 1,99 | 2,16 | — |
| NVIDIA NVENC | Standard | CQ 23 | 73,98 % | 2,48 | 2,67 | — |
| NVIDIA NVENC | Verdichtung | CQ 26 | 84,11 % | 3,18 | 3,44 | — |
| NVIDIA NVENC | Wahrnehmung | CQ 32 | 94,67 % | 5,95 | 6,33 | Metang |
| Intel QSV | Qualität | VBR 30,40 Mbps | 67,74 % | 1,84 | 2,45 | — |
| Intel QSV | Standard | VBR 20,27 Mbps | 78,48 % | 2,32 | 2,74 | — |
| Intel QSV | Verdichtung | VBR 16,58 Mbps | 82,21 % | 2,58 | 3,04 | — |
| Intel QSV | Wahrnehmung | ICQ 18 | 93,30 % | 5,47 | 6,69 | Metang |
| AMD VAAPI | Qualität | QP 15 | 71,52 % | 2,51 | 2,57 | — |
| AMD VAAPI | Standard | QP 18 | 85,72 % | 3,38 | 3,50 | — |
| AMD VAAPI | Verdichtung | QP 22 | 90,57 % | 4,39 | 4,64 | — |
| AMD VAAPI | Wahrnehmung | QP 25 | 94,01 % | 5,67 | 6,01 | Metang |

### Testvideo 2 · 4K HDR10

| GPU | Modus | Geprüfte Einstellung | Videoeinsparungen | Maximaler mittlerer Verlust | P95 | Wahrnehmungsziel |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualität | CQ 18 | 19,90 % | 0,61 | 2,46 | — |
| NVIDIA NVENC | Standard | CQ 22 | 51,10 % | 2,03 | 5,04 | — |
| NVIDIA NVENC | Verdichtung | CQ 24 | 62,93 % | 3,51 | 7,86 | — |
| NVIDIA NVENC | Wahrnehmung | CQ 25 | 67,23 % | 4,36 | 9,48 | Metang |
| Intel QSV | Qualität | VBR 43,65 Mbps | 38,82 % | 1,02 | 3,49 | — |
| Intel QSV | Standard | VBR 32,74 Mbps | 54,18 % | 1,75 | 5,65 | — |
| Intel QSV | Verdichtung | VBR 25,68 Mbps | 64,04 % | 3,16 | 8,89 | — |
| Intel QSV | Wahrnehmung | ICQ 11 | 71,86 % | 4,92 | 9,85 | Metang |
| AMD VAAPI | Qualität | QP 14 | 51,67 % | 2,29 | 5,87 | — |
| AMD VAAPI | Standard | QP 16 | 60,33 % | 3,67 | 6,67 | — |
| AMD VAAPI | Verdichtung | QP 18 | 72,19 % | 5,74 | 9,68 | — |
| AMD VAAPI | Wahrnehmung | QP 19 | 74,81 % | 6,49 | 9,99 | Metang |

### Testvideo 3 · 4K DV 8.1

| GPU | Modus | Geprüfte Einstellung | Videoeinsparungen | Maximaler mittlerer Verlust | P95 | Wahrnehmungsziel |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualität | CQ 18 | 1,75 % | 6,66 | 7,19 | — |
| NVIDIA NVENC | Standard | CQ 20 | 29,19 % | 8,34 | 8,84 | — |
| NVIDIA NVENC | Verdichtung | CQ 22 | 44,57 % | 9,27 | 9,90 | — |
| NVIDIA NVENC | Wahrnehmung | CQ 19 | 14,44 % | 7,34 | 8,05 | Metang |
| Intel QSV | Qualität | VBR 79,59 Mbps | 9,68 % | 6,02 | 8,55 | — |
| Intel QSV | Standard | VBR 69,97 Mbps | 19,91 % | 6,76 | 9,65 | — |
| Intel QSV | Verdichtung | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | — |
| Intel QSV | Wahrnehmung | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | Metang |
| AMD VAAPI | Qualität | VBR 83,96 Mbps | 6,96 % | 7,35 | 8,24 | — |
| AMD VAAPI | Standard | VBR 76,96 Mbps | 12,04 % | 7,46 | 8,21 | — |
| AMD VAAPI | Verdichtung | VBR 64,72 Mbps | 24,41 % | 8,60 | 9,44 | — |
| AMD VAAPI | Wahrnehmung | VBR 79,22 Mbps | 10,04 % | 7,40 | 7,95 | Metang |

### Interpretieren der Kalibrierung

- Testvideo 1 weist erhebliche Einsparungsmöglichkeiten auf. Die drei Modi folgen der erwarteten Reihenfolge für Einsparungen und Verluste. Für NVENC und QSV liegen die Videoeinsparungen in voller Länge nahe an den Clip-Ergebnissen. Alle drei Encoder erreichten das Wahrnehmungsziel auf der Probe mit Einsparungen von über 93%. Die Probeneinsparungen können von den Ergebnissen in voller Länge abweichen.
- Bei Testvideo 2 erfüllen alle drei Standardprofile das Wahrnehmungsziel auf dem Clip. Die anspruchsvollste Szene in der Full-Length-Analyse verändert das Ergebnis auf NVIDIA. Die 36 Studien unterstützen separate Profile nach GPU und Signal für SDR und HDR.
- In Testvideo 3 hat NVENC CQ 18 nur 1,75% des Videos in der Stichprobe gespeichert. CQ 20 sparte 29,19% bei höherem Verlust. QSV mit ICQ 3 produzierte eine Datei, die im ersten Test um 90,28% größer war, während ICQ 6 sie um 25,27% erhöhte. Der frühere QSV-Wahrnehmungsmodus wählte ICQ 8 mit Einsparungen von 0,21% und einem maximalen Verlust von 7,18. Die Revision 24 VBR-Suche erreichte 26,06% mit 7,07 Punkten und P95 von 9,69. Dies unterstützt adaptive Quick Sync VBR für UHD mit hoher Dichte.
- Bei Radeon funktionierte QP besser als Intel-Bitraten für SDR und HDR10. In Dolby Vision vergrößerte sich QP 14 um 17,75%. Kalibrierte VBR verhinderten diesen Anstieg der Stichprobe. Perceptual-Modus sparte 10,04% mit einem maximalen Verlust von 7,40. Die neuen AMD-Einstellungen behalten QP für SDR und HDR10 bei und verwenden VBR für dichtes Dolby Vision, wenn verfügbar.

### Einstellungen für die getesteten High-Bitrate-Quellen

| GPU/Signal | Qualität | Standard | Verdichtung |
| --- | ---: | ---: | ---: |
| NVIDIA SDR | CQ 20 | CQ 23 | CQ 26 |
| NVIDIA HDR10 | CQ 18 | CQ 22 | CQ 24 |
| NVIDIA Dolby Vision | CQ 18 | CQ 20 | CQ 22 |
| Intel SDR | VBR 33 % | VBR 22 % | VBR 18 % |
| Intel HDR10 | VBR 68 % | VBR 51 % | VBR 40 % |
| Intel Dolby Vision | VBR 91 % | VBR 80 % | VBR 74 % |
| AMD SDR | QP 15 | QP 18 | QP 22 |
| AMD HDR10 | QP 14 | QP 16 | QP 18 |
| AMD Dolby Vision | VBR 96 % | VBR 88 % | VBR 74 % |

VBR-Prozentsätze geben die Ziel-Video-Bitrate als Bruchteil der Quell-Bitrate an. Der Code wendet die Einstellungen auf Quellen mit hoher Dichte an und passt sie nach Bits pro Pixel pro Frame an.

## 5. HD AVC zu HEVC Konvertierung

| GPU | Modus | Wert | Videoeinsparungen | Maximaler mittlerer Verlust | P95 | Wahrnehmungsziel |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Qualität | CQ 25 | 12,42 % | 7,81 | 8,04 | — |
| NVIDIA P1000 | Standard | CQ 26 | 23,29 % | 8,27 | 8,91 | — |
| NVIDIA P1000 | Verdichtung | CQ 29 | 54,91 % | 10,40 | 10,71 | — |
| NVIDIA P1000 | Wahrnehmung | CQ 25 | 12,42 % | 7,81 | 8,04 | Verpasst |
| Intel QSV | Qualität | ICQ 13 | 36,95 % | 8,68 | 10,12 | — |
| Intel QSV | Standard | ICQ 14 | 48,76 % | 9,27 | 10,43 | — |
| Intel QSV | Verdichtung | ICQ 16 | 63,95 % | 10,76 | 12,13 | — |
| Intel QSV | Wahrnehmung | ICQ 11 | 8,55 % | 7,53 | 9,52 | Verpasst |
| AMD 680M | Qualität | QP 17 | 4,64 % | 7,22 | 7,82 | — |
| AMD 680M | Standard | QP 18 | 51,72 % | 8,97 | 9,41 | — |
| AMD 680M | Verdichtung | QP 20 | 61,01 % | 9,84 | 10,34 | — |
| AMD 680M | Wahrnehmung | QP 17 | 4,64 % | 7,22 | 7,82 | Verpasst |

Die Referenz ist Testvideo 4, mit einem 15-Sekunden-Clip, der um 00:22:31 angefordert wird. Der eigentliche Block hat 432 Frames, dauert 18,018 Sekunden und enthält 12.133.049 Videobytes. Die vollständige Quell-Video-Bitrate beträgt 7,82 Mbps. Diese zuvor komprimierte HD-Quelle bietet andere Einsparungen als die UHD-Rekompression.

Die letzte isolierte Überprüfung der drei Voreinstellungen und des Wahrnehmungsmodus auf P1000 und Intel verwendete Revision 24 und die gleiche Referenz wie AMD. Standard CQ 26, ICQ 14 und QP 18 sparte 23,29%, 48,76% und 51,72%, mit maximalen Verlusten von 8,27, 9,27 und 8,97. In diesem anspruchsvollen Clip hat keiner sowohl das HD-Wahrnehmungsziel (3,5/7) als auch das Sparziel erreicht. Die Wahrnehmungszeilen zeigen den verfügbaren Testkandidaten und das verpasste Ziel. In Testvideo 5 sparte ICQ 14 30,69% mit einem Verlust von 3,21 und P95 von 4,30 und erreichte damit das Ziel. Halten Sie separate Einstellungen für AVC-Konvertierung und UHD-Rekompression.

Die anfänglichen Prioritize-Qualitätstests mit CQ 19 und ICQ 7 erhöhten sich um 94,52% und 54,39%. Die überarbeiteten Standardwerte vermeiden diese Einstellungen für diese Klasse. Auf Radeon wurde die Prioritize-Komprimierung von QP 22 (68.14% Einsparungen, 11,00 Verlust) auf QP 20 (61,01% Einsparungen, 9,84 Verlust) nach dem Testen von Zwischenwerten verschoben.

## 6. HDR-Audio-Verifikations-Fix

Während der Überprüfung von Testvideo 2 und Testvideo 3 führte die Gleitkomma-Subtraktion dazu, dass einige Rekompressionen fehlschlugen. MKVToolNix kann bestimmte DTS-Paket-Zeitstempel um bis zu 3 ms verschieben. Über einen langen Film hinweg kann eine exakte Differenz von 3 ms als 3,000000000156 ms dargestellt werden, was fälschlicherweise die Bedingung > 0,003 auslöst.

Der komplette NVIDIA-Check für Testvideo 2 umfasste fünf Audio- und sieben Untertitel-Tracks. Es identifizierte 486 falsche Ablehnungen in DTS-Paketen mit maximalen Unterschieden von genau 3.000 μs, identischen Zählungen und übereinstimmenden Hashes auf jeder Spur. Testvideo 3 auf AMD zeigte acht falsche DTS-Abweisungen mit dem gleichen genauen Unterschied. Die Intel-Ergebnisse für Testvideo 2 und Testvideo 3 wurden durch wiederholte vollständige Überprüfung wiederhergestellt.

Die neue Funktion `hdr.timeline_matches` vergleicht ganzzahlige Mikrosekunden-Zeitstempel mit ffprobe-Präzision. Es behält die Toleranz von 3 ms für die HDR-Wiederherstellung und 2 ms, wenn zuvor anwendbar. Kopierverifizierung, HDR-Rekompression und Proben verwenden es. Ein Regressionstest deckt den genauen Grenzwert und darüber hinausgehende Werte ab. Hash-, Paketanzahl- und HDR-Metadaten-Checks bleiben aktiv. Wiederhergestellte Dateien wurden erst nach Überprüfung aller Tracks, Metadaten und Timing veröffentlicht.

Der erste vollständige AMD-Lauf wurde wiederholt, weil die temporäre Ausgabe nach dem Ausfall bereinigt worden war. Nachfolgende Tests hielten temporäre Dateien zur expliziten Überprüfung isoliert, so dass die fertigen Codes wiederhergestellt werden konnten. Der zweite AMD-Lauf und Intel/NVIDIA-Wiederherstellungen validierten den Fix für vollständige Dateien.

## 7. Kalibrierschlussfolgerungen und Änderungsvorschläge

### Einstellungen, die beizubehalten sind

- Beibehalten der aktuellen NVENC- und QSV-Werte für die hochbitrate UHD SDR HEVC-Rekompression. Die vollständigen Filme zeigen maximale Verluste von 2,81 und 2,85 Punkten, mit Videoeinsparungen von 73,21% und 78,02%. Beide wurden visuell überprüft. AMD SDR-Profile wurden konsistent auf Clips durchgeführt. Eine AMD SDR-Studie in voller Länge würde die Abdeckung erweitern.
- Behalten Sie separate Einstellungen nach Encoder und Dynamikbereich bei, bewahren Sie Geometrie, Bittiefe und Spuren bei und behalten Sie spezifische Quick Sync- und Radeon Dolby Vision VBR-Steuerelemente bei. Behalten Sie AMD QP für SDR / HDR10 auf den getesteten Rembrandt-Systemen.
- Fügen Sie die Zeitstempel-Präzisionsfixierung nach der Überprüfung in die Revision 26 ein.

### Einstellungen für weitere Prüfungen

| Quelle / GPU | Beobachtung in voller Länge | Vorgeschlagene Prüfung |
| --- | --- | --- |
| Testvideo 2 · NVENC | 47,17% Einsparungen, schlechteste Mittel 7,76 / P95 9,00. Der Mittelwert übersteigt den Standard-HDR-Bezugswert von 6/9. | Vergleichen Sie CQ 21 und 20 mit CQ 22 bei 7424,876 s (70%) und einer anderen herausfordernden Szene. Behalten Sie die Einstellung bei, die den Verlust reduziert und gleichzeitig ausreichende Einsparungen beibehält. |
| Testvideo 2 · QSV | 41,69 h., 6.11 / 8.53. ist sehr nah an der Standardreferenz HDR. | Beginnen Sie mit VBR 51% und testen Sie 53-55%, um den 0,11-Punkte-Rand in der Szene bei 70% wiederherzustellen. |
| Testvideo 3 · NVENC | 30,29% Einsparungen, 8,49 / 8,76. Die größte Dolby Vision Reduktion und der höchste mittlere Verlust der drei Encoder. | Test CQ 19 gegen 20 bei 540.165 s (10%). Die frühere Wahrnehmungsstudie wählte CQ 19 und erreichte 7,5/11 mit geringeren Einsparungen. |
| Testvideo 3 · QSV | 20.01, 7.39 / 9.28. Es erfüllt das spezifische Ziel 4K verwendet, mit reduzierter Marge. | Vergleichen Sie VBR 88% mit 80% und, falls erforderlich, 91%. Halten Sie die Einstellung das gewählte Treueziel ein. |
| Testvideo 3 · Radeon | 12,86% Einsparungen, 7,42 / 7,73. Metadaten und Spuren bleiben erhalten. Die Erhöhung der Bitrate von 88% auf 96% verbessert die Stichprobe kaum. | Mantener 88 % como referencia de equilibrio y revisar el perceptual por escena. Probar la zona intermedia y verificar si el aumento de bitrate mejora realmente el detalle. |

Diese Einstellungen sind Kandidaten für die nächste Überprüfung. Testen Sie sie an anspruchsvollen Szenen, um Kompression und Qualität auszugleichen.

### Studienbeschränkungen

- Drei spezifische GPUs wurden gemessen. Neue Hardware- und Treiberrevisionen erfordern eigene Tests.
- Die drei Automatikmodi und der Wahrnehmungsmodus wurden in 36 UHD HEVC Clip-Studien und 12 HD AVC-Studien verglichen.
- Radeon vervollständigte die Dolby Vision-Quelle. SDR- und HDR10-Ergebnisse gelten für Clips. Die Verarbeitungszeiten spiegeln Unterschiede bei der Wiederherstellung von E/A und Metadaten wider.
- HDR-Basisschichtmessungen und Dolby Vision-Metadatenprüfungen liefern objektive Beweise. Die subjektive Auswertung hängt vom Fernseher und Anzeigemodus ab. Testvideo 1 wurde visuell überprüft.
- Die Einsparungen hängen von der Bitrate der Quelle, dem Inhalt, dem Grain, der Bewegung, dem dynamischen Bereich und den zurückgehaltenen Spuren ab.

## 8. Überprüfung des Ergebnisses

Alle sieben Ausgänge bestanden die Paketanzahl, behielten Track-Hash- und Timing-Checks bei. Die AMD-Kopie bestanden auch Größe und SHA-256 Verifizierung. Die Abschnitte 3 bis 5 geben Messungen für Filme und Clips an.

Videos und Rohprotokolle gehören zur Testumgebung. Dieser Bericht veröffentlicht die Messungen und Einstellungen.

## 9. Zweite HDR10- und Dolby Vision-Kalibrierung · Revision 27

Für 82 gültige UHD-HEVC-Rekompressionen verwendeten wir zwei zusätzliche Clips von Testvideo 2 (HDR10, 64,20 Mbps) und zwei von Testvideo 3 (Dolby Vision 8.1, 87,46 Mbps) verwendet. Die Szenen lagen bei 10% und 70% von Testvideo 2 und 10% und 85% von Testvideo 3, was den Tests in voller Länge entsprach. Jeder Clip enthält 377 bis 387 Frames, etwa 16 Sekunden. Wir verglichen zwei Fenster mit 24 Frames pro Clip, zum verifizierten Zeitpunkt und fünf Sekunden später. Alle 82 Outputs bestanden Frame-, Auflösungs-, Tiefen- und HDR-Metadatenprüfungen. Wir haben die VMAF-Methode und das 4K-Modell aus Abschnitt 2 verwendet. Kombinierte Einsparungen verwenden Gesamtvideobytes über beide Clips. Mittelwertverlust und P95 zeigen das schlechteste von vier Fenstern für jede Einstellung.

Die letzten Frames einiger Clips hatten an der GOP-Grenze eine unregelmäßige Kadenz. Vier anfängliche QSV-Läufe mit Frame-Neuordnung sind fehlgeschlagen, weil DTS-Werte nicht monoton waren. Sie wurden mit `qsv_no_b_frames` wiederholt. QSV-Ergebnisse verwenden hier diesen Probenpfad. Die früheren Full-Length-Tests verwendeten adaptive Frame-Reordering. Alle vier Proben verwendeten die gleiche QSV-Methode. Vor dem Vergleich dieser Einsparungen mit Abschnitt 3 sind neue Tests in voller Länge erforderlich.

### Ausgewählte Einstellungen und Vergleich mit dem vorherigen Profil

| Signal | GPU | Modus | Previous → Neue Einstellung | Videoeinsparungen | Maximaler mittlerer Verlust | Höchstwert P95 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Qualität | CQ 18 → CQ 18 | 20,73 → 20,73 % | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Standard | CQ 22 → CQ 19 | 54,44 → 30,80 % | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Verdichtung | CQ 24 → CQ 21 | 66,93 → 47,51 % | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Qualität | VBR 68 % → VBR 68 % | 35,75 → 35,75 % | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Standard | VBR 51 % → VBR 60 % | 51,67 → 43,18 % | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Verdichtung | VBR 40 % → VBR 40 % | 62,12 → 62,12 % | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Qualität | QP 14 → QP 8 | 67,31 → 17,63 % | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Standard | QP 16 → QP 10 | 75,69 → 37,65 % | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Verdichtung | QP 18 → QP 11 | 86,36 → 47,71 % | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Qualität | CQ 18 → CQ 18 | 8,54 → 8,54 % | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Standard | CQ 20 → CQ 19 | 29,97 → 21,39 % | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Verdichtung | CQ 22 → CQ 20 | 48,61 → 29,97 % | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Qualität | VBR 91 % → VBR 91 % | 9,60 → 9,60 % | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Standard | VBR 80 % → VBR 85 % | 20,07 → 15,23 % | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Verdichtung | VBR 74 % → VBR 80 % | 25,90 → 20,07 % | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Qualität | VBR 96 % → VBR 96 % | 6,17 → 6,17 % | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Standard | VBR 88 % → VBR 90 % | 13,86 → 11,90 % | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Verdichtung | VBR 74 % → VBR 80 % | 27,72 → 21,46 % | 11,30 → 10,78 | 13,27 → 13,34 |

- HDR10-Standard. NVIDIA CQ 19, Intel VBR 60% und AMD QP 10 erfüllen die 6/9-Referenz in allen vier Fenstern mit Einsparungen von etwa 31%, 43% und 38%. Intel erreichte mit 58% auch 5,98 Punkte. Die Einstellung von 60% gibt eine kleine Treuespanne. AMD benötigt eine größere Reduzierung der QP als ursprünglich vorgeschlagen. Die Kompression verwendet QP 11, da QP 12 die mittlere Verlustreferenz von 7,5 leicht übersteigt.
- Dolby Vision. Die neuen Werte reduzieren den gemessenen Verlust und halten gleichzeitig positive Einsparungen bei beiden Clips. Im zweiten Fenster bei 85% von Testvideo 3 überschreiten selbst die höchsten Treuemodi die Standard-Verlustreferenz von 6 Punkten. Bitraten in der Nähe des Originals geben abnehmende Renditen. Per-file perceptual Analyse behält seine ursprünglichen Ziele und Ausgangspunkte. Für die Kompression in diesem Fenster ist NVIDIA CQ 20 gegenüber CQ 21 bevorzugt. Intel VBR 80% verbessert P95 über 78%. AMD VBR 90% balanciert Qualität und Einsparungen besser als 92%.
- Die Änderungen gelten für die automatische UHD-HEVC-HDR-Rekompression von Quellen hoher Dichte und deren Interpolationspunkte. SDR-, AVC-Wandlungs- und Wahrnehmungseinstellungen behalten getrennte Profile bei.
- Die Revision 27 steht zur Überprüfung bereit. Diese Messungen decken Clips ab. Bei den oben genannten Ergebnissen in voller Länge werden frühere Profile verwendet.

### Zweite Kalibrierergebnisse

| Signal | GPU | Einstellung | Kombinierte Einsparungen | Maximaler mittlerer Verlust | Höchstwert P95 |
| --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | CQ 18 | 20,73 % | 5,18 | 5,96 |
| HDR10 | NVIDIA P1000 | CQ 19 | 30,80 % | 5,79 | 6,68 |
| HDR10 | NVIDIA P1000 | CQ 20 | 41,65 % | 6,34 | 7,28 |
| HDR10 | NVIDIA P1000 | CQ 21 | 47,51 % | 7,13 | 8,08 |
| HDR10 | NVIDIA P1000 | CQ 22 | 54,44 % | 7,79 | 9,07 |
| HDR10 | NVIDIA P1000 | CQ 23 | 60,70 % | 8,01 | 9,54 |
| HDR10 | NVIDIA P1000 | CQ 24 | 66,93 % | 8,74 | 10,64 |
| HDR10 | Intel QSV | VBR 40 % | 62,12 % | 6,86 | 7,36 |
| HDR10 | Intel QSV | VBR 51 % | 51,67 % | 6,11 | 6,40 |
| HDR10 | Intel QSV | VBR 54 % | 48,80 % | 6,11 | 6,50 |
| HDR10 | Intel QSV | VBR 58 % | 45,07 % | 5,98 | 6,40 |
| HDR10 | Intel QSV | VBR 60 % | 43,18 % | 5,81 | 6,39 |
| HDR10 | Intel QSV | VBR 68 % | 35,75 % | 5,51 | 5,84 |
| HDR10 | AMD 680M | QP 8 | 17,63 % | 4,84 | 5,72 |
| HDR10 | AMD 680M | QP 9 | 26,16 % | 5,31 | 6,20 |
| HDR10 | AMD 680M | QP 10 | 37,65 % | 5,98 | 7,08 |
| HDR10 | AMD 680M | QP 11 | 47,71 % | 6,96 | 8,30 |
| HDR10 | AMD 680M | QP 12 | 53,46 % | 7,55 | 8,61 |
| HDR10 | AMD 680M | QP 13 | 60,31 % | 8,28 | 9,39 |
| HDR10 | AMD 680M | QP 14 | 67,31 % | 9,03 | 10,07 |
| HDR10 | AMD 680M | QP 15 | 71,40 % | 9,71 | 10,91 |
| HDR10 | AMD 680M | QP 16 | 75,69 % | 10,70 | 11,91 |
| HDR10 | AMD 680M | QP 17 | 78,58 % | 11,74 | 12,28 |
| HDR10 | AMD 680M | QP 18 | 86,36 % | 12,73 | 13,44 |
| Dolby Vision | NVIDIA P1000 | CQ 18 | 8,54 % | 9,92 | 12,17 |
| Dolby Vision | NVIDIA P1000 | CQ 19 | 21,39 % | 10,34 | 12,37 |
| Dolby Vision | NVIDIA P1000 | CQ 20 | 29,97 % | 11,36 | 13,86 |
| Dolby Vision | NVIDIA P1000 | CQ 21 | 39,34 % | 12,62 | 15,18 |
| Dolby Vision | NVIDIA P1000 | CQ 22 | 48,61 % | 13,52 | 16,20 |
| Dolby Vision | Intel QSV | VBR 74 % | 25,90 % | 10,15 | 13,89 |
| Dolby Vision | Intel QSV | VBR 78 % | 21,90 % | 9,68 | 12,00 |
| Dolby Vision | Intel QSV | VBR 80 % | 20,07 % | 9,63 | 11,93 |
| Dolby Vision | Intel QSV | VBR 85 % | 15,23 % | 9,00 | 10,54 |
| Dolby Vision | Intel QSV | VBR 88 % | 12,36 % | 9,26 | 11,38 |
| Dolby Vision | Intel QSV | VBR 91 % | 9,60 % | 8,89 | 10,64 |
| Dolby Vision | AMD 680M | VBR 74 % | 27,72 % | 11,30 | 13,27 |
| Dolby Vision | AMD 680M | VBR 80 % | 21,46 % | 10,78 | 13,34 |
| Dolby Vision | AMD 680M | VBR 88 % | 13,86 % | 10,06 | 12,18 |
| Dolby Vision | AMD 680M | VBR 90 % | 11,90 % | 9,85 | 11,78 |
| Dolby Vision | AMD 680M | VBR 92 % | 9,82 % | 9,82 | 11,98 |
| Dolby Vision | AMD 680M | VBR 96 % | 6,17 % | 9,33 | 11,06 |

## Perzeptuelle Beurteilung von HD-Inhalten auf 4K-Displays

Die unabhängige Wahrnehmungsanalyse verwendet eine 3840 × 2160-Wiedergabefläche und das VMAF-Modell für die ausgewählte Betrachtungsentfernung, wenn das Ziel 4K ist. Beide Signale werden mit Lanczos auf der gleichen Leinwand angebracht, mit Balken, wo das Seitenverhältnis sie erfordert. Die ursprüngliche Auflösung bewahrt die kodierten Dimensionen. Full HD und automatische Profilmessungen behalten ihre vorherige Kalibrierung bei.

Die Tests verwendeten die Testvideos 4 und 5 in AVC SDR. Wir verglichen 18 GPU-HEVC-Codes mit zwei ausgerichteten 24-Frame-Fenstern pro Datei, jeweils unter drei Anzeigebedingungen. Die Kriterien für den mittleren Verlust/P95 sind 3,5/7 für Full HD, 6/9 für 4K bei normaler Entfernung und 3/6 für 4K-Nahaufnahmen.

| Video | GPU | Feste Einstellung | Probeneinsparungen | Full-HD-Mittelwert/P95 | 4K Normalabstandsmittelwert/P95 | 4K enger Mittelwert/P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Testvideo 4 | NVIDIA P1000 | 24 | -1,61 % | 7,26/7,73 | 9,43/9,76 | 12,49/12,77 |
| Testvideo 4 | NVIDIA P1000 | 25 | 12,42 % | 7,81/8,04 | 10,19/10,37 | 13,74/14,19 |
| Testvideo 4 | NVIDIA P1000 | 26 | 23,29 % | 8,27/8,91 | 10,80/11,50 | 14,43/15,20 |
| Testvideo 4 | Intel QSV | 11 | 8,55 % | 7,53/9,52 | 9,64/12,49 | 12,22/14,89 |
| Testvideo 4 | Intel QSV | 13 | 36,95 % | 8,68/10,12 | 11,16/13,60 | 14,33/16,63 |
| Testvideo 4 | Intel QSV | 14 | 48,76 % | 9,27/10,43 | 12,07/14,13 | 15,58/17,72 |
| Testvideo 4 | AMD 680M | 16 | -7,55 % | 6,26/6,58 | 7,76/7,98 | 10,36/10,92 |
| Testvideo 4 | AMD 680M | 17 | 4,64 % | 7,22/7,82 | 8,83/9,20 | 11,64/11,84 |
| Testvideo 4 | AMD 680M | 18 | 51,72 % | 8,97/9,41 | 11,53/12,35 | 14,98/15,26 |
| Testvideo 5 | NVIDIA P1000 | 23 | 7,83 % | 3,84/4,31 | 7,28/7,57 | 7,16/7,56 |
| Testvideo 5 | NVIDIA P1000 | 24 | 21,74 % | 4,22/4,48 | 7,81/8,54 | 7,85/8,14 |
| Testvideo 5 | NVIDIA P1000 | 26 | 44,82 % | 5,00/5,23 | 8,84/9,44 | 9,33/9,98 |
| Testvideo 5 | Intel QSV | 12 | -5,52 % | 2,72/3,57 | 5,61/7,03 | 4,58/6,04 |
| Testvideo 5 | Intel QSV | 14 | 30,69 % | 3,40/4,30 | 6,52/7,63 | 5,89/7,16 |
| Testvideo 5 | Intel QSV | 16 | 56,56 % | 4,24/5,15 | 7,53/8,78 | 7,26/8,46 |
| Testvideo 5 | AMD 680M | 16 | -25,06 % | 2,77/3,07 | 5,70/6,21 | 4,79/5,08 |
| Testvideo 5 | AMD 680M | 17 | -6,59 % | 3,21/3,51 | 6,26/6,73 | 5,67/5,99 |
| Testvideo 5 | AMD 680M | 18 | 46,18 % | 4,02/4,42 | 7,32/7,54 | 7,06/7,38 |

In Testvideo 5, Intel ICQ 14 die Größe um 30,69%. Der Full-HD-Mittelverlust von 3,40 erfüllt das 3,5-Ziel. Die Simulation eines 4K-Displays in normaler Entfernung erhöht den mittleren Verlust auf 6,52 Punkte, über dem Ziel von 6. Dies zeigt, warum die Display-Canvas für HD-Quellen wichtig sind.

### Validierung der Wahrnehmungssuche

Der Optimierer lief auf beiden Clips mit drei GPUs und drei Anzeigebedingungen. Die Ergebnisse beschreiben die tatsächlichen Probeneinsparungen und das gemessene Ziel.

| Video | GPU | Anzeige | Ergebnis | Analysezeit |
| --- | --- | --- | --- | ---: |
| Testvideo 5 | NVIDIA P1000 | Full HD | Originalbewahrung | 18,5 s |
| Testvideo 5 | NVIDIA P1000 | 4K bei Normalentfernung | Originalbewahrung | 26,9 s |
| Testvideo 5 | NVIDIA P1000 | 4K nah dran | Originalbewahrung | 31,1 s |
| Testvideo 5 | Intel QSV | Full HD |  30,69 % | 12,5 s |
| Testvideo 5 | Intel QSV | 4K bei Normalentfernung | Originalbewahrung | 24,3 s |
| Testvideo 5 | Intel QSV | 4K nah dran | Originalbewahrung | 32,5 s |
| Testvideo 4 | NVIDIA P1000 | Full HD | Originalbewahrung | 18,7 s |
| Testvideo 4 | NVIDIA P1000 | 4K bei Normalentfernung | Originalbewahrung | 29,0 s |
| Testvideo 4 | NVIDIA P1000 | 4K nah dran | Originalbewahrung | 34,7 s |
| Testvideo 4 | Intel QSV | Full HD | Originalbewahrung | 30,9 s |
| Testvideo 4 | Intel QSV | 4K bei Normalentfernung | Originalbewahrung | 40,1 s |
| Testvideo 4 | Intel QSV | 4K nah dran | Originalbewahrung | 48,9 s |
| Testvideo 5 | AMD 680M | Full HD | Originalbewahrung | 11,4 s |
| Testvideo 5 | AMD 680M | 4K bei Normalentfernung | Originalbewahrung | 23,3 s |
| Testvideo 5 | AMD 680M | 4K nah dran | Originalbewahrung | 35,7 s |
| Testvideo 4 | AMD 680M | Full HD | Originalbewahrung | 15,5 s |
| Testvideo 4 | AMD 680M | 4K bei Normalentfernung | Originalbewahrung | 28,6 s |
| Testvideo 4 | AMD 680M | 4K nah dran | Originalbewahrung | 35,4 s |

In Testvideo 5, Intel ICQ 14 das Full HD-Ziel mit 30,69% Einsparungen. Bei normaler 4K-Distanz sparte ICQ 13 13,67%, verlor aber 6,21 Punkte im anspruchsvollsten Fenster (Ziel 6). ICQ 12 verlor 5,72 Punkte, aber der Clip wuchs um 5,52%. Der Optimierer übersprang die Konvertierung.

Wir testeten auch den Vollepisode-Pfad auf Intel QSV mit fünf Fenstern über die 47:50 Laufzeit von Testvideo 5. Die Analyse endete in 17,3 Sekunden innerhalb des 90-Sekunden-Budgets. Keine Einstellung erfüllte sowohl Qualitäts- als auch Sparziele. ICQ 3 erzielte einen Verlust von 3,97/6,55 mit einem geschätzten Wachstum von 262,2% in den Fenstern. Das Original wurde beibehalten und die gesamte Episode blieb unkodiert.

Die neue Wahrnehmungs-Canvas bestanden 223 Python-Tests und die UI-Suite. NVIDIA und Intel Routen wurden mit Revision 24 Profilen verifiziert.

## Vergleich von Wahrnehmungszielen für 4K bei normaler Betrachtungsentfernung

Neun Film- und GPU-Paare wurden in isolierten Umgebungen verglichen. Der Test umfasste 30 Optimierer-Läufe über fünf Clips, drei GPUs und zwei Ziele, mit zwei Wiederholungen für unregelmäßige Kadenz. Jede Suche hatte ein 90-Sekunden-Limit. SDR verglich das aktuelle 6/9-Ziel mit 4,5/7. HDR10 und Dolby Vision verglichen 7,5/11 mit 6/9. Die Werte sind der maximale mittlere Verlust und P95 in VMAF-Punkten.

Wir haben den originalen Testvideo 1-Clip und die zweiten Kalibrierungsclips von Testvideo 2 bei 10% und 70% und Testvideo 3 bei 10% und 85% verwendet. SHA-256 verifizierte alle fünf Dateien systemübergreifend. Jeder Clip wurde unabhängig voneinander optimiert. Die anschließende Bewertung verwendete zwei ausgerichtete Fenster mit 24 Frames pro Clip. HDR-Tests maßen die ausgewählte Szene und ein weiteres Fenster fünf Sekunden später. Auflösung, Tiefe, Reichweite, Zeitachse und Metadaten wurden überprüft.

| Video | GPU | Current · Einsparungen und mittlerer Verlust/P95 | Vorgeschlagen · Einsparungen und mittlerer Verlust/P95 |
| --- | --- | --- | --- |
| Testvideo 1 | NVIDIA P1000 | 94,67 % · 5,95/6,33 | 91,04 % · 4,34/4,41 |
| Testvideo 1 | Intel QSV | 93,30 % · 5,47/6,69 | 88,69 % · 4,22/5,27 |
| Testvideo 1 | AMD 680M | 94,01 % · 5,67/6,01 | 90,57 % · 4,39/4,64 |
| Testvideo 2 | NVIDIA P1000 | 59,61 % · 7,20/9,77 | 37,16 % · 5,34/7,54 |
| Testvideo 2 | Intel QSV | 61,33 % · 7,96/11,90 (abgelehnt) | Originalbewahrung |
| Testvideo 2 | AMD 680M | 64,03 % · 8,83/11,91 (abgelehnt) | 48,37 % · 6,64/9,39 (abgelehnt) |
| Testvideo 3 | NVIDIA P1000 | Originalbewahrung | Originalbewahrung |
| Testvideo 3 | Intel QSV | Originalbewahrung | Originalbewahrung |
| Testvideo 3 | AMD 680M | Originalbewahrung | Originalbewahrung |

Alle drei GPUs erreichten beide Ziele für Testvideo 1. Der Vorschlag ergab 91,04% Einsparungen bei NVIDIA, 90,57% bei AMD und 88,69% bei Intel. Für Testvideo 2 erfüllte in beiden Szenen nur NVIDIA die Kriterien. Der maximale mittlere Verlust fiel von 7,20 auf 5,34 und P95 von 9,77 auf 7,54, wobei die Einsparungen um 22,45 Prozentpunkte zurückgingen. Die Szenen verwendeten unterschiedliche Settings. Bei der Prüfung in voller Länge wurde durchgehend eine Einstellung vorgenommen.

Unabhängige Überprüfungen fanden verpasste Ziele, die die automatische Suche übersehen hatte. Der HDR10-Clip bei 10% auf AMD erreichte 6,64/9,39 gegen ein Ziel von 6/9. Intel wiederholte die 70%-Szene mit einer deaktivierten B-Frame-Neuordnung in ICQ, da die DTS-Werte am Ende des Clips nicht monoton waren. Der Testbehälter hat diese Schutzeinrichtung angebracht. Einige Intel- und NVIDIA-Suchen erreichten das 90-Sekunden-Limit. Übersprungene Fälle deuten darauf hin, dass innerhalb dieses Budgets kein gültiger Output gefunden wurde.

### Ergebnisse in voller Länge mit dem vorgeschlagenen Ziel

**Testvideo 1 · NVIDIA P1000**. Verschlüsselt und verifiziert. Gesamteinsparungen 68,81%, CQ 24, maximaler mittlerer Verlust 3,11 und maximaler P95 3,37 in 6 Szenen. Beide Limits wurden eingehalten.

**Testvideo 2 · NVIDIA P1000**. Verschlüsselt und verifiziert. Gesamteinsparungen 35,93%, CQ 20, maximaler Mittelwertverlust 6,36 und maximaler P95 7,31 in 6 Szenen. Die Szene mit 70% übertraf die mittlere Verlustgrenze von 6 Punkten. Der Optimierer maß sechs verschiedene Positionen und wählte CQ 20 mit einem maximalen Verlust von 5,52 Punkten aus. Eine unabhängige Bewertung von 70% ergab 6,36 Punkte. Eine frühere Kalibrierung mit CQ 19 erreichte 5,79/6,68 in beiden anspruchsvollen Szenen. Es ist ein Kandidat für einen weiteren langen Prozess.

Für Testvideo 3 hat die Platzreservierung der AMD-Warteschlange die verfügbare Kapazität überschritten. Der Optimierer lief direkt auf dem Read-Only-Original an sechs Positionen. Alle drei Kandidaten scheiterten beide Limits an der dritten Position, die der Optimierer zuerst getestet hatte. Der niedrigste mittlere Verlust betrug 7,05 und P95 11,83. Die Analyse dauerte 27,6 Sekunden und das Original wurde beibehalten.

### Prüfung von Audio- und Untertiteln

Für Testvideo 1 umfassten die Prüfungen acht Audiospuren und drei Untertitelspuren mit Hashes, Paketzählungen und Timing-Vergleichen. Die maximale Differenz betrug 0 μs. Eine unabhängige Diagnose wiederholte die Überprüfung mit ganzzahligen Mikrosekunden.

Der HDR10-Output von Testvideo 2 hat keine Gleitkomma-Timing-Checks durchgeführt. Unabhängige Überprüfung fand 546 falsche Ablehnungen in drei DTS-Spuren. Paket-Hashes und -Zählungen wurden über fünf Audio- und sieben Untertitel-Tracks verifiziert. Die maximale Differenz zum Video betrug genau 3.000 μs, innerhalb der 3 ms Grenze. Das Ergebnis wurde in einer isolierten Warteschlange wiederhergestellt und HDR10-Metadaten validiert. Abschnitt 6 beschreibt den ganzzahligen Mikrosekunden-Fix.

Im Vergleich zu früheren NVIDIA-Standard-Tests hat Testvideo 1 3,62 Prozentpunkte mehr eingespart, wobei der maximale mittlere Verlust um 0,30 erhöht wurde. Testvideo 2 sparte 11,24 Prozentpunkte weniger und reduzierte den maximalen mittleren Verlust um 1,40. Diese Tests schlossen Volllängenkodierungen mit dem vorherigen Wahrnehmungsziel aus.

Die normalen 4K-Ziele bleiben 6/9 für SDR und 7,5/11 für HDR.
