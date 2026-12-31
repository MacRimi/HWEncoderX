# HWEncoderX · Guida utente e amministratore

HWEncoderX elabora video e immagini Blu-ray o UHD ISO nella cartella input. Mantiene l'originale, verifica il risultato e lo memorizza nella cartella di uscita. Utilizzare il browser per gestire la coda e rivedere i video elaborati.

[Configurare il server](#configurare-il-server) · [Aggiornare HWEncoderX](#aggiornare-hwencoderx) · [Lingue](#lingue) · [Regole di conversione](#regole-di-conversione) · [Qualità e dimensioni](#qualità-e-dimensioni) · [Immagini ISO](#immagini-iso) · [Catalogo e metadati](#catalogo-e-metadati) · [Risoluzione dei problemi](#risoluzione-dei-problemi)

## Configurare il server

HWEncoderX è disponibile per Linux amd64 su [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) e [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx). Usa Docker Compose o installa un LXC nativo con **OCI manager Apps di ProxMenux** su Proxmox VE 9.1 o successivo.

Entrambi i registri pubblicano la stessa immagine. Gli esempi usano `macrimi/hwencoderx:latest`. Per GitHub usa `ghcr.io/macrimi/hwencoderx:latest`. L’interfaccia web si avvia anche senza GPU e consente di consultare i file e cambiare le impostazioni. Per elaborare i video serve una GPU compatibile. Se usi un NAS, controlla il montaggio prima dell’avvio.

Al primo avvio, HWEncoderX crea l’utente `admin` con la password impostata in `HWENCODERX_ADMIN_PASSWORD`. Usa da 8 a 256 caratteri. Puoi generare una password con `openssl rand -hex 32`.

| Funzione | Percorso all'interno del contenitore | Esempio sull’host |
| --- | --- | --- |
| Originali | `/input`, sola lettura | `./data/input` |
| Risultati | `/output`, lettura e scrittura | `./data/output` |
| Configurazione, coda e cache | `/config`, lettura e scrittura | `./data/config` |

L’utente dell’applicazione (UID 10001) deve avere accesso alla GPU e i permessi indicati nella tabella. Conserva `/config` durante gli aggiornamenti. Contiene la coda in `/config/queue.sqlite3`, le credenziali in `/config/providers.json` e le immagini in `/config/artwork`.

### Docker Compose

Nella cartella del progetto, copia [.env.example](https://github.com/MacRimi/HWEncoderX/blob/main/.env.example) in `.env`. Imposta `HWENCODERX_ADMIN_PASSWORD`, `INPUT_PATH`, `OUTPUT_PATH` e `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. Per accedere da un altro dispositivo, imposta `BIND_ADDRESS` sull’indirizzo IP locale del server.

Per Intel o AMD, aggiungi `COMPOSE_FILE=compose.yaml:compose.dri.yaml` a `.env` e imposta i gruppi video e render. Per avviare solo l’interfaccia web, usa la configurazione di base.

```bash
docker compose pull
docker compose up -d --no-build
```

Per NVIDIA, configura NVIDIA Container Toolkit, il runtime NVIDIA e la specifica CDI sull’host. Aggiungi [compose.nvidia.yaml](https://github.com/MacRimi/HWEncoderX/blob/main/compose.nvidia.yaml).

```bash
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### ProxMenux · OCI manager Apps

Sul nodo Proxmox, apri [OCI manager Apps](https://proxmenux.com/it/docs/oci-manager/) e scegli di installare un’immagine fuori catalogo. Seleziona l’opzione per incollare un file Compose nel terminale, incolla questo blocco e premi Ctrl+D.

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

1. Lascia vuoto il percorso di `.env` e inserisci la password iniziale quando viene richiesto `HWENCODERX_ADMIN_PASSWORD`. Scegli l’**installazione avanzata**.
2. In **percorsi aggiuntivi**, monta le cartelle del nodo in `/input` e `/output`. Imposta `/input` in sola lettura. Crea un volume persistente per `/config`.
3. Per avviare solo l’interfaccia web, salta l’assegnazione dei dispositivi. In [dispositivi](https://proxmenux.com/it/docs/oci-manager/hardware/), aggiungi il nodo di rendering Intel o AMD (ad esempio `/dev/dri/renderD128`) o seleziona il runtime NVIDIA con le librerie del driver dell’host. Verifica i permessi prima di creare il container LXC.

Apri nel browser la porta `8098` all’indirizzo `BIND_ADDRESS` per Docker o all’indirizzo IP del container LXC per ProxMenux. Accedi e verifica la GPU nella sezione di accelerazione GPU. Per l’accesso dall’esterno della rete locale, usa HTTPS con un proxy inverso.

### Amministratori

Accedi come `admin` con la password iniziale. In **Impostazioni → Amministratori**, seleziona **Cambia password** accanto al tuo nome, inserisci due volte la nuova password e salva. Tutte le sessioni dell’account verranno chiuse. Accedi di nuovo con la nuova password.

Puoi aggiungere amministratori ed eliminare altri account. Usa **Esci** nella barra laterale. Gli hash delle password sono salvati in `/config/admins.json`. Dopo la creazione del file puoi rimuovere la password iniziale da `.env`.

## Aggiornare HWEncoderX

<span id="passare-a-hwencoderx-40"></span>

Per restare alla versione 3, imposta `macrimi/hwencoderx:3.0` nella configurazione precedente.

### Dalla versione 3

1. Se usi `latest`, sospendi gli aggiornamenti automatici. Salva il file Compose o il comando di avvio precedente e annota i percorsi di `/input` e `/output`. Attendi la fine del lavoro in corso e arresta la v3. `docker compose stop` (Compose) · `docker stop hwencoderx` (Docker).
2. Installa la 4.0 in una nuova cartella seguendo [Configurare il server](#configurare-il-server). Monta gli originali in sola lettura in `/input`. Scegli una cartella di uscita separata, esterna alla cartella di ingresso. Se i percorsi coincidevano, tieni le copie `_HEVC` fuori dalla cartella di ingresso per evitare di elaborarle di nuovo.
3. Crea un volume persistente per `/config` e imposta la password iniziale in `HWENCODERX_ADMIN_PASSWORD`. Con Compose, usa i file della 4.0 e imposta `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` in `.env`. Con [`docker run`](https://github.com/MacRimi/HWEncoderX#docker-run), scegli un nome diverso come `hwencoderx-v4` per conservare il container precedente.
4. Accedi sulla porta `8098` e verifica la GPU. Ricrea le regole nel **profilo di conversione** e configura Telegram nelle **impostazioni**. Prova un video prima di attivare la modalità automatica.

Per tornare alla v3, arresta la 4.0 e riavvia il container precedente con `docker compose start` nel progetto originale o con `docker start hwencoderx` se hai usato quel nome.

### Da un’immagine 4.0 precedente

Attendi la fine dei lavori, arresta il servizio e salva una copia di `/config`. Mantieni i montaggi e le impostazioni GPU. Se `/config/admins.json` esiste, conserva gli account. Se usavi la chiave condivisa, sostituisci `HWENCODERX_TOKEN` con `HWENCODERX_ADMIN_PASSWORD` e scegli una nuova password prima dell’avvio.

Usa i file Compose aggiornati e ripeti i comandi di download e avvio di [Configurare il server](#configurare-il-server). Con `docker run`, ricrea il container con gli stessi montaggi. In ProxMenux, modifica l’ambiente del container LXC prima di aggiornare l’immagine.

## Lingue

Utilizzare il selettore in alto a destra per cambiare la lingua dell'interfaccia senza ricaricare. Il menu mette in evidenza la lingua attiva. Utilizzare i tasti freccia per navigare, entrare per confermare e fuga per chiudere. Le date, i separatori decimali, i nomi dei paesi e i nomi delle lingue si adattano anche. Il browser ricorda la scelta. Nella tua prima visita, HWEncoderX utilizza la prima lingua del browser supportata e torna in spagnolo.

| Lingua | Codice di interfaccia | TMDB locale |
| --- | --- | --- |
| Español | es | es-ES |
| English | en | en-US |
| Deutsch | de | de-DE |
| Français | fr | fr-FR |
| Italiano | it | it-IT |
| Português | pt | pt-PT |
| Slovenčina | sk | sk-SK |
| Svenska | sv | sv-SE |

### Cosa cambia quando si seleziona una lingua

- **Interfaccia.** I menu, i controlli e i messaggi cambiano quando le traduzioni sono disponibili. I nomi dei file, delle regole e dei dispositivi sono dati. Gli strumenti esterni possono restituire i messaggi tecnici nella loro lingua originale.
- **Le ricerche e i metadati TMDB utilizzano la lingua del browser.** La libreria recupera le partite confermate da TMDB ID. È possibile visualizzare il record salvato durante i carichi di traduzione. La cache impedisce ripetute domande su aggiornamento.
- **Le selezioni manuali e le scansioni del browser utilizzano la lingua selezionata quando si aggiunge il lavoro.** Le scansioni automatiche utilizzano la lingua attiva quando si abilita la modalità automatica.
- **Cambiare l'interfaccia conserva i percorsi, le partite confermate, i file NFO e le opere d'arte.** Due browser possono visualizzare diversi titoli per lo stesso film. I metadati personali e i file NFO locali mantengono il loro testo originale.
- **Audio e sottotitoli.** Ogni regola seleziona queste tracce separatamente. È possibile utilizzare l'interfaccia in inglese e mantenere solo l'audio spagnolo.

Se TMDB manca di una traduzione, il record può mostrare il titolo originale, una descrizione vuota o dati esistenti.

## Primo lavoro

1. Aprire l'accelerazione GPU e verificare che la scheda sia pronta. Utilizzare Controllare la GPU per ripetere i test dopo l'aggiornamento del driver o dell'immagine.
2. Nel profilo Conversion, creare una regola e selezionare i formati di input e codec. Impostare il funzionamento, la qualità e le tracce.
3. Vai ai file e seleziona Refresh. Apri un video per rivedere i suoi dettagli. Utilizzare le impostazioni Test per confrontare una clip o Process per la coda del file.
4. Quando finisce, apri la riga sotto Completato per vedere i dettagli del record e dell'elaborazione.
5. In Processed, rivedere il risultato, il risparmio e lo stato di identificazione. Scaricare il file o avviare una nuova versione.

Aggiornamento in File aggiorna l'inventario. Controllo automatico della modalità per nuovi file ogni 30 secondi. Spegnilo arresta nuove scansioni e consente lavori in coda per finire.

I gruppi di coda lavorano in Active, Completed, Issues e Skipped. I problemi mostrano errori e cancellazioni. Skipped include i file esclusi da regole o criteri di risparmio.

## Regole di conversione

Le regole attive vanno dall'alto al basso. Si applica la prima regola corrispondente al formato di ingresso, al codec, al range dinamico, alla dimensione e ai limiti di bitrate. Se non corrisponde, HWEncoderX utilizza il profilo predefinito o salta il file secondo la vostra preferenza.

| Operazione | Risultato | Esempio |
| --- | --- | --- |
| Convertire video | codificare con il codec selezionato e configurare filtri, risoluzione e colore | H.264 a H.265 |
| Recompressore video | Re-encode con le proprietà codec e video originali | HEVC 4K a HEVC 4K |
| Tenere il video | Copiare il video con le tracce selezionate e il contenitore | Rimuovere tracce audio indesiderate da un file MKV |

### Regole di esempio

| Articolo | Input | Operazione |
| --- | --- | --- |
| H.264 a H.265 | MKV con H.264 | Converti in HEVC in MKV alla risoluzione originale |
| AVC Blu-ray | ISO con H.264 | Converti in HEVC in MKV con audio e sottotitoli selezionati |
| UHD | ISO o MKV con HEVC | Ricomprimere e preservare la gamma dinamica |
| Scegli le lingue | MKV con il codec che si desidera mantenere | Tenere traccia video e filtri |

Impostare la risoluzione di output in Convert video. Mantenere le dimensioni originali del video. Limiti di risoluzione rispetto al rapporto di aspetto. Per il materiale interlacciato, controllare i dinterlacing e testare una clip prima di elaborare la serie.

### Tracce e contenitori

MKV supporta più tipi di audio e sottotitoli. Una traccia MP4 incompatibile può richiedere MKV. HWEncoderX copie selezionate tracce nei loro codec originali. Se un filtro rimuove ogni traccia audio valida, l'app ti chiede di rivedere la selezione.

Ogni traccia è filtrata dalla lingua dichiarata. Le tracce con una lingua sconosciuta sono conservate. È possibile aggiungere i codici di lingua nel profilo. Se l'audio predefinito è escluso, il primo audio conservato con una lingua conosciuta può diventare il default.

## Qualità e dimensioni

**Automatico · Standard utilizza i valori di partenza per l'encoder e il tipo di video**. Prioritize quality favors dettaglio. La compressione prioritaria cerca maggiori risparmi. Manuale consente di scegliere il valore dell'encoder. Lo stesso numero ha significati diversi in Intel QSV, NVIDIA NVENC e AMD VAAPI.

I risparmi dipendono dal materiale, dalla compressione precedente, dalla GPU e dalle tracce conservate, per confrontare i risultati, utilizzare una scena rappresentativa dalla stessa fonte.

### Modalità percettiva

La modalità percettiva di HWEncoderX usa VMAF per adattare la conversione o la ricompressione allo schermo e alla distanza di visione. La GPU codifica alcune scene del video originale con diverse impostazioni. Il motore di codifica confronta i campioni e cerca l’impostazione che consente di risparmiare più spazio entro i limiti di qualità.

**[Calcola la distanza e verifica i limiti di qualità](modo-perceptual.md)**

Se nessuna impostazione riduce il video H.265 entro i limiti di qualità, HWEncoderX controlla il filtro audio. Se il filtro elimina tracce, copia il video originale e salva le tracce selezionate solo se il file finale è più piccolo. Se conserva tutte le tracce audio, ignora il lavoro.

### Obiettivi di compressione

- **Una riduzione del 25% su un video di 20 Mbps imposta un target video di 15 Mbps.**
- **Impostare un obiettivo video in Mbps.**
- **Dimensione totale massima.** Include video, tracce conservate e il contenitore.

Il motore misura il risultato e registra se l’obiettivo è stato raggiunto. Per un video singolo scarta il risultato se aumentano le dimensioni o il bitrate video. La modalità percettiva richiede anche un file più piccolo e la qualità prevista nei campioni. I titoli ISO seguono le regole della sezione successiva.

### Confronto

Aprire un video in File e selezionare Impostazioni Test. Scegli la scena, la durata e il funzionamento. Entrambe le versioni utilizzano lo stesso clip solo video. Il taglio può allineare con i keyframe. Confronta i frame, gioca le clip o scaricali.

## Immagini ISO

1. Posizionare la ISO Blu-ray o UHD nella cartella di input e abilitare l'ISO nella regola applicabile.

    !!! note "Nota"
        **HWEncoderX** supporta solo immagini ISO non cifrate. Non decifra i dischi né rimuove le protezioni anticopia.

2. Seleziona i codec di ingresso da accettare. Una ISO HEVC richiede una regola che accetta HEVC.
3. Aprire l'ISO non crittografato in file. Verificare i titoli, audio e sottotitoli suggeriti. Puoi anche mostrare tutti i titoli e scegliere quali elaborare.
4. Selezionare Process utilizzando il profilo. La scansione automatica seleziona i titoli suggeriti che corrispondono ai codec abilitati.

Il motore estrae ogni titolo a un file temporaneo e applica la prima regola corrispondente. Tenere le copie video del flusso originale. Converti e Recompress produrre un codice verificato anche se l'output cresce o manca l'obiettivo percettivo. Il lavoro segnala l'avvertimento.

Se solo i risultati più grandi soddisfano l'obiettivo, sceglie il più piccolo di loro. Se nessuno incontra l'obiettivo, favorisce la qualità più alta misurata tra le uscite più piccole. Se tutti crescono, sceglie la qualità più alta misurata. Quando l'analisi esegue il tempo, il rapporto di lavoro che ha usato la qualità Prioritize.

### Identificazione dell'episodio

Il sistema interpreta il nome del disco, interroga TMDB, legge i titoli sullo schermo e può utilizzare un indice specifico dell'edizione. L'indice corrisponde a playlist, dimensione e durata di una stagione e episodio. L'ordine del disco può differire dall'ordine di trasmissione.

Una serie identificata è organizzata per spettacolo e stagione. Ad esempio

```text
Series/Serie 01/
  Stagione 01/
    Serie 01 S01E06.mkv
```

Quando una partita è incerta, il titolo attende l'identificazione in Processed. Apri il disco e conferma l'episodio. Gli indici di edizione sono memorizzati in `/config/disc-index/`.

## Catalogo e metadati

Le immagini ufficiali di entrambi i registri includono la chiave applicativa TMDB di HWEncoderX. Puoi cercare film ed episodi e ottenere schede e copertine senza un account TMDB o una chiave personale. La chiave del progetto è pubblica e può essere estratta dall’immagine. Il server interroga TMDB nella lingua selezionata e riutilizza le immagini in cache. In **Impostazioni → Catalogo e metadati** trovi lo stato di TMDB e **Verifica connessione**. Il campo per la chiave appare solo se il server non ha accesso.

- **Automatico · Titolo esatto e anno.** Le partite verificate consentono l'organizzazione di uscita e l'esportazione di metadati.
- **Aprire il record, cercare il titolo, controllare l'anno e specificare la stagione e l'episodio per una serie.** Confermare la partita e scegliere quando esportare o organizzare.

Esportare i metadati crea file e immagini NFO insieme al video. Organizzare i gruppi di output il risultato per contenuto ed esportare il record.

L'app conserva file e immagini NFO esistenti, memorizza e riutilizza i poster e gli episodi.Rifiuta i metadati per le partite in sospeso e aggiorna i record che necessitano di una nuova recensione del catalogo.

I dati e le opere d'arte provengono da TMDB. HWEncoderX utilizza l'API TMDB e non è approvato o certificato da TMDB.

### Assistenza con IA

In Impostazioni, configurare un provider HTTPS Chat Completions, il suo modello e la chiave API. Salvare le impostazioni, controllare la connessione e attivare l'assistenza AI. In **Modello**, scegli un modello del provider. Se l’elenco non è disponibile, inserisci il nome manualmente.

L'IA suggerisce un titolo e un anno dal nome del file. Aiuta le ricerche manuali e l'identificazione ISO quando la ricerca regolare fallisce. TMDB fornisce il record confermato. Il riconoscimento del testo on-screen viene eseguito localmente. La richiesta AI invia il nome del file.

### Telegram

In Impostazioni → notifiche Telegram, inserire il gettone del bot e la chat o il canale ID. Selezionare eventi, abilitare le notifiche e salvare. Quando attivi le notifiche per la prima volta, il bot invia un messaggio di benvenuto con il logo di HWEncoderX. Puoi salvarlo e usarlo come foto del profilo del bot in @BotFather. Seleziona **Invia test** per riceverlo di nuovo.

Un messaggio di completamento può includere opere d'arte, formati, GPU, dimensioni di input e output e il cambiamento di dimensione. Un lotto di titoli ISO produce un riassunto quando finisce. Le notifiche utilizzano i record del server e i messaggi di Telegram sono in spagnolo.

## Accelerazione GPU e HDR

HWEncoderX testa ogni GPU con il driver installato encoder. Le opzioni disponibili dipendono dal dispositivo e dal file. In Impostazioni, scegliere una GPU o utilizzare l'assegnazione automatica. Ogni GPU fisica può elaborare un lavoro video alla volta. Intel QSV e VAAPI possono condividere la stessa scheda.

La modalità Copia mantiene il video senza ri-codifica. L'accelerazione GPU mostra attività, risorse e dettagli di compatibilità. La calibrazione opzionale utilizza clip dalla libreria.

Per HDR10, HDR10+ e Dolby Vision, controlla il percorso di conservazione disponibile. Dolby Vision 8.1 e HDR10+ richiedono un HEVC a 10 bit verificato in MKV. I profili con livelli di miglioramento possono richiedere Mantenere il video. Per la conversione SDR, scegliere un metodo di mappatura tono. Controllare l'intervallo di uscita nei dettagli del risultato.

## Risoluzione dei problemi

| Sintomo | Check |
| --- | --- |
| La cartella appare vuota | Controllare il montaggio del NAS, il percorso di input e le autorizzazioni. |
| Un video non entra nella coda | Rivedere la prima regola corrispondente, codec, formati, gamma e soglie. |
| Un ISO non viene elaborato | Controllare che ISO e il codec per ogni titolo siano abilitati. |
| Il record appare in un'altra lingua | Attendere che la traduzione venga caricata. Controllare TMDB e la disponibilità dei dati per quella lingua. |
| Un film ha ancora bisogno di identificazione | Conferma il titolo e l'anno in Processed. Per una serie, controlla anche la stagione e l'episodio. |
| Un lavoro non riesce a preservare HDR | Controllare il percorso disponibile e i dettagli di errore in Questioni. |
| Risparmio appaiono senza spazio libero aggiuntivo | La riduzione confronta le dimensioni di uscita con gli originali conservati. |
| I grafici mostrano zero | Controllare i lavori attivi. Le metriche di transcodifica riflettono l'attività corrente. |

## Gestione delle lingue

Il selettore si trova in `hwencoderx/static/index.html`. Lo script `i18n.js` carica i dizionari JSON da `static/locales/` e usa lo spagnolo come lingua di origine. Mantieni i segnaposto come `{v1}` e controlla le etichette accessibili.

L’API riceve `X-HWEncoderX-Language`. Il modulo `catalog.py` associa il codice della lingua alle impostazioni locali di TMDB. Il modulo `library.py` memorizza le traduzioni in `localized_catalog`, separatamente dalle schede confermate. Il download avviene in background. In caso di errore temporaneo, il sistema riprova dopo cinque minuti.

Per aggiungere una lingua, crea un’opzione, il dizionario JSON e la voce in `catalog.LANGUAGES`. Verifica il cambio di lingua, la memorizzazione, i messaggi dinamici e la visualizzazione mobile. Prova un film e un episodio con TMDB e metadati locali.

```bash
python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

La validazione del profilo GPU copre test e misurazioni di qualità. Il [riferimento tecnico](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) spiega distribuzione, dipendenze e variabili di configurazione. [convalida del profilo GPU](validacion-perfiles-gpu.md)
