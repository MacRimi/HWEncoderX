# Verifica dei profili GPU di HWEncoderX

Il banco di prova comprendeva tre GPU su due sistemi. Il sistema principale usava una NVIDIA Quadro P1000 con NVENC e una Intel Alder Lake-P GT1 (UHD Graphics) con Quick Sync. Il secondo usava una AMD Rembrandt Radeon 680M con VAAPI.

## 1. Sintesi

Abbiamo eseguito sette ricompressioni complete su tre video 4K HEVC a 10 bit in modalità Automatico · Standard. Abbiamo confrontato 36 combinazioni di GPU e modalità su clip da tre sorgenti UHD e 12 su una clip AVC HD. I risultati hanno conservato risoluzione, frame rate, gamma dinamica, audio e sottotitoli. Tutti e sette i controlli di integrità passati, tra cui la conservazione HDR10 e Dolby Vision 8.1, ove applicabile. Sei posizioni per film hanno dato 42 misure.

- Video di prova 1 ha mostrato notevoli risparmi con basse perdite. NVIDIA ha salvato il 65,19% della dimensione del file e Intel ha salvato il 69,47%. Entrambe le versioni sembravano identiche nella recensione visiva.
- Per Video di prova 2, NVIDIA ha salvato il 47.17% e Intel ha salvato il 41.69%. Intel ha avuto una perdita media massima inferiore attraverso le sei scene (6.11 contro 7.76).
- Video di prova 3 era la fonte più esigente. NVIDIA ha salvato il 30,29%, Intel 20.01% e AMD 12,86%. Intel e AMD avevano perdite medi pari a 7,39 e 7,42 punti. NVIDIA ha raggiunto le 8.49.
- I profili standard UHD SDR hanno dato risultati costanti. HDR10 e Dolby Vision richiedono un equilibrio tra risparmio e dettaglio, in particolare su NVIDIA in scene esigenti.
- La convalida ha identificato e corretto un errore di precisione nel controllo della sincronizzazione audio. I dati di origine copiati sono rimasti intatti.

I risultati descrivono le GPU, i driver, le fonti e le configurazioni. Sezione 9 dettaglia le impostazioni di revisione 27. Le misurazioni a lunghezza intera corrispondono ai profili elencati per ogni test.

## 2. Ambito e metodologia

### Hardware e ambiente

| GPU | Encoder | Driver | Ambiente di prova |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC con ingresso e uscita su NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC con ingresso e uscita su NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC con ingresso locale e uscita |

I test hanno usato Jellyfin FFmpeg 7.1.4 con MKVToolNix, dovi_tool e hdr10plus_tool per ricostruire e verificare HDR. AMD ha superato i test HEVC a 8 bit e a 10 bit utilizzando hardware QP e VBR. Limitato QVBR rimane unverified. Intel ha superato i test adattativi a 10 bit HEVC VBR. Il modulo del kernel identifica il driver per Intel e AMD.

NVIDIA e Intel hanno usato il profilo 24 per sei codifica full-length. AMD ha usato il profilo diagnostico 26. La calibrazione AMD si applica a Rembrandt / Radeon 680M. Test utilizzati code e cartelle separate con i file di origine montati in sola lettura.

### Fonti e impostazioni

| Fonte | Formato | Dimensioni (GiB) | Risoluzione | Gamma dinamica | Durata del contenitore | Bitrate video originale | Tracce audio e sottotitoli | Clip richiesta |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Video di prova 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Video di prova 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Video di prova 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Video di prova 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Video di prova 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

Tutte le prove hanno mantenuto MKV, risoluzione originale, profondità a 10 bit e ogni traccia. Filtri immagine, scaling, limiti di compressione e modalità percettiva sono stati disabilitati. Ogni encoder ha usato lo stesso clip solo video. L'allineamento Keyframe ha dato 372, 384 e 408 frame, della durata di 15.515, 16.058 e 17.141 secondi.

### Valutazione della qualità

1. Ogni clip viene copiato con il video originale. Ogni GPU elabora lo stesso blocco nella modalità selezionata. Noi verifichiamo dimensioni, conteggio telaio e gamma dinamica. I metadati HDR vengono ripristinati e controllati.
2. Decodiamo l'originale e l'output in modo sequenziale e confrontiamo i frame identici. Misuramo l'originale contro se stesso e contro l'output. Questo produce una perdita relativa utilizzando i modelli SDR e HDR VMAF del progetto per 4K a distanza di visione normale (`3d0h`).
3. Per ogni film estraiamo 24 cornici allineate in sei posizioni, 10%, 25%, 40%, 55%, 70% e 85% della sua durata. Ogni confronto utilizza lo stesso decoder per entrambe le versioni, QSV sul sistema principale e VAAPI su AMD. La decodifica può differire leggermente tra i sistemi. L'analisi HDR misura lo strato di base compatibile e controlla i metadati dinamici separatamente.
4. Per ogni frame calcoliamo `max(0, VMAF_reference - VMAF_result)`. Noi registriamo la media e il 95esimo per centoile (P95) di queste perdite. I confronti usano il peggior mezzo e il peggior P95 in sei posizioni. La perdita inferiore indica una maggiore fedeltà sotto il modello. La misurazione copre le scene campionate.
5. Per HDR, verifichiamo le ciglia SHA-256, i conteggi e i tempi dei pacchetti per ogni traccia copiata. Per SDR utilizziamo FFmpeg streamhash per ogni traccia. Sono conservate lingue, bandiere, profondità del bit, risoluzione e segnalazione dinamica dell'intervallo.

