# Validierung der GPU-Profile von HWEncoderX

Je nach Bildschirm kann der perzeptuelle Modus für dieselbe Szene eine andere Einstellung wählen. Bei Testvideo 5 wurde ein Testausschnitt 30,69 % kleiner und hielt die Grenzwerte für Full HD ein. Bei 4K mit üblichem Abstand lag der mittlere Verlust 0,52 Punkte über dem Grenzwert.

[Perzeptueller Modus](modo-perceptual.md)

Der Prüfstand umfasste drei GPUs in zwei Rechnern. Im Hauptrechner wurden die NVIDIA Quadro P1000 mit NVENC und die Intel Alder Lake-P GT1 (UHD Graphics) mit Quick Sync getestet, im zweiten die AMD Rembrandt Radeon 680M mit VAAPI.

## Hardware und Umgebung

| GPU | Encoder-Engine | Protokollierter Treiber | Testumgebung |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC, Quelle und Ziel auf NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC, Quelle und Ziel auf NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC, Quelle und Ziel auf lokalem Speicher |

<span id="quellen-und-einstellungen"></span>

### Quellen und Konfigurationen

| Quelle | Format | Größe (GiB) | Auflösung | Dynamikumfang | Laufzeit laut Container | Ursprüngliche Videobitrate | Audio-/Untertitelspuren | Angeforderter Ausschnitt |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Testvideo 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 Bit | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Testvideo 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 Bit | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Testvideo 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 Bit | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Testvideo 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 Bit | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Testvideo 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 Bit | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

<span id="qualitätsbewertung"></span>

### Bewertung der Qualität

Jeder Test vergleicht einander zugeordnete Frames. Der Verlust pro Frame ist die Differenz zwischen Referenz und Ergebnis, mindestens jedoch null. Die Tabellen zeigen die Höchstwerte von Mittelwert und P95 je Szene. Für 4K wurde das Modell 3H verwendet, außer in den Spalten für 4K mit geringem Abstand, die das Modell für 1,5H nutzen. Die Tabelle zu Testvideo 4 gilt für einen Full-HD-Bildschirm (3H). Die HDR-Prüfung umfasst das Basissignal und eine unabhängige Kontrolle der Metadaten.

<span id="ergebnisse-für-vollständige-filme"></span>

## Ergebnisse vollständiger Filme

Sieben Neukomprimierungen im Modus Standard. Die Gesamteinsparung schließt die kopierten Spuren ein, die Videoeinsparung berücksichtigt nur die Videopakete. Die sechs Fenster mit je 24 Frames lagen zwischen 10 % und 85 % der Laufzeit. Die Zeiten enthalten das Lesen und Schreiben auf NAS oder lokaler Festplatte.

### Größe und Bitrate

