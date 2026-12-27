# Validering av GPU-profiler i HWEncoderX

Testmiljön omfattade tre GPU:er på två system. Huvudsystemet använde NVIDIA Quadro P1000 med NVENC och Intel Alder Lake-P GT1 (UHD Graphics) med Quick Sync. Det andra systemet använde AMD Rembrandt Radeon 680M med VAAPI.

## 1. Sammanfattning

Vi komprimerade om tre 10-bitars 4K-videor i HEVC totalt sju gånger i läget Automatiskt · Standard. Vi jämförde 36 kombinationer av GPU och läge på klipp från tre UHD-källor och 12 på ett HD AVC-klipp. Resultaten bevarade upplösning, ramhastighet, dynamiskt intervall, ljud och undertexter. Alla sju godkända integritetskontroller, inklusive HDR10 och Dolby Vision 8.1 bevarande i förekommande fall. Sex positioner per film gav 42 mätningar.

- Testvideo 1 visade stora besparingar med låga förluster. NVIDIA sparade 65,19% av filstorleken och Intel sparade 69,47%. Båda versionerna såg identiska ut i den visuella översynen.
- För Testvideo 2 sparade NVIDIA 47,17% och Intel sparade 41,69%. Intel hade en lägre maximal medelförlust över de sex scenerna (6,11 jämfört med 7,76).
- Testvideo 3 var den mest krävande källan. NVIDIA sparade 30,29%, Intel 20,01% och AMD 12,86%. Intel och AMD hade liknande maximala medelförluster på 7,39 och 7,42 poäng. NVIDIA nådde 8,49.
- Standard UHD SDR-profiler gav konsekventa resultat. HDR10 och Dolby Vision kräver en balans mellan besparingar och detaljer, särskilt på NVIDIA i krävande scener.
- Validering identifierade och korrigerade ett precisionsfel i ljudsynkroniseringskontrollen. De kopierade källdata förblev intakta.

Resultaten beskriver dessa GPU, drivrutiner, källor och konfigurationer. Avsnitt 9 beskriver revision 27-inställningarna. Fullängdsmätningar motsvarar de profiler som anges för varje test.

## 2. Omfattning och metod

### Hårdvara och miljö

| GPU | Encoder | Driver | Test environment |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC med input och utgång på NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC med input och utgång på NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC med lokal input och utgång |

Testerna använde Jellyfin FFmpeg 7.1.4 med MKVToolNix, dovi_tool och hdr10plus_tool för att bygga om och verifiera HDR. AMD passerade 8-bitars och 10-bitars HEVC-tester med hjälp av hårdvara QP och VBR. Limited QVBR förblir overifierad. Intel passerade adaptiv 10-bitars HEVC VBR-test. Kernelmodulen identifierar föraren för Intel och AMD.

NVIDIA och Intel använde profil 24 för sex fullängdskoder. AMD använde diagnostisk profil 26. AMD-kalibreringen gäller för Rembrandt / Radeon 680M. Tester använde separata köer och mappar med källfilerna monterade lättläst.

### Källor och inställningar

| Källa | Format | Storlek (GiB) | Resolution | Dynamiskt sortiment | Container varaktighet | Ursprunglig video bitrate | Audio och subtitle tracks | Begärt klipp |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Testvideo 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Testvideo 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Testvideo 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Testvideo 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Testvideo 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

Helängdskällorna är högbitrerade kandidater för UHD HEVC-rekomprimering. Alla tester behöll MKV, originalupplösning, 10-bitars djup och varje spår. Bildfilter, skalning, komprimeringsgränser och perceptuellt läge var inaktiverade. Varje kodare använde samma video-bara klipp. Keyframe-justering gav 372, 384 och 408 ramar, varaktigt 15.515, 16.058 och 17.141 sekunder.

### Kvalitetsbedömning

1. Varje klipp kopieras med den ursprungliga videon. Varje GPU behandlar samma block i det valda läget. Vi verifierar dimensioner, ramräkning och dynamiskt intervall. HDR-metadata återställs och kontrolleras.
2. Vi avkodar originalet och produktionen sekventiellt och jämför identiska ramar. Vi mäter originalet mot sig själv och mot utgången. Detta ger relativ förlust med hjälp av projektets SDR- och HDR VMAF-modeller för 4K vid normalt visningsavstånd (`3d0h`).
3. För varje film extraherar vi 24 anpassade ramar på sex positioner, 10%, 25%, 40%, 55%, 70% och 85% av sin varaktighet. Varje jämförelse använder samma dekoder för båda versionerna, QSV på huvudsystemet och VAAPI på AMD. Avkodning kan skilja sig något över system. HDR-analys mäter det kompatibla basskiktet och kontrollerar dynamiska metadata separat.
4. För varje ram beräknar vi max(0, VMAF_referens - VMAF_result). Vi registrerar medelvärdet och 95:e percentilen (P95) av dessa förluster. Jämförelser använder det värsta medelvärdet och det värsta P95 på sex positioner. Lägre förlust indikerar större trohet under modellen. Mätningen täcker de provtagna scenerna.
5. För HDR verifierar vi SHA-256 hashes, räknas och tidpunkt för paket för varje kopierad spår. För SDR använder vi FFmpeg streamhash för varje spår. Språk, flaggor, bitdjup, upplösning och dynamisk intervallsignalering bevaras.