HWEncoderX utilizza obiettivi di qualità interna. Il riferimento standard UHD SDR è 4.5 perdita media e 7 P95. Per UHD HDR/DV i valori sono 6 e 9. Gli obiettivi percettivi a distanza normale sono 6/9 per SDR e 7.5/11 per HDR. I preset automatici utilizzano impostazioni calibrate e questi criteri guidano la loro recensione. La modalità percettiva misura la sorgente e seleziona le impostazioni in base alle sue scene. H.264 a HEVC utilizza riferimenti separati.

## 3. Risultati sui film completi

### Dimensioni e bitrate

| Video | GPU | Regolazione standard | Originale (GiB) | Produzione (GiB) | Risparmio totale | Risparmio di video | Originale → video di uscita (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Video di prova 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19 % | 73,21 % | 92,13 → 24,68 |
| Video di prova 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47 % | 78,02 % | 92,13 → 20,25 |
| Video di prova 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17 % | 55,75 % | 64,20 → 28,41 |
| Video di prova 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69 % | 49,26 % | 64,20 → 32,57 |
| Video di prova 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29 % | 32,18 % | 87,46 → 59,31 |
| Video di prova 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01 % | 21,27 % | 87,46 → 68,86 |
| Video di prova 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86 % | 13,67 % | 87,46 → 75,50 |

One GiB equals 2³⁰ bytes and Mbps means 10⁶ bits per second. I risparmi totali includono audio, sottotitoli e overhead contenitore.

### Qualità, integrità e prestazioni

| Video | GPU | Mean attraverso 6 scene | Il peggior mezzo | Peggiore P95 | Scene | Tracce (audio / sottotitoli) | HDR verificato | Tempo totale (min) | Velocità di codifica |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Video di prova 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · intatto | SDR | 64,8 | 2,52× |
| Video di prova 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · intatto | SDR | 93,3 | 1,63× |
| Video di prova 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · intatto | Sì · HDR10 | 142,2 | 2,25× |
| Video di prova 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · intatto | Sì · HDR10 | 260,8 | 1,14× |
| Video di prova 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · intatto | Si · Dolby Vision | 200,8 | 2,08× |
| Video di prova 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · intatto | Si · Dolby Vision | 181,5 | 1,22× |
| Video di prova 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · intatto | Si · Dolby Vision | 67,2 | 2,29× |

I tempi di queue includono analisi iniziali, codifica, ripristino HDR e verifica. La velocità viene dallo stato di codifica finale. Gli orari NVIDIA e Intel includono NAS I/O e GPU concomitanti. AMD ha usato il disco locale. Il trasferimento iniziale di Video di prova 3 a AMD ha richiesto 89 minuti su un link di 100 Mbps. Trasferimenti e ulteriori controlli di recupero sono stati temprati separatamente. La tabella misura il flusso di lavoro nel suo insieme. I registri periodici usano orologi diversi su ogni sistema. Il tempo totale della coda e la velocità di codifica riportata sono le misure più affidabili.

### Perdita per scena per ogni film

Ogni cella mostra perdita media / P95 per le stesse posizioni video.

#### Video di prova 1

| Posizione | Tempo (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 761,010 | 2,32 / 2,61 | 2,33 / 2,77 |
| 25 % | 1902,484 | 1,99 / 2,59 | 1,94 / 3,08 |
| 40 % | 3043,958 | 2,74 / 2,98 | 2,85 / 3,54 |
| 55 % | 4185,431 | 2,50 / 2,73 | 2,81 / 3,62 |
| 70 % | 5326,905 | 2,38 / 2,49 | 2,33 / 2,96 |
| 85 % | 6468,379 | 2,81 / 2,92 | 2,85 / 3,64 |

#### Video di prova 2

| Posizione | Tempo (s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 1060,726 | 5,33 / 7,64 | 4,23 / 8,53 |
| 25 % | 2651,774 | 1,76 / 3,68 | 1,05 / 3,28 |
| 40 % | 4242,780 | 4,77 / 5,28 | 2,96 / 3,99 |
| 55 % | 5833,828 | 5,01 / 6,86 | 3,63 / 4,64 |
| 70 % | 7424,876 | 7,76 / 9,00 | 6,11 / 6,75 |
| 85 % | 9015,924 | 5,23 / 5,60 | 3,97 / 4,79 |

#### Video di prova 3

| Posizione | Tempo (s) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10 % | 540,165 | 8,49 / 8,76 | 7,39 / 9,28 | 7,42 / 7,73 |
| 25 % | 1350,391 | 6,69 / 6,82 | 5,39 / 6,91 | 6,15 / 6,95 |
| 40 % | 2160,575 | 6,61 / 7,09 | 5,41 / 6,89 | 5,59 / 5,76 |
| 55 % | 2970,801 | 6,25 / 6,77 | 5,21 / 6,36 | 5,97 / 6,45 |
| 70 % | 3781,027 | 5,57 / 7,37 | 4,30 / 6,31 | 4,72 / 6,04 |
| 85 % | 4591,212 | 5,42 / 8,12 | 3,81 / 8,29 | 4,55 / 7,67 |

## 4. Modalità di confronto su clip UHD HEVC

CQ (NVIDIA), ICQ (Intel) e QP (AMD) sono scale specifiche di encoder. VBR è il bitrate variabile di destinazione in Mbps calcolato dal bitrate video full source. I risparmi qui si applicano ai video clip. Le ultime misure allineate per ogni impostazione includono test prima della revisione finale del profilo. I risultati NVIDIA Dolby Vision per CQ 18/20/22 sono raggruppati per valore testato, corrispondente alla qualità, alla norma e alla compressione nella revisione 24.

### Video di prova 1 · 4K SDR

| GPU | Modalità | Impostazione testata | Risparmio di video | Massima perdita media | P95 | Obiettivo percettivo |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualità | CQ 20 | 60,22 % | 1,99 | 2,16 | — |
| NVIDIA NVENC | Standard | CQ 23 | 73,98 % | 2,48 | 2,67 | — |
| NVIDIA NVENC | Compressione | CQ 26 | 84,11 % | 3,18 | 3,44 | — |
| NVIDIA NVENC | Percettivo | CQ 32 | 94,67 % | 5,95 | 6,33 | Mett |
| Intel QSV | Qualità | VBR 30,40 Mbps | 67,74 % | 1,84 | 2,45 | — |
| Intel QSV | Standard | VBR 20,27 Mbps | 78,48 % | 2,32 | 2,74 | — |
| Intel QSV | Compressione | VBR 16,58 Mbps | 82,21 % | 2,58 | 3,04 | — |
| Intel QSV | Percettivo | ICQ 18 | 93,30 % | 5,47 | 6,69 | Mett |
| AMD VAAPI | Qualità | QP 15 | 71,52 % | 2,51 | 2,57 | — |
| AMD VAAPI | Standard | QP 18 | 85,72 % | 3,38 | 3,50 | — |
| AMD VAAPI | Compressione | QP 22 | 90,57 % | 4,39 | 4,64 | — |
| AMD VAAPI | Percettivo | QP 25 | 94,01 % | 5,67 | 6,01 | Mett |

### Video di prova 2 · 4K HDR10

| GPU | Modalità | Impostazione testata | Risparmio di video | Massima perdita media | P95 | Obiettivo percettivo |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualità | CQ 18 | 19,90 % | 0,61 | 2,46 | — |
| NVIDIA NVENC | Standard | CQ 22 | 51,10 % | 2,03 | 5,04 | — |
| NVIDIA NVENC | Compressione | CQ 24 | 62,93 % | 3,51 | 7,86 | — |
| NVIDIA NVENC | Percettivo | CQ 25 | 67,23 % | 4,36 | 9,48 | Mett |
| Intel QSV | Qualità | VBR 43,65 Mbps | 38,82 % | 1,02 | 3,49 | — |
| Intel QSV | Standard | VBR 32,74 Mbps | 54,18 % | 1,75 | 5,65 | — |
| Intel QSV | Compressione | VBR 25,68 Mbps | 64,04 % | 3,16 | 8,89 | — |
| Intel QSV | Percettivo | ICQ 11 | 71,86 % | 4,92 | 9,85 | Mett |
| AMD VAAPI | Qualità | QP 14 | 51,67 % | 2,29 | 5,87 | — |
| AMD VAAPI | Standard | QP 16 | 60,33 % | 3,67 | 6,67 | — |
| AMD VAAPI | Compressione | QP 18 | 72,19 % | 5,74 | 9,68 | — |
| AMD VAAPI | Percettivo | QP 19 | 74,81 % | 6,49 | 9,99 | Mett |

### Video di prova 3 · 4K DV 8.1

| GPU | Modalità | Impostazione testata | Risparmio di video | Massima perdita media | P95 | Obiettivo percettivo |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualità | CQ 18 | 1,75 % | 6,66 | 7,19 | — |
| NVIDIA NVENC | Standard | CQ 20 | 29,19 % | 8,34 | 8,84 | — |
| NVIDIA NVENC | Compressione | CQ 22 | 44,57 % | 9,27 | 9,90 | — |
| NVIDIA NVENC | Percettivo | CQ 19 | 14,44 % | 7,34 | 8,05 | Mett |
| Intel QSV | Qualità | VBR 79,59 Mbps | 9,68 % | 6,02 | 8,55 | — |
| Intel QSV | Standard | VBR 69,97 Mbps | 19,91 % | 6,76 | 9,65 | — |
| Intel QSV | Compressione | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | — |
| Intel QSV | Percettivo | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | Mett |
| AMD VAAPI | Qualità | VBR 83,96 Mbps | 6,96 % | 7,35 | 8,24 | — |
| AMD VAAPI | Standard | VBR 76,96 Mbps | 12,04 % | 7,46 | 8,21 | — |
| AMD VAAPI | Compressione | VBR 64,72 Mbps | 24,41 % | 8,60 | 9,44 | — |
| AMD VAAPI | Percettivo | VBR 79,22 Mbps | 10,04 % | 7,40 | 7,95 | Mett |

### Interpretare la calibrazione

- Video di prova 1 mostra una notevole portata per i risparmi. Le tre modalità seguono l'ordine previsto per il risparmio e la perdita. Per NVENC e QSV, i risparmi video standard a lunghezza intera sono vicini ai risultati della clip. Tutti e tre gli encoder hanno raggiunto l'obiettivo percettivo sul campione con un risparmio superiore al 93%. I risparmi del campione possono differire dai risultati di lunghezza totale.
- Per Video di prova 2, tutti e tre i profili standard soddisfano l'obiettivo percettivo della clip. La scena più impegnativa nell'analisi a tutta lunghezza cambia il risultato su NVIDIA. I 36 test supportano profili separati da GPU e segnale per SDR e HDR.
- In Video di prova 3, NVENC CQ 18 ha salvato solo l'1,75% del video nel campione. CQ 20 ha salvato il 29,19% con una maggiore perdita. QSV con ICQ 3 ha prodotto un file di 90,28% più grande nel primo test, mentre ICQ 6 l'ha aumentato del 25,27%. Prima modalità percettiva QSV selezionato ICQ 8 con risparmio di 0.21% e perdita massima di 7.18. La revisione 24 VBR ha raggiunto il 26,06% con 7.07 punti e P95 del 9.69. Questo supporta l'adaptive Quick Sync VBR per UHD ad alta densità.
- Su Radeon, QP ha funzionato meglio che usare bitrate Intel per SDR e HDR10. In Dolby Vision, il 14PQ ha aumentato le dimensioni del 17,75%. VBR calibrato ha evitato che l'aumento del campione. Modalità percettiva salvata 10.04% con perdita massima di 7.40. Le nuove impostazioni AMD mantengono QP per SDR e HDR10 e utilizzano VBR per la fitta visione Dolby quando disponibile.

### Impostazioni per le sorgenti ad alto bitrate testate

| GPU / segnale | Qualità | Standard | Compressione |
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

Le percentuali di VBR esprimono il bitrate video target come frazione del bitrate sorgente. Il codice applica le impostazioni alle sorgenti ad alta densità e le regola in base a bit per pixel per frame.

## 5. Conversione HD AVC a HEVC

| GPU | Modalità | Valore | Risparmio di video | Massima perdita media | P95 | Obiettivo percettivo |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Qualità | CQ 25 | 12,42 % | 7,81 | 8,04 | — |
| NVIDIA P1000 | Standard | CQ 26 | 23,29 % | 8,27 | 8,91 | — |
| NVIDIA P1000 | Compressione | CQ 29 | 54,91 % | 10,40 | 10,71 | — |
| NVIDIA P1000 | Percettivo | CQ 25 | 12,42 % | 7,81 | 8,04 | Mancato |
| Intel QSV | Qualità | ICQ 13 | 36,95 % | 8,68 | 10,12 | — |
| Intel QSV | Standard | ICQ 14 | 48,76 % | 9,27 | 10,43 | — |
| Intel QSV | Compressione | ICQ 16 | 63,95 % | 10,76 | 12,13 | — |
| Intel QSV | Percettivo | ICQ 11 | 8,55 % | 7,53 | 9,52 | Mancato |
| AMD 680M | Qualità | QP 17 | 4,64 % | 7,22 | 7,82 | — |
| AMD 680M | Standard | QP 18 | 51,72 % | 8,97 | 9,41 | — |
| AMD 680M | Compressione | QP 20 | 61,01 % | 9,84 | 10,34 | — |
| AMD 680M | Percettivo | QP 17 | 4,64 % | 7,22 | 7,82 | Mancato |

Il riferimento è Video di prova 4, con una clip di 15 secondi richiesta alle 00:22:31. Il blocco effettivo ha 432 cornici, dura 18.018 secondi e contiene 12.133,049 byte video. Il bitrate video completo è di 7.82 Mbps. Questa sorgente HD precedentemente compressa offre diversi risparmi dalla ricompressione UHD.

Il controllo isolato finale dei tre preset e modalità percettiva su P1000 e Intel ha usato la revisione 24 e lo stesso riferimento di AMD. Standard CQ 26, ICQ 14 e QP 18 hanno salvato 23.29%, 48.76% e 51.72%, con perdite massime di 8.27, 9.27 e 8.97. In questa clip impegnativa, nessuno ha incontrato sia l'obiettivo percettivo HD (3.5/7) che l'obiettivo di risparmio. Le righe percettive mostrano il candidato di prova disponibile e l'obiettivo mancato. In Video di prova 5, ICQ 14 ha salvato il 30,69% con una perdita di 3,21 e P95 di 4,30, incontrando l'obiettivo. Tenere le impostazioni separate per la conversione AVC e la ricompressione UHD.

I primi test di qualità Prioritize con CQ 19 e ICQ 7 aumentano le dimensioni del 94,52% e del 54,39%. I default revisionati evitano tali impostazioni per questa classe. Su Radeon, la compressione Prioritize si sposta dal 22 QP (68,14% di risparmio, 11.00 di perdita) al 20 QP (61.01% di risparmio, 9.84 perdita) dopo la prova dei valori intermedi.

## 6. Correzione di verifica audio HDR

Durante la verifica di Video di prova 2 e Video di prova 3, la sottotrazione a punto variabile ha causato alcune ricompressioni a fallire. MKVToolNix può spostare alcuni timestamp di pacchetti DTS fino a 3 ms. Attraverso un lungo film una differenza esatta di 3 ms può essere rappresentata come 3.000000000156 ms, attivando in modo errato la condizione `> 0.003`.

Il controllo NVIDIA completo per Video di prova 2 ha coperto cinque tracce audio e sette sottotitoli. Ha identificato 486 falsi rifiuti nei pacchetti DTS, con le differenze massime di esattamente 3.000 μs, conteggi identici e hashes corrispondenti su ogni traccia. Video di prova 3 on AMD ha mostrato otto falsi rifiuti DTS con la stessa differenza esatta. I risultati Intel per Video di prova 2 e Video di prova 3 sono stati recuperati ripetendo la verifica completa.

La nuova funzione `hdr.timeline_matches` confronta i timestamp integer microsecondi con precisione ffprobe. Mantiene la tolleranza di 3 ms per il restauro di HDR e 2 ms dove precedentemente applicabile. Copia la verifica, la ricompressione HDR e i campioni lo utilizzano. Un test di regressione copre il limite esatto e i valori al di là di esso. I controlli dei metadati Hash, dei pacchetti e dei metadati HDR rimangono attivi. I file recuperati sono stati pubblicati solo dopo aver verificato tutte le tracce, i metadati e i tempi.

La prima esecuzione AMD completa è stata ripetuta perché l'uscita temporanea è stata ripulita dopo il fallimento. I test successivi hanno mantenuto i file temporanei in isolamento per una verifica esplicita, consentendo il recupero di encodi finiti. La seconda esecuzione AMD e i recuperati Intel/NVIDIA hanno convalidato la correzione su file completi.

## 7. Conclusioni di calibrazione e revisione proposta

### Impostazioni da mantenere

- I film completi mostrano le perdite massime di 2.81 e 2.85 punti, con un risparmio video del 73.21% e del 78.02%. Entrambi sono stati recensiti visivamente. I profili SDR AMD eseguiti in modo coerente su clip. Un processo AMD SDR full-length espanderebbe la copertura.
- Tenere le impostazioni separate per encoder e gamma dinamica, preservare la geometria, la profondità del bit e le tracce, e mantenere i controlli specifici Quick Sync e Radeon Dolby Vision VBR. Tenere AMD QP per SDR/HDR10 sui sistemi Rembrandt testati.
- Includere la correzione di precisione del timestamp in revisione 26 dopo la revisione.

### Impostazioni per ulteriori test

| Fonte / GPU | Osservazione a lunghezza intera | Prova proposta |
| --- | --- | --- |
| Video di prova 2 · NVENC | 47.17% di risparmio, peggiore media 7.76 / P95 9.00. Il mezzo supera il riferimento standard HDR di 6/9. | Confronta CQ 21 e 20 a CQ 22 a 7424.876 s (70%) e un'altra scena impegnativa. Mantenere l'impostazione che riduce la perdita mantenendo un risparmio adeguato. |
| Video di prova 2 · QSV | 41.69 h., 6.11 / 8.53. è molto vicino al riferimento standard HDR. | Inizia con VBR 51% e prova 53-55% per recuperare il margine di 0,11 punti nella scena al 70%. |
| Video di prova 3 · NVENC | 30.29% di risparmio, 8.49 / 8.76. La più grande riduzione Dolby Vision e la più alta perdita media dei tre encoders. | Test CQ 19 contro 20 a 540.165 s (10%). Il precedente processo percettivo ha selezionato CQ 19 e ha incontrato 7.5/11 con un risparmio inferiore. |
| Video di prova 3 · QSV | 20.01, 7.39 / 9.28. Si incontra l'obiettivo specifico 4K utilizzato, con margine ridotto. | Confronta VBR 88% a 80% e, se necessario, 91%. Mantenere l'ambientazione che incontra l'obiettivo di fedeltà scelto. |
| Video di prova 3 · Radeon | Risparmio del 12,86%, 7,42 / 7,73. Vengono conservati metadati e tracce. Aumentando il bitrate dall'88% al 96% migliora appena il campione. | Mantener 88 % como referencia de equilibrio y revisar el perceptual por escena. Probar la zona intermedia y verificar si el aumento de bitrate mejora realmente el detalle. |

Queste impostazioni sono i candidati per la prossima recensione. Provali su scene esigenti per bilanciare la compressione e la qualità.

### Limitazioni di studio

- Sono state misurate tre GPU specifiche: nuove revisioni hardware e driver richiedono i propri test.
- Le tre modalità automatiche e la modalità percettiva sono state confrontate in 36 prove di clip UHD HEVC e 12 prove AVC HD.
- Radeon ha completato la sorgente Dolby Vision. I risultati SDR e HDR10 sono per clip. I tempi di elaborazione riflettono le differenze nell'I/O e nel ripristino dei metadati.
- Le misurazioni a strati base HDR e i controlli dei metadati Dolby Vision forniscono prove oggettive. La valutazione soggettiva dipende dalla modalità TV e visualizzazione. Video di prova 1 è stato recensito visivamente.
- I risparmi dipendono da bitrate sorgente, contenuto, grano, movimento, gamma dinamica e tracce conservate.

## 8. Verifica dei risultati

Tutte e sette le uscite passarono il conteggio dei pacchetti, mantennero i controlli di hash e tempistica della traccia. La copia AMD ha anche superato la dimensione e la verifica SHA-256. Le sezioni da 3 a 5 danno misurazioni per film e clip.

I video e i registri grezzi appartengono all'ambiente di prova. Questo rapporto pubblica le misure e le impostazioni.

## 9. Seconda calibrazione HDR10 e Dolby Vision · revisione 27

82 prove di ricompressione UHD HEVC valide hanno utilizzato due clip aggiuntivi da Video di prova 2 (HDR10, 64.20 Mbps) e due da Video di prova 3 (Dolby Vision 8.1, 87.46 Mbps). Le scene erano al 10% e al 70% di Video di prova 2 e al 10% e all'85% di Video di prova 3, corrispondenti ai test di lunghezza totale. Ogni clip contiene cornici da 377 a 387, circa 16 secondi. Abbiamo confrontato due finestre di 24 fotogrammi per clip, all'istante verificato e cinque secondi dopo. Tutte le 82 uscite hanno superato i controlli di frame, risoluzione, profondità e metadati HDR. Abbiamo usato il metodo VMAF e il modello 4K dalla sezione 2. Coniugato risparmio utilizzare byte video totali su entrambi i clip. Perdita media e P95 mostrano il peggio di quattro finestre per ogni impostazione.

Le cornici finali di alcuni clip avevano cadenza irregolare al confine GOP. Quattro prime corse QSV con il riordino del telaio fallirono perché i valori DTS non erano monotonici. Sono stati ripetuti con `qsv_no_b_frames`. I risultati QSV qui utilizzano quel percorso campione. I precedenti test full-length hanno usato il riordino del telaio adattativo. Tutti e quattro i campioni hanno usato lo stesso metodo QSV. Sono necessari nuovi test di lunghezza completa prima di confrontare questi risparmi con la sezione 3.

### Impostazioni selezionate e confronto con il profilo precedente

| Segnale | GPU | Modalità | Precedente → nuova impostazione | Risparmio di video | Massima perdita media | Massimo P95 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Qualità | CQ 18 → CQ 18 | 20,73 → 20,73 % | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Standard | CQ 22 → CQ 19 | 54,44 → 30,80 % | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Compressione | CQ 24 → CQ 21 | 66,93 → 47,51 % | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Qualità | VBR 68 % → VBR 68 % | 35,75 → 35,75 % | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Standard | VBR 51 % → VBR 60 % | 51,67 → 43,18 % | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Compressione | VBR 40 % → VBR 40 % | 62,12 → 62,12 % | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Qualità | QP 14 → QP 8 | 67,31 → 17,63 % | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Standard | QP 16 → QP 10 | 75,69 → 37,65 % | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Compressione | QP 18 → QP 11 | 86,36 → 47,71 % | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Qualità | CQ 18 → CQ 18 | 8,54 → 8,54 % | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Standard | CQ 20 → CQ 19 | 29,97 → 21,39 % | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Compressione | CQ 22 → CQ 20 | 48,61 → 29,97 % | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Qualità | VBR 91 % → VBR 91 % | 9,60 → 9,60 % | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Standard | VBR 80 % → VBR 85 % | 20,07 → 15,23 % | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Compressione | VBR 74 % → VBR 80 % | 25,90 → 20,07 % | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Qualità | VBR 96 % → VBR 96 % | 6,17 → 6,17 % | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Standard | VBR 88 % → VBR 90 % | 13,86 → 11,90 % | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Compressione | VBR 74 % → VBR 80 % | 27,72 → 21,46 % | 11,30 → 10,78 | 13,27 → 13,34 |

- HDR10 Standard. NVIDIA CQ 19, Intel VBR 60% e AMD QP 10 incontrano il riferimento 6/9 su tutte le quattro finestre, con un risparmio di circa 31%, 43% e 38%. Intel al 58% ha raggiunto anche 5.98 punti. L'impostazione del 60% dà un piccolo margine di fedeltà. AMD ha bisogno di una riduzione più grande del QP che inizialmente proposto. La compressione utilizza il QP 11 perché il QP 12 supera leggermente il riferimento di perdita media di 7.5.
- Dolby Vision. I nuovi valori riducono la perdita misurata mantenendo un risparmio positivo su entrambi i clip. Nella seconda finestra all'85% di Video di prova 3, anche le modalità di massima fedeltà superano il riferimento di perdita media standard di 6 punti. I bitrates vicino all'originale danno rendimenti diminuenti. Per-file analisi percettiva mantiene i suoi obiettivi originali e punti di partenza. NVIDIA CQ 20 è preferito a CQ 21 per la compressione in questa finestra. Intel VBR 80% migliora P95 oltre il 78%. AMD VBR 90% bilancia la qualità e il risparmio meglio del 92%.
- Le modifiche si applicano alla ricompressione automatica UHD HEVC HDR di sorgenti ad alta densità e ai loro punti di interpolazione.
- La revisione 27 è pronta per la revisione. Queste misure coprono le clip. I risultati di lunghezza totale sopra usano i profili precedenti.

### Risultati della seconda calibrazione

| Segnale | GPU | Impostazione | Risparmio combinato | Massima perdita media | Massimo P95 |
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

## Valutazione percettiva del contenuto HD su display 4K

L'analisi percettiva indipendente utilizza una tela di riproduzione 3840 × 2160 e il modello VMAF per la distanza di visualizzazione selezionata quando l'obiettivo è 4K. Entrambi i segnali sono montati sulla stessa tela utilizzando Lanczos, con barre dove il rapporto di aspetto li richiede. La risoluzione originale conserva le dimensioni codificate. Le misurazioni del profilo Full HD e automatico mantengono la loro precedente calibrazione.

Le prove hanno utilizzato i video di prova 4 e 5 in AVC SDR. Abbiamo confrontato 18 encodi GPU HEVC con due finestre allineate 24 frame per file, ciascuna in tre condizioni di visualizzazione. I criteri di perdita media/P95 sono 3.5/7 per Full HD, 6/9 per 4K a distanza normale e 3/6 per una visione 4K vicina.

| Video | GPU | Impostazione fissa | Risparmio di campioni | Media Full HD/P95 | 4K normale distanza media/P95 | 4K close mean/P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Video di prova 4 | NVIDIA P1000 | 24 | -1,61 % | 7,26/7,73 | 9,43/9,76 | 12,49/12,77 |
| Video di prova 4 | NVIDIA P1000 | 25 | 12,42 % | 7,81/8,04 | 10,19/10,37 | 13,74/14,19 |
| Video di prova 4 | NVIDIA P1000 | 26 | 23,29 % | 8,27/8,91 | 10,80/11,50 | 14,43/15,20 |
| Video di prova 4 | Intel QSV | 11 | 8,55 % | 7,53/9,52 | 9,64/12,49 | 12,22/14,89 |
| Video di prova 4 | Intel QSV | 13 | 36,95 % | 8,68/10,12 | 11,16/13,60 | 14,33/16,63 |
| Video di prova 4 | Intel QSV | 14 | 48,76 % | 9,27/10,43 | 12,07/14,13 | 15,58/17,72 |
| Video di prova 4 | AMD 680M | 16 | -7,55 % | 6,26/6,58 | 7,76/7,98 | 10,36/10,92 |
| Video di prova 4 | AMD 680M | 17 | 4,64 % | 7,22/7,82 | 8,83/9,20 | 11,64/11,84 |
| Video di prova 4 | AMD 680M | 18 | 51,72 % | 8,97/9,41 | 11,53/12,35 | 14,98/15,26 |
| Video di prova 5 | NVIDIA P1000 | 23 | 7,83 % | 3,84/4,31 | 7,28/7,57 | 7,16/7,56 |
| Video di prova 5 | NVIDIA P1000 | 24 | 21,74 % | 4,22/4,48 | 7,81/8,54 | 7,85/8,14 |
| Video di prova 5 | NVIDIA P1000 | 26 | 44,82 % | 5,00/5,23 | 8,84/9,44 | 9,33/9,98 |
| Video di prova 5 | Intel QSV | 12 | -5,52 % | 2,72/3,57 | 5,61/7,03 | 4,58/6,04 |
| Video di prova 5 | Intel QSV | 14 | 30,69 % | 3,40/4,30 | 6,52/7,63 | 5,89/7,16 |
| Video di prova 5 | Intel QSV | 16 | 56,56 % | 4,24/5,15 | 7,53/8,78 | 7,26/8,46 |
| Video di prova 5 | AMD 680M | 16 | -25,06 % | 2,77/3,07 | 5,70/6,21 | 4,79/5,08 |
| Video di prova 5 | AMD 680M | 17 | -6,59 % | 3,21/3,51 | 6,26/6,73 | 5,67/5,99 |
| Video di prova 5 | AMD 680M | 18 | 46,18 % | 4,02/4,42 | 7,32/7,54 | 7,06/7,38 |

Nel video di prova 5, Intel ICQ 14 ha ridotto le dimensioni del 30.69%. La perdita media Full HD di 3,40 incontra l'obiettivo 3.5. La simulazione di un display 4K a distanza normale aumenta la perdita media a 6,52 punti, sopra l'obiettivo di 6. Questo dimostra perché la tela del display è importante per le sorgenti HD.

### Validazione della ricerca percettiva

L'ottimizzatore ha eseguito entrambi i clip con tre GPU e tre condizioni di visualizzazione. I risultati descrivono il risparmio effettivo del campione e l'obiettivo misurato.

| Video | GPU | Visualizza | Risultato | Tempo di analisi |
| --- | --- | --- | --- | ---: |
| Video di prova 5 | NVIDIA P1000 | Full HD | Mantenere originale | 18,5 s |
| Video di prova 5 | NVIDIA P1000 | 4K a distanza normale | Mantenere originale | 26,9 s |
| Video di prova 5 | NVIDIA P1000 | 4K up vicino | Mantenere originale | 31,1 s |
| Video di prova 5 | Intel QSV | Full HD |  30,69 % | 12,5 s |
| Video di prova 5 | Intel QSV | 4K a distanza normale | Mantenere originale | 24,3 s |
| Video di prova 5 | Intel QSV | 4K up vicino | Mantenere originale | 32,5 s |
| Video di prova 4 | NVIDIA P1000 | Full HD | Mantenere originale | 18,7 s |
| Video di prova 4 | NVIDIA P1000 | 4K a distanza normale | Mantenere originale | 29,0 s |
| Video di prova 4 | NVIDIA P1000 | 4K up vicino | Mantenere originale | 34,7 s |
| Video di prova 4 | Intel QSV | Full HD | Mantenere originale | 30,9 s |
| Video di prova 4 | Intel QSV | 4K a distanza normale | Mantenere originale | 40,1 s |
| Video di prova 4 | Intel QSV | 4K up vicino | Mantenere originale | 48,9 s |
| Video di prova 5 | AMD 680M | Full HD | Mantenere originale | 11,4 s |
| Video di prova 5 | AMD 680M | 4K a distanza normale | Mantenere originale | 23,3 s |
| Video di prova 5 | AMD 680M | 4K up vicino | Mantenere originale | 35,7 s |
| Video di prova 4 | AMD 680M | Full HD | Mantenere originale | 15,5 s |
| Video di prova 4 | AMD 680M | 4K a distanza normale | Mantenere originale | 28,6 s |
| Video di prova 4 | AMD 680M | 4K up vicino | Mantenere originale | 35,4 s |

Nel video di prova 5, Intel ICQ 14 ha incontrato il bersaglio Full HD con un risparmio di 30,69%. Alla normale distanza di 4K, ICQ 13 ha salvato 13,67% ma ha perso 6,21 punti nella finestra più esigente (target 6). ICQ 12 ha perso 5,72 punti ma la clip è cresciuta del 5,52%. L'ottimizzazione ha saltato la conversione.

Abbiamo anche testato il percorso full-episode su Intel QSV, utilizzando cinque finestre attraverso la 47:50 runtime del video di prova 5. L'analisi è terminata in 17.3 secondi entro il budget 90-secondo. Nessuna impostazione ha raggiunto sia la qualità che gli obiettivi di risparmio. ICQ 3 ha raggiunto una perdita di 3,97/6.55 con crescita stimata del 262,2% nelle finestre. L'originale è stato mantenuto e l'episodio completo è stato lasciato non codificato.

La nuova tela percettiva ha superato 223 test Python e la suite UI. Le vie NVIDIA e Intel sono state verificate con la revisione 24 profili.

## Confronto di obiettivi percettivi per 4K a distanza di visualizzazione normale

Nove coppie di film e GPU sono stati confrontati in ambienti isolati. Il test includeva 30 giri di ottimizzazione su cinque clip, tre GPU e due bersagli, con due ripetizioni per cadenza irregolare. Ogni ricerca aveva un limite di 90 secondi. SDR ha confrontato l'attuale obiettivo 6/9 a 4.5/7. HDR10 e Dolby Vision hanno confrontato 7,5/11 a 6/9. I valori sono la massima perdita media e P95 nei punti VMAF.

Abbiamo usato la clip originale Video di prova 1 e la seconda clip di taratura di Video di prova 2 al 10% e al 70% e Video di prova 3 al 10% e all'85%. SHA-256 ha verificato tutti e cinque i file attraverso i sistemi. Ogni clip è stata ottimizzata in modo indipendente. La valutazione successiva ha utilizzato due finestre allineate di 24 cornici per clip. I test HDR misurarono la scena selezionata e un'altra finestra cinque secondi dopo. Risoluzione, profondità, gamma, timeline e metadati sono stati controllati.

| Video | GPU | Corrente · risparmio e perdita media/P95 | Proposto · risparmio e perdita media/P95 |
| --- | --- | --- | --- |
| Video di prova 1 | NVIDIA P1000 | 94,67 % · 5,95/6,33 | 91,04 % · 4,34/4,41 |
| Video di prova 1 | Intel QSV | 93,30 % · 5,47/6,69 | 88,69 % · 4,22/5,27 |
| Video di prova 1 | AMD 680M | 94,01 % · 5,67/6,01 | 90,57 % · 4,39/4,64 |
| Video di prova 2 | NVIDIA P1000 | 59,61 % · 7,20/9,77 | 37,16 % · 5,34/7,54 |
| Video di prova 2 | Intel QSV | 61,33 % · 7,96/11,90 (rifiutato) | Mantenere originale |
| Video di prova 2 | AMD 680M | 64,03 % · 8,83/11,91 (rifiutato) | 48,37 % · 6,64/9,39 (rifiutato) |
| Video di prova 3 | NVIDIA P1000 | Mantenere originale | Mantenere originale |
| Video di prova 3 | Intel QSV | Mantenere originale | Mantenere originale |
| Video di prova 3 | AMD 680M | Mantenere originale | Mantenere originale |

Tutte e tre le GPU hanno incontrato entrambi gli obiettivi per Video di prova 1. La proposta ha fornito risparmi del 91,04% su NVIDIA, del 90,57% su AMD e dell'88,69% su Intel. Per Video di prova 2, solo NVIDIA ha soddisfatto i criteri in entrambe le scene. La perdita media massima è scesa da 7.20 a 5.34 e P95 dal 9.77 al 7.54, con un risparmio di 22.45 punti percentuali. Le scene hanno usato diverse impostazioni. Il test full-length ha utilizzato un'impostazione in tutto.

I controlli indipendenti hanno trovato obiettivi mancati che la ricerca automatica aveva trascurato. La clip HDR10 al 10% su AMD ha raggiunto 6.64/9.39 contro un obiettivo di 6/9. Intel ha ripetuto la scena del 70% con il riordino B-frame disabilitato in ICQ perché i valori DTS erano non-monotonici alla fine della clip. Il contenitore di prova ha applicato questa salvaguardia. Alcune ricerche Intel e NVIDIA hanno raggiunto il limite di 90 secondi. I casi saltati indicano che non è stato trovato alcun output valido all'interno di tale budget.

### Risultati completi con l'obiettivo proposto

**Video di prova 1 · NVIDIA P1000**. Encoded e verificato. Risparmio totale 68.81%, CQ 24, massima perdita media 3.11 e massima P95 3.37 su 6 scene. Entrambi i limiti sono stati raggiunti.

**Video di prova 2 · NVIDIA P1000**. Encoded e verificato. Risparmio totale 35.93%, CQ 20, perdita media massima 6.36 e massima P95 7.31 su 6 scene. La scena al 70% ha superato il limite di perdita media di 6 punti. L'ottimizzatore misura sei posizioni diverse e il CQ 20 selezionato con la perdita massima di 5.52 punti. Valutazione indipendente al 70% ha trovato 6.36 punti. La taratura iniziale con CQ 19 ha raggiunto 5.79/6.68 su entrambe le scene impegnative. È un candidato per un altro processo a tutta lunghezza.

Per Video di prova 3, la prenotazione di spazio della coda AMD ha superato la capacità disponibile. L'ottimizzatore ha funzionato direttamente sull'originale di sola lettura in sei posizioni. Tutti e tre i candidati hanno fallito entrambi i limiti alla terza posizione, che l'ottimizzatore ha testato prima. La perdita media più bassa era 7.05 e P95 era 11.83. L'analisi ha richiesto 27.6 secondi e l'originale è stato mantenuto.

### Verifica audio e sottotitoli

Per Video di prova 1, i controlli hanno coperto otto tracce audio e tre tracce sottotitoli utilizzando hash, conteggi di pacchetti e confronti di tempistica. La differenza massima era di 0 μs. Una diagnostica indipendente ha ripetuto il controllo utilizzando microsecondi interi.

L'uscita HDR10 di Video di prova 2 ha fallito controlli di temporizzazione a punto variabile. La verifica indipendente ha trovato 546 rifiuti falsi su tre tracce DTS. Packet hashes e conteggi sono stati verificati attraverso cinque tracce audio e sette sottotitoli. La differenza massima relativa al video era esattamente 3.000 μs, entro il limite di 3 ms. Il risultato è stato recuperato in una coda isolata e i metadati HDR10 sono stati convalidati. La sezione 6 descrive la correzione del microsecondo intero.

Rispetto ai precedenti test NVIDIA Standard, Video di prova 1 ha risparmiato 3,62 punti percentuali in più con un aumento di 0.30 nella perdita massima media. Video di prova 2 ha risparmiato 11,24 punti percentuali in meno e ha ridotto la perdita massima media di 1.40. Questi test escludevano gli encodi a lunghezza intera con il precedente obiettivo percettivo.

Gli obiettivi 4K a distanza normale rimangono 6/9 per SDR e 7.5/11 per HDR.
