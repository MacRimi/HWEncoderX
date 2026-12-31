# Modalità percettiva

La modalità percettiva adatta la compressione di ogni video allo schermo su cui viene visto e alla distanza dal divano. La GPU codifica alcune scene dell’originale con diverse impostazioni. HWEncoderX confronta ogni campione con l’originale tramite VMAF e cerca l’impostazione che risparmia più spazio entro i limiti di qualità.

## A che distanza guardi la TV?

Misura la distanza **D** tra lo schermo e i tuoi occhi quando sei seduto sul divano. La misura in pollici indica la diagonale. HWEncoderX calcola l’altezza **H** dello schermo e divide D per H. Sposta i cursori per vedere come cambia il modello.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Distanza tra lo schermo e gli occhi di una persona seduta sul divano" width="2172" height="724">
    <span class="height">H = <b data-height>0,81</b> m</span>
    <span class="distance">D = <b data-distance>3,00</b> m</span>
  </div>
  <div class="controls">
    <label>Diagonale dello schermo <b><output data-inches>65</output>″</b>
      <input type="range" name="inches" min="10" max="200" value="65" step="1">
    </label>
    <label>Distanza dagli occhi <b><output data-meters>3,00</output> m</b>
      <input type="range" name="distance" min="0.3" max="12" value="3" step="0.1">
    </label>
  </div>
  <output class="result" aria-live="polite">D / H = <b data-ratio>3,71</b> · 4K <b data-model>3H</b> · SDR <b data-target>6 / 9</b></output>
  <p>Esempio per uno schermo 4K in formato 16:9. L’illustrazione è schematica. Il risultato mostra il modello e i limiti della perdita media e del P95 in SDR.</p>
</div>

Uno schermo da 65 pollici è alto circa 81 cm. A 3 m, la distanza equivale a 3,71 altezze dello schermo. A 1,5 m equivale a 1,85. Da vicino, dettagli e difetti occupano più spazio nel campo visivo. Con **Personalizzato**, HWEncoderX usa il modello 4K da 1,5H sotto 2,25H e quello da 3H a partire da questo valore. Il Full HD usa 3H.

## Come si misura la perdita di qualità