HWEncoderX använder interna kvalitetsmål. Standard UHD SDR-referensen är 4,5 medelförlust och 7 P95. För UHD HDR/DV är värdena 6 och 9. Perceptuella mål är 6/9 för SDR och 7.5/11 för HDR. De automatiska förinställningarna använder kalibrerade inställningar och dessa kriterier styr deras granskning. Perceptuellt läge mäter källan och väljer inställningar baserat på dess scener. H.264 till HEVC använder separata referenser.

## 3. Resultat för hela filmer

### Storlek och bitrate

| Video | GPU | Standardinställning | Original (GiB) | Utgång (GiB) | Totala besparingar | Videobesparingar | Ursprunglig → utgångsvideo (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Testvideo 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19 % | 73,21 % | 92,13 → 24,68 |
| Testvideo 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47 % | 78,02 % | 92,13 → 20,25 |
| Testvideo 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17 % | 55,75 % | 64,20 → 28,41 |
| Testvideo 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69 % | 49,26 % | 64,20 → 32,57 |
| Testvideo 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29 % | 32,18 % | 87,46 → 59,31 |
| Testvideo 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01 % | 21,27 % | 87,46 → 68,86 |
| Testvideo 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86 % | 13,67 % | 87,46 → 75,50 |

One GiB equals 2³⁰ bytes and Mbps means 10⁶ bits per second. Totala besparingar inkluderar ljud, undertexter och container overhead.

### Kvalitet, integritet och prestanda

| Video | GPU | Medel över 6 scener | Värsta mening | Sämsta P95 | Scener | Spår (audio / undertexter) | HDR verifierad | Totaltid (min) | Kodningshastighet |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Testvideo 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · intakt | SDR | 64,8 | 2,52× |
| Testvideo 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · intakt | SDR | 93,3 | 1,63× |
| Testvideo 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · intakt | Ja · HDR10 | 142,2 | 2,25× |
| Testvideo 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · intakt | Ja · HDR10 | 260,8 | 1,14× |
| Testvideo 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · intakt | Dolby Vision | 200,8 | 2,08× |
| Testvideo 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · intakt | Dolby Vision | 181,5 | 1,22× |
| Testvideo 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · intakt | Dolby Vision | 67,2 | 2,29× |

Kötider inkluderar initial analys, kodning, HDR-restaurering och verifiering. Speed kommer från den slutliga kodningsstatusen. NVIDIA och Intel-tider inkluderar NAS I/O och samtidigt GPU-arbete. AMD använde lokal disk. Den första överföringen av Testvideo 3 till AMD tog 89 minuter över en 100 Mbps-länk. Överföringar och ytterligare återställningskontroller var tidsbestämda separat. Tabellen mäter arbetsflödet som helhet. Periodiska loggar använder olika klockor på varje system. Den totala kötiden och rapporterade kodningshastigheten är de mest tillförlitliga åtgärderna.

### Förlust av scenen för varje film

Varje cell visar genomsnittlig förlust / P95 för samma videopositioner.

#### Testvideo 1

| Position | Tid (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 761,010 | 2,32 / 2,61 | 2,33 / 2,77 |
| 25 % | 1902,484 | 1,99 / 2,59 | 1,94 / 3,08 |
| 40 % | 3043,958 | 2,74 / 2,98 | 2,85 / 3,54 |
| 55 % | 4185,431 | 2,50 / 2,73 | 2,81 / 3,62 |
| 70 % | 5326,905 | 2,38 / 2,49 | 2,33 / 2,96 |
| 85 % | 6468,379 | 2,81 / 2,92 | 2,85 / 3,64 |

#### Testvideo 2

| Position | Tid (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 1060,726 | 5,33 / 7,64 | 4,23 / 8,53 |
| 25 % | 2651,774 | 1,76 / 3,68 | 1,05 / 3,28 |
| 40 % | 4242,780 | 4,77 / 5,28 | 2,96 / 3,99 |
| 55 % | 5833,828 | 5,01 / 6,86 | 3,63 / 4,64 |
| 70 % | 7424,876 | 7,76 / 9,00 | 6,11 / 6,75 |
| 85 % | 9015,924 | 5,23 / 5,60 | 3,97 / 4,79 |

#### Testvideo 3

| Position | Tid (s) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10 % | 540,165 | 8,49 / 8,76 | 7,39 / 9,28 | 7,42 / 7,73 |
| 25 % | 1350,391 | 6,69 / 6,82 | 5,39 / 6,91 | 6,15 / 6,95 |
| 40 % | 2160,575 | 6,61 / 7,09 | 5,41 / 6,89 | 5,59 / 5,76 |
| 55 % | 2970,801 | 6,25 / 6,77 | 5,21 / 6,36 | 5,97 / 6,45 |
| 70 % | 3781,027 | 5,57 / 7,37 | 4,30 / 6,31 | 4,72 / 6,04 |
| 85 % | 4591,212 | 5,42 / 8,12 | 3,81 / 8,29 | 4,55 / 7,67 |

## 4. Jämför lägen på UHD HEVC klipp

CQ (NVIDIA), ICQ (Intel) och QP (AMD) är kodare-specifika skalor. VBR är målvariabeln bitrate i Mbps beräknad från full källkod video bitrate. Sparar här gäller för videoklipp. De senaste anpassade mätningarna för varje inställning inkluderar tester före den slutliga profilrevideringen. NVIDIA Dolby Vision resultat för CQ 18/20/22 grupperas av testade värde, motsvarande kvalitet, standard och komprimering i revidering 24.

### Testvideo 1 · 4K SDR

| GPU | Mode | Testad inställning | Videobesparingar | Maximal medelförlust | P95 | Perceptuellt mål |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Kvalitetskvalitet | CQ 20 | 60,22 % | 1,99 | 2,16 | — |
| NVIDIA NVENC | Standard standard | CQ 23 | 73,98 % | 2,48 | 2,67 | — |
| NVIDIA NVENC | Kompression | CQ 26 | 84,11 % | 3,18 | 3,44 | — |
| NVIDIA NVENC | Perceptuell | CQ 32 | 94,67 % | 5,95 | 6,33 | Met |
| Intel QSV | Kvalitetskvalitet | VBR 30,40 Mbps | 67,74 % | 1,84 | 2,45 | — |
| Intel QSV | Standard standard | VBR 20,27 Mbps | 78,48 % | 2,32 | 2,74 | — |
| Intel QSV | Kompression | VBR 16,58 Mbps | 82,21 % | 2,58 | 3,04 | — |
| Intel QSV | Perceptuell | ICQ 18 | 93,30 % | 5,47 | 6,69 | Met |
| AMD VAAPI | Kvalitetskvalitet | QP 15 | 71,52 % | 2,51 | 2,57 | — |
| AMD VAAPI | Standard standard | QP 18 | 85,72 % | 3,38 | 3,50 | — |
| AMD VAAPI | Kompression | QP 22 | 90,57 % | 4,39 | 4,64 | — |
| AMD VAAPI | Perceptuell | QP 25 | 94,01 % | 5,67 | 6,01 | Met |

### Testvideo 2 · 4K HDR10

| GPU | Mode | Testad inställning | Videobesparingar | Maximal medelförlust | P95 | Perceptuellt mål |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Kvalitetskvalitet | CQ 18 | 19,90 % | 0,61 | 2,46 | — |
| NVIDIA NVENC | Standard standard | CQ 22 | 51,10 % | 2,03 | 5,04 | — |
| NVIDIA NVENC | Kompression | CQ 24 | 62,93 % | 3,51 | 7,86 | — |
| NVIDIA NVENC | Perceptuell | CQ 25 | 67,23 % | 4,36 | 9,48 | Met |
| Intel QSV | Kvalitetskvalitet | VBR 43,65 Mbps | 38,82 % | 1,02 | 3,49 | — |
| Intel QSV | Standard standard | VBR 32,74 Mbps | 54,18 % | 1,75 | 5,65 | — |
| Intel QSV | Kompression | VBR 25,68 Mbps | 64,04 % | 3,16 | 8,89 | — |
| Intel QSV | Perceptuell | ICQ 11 | 71,86 % | 4,92 | 9,85 | Met |
| AMD VAAPI | Kvalitetskvalitet | QP 14 | 51,67 % | 2,29 | 5,87 | — |
| AMD VAAPI | Standard standard | QP 16 | 60,33 % | 3,67 | 6,67 | — |
| AMD VAAPI | Kompression | QP 18 | 72,19 % | 5,74 | 9,68 | — |
| AMD VAAPI | Perceptuell | QP 19 | 74,81 % | 6,49 | 9,99 | Met |

### Testvideo 3 · 4K DV 8.1

| GPU | Mode | Testad inställning | Videobesparingar | Maximal medelförlust | P95 | Perceptuellt mål |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Kvalitetskvalitet | CQ 18 | 1,75 % | 6,66 | 7,19 | — |
| NVIDIA NVENC | Standard standard | CQ 20 | 29,19 % | 8,34 | 8,84 | — |
| NVIDIA NVENC | Kompression | CQ 22 | 44,57 % | 9,27 | 9,90 | — |
| NVIDIA NVENC | Perceptuell | CQ 19 | 14,44 % | 7,34 | 8,05 | Met |
| Intel QSV | Kvalitetskvalitet | VBR 79,59 Mbps | 9,68 % | 6,02 | 8,55 | — |
| Intel QSV | Standard standard | VBR 69,97 Mbps | 19,91 % | 6,76 | 9,65 | — |
| Intel QSV | Kompression | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | — |
| Intel QSV | Perceptuell | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | Met |
| AMD VAAPI | Kvalitetskvalitet | VBR 83,96 Mbps | 6,96 % | 7,35 | 8,24 | — |
| AMD VAAPI | Standard standard | VBR 76,96 Mbps | 12,04 % | 7,46 | 8,21 | — |
| AMD VAAPI | Kompression | VBR 64,72 Mbps | 24,41 % | 8,60 | 9,44 | — |
| AMD VAAPI | Perceptuell | VBR 79,22 Mbps | 10,04 % | 7,40 | 7,95 | Met |

### Tolka kalibreringen

- Testvideo 1 visar stort utrymme för besparingar. De tre lägena följer den förväntade ordern för sparande och förlust. För NVENC och QSV är fullängdsstandard videobesparingar nära klippresultaten. Alla tre kodare nådde det perceptuella målet på provet med besparingar över 93%. Provbesparingar kan skilja sig från fullängdsresultat.
- För Testvideo 2 uppfyller alla tre standardprofiler det perceptuella målet på klippet. Den mest krävande scenen i fullängdsanalysen förändrar resultatet på NVIDIA. De 36 försöken stöder separata profiler av GPU och signal för SDR och HDR.
- I Testvideo 3 sparade NVENC CQ 18 endast 1,75% av videon i provet. CQ 20 sparade 29,19% med högre förlust. QSV med ICQ 3 producerade en fil 90,28% större i det första testet, medan ICQ 6 ökade den med 25,27%. Tidigare QSV perceptuellt läge valde ICQ 8 med besparingar på 0,21% och maximal förlust på 7,18. Revideringen 24 VBR-sökningen uppnådde 26,06% med 7,07 poäng och P95 av 9,69. Detta stöder adaptiv Quick Sync VBR för hög densitet UHD.
- På Radeon arbetade QP bättre än att använda Intel bitrates för SDR och HDR10. I Dolby Vision ökade QP 14 storlek med 17,75%. Kalibrerad VBR undvek att ökningen av provet. Perceptuellt läge sparade 10,04% med maximal förlust av 7,40. De nya AMD-inställningarna behåller QP för SDR och HDR10 och använder VBR för tät Dolby Vision när de är tillgängliga.

### Inställningar för de högbitra källor som testats

| GPU/signal | Kvalitetskvalitet | Standard standard | Kompression |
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

VBR-procenten uttrycker målvideobitratet som en bråkdel av källbitratet. Koden tillämpar inställningarna på hög densitetskällor och justerar dem enligt bitar per pixel per ram.

## 5. HD AVC till HEVC konvertering

| GPU | Mode | Värde | Videobesparingar | Maximal medelförlust | P95 | Perceptuellt mål |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Kvalitetskvalitet | CQ 25 | 12,42 % | 7,81 | 8,04 | — |
| NVIDIA P1000 | Standard standard | CQ 26 | 23,29 % | 8,27 | 8,91 | — |
| NVIDIA P1000 | Kompression | CQ 29 | 54,91 % | 10,40 | 10,71 | — |
| NVIDIA P1000 | Perceptuell | CQ 25 | 12,42 % | 7,81 | 8,04 | Missade |
| Intel QSV | Kvalitetskvalitet | ICQ 13 | 36,95 % | 8,68 | 10,12 | — |
| Intel QSV | Standard standard | ICQ 14 | 48,76 % | 9,27 | 10,43 | — |
| Intel QSV | Kompression | ICQ 16 | 63,95 % | 10,76 | 12,13 | — |
| Intel QSV | Perceptuell | ICQ 11 | 8,55 % | 7,53 | 9,52 | Missade |
| AMD 680M | Kvalitetskvalitet | QP 17 | 4,64 % | 7,22 | 7,82 | — |
| AMD 680M | Standard standard | QP 18 | 51,72 % | 8,97 | 9,41 | — |
| AMD 680M | Kompression | QP 20 | 61,01 % | 9,84 | 10,34 | — |
| AMD 680M | Perceptuell | QP 17 | 4,64 % | 7,22 | 7,82 | Missade |

Referensen är Testvideo 4, med ett 15-sekunders klipp som begärs kl. 00:22:31. Det faktiska blocket har 432 bilder, varar 18.018 sekunder och innehåller 12.133.049 video byte. Den fullständiga källkod video bitrate är 7,82 Mbps. Denna tidigare komprimerade HD-källa erbjuder olika besparingar från UHD-rekomprimering.

Den slutliga isolerade kontrollen av de tre förinställningarna och perceptuella läget på P1000 och Intel använde revision 24 och samma referens som AMD. Standard CQ 26, ICQ 14 och QP 18 sparade 23,29%, 48,76% och 51,72%, med maximala förluster på 8,27, 9,27 och 8,97. I detta utmanande klipp mötte ingen både HD perceptuellt mål (3,5/7) och sparmålet. De perceptuella raderna visar den tillgängliga testkandidaten och det missade målet. I Testvideo 5, ICQ 14 sparade 30,69% med en förlust av 3,21 och P95 av 4,30, uppfyller målet. Håll separata inställningar för AVC-omvandling och UHD-rekomprimering.

De ursprungliga Prioritize kvalitetstesterna med CQ 19 och ICQ 7 ökade storleken med 94,52% och 54,39%. De reviderade standarderna undviker dessa inställningar för denna klass. På Radeon flyttade Prioritize komprimering från QP 22 (68,14% besparingar, 11,00 förlust) till QP 20 (61,01% besparingar, 9,84 förlust) efter testning av mellanliggande värden.

## 6. HDR-ljudverifiering fixar

Under kontroll av Testvideo 2 och Testvideo 3 orsakade flytande punkt subtraktion några kompressioner att misslyckas. MKVToolNix kan flytta vissa DTS paket tidsstämplar med upp till 3 ms. Över en lång film kan en exakt 3 ms skillnad representeras som 3.000000000156 ms, felaktigt utlösande > 0,003 tillstånd.

Den kompletta NVIDIA-kontrollen för Testvideo 2 täckte fem ljud- och sju underavdelningsspår. Det identifierade 486 falska avslag i DTS-paket, med maximala skillnader på exakt 3 000 μs, identiska räkningar och matchande hascher på varje spår. Testvideo 3 på AMD visade åtta falska DTS-avslag med samma exakta skillnad. Intel-resultaten för Testvideo 2 och Testvideo 3 återhämtades genom att upprepa full kontroll.

Den nya `hdr.timeline_matches` funktionen jämför integer mikrosekund tidsstämplar på ffprobe precision. Den behåller 3 ms tolerans för HDR-restaurering och 2 ms där den tidigare är tillämplig. Kopiera verifiering, HDR-rekomprimering och prover använder den. Ett regressionstest täcker den exakta gränsen och värdena bortom den. Hash, paketräkning och HDR metadatakontroller är fortfarande aktiva. Återställda filer publicerades först efter att ha verifierat alla spår, metadata och timing.

Den första fulla AMD-körningen upprepades eftersom den tillfälliga utgången hade rensats upp efter misslyckandet. Efterföljande tester hålls tillfälliga filer isolerade för explicit verifiering, vilket möjliggör återhämtning av färdiga koder. Den andra AMD-körningen och Intel/NVIDIA-återställningen validerade fixen på fullständiga filer.

## 7. Kalibreringsslutsatser och föreslagna revisioner

### Inställningar för att behålla

- Behåll de nuvarande NVENC- och QSV-värdena för högbitrate UHD SDR HEVC-rekomprimering. De fullständiga filmerna visar maximala förluster på 2,81 och 2,85 poäng, med videobesparingar på 73,21% och 78,02%. Båda granskades visuellt. AMD SDR-profiler utfördes konsekvent på klipp. En fullängd AMD SDR-studie skulle expandera.
- Behåll separata inställningar genom kodare och dynamiskt intervall, bevara geometri, bit djup och spår, och behålla specifika Quick Sync och Radeon Dolby Vision VBR kontroller. Håll AMD QP för SDR / HDR10 på de testade Rembrandt system.
- Inkludera tidsstämpel precision fix i revidering 26 efter granskning.

### Inställningar för ytterligare testning

| Källa / GPU | Fullängdsobservation | Föreslagna test |
| --- | --- | --- |
| Testvideo 2 · NVENC | 47,17% besparingar, sämst betyder 7,76 / P95 9,00. Medelvärdet överstiger Standard HDR-referensen på 6/9. | Jämför CQ 21 och 20 till CQ 22 på 7424.876 s (70%) och en annan utmanande scen. Håll inställningen som minskar förlusten samtidigt som du bibehåller tillräckliga besparingar. |
| Testvideo 2 · QSV | 41.69 h., 6.11/8.53. är mycket nära standardreferens HDR. | Börja med VBR 51% och testa 53-55% för att återställa 0,11 poängmarginalen i scenen på 70%. |
| Testvideo 3 · NVENC | 30,29% besparingar, 8,49 / 8,76. Den största Dolby Vision-minskningen och den högsta genomsnittliga förlusten av de tre kodarna. | Test CQ 19 mot 20 på 540.165 s (10%). Den tidigare perceptuella rättegången valde CQ 19 och träffade 7.5/11 med lägre besparingar. |
| Testvideo 3 · QSV | 20.01, 7.39 / 9.28. Det uppfyller de specifika objektiva 4K som används, med minskad marginal. | Jämför VBR 88% till 80% och, om det behövs, 91%. Behåll inställningsmötet det valda trohetsmålet. |
| Testvideo 3 · Radeon | 12,86% besparingar, 7,42 / 7,73. Metadata och spår bevaras. höja bitratet från 88% till 96% förbättrar knappt provet. | Mantener 88 % como referencia de equilibrio y revisar el perceptual por escena. Probar la zona intermedia y verificar si el aumento de bitrate mejora realmente el detalle. |

Dessa inställningar är kandidater för nästa granskning. Testa dem på krävande scener för att balansera komprimering och kvalitet.

### Studiebegränsningar

- Tre specifika GPU mättes. Ny hårdvara och revideringar kräver egna tester.
- De tre automatiska lägena och perceptuella läget jämfördes i 36 UHD HEVC-klippstudier och 12 HD AVC-försök. De fullständiga längdtesterna täcker standardläge.
- Radeon slutförde Dolby Vision källan. SDR och HDR10 resultat är för klipp. Bearbetningstider reflekterar skillnader i I / O och metadata restaurering.
- HDR baslager mätningar och Dolby Vision metadata kontroller ger objektiva bevis. Subjektiv utvärdering beror på TV och displayläge. Testvideo 1 granskades visuellt.
- Spar beror på källbitrat, innehåll, spannmål, rörelse, dynamiskt intervall och behållna spår. Fullängdsresultat kan skilja sig från prover.

## 8. Resultatverifiering

Alla sju utgångar passerade paketräkning, behållna spår hash och timing kontroller. AMD-kopian passerade också storlek och SHA-256 verifiering. Avsnitt 3 till 5 ger mätningar för filmer och klipp.

Videor och råa loggar hör till testmiljön. Denna rapport publicerar mätningar och inställningar.

## 9. Andra HDR10 och Dolby Vision kalibrering · revidering 27

Vid 82 godkända UHD HEVC-omkodningar användes två ytterligare klipp från Testvideo 2 (HDR10, 64,20 Mbps) och två från Testvideo 3 (Dolby Vision 8.1, 87,46 Mbps). Scenerna var 10% och 70% av Testvideo 2 och 10% och 85% av Testvideo 3, som matchade fullängdstesterna. Varje klipp innehåller 377 till 387 ramar, cirka 16 sekunder. Vi jämförde två fönster med 24 bilder per klipp, vid verifierade ögonblick och fem sekunder senare. Alla 82 utgångar passerade ram, upplösning, djup och HDR metadata kontroller. Vi använde VMAF-metoden och 4K-modellen från avsnitt 2. Kombinerade besparingar använder totala video byte över båda klippen. Medelförlust och P95 visar det värsta av fyra fönster för varje inställning.

De sista ramarna för vissa klipp hade oregelbunden kadens vid GOP-gränsen. Fyra första QSV körs med ram omordnande misslyckades eftersom DTS-värden var icke-monotonic. De upprepades med `qsv_no_b_frames`. QSV resultat här använder den provvägen. De tidigare fullängdstesterna använde adaptiv ramreordering. Alla fyra prover använde samma QSV-metod. Nya fullängdstest behövs innan dessa besparingar jämförs med avsnitt 3.

### Valda inställningar och jämförelse med föregående profil

| Signal | GPU | Mode | Föregående → ny inställning | Videobesparingar | Maximal medelförlust | Maximal P95 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Kvalitetskvalitet | CQ 18 → CQ 18 | 20,73 → 20,73 % | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Standard standard | CQ 22 → CQ 19 | 54,44 → 30,80 % | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Kompression | CQ 24 → CQ 21 | 66,93 → 47,51 % | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Kvalitetskvalitet | VBR 68 % → VBR 68 % | 35,75 → 35,75 % | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Standard standard | VBR 51 % → VBR 60 % | 51,67 → 43,18 % | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Kompression | VBR 40 % → VBR 40 % | 62,12 → 62,12 % | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Kvalitetskvalitet | QP 14 → QP 8 | 67,31 → 17,63 % | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Standard standard | QP 16 → QP 10 | 75,69 → 37,65 % | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Kompression | QP 18 → QP 11 | 86,36 → 47,71 % | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Kvalitetskvalitet | CQ 18 → CQ 18 | 8,54 → 8,54 % | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Standard standard | CQ 20 → CQ 19 | 29,97 → 21,39 % | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Kompression | CQ 22 → CQ 20 | 48,61 → 29,97 % | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Kvalitetskvalitet | VBR 91 % → VBR 91 % | 9,60 → 9,60 % | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Standard standard | VBR 80 % → VBR 85 % | 20,07 → 15,23 % | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Kompression | VBR 74 % → VBR 80 % | 25,90 → 20,07 % | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Kvalitetskvalitet | VBR 96 % → VBR 96 % | 6,17 → 6,17 % | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Standard standard | VBR 88 % → VBR 90 % | 13,86 → 11,90 % | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Kompression | VBR 74 % → VBR 80 % | 27,72 → 21,46 % | 11,30 → 10,78 | 13,27 → 13,34 |

- HDR10 Standard. NVIDIA CQ 19, Intel VBR 60% och AMD QP 10 uppfyller 6/9 referensen över alla fyra fönster, med besparingar på cirka 31%, 43% och 38%. Intel på 58% nådde också 5,98 poäng. Inställningen på 60% ger en liten trohetsmarginal. AMD behöver en större minskning av QP än vad som ursprungligen föreslås. Komprimering använder QP 11 eftersom QP 12 något överstiger den genomsnittliga förlustreferensen på 7,5.
- Dolby Vision. De nya värdena minskar mätt förlust samtidigt som positiva besparingar på båda klippen hålls. I det andra fönstret på 85% av Testvideo 3 överstiger även de högsta trohetslägena standarden genomsnittlig förlustreferens på 6 poäng. Bitrater nära originalet ger minskande avkastning. Per-fil perceptuell analys behåller sina ursprungliga mål och startpunkter. NVIDIA CQ 20 är att föredra att CQ 21 för komprimering i detta fönster. Intel VBR 80% förbättrar P95 över 78%. AMD VBR 90% balanserar kvalitet och besparingar bättre än 92%.
- Ändringarna gäller automatisk UHD HEVC HDR-rekomprimering av högdensitetskällor och deras interpoleringspunkter. SDR, AVC-omvandling och perceptuella inställningar behåller separata profiler.
- Revision 27 är redo för granskning. Dessa mätningar täcker klipp. De fullständiga längdresultaten ovan använder tidigare profiler.

### Andra kalibreringsresultat

| Signal | GPU | Inställning | Kombinerade besparingar | Maximal medelförlust | Maximal P95 |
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

## Perceptuell bedömning av HD-innehåll på 4K-skärmar

Oberoende perceptuell analys använder en 3840 × 2160 uppspelningsduk och VMAF-modellen för det valda avståndet när målet är 4K. Båda signalerna är monterade på samma duk med Lanczos, med barer där aspektkvoten kräver dem. Ursprunglig resolution bevarar de kodade dimensionerna. Full HD och automatiska profilmätningar håller sin tidigare kalibrering.

Testerna använde testvideo 4 och 5 i AVC SDR. Vi jämförde 18 GPU HEVC-koder med två anpassade 24-ramfönster per fil, var och en under tre visningsförhållanden. Medelförlust/P95-kriterierna är 3,5/7 för Full HD, 6/9 för 4K på normalt avstånd och 3/6 för nära 4K-visning.

| Video | GPU | Fast inställning | Provbesparingar | Full HD-medel/P95 | 4K normalt avståndsmedel/P95 | 4K close mean/P95 |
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

I testvideo 5, Intel ICQ 14 minskad storlek med 30,69%. Full HD-minskning på 3,40 uppfyller 3,5-målet. Att simulera en 4K-skärm på normal avstånd ökar den genomsnittliga förlusten till 6,52 poäng, över målet av 6. Detta visar varför visningsduken är viktigt för HD-källor.

### Validering av den perceptuella sökningen

Optimizern sprang på båda klippen med tre GPU och tre visningsförhållanden. Resultaten beskriver faktiska provbesparingar och det uppmätta målet.

| Video | GPU | Display | Resultat | Analysera tid |
| --- | --- | --- | --- | ---: |
| Testvideo 5 | NVIDIA P1000 | Full HD | Håll original | 18,5 s |
| Testvideo 5 | NVIDIA P1000 | 4K vid normalt avstånd | Håll original | 26,9 s |
| Testvideo 5 | NVIDIA P1000 | 4K nära | Håll original | 31,1 s |
| Testvideo 5 | Intel QSV | Full HD |  30,69 % | 12,5 s |
| Testvideo 5 | Intel QSV | 4K vid normalt avstånd | Håll original | 24,3 s |
| Testvideo 5 | Intel QSV | 4K nära | Håll original | 32,5 s |
| Testvideo 4 | NVIDIA P1000 | Full HD | Håll original | 18,7 s |
| Testvideo 4 | NVIDIA P1000 | 4K vid normalt avstånd | Håll original | 29,0 s |
| Testvideo 4 | NVIDIA P1000 | 4K nära | Håll original | 34,7 s |
| Testvideo 4 | Intel QSV | Full HD | Håll original | 30,9 s |
| Testvideo 4 | Intel QSV | 4K vid normalt avstånd | Håll original | 40,1 s |
| Testvideo 4 | Intel QSV | 4K nära | Håll original | 48,9 s |
| Testvideo 5 | AMD 680M | Full HD | Håll original | 11,4 s |
| Testvideo 5 | AMD 680M | 4K vid normalt avstånd | Håll original | 23,3 s |
| Testvideo 5 | AMD 680M | 4K nära | Håll original | 35,7 s |
| Testvideo 4 | AMD 680M | Full HD | Håll original | 15,5 s |
| Testvideo 4 | AMD 680M | 4K vid normalt avstånd | Håll original | 28,6 s |
| Testvideo 4 | AMD 680M | 4K nära | Håll original | 35,4 s |

I testvideo 5, Intel ICQ 14 Full HD-målet med 30,69% besparingar. At normal 4K distance, ICQ 13 saved 13.67% but lost 6.21 points in the most demanding window (target 6). ICQ 12 förlorade 5,72 poäng men klippet växte 5,52%. Optimizer hoppade över konvertering.

Vi testade också hela episodvägen på Intel QSV, med hjälp av fem fönster över 47:50 runtime för testvideo 5. Analys slutade i 17.3 sekunder inom 90-sekunders budget. Ingen inställning uppfyllde både kvalitets- och sparmål. ICQ 3 uppnådde en förlust av 3.97/6.55 med uppskattad tillväxt av 262.2% i fönstren. Originalet behölls och hela episoden lämnades okodad.

Den nya perceptuella duken passerade 223 Python-tester och UI-sviten. NVIDIA och Intel-rutter verifierades med revidering 24-profiler.

## Jämföra perceptuella mål för 4K vid normalt visningsavstånd

Nio filmer och GPU-par jämfördes i isolerade miljöer. Testet inkluderade 30 optimizer körs över fem klipp, tre GPU och två mål, med två retries för oregelbunden kadens. Varje sökning hade en 90 sekunders gräns. SDR jämförde det nuvarande 6/9-målet med 4,5/7. HDR10 och Dolby Vision jämförde 7,5/11 till 6/9. Värden är maximal medelförlust och P95 i VMAF-poäng.

Vi använde det ursprungliga Testvideo 1-klippet och de andra kalibreringsklippen från Testvideo 2 på 10% och 70% och Testvideo 3 på 10% och 85%. SHA-256 verifierade alla fem filer över systemen. Varje klipp optimerades självständigt. Efterföljande bedömning använde två anpassade fönster med 24 bilder per klipp. HDR-test mätte den valda scenen och ett annat fönster fem sekunder senare. Resolution, djup, räckvidd, tidslinje och metadata kontrollerades.

| Video | GPU | Nuvarande · besparingar och medelförlust/P95 | Föreslagna besparingar och medelförlust/P95 |
| --- | --- | --- | --- |
| Testvideo 1 | NVIDIA P1000 | 94,67 % · 5,95/6,33 | 91,04 % · 4,34/4,41 |
| Testvideo 1 | Intel QSV | 93,30 % · 5,47/6,69 | 88,69 % · 4,22/5,27 |
| Testvideo 1 | AMD 680M | 94,01 % · 5,67/6,01 | 90,57 % · 4,39/4,64 |
| Testvideo 2 | NVIDIA P1000 | 59,61 % · 7,20/9,77 | 37,16 % · 5,34/7,54 |
| Testvideo 2 | Intel QSV | 61,33 % · 7,96/11,90 (avvisat) | Håll original |
| Testvideo 2 | AMD 680M | 64,03 % · 8,83/11,91 (avvisat) | 48,37 % · 6,64/9,39 (avvisat) |
| Testvideo 3 | NVIDIA P1000 | Håll original | Håll original |
| Testvideo 3 | Intel QSV | Håll original | Håll original |
| Testvideo 3 | AMD 680M | Håll original | Håll original |

Samtliga tre GPU:er uppfyllde båda målen för Testvideo 1. Förslaget gav 91,04% besparingar på NVIDIA, 90,57% på AMD och 88,69% på Intel. För Testvideo 2 uppfyllde endast NVIDIA kriterierna i båda scenerna. Maximal genomsnittlig förlust föll från 7,20 till 5,34 och P95 från 9,77 till 7,54, med besparingar på 22,45 procentenheter. Scenerna använde olika inställningar. Helängdstestet använde en inställning hela tiden.

Oberoende kontroller fann missade mål som den automatiska sökningen hade förbisett. HDR10-klippet på 10% på AMD nådde 6,64/9,39 mot ett mål på 6/9. Intel upprepade 70%-scenen med B-ram omordnad funktionshindrad i ICQ eftersom DTS-värden var icke-monotonic i slutet av klippet. Testbehållaren tillämpade detta skydd. Vissa Intel- och NVIDIA-sökningar nådde 90 sekunders gräns. Skippade fall indikerar att ingen giltig utgång hittades inom den budgeten.

### Fullängdsresultat med det föreslagna målet

**Testvideo 1 · NVIDIA P1000 Kodad och verifierad**. Totala besparingar 68,81%, CQ 24, maximal genomsnittlig förlust 3,11 och maximal P95 3,37 över 6 scener. Båda gränserna uppfylldes.

Testvideo 2 NVIDIA P1000. Kodad och verifierad. Totala besparingar 35,93%, CQ 20, maximal medelförlust 6,36 och maximal P95 7,31 över 6 scener. Scenen vid 70% översteg den genomsnittliga förlustgränsen på 6 poäng. Optimeraren mätte sex olika positioner och valde CQ 20 med maximal förlust på 5,52 poäng. Oberoende bedömning vid 70% hittade 6,36 poäng. Tidigare kalibrering med CQ 19 uppnådde 5,79/6,68 på båda krävande scener. Det är en kandidat för en annan fullängdsstudie.

För Testvideo 3 översteg AMD-köens rymdreserv tillgänglig kapacitet. Optimizern sprang direkt på det lätta originalet på sex positioner. Alla tre kandidaterna misslyckades med båda gränserna vid den tredje positionen, som optimeraren testade först. Den lägsta genomsnittliga förlusten var 7,05 och P95 var 11,83. Analysen tog 27,6 sekunder och originalet behölls.

### Audio och subtitle verification

För Testvideo 1, kontrollerar täckta åtta ljudspår och tre undertextspår med hjälp av hash, paketräkningar och timing jämförelser. Den maximala skillnaden var 0 μs. En oberoende diagnostik upprepade kontrollen med hjälp av heltalsmikrosekunder.

HDR10-utgången av Testvideo 2 misslyckades med flytande punkt timing kontroller. Oberoende verifiering hittade 546 falska avslag på tre DTS-spår. Packet hashes och räknas verifierades över fem ljud- och sju undertextspår. Den maximala skillnaden i video var exakt 3 000 μs, inom 3 ms-gränsen. Resultatet återhämtades i en isolerad kö och HDR10 metadata validerades. Avsnitt 6 beskriver den heltäckande mikrosekundsfixen.

Jämfört med tidigare NVIDIA Standard-test sparade Testvideo 1 3,62 procentenheter mer med en ökning med 0,30 i maximal medelförlust. Testvideo 2 sparade 11,24 procentenheter mindre och minskade högsta medelförlust med 1,40. Dessa tester exkluderade fullängdskoder med det tidigare perceptuella målet.

De normala 4K-målen förblir 6/9 för SDR och 7.5/11 för HDR.
