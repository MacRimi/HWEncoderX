# HWEncoderX · Guida all’uso e all’amministrazione

HWEncoderX converte video e immagini ISO di Blu-ray e UHD con la GPU del server. Legge gli originali da una cartella, controlla ogni risultato e lo salva in un’altra. Gli originali non vengono mai modificati né eliminati.

La guida segue l’ordine d’uso: installare l’applicazione, convertire il primo video, creare le regole e lasciare che la coda lavori con una o più GPU. Per risolvere un messaggio specifico, consulta [Risoluzione dei problemi](#risoluzione-dei-problemi).

## Configurare il server

Al termine di questa sezione, l’applicazione risponde sulla porta 8098, legge gli originali e può salvare i risultati. Ci sono due modi per installarla:

- **Su Proxmox VE 9.1 o versioni successive**, dal catalogo di [OCI manager Apps di ProxMenux](#proxmenux-oci-manager-apps). Viene creato un container LXC, senza bisogno di Docker.
- **Su un server Linux amd64 con Docker**, tramite [Docker Compose](#docker-compose).

In entrambi i casi si usano tre cartelle:

| Contenuto | Percorso nel container | Accesso |
| --- | --- | --- |
| Originali | `/input` | Sola lettura |
| Risultati | `/output` | Lettura e scrittura |
| Configurazione, coda, account e locandine | `/config` | Lettura e scrittura |

L’input e l’output devono essere cartelle indipendenti: nessuna delle due può trovarsi dentro l’altra. La cartella `/config` si conserva durante gli aggiornamenti ed è consigliabile includerla nei backup.

L’interfaccia funziona senza GPU e permette di consultare i file, cambiare le impostazioni e usare l’operazione **Mantieni video**. Per convertire o ricomprimere serve una GPU compatibile con Intel Quick Sync, NVIDIA NVENC o VAAPI.

### ProxMenux OCI manager Apps

HWEncoderX è un’applicazione del catalogo. La procedura guidata propone tutti i valori e chiede solo le cartelle, la rete e la GPU.

**Prima di iniziare**

- La cartella dei video deve essere accessibile sul nodo Proxmox. Se si trova su un NAS, monta prima la condivisione sul nodo.
- Per usare schede NVIDIA, installa sul nodo il driver e NVIDIA Container Toolkit. Il [programma di installazione NVIDIA di ProxMenux](https://proxmenux.com/it/docs/oci-manager/hardware/) prepara entrambi.

**Installazione**

1. Nel menu di ProxMenux, apri **OCI manager Apps (Technology Preview)** e scegli **Cerca applicazioni**. Scrivi `HWEncoderX` e seleziona l’applicazione. Si trova anche in **Tutte le applicazioni**, nella categoria **Media e streaming**. Se non compare, usa **Aggiorna catalogo**.
2. Scegli **Installa con impostazioni predefinite**.
3. Rispondi alle domande della procedura guidata:

    | Domanda | Cosa indicare |
    | --- | --- |
    | **Storage per container e relativi dati** | Lo storage di Proxmox in cui creare il container. Compare solo se ce n’è più di uno. |
    | **Percorso sull’host per /input** | La cartella del nodo con gli originali. Il valore proposto è `/mnt/oci-shared/hwencoderx/input`. Viene montata in sola lettura. |
    | **Dove salvare /output** | **Volume del container (incluso nei backup)** crea un disco da 128 GB, con dimensione modificabile. **Directory host (non inclusa nei backup Proxmox)** salva i risultati in una cartella del nodo, per esempio quella del NAS. |
    | Indirizzo IPv4 | DHCP o un indirizzo fisso. |
    | **GPU per elaborare i video** | Le schede assegnate al container, secondo la tabella seguente. |
    | **Avvia con Proxmox** e **Avvia al termine** | Se il container si avvia con il nodo e al termine dell’installazione. |
    | Watchdog | Se ProxMenux riavvia l’applicazione in caso di arresto anomalo. |

4. Se la procedura guidata propone di concedere l’accesso alla cartella di output, accetta. Se avvisa che HWEncoderX non può leggere gli originali, annota il percorso e applica i [permessi delle cartelle](#permessi-delle-cartelle).
5. Controlla il **Riepilogo installazione** e conferma.

Al termine vengono mostrati l’indirizzo dell’applicazione, l’utente `admin` e la sua **Password**, generata in modo casuale. Conservala per il [primo accesso](#amministratori).

**Quale GPU scegliere**

La procedura guidata offre solo le opzioni consentite dal nodo e propone la più completa.

| Opzione | Schede assegnate al container |
| --- | --- |
| **Intel Quick Sync / AMD VA-API** | Tutte le Intel e AMD |
| **NVIDIA NVENC** | Tutte le NVIDIA del nodo |
| **Intel / AMD + NVIDIA** | Tutte le precedenti |
| **Solo interfaccia web (senza GPU)** | Nessuna. Si possono aggiungere in seguito. |

Se una scheda NVIDIA deve restare libera per un’altra applicazione, [riservala in HWEncoderX](#riservare-una-gpu).

**Installa con impostazioni avanzate** permette inoltre di scegliere la password iniziale, i core, la memoria, la dimensione dei dischi, la rete e quali schede Intel o AMD assegnare. I valori predefiniti sono un container senza privilegi con 2 core, 2 GB di memoria, 8 GB di disco per il sistema e un volume da 8 GB per `/config`.

La stessa applicazione si può installare dalla scheda **Menux** di ProxMenux Monitor.

### Docker Compose

L’immagine è pubblicata su [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) come `macrimi/hwencoderx:latest` e su [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) come `ghcr.io/macrimi/hwencoderx:latest`. È la stessa in entrambi i registri.

**Preparare la cartella di installazione**

```bash
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

Il comando salva la password iniziale di `admin` in `.env`. Nello stesso file puoi impostare i percorsi e gli ID dei gruppi del server. Se cambi la cartella di uscita, concedi all’utente 10001 il permesso di scrittura.

| Variabile | Valore |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Password iniziale di `admin`, da 8 a 256 caratteri |
| `BIND_ADDRESS` | Indirizzo IP del server nella rete locale. Con `127.0.0.1` si accede solo dal server stesso. |
| `INPUT_PATH`, `OUTPUT_PATH` | Cartelle degli originali e dei risultati |
| `MEDIA_GID` | Gruppo numerico che può leggere gli originali |
| `RENDER_GID`, `VIDEO_GID` | Gruppi numerici dei dispositivi Intel e AMD, che si ottengono con `stat -c '%n %g' /dev/dri/*` |

Per usare le tue cartelle video, aggiungi queste righe a `.env` e adatta i percorsi.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

Scegli la scheda per il tuo hardware e copia l’esempio completo in un file chiamato `compose.yaml` accanto a `.env`.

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

=== "Solo interfaccia web (senza GPU)"

    ```yaml
    --8<-- "web.yaml"
    ```

NVIDIA richiede il driver, NVIDIA Container Toolkit e la relativa specifica CDI sul server. Compose limita l’applicazione a 2 core e 2 GB di memoria. Con più GPU, aumenta `HWENCODERX_CPUS` e `HWENCODERX_MEMORY`.

**Scarica l’immagine e avvia l’applicazione**

```bash
docker compose pull
docker compose up -d
```

### Permessi delle cartelle

HWEncoderX viene eseguito con un utente senza privilegi, che deve poter leggere gli originali e scrivere nell’output. Il suo numero dipende dall’installazione:

| Installazione | Utente visto dal server |
| --- | --- |
| Docker | `10001` |
| ProxMenux, container senza privilegi | `110001` |

In un container senza privilegi, Proxmox somma 100000 al numero di ogni utente. Per questo l’utente 10001 dell’applicazione è il 110001 del nodo.

Le regole ACL danno accesso a questo utente senza cambiare il proprietario né i permessi degli altri. Sul nodo Proxmox, sostituisci i percorsi ed esegui questi comandi. Se manca `setfacl`, installa il pacchetto `acl`.

```bash
# Lettura degli originali
setfacl -R -m u:110001:rX /mnt/video
setfacl -R -d -m u:110001:rX /mnt/video

# Lettura e scrittura nell’output
setfacl -R -m u:110001:rwX /mnt/convertiti
setfacl -R -d -m u:110001:rwX /mnt/convertiti
```

La seconda riga di ogni coppia applica lo stesso permesso ai file aggiunti in seguito. Con Docker, usa `10001` al posto di `110001`.

Tieni conto di questi casi:

- **Cartelle superiori.** L’utente deve poter attraversare tutte le cartelle del percorso. Se una di esse è chiusa, aggiungi `setfacl -m u:110001:x` su quella cartella.
- **Condivisioni CIFS/SMB.** I permessi si stabiliscono al montaggio della condivisione, con le opzioni `uid=110001,gid=110001` o con `file_mode` e `dir_mode`.
- **Condivisioni NFS.** I permessi si assegnano sul NAS.
- **ZFS.** Il dataset richiede `acltype=posixacl`.

Le cartelle create da ProxMenux durante l’installazione hanno il proprietario corretto.

### Amministratori

Apri `http://` seguito dall’indirizzo del server e dalla porta `8098`. Accedi come `admin` con la password iniziale.

In **Impostazioni → Amministratori**:

- Accanto al tuo account seleziona **Cambia password**. Inserisci due volte la nuova password (8–256 caratteri) e premi **Salva**. Tutte le sessioni dell’account vengono chiuse. Accedi di nuovo con lo stesso nome utente e la nuova password.
- **Aggiungi amministratore** crea un altro account con gli stessi permessi.
- **Elimina** rimuove un account e chiude le sue sessioni. Non compare per l’account con cui hai effettuato l’accesso.

La password iniziale si usa solo finché non esiste `/config/admins.json`. La sessione si chiude 30 minuti dopo aver chiuso o nascosto la pagina e, al massimo, dopo 12 ore.

### Accesso tramite HTTPS

Per accedere dall’esterno della rete locale, pubblica l’applicazione dietro un reverse proxy con HTTPS e imposta `HWENCODERX_SECURE_COOKIES=1`. Con questa variabile, il browser invia la sessione solo su connessioni cifrate. Tramite `http://` diretto non è più possibile accedere.

- **ProxMenux.** Apri **Gestisci le applicazioni OCI installate**, scegli HWEncoderX, **Modifica risorse, rete, percorsi e GPU** e **Variabili**.
- **Docker Compose.** Aggiungi la variabile a `.env` ed esegui di nuovo `docker compose up -d`.

`FORWARDED_ALLOW_IPS` indica l’indirizzo del proxy. Con Docker, usa quello visto dal container: il gateway della sua rete Docker se il proxy si trova sul server, o l’indirizzo IP del container del proxy. In questo modo l’applicazione riconosce l’indirizzo reale di ogni visitatore quando limita i tentativi di accesso.

<span id="primo-lavoro"></span>

## Elaborare il primo video

Questo percorso converte un solo file e permette di valutare il risultato prima di elaborare tutta la libreria.

1. In **Accelerazione GPU**, controlla che la scheda risulti **Libera**. **Verifica GPU** ripete le prove, per esempio dopo aver cambiato il driver.
2. In **Profilo di conversione**, controlla il profilo predefinito: codec di output, qualità e tracce. Premi **Salva profilo** se cambi qualcosa.
3. In **File**, premi **Aggiorna** e apri un video.
4. Premi **Prova impostazioni** per [confrontare una scena](#confronto), oppure **Elabora** per convertire il video completo.
5. Segui l’avanzamento in **Attività**. Al termine, il video passa in **Completati**.
6. In **Elaborati**, apri il risultato per vedere il risparmio, le tracce e la scheda. Da lì è possibile scaricarlo o usare **Elabora di nuovo**.

Il file di output indica il formato nel nome, per esempio `Film_HEVC_SDR.mkv`. Se due originali hanno lo stesso nome, come `Film.avi` e `Film.mkv`, il secondo risultato viene numerato. Neanche una nuova versione sostituisce la precedente.

Se il titolo e l’anno corrispondono esattamente a quelli di TMDB, il risultato viene salvato nella cartella del suo film o della sua serie con il nome del [catalogo](#catalogo-e-metadati).

**Riduzione netta** confronta la dimensione dei risultati con quella degli originali. Il disco non guadagna spazio finché si conservano entrambi.

## Regole di conversione

Le regole permettono di trattare ogni tipo di video in modo diverso, per esempio convertire l’H.264 e lasciare intatto il video HEVC. Si creano in **Profilo di conversione** con **+ Nuova regola**.

Ogni file scorre le regole attive dall’alto verso il basso e usa la prima che corrisponde. **Se nessuna regola corrisponde** decide cosa succede agli altri file: **Usa profilo predefinito** o **Ignora file**.

Una regola ha due parti:

1. **File da elaborare.** Contenitori e codec di input, gamma dinamica, dimensione e bitrate. **Ignora i video che rispettano già il profilo** evita di ricodificare ciò che è già nel formato scelto. Non ha effetto con la modalità percettiva né con un obiettivo di compressione: in questi casi, deseleziona in **Codec video di input** quelli che non vuoi elaborare.
2. **Come elaborarli.** L’operazione, il formato di output, la qualità, le tracce e le [GPU](#usare-più-gpu).

| Operazione | Risultato | Esempio |
| --- | --- | --- |
| **Converti video** | Codifica con il codec scelto e permette di cambiare risoluzione, colore e filtri | Da H.264 a H.265 |
| **Ricomprimi video** | Codifica di nuovo con il codec e le caratteristiche dell’originale | Da HEVC 4K a HEVC 4K |
| **Mantieni video** | Copia il video senza ricodifica e applica la selezione di tracce e contenitore | Eliminare tracce audio da un MKV |

Le modifiche si applicano ai lavori successivi e ai nuovi tentativi. Un video già in coda mantiene la regola e le GPU che aveva al momento dell’aggiunta. Per i titoli di una ISO, la regola e le GPU si scelgono al momento dell’estrazione. Per applicargli quelle nuove, usa **Annulla in coda** e poi **Rimetti in coda** in **Problemi**.

<span id="regole-di-esempio"></span>

### Esempi di regole

| Regola | Input | Operazione e output |
| --- | --- | --- |
| Da H.264 a H.265 | MKV con H.264 | **Converti video**, HEVC, MKV, risoluzione originale |
| Blu-ray | ISO con H.264 | **Converti video**, HEVC, MKV, lingue scelte |
| UHD | ISO o MKV con HEVC | **Ricomprimi video**, che conserva la gamma dinamica |
| Selezionare le lingue | MKV con qualsiasi codec | **Mantieni video** e filtrare le tracce |

**Dalla regola alla prima prova: MKV H.265 con l’audio nella tua lingua**

1. In **Profilo di conversione** → **+ Nuova regola** assegna un nome alla regola. Seleziona solo MKV e H.265 / HEVC in ingresso. Posiziona la regola sopra eventuali regole più generiche che ammettono gli stessi file.
2. Scegli **Ricomprimi video**, attiva **Modalità percettiva** e imposta schermo e distanza di visione. In Audio scegli **Filtra per lingua** e la tua lingua. Configura i sottotitoli separatamente. Premi **Salva regola**.
3. In **File** aggiorna l’elenco, apri un MKV corrispondente e controlla il nome della regola. Con **Prova impostazioni** confronta una scena in movimento. Verifica dettagli e dimensioni, elabora il singolo file e controlla le tracce audio in uscita prima di attivare la modalità automatica.

Per un MKV HEVC completo, se nessun valore soddisfa qualità e risparmio ma il filtro elimina una traccia audio, il video originale viene copiato con le tracce selezionate. Il risultato viene salvato solo se più piccolo. Se non c’è audio da togliere, il file viene saltato. Per i titoli ISO vale la sezione sulle immagini disco.

| Obiettivo | Operazione | Qualità e dimensioni |
| --- | --- | --- |
| Adattare allo schermo | **Converti video** / **Ricomprimi video** | **Modalità percettiva** sceglie la qualità e disattiva il controllo di qualità e il limite di compressione. |
| Scegliere la qualità | **Converti video** / **Ricomprimi video** | Preimpostazione automatica o valore manuale, con un eventuale obiettivo di compressione compatibile. |
| Ridurre il bitrate video del 25% | **Converti video** / **Ricomprimi video** | Disattiva la modalità percettiva, scegli la riduzione del bitrate e inserisci 25. Disattiva la modalità di qualità per usare solo questo obiettivo. |
| Rimuovere tracce senza ricodificare | **Mantieni video** | Scegli contenitore e lingue. I parametri di qualità e bitrate non si applicano. |

Le opzioni disponibili dipendono da GPU, codec e profondità di colore. Puoi abbinare la qualità manuale a un obiettivo solo se la GPU supporta questa combinazione.

**Risoluzione di output** è disponibile in **Converti video**. **Originale** mantiene le dimensioni, mentre i limiti come 1080p rispettano le proporzioni. Ridurre la risoluzione di un video HDR lo converte in SDR. Per registrazioni televisive o DVD con linee orizzontali nei movimenti, attiva **Deinterlaccia** e prova un estratto.

### Tracce e contenitori

In **Audio e sottotitoli** si sceglie tra conservare tutte le tracce o **Filtra per lingua**. Il filtro usa la lingua dichiarata nel file e conserva sempre le tracce di lingua sconosciuta. Se viene esclusa la traccia audio predefinita, la sostituisce la prima traccia audio conservata con lingua identificata.

Le tracce conservate vengono copiate senza ricodifica. Il contenitore determina quali sono compatibili:

| Contenitore | Audio | Sottotitoli |
| --- | --- | --- |
| **MKV** | Quasi tutti i formati. L’audio LPCM di Blu-ray e DVD viene salvato come PCM standard, senza perdita. | Quelli di testo e quelli grafici di Blu-ray e DVD. Quelli di testo degli MP4 vengono salvati come SRT. |
| **MP4** | AAC, AC-3, E-AC-3, MP3 e ALAC | Testo MP4 |

MKV non supporta televideo, CEA-608, TTML né XSUB. Se una traccia scelta non è compatibile con il contenitore, il lavoro non prosegue e il messaggio indica quale. La soluzione è scegliere MKV o escluderne la lingua.

### Video ignorati

Un video ignorato non è un errore: l’applicazione ha verificato che non si deve o non conviene elaborarlo. In **File**, il filtro **Ignorati** mostra il motivo di ciascuno. **Attività → Ignorati** contiene solo quelli scartati dopo l’ingresso in coda, per esempio perché l’output occupa più dell’originale.

| Motivo | Cosa controllare |
| --- | --- |
| Contenitore, codec di input o gamma dinamica disattivati | **File da elaborare**, nella regola o nel profilo |
| Dimensione o bitrate di input fuori dalla condizione | I limiti di **Dimensione e bitrate di input** |
| **Ricomprimi video** non è disponibile per il codec | Usa **Converti video** per quel codec. In **Codec video di input** appare in grigio. |
| Nessuna regola corrisponde al file | **Se nessuna regola corrisponde** |
| Rispetta già il profilo di output | **Ignora i video che rispettano già il profilo** |
| Il file contiene già solo le tracce scelte | Non ci sono tracce da eliminare |
| L’output occupa di più o supera il bitrate video dell’originale | La qualità scelta è alta per quel file. Prova **Privilegia la compressione** o la modalità percettiva. |
| Nessuna impostazione raggiunge l’obiettivo di qualità riducendo la dimensione | L’originale è già molto compresso per quello schermo e quella distanza |

Per elaborare un file escluso dalle regole, modifica la regola o il profilo, premi **Aggiorna** in **File** e poi **Elabora**. Se il video è stato ignorato dopo l’ingresso in coda, il pulsante è **Riprova**.

<span id="accelerazione-gpu-e-hdr"></span>

## Usare più GPU

Con più schede, HWEncoderX converte un video su ciascuna. Non serve configurare nulla: **Accelerazione GPU** rileva e prova tutte quelle assegnate al container, anche se di produttori diversi.

**Video alla volta** compare quando c’è più di una scheda. **Automatico · Uno per GPU** usa tutte quelle abilitate. Un numero inferiore limita il carico del server. Ogni GPU converte un solo video, quindi un numero superiore a quello delle schede non aggiunge lavori.

| Stato | Significato |
| --- | --- |
| **Libera** | Attende un lavoro compatibile. |
| **Conversione in corso** | Elabora un video. |
| **Riservata** | Non riceve nuovi lavori. |
| **Non disponibile** | Non risponde o non supera la prova di codifica. |
| **Verifica…** | Le sue funzioni sono in fase di prova o è in corso una calibrazione. |

La GPU che si libera prende il lavoro più vecchio che può eseguire. Un video che richiede una scheda occupata non ferma gli altri. **Mantieni video** e l’estrazione dei titoli ISO non usano la GPU e vengono elaborati uno alla volta.

### Riservare una GPU

Riservare una scheda la lascia libera per un’altra applicazione, come un server multimediale. In **Accelerazione GPU**, spegni il suo interruttore. Se sta convertendo, termina il video in corso e non ne riceve altri.

La scheda resta riservata finché non si riaccende l’interruttore. Con tutte le schede riservate, la coda attende.

### Scegliere le GPU di un profilo

Per impostazione predefinita, ogni video usa la prima GPU libera e compatibile. Per inviare un tipo di video a schede specifiche, apri la regola o il profilo predefinito e imposta **GPU di elaborazione** su **Scegli le GPU**. Selezionane una o più.

Un esempio è inviare i video HDR alla scheda più potente e lasciare gli altri su **Automatico · Qualsiasi GPU abilitata**. I video di una regola usano solo le GPU selezionate. Se sono riservate o non rispondono, attendono.

L’opzione compare con due o più schede e non viene mostrata in **Mantieni video**.

### Se una GPU smette di rispondere

Quando una conversione non riesce, l’applicazione prova la scheda con un video generato:

- **La scheda non risponde.** Il lavoro torna in coda e prosegue su un’altra GPU compatibile. La scheda passa a **Non disponibile**, viene verificata ogni pochi minuti e torna a ricevere lavori appena risponde. Telegram avvisa di entrambi i cambiamenti se **Problemi** è attivo.
- **La scheda funziona.** Il problema è nel file o nelle impostazioni. Se l’errore si verifica durante la preparazione della conversione, si prova un altro percorso compatibile e, se nessuno funziona, il video passa in **Problemi**. Se si verifica durante la conversione, il video passa direttamente in **Problemi**.

Uno stesso lavoro torna in coda per questo motivo al massimo due volte.

### Aggiungere o rimuovere schede

Quando cambiano le schede del server, assegnale anche al container:

- **ProxMenux.** Apri **Gestisci le applicazioni OCI installate**, scegli HWEncoderX e **Modifica risorse, rete, percorsi e GPU**. In **Accelerazione**, seleziona l’opzione adatta. Poi usa **Verifica e applica** e conferma. Nella stessa schermata, **Core CPU** e **RAM in MiB** permettono di dare più risorse a un container con più GPU.
- **Docker Compose.** Per cambiare GPU, modifica `compose.yaml` ed esegui `docker compose up -d`.

## Coda dei lavori

La coda contiene i video da elaborare e li distribuisce tra le GPU. Si controlla da **Attività**, che divide i lavori in **Attivi**, **Completati**, **Problemi** e **Ignorati**.

### Aggiungere video

| Metodo | Quando conviene |
| --- | --- |
| **File → Elabora** | Per un video specifico |
| **Scansiona cartella** | Per aggiungere in una volta tutto ciò che corrisponde alle regole |
| **Modalità automatica** | Per elaborare i nuovi video senza intervenire. Cerca ogni 30 secondi. |

**Scansiona cartella** apre una finestra di conferma con la cartella, il numero di file e i profili che verranno applicati. **Aggiungi alla coda** avvia la scansione. I video già presenti nella cronologia non vengono ripetuti.

Un file in fase di copia viene aggiunto dopo 30 secondi senza modifiche. Disattivare la modalità automatica interrompe la ricerca, mentre i lavori già in coda proseguono.

### Sospendere, annullare e riprovare

- **Metti in pausa la coda.** I video in corso terminano e non ne inizia nessun altro. La pausa resta attiva dopo un riavvio. **Riprendi coda** fa ripartire i lavori. I confronti di **Prova impostazioni** vengono generati anche con la coda in pausa.
- **Annulla in coda.** Rimuove tutti i lavori in attesa, previa conferma. Quelli in corso proseguono. Per fermarne uno, usa **Annulla** nella sua riga.
- **Riprova i lavori non riusciti.** In **Problemi**, aggiunge di nuovo i lavori con errori o interrotti il cui originale non è cambiato.
- **Rimetti in coda.** In **Problemi**, recupera i lavori annullati il cui originale non è cambiato.

### Lavori in attesa

Quando un lavoro non può iniziare, **Attività** mostra l’avviso **La coda è in attesa.** oppure, se sono in corso altre conversioni, **Ci sono video in attesa.** Sotto compare il motivo del primo lavoro che non può iniziare: manca spazio, le GPU sono riservate o non rispondono, oppure la scheda non ha memoria libera. Gli altri proseguono.

Se la cartella di input è vuota o non è disponibile, o se quella di output non risponde, attende l’intera coda. In tutti i casi, i lavori iniziano da soli quando il motivo scompare.

### Spazio libero

Prima di iniziare, ogni lavoro controlla lo spazio della cartella di output:

| Lavoro | Spazio libero approssimativo |
| --- | --- |
| Conversione normale | 1,2 volte la dimensione dell’originale |
| HEVC in MKV che conserva HDR10, HDR10+ o Dolby Vision | 3,5 volte la dimensione dell’originale |
| Titolo di una ISO | La dimensione del titolo, oltre a quanto indicato sopra |

La modalità percettiva richiede anche spazio temporaneo in `/tmp`, nel disco del container: circa 3 GB per analisi e fino a 5 GB per i video 4K a 50 o 60 fotogrammi al secondo. Le analisi si eseguono una alla volta, quindi questa quantità non aumenta con il numero di GPU. Il disco da 8 GB proposto da ProxMenux tiene conto di questo uso.

Se manca spazio, il lavoro attende. Fallisce solo quando richiede più spazio di quanto ne abbia l’intero disco di output.

### Riavvii e interruzioni di corrente

I lavori in attesa restano in coda dopo il riavvio del container o un’interruzione di corrente. Ciò che accade a quelli in corso dipende dalla modalità:

| Modalità automatica | Conversione interrotta |
| --- | --- |
| Attiva | Torna in coda e ricomincia da capo, al massimo due volte |
| Disattivata | Passa in **Problemi**, dove si può usare **Riprova i lavori non riusciti** |

I file incompleti vengono eliminati all’avvio. Un risultato salvato prima dell’interruzione vale come completato. I campioni di **Prova impostazioni** non vengono ripresi.

### Controlli prima del salvataggio

Un risultato compare nella cartella di output solo quando è completo. Prima si verifica che:

- la durata, la fine del video e il numero di fotogrammi corrispondano all’originale;
- siano presenti tutte le tracce scelte;
- siano conservati i metadati HDR, se il profilo lo richiede;
- l’originale non sia cambiato durante la conversione.

I file esistenti non vengono mai sovrascritti, neanche su dischi exFAT o condivisioni di rete senza hard link.

## Qualità e dimensioni

L’obiettivo è ridurre la dimensione senza una perdita visibile. Ci sono tre modi per scegliere la qualità, in ordine crescente di controllo:

| Metodo | Cosa fa |
| --- | --- |
| **Modalità percettiva** | Misura alcune scene di ogni video e cerca l’impostazione adatta allo schermo indicato |
| **Automatico** | Applica un’impostazione di partenza in base a GPU, codec e risoluzione. **Standard** bilancia qualità e dimensione, **Privilegia la qualità** conserva più dettaglio e **Privilegia la compressione** riduce di più. |
| **Manuale · Controllo della qualità** | Permette di scegliere il valore dell’encoder. Lo stesso numero ha effetti diversi su Intel, NVIDIA e AMD. |

Il risparmio dipende dall’originale, dalla sua compressione precedente, dalla GPU e dalle tracce conservate. Un video indipendente il cui risultato occupa più dell’originale, o aumenta il bitrate video, viene ignorato.

### Codec di output

**Codec di output** offre tre formati per convertire un video:

| Codec | Quando sceglierlo | GPU necessaria |
| --- | --- | --- |
| H.264 | Per lettori e televisori meno recenti | Intel, AMD o NVIDIA con encoder H.264 |
| HEVC (H.265) | Equilibrio tra dimensione e compatibilità. È l’unico che conserva l’HDR. | Intel, AMD o NVIDIA con encoder HEVC |
| AV1 | Compressione maggiore, con una GPU e un lettore recenti. Non conserva l’HDR: un originale HDR va convertito in SDR. | Intel Arc o Core Ultra · NVIDIA RTX 40 o successiva · AMD Radeon RX 7000 o successiva, e grafica integrata come la Radeon 780M |

HWEncoderX verifica ogni codec con una prova reale e non usa mai la CPU in sostituzione. Se la GPU non può creare un formato, l’opzione è disattivata. Molte GPU riproducono AV1 ma non possono crearlo. **Ricomprimi video** conserva il codec dell’originale ed è disponibile per H.264, HEVC e AV1, se la GPU può crearli. Con un altro codec, la regola non si applica a quel video e si usa la successiva. Se nessuna lo accetta, viene ignorato. Per elaborarlo, usa **Converti video**. **Accelerazione GPU** indica **Testato** o **Non disponibile** per ogni codec.

Le GPU del banco di prova non creano AV1. Prima di convertire una raccolta in questo formato, controlla la dimensione e l’immagine di una scena con **Prova impostazioni**.

### Confronto

**Prova impostazioni** permette di vedere l’effetto di un profilo su una scena prima di elaborare il video. Il video deve durare almeno 3 secondi e serve una GPU non riservata.

1. In **File**, apri un video e premi **Prova impostazioni**. La finestra si apre con le impostazioni della regola corrispondente o con quelle del profilo predefinito. **Ricomincia da zero** le azzera e **Torna alle impostazioni salvate** le ripristina. Con una regola **Mantieni video**, occorre scegliere l’operazione.
2. Scegli la **Scena** e una durata da 3 a 45 secondi. Le scene scure, con grana o con molto movimento sono le più impegnative.
3. Premi **Genera confronto**. L’originale e il risultato vengono mostrati sullo stesso estratto, senza audio.
4. Se il risultato convince, **Elabora** converte il video completo con quelle impostazioni. Per provarne altre, apri **Configura il profilo di output** e genera un nuovo confronto. Se il campione occupa di più o non raggiunge l’obiettivo di qualità, **Modifica impostazioni** apre quella stessa sezione.

Il risparmio mostrato si riferisce a quella scena e può variare nel video completo. I campioni sono temporanei e non contano nel risparmio totale.

### Modalità percettiva

La modalità percettiva risponde a una domanda: quanto si può comprimere questo video senza che si noti su un certo schermo e a una certa distanza. Confronta tramite VMAF alcune scene dell’originale con diverse versioni compresse e sceglie la più piccola che rispetta i limiti di qualità.

Attivala nella regola e indica lo **Schermo di destinazione**. Finché è attiva, sceglie da sola la qualità e sostituisce gli obiettivi di compressione.

La pagina [Modalità percettiva](modo-perceptual.md) permette di calcolare la distanza, mostra i limiti e spiega cosa succede quando nessuna impostazione li rispetta.

### Obiettivi di compressione

**Obiettivo di compressione (facoltativo)** stabilisce un limite quando la dimensione conta più della qualità:

- **Riduzione del bitrate video (%).** Il 25% su un video da 20 Mbps stabilisce un obiettivo di 15 Mbps.
- **Bitrate medio obiettivo (Mbps).** Fissa il bitrate del video.
- **Dimensione totale obiettivo (GB).** Include il video, le tracce conservate e il contenitore.

Il risultato indica se l’obiettivo è stato raggiunto.

### HDR e Dolby Vision

**Colore e gamma dinamica** decide se conservare l’HDR dell’originale o convertirlo in SDR per gli schermi che non lo supportano.

| Originale | Conservazione in conversione o ricompressione | Altre opzioni |
| --- | --- | --- |
| HDR10 e HLG | Con HEVC a 10 bit e risoluzione originale | Convertire in SDR |
| HDR10+ e Dolby Vision 8.1 | Con HEVC a 10 bit, MKV e risoluzione originale | Convertire in SDR o lasciare solo HDR10 |
| Dolby Vision 5 e profili 8 diversi dall’8.1, come l’8.4 | Non disponibile | Convertire in SDR o **Mantieni video** |
| Dolby Vision 7 e altri profili | Non disponibile | **Mantieni video** |

Ogni GPU viene provata separatamente e le opzioni dipendono dalle prove superate. **Accelerazione GPU → Compatibilità e diagnostica** mostra il dettaglio.

## Immagini ISO

Un’immagine ISO di Blu-ray o UHD contiene diversi titoli: il film, gli episodi di una serie o i contenuti extra. HWEncoderX estrae quelli scelti e li elabora come video indipendenti.

!!! note "Nota"
    **HWEncoderX** supporta solo immagini ISO non cifrate. Non decifra i dischi né rimuove le protezioni anticopia.

1. Nella regola o nel profilo, attiva **ISO** tra i contenitori di input e seleziona il codec dei titoli. Un UHD usa di solito HEVC e un Blu-ray H.264.
2. Copia la ISO nella cartella di input. In **File**, fai clic sul suo nome per aprire la finestra **Analizza ISO**. Il pulsante **Elabora** dell’elenco aggiunge direttamente i titoli suggeriti.
3. Controlla i titoli suggeriti, con durata, tracce audio e sottotitoli. **Mostra tutti i titoli** visualizza anche gli altri.
4. Premi **Elabora in base al profilo**.

La scansione e la modalità automatica aggiungono i titoli suggeriti il cui codec è attivo.

Il risultato di una ISO viene salvato ogni volta che supera i controlli, anche se occupa più dell’originale o non raggiunge l’obiettivo di qualità. Il lavoro mostra l’avviso corrispondente. Per copiare il video senza ricodifica, usa **Mantieni video**.

<span id="identificazione-dellepisodio"></span>

### Identificazione degli episodi

Nel disco di una serie, l’ordine dei titoli può differire dall’ordine di trasmissione. Per associarli, l’applicazione usa il nome del disco, TMDB, le scritte presenti nel video stesso e, se esiste, un indice dell’edizione salvato in `/config/disc-index/`.

Gli episodi identificati vengono organizzati per serie e stagione. La cartella della stagione mantiene il nome spagnolo, `Temporada`:

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Senza una corrispondenza sicura, il titolo resta in attesa in **Elaborati**. Apri la sua scheda e conferma l’episodio.

## Catalogo e metadati

Il catalogo aggiunge titolo, descrizione e locandina a ogni risultato e può ordinare la cartella di output per un server multimediale. I dati provengono da TMDB. Le immagini ufficiali includono l’accesso, senza bisogno di un account o di una chiave propria. **Verifica connessione**, in **Impostazioni → Catalogo e metadati**, conferma che funziona.

**Identificazione dei video dopo la conversione** offre due opzioni. Dopo aver scelto, premi **Salva impostazioni**:

- **Automatica · Titolo e anno esatti.** È l’opzione predefinita. Se la corrispondenza è sicura, organizza il risultato e ne salva la scheda. I casi dubbi restano da verificare.
- **Verifica in Elaborati.** Ogni identificazione viene confermata a mano, tranne i titoli di una ISO riconosciuti con certezza e i video che hanno già un file NFO.

Per identificare un video, aprilo in **Elaborati**, cerca il titolo e controlla l’anno. Per una serie, indica anche la stagione e l’episodio. Con la scheda confermata:

- **Esporta metadati** crea il file NFO e le immagini accanto al video.
- **Organizza output** colloca inoltre il video nella cartella del suo film o della sua serie.

I file NFO e le immagini già presenti si conservano. **Aggiorna metadati** ripete la ricerca dei video in attesa.

HWEncoderX usa l’API di TMDB, ma non è certificato né sponsorizzato da TMDB.

<span id="assistenza-con-ia"></span>

### Assistenza IA

L’IA è facoltativa e aiuta con i nomi di file difficili: propone un titolo e un anno da cercare in TMDB, che fornisce la scheda. Si usa per identificare una ISO, se la ricerca normale non riesce, e nelle ricerche manuali: in **Elaborati**, apri il video, espandi **Identifica o cambia scheda** e premi **Assistenza IA**. L’identificazione automatica degli altri video non la utilizza.

1. In **Impostazioni** → **Catalogo e metadati** apri **Configura provider IA**. Per Gemini crea una chiave in [Google AI Studio](https://aistudio.google.com/apikey), incollala in **Chiave API** e usa `https://generativelanguage.googleapis.com/v1beta/openai` come URL. HWEncoderX aggiunge i percorsi dei modelli e di Chat Completions.
2. Premi **Aggiorna modelli** e scegli un modello di testo accessibile con la tua chiave. Se il fornitore non restituisce l’elenco, scegli **Inserisci il modello manualmente** e inserisci l’ID esatto indicato dal fornitore.
3. Premi **Salva provider** e poi **Verifica IA**. Se la prova fallisce, verifica URL di base, chiave e accesso al modello. Se riesce, attiva **Assistenza IA** e premi **Salva impostazioni**.
4. In **Elaborati** apri un video dal nome difficile da interpretare, espandi **Identifica o cambia scheda** e premi **Assistenza IA**. La ricerca mostra il titolo proposto e le eventuali corrispondenze TMDB. Verifica l’anno prima di scegliere la scheda.

Puoi usare anche un altro fornitore HTTPS compatibile con Chat Completions. Se il pulsante di assistenza manca nei video elaborati, verifica la configurazione di TMDB e salva l’attivazione dell’assistente.

Ogni richiesta invia al provider il nome del file. Il video non esce dal server.

### Telegram

Le notifiche permettono di seguire la coda senza aprire l’applicazione.

**Crea il bot e scegli dove ricevere le notifiche**

1. In Telegram apri [@BotFather](https://t.me/BotFather), invia `/newbot` e scegli un nome e un nome utente per il bot. Conserva il token fornito da BotFather per HWEncoderX.
2. **Chat privata:** apri il nuovo bot e invia `/start`. **Canale:** aggiungi il bot come amministratore con il permesso di pubblicare e pubblica un nuovo messaggio nel canale. Per un canale pubblico puoi inserire direttamente il nome utente, ad esempio `@mio_canale`, in HWEncoderX.

Per ottenere l’ID numerico di una chat privata o di un canale, esegui questo blocco in un terminale con Python 3 e inserisci il token quando richiesto. Individua il nome della destinazione e copia il numero con l’eventuale segno meno. Se manca, invia un nuovo messaggio a quella destinazione e ripeti il comando. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

```bash
--8<-- "telegram-chat-id.sh"
```

**Collega HWEncoderX e verifica la consegna**

1. In **Impostazioni → Notifiche di Telegram**, apri **Configura bot e notifiche**.
2. Inserisci il **Token del bot** e l’**ID della chat o del canale**.
3. Seleziona le notifiche: **Completati**, **Problemi** e **Identificazione in attesa**.
4. Attiva le notifiche, premi **Salva Telegram** e poi **Invia messaggio di prova**.

Controlla che il messaggio di prova arrivi alla destinazione scelta. In caso contrario verifica l’ID e assicurati di aver avviato la chat privata o autorizzato il bot a pubblicare nel canale.

La notifica di un video completato include i formati, la GPU, la dimensione e il risparmio. Un gruppo di titoli della stessa ISO genera un unico riepilogo. **Problemi** include anche i video ignorati dopo l’ingresso in coda e avvisa quando una GPU smette di rispondere e quando si ripristina. Le notifiche vengono inviate in spagnolo. Il messaggio di benvenuto e quello di prova usano la lingua dell’interfaccia.

Il messaggio di benvenuto contiene il logo di HWEncoderX, che si può usare come foto del bot in @BotFather.

## Lingue

Il selettore nell’angolo in alto a destra cambia la lingua dell’interfaccia, delle date e delle schede del catalogo. La scelta viene salvata in ogni browser. Alla prima visita si usa la prima lingua del browser supportata o, se non ce n’è nessuna, l’inglese.

Le lingue disponibili sono spagnolo, inglese, tedesco, francese, italiano, portoghese, slovacco e svedese.

### Cosa cambia quando si seleziona una lingua

- **Interfaccia.** Cambiano i menu e i messaggi. I nomi di file, regole e dispositivi restano invariati, così come alcuni messaggi tecnici di strumenti esterni.
- **Elaborati.** Le schede di TMDB vengono mostrate nella lingua scelta. Se manca la traduzione, compaiono il titolo originale o i dati disponibili.
- **Nuovi lavori.** Le schede vengono salvate nella lingua del browser che aggiunge il lavoro. La modalità automatica usa la lingua con cui è stata attivata.
- **File esistenti.** I percorsi, gli NFO e le locandine salvati non cambiano.
- **Audio e sottotitoli.** Dipendono da ogni regola, non dalla lingua dell’interfaccia.

## Aggiornare HWEncoderX

L’aggiornamento sostituisce l’applicazione e conserva la configurazione, la coda, gli account e i video. Durante l’aggiornamento il container si ferma: premi prima **Metti in pausa la coda** e attendi che terminino i video in corso. Dopo, **Riprendi coda** prosegue con gli altri. Per tornare a un’immagine precedente, occorre ripristinare il backup di `/config` creato prima dell’aggiornamento.

**Con ProxMenux**

1. In **OCI manager Apps (Technology Preview)**, apri **Gestisci le applicazioni OCI installate** e scegli HWEncoderX.
2. Seleziona **Aggiorna l’immagine mantenendo la configurazione salvata** e conferma.

ProxMenux crea un backup, sostituisce il sistema del container e verifica che l’applicazione si avvii. In caso di errore, ripristina la versione precedente. Gli aggiornamenti compaiono anche in ProxMenux Monitor.

**Con Docker Compose**

Salva una copia di `data/config` ed esegui nella directory del progetto:

```bash
docker compose pull
docker compose up -d
```

<span id="passare-a-hwencoderx-40"></span>

### Dalla versione 3

La versione 4 è un’applicazione diversa, con interfaccia web e configurazione propria. Si installa a parte, quindi la versione 3 resta disponibile se si vuole tornare indietro.

1. Annota le cartelle usate dalla versione 3 e conserva il suo file Compose o il comando di avvio. Quando termina il video in corso, ferma il container.
2. Segui [Configurare il server](#configurare-il-server) in una nuova directory. Usa gli stessi originali e una cartella di output esterna a quella di input. Se la versione 3 salvava i file `_HEVC` accanto agli originali, spostali fuori dall’input perché non vengano elaborati di nuovo.
3. Ricrea le regole in **Profilo di conversione** e configura Telegram in **Impostazioni**. Prova un video prima di attivare la **Modalità automatica**.

Per tornare alla versione 3, ferma il container della versione 4 e avvia quello precedente. Per restare alla versione 3, fissa l’immagine `macrimi/hwencoderx:3.0`.

### Da un’immagine 4.0 precedente

Aggiorna come per qualsiasi altra versione. Se l’installazione usa la variabile `HWENCODERX_TOKEN`, sostituiscila prima con `HWENCODERX_ADMIN_PASSWORD` e una password di almeno 8 caratteri. Gli account di `/config/admins.json` si conservano.

## Risoluzione dei problemi

Gli errori si consultano in **Attività → Problemi**. **Vedi dettagli** mostra il messaggio completo quando è lungo.

### Accesso e cartelle

| Messaggio o sintomo | Soluzione |
| --- | --- |
| Nome utente o password errati | Alla prima installazione, usa `admin` e la password iniziale. Se esistono account in `/config`, la password iniziale non ha effetto. |
| Troppi tentativi. Attendi prima di riprovare | Attendi da 1 a 15 minuti, in base ai tentativi. |
| La password è corretta, ma viene richiesto di nuovo l’accesso | Con `HWENCODERX_SECURE_COOKIES=1` si può accedere solo tramite HTTPS. |
| La cartella di input non è disponibile, o risulta vuota | Controlla il montaggio del NAS e i [permessi](#permessi-delle-cartelle). Poi premi **Aggiorna**. |
| File recente: attendi almeno 30 secondi dall’ultima scrittura | Il file è in fase di copia. Attendi che termini. |
| Impossibile analizzare | Controlla che il file si riproduca e che l’applicazione possa leggerlo. L’analisi si ripete quando il file cambia o quando è passata un’ora dall’errore. A quel punto, premi **Aggiorna** in **File**. |

### Coda in attesa

| Messaggio | Soluzione |
| --- | --- |
| La cartella di input è vuota o non è disponibile | Controlla il montaggio del NAS e i [permessi](#permessi-delle-cartelle). La coda riprende da sola quando la cartella mostra di nuovo gli originali. |
| La cartella di output non è disponibile | Controlla il montaggio dell’output. La coda riprende da sola quando la cartella risponde. |
| Spazio insufficiente nella cartella di output | Libera [spazio](#spazio-libero). Il messaggio indica quanto ne serve. |
| Spazio libero insufficiente per l’analisi percettiva | Libera spazio sul disco del container o ingrandiscilo. |
| Tutte le GPU sono riservate, o lo sono quelle compatibili con il lavoro | Accendi l’interruttore di una scheda in **Accelerazione GPU**. Per usarne un’altra, cambia **GPU di elaborazione** nella regola e [rimetti il video in coda](#regole-di-conversione). |
| Le GPU scelte per il lavoro non vengono rilevate | La scheda indicata nella regola non è nel container. [Assegnala](#aggiungere-o-rimuovere-schede), oppure scegline un’altra nella regola e [rimetti il video in coda](#regole-di-conversione). |
| La GPU non risponde. Viene verificata ogni pochi minuti | Se non si ripristina, controlla il driver sul server e riavvia il container. |
| La GPU non ha memoria libera sufficiente per il lavoro | Un’altra applicazione occupa la memoria della scheda. Il lavoro inizia quando si libera. |

### Conversioni con errori

| Messaggio | Soluzione |
| --- | --- |
| Per elaborare i video è necessaria una GPU compatibile | Controlla che la scheda sia assegnata al container e usa **Verifica GPU**. |
| Nessuna GPU supera la prova del percorso video completo | La scheda non supporta quella combinazione di formato, filtri e codec. Prova un altro codec di output o elimina i filtri. |
| Nessuna traccia audio corrisponde alle lingue selezionate | Aggiungi nella regola una delle lingue del file. |
| MKV non supporta i sottotitoli della traccia… | Escludi quella lingua dei sottotitoli nella regola. |
| MP4: la traccia audio… non è abilitata | Scegli **MKV** come contenitore. |
| L’originale è cambiato dopo l’aggiunta alla coda | Aggiungi di nuovo il file quando smette di cambiare. |
| Il video di output è incompleto | Controlla che l’originale si riproduca fino alla fine e riprova. |
| L’output esiste già. Non verrà sovrascritto | Nell’output c’è un altro file con quel nome. Spostalo o rinominalo. |
| Il lavoro richiede … liberi e la cartella di output ha … in totale | Usa un disco più grande per `/output`. |
| Per conservare l’HDR occorrono HEVC/H.265, 10 bit o MKV | Adatta il formato di output secondo [HDR e Dolby Vision](#hdr-e-dolby-vision). |
| L’immagine è cifrata | Usa una ISO non cifrata. |
| Un titolo selezionato usa un codec disattivato per le ISO | Seleziona quel codec di input nella regola che accetta le ISO. |
| Interrotto dal riavvio; puoi riprovare | Usa **Riprova i lavori non riusciti**. |

### Catalogo

| Sintomo | Soluzione |
| --- | --- |
| Un film è ancora in attesa di identificazione | Conferma il titolo e l’anno in **Elaborati**. Per una serie, anche la stagione e l’episodio. |
| La scheda compare in un’altra lingua | Attendi il caricamento della traduzione. TMDB potrebbe non averla. |

## Ulteriori informazioni

- [Modalità percettiva](modo-perceptual.md): distanza, limiti e misurazioni.
- [Verifica delle GPU](validacion-perfiles-gpu.md): risultati con tre schede.
- [Riferimento tecnico](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) (in inglese): variabili, distribuzione e sviluppo.
