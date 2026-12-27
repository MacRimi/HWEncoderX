# Overenie profilov GPU v HWEncoderX

Testovacia zostava obsahovala tri GPU v dvoch systémoch. Hlavný systém používal NVIDIA Quadro P1000 s NVENC a Intel Alder Lake-P GT1 (UHD Graphics) s Quick Sync. Druhý systém používal AMD Rembrandt Radeon 680M s VAAPI.

## 1. Zhrnutie

V režime Automaticky · Štandard sme vykonali sedem úplných rekompresií troch 10-bitových videí 4K HEVC. Porovnali sme 36 kombinácií GPU a režimu na klipoch z troch zdrojov UHD a 12 na HD AVC klipe. Výsledky zachované rozlíšenie, počet snímok, dynamický rozsah, audio a titulky. Všetkých sedem prešlo kontrolou integrity, vrátane HDR10 a Dolby Vision 8.1 zachovanie tam, kde je to vhodné. Šesť pozícií na filme dal 42 meraní.

- Testovacie video 1 zaznamenala značné úspory s nízkymi stratami. NVIDIA uložila 65,19% veľkosti súboru a Intel zachránil 69,47%. Obe verzie vyzerali rovnako vo vizuálnej recenzii.
- Pre Testovacie video 2, NVIDIA zachránil 47,17% a Intel zachránil 41,69%. Intel mal nižšiu maximálnu priemernú stratu na šiestich scénach (6.11 verzus 7.76).
- Testovacie video 3 bol najnáročnejším zdrojom. NVIDIA zachránila 30,29%, Intel 20,01% a AMD 12,86%. Intel a AMD mali podobné maximálne priemerné straty 7,39 a 7,42 bodu. NVIDIA dosiahla 8,49.
- Štandardné profily UHD SDR priniesli konzistentné výsledky. HDR10 a Dolby Vision vyžadujú rovnováhu medzi úsporami a detailmi, najmä na NVIDIA v náročných scénach.
- Validácia identifikovala a opravila chybu presnosti v kontrole synchronizácie zvuku. Skopírované zdrojové dáta zostali neporušené.

Výsledky popisujú tieto GPU, ovládače, zdroje a konfigurácie. V oddiele 9 sa podrobne opisuje revízia 27 nastavení. Celodĺžkové merania zodpovedajú profilom uvedeným pre každú skúšku.

## 2. Rozsah a metodika

### Hardware a životné prostredie

| GPU | Kódovač | Vodič | Skúšobné prostredie |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC so vstupom a výstupom na NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC so vstupom a výstupom na NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC s lokálnym vstupom a výstupom |

Testy použili Jellyfin FFmpeg 7.1.4 s MKVToolNix, dovi_tool a hdr10plus_tool na prestavbu a overovanie HDR. AMD prešiel 8-bitovými a 10-bitovými HEVC testami pomocou hardvéru QP a VBR. Limitovaný QVBR zostáva neoverený. Intel prešiel adaptívnymi 10-bitovými VBR testami HEVC. Modul jadra identifikuje ovládač pre Intel a AMD.

NVIDIA a Intel použitý profil 24 pre šesť plnodĺžkových kódov. AMD použitý diagnostický profil 26. AMD kalibrácia platí pre Rembrandt / Radeon 680M. Testy použité samostatné fronty a priečinky so zdrojovými súbormi namontovanými iba na čítanie.

### Zdroje a nastavenia

| Zdroj | Formát | Veľkosť (GiB) | Riešenie | Dynamický rozsah | Dĺžka trvania kontajnera | Pôvodný dátový tok videa | Audio a titulky | Požadovaný klip |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Testovacie video 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Testovacie video 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Testovacie video 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Testovacie video 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Testovacie video 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

Celo-dĺžkové zdroje sú vysoko-bitračné kandidáti na rekompresiu UHD HEVC. Všetky testy zostali MKV, pôvodné rozlíšenie, 10-bitová hĺbka a každá trať. Filtre obrazu, škálovanie, kompresné limity a vnímavosť režim boli vypnuté. Každý enkodér používa rovnaký video-len klip. Zarovnanie Keyframe dal 372, 384 a 408 snímok, trvajúci 15.515, 16.058 a 17.141 sekúnd.

### Hodnotenie kvality

1. Každý klip je skopírovaný s originálnym videom. Každý GPU spracúva rovnaký blok vo vybranom režime. Overujeme rozmery, počet rámov a dynamický rozsah. Metaúdaje HDR sú obnovené a kontrolované.
2. Dekódujeme originál a výstup postupne a porovnávame identické snímky. Odmeriame originál proti sebe a proti výstupu. To prináša relatívnu stratu pomocou modelov SDR a HDR VMAF projektu pre 4K pri normálnej vzdialenosti sledovania (`3d0h`).
3. Pre každý film získame 24 zarovnaných rámov na šiestich pozíciách, 10%, 25%, 40%, 55%, 70% a 85% jeho trvania. Každé porovnanie používa rovnaký dekodér pre obe verzie, QSV na hlavnom systéme a VAAPI na AMD. Dekódovanie sa môže mierne líšiť medzi systémami. Analýza HDR meria kompatibilnú základnú vrstvu a kontroluje dynamické metaúdaje samostatne.
4. Pre každý rám vypočítame max (0, VMAF_reference - VMAF_result). Zaznamenávame priemer a 95. percentil (P95) týchto strát. Porovnania používajú najhorší priemer a najhorší P95 na šiestich pozíciách. Nižšia strata znamená väčšiu vernosť podľa modelu. Meranie zahŕňa vzorkované scény.
5. Pre HDR overujeme SHA-256 hašé, počíta a načasovanie paketov pre každú skopírovanú skladbu. Pre SDR používame FFmpeg streamhash pre každú trať. Jazyky, vlajky, hĺbka bitu, rozlíšenie a dynamický rozsah signalizácie sú zachované.

