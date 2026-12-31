# Modalità percettiva

La modalità percettiva di HWEncoderX usa VMAF per adattare la conversione o la ricompressione allo schermo e alla distanza di visione. La GPU codifica alcune scene del video originale con diverse impostazioni. Il motore di codifica confronta i campioni e cerca l’impostazione che consente di risparmiare più spazio entro i limiti di qualità.

## A che distanza guardi la TV?

Misura la distanza **D** dallo schermo ai tuoi occhi quando sei seduto sul divano. La misura in pollici indica la diagonale. HWEncoderX calcola l’altezza **H** dello schermo e divide D per H. Sposta i cursori per vedere come cambia il modello.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Distanza tra il televisore e gli occhi di una persona seduta sul divano" width="2172" height="724">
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
  <p>Esempio per uno schermo 4K in formato 16:9. Il disegno è schematico. Il risultato mostra il modello e i limiti della perdita media e del P95 in SDR.</p>
</div>

Uno schermo da 65 pollici è alto circa 81 cm. A 3 m la distanza equivale a 3,71 altezze dello schermo, a 1,5 m equivale a 1,85. Da vicino, dettagli e difetti occupano più spazio nel campo visivo. In modalità personalizzata, HWEncoderX usa il modello 4K 1,5H sotto 2,25H e il modello 3H da 2,25H in poi. Full HD usa 3H.

## Come si misura la perdita di qualità

**VMAF** (*Video Multi-Method Assessment Fusion*) è una metrica di qualità visiva sviluppata da Netflix con ricercatori universitari e pubblicata come [progetto open source su GitHub](https://github.com/Netflix/vmaf). I modelli combinano misurazioni dell’immagine per stimare come gli spettatori giudicherebbero la qualità del video. L’addestramento si basa su valutazioni raccolte in condizioni controllate. Una trama che perde dettaglio o un cielo in cui compaiono bande di colore possono abbassare il punteggio.

HWEncoderX sceglie il modello VMAF in base allo schermo di destinazione e alla gamma dinamica del video (SDR o HDR). Da 48 fotogrammi al secondo in su usa la variante per le alte frequenze di fotogrammi.

Per un film di 90 minuti, HWEncoderX analizza sei campioni distribuiti lungo il video. Allinea i fotogrammi e confronta l’originale con sé stesso e con ogni versione compressa. Per una TV 4K valuta entrambe le immagini a 3840 × 2160. Per HDR10+ e Dolby Vision 8.1 misura lo strato HDR compatibile e verifica separatamente i metadati.

La perdita per fotogramma è il punteggio di riferimento meno quello del risultato. Le differenze negative valgono zero. Passare da 98 a 94 significa perdere 4 punti. La **media** riassume la scena. Il **95º percentile (P95)** evidenzia perdite che la media può nascondere. Un P95 di 7 punti significa che almeno il 95% dei fotogrammi misurati ha perso al massimo 7 punti.

## Da dove vengono i limiti

HWEncoderX ha stabilito i limiti tramite prove di compressione su diverse GPU. VMAF fornisce i punteggi. Il progetto stabilisce la perdita accettabile per ogni condizione di visione. Entrambi i limiti valgono per ogni scena. I massimi possono trovarsi in scene diverse. I punti VMAF non misurano il risparmio e non garantiscono immagini identiche.

| Visualizza / Modello | Obiettivo SDR | Obiettivo HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K a distanza di visione normale · 3H | 6 / 9 | 7,5 / 11 |
| 4K da vicino · 1,5H | 3 / 6 | 4 / 8 |

In 4K a distanza normale, il limite di perdita media per SDR è di 6 punti. Per il video 1 su NVIDIA, ridurre il limite a 4,5 punti ha portato il risparmio video del frammento dal 94,67% al 91,04%. La perdita media massima è scesa da 5,95 a 4,34 punti.

## Un video su tre schermi

Un campione H.264 da 1920 × 960 convertito in HEVC con Intel Quick Sync (ICQ 14) ha occupato il 30,69% in meno.

| Visualizza / Modello | Media / P95 | SDR | Esito |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Entrambi rispettati |
| 4K a distanza di visione normale · 3H | 6,52 / 7,63 | 6 / 9 | Media oltre il limite |
| 4K da vicino · 1,5H | 5,89 / 7,16 | 3 / 6 | Entrambi superati |

## Configurare una regola

Nel profilo di conversione scegli la conversione o la ricompressione, attiva la modalità percettiva e seleziona lo schermo. Per un film 1080p su una TV 4K scegli la distanza e mantieni la risoluzione originale. L’analisi simula la riproduzione in 4K e il file resta a 1080p.

L’analisi dura fino a 90 secondi. Per un video singolo, HWEncoderX conserva l’originale se nessuna impostazione risparmia spazio e rispetta entrambi i limiti. Controlla anche dimensione e bitrate del risultato. Per le ISO, la priorità è completare il titolo e segnalare eventuali scostamenti. In File puoi confrontare una scena.

Se nessuna impostazione riduce il video H.265 entro i limiti di qualità, HWEncoderX controlla il filtro audio. Se il filtro elimina tracce, copia il video originale e salva le tracce selezionate solo se il file finale è più piccolo. Se conserva tutte le tracce audio, ignora il lavoro.

## Fonti e misurazioni

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Modalità percettiva](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Prove su tre GPU](validacion-perfiles-gpu.md)