**VMAF** (*Video Multi-Method Assessment Fusion*) è una metrica di qualità visiva che Netflix ha sviluppato con ricercatori universitari e pubblicato come [progetto open source su GitHub](https://github.com/Netflix/vmaf). I suoi modelli combinano misurazioni dell’immagine per stimare come gli spettatori giudicherebbero la qualità del video. Vengono addestrati con valutazioni raccolte in condizioni controllate. Una trama che perde dettaglio o un cielo in cui compaiono bande di colore possono abbassare il punteggio.

HWEncoderX sceglie il modello VMAF in base allo schermo di destinazione e alla gamma dinamica del risultato (SDR o HDR). Se una regola converte l’HDR in SDR, si applicano il modello e i limiti SDR. A partire da 48 fotogrammi al secondo usa la variante per le frequenze di fotogrammi elevate.

Per un film di 90 minuti, HWEncoderX preleva sei campioni distribuiti lungo il video. Allinea i fotogrammi e confronta l’originale con sé stesso e con ogni versione compressa. Per una TV 4K, durante l’analisi presenta entrambe le immagini a 3840 × 2160. In HDR10+ e Dolby Vision 8.1 misura il livello HDR compatibile e verifica i metadati separatamente.

La perdita di ogni fotogramma è il punteggio di riferimento meno quello del risultato. Se la differenza è negativa, vale zero. Passare da 98 a 94 significa perdere 4 punti. La **media** riassume la scena. Il **95º percentile (P95)** aiuta a individuare perdite che la media può nascondere. Un P95 di 7 punti significa che almeno il 95% dei fotogrammi misurati ha perso 7 punti o meno.

## Da dove vengono i limiti

VMAF fornisce i punteggi. HWEncoderX stabilisce la perdita accettabile in base a [prove di compressione con tre GPU](validacion-perfiles-gpu.md). In ogni scena, la media e il P95 devono restare entro i rispettivi limiti. La media peggiore e il P95 peggiore possono trovarsi in scene diverse. I valori sono punti VMAF e il loro rispetto indica che i campioni hanno superato la prova.

| Schermo / Modello | Obiettivo SDR | Obiettivo HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K a distanza abituale · 3H | 6 / 9 | 7,5 / 11 |
| 4K da vicino · 1,5H | 3 / 6 | 4 / 8 |

In 4K a distanza abituale, il limite di perdita media per l’SDR è di 6 punti. Con un limite di 4,5 punti, provato con NVIDIA sul video di prova 1, il risparmio video dell’estratto è passato dal 94,67% al 91,04%. La perdita media massima è scesa da 5,95 a 4,34 punti. Il confronto mostra quanto spazio è costato conservare più dettaglio in quell’estratto.

<span id="un-video-su-tre-schermi"></span>

## Lo stesso video in tre condizioni di visione

Un campione H.264 da 1920 × 960 convertito in HEVC con Intel Quick Sync (ICQ 14) ha occupato il 30,69% in meno.

| Schermo / Modello | Perdita media / P95 | Limite SDR | Risultato |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Rispetta entrambi |
| 4K a distanza abituale · 3H | 6,52 / 7,63 | 6 / 9 | Supera il limite della media |
| 4K da vicino · 1,5H | 5,89 / 7,16 | 3 / 6 | Supera entrambi |

Se il video viene visto su una TV 4K a distanza abituale, la modalità percettiva cerca un’altra impostazione. Se scegli Full HD, questa impostazione rispetta i due limiti. Il risparmio sul file completo dipende dalle altre scene, dalle tracce audio e dai sottotitoli.

## Configurare una regola

1. In **Profilo di conversione**, apri una regola con **Converti video** o **Ricomprimi video**.
2. Attiva **Modalità percettiva** e scegli lo **Schermo di destinazione**: **Full HD · 1080p**, **4K · Distanza abituale**, **4K · Visione ravvicinata** o **Personalizzato**, che richiede la risoluzione dello schermo, i pollici e la distanza.
3. In **Converti video**, lascia **Risoluzione di output** su **Originale**. **Ricomprimi video** non mostra questo campo e mantiene sempre la risoluzione. Un film a 1080p destinato a una TV 4K resta a 1080p e l’analisi ne simula la riproduzione in 4K. Nella conversione in SDR, **Automatica · In base alla visione** permette all’analisi di scegliere anche una risoluzione inferiore.
4. Salva la regola e usa **File → Prova impostazioni** per esaminare una scena prima di elaborare il video completo.

L’analisi dura fino a 90 secondi per video e richiede [spazio temporaneo sul disco del container](guia-hwencoderx.md#spazio-libero).

### Se nessuna impostazione rispetta i limiti

| Video | Risultato |
| --- | --- |
| Video indipendente | Viene ignorato e l’originale si conserva. |
| **Ricomprimi video** in H.265 con un filtro audio che elimina tracce | Il video viene copiato intatto con le tracce scelte. Il risultato si salva solo se occupa meno spazio. |
| Titolo di una ISO | Viene salvata la migliore opzione misurata, con un avviso. |

Per una ISO si preferisce il risultato più piccolo che rispetta i limiti e risparmia spazio. Se i limiti vengono rispettati solo da file più grandi, si sceglie il più piccolo tra questi. Se nessuna opzione li rispetta, si sceglie quella di qualità migliore tra quelle che risparmiano spazio o, se tutte aumentano la dimensione, quella con la migliore qualità misurata. Se il tempo dell’analisi si esaurisce, si sceglie tra le opzioni già misurate. Quando non c’è nessuna misurazione utilizzabile, si applica **Privilegia la qualità**.

## Fonti e misurazioni

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Modalità percettiva](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Prove con tre GPU](validacion-perfiles-gpu.md)