HWEncoderX používa interné ciele kvality. Štandardná referenčná hodnota UHD SDR je 4,5 priemernej straty a 7 P95. Pre UHD HDR/DV sú hodnoty 6 a 9. Perceptuálne ciele pre normálnu vzdialenosť sú 6/9 pre SDR a 7,5/11 pre HDR. Automatické prednastavenia používajú kalibrované nastavenia a tieto kritériá riadia ich preskúmanie. Vnímavý režim meria zdroj a vyberá nastavenia na základe jeho scén. H.264 až HEVC používa samostatné odkazy.

## 3. Výsledky celých filmov

### Veľkosť a dátový tok

| Video | GPU | Stanovenie normy | Originál (GiB) | Výstup (GiB) | Celkové úspory | Úspory videa | Pôvodné → výstupné video (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Testovacie video 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19 % | 73,21 % | 92,13 → 24,68 |
| Testovacie video 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47 % | 78,02 % | 92,13 → 20,25 |
| Testovacie video 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17 % | 55,75 % | 64,20 → 28,41 |
| Testovacie video 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69 % | 49,26 % | 64,20 → 32,57 |
| Testovacie video 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29 % | 32,18 % | 87,46 → 59,31 |
| Testovacie video 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01 % | 21,27 % | 87,46 → 68,86 |
| Testovacie video 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86 % | 13,67 % | 87,46 → 75,50 |

One GiB equals 2³⁰ bytes and Mbps means 10⁶ bits per second. Celkové úspory zahŕňajú audio, titulky a kontajner nad hlavou.

### Kvalita, integrita a výkonnosť

| Video | GPU | Priemer v 6 scénach | Najhorší priemer | Najhorší P95 | Scény | Stopy (audio / titulky) | Overené HDR | Celkový čas (min) | Rýchlosť kódovania |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Testovacie video 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · neporušený | SDR | 64,8 | 2,52× |
| Testovacie video 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · neporušený | SDR | 93,3 | 1,63× |
| Testovacie video 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · neporušený | Áno · HDR10 | 142,2 | 2,25× |
| Testovacie video 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · neporušený | Áno · HDR10 | 260,8 | 1,14× |
| Testovacie video 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · neporušený | Áno · Dolby Vision | 200,8 | 2,08× |
| Testovacie video 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · neporušený | Áno · Dolby Vision | 181,5 | 1,22× |
| Testovacie video 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · neporušený | Áno · Dolby Vision | 67,2 | 2,29× |

Doby fronte zahŕňajú počiatočnú analýzu, kódovanie, obnovu HDR a overenie. Rýchlosť pochádza z konečného stavu kódovania. NVIDIA a Intel časy zahŕňajú NAS I/O a súbežné GPU práce. AMD používal miestny disk. Počiatočný prenos Testovacie video 3 do AMD trvalo 89 minút nad spojením 100 Mbps. Presuny a dodatočné kontroly vymáhania sa stanovili oddelene. V tabuľke sa meria pracovný postup ako celok. Pravidelné záznamy používajú na každom systéme rôzne hodiny. Celkový čas fronty a hlásené rýchlosť kódovania sú najspoľahlivejšie opatrenia.

### Strata podľa scény pre každý film

Každá bunka vykazuje priemernú stratu / P95 pre rovnaké pozície videa.

#### Testovacie video 1

| Poloha | Čas (-y) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 761,010 | 2,32 / 2,61 | 2,33 / 2,77 |
| 25 % | 1902,484 | 1,99 / 2,59 | 1,94 / 3,08 |
| 40 % | 3043,958 | 2,74 / 2,98 | 2,85 / 3,54 |
| 55 % | 4185,431 | 2,50 / 2,73 | 2,81 / 3,62 |
| 70 % | 5326,905 | 2,38 / 2,49 | 2,33 / 2,96 |
| 85 % | 6468,379 | 2,81 / 2,92 | 2,85 / 3,64 |

#### Testovacie video 2

| Poloha | Čas (-y) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 1060,726 | 5,33 / 7,64 | 4,23 / 8,53 |
| 25 % | 2651,774 | 1,76 / 3,68 | 1,05 / 3,28 |
| 40 % | 4242,780 | 4,77 / 5,28 | 2,96 / 3,99 |
| 55 % | 5833,828 | 5,01 / 6,86 | 3,63 / 4,64 |
| 70 % | 7424,876 | 7,76 / 9,00 | 6,11 / 6,75 |
| 85 % | 9015,924 | 5,23 / 5,60 | 3,97 / 4,79 |

#### Testovacie video 3

| Poloha | Čas (-y) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10 % | 540,165 | 8,49 / 8,76 | 7,39 / 9,28 | 7,42 / 7,73 |
| 25 % | 1350,391 | 6,69 / 6,82 | 5,39 / 6,91 | 6,15 / 6,95 |
| 40 % | 2160,575 | 6,61 / 7,09 | 5,41 / 6,89 | 5,59 / 5,76 |
| 55 % | 2970,801 | 6,25 / 6,77 | 5,21 / 6,36 | 5,97 / 6,45 |
| 70 % | 3781,027 | 5,57 / 7,37 | 4,30 / 6,31 | 4,72 / 6,04 |
| 85 % | 4591,212 | 5,42 / 8,12 | 3,81 / 8,29 | 4,55 / 7,67 |

## 4. Porovnávanie režimov na klipoch UHD HEVC

CQ (NVIDIA), ICQ (Intel) a QP (AMD) sú stupnice špecifické pre kódovač. VBR je cieľová premenná dátový tok v Mbps vypočítaná z plného zdroja video dátový tok. Ukladanie tu platí pre videoklipy. Najnovšie zosúladené merania pre každé nastavenie zahŕňajú skúšky pred konečnou revíziou profilu. NVIDIA Dolby Vision výsledky pre CQ 18/20/22 sú zoskupené podľa testovanej hodnoty, ktorá zodpovedá kvalite, štandardom a kompresii v revízii 24.

### Testovacie video 1 · 4K SDR

| GPU | Režim | Testované nastavenie | Úspory videa | Maximálna priemerná strata | P95 | Vnímavý cieľ |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Kvalita | CQ 20 | 60,22 % | 1,99 | 2,16 | — |
| NVIDIA NVENC | Štandard | CQ 23 | 73,98 % | 2,48 | 2,67 | — |
| NVIDIA NVENC | Kompresia | CQ 26 | 84,11 % | 3,18 | 3,44 | — |
| NVIDIA NVENC | Vnímavý | CQ 32 | 94,67 % | 5,95 | 6,33 | Splnené |
| Intel QSV | Kvalita | VBR 30,40 Mbps | 67,74 % | 1,84 | 2,45 | — |
| Intel QSV | Štandard | VBR 20,27 Mbps | 78,48 % | 2,32 | 2,74 | — |
| Intel QSV | Kompresia | VBR 16,58 Mbps | 82,21 % | 2,58 | 3,04 | — |
| Intel QSV | Vnímavý | ICQ 18 | 93,30 % | 5,47 | 6,69 | Splnené |
| AMD VAAPI | Kvalita | QP 15 | 71,52 % | 2,51 | 2,57 | — |
| AMD VAAPI | Štandard | QP 18 | 85,72 % | 3,38 | 3,50 | — |
| AMD VAAPI | Kompresia | QP 22 | 90,57 % | 4,39 | 4,64 | — |
| AMD VAAPI | Vnímavý | QP 25 | 94,01 % | 5,67 | 6,01 | Splnené |

### Testovacie video 2 · 4K HDR10

| GPU | Režim | Testované nastavenie | Úspory videa | Maximálna priemerná strata | P95 | Vnímavý cieľ |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Kvalita | CQ 18 | 19,90 % | 0,61 | 2,46 | — |
| NVIDIA NVENC | Štandard | CQ 22 | 51,10 % | 2,03 | 5,04 | — |
| NVIDIA NVENC | Kompresia | CQ 24 | 62,93 % | 3,51 | 7,86 | — |
| NVIDIA NVENC | Vnímavý | CQ 25 | 67,23 % | 4,36 | 9,48 | Splnené |
| Intel QSV | Kvalita | VBR 43,65 Mbps | 38,82 % | 1,02 | 3,49 | — |
| Intel QSV | Štandard | VBR 32,74 Mbps | 54,18 % | 1,75 | 5,65 | — |
| Intel QSV | Kompresia | VBR 25,68 Mbps | 64,04 % | 3,16 | 8,89 | — |
| Intel QSV | Vnímavý | ICQ 11 | 71,86 % | 4,92 | 9,85 | Splnené |
| AMD VAAPI | Kvalita | QP 14 | 51,67 % | 2,29 | 5,87 | — |
| AMD VAAPI | Štandard | QP 16 | 60,33 % | 3,67 | 6,67 | — |
| AMD VAAPI | Kompresia | QP 18 | 72,19 % | 5,74 | 9,68 | — |
| AMD VAAPI | Vnímavý | QP 19 | 74,81 % | 6,49 | 9,99 | Splnené |

### Testovacie video 3 · 4K DV 8.1

| GPU | Režim | Testované nastavenie | Úspory videa | Maximálna priemerná strata | P95 | Vnímavý cieľ |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Kvalita | CQ 18 | 1,75 % | 6,66 | 7,19 | — |
| NVIDIA NVENC | Štandard | CQ 20 | 29,19 % | 8,34 | 8,84 | — |
| NVIDIA NVENC | Kompresia | CQ 22 | 44,57 % | 9,27 | 9,90 | — |
| NVIDIA NVENC | Vnímavý | CQ 19 | 14,44 % | 7,34 | 8,05 | Splnené |
| Intel QSV | Kvalita | VBR 79,59 Mbps | 9,68 % | 6,02 | 8,55 | — |
| Intel QSV | Štandard | VBR 69,97 Mbps | 19,91 % | 6,76 | 9,65 | — |
| Intel QSV | Kompresia | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | — |
| Intel QSV | Vnímavý | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | Splnené |
| AMD VAAPI | Kvalita | VBR 83,96 Mbps | 6,96 % | 7,35 | 8,24 | — |
| AMD VAAPI | Štandard | VBR 76,96 Mbps | 12,04 % | 7,46 | 8,21 | — |
| AMD VAAPI | Kompresia | VBR 64,72 Mbps | 24,41 % | 8,60 | 9,44 | — |
| AMD VAAPI | Vnímavý | VBR 79,22 Mbps | 10,04 % | 7,40 | 7,95 | Splnené |

### Tlmočenie kalibrácie

- Testovacie video 1 vykazuje značný priestor na úspory. Tieto tri režimy sa riadia očakávaným poradím úspor a strát. V prípade NVENC a QSV sú štandardné úspory videa v plnej dĺžke blízko výsledkov klipu. Všetky tri kódovače dosiahli vnímavý cieľ na vzorke s úsporami nad 93%. Úspory vzoriek sa môžu líšiť od výsledkov počas celej dĺžky.
- Pre Testovacie video 2 všetky tri štandardné profily spĺňajú vnímavý cieľ na klipe. Najnáročnejšia scéna v celej analýze mení výsledok na NVIDIA. 36 štúdií podporuje samostatné profily pomocou GPU a signálu pre SDR a HDR.
- V Testovacie video 3, NVENC CQ 18 uložené len 1,75% z videa vo vzorke. CQ 20 ušetril 29,19% s vyššou stratou. QSV s ICQ 3 vyprodukoval súbor o 90,28% väčší v prvom teste, zatiaľ čo ICQ 6 zvýšil o 25,27%. Vnímavý režim QSV predtým vybral ICQ 8 s úsporou 0,21% a maximálnou stratou 7,18. Revízia 24 VBR vyhľadávania dosiahla 26,06% so 7,07 bodmi a P95 z 9.69. To podporuje adaptívny Quick Sync VBR pre UHD s vysokou hustotou.
- Na Radeone QP fungoval lepšie ako pri použití Intel bitrátov pre SDR a HDR10. V Dolby Vision QP 14 vzrástol o 17,75%. Kalibrovaný VBR sa vyhol tomuto zvýšeniu. Vnímavý režim ušetril 10,04% s maximálnou stratou 7,40. Nové nastavenia AMD zachovávajú QP pre SDR a HDR10 a používajú VBR pre husté Dolby Vision, ak sú k dispozícii.

### Nastavenia pre testované zdroje s vysokým obsahom dusičnanov

| GPU / signál | Kvalita | Štandard | Kompresia |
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

VBR percentá vyjadrujú cieľový dátový tok videa ako zlomok zdrojového dátového toku. Kód používa nastavenia na zdroje vysokej hustoty a upravuje ich podľa bitov na pixel na rám.

## 5. HD AVC na HEVC konverziu

| GPU | Režim | Hodnota | Úspory videa | Maximálna priemerná strata | P95 | Vnímavý cieľ |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Kvalita | CQ 25 | 12,42 % | 7,81 | 8,04 | — |
| NVIDIA P1000 | Štandard | CQ 26 | 23,29 % | 8,27 | 8,91 | — |
| NVIDIA P1000 | Kompresia | CQ 29 | 54,91 % | 10,40 | 10,71 | — |
| NVIDIA P1000 | Vnímavý | CQ 25 | 12,42 % | 7,81 | 8,04 | Chýba |
| Intel QSV | Kvalita | ICQ 13 | 36,95 % | 8,68 | 10,12 | — |
| Intel QSV | Štandard | ICQ 14 | 48,76 % | 9,27 | 10,43 | — |
| Intel QSV | Kompresia | ICQ 16 | 63,95 % | 10,76 | 12,13 | — |
| Intel QSV | Vnímavý | ICQ 11 | 8,55 % | 7,53 | 9,52 | Chýba |
| AMD 680M | Kvalita | QP 17 | 4,64 % | 7,22 | 7,82 | — |
| AMD 680M | Štandard | QP 18 | 51,72 % | 8,97 | 9,41 | — |
| AMD 680M | Kompresia | QP 20 | 61,01 % | 9,84 | 10,34 | — |
| AMD 680M | Vnímavý | QP 17 | 4,64 % | 7,22 | 7,82 | Chýba |

Odkaz je Testovacie video 4 s 15 sekundovým klipom požadovaným o 00:22:31. Skutočný blok má 432 snímok, trvá 18,018 sekúnd a obsahuje 12,133,049 video bajtov. Celý zdroj video dátový tok je 7.82 Mbps. Tento predtým komprimovaný HD zdroj ponúka rôzne úspory od rekompresie UHD.

Posledná izolovaná kontrola troch prednastavení a vnímavého režimu na P1000 a Intelu použila revíziu 24 a rovnaký odkaz ako AMD. Štandardné CQ 26, ICQ 14 a QP 18 ušetrili 23,29%, 48,76% a 51,72%, s maximálnymi stratami 8,27, 9,27 a 8.97. V tomto náročnom klipe sa žiadny nestretol s HD vnímavým cieľom (3.5/7) ani s cieľom úspory. Vnímavé riadky ukazujú dostupného kandidáta na test a vynechaný cieľ. V Testovacie video 5 ICQ 14 zachránilo 30,69% so stratou 3,21 a P95 zo 4.30, čo splnilo cieľ. Udržujte samostatné nastavenia pre konverziu AVC a rekompresiu UHD.

Počiatočné stanovenie priorít v testoch kvality s CQ 19 a ICQ 7 zvýšila veľkosť o 94,52% a 54,39%. Revidované predvolené nastavenia sa vyhýbajú nastaveniam pre túto triedu. Na Radeon, uprednostniť kompresiu presunul z QP 22 (68,14% úspory, 11,00 straty) na QP 20 (61,01% úspory, 9,84 straty) po testovaní strednej hodnoty.

## 6. HDR zvukový overovací fix

Počas overovania Testovacie video 2 a Testovacie video 3, plávajúce-bod odčítanie spôsobilo niektoré rekompresie zlyhať. MKVToolNix môže presunúť určité DTS paketové časové pečiatky až o 3 ms. V priebehu dlhého filmu je možné presne 3 ms rozdiel reprezentovať ako 3,000000000156 ms, čo nesprávne spúšťa stav > 0, 003.

Kompletná kontrola NVIDIA pre Testovacie video 2 pokrývala päť zvukových a sedem skladieb podtitulkov. Identifikoval 486 falošných odmietnutí v DTS baleniach, s maximálnymi rozdielmi presne 3 000 μs, identickými počítadlami a zodpovedajúcimi hashes na každej trati. Testovacie video 3 na AMD ukázal osem falošných DTS odmietnutia s rovnakým presným rozdielom. Výsledky Intel pre Testovacie video 2 a Testovacie video 3 boli získané opakovaním úplného overenia.

Nová funkcia `hdr.timeline_matches` porovnáva celé mikrosekundové timestampy s presnosťou ffprobe. Zachováva si toleranciu 3 ms pre obnovu HDR a 2 ms, ak bola predtým uplatniteľná. Skopírujte overenie, HDR rekompresiu a vzorky použiť. Regresný test zahŕňa presný limit a hodnoty za ním. Haš, počet paketov a kontroly HDR metadát zostávajú aktívne. Obnovené súbory boli publikované až po overení všetkých skladieb, metaúdajov a načasovania.

Prvý úplný AMD beh sa opakoval, pretože dočasný výstup bol po zlyhaní vyčistený. Následné testy viedli dočasné súbory v izolácii na explicitné overenie, čo umožnilo obnovenie dokončených kódov. Druhý AMD beh a Intel/NVIDIA recovery potvrdili fix na kompletných súboroch.

## 7. Závery o kalibrácii a navrhovaná revízia

### Nastavenia pre zachovanie

- Zachovať súčasné hodnoty NVENC a QSV pre rekompresiu UHD SDR HEVC. Kompletné filmy vykazujú maximálne straty 2,81 a 2,85 bodov, s úsporou videa 73,21% a 78,02%. Obidve boli preskúmané vizuálne. Profily AMD SDR vykonávané konzistentne na klipoch. Celodĺžka štúdia AMD SDR by rozšírila pokrytie.
- Zachovať samostatné nastavenia pomocou enkoderu a dynamického rozsahu, zachovať geometriu, hĺbku bitov a dráhy a zachovať špecifické ovládanie Quick Sync a Radeon Dolby Vision VBR. Udržujte AMD QP pre SDR/HDR10 na testovaných systémoch Rembrandt.
- Zahrnúť presné stanovenie časovej pečiatky do revízie 26 po preskúmaní.

### Nastavenie pre ďalšie testovanie

| Zdroj / GPU | Celodĺžne pozorovanie | Navrhovaná skúška |
| --- | --- | --- |
| Testovacie video 2 · NVENC | 47,17% úspor, najhoršie znamená 7,76 / P95 9,00. Stredná hodnota presahuje štandardnú referenčnú hodnotu HDR 6/9. | Porovnajte CQ 21 a 20 s CQ 22 na 7424.876 s (70%) a ďalšie náročné scény. Udržujte nastavenie, ktoré znižuje straty pri zachovaní primeraných úspor. |
| Testovacie video 2 · QSV | 41,69 h., 6,11 / 8,53. je veľmi blízko k štandardnému referenčnému HDR. | Začnite s VBR 51% a test 53-55% obnoviť 0,11 bodový rozpätie v scéne na 70%. |
| Testovacie video 3 · NVENC | 30,29% úspor, 8.49 / 8.76. Najväčšie Dolby Vision zníženie a najvyššia priemerná strata troch kódovacích. | Test CQ 19 against 20 at 540.165 s (10%). V skoršom klinickom skúšaní s vnímaním sa vybrala CQ 19 a stretla sa so 7,5/11 s nižšími úsporami. |
| Testovacie video 3 · QSV | 20.01, 7.39 / 9.28. Spĺňa špecifický cieľ 4K použitý, so zníženým rozpätím. | Porovnajte VBR 88% s 80% a v prípade potreby 91%. Zachovať nastavenie spĺňa zvolený cieľ vernosti. |
| Testovacie video 3 · Radeon | 12,86% úspor, 7,42 / 7,73 metaúdaje a stopy sú zachované. Zvýšenie dátového toku z 88% na 96% sotva zlepšuje vzorku. | Mantener 88 % como referencia de equilibrio y revisar el perceptual por escena. Probar la zona intermedia y verificar si el aumento de bitrate mejora realmente el detalle. |

Tieto nastavenia sú kandidátmi na ďalšie preskúmanie. Otestujte ich na náročných scénach, aby sa vyrovnala kompresia a kvalita.

### Obmedzenia štúdie

- Merali sa tri špecifické GPU. Nový hardvér a revízie ovládačov vyžadujú vlastné testy.
- Tri automatické režimy a vnímavosť sa porovnávali v 36 štúdiách s UHD HEVC klipom a 12 štúdiách s HD AVC. Testy s celou dĺžkou sa vzťahujú na štandardný režim.
- Radeon dokončil zdroj Dolby Vision. Výsledky SDR a HDR10 sú pre klipy. Časy spracovania odrážajú rozdiely v I/O a obnovení metaúdajov.
- Meranie základnej vrstvy HDR a kontroly metaúdajov Dolby Vision poskytujú objektívne dôkazy. Subjektívne hodnotenie závisí na režime TV a displeja. Testovacie video 1 bola vizuálne preskúmaná.
- Úspory závisia od zdrojového dátového toku, obsahu, zrna, pohybu, dynamického rozsahu a zadržaných dráh. Celodĺžkové výsledky sa môžu líšiť od vzoriek.

## 8. Overenie výsledkov

Všetkých sedem výstupov prešlo cez počet paketov, ponechané hash a kontroly času. AMD kópia tiež prešla veľkosťou a overenie SHA-256. V oddieloch 3 až 5 sa uvádzajú merania pre filmy a klipy.

Videá a surové protokoly patria do testovacieho prostredia. Táto správa publikuje merania a nastavenia.

## 9. Druhá kalibrácia HDR10 a Dolby Vision · revízia 27

82 platných skúšok na rekompresiu UHD HEVC použilo dva ďalšie klipy z Testovacie video 2 (HDR10, 64.20 Mbps) a dva z Testovacie video 3 (Dolby Vision 8.1, 87.46 Mbps). Scény boli na 10% a 70% Testovacie video 2 a 10% a 85% Testovacie video 3, ktoré zodpovedali testom celej dĺžky. Každý klip obsahuje 377 až 387 snímok, približne 16 sekúnd. Porovnali sme dve okná s 24 rámmi na klip, v overenom okamihu a o päť sekúnd neskôr. Všetkých 82 výstupov prešlo snímkou, rozlíšením, hĺbkou a kontrolou HDR metaúdajov. Použili sme VMAF metódu a 4K model z 2. časti. Kombinované úspory využívajú celkové video bajty v oboch klipoch. Priemerná strata a P95 ukazujú najhoršie zo štyroch okien pre každé nastavenie.

Konečné snímky niektorých klipov mali nepravidelnú kadenciu na hranici GOP. Štyri počiatočné QSV beží s preobjednaním rámu zlyhalo, pretože hodnoty DTS neboli monotónne. Opakujú sa s `qsv_no_b_frames`. QSV výsledky tu použiť túto vzorkovaciu cestu. Predošlé testy na plnú dĺžku používali adaptívne preobjednávanie rámu. Všetky štyri vzorky použili rovnakú metódu QSV. Pred porovnaním týchto úspor s oddielom 3 sú potrebné nové testy s celým trvaním.

### Vybrané nastavenia a porovnanie s predchádzajúcim profilom

| Signál | GPU | Režim | Predchádzajúce → nové nastavenie | Úspory videa | Maximálna priemerná strata | Maximálne P95 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Kvalita | CQ 18 → CQ 18 | 20,73 → 20,73 % | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Štandard | CQ 22 → CQ 19 | 54,44 → 30,80 % | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Kompresia | CQ 24 → CQ 21 | 66,93 → 47,51 % | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Kvalita | VBR 68 % → VBR 68 % | 35,75 → 35,75 % | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Štandard | VBR 51 % → VBR 60 % | 51,67 → 43,18 % | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Kompresia | VBR 40 % → VBR 40 % | 62,12 → 62,12 % | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Kvalita | QP 14 → QP 8 | 67,31 → 17,63 % | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Štandard | QP 16 → QP 10 | 75,69 → 37,65 % | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Kompresia | QP 18 → QP 11 | 86,36 → 47,71 % | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Kvalita | CQ 18 → CQ 18 | 8,54 → 8,54 % | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Štandard | CQ 20 → CQ 19 | 29,97 → 21,39 % | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Kompresia | CQ 22 → CQ 20 | 48,61 → 29,97 % | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Kvalita | VBR 91 % → VBR 91 % | 9,60 → 9,60 % | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Štandard | VBR 80 % → VBR 85 % | 20,07 → 15,23 % | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Kompresia | VBR 74 % → VBR 80 % | 25,90 → 20,07 % | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Kvalita | VBR 96 % → VBR 96 % | 6,17 → 6,17 % | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Štandard | VBR 88 % → VBR 90 % | 13,86 → 11,90 % | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Kompresia | VBR 74 % → VBR 80 % | 27,72 → 21,46 % | 11,30 → 10,78 | 13,27 → 13,34 |

- Štandard HDR10. NVIDIA CQ 19, Intel VBR 60% a AMD QP 10 spĺňajú referenciu 6/9 vo všetkých štyroch oknách, pričom úspory predstavujú približne 31%, 43% a 38%. Intel v 58% tiež dosiahol 5,98 bodu. 60% nastavenie dáva malú vernosť rozpätie. AMD potrebuje väčšie zníženie QP, ako sa pôvodne navrhovalo. Kompresia používa QP 11, pretože QP 12 mierne prekračuje priemernú hodnotu straty 7,5.
- Dolby Vision. Nové hodnoty znižujú namerané straty pri zachovaní pozitívnych úspor na oboch svorkách. V druhom okne na 85% Testovacie video 3, dokonca aj režim najvyššej vernosti presahuje štandardné stredné straty referenčné 6 bodov. Dusičnany blízko originálu dávajú klesajúce výnosy. Per-file perceptual analýza zachováva svoje pôvodné ciele a východiskové body. NVIDIA CQ 20 sa uprednostňuje pred CQ 21 pre kompresiu v tomto okne. Intel VBR 80% zlepšuje P95 o 78%. AMD VBR 90% bilancuje kvalitu a úspory lepšie ako 92%.
- Zmeny sa vzťahujú na automatickú rekomprimáciu zdrojov vysokej hustoty a ich interpolačných bodov UHD HEVC HDR. Konverzia SDR, AVC a vnímavosť si zachovávajú samostatné profily.
- Revízia 27 je pripravená na preskúmanie. Tieto merania pokrývajú klipy. Výsledky celej dĺžky vyššie používajú skoršie profily.

### Druhá kalibrácia výsledkov

| Signál | GPU | Nastavenie | Kombinované úspory | Maximálna priemerná strata | Maximálne P95 |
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

## Vnímanie obsahu HD na 4K displejoch

Nezávislá perceptuálna analýza používa prehrávacie plátno 3840 × 2160 a model VMAF pre vybranú vzdialenosť pozorovania, keď je cieľ 4K. Oba signály sú namontované na tom istom plátne pomocou Lanczos, s tyčami, kde pomer strán vyžaduje. Pôvodné rozlíšenie zachováva zakódované rozmery. Full HD a automatické meranie profilu udržať ich predchádzajúcu kalibráciu.

Testy použili testovacie videá 4 a 5 vo formáte AVC SDR. Porovnali sme 18 GPU HEVC kódov s dvoma zarovnanými 24-rámovými oknami v jednom súbore, z ktorých každý za troch podmienok zobrazenia. Priemerná strata/P95 kritériá sú 3,5/7 pre Full HD, 6/9 pre 4K v normálnej vzdialenosti a 3/6 pre zobrazenie na blízku 4K.

| Video | GPU | Pevné nastavenie | Úspory vzoriek | Celkový priemer HD/P95 | 4K priemer normálnej vzdialenosti/P95 | 4K blízko priemer/P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Testovacie video 4 | NVIDIA P1000 | 24 | -1,61 % | 7,26/7,73 | 9,43/9,76 | 12,49/12,77 |
| Testovacie video 4 | NVIDIA P1000 | 25 | 12,42 % | 7,81/8,04 | 10,19/10,37 | 13,74/14,19 |
| Testovacie video 4 | NVIDIA P1000 | 26 | 23,29 % | 8,27/8,91 | 10,80/11,50 | 14,43/15,20 |
| Testovacie video 4 | Intel QSV | 11 | 8,55 % | 7,53/9,52 | 9,64/12,49 | 12,22/14,89 |
| Testovacie video 4 | Intel QSV | 13 | 36,95 % | 8,68/10,12 | 11,16/13,60 | 14,33/16,63 |
| Testovacie video 4 | Intel QSV | 14 | 48,76 % | 9,27/10,43 | 12,07/14,13 | 15,58/17,72 |
| Testovacie video 4 | AMD 680M | 16 | -7,55 % | 6,26/6,58 | 7,76/7,98 | 10,36/10,92 |
| Testovacie video 4 | AMD 680M | 17 | 4,64 % | 7,22/7,82 | 8,83/9,20 | 11,64/11,84 |
| Testovacie video 4 | AMD 680M | 18 | 51,72 % | 8,97/9,41 | 11,53/12,35 | 14,98/15,26 |
| Testovacie video 5 | NVIDIA P1000 | 23 | 7,83 % | 3,84/4,31 | 7,28/7,57 | 7,16/7,56 |
| Testovacie video 5 | NVIDIA P1000 | 24 | 21,74 % | 4,22/4,48 | 7,81/8,54 | 7,85/8,14 |
| Testovacie video 5 | NVIDIA P1000 | 26 | 44,82 % | 5,00/5,23 | 8,84/9,44 | 9,33/9,98 |
| Testovacie video 5 | Intel QSV | 12 | -5,52 % | 2,72/3,57 | 5,61/7,03 | 4,58/6,04 |
| Testovacie video 5 | Intel QSV | 14 | 30,69 % | 3,40/4,30 | 6,52/7,63 | 5,89/7,16 |
| Testovacie video 5 | Intel QSV | 16 | 56,56 % | 4,24/5,15 | 7,53/8,78 | 7,26/8,46 |
| Testovacie video 5 | AMD 680M | 16 | -25,06 % | 2,77/3,07 | 5,70/6,21 | 4,79/5,08 |
| Testovacie video 5 | AMD 680M | 17 | -6,59 % | 3,21/3,51 | 6,26/6,73 | 5,67/5,99 |
| Testovacie video 5 | AMD 680M | 18 | 46,18 % | 4,02/4,42 | 7,32/7,54 | 7,06/7,38 |

V testovacom videu 5, Intel ICQ 14 znížil veľkosť o 30,69%. Full HD priemerná strata 3,40 spĺňa cieľ 3,5. Simulácia displeja 4K v normálnej vzdialenosti zvyšuje priemernú stratu na 6,52 bodu nad cieľovú hodnotu 6. To ukazuje, prečo je zobrazovacie plátno dôležité pre zdroje HD.

### Potvrdenie vnímacieho vyhľadávania

Optimizér bežal na oboch klipoch s tromi GPU a tromi zobrazovacími podmienkami. Výsledky opisujú skutočné úspory vzoriek a nameraný cieľ.

| Video | GPU | Zobrazenie | Výsledok | Čas analýzy |
| --- | --- | --- | --- | ---: |
| Testovacie video 5 | NVIDIA P1000 | Full HD | Uchovávajte v pôvodnom stave | 18,5 s |
| Testovacie video 5 | NVIDIA P1000 | 4K pri normálnej vzdialenosti | Uchovávajte v pôvodnom stave | 26,9 s |
| Testovacie video 5 | NVIDIA P1000 | 4K zblízka | Uchovávajte v pôvodnom stave | 31,1 s |
| Testovacie video 5 | Intel QSV | Full HD |  30,69 % | 12,5 s |
| Testovacie video 5 | Intel QSV | 4K pri normálnej vzdialenosti | Uchovávajte v pôvodnom stave | 24,3 s |
| Testovacie video 5 | Intel QSV | 4K zblízka | Uchovávajte v pôvodnom stave | 32,5 s |
| Testovacie video 4 | NVIDIA P1000 | Full HD | Uchovávajte v pôvodnom stave | 18,7 s |
| Testovacie video 4 | NVIDIA P1000 | 4K pri normálnej vzdialenosti | Uchovávajte v pôvodnom stave | 29,0 s |
| Testovacie video 4 | NVIDIA P1000 | 4K zblízka | Uchovávajte v pôvodnom stave | 34,7 s |
| Testovacie video 4 | Intel QSV | Full HD | Uchovávajte v pôvodnom stave | 30,9 s |
| Testovacie video 4 | Intel QSV | 4K pri normálnej vzdialenosti | Uchovávajte v pôvodnom stave | 40,1 s |
| Testovacie video 4 | Intel QSV | 4K zblízka | Uchovávajte v pôvodnom stave | 48,9 s |
| Testovacie video 5 | AMD 680M | Full HD | Uchovávajte v pôvodnom stave | 11,4 s |
| Testovacie video 5 | AMD 680M | 4K pri normálnej vzdialenosti | Uchovávajte v pôvodnom stave | 23,3 s |
| Testovacie video 5 | AMD 680M | 4K zblízka | Uchovávajte v pôvodnom stave | 35,7 s |
| Testovacie video 4 | AMD 680M | Full HD | Uchovávajte v pôvodnom stave | 15,5 s |
| Testovacie video 4 | AMD 680M | 4K pri normálnej vzdialenosti | Uchovávajte v pôvodnom stave | 28,6 s |
| Testovacie video 4 | AMD 680M | 4K zblízka | Uchovávajte v pôvodnom stave | 35,4 s |

V testovacom videu 5, Intel ICQ 14 splnil cieľ Full HD s 30,69% úsporami. Pri normálnej vzdialenosti 4K, ICQ 13 zachránil 13,67%, ale stratil 6,21 bodov v najnáročnejšie okno (cieľ 6). ICQ 12 stratil 5,72 bodov, ale klip rástol 5,52%. Optimizér preskočil konverziu.

Tiež sme otestovali cestu full-episode na Intel QSV, pomocou piatich okien cez 47:50 runtime testovacieho videa 5. Analýza skončila v 17,3 sekundy v rámci 90-sekundového rozpočtu. Žiadne nastavenie splnilo tak ciele kvality, ako aj úspory. ICQ 3 achieved a loss of 3.97/6.55 with estimated growth of 262.2% in the windows. Originál bol zachovaný a celá epizóda bola ponechaná nekódovaná.

Nové vnímacie plátno prešlo 223 Python testami a UI apartmánom. NVIDIA a Intelové cesty boli overené revíziou 24 profilov.

## Porovnanie vnímavých cieľov pre 4K pri normálnej vzdialenosti pozorovania

Deväť filmov a GPU párov sa porovnávalo v izolovaných prostrediach. Test zahŕňal 30 optimizátor beží cez päť klipov, tri GPU a dva ciele, s dvoma opakovaniami pre nepravidelnú kadenciu. Každé hľadanie malo 90 sekúnd. SDR porovnalo súčasný cieľ 6/9 na 4,5/7. HDR10 a Dolby Vision sa porovnávali so 7,5/11 až 6/9. Hodnoty sú maximálna priemerná strata a P95 v bodoch VMAF.

Použili sme originálny klip Testovacie video 1 a druhé kalibračné klipy z Testovacie video 2 na 10% a 70% a Testovacie video 3 na 10% a 85%. SHA-256 overilo všetkých päť súborov v systémoch. Každý klip bol optimalizovaný nezávisle. Následné hodnotenie použilo dve zarovnané okná 24 rámov na klip. Testy HDR merali vybranú scénu a ďalšie okno o päť sekúnd neskôr. Skontrolovali sa rozlíšenie, hĺbka, rozsah, časová os a metaúdaje.

| Video | GPU | Aktuálne · úspory a stredná strata/P95 | Navrhované · úspory a priemerná strata/P95 |
| --- | --- | --- | --- |
| Testovacie video 1 | NVIDIA P1000 | 94,67 % · 5,95/6,33 | 91,04 % · 4,34/4,41 |
| Testovacie video 1 | Intel QSV | 93,30 % · 5,47/6,69 | 88,69 % · 4,22/5,27 |
| Testovacie video 1 | AMD 680M | 94,01 % · 5,67/6,01 | 90,57 % · 4,39/4,64 |
| Testovacie video 2 | NVIDIA P1000 | 59,61 % · 7,20/9,77 | 37,16 % · 5,34/7,54 |
| Testovacie video 2 | Intel QSV | 61,33 % · 7,96/11,90 (zamietnuté) | Uchovávajte v pôvodnom stave |
| Testovacie video 2 | AMD 680M | 64,03 % · 8,83/11,91 (zamietnuté) | 48,37 % · 6,64/9,39 (zamietnuté) |
| Testovacie video 3 | NVIDIA P1000 | Uchovávajte v pôvodnom stave | Uchovávajte v pôvodnom stave |
| Testovacie video 3 | Intel QSV | Uchovávajte v pôvodnom stave | Uchovávajte v pôvodnom stave |
| Testovacie video 3 | AMD 680M | Uchovávajte v pôvodnom stave | Uchovávajte v pôvodnom stave |

Všetky tri GPU splnili oba ciele pre Testovacie video 1. Návrh priniesol 91,04% úspor v prípade NVIDIA, 90,57% v prípade AMD a 88,69% v prípade Intel. V prípade Testovacie video 2 splnila kritériá v oboch scénach iba NVIDIA. Maximálna priemerná strata klesla zo 7,20 na 5,34 a P95 z 9,77 na 7,54, pričom úspory klesli o 22,45 percentuálneho bodu. Scény používali rôzne nastavenia. Pri skúške s celým trvaním sa použilo jedno nastavenie v celom rozsahu.

Nezávislé kontroly odhalili chýbajúce ciele, ktoré automatické vyhľadávanie prehliadlo. HDR10 klip pri 10% na AMD dosiahol 6,64-9,39 oproti cieľu 6/9. Intel zopakoval 70% scénu s preobjednaním B-rámu vypnuté v ICQ, pretože hodnoty DTS boli non-monotonické na konci klipu. Skúšobná nádoba nanášala túto ochranu. Niektoré vyhľadávania Intel a NVIDIA dosiahli 90-sekundový limit. Prepadnuté prípady naznačujú, že v rámci tohto rozpočtu sa nenašli žiadne platné výstupy.

### Výsledky s navrhovaným cieľom v plnej dĺžke

**Testovacie video 1 · NVIDIA P1000**. Zakódované a overené. Celkové úspory 68,81%, CQ 24, maximálna priemerná strata 3,11 a maximálna P95 3,37 na 6 scénach. Obe hranice boli splnené.

**Testovacie video 2 · NVIDIA P1000**. Zakódované a overené. Celkové úspory 35,93%, CQ 20, maximálna priemerná strata 6,36 a maximálna P95 7,31 na 6 scénach. Scéna 70% prekročila hranicu priemernej straty 6 bodov. Optimizátor nameral šesť rôznych polôh a vybraný CQ 20 s maximálnou stratou 5,52 bodu. Nezávislé hodnotenie na 70% zistilo 6.36 bodov. Skoršie kalibrácia s CQ 19 dosiahla 5,79/6.68 na oboch náročných scénach. Je kandidátom na ďalší proces v plnej dĺžke.

V prípade Testovacie video 3 prekročila rezervácia priestoru frontu AMD dostupnú kapacitu. Optimizér bežal priamo na origináli iba na čítanie na šiestich pozíciách. Všetci traja kandidáti zlyhali v oboch limitoch na tretej pozícii, ktorú optimista otestoval ako prvý. Najnižšia priemerná strata bola 7,05 a P95 11,83. Analýza trvala 27,6 sekundy a originál bol zachovaný.

### Overenie zvuku a titulkov

Pre Testovacie video 1, kontroly pokryté osem zvukových stôp a tri stopy titulkov pomocou hašé, paket počíta a porovnanie načasovania. Maximálny rozdiel bol 0 μs. Nezávislá diagnostika zopakovala kontrolu s použitím celých mikrosekúnd.

Výstup HDR10 Testovacie video 2 zlyhal pri kontrole časovania s pohyblivým bodom. Nezávislé overenie našlo 546 falošných odmietnutí v troch skladbách DTS. Packet hašé a počty boli overené cez päť audio a sedem skladieb titulkov. The maximum difference relative to video was exactly 3,000 µs, within the 3 ms limit. Výsledok sa získal v izolovanom fronte a metaúdaje HDR10 boli overené. V oddiele 6 sa opisuje celé mikrosekundové fixovanie.

V porovnaní so skoršími štandardnými testami NVIDIA Testovacie video 1 ušetril o 3,62 percentuálneho bodu viac so zvýšením maximálnej priemernej straty o 0,30. Testovacie video 2 ušetrila o 11,24 percentuálneho bodu menej a znížila maximálnu priemernú stratu o 1,40. Tieto testy vylúčili kódovanie celej dĺžky s predchádzajúcim vnímavým cieľom.

Ciele normálnej vzdialenosti 4K zostávajú 6/9 pre SDR a 7,5/11 pre HDR.