| Video | GPU | Einstellung im Modus Standard | Original (GiB) | Ausgabe (GiB) | Gesamteinsparung | Videoeinsparung | Video: Original → Ausgabe (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Testvideo 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19 % | 73,21 % | 92,13 → 24,68 |
| Testvideo 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47 % | 78,02 % | 92,13 → 20,25 |
| Testvideo 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17 % | 55,75 % | 64,20 → 28,41 |
| Testvideo 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69 % | 49,26 % | 64,20 → 32,57 |
| Testvideo 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29 % | 32,18 % | 87,46 → 59,31 |
| Testvideo 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01 % | 21,27 % | 87,46 → 68,86 |
| Testvideo 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86 % | 13,67 % | 87,46 → 75,50 |

### Qualität, Integrität und Leistung

| Video | GPU | Mittelwert aus 6 Szenen | Schlechtester Mittelwert | Schlechtester P95 | Szenen | Spuren (Audio / Untertitel) | HDR verifiziert | Gesamtzeit (min) | Kodiergeschwindigkeit |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Testvideo 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · vollständig | SDR | 64,8 | 2,52× |
| Testvideo 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · vollständig | SDR | 93,3 | 1,63× |
| Testvideo 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · vollständig | Ja · HDR10 | 142,2 | 2,25× |
| Testvideo 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · vollständig | Ja · HDR10 | 260,8 | 1,14× |
| Testvideo 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · vollständig | Ja · Dolby Vision | 200,8 | 2,08× |
| Testvideo 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · vollständig | Ja · Dolby Vision | 181,5 | 1,22× |
| Testvideo 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · vollständig | Ja · Dolby Vision | 67,2 | 2,29× |

<span id="verlust-nach-szene-für-jeden-film"></span>

### Verlust je Szene und Film

Jede Zelle zeigt den mittleren Verlust / P95 an denselben Stellen des Videos.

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

<span id="vergleich-der-modi-auf-uhd-hevc-clips"></span>

## Vergleich der Modi an UHD-Ausschnitten in HEVC

Die Ergebnisse der Ausschnitte beziehen sich auf das Video. CQ, ICQ und QP sind Skalen der jeweiligen Engine. VBR gibt die Zielbitrate an. In den automatischen Modi dient der gemessene Verlust als Anhaltspunkt. Der perzeptuelle Modus wendet die Grenzwerte des jeweiligen Bildschirms an.

### Testvideo 1 · 4K SDR

| GPU | Modus | Getestete Einstellung | Videoeinsparung | Höchster mittlerer Verlust | P95 | Perzeptuelles Ziel |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualität | CQ 20 | 60,22 % | 1,99 | 2,16 | — |
| NVIDIA NVENC | Standard | CQ 23 | 73,98 % | 2,48 | 2,67 | — |
| NVIDIA NVENC | Kompression | CQ 26 | 84,11 % | 3,18 | 3,44 | — |
| NVIDIA NVENC | Perzeptuell | CQ 32 | 94,67 % | 5,95 | 6,33 | Erreicht |
| Intel QSV | Qualität | VBR 30,40 Mbps | 67,74 % | 1,84 | 2,45 | — |
| Intel QSV | Standard | VBR 20,27 Mbps | 78,48 % | 2,32 | 2,74 | — |
| Intel QSV | Kompression | VBR 16,58 Mbps | 82,21 % | 2,58 | 3,04 | — |
| Intel QSV | Perzeptuell | ICQ 18 | 93,30 % | 5,47 | 6,69 | Erreicht |
| AMD VAAPI | Qualität | QP 15 | 71,52 % | 2,51 | 2,57 | — |
| AMD VAAPI | Standard | QP 18 | 85,72 % | 3,38 | 3,50 | — |
| AMD VAAPI | Kompression | QP 22 | 90,57 % | 4,39 | 4,64 | — |
| AMD VAAPI | Perzeptuell | QP 25 | 94,01 % | 5,67 | 6,01 | Erreicht |

### Testvideo 2 · 4K HDR10

| GPU | Modus | Getestete Einstellung | Videoeinsparung | Höchster mittlerer Verlust | P95 | Perzeptuelles Ziel |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualität | CQ 18 | 19,90 % | 0,61 | 2,46 | — |
| NVIDIA NVENC | Standard | CQ 22 | 51,10 % | 2,03 | 5,04 | — |
| NVIDIA NVENC | Kompression | CQ 24 | 62,93 % | 3,51 | 7,86 | — |
| NVIDIA NVENC | Perzeptuell | CQ 25 | 67,23 % | 4,36 | 9,48 | Erreicht |
| Intel QSV | Qualität | VBR 43,65 Mbps | 38,82 % | 1,02 | 3,49 | — |
| Intel QSV | Standard | VBR 32,74 Mbps | 54,18 % | 1,75 | 5,65 | — |
| Intel QSV | Kompression | VBR 25,68 Mbps | 64,04 % | 3,16 | 8,89 | — |
| Intel QSV | Perzeptuell | ICQ 11 | 71,86 % | 4,92 | 9,85 | Erreicht |
| AMD VAAPI | Qualität | QP 14 | 51,67 % | 2,29 | 5,87 | — |
| AMD VAAPI | Standard | QP 16 | 60,33 % | 3,67 | 6,67 | — |
| AMD VAAPI | Kompression | QP 18 | 72,19 % | 5,74 | 9,68 | — |
| AMD VAAPI | Perzeptuell | QP 19 | 74,81 % | 6,49 | 9,99 | Erreicht |

### Testvideo 3 · 4K DV 8.1

| GPU | Modus | Getestete Einstellung | Videoeinsparung | Höchster mittlerer Verlust | P95 | Perzeptuelles Ziel |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualität | CQ 18 | 1,75 % | 6,66 | 7,19 | — |
| NVIDIA NVENC | Standard | CQ 20 | 29,19 % | 8,34 | 8,84 | — |
| NVIDIA NVENC | Kompression | CQ 22 | 44,57 % | 9,27 | 9,90 | — |
| NVIDIA NVENC | Perzeptuell | CQ 19 | 14,44 % | 7,34 | 8,05 | Erreicht |
| Intel QSV | Qualität | VBR 79,59 Mbps | 9,68 % | 6,02 | 8,55 | — |
| Intel QSV | Standard | VBR 69,97 Mbps | 19,91 % | 6,76 | 9,65 | — |
| Intel QSV | Kompression | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | — |
| Intel QSV | Perzeptuell | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | Erreicht |
| AMD VAAPI | Qualität | VBR 83,96 Mbps | 6,96 % | 7,35 | 8,24 | — |
| AMD VAAPI | Standard | VBR 76,96 Mbps | 12,04 % | 7,46 | 8,21 | — |
| AMD VAAPI | Kompression | VBR 64,72 Mbps | 24,41 % | 8,60 | 9,44 | — |
| AMD VAAPI | Perzeptuell | VBR 79,22 Mbps | 10,04 % | 7,40 | 7,95 | Erreicht |

<span id="einstellungen-für-die-getesteten-high-bitrate-quellen"></span>

### Verwendete Parameter für die getesteten Quellen mit hoher Bitrate

Die SDR-Werte gelten weiterhin. Revision 27 hat die Werte für HDR10 und Dolby Vision geändert: Die aktuellen stehen unter [Ausgewählte Werte und Vergleich mit dem früheren Profil](#ausgewählte-werte-und-vergleich-mit-dem-früheren-profil).

| GPU / Signal | Qualität | Standard | Kompression |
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

Die Intel-Werte beziehen sich auf Quick Sync. Wird Dolby Vision auf Alder Lake-P mit automatisch gewählter Engine beibehalten, bevorzugt die Anwendung VAAPI, wenn dieser Pfad den GPU-Test besteht. In diesem Fall komprimieren die automatischen Modi Quellen mit hoher Bitrate ab QP 16, 18 und 20 neu.

<span id="hd-avc-zu-hevc-konvertierung-testvideo-4"></span>

## Konvertierung von AVC HD in HEVC · Testvideo 4

| GPU | Modus | Wert | Videoeinsparung | Höchster mittlerer Verlust | P95 | Perzeptuelles Ziel |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Qualität | CQ 25 | 12,42 % | 7,81 | 8,04 | — |
| NVIDIA P1000 | Standard | CQ 26 | 23,29 % | 8,27 | 8,91 | — |
| NVIDIA P1000 | Kompression | CQ 29 | 54,91 % | 10,40 | 10,71 | — |
| NVIDIA P1000 | Perzeptuell | CQ 25 | 12,42 % | 7,81 | 8,04 | Nicht erreicht |
| Intel QSV | Qualität | ICQ 13 | 36,95 % | 8,68 | 10,12 | — |
| Intel QSV | Standard | ICQ 14 | 48,76 % | 9,27 | 10,43 | — |
| Intel QSV | Kompression | ICQ 16 | 63,95 % | 10,76 | 12,13 | — |
| Intel QSV | Perzeptuell | ICQ 11 | 8,55 % | 7,53 | 9,52 | Nicht erreicht |
| AMD 680M | Qualität | QP 17 | 4,64 % | 7,22 | 7,82 | — |
| AMD 680M | Standard | QP 18 | 51,72 % | 8,97 | 9,41 | — |
| AMD 680M | Kompression | QP 20 | 61,01 % | 9,84 | 10,34 | — |
| AMD 680M | Perzeptuell | QP 17 | 4,64 % | 7,22 | 7,82 | Nicht erreicht |

<span id="perzeptuelle-beurteilung-von-hd-inhalten-auf-4k-displays"></span>

## Perzeptuelle Bewertung von HD-Inhalten auf 4K-Bildschirmen

Dieselben 18 Kodierungen wurden für jeden Bildschirm in zwei Fenstern mit je 24 Frames bewertet. Bei Video 5 mit Intel ICQ 14 stieg der Mittelwert von 3,40 bei Full HD auf 6,52 bei 4K mit üblichem Abstand.

| Video | GPU | Feste Einstellung | Einsparung im Testausschnitt | Full HD: Mittelwert/P95 | 4K, üblicher Abstand: Mittelwert/P95 | 4K, geringer Abstand: Mittelwert/P95 |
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

<span id="validierung-der-wahrnehmungssuche"></span>

### Validierung der perzeptuellen Suche

Von den 18 Suchläufen hielt nur einer beide Grenzwerte ein und verringerte die Größe. „Original behalten“ bedeutet, dass die Suche in der verfügbaren Zeit keine gültige Alternative gefunden hat.

| Video | GPU | Bildschirm | Ergebnis | Analysezeit |
| --- | --- | --- | --- | ---: |
| Testvideo 5 | NVIDIA P1000 | Full HD | Original behalten | 18,5 s |
| Testvideo 5 | NVIDIA P1000 | 4K, üblicher Abstand | Original behalten | 26,9 s |
| Testvideo 5 | NVIDIA P1000 | 4K, geringer Abstand | Original behalten | 31,1 s |
| Testvideo 5 | Intel QSV | Full HD | Einsparung 30,69 % | 12,5 s |
| Testvideo 5 | Intel QSV | 4K, üblicher Abstand | Original behalten | 24,3 s |
| Testvideo 5 | Intel QSV | 4K, geringer Abstand | Original behalten | 32,5 s |
| Testvideo 4 | NVIDIA P1000 | Full HD | Original behalten | 18,7 s |
| Testvideo 4 | NVIDIA P1000 | 4K, üblicher Abstand | Original behalten | 29,0 s |
| Testvideo 4 | NVIDIA P1000 | 4K, geringer Abstand | Original behalten | 34,7 s |
| Testvideo 4 | Intel QSV | Full HD | Original behalten | 30,9 s |
| Testvideo 4 | Intel QSV | 4K, üblicher Abstand | Original behalten | 40,1 s |
| Testvideo 4 | Intel QSV | 4K, geringer Abstand | Original behalten | 48,9 s |
| Testvideo 5 | AMD 680M | Full HD | Original behalten | 11,4 s |
| Testvideo 5 | AMD 680M | 4K, üblicher Abstand | Original behalten | 23,3 s |
| Testvideo 5 | AMD 680M | 4K, geringer Abstand | Original behalten | 35,7 s |
| Testvideo 4 | AMD 680M | Full HD | Original behalten | 15,5 s |
| Testvideo 4 | AMD 680M | 4K, üblicher Abstand | Original behalten | 28,6 s |
| Testvideo 4 | AMD 680M | 4K, geringer Abstand | Original behalten | 35,4 s |

<span id="zweite-hdr10-und-dolby-vision-kalibrierung-revision-27"></span>

## Zweite Kalibrierung für HDR10 und Dolby Vision · Revision 27

Revision 27 vergleicht die früheren und die neuen Einstellungen an Ausschnitten in HDR10 und Dolby Vision. Die Ergebnisse vollständiger Videos gehören zu den früheren Profilen. Die zusammengefasste Einsparung bezieht sich auf die Videobytes.

<span id="ausgewählte-einstellungen-und-vergleich-mit-dem-vorherigen-profil"></span>

### Ausgewählte Werte und Vergleich mit dem früheren Profil

| Signal | GPU | Modus | Einstellung: früher → neu | Videoeinsparung | Höchster mittlerer Verlust | Höchster P95 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Qualität | CQ 18 → CQ 18 | 20,73 → 20,73 % | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Standard | CQ 22 → CQ 19 | 54,44 → 30,80 % | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Kompression | CQ 24 → CQ 21 | 66,93 → 47,51 % | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Qualität | VBR 68 % → VBR 68 % | 35,75 → 35,75 % | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Standard | VBR 51 % → VBR 60 % | 51,67 → 43,18 % | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Kompression | VBR 40 % → VBR 40 % | 62,12 → 62,12 % | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Qualität | QP 14 → QP 8 | 67,31 → 17,63 % | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Standard | QP 16 → QP 10 | 75,69 → 37,65 % | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Kompression | QP 18 → QP 11 | 86,36 → 47,71 % | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Qualität | CQ 18 → CQ 18 | 8,54 → 8,54 % | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Standard | CQ 20 → CQ 19 | 29,97 → 21,39 % | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Kompression | CQ 22 → CQ 20 | 48,61 → 29,97 % | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Qualität | VBR 91 % → VBR 91 % | 9,60 → 9,60 % | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Standard | VBR 80 % → VBR 85 % | 20,07 → 15,23 % | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Kompression | VBR 74 % → VBR 80 % | 25,90 → 20,07 % | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Qualität | VBR 96 % → VBR 96 % | 6,17 → 6,17 % | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Standard | VBR 88 % → VBR 90 % | 13,86 → 11,90 % | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Kompression | VBR 74 % → VBR 80 % | 27,72 → 21,46 % | 11,30 → 10,78 | 13,27 → 13,34 |

<span id="zweite-kalibrierergebnisse"></span>

### Vollständige Ergebnismatrix der zweiten Kalibrierung

| Signal | GPU | Einstellung | Zusammengefasste Einsparung | Höchster mittlerer Verlust | Höchster P95 |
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

<span id="vergleich-von-wahrnehmungszielen-für-4k-bei-normaler-betrachtungsentfernung"></span>

## Vergleich perzeptueller Ziele bei 4K mit üblichem Abstand

Die aktuellen Grenzwerte für 4K mit üblichem Abstand (6/9 bei SDR und 7,5/11 bei HDR) wurden mit strengeren Grenzwerten (4,5/7 und 6/9) verglichen. Jede Zelle enthält die Videoeinsparung des Ausschnitts sowie den höchsten mittleren Verlust / höchsten P95.

| Video | GPU | 6/9 · 7,5/11 · Einsparung und mittlerer Verlust/P95 | 4,5/7 · 6/9 · Einsparung und mittlerer Verlust/P95 |
| --- | --- | --- | --- |
| Testvideo 1 | NVIDIA P1000 | 94,67 % · 5,95/6,33 | 91,04 % · 4,34/4,41 |
| Testvideo 1 | Intel QSV | 93,30 % · 5,47/6,69 | 88,69 % · 4,22/5,27 |
| Testvideo 1 | AMD 680M | 94,01 % · 5,67/6,01 | 90,57 % · 4,39/4,64 |
| Testvideo 2 | NVIDIA P1000 | 59,61 % · 7,20/9,77 | 37,16 % · 5,34/7,54 |
| Testvideo 2 | Intel QSV | 61,33 % · 7,96/11,90 (abgelehnt) | Original behalten |
| Testvideo 2 | AMD 680M | 64,03 % · 8,83/11,91 (abgelehnt) | 48,37 % · 6,64/9,39 (abgelehnt) |
| Testvideo 3 | NVIDIA P1000 | Original behalten | Original behalten |
| Testvideo 3 | Intel QSV | Original behalten | Original behalten |
| Testvideo 3 | AMD 680M | Original behalten | Original behalten |

Bei zwei vollständigen Videos mit NVIDIA und den strengeren Grenzwerten betrug die Einsparung 68,81 % bei Video 1 (3,11/3,37) und 35,93 % bei Video 2 (6,36/7,31). Bei Video 2 überschritt eine unabhängige Prüfung bei 70 % der Laufzeit den Grenzwert von 6 Punkten für den Mittelwert.

Die Messungen beschreiben die analysierten Szenen. An anderen Stellen kann eine Bewertung andere Verluste ergeben. Auch die Einsparung eines Testausschnitts sagt die endgültige Größe nicht voraus.
