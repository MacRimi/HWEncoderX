# HWEncoderX · Användar- och administratörsguide

HWEncoderX konverterar videor och ISO-avbildningar från Blu-ray och UHD med serverns GPU. Originalen läses från en mapp, varje resultat kontrolleras och sparas sedan i en annan. Originalen ändras aldrig och tas aldrig bort.

Guiden följer arbetsgången: installera programmet, konvertera den första videon, skapa regler och låt kön arbeta med en eller flera GPU:er. Hjälp med ett visst meddelande finns under [Felsökning](#felsökning).

## Konfigurera servern

När du är klar med det här avsnittet svarar programmet på port 8098, läser originalen och kan spara resultaten. Det finns två sätt att installera det:

- **I Proxmox VE 9.1 eller senare**, från katalogen i [OCI manager Apps i ProxMenux](#proxmenux-oci-manager-apps). En LXC-container skapas och Docker behövs inte.
- **På en Linux-server (amd64) med Docker**, med [Docker Compose](#docker-compose).

I båda fallen används tre mappar:

| Innehåll | Sökväg i containern | Åtkomst |
| --- | --- | --- |
| Original | `/input` | Endast läsning |
| Resultat | `/output` | Läsning och skrivning |
| Konfiguration, kö, konton och omslag | `/config` | Läsning och skrivning |

Indata och utdata måste vara separata mappar: ingen av dem får ligga i den andra. Mappen `/config` finns kvar vid uppdateringar och bör ingå i säkerhetskopiorna.

Gränssnittet fungerar utan GPU. Du kan bläddra bland filer, ändra inställningar och använda åtgärden **Behåll video**. För att konvertera eller komprimera om krävs en GPU med stöd för Intel Quick Sync, NVIDIA NVENC eller VAAPI.

### ProxMenux OCI manager Apps

HWEncoderX är ett av programmen i katalogen. Guiden föreslår alla värden och frågar bara efter mappar, nätverk och GPU.

**Innan du börjar**

- Mappen med videorna måste vara åtkomlig på Proxmox-noden. Om den ligger på en NAS monterar du först den delade mappen på noden.
- För NVIDIA-kort installerar du drivrutinen och NVIDIA Container Toolkit på noden. [NVIDIA-installationen i ProxMenux](https://proxmenux.com/sv/docs/oci-manager/hardware/) ordnar båda.

**Installation**

1. Öppna **OCI manager Apps (Technology Preview)** i ProxMenux-menyn och välj **Sök applikationer**. Skriv `HWEncoderX` och välj programmet. Det finns även under **Alla applikationer** i kategorin **Media och streaming**. Om det inte visas använder du **Uppdatera katalogen**.
2. Välj **Installera med standardinställningar**.
3. Svara på guidens frågor:

    | Fråga | Vad du anger |
    | --- | --- |
    | **Lagring för behållaren och dess data** | Den Proxmox-lagring där containern skapas. Visas bara om det finns flera. |
    | **Värd väg för /input** | Nodens mapp med originalen. Förslaget är `/mnt/oci-shared/hwencoderx/input`. Den monteras skrivskyddad. |
    | **Var att lagra /output** | **Containervolym (ingår i backuper)** skapar en disk på 128 GB vars storlek du kan ändra. **Värdkatalog (ingår inte i Proxmox säkerhetskopior)** sparar resultaten i en mapp på noden, till exempel den på din NAS. |
    | IPv4-adress | DHCP eller en fast adress. |
    | **GPU för videobearbetning** | De kort som containern får, enligt nästa tabell. |
    | **Börja med Proxmox** och **Börja när du är färdig** | Om containern ska starta med noden och när installationen är klar. |
    | Watchdog | Om ProxMenux ska starta om programmet när det slutar fungera. |

4. Godkänn om guiden erbjuder sig att ge åtkomst till utdatamappen. Om den varnar för att HWEncoderX inte kan läsa originalen antecknar du sökvägen och ställer in [mappbehörigheterna](#mappbehörigheter).
5. Kontrollera **Sammanfattning av installationen** och bekräfta.

När installationen är klar visas programmets adress, användaren `admin` och dess slumpade **Lösenord**. Spara det till den [första inloggningen](#administratörer).

**Vilken GPU du ska välja**

Guiden visar bara de alternativ som noden klarar och föreslår det mest omfattande.

| Alternativ | Kort som containern får |
| --- | --- |
| **Intel Quick Sync / AMD VA-API** | Alla från Intel och AMD |
| **NVIDIA NVENC** | Alla NVIDIA-kort i noden |
| **Intel / AMD + NVIDIA** | Samtliga ovanstående |
| **Endast webbgränssnitt (utan GPU)** | Inga. Du kan lägga till kort senare. |

Om ett NVIDIA-kort ska vara ledigt för ett annat program [reserverar du det i HWEncoderX](#reservera-en-gpu).

Med **Installera med avancerade inställningar** kan du även välja det första lösenordet, antalet kärnor, minnet, diskarnas storlek, nätverket och vilka Intel- eller AMD-kort som tilldelas. Som standard skapas en oprivilegierad container med 2 kärnor, 2 GB minne, en systemdisk på 8 GB och en volym på 8 GB för `/config`.

Samma program kan installeras från fliken **Menux** i ProxMenux Monitor.

### Docker Compose

Avbildningen publiceras på [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) som `macrimi/hwencoderx:latest` och i [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) som `ghcr.io/macrimi/hwencoderx:latest`. Den är identisk i båda registren.

**Förbered installationsmappen**

```bash
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

Kommandot sparar det första lösenordet för `admin` i `.env`. I samma fil kan du ange sökvägar och grupp-ID:n för servern. Om du byter utdatamapp måste användare 10001 ha skrivrättigheter där.

| Variabel | Värde |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Första lösenordet för `admin`, mellan 8 och 256 tecken |
| `BIND_ADDRESS` | Serverns IP-adress i det lokala nätverket. Med `127.0.0.1` går det bara att ansluta från själva servern. |
| `INPUT_PATH`, `OUTPUT_PATH` | Mapparna för originalen och resultaten |
| `MEDIA_GID` | Numerisk grupp som kan läsa originalen |
| `RENDER_GID`, `VIDEO_GID` | Numeriska grupper för Intel- och AMD-enheterna, som du får fram med `stat -c '%n %g' /dev/dri/*` |

För att använda dina befintliga videomappar, lägg till dessa rader i `.env` och ange dina egna sökvägar.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

Välj fliken för din maskinvara och kopiera hela exemplet till en fil med namnet `compose.yaml` i samma mapp som `.env`.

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

=== "Endast webbgränssnitt (utan GPU)"

    ```yaml
    --8<-- "web.yaml"
    ```

NVIDIA kräver drivrutinen, NVIDIA Container Toolkit och dess CDI-specifikation på servern. Compose begränsar programmet till 2 kärnor och 2 GB minne. Med flera GPU:er höjer du `HWENCODERX_CPUS` och `HWENCODERX_MEMORY`.

**Hämta avbildningen och starta programmet**

```bash
docker compose pull
docker compose up -d
```

### Mappbehörigheter

HWEncoderX körs som en oprivilegierad användare som måste kunna läsa originalen och skriva till utdatamappen. Användarens nummer beror på installationen:

| Installation | Användare sedd från servern |
| --- | --- |
| Docker | `10001` |
| ProxMenux, oprivilegierad container | `110001` |

I en oprivilegierad container lägger Proxmox till 100000 till varje användares nummer. Därför är programmets användare 10001 samma som nodens användare 110001.

ACL-regler ger den användaren åtkomst utan att ändra ägaren eller andras behörigheter. Byt ut sökvägarna och kör kommandona på Proxmox-noden. Om `setfacl` saknas installerar du paketet `acl`.

```bash
# Läsa originalen
setfacl -R -m u:110001:rX /mnt/videos
setfacl -R -d -m u:110001:rX /mnt/videos

# Läsa och skriva utdata
setfacl -R -m u:110001:rwX /mnt/konverterade
setfacl -R -d -m u:110001:rwX /mnt/konverterade
```

Den andra raden i varje par ger samma behörighet till filer som läggs till senare. Med Docker använder du `10001` i stället för `110001`.

Tänk på följande fall:

- **Överordnade mappar.** Användaren måste kunna passera alla mappar i sökvägen. Om någon av dem är stängd kör du `setfacl -m u:110001:x` på den mappen.
- **Delade mappar via CIFS/SMB.** Behörigheterna bestäms när mappen monteras, med alternativen `uid=110001,gid=110001` eller med `file_mode` och `dir_mode`.
- **Delade mappar via NFS.** Behörigheterna tilldelas på NAS:en.
- **ZFS.** Datamängden behöver `acltype=posixacl`.

De mappar som ProxMenux skapar under installationen har rätt ägare.

### Administratörer

Öppna `http://` följt av serverns adress och port `8098`. Logga in som `admin` med det första lösenordet.

I **Inställningar → Administratörer**:

- Välj **Ändra lösenord** vid ditt konto. Skriv det nya lösenordet (8–256 tecken) två gånger och välj **Spara**. Alla sessioner för kontot avslutas. Logga in igen med samma användarnamn och det nya lösenordet.
- **Lägg till administratör** skapar ett nytt konto med samma behörigheter.
- **Ta bort** tar bort ett konto och avslutar dess sessioner. Knappen visas inte för det konto du är inloggad med.

Det första lösenordet används bara så länge `/config/admins.json` inte finns. Sessionen avslutas 30 minuter efter att du stängt eller dolt sidan och senast efter 12 timmar.

### Åtkomst via HTTPS

För att ansluta utanför det lokala nätverket publicerar du programmet via en omvänd proxy med HTTPS och anger `HWENCODERX_SECURE_COOKIES=1`. Med den variabeln skickar webbläsaren bara sessionen över krypterade anslutningar. Det går då inte längre att logga in direkt via `http://`.

- **ProxMenux.** Öppna **Hantera installerade OCI-program**, välj HWEncoderX, **Ändra: redigera resurser, nätverk, sökvägar och GPU** och **Variables**.
- **Docker Compose.** Lägg till variabeln i `.env` och kör `docker compose up -d` igen.

`FORWARDED_ALLOW_IPS` anger proxyns adress. Med Docker använder du den adress som containern ser: gatewayen i containerns Docker-nätverk om proxyn körs på servern, eller IP-adressen till proxyns container. Då känner programmet igen varje besökares verkliga adress när det begränsar inloggningsförsöken.

<span id="första-jobbet"></span>

## Bearbeta den första videon

Här konverterar du en enda fil och kan bedöma resultatet innan hela biblioteket bearbetas.

1. Kontrollera under **GPU-acceleration** att kortet visas som **Ledig**. **Kontrollera GPU** upprepar testerna, till exempel efter ett byte av drivrutin.
2. Gå igenom standardprofilen i **Konverteringsprofil**: kodek för utdata, kvalitet och spår. Välj **Spara profil** om du ändrar något.
3. Välj **Uppdatera** i **Filer** och öppna en video.
4. Välj **Testa inställningar** för att [jämföra en scen](#jämförelse) eller **Bearbeta** för att konvertera hela videon.
5. Följ förloppet i **Aktivitet**. När videon är färdig flyttas den till **Klara**.
6. Öppna resultatet i **Bearbetade** för att se besparingen, spåren och titeluppgifterna. Därifrån kan du ladda ned det eller välja **Bearbeta igen**.

Utdatafilens namn anger formatet, till exempel `Film_HEVC_SDR.mkv`. Om två original har samma namn, som `Film.avi` och `Film.mkv`, numreras det andra resultatet. En ny version ersätter inte heller den föregående.

Om titeln och året stämmer exakt med TMDB sparas resultatet i mappen för filmen eller serien, med namnet från [katalogen](#katalog-och-metadata).

**Nettominskning** jämför resultatens storlek med originalens. Disken får inte mer utrymme så länge båda finns kvar.

## Konverteringsregler

Med regler kan du behandla varje typ av video på sitt sätt, till exempel konvertera H.264 och lämna HEVC orört. Du skapar dem i **Konverteringsprofil** med **+ Ny regel**.

Varje fil prövas mot de aktiva reglerna uppifrån och ned och använder den första som matchar. **Om ingen regel matchar** avgör vad som händer med resten: **Använd standardprofilen** eller **Hoppa över filen**.

En regel har två delar:

1. **Filer som ska bearbetas.** Containrar och kodekar för indata, dynamiskt omfång, storlek och bithastighet. **Hoppa över videor som redan uppfyller profilen** gör att videor som redan har det valda formatet inte kodas om. Alternativet har ingen effekt med det perceptuella läget eller ett komprimeringsmål: avmarkera i så fall de kodekar som du inte vill bearbeta i **Videokodekar för indata**.
2. **Vad som ska göras med dem.** Åtgärd, utdataformat, kvalitet, spår och [GPU:er](#flera-gpuer-samtidigt).

| Åtgärd | Resultat | Exempel |
| --- | --- | --- |
| **Konvertera video** | Kodar till vald kodek och kan ändra upplösning, färg och filter | H.264 till H.265 |
| **Komprimera om video** | Kodar igen med originalets kodek och egenskaper | HEVC 4K till HEVC 4K |
| **Behåll video** | Kopierar videon utan omkodning och tillämpar valet av spår och container | Ta bort ljudspår från en MKV |

Ändringarna gäller för kommande jobb och nya försök. En video som redan ligger i kön behåller den regel och de GPU:er som gällde när den lades till. För titlarna i en ISO väljs regeln och GPU:erna när de extraheras. För att använda de nya väljer du **Avbryt köade** och sedan **Lägg tillbaka i kön** i **Problem**.

<span id="exempelregler"></span>

### Exempel på regler

| Regel | Indata | Åtgärd och utdata |
| --- | --- | --- |
| H.264 till H.265 | MKV med H.264 | **Konvertera video**, HEVC, MKV, originalupplösning |
| Blu-ray | ISO med H.264 | **Konvertera video**, HEVC, MKV, valda språk |
| UHD | ISO eller MKV med HEVC | **Komprimera om video**, som behåller det dynamiska omfånget |
| Välja språk | MKV med valfri kodek | **Behåll video** och filtrera spår |

**Från regel till första test: en H.265-MKV med ditt ljudspråk**

1. Ge regeln ett namn under **Konverteringsprofil** → **+ Ny regel**. Välj endast MKV och H.265 / HEVC som indata. Lägg regeln ovanför bredare regler som också matchar dessa filer.
2. Välj **Komprimera om video**, aktivera **Perceptuellt läge** och ange skärm och tittavstånd. Under Ljud väljer du **Filtrera efter språk** och ditt språk. Ställ in undertexter separat. Välj **Spara regel**.
3. Uppdatera listan i **Filer**, öppna en matchande MKV och kontrollera regelns namn. Välj **Testa inställningar** och jämför en scen med rörelse. Kontrollera detaljer och storlek, bearbeta den enskilda filen och kontrollera ljudspåren i resultatet innan du aktiverar automatiskt läge.

Om ingen inställning uppfyller kraven på både kvalitet och besparing för en hel HEVC-MKV, men filtret tar bort ett ljudspår, kopieras originalvideon med de valda spåren. Resultatet sparas bara om det är mindre. Finns inget ljudspår att ta bort hoppas filen över. För ISO-titlar gäller avsnittet om skivavbilder.

| Mål | Åtgärd | Kvalitet och storlek |
| --- | --- | --- |
| Anpassa till skärmen | **Konvertera video** / **Komprimera om video** | **Perceptuellt läge** väljer kvalitet och stänger av kvalitetsinställningen och komprimeringsgränsen. |
| Välja kvalitet | **Konvertera video** / **Komprimera om video** | Automatiskt förval eller manuell kvalitet, med ett kompatibelt komprimeringsmål som tillval. |
| Sänka videons bithastighet med 25 % | **Konvertera video** / **Komprimera om video** | Stäng av perceptuellt läge, välj minskad bithastighet och ange 25. Stäng av kvalitetsläget för att bara använda målet. |
| Ta bort spår utan omkodning | **Behåll video** | Välj behållare och språk. Kvalitets- och bithastighetsinställningarna används inte. |

Tillgängliga alternativ beror på GPU, kodek och färgdjup. Manuell kvalitet kan kombineras med ett komprimeringsmål om GPU:n stöder den kombinationen.

**Utdataupplösning** finns för **Konvertera video**. **Original** behåller måtten, och gränser som 1080p bevarar proportionerna. Om du sänker upplösningen på en HDR-video konverteras den till SDR. För tv-inspelningar eller dvd-skivor med vågräta linjer i rörelser aktiverar du **Avfläta** och testar ett klipp.

<span id="spår-och-behållare"></span>

### Spår och containrar

Under **Ljud och undertexter** väljer du mellan att behålla alla spår och **Filtrera efter språk**. Filtret utgår från språket som anges i filen och behåller alltid spår utan känt språk. Om standardljudet utesluts ersätts det av det första behållna ljudspåret med identifierat språk.

De behållna spåren kopieras utan omkodning. Containern avgör vilka som får plats:

| Container | Ljud | Undertexter |
| --- | --- | --- |
| **MKV** | Nästan alla format. LPCM-ljud från Blu-ray och dvd sparas som vanlig PCM utan förlust. | Textbaserade samt grafiska från Blu-ray och dvd. Textundertexter från MP4 sparas som SRT. |
| **MP4** | AAC, AC-3, E-AC-3, MP3 och ALAC | MP4-text |

MKV stöder inte text-tv, CEA-608, TTML eller XSUB. Om ett valt spår inte ryms i containern fortsätter inte jobbet, och meddelandet anger vilket spår det gäller. Lösningen är att välja MKV eller utesluta spårets språk.

### Överhoppade videor

En överhoppad video är inget fel: programmet har konstaterat att den inte ska bearbetas eller att det inte lönar sig. I **Filer** visar filtret **Överhoppade** orsaken för varje video. **Aktivitet → Överhoppade** innehåller bara de videor som väljs bort efter att de lagts i kön, till exempel för att utdatafilen är större än originalet.

| Orsak | Vad du kontrollerar |
| --- | --- |
| Containern, indatakodeken eller det dynamiska omfånget är avstängt | **Filer som ska bearbetas** i regeln eller profilen |
| Indatastorleken eller indatans videobithastighet uppfyller inte villkoret | Gränserna i **Storlek och bithastighet för indata** |
| **Komprimera om video** är inte tillgängligt för kodeken | Använd **Konvertera video** för den kodeken. Den är nedtonad under **Videokodekar för indata**. |
| Ingen regel matchar filen | **Om ingen regel matchar** |
| Uppfyller redan utdataprofilen | **Hoppa över videor som redan uppfyller profilen** |
| Filen innehåller redan bara de valda spåren | Det finns inga spår att ta bort |
| Utdatafilen är större eller överskrider originalets videobithastighet | Den valda kvaliteten är för hög för filen. Prova **Prioritera komprimering** eller det perceptuella läget. |
| Ingen inställning uppfyller kvalitetsmålet och minskar storleken | Originalet är redan hårt komprimerat för den skärmen och det avståndet |

För att bearbeta en fil som reglerna utesluter ändrar du regeln eller profilen, väljer **Uppdatera** i **Filer** och sedan **Bearbeta**. Om videon hoppades över efter att den lagts i kön heter knappen **Försök igen**.

<span id="gpu-acceleration-och-hdr"></span>

## Flera GPU:er samtidigt

Med flera kort konverterar HWEncoderX en video på varje kort. Du behöver inte konfigurera något: **GPU-acceleration** hittar och testar alla kort som containern får, även från olika tillverkare.

**Videor samtidigt** visas när det finns fler än ett kort. **Automatiskt · En per GPU** använder alla aktiverade kort. Ett lägre antal begränsar serverns belastning. Varje GPU konverterar bara en video, så ett högre antal än antalet kort ger inte fler jobb.

| Status | Betydelse |
| --- | --- |
| **Ledig** | Väntar på ett kompatibelt jobb. |
| **Konverterar** | Bearbetar en video. |
| **Reserverad** | Får inga nya jobb. |
| **Inte tillgänglig** | Svarar inte eller klarar inte kodningstestet. |
| **Kontrollerar…** | Funktionerna testas eller så pågår en kalibrering. |

En GPU som blir ledig tar det äldsta jobbet den klarar av. En video som behöver ett upptaget kort hindrar inte de andra. **Behåll video** och extrahering av ISO-titlar använder ingen GPU och körs en i taget.

### Reservera en GPU

När du reserverar ett kort blir det ledigt för ett annat program, till exempel en medieserver. Stäng av kortets reglage i **GPU-acceleration**. Om kortet håller på att konvertera slutförs den pågående videon och sedan får det inga fler.

Reservationen gäller tills du slår på reglaget igen. Om alla kort är reserverade väntar kön.

### Välja GPU:er för en profil

Som standard använder varje video den första lediga och kompatibla GPU:n. För att skicka en viss typ av video till bestämda kort öppnar du regeln eller standardprofilen och ändrar **GPU:er för bearbetning** till **Välj GPU:er**. Markera ett eller flera kort.

Du kan till exempel skicka HDR-videor till det kraftfullaste kortet och låta resten stå på **Automatiskt · Valfri aktiverad GPU**. Videorna i en regel använder bara de markerade GPU:erna. Om de är reserverade eller inte svarar väntar videorna.

Alternativet visas med två eller fler kort och finns inte för **Behåll video**.

### Om en GPU slutar svara

När en konvertering misslyckas testar programmet kortet med en genererad video:

- **Kortet svarar inte.** Jobbet går tillbaka till kön och fortsätter på en annan kompatibel GPU. Kortet får statusen **Inte tillgänglig**, kontrolleras med några minuters mellanrum och får jobb igen så snart det svarar. Telegram meddelar båda ändringarna om **Problem** är aktiverat.
- **Kortet fungerar.** Felet finns i filen eller inställningarna. Om felet uppstår när konverteringen förbereds testas en annan kompatibel väg, och om ingen fungerar hamnar videon under **Problem**. Om felet uppstår under konverteringen hamnar videon direkt under **Problem**.

Samma jobb går tillbaka till kön av den här orsaken högst två gånger.

### Lägga till eller ta bort kort

När du byter kort i servern måste du även tilldela dem till containern:

- **ProxMenux.** Öppna **Hantera installerade OCI-program**, välj HWEncoderX och **Ändra: redigera resurser, nätverk, sökvägar och GPU**. Välj rätt alternativ i **Acceleration**. Använd sedan **Granska och tillämpa** och bekräfta. På samma skärm kan du med **CPU kärnor** och **RAM i MiB** ge mer resurser till en container med flera GPU:er.
- **Docker Compose.** Om du byter GPU, ändra `compose.yaml` och kör `docker compose up -d`.

## Jobbkö

Kön innehåller de väntande videorna och fördelar dem mellan GPU:erna. Du styr den från **Aktivitet**, där jobben delas upp i **Aktiva**, **Klara**, **Problem** och **Överhoppade**.

### Lägga till videor

| Sätt | När det passar |
| --- | --- |
| **Filer → Bearbeta** | För en viss video |
| **Skanna mapp** | För att lägga till allt som matchar reglerna på en gång |
| **Automatiskt läge** | För att bearbeta nya videor utan att du gör något. Söker var 30:e sekund. |

**Skanna mapp** öppnar ett bekräftelsefönster med mappen, antalet filer och de profiler som används. **Lägg till i kön** startar skanningen. Videor som redan finns i historiken läggs inte till igen.

En fil som håller på att kopieras läggs till när den varit oförändrad i 30 sekunder. Om du stänger av det automatiska läget upphör sökningen, men jobben som redan ligger i kön fortsätter.

### Pausa, avbryta och försöka igen

- **Pausa kön.** Pågående videor slutförs men inga nya startar. Pausen finns kvar efter en omstart. Välj **Återuppta kön** för att fortsätta. Jämförelser med **Testa inställningar** skapas även när kön är pausad.
- **Avbryt köade.** Tar bort alla väntande jobb efter att du bekräftat. Pågående jobb fortsätter. För att stoppa ett av dem använder du **Avbryt** på dess rad.
- **Försök igen med misslyckade.** Lägger i **Problem** tillbaka jobb som misslyckats eller avbrutits av en omstart eller ett internt fel och vars original inte har ändrats.
- **Lägg tillbaka i kön.** Hämtar i **Problem** tillbaka avbrutna jobb vars original inte har ändrats.

### Väntande jobb

När ett jobb inte kan starta visar **Aktivitet** meddelandet **Kön väntar.** eller, om andra videor håller på att konverteras, **Det finns videor som väntar.** Under meddelandet visas orsaken för det första jobbet som inte kan starta: det saknas utrymme, GPU:erna är reserverade eller svarar inte, eller kortet har inget ledigt minne. De andra jobben fortsätter.

Om indatamappen är tom eller inte tillgänglig, eller om utdatamappen inte svarar, väntar hela kön. I samtliga fall startar jobben av sig själva när orsaken försvinner.

### Ledigt utrymme

Innan ett jobb startar kontrolleras utrymmet i utdatamappen:

| Jobb | Ungefärligt ledigt utrymme |
| --- | --- |
| Vanlig konvertering | 1,2 gånger originalets storlek |
| HEVC i MKV som behåller HDR10, HDR10+ eller Dolby Vision | 3,5 gånger originalets storlek |
| Titel i en ISO | Titelns storlek, utöver ovanstående |

Det perceptuella läget behöver även tillfälligt utrymme i `/tmp` på containerns disk: cirka 3 GB per analys och upp till 5 GB för 4K-videor med 50 eller 60 bildrutor per sekund. Analyserna körs en i taget, så mängden ökar inte med antalet GPU:er. Disken på 8 GB som ProxMenux föreslår tar hänsyn till detta.

Om utrymmet inte räcker väntar jobbet. Det misslyckas bara om det behöver mer än vad som ryms på hela utdatadisken.

### Omstarter och strömavbrott

Väntande jobb ligger kvar i kön efter en omstart av containern eller ett strömavbrott. Vad som händer med pågående jobb beror på läget:

| Automatiskt läge | Avbruten konvertering |
| --- | --- |
| På | Går tillbaka till kön och börjar om från början, högst två gånger |
| Av | Hamnar under **Problem**, där du kan använda **Försök igen med misslyckade** |

Ofullständiga filer tas bort vid start. Ett resultat som sparades före avbrottet räknas som klart. Testklipp från **Testa inställningar** återupptas inte.

### Kontroller innan resultatet sparas

Ett resultat visas i utdatamappen först när det är fullständigt. Innan dess kontrolleras att:

- längden, videons slut och antalet bildrutor stämmer med originalet;
- alla valda spår finns med;
- HDR-metadata finns kvar, om profilen kräver det;
- originalet inte har ändrats under konverteringen.

Befintliga filer skrivs aldrig över, inte heller på exFAT-diskar eller nätverksresurser utan hårda länkar.

## Kvalitet och storlek

Målet är att minska storleken utan synlig förlust. Du kan välja kvalitet på tre sätt, från minst till mest kontroll:

| Sätt | Vad det gör |
| --- | --- |
| **Perceptuellt läge** | Mäter scener i varje video och söker inställningen för den angivna skärmen |
| **Automatiskt** | Använder en utgångsinställning efter GPU, kodek och upplösning. **Standard** balanserar kvalitet och storlek, **Prioritera kvalitet** behåller fler detaljer och **Prioritera komprimering** minskar mer. |
| **Manuell · Kvalitetsstyrning** | Låter dig välja kodarens värde. Samma siffra ger olika effekt hos Intel, NVIDIA och AMD. |

Besparingen beror på originalet, hur hårt det redan är komprimerat, GPU:n och de behållna spåren. En fristående video hoppas över om resultatet blir större än originalet eller om videobithastigheten ökar.

### Utdatakodekar

**Utdatakodek** erbjuder tre format när en video konverteras:

| Kodek | När den passar | GPU som krävs |
| --- | --- | --- |
| H.264 | För äldre spelare och TV-apparater | Intel, AMD eller NVIDIA med H.264-kodare |
| HEVC (H.265) | Balans mellan storlek och kompatibilitet. Den enda som behåller HDR. | Intel, AMD eller NVIDIA med HEVC-kodare |
| AV1 | Högre komprimering, med en ny GPU och spelare. HDR behålls inte: ett HDR-original måste konverteras till SDR. | Intel Arc eller Core Ultra · NVIDIA RTX 40 eller senare · AMD Radeon RX 7000 eller senare, samt integrerad grafik som Radeon 780M |

HWEncoderX kontrollerar varje kodek med ett verkligt test och använder aldrig CPU:n som ersättning. Om GPU:n inte kan skapa ett format är alternativet inaktiverat. Många GPU:er kan spela upp AV1 men inte skapa det. **Komprimera om video** behåller originalets kodek och är tillgängligt för H.264, HEVC och AV1, om GPU:n kan skapa dem. Med en annan kodek gäller regeln inte för den videon och nästa används. Om ingen godtar den hoppas den över. Använd **Konvertera video** för att bearbeta den. **GPU-acceleration** visar **Testad** eller **Inte tillgänglig** för varje kodek.

GPU:erna i testbänken kan inte skapa AV1. Kontrollera storleken och bilden för en scen med **Testa inställningar** innan en samling konverteras till detta format.

### Jämförelse

Med **Testa inställningar** ser du hur en profil påverkar en scen innan videon bearbetas. Videon måste vara minst 3 sekunder lång och det krävs en GPU som inte är reserverad.

1. Öppna en video i **Filer** och välj **Testa inställningar**. Fönstret öppnas med inställningarna från den regel som gäller eller från standardprofilen. **Börja från början** tömmer dem och **Tillbaka till de sparade inställningarna** återställer dem. Med en regel för **Behåll video** måste du välja åtgärd.
2. Välj **Scen** och en längd på 3 till 45 sekunder. Mörka scener och scener med korn eller mycket rörelse är mest krävande.
3. Välj **Skapa jämförelse**. Originalet och resultatet visas för samma klipp, utan ljud.
4. Om du är nöjd konverterar **Bearbeta** hela videon med inställningarna. För att prova andra öppnar du **Konfigurera utdataprofil** och skapar en ny jämförelse. Om testklippet blir större än originalet eller inte når kvalitetsmålet öppnar **Ändra inställningar** samma avsnitt.

Den visade besparingen gäller scenen och kan bli en annan för hela videon. Testklippen är tillfälliga och räknas inte in i den totala besparingen.

### Perceptuellt läge

Det perceptuella läget besvarar en fråga: hur mycket kan videon komprimeras utan att det märks på en viss skärm och på ett visst avstånd? Det jämför scener ur originalet med flera komprimerade versioner med hjälp av VMAF och väljer den minsta som håller sig inom kvalitetsgränserna.

Aktivera det i regeln och ange **Målskärm**. När läget är aktivt väljer det självt kvaliteten och ersätter komprimeringsmålen.

På sidan [Perceptuellt läge](modo-perceptual.md) kan du beräkna avståndet, se gränserna och läsa vad som händer när ingen inställning klarar dem.

### Komprimeringsmål

**Komprimeringsmål (valfritt)** sätter en gräns när storleken är viktigare än kvaliteten:

- **Minskning av videobithastigheten (%).** 25 % för en video på 20 Mbps ger ett mål på 15 Mbps.
- **Målvärde för genomsnittlig bithastighet (Mbps).** Anger videons bithastighet.
- **Total målstorlek (GB).** Omfattar videon, de behållna spåren och containern.

Resultatet visar om målet nåddes.

### HDR och Dolby Vision

**Färg och dynamiskt omfång** avgör om originalets HDR behålls eller konverteras till SDR för skärmar som saknar stöd för HDR.

| Original | Behålla vid konvertering eller omkomprimering | Andra alternativ |
| --- | --- | --- |
| HDR10 och HLG | Med HEVC i 10 bitar och originalupplösning | Konvertera till SDR |
| HDR10+ och Dolby Vision 8.1 | Med HEVC i 10 bitar, MKV och originalupplösning | Konvertera till SDR eller behålla endast HDR10 |
| Dolby Vision 5 och andra varianter av profil 8 än 8.1, till exempel 8.4 | Inte tillgängligt | Konvertera till SDR eller **Behåll video** |
| Dolby Vision 7 och andra profiler | Inte tillgängligt | **Behåll video** |

Varje GPU testas för sig, och alternativen beror på vilka tester den klarar. **GPU-acceleration → Kompatibilitet och diagnostik** visar detaljerna.

<span id="iso-avbilder"></span>

## ISO-avbildningar

En ISO-avbildning från Blu-ray eller UHD innehåller flera titlar: filmen, avsnitten i en serie eller extramaterialet. HWEncoderX extraherar de valda titlarna och bearbetar dem som fristående videor.

!!! note "Obs!"
    **HWEncoderX** stöder bara okrypterade ISO-avbildningar. Programmet dekrypterar inte skivor och tar inte bort kopieringsskydd.

1. Aktivera **ISO** bland containrarna för indata i regeln eller profilen och markera titlarnas kodek. En UHD använder oftast HEVC och en Blu-ray H.264.
2. Kopiera ISO-filen till indatamappen. Klicka på dess namn i **Filer** för att öppna fönstret **Analysera ISO**. Knappen **Bearbeta** i listan lägger till de föreslagna titlarna direkt.
3. Granska de föreslagna titlarna med längd, ljud och undertexter. **Visa alla … titlar** visar även resten.
4. Välj **Bearbeta enligt profilen**.

Skanningen och det automatiska läget lägger till de föreslagna titlar vars kodek är aktiverad.

Resultatet från en ISO sparas alltid när det klarar kontrollerna, även om det är större än originalet eller inte når kvalitetsmålet. Jobbet visar då en varning om detta. För att kopiera videon utan omkodning använder du **Behåll video**.

<span id="episod-identifiering"></span>

### Identifiering av avsnitt

På en skiva med en serie kan titlarnas ordning skilja sig från sändningsordningen. För att para ihop dem använder programmet skivans namn, TMDB, textskyltarna i själva videon och, om det finns, ett index över utgåvan i `/config/disc-index/`.

Identifierade avsnitt ordnas efter serie och säsong. Säsongsmappen behåller sitt spanska namn, `Temporada`:

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Utan en säker träff ligger titeln kvar som väntande i **Bearbetade**. Öppna titeluppgifterna och bekräfta avsnittet.

## Katalog och metadata

Katalogen lägger till titel, beskrivning och omslag för varje resultat och kan ordna utdatamappen för en medieserver. Uppgifterna kommer från TMDB. Åtkomsten ingår i de officiella avbildningarna, så du behöver varken konto eller egen nyckel. **Testa anslutningen** i **Inställningar → Katalog och metadata** bekräftar att den fungerar.

**Identifiering av videor efter konverteringen** har två alternativ. När du har valt ett av dem väljer du **Spara inställningar**:

- **Automatisk · Exakt titel och år.** Detta är standardalternativet. Vid en säker träff ordnas resultatet och titeluppgifterna sparas. Tveksamma fall väntar på granskning.
- **Granska i Bearbetade.** Du bekräftar varje identifiering för hand, utom för titlar i en ISO som har identifierats säkert och videor som redan har en NFO-fil.

För att identifiera en video öppnar du den i **Bearbetade**, söker efter titeln och kontrollerar året. För en serie anger du även säsong och avsnitt. När titeluppgifterna är bekräftade:

- **Exportera metadata** skapar NFO-filen och bilderna bredvid videon.
- **Ordna utdata** placerar den dessutom i mappen för filmen eller serien.

NFO-filer och bilder som redan finns behålls. **Uppdatera metadata** gör om sökningen för de väntande videorna.

HWEncoderX använder TMDB:s API men är varken certifierat eller sponsrat av TMDB.

<span id="ai-stöd"></span>

### AI-hjälp

AI är valfritt och hjälper till med svåra filnamn: den föreslår en titel och ett år att söka efter i TMDB, som sedan ger titeluppgifterna. Den används när en ISO identifieras, om den vanliga sökningen misslyckas, och vid manuella sökningar: öppna videon i **Bearbetade**, fäll ut **Identifiera eller ändra titeluppgifter** och välj **AI-hjälp**. Den automatiska identifieringen av övriga videor använder den inte.

1. Öppna **Konfigurera AI-leverantör** under **Inställningar** → **Katalog och metadata**. För Gemini skapar du en nyckel i [Google AI Studio](https://aistudio.google.com/apikey), klistrar in den i **API-nyckel** och anger `https://generativelanguage.googleapis.com/v1beta/openai` som URL. HWEncoderX lägger till sökvägarna för modeller och Chat Completions.
2. Välj **Uppdatera modeller** och en textmodell som din nyckel har åtkomst till. Om leverantören inte returnerar en lista väljer du **Ange modell manuellt** och anger leverantörens exakta modell-ID.
3. Välj **Spara leverantör** och sedan **Testa AI**. Om testet misslyckas, kontrollera basadressen, nyckeln och tillgången till modellen. När testet lyckas, slå på **AI-hjälp** och välj **Spara inställningar**.
4. Öppna en video med ett svårtolkat filnamn i **Bearbetade**, fäll ut **Identifiera eller ändra titeluppgifter** och välj **AI-hjälp**. Sökningen visar den föreslagna titeln och eventuella träffar från TMDB. Kontrollera årtalet innan du väljer en träff.

Du kan också använda en annan HTTPS-leverantör som stöder Chat Completions. Saknas knappen för AI-hjälp bland de bearbetade videorna, kontrollera att TMDB är konfigurerat och att du har sparat inställningen som aktiverar AI-hjälpen.

Vid varje fråga skickas filens namn till leverantören. Videon lämnar inte servern.

### Telegram

Med aviseringar kan du följa kön utan att öppna programmet.

**Skapa boten och välj var aviseringarna ska hamna**

1. Öppna [@BotFather](https://t.me/BotFather) i Telegram, skicka `/newbot` och välj ett namn och ett användarnamn för boten. Spara token från BotFather till inställningarna i HWEncoderX.
2. **Privat chatt:** öppna den nya boten och skicka `/start`. **Kanal:** lägg till boten som administratör med rätt att publicera och publicera ett nytt inlägg i kanalen. För en offentlig kanal kan du ange användarnamnet, exempelvis `@min_kanal`, direkt i HWEncoderX.

För att få chattens eller kanalens numeriska ID, kör följande block i en terminal med Python 3 och ange token vid uppmaningen. Leta upp mottagarens namn och kopiera hela talet, inklusive ett eventuellt minustecken. Om mottagaren saknas, skicka ett nytt meddelande dit och kör kommandot igen. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

```bash
--8<-- "telegram-chat-id.sh"
```

**Anslut HWEncoderX och kontrollera leveransen**

1. Öppna **Konfigurera bot och aviseringar** i **Inställningar → Telegram-aviseringar**.
2. Ange **Botens token** och **Chattens eller kanalens ID**.
3. Markera aviseringarna: **Klara**, **Problem** och **Identifiering väntar**.
4. Aktivera aviseringarna, välj **Spara Telegram** och sedan **Skicka test**.

Kontrollera att testmeddelandet når den valda chatten eller kanalen. Om det uteblir, kontrollera ID:t och att du har startat den privata chatten eller gett boten rätt att publicera i kanalen.

Aviseringen om en färdig video innehåller formaten, GPU:n, storleken och besparingen. Flera titlar från samma ISO ger en enda sammanfattning. **Problem** omfattar även videor som hoppas över efter att de lagts i kön, och meddelar när en GPU slutar svara och när den fungerar igen. Aviseringarna skickas på spanska. Välkomstmeddelandet och testmeddelandet använder gränssnittets språk.

Välkomstmeddelandet innehåller HWEncoderX logotyp, som du kan använda som botens bild i @BotFather.

## Språk

Väljaren längst upp till höger ändrar språket i gränssnittet, datumen och katalogens titeluppgifter. Valet sparas i varje webbläsare. Vid första besöket används webbläsarens första språk som stöds eller, om inget stöds, engelska.

Tillgängliga språk är spanska, engelska, tyska, franska, italienska, portugisiska, slovakiska och svenska.

### Vad ändras när du väljer ett språk

- **Gränssnitt.** Menyer och meddelanden ändras. Namn på filer, regler och enheter är desamma, liksom vissa tekniska meddelanden från externa verktyg.
- **Bearbetade.** Titeluppgifterna från TMDB visas på det valda språket. Om översättningen saknas visas originaltiteln eller de uppgifter som finns.
- **Nya jobb.** Titeluppgifterna sparas på språket i den webbläsare som lägger till jobbet. Det automatiska läget använder språket det aktiverades med.
- **Befintliga filer.** Sparade sökvägar, NFO-filer och omslag ändras inte.
- **Ljud och undertexter.** De beror på varje regel, inte på gränssnittets språk.

## Uppdatera HWEncoderX

En uppdatering byter ut programmet och behåller konfigurationen, kön, kontona och videorna. Containern stoppas under uppdateringen: välj först **Pausa kön** och vänta tills de pågående videorna är klara. Efteråt fortsätter resten med **Återuppta kön**. För att gå tillbaka till en tidigare avbildning måste du återställa den säkerhetskopia av `/config` som gjordes före uppdateringen.

**Med ProxMenux**

1. Öppna **Hantera installerade OCI-program** i **OCI manager Apps (Technology Preview)** och välj HWEncoderX.
2. Välj **Uppdatera bilden med sparad konfiguration** och bekräfta.

ProxMenux skapar en säkerhetskopia, byter ut containerns system och kontrollerar att programmet startar. Om det misslyckas återställs den tidigare versionen. Uppdateringar visas även i ProxMenux Monitor.

**Med Docker Compose**

Spara en kopia av `data/config` och kör följande i projektkatalogen:

```bash
docker compose pull
docker compose up -d
```

<span id="uppgradera-till-hwencoderx-40"></span>

### Från version 3

Version 4 är ett annat program, med webbgränssnitt och egen konfiguration. Det installeras separat, så version 3 finns kvar om du vill gå tillbaka.

1. Anteckna vilka mappar version 3 använder och spara dess Compose-fil eller startkommando. Stoppa containern när den pågående videon är klar.
2. Följ [Konfigurera servern](#konfigurera-servern) i en ny katalog. Använd samma original och en utdatamapp utanför indatamappen. Om version 3 sparade `_HEVC`-filerna bredvid originalen flyttar du ut dem från indatamappen så att de inte bearbetas igen.
3. Skapa reglerna på nytt i **Konverteringsprofil** och konfigurera Telegram i **Inställningar**. Testa en video innan du aktiverar **Automatiskt läge**.

För att gå tillbaka till version 3 stoppar du containern för version 4 och startar den gamla. För att stanna kvar på version 3 anger du avbildningen `macrimi/hwencoderx:3.0`.

### Från en tidigare 4.0-avbildning

Uppdatera som vid vilken annan version som helst. Om installationen använder variabeln `HWENCODERX_TOKEN` byter du först ut den mot `HWENCODERX_ADMIN_PASSWORD` med ett lösenord på minst 8 tecken. Kontona i `/config/admins.json` finns kvar.

## Felsökning

Felen visas i **Aktivitet → Problem**. **Visa detaljer** visar hela meddelandet när det är långt.

### Inloggning och mappar

| Meddelande eller symtom | Lösning |
| --- | --- |
| Fel användarnamn eller lösenord | Vid den första installationen använder du `admin` och det första lösenordet. Om det redan finns konton i `/config` har det första lösenordet ingen effekt. |
| För många försök. Vänta innan du försöker igen | Vänta mellan 1 och 15 minuter, beroende på antalet försök. |
| Lösenordet är rätt, men inloggningen visas igen | Med `HWENCODERX_SECURE_COOKIES=1` går det bara att logga in via HTTPS. |
| Indatamappen är inte tillgänglig eller visas tom | Kontrollera att NAS:en är monterad och att [behörigheterna](#mappbehörigheter) stämmer. Välj sedan **Uppdatera**. |
| Ny fil: vänta minst 30 sekunder efter den senaste skrivningen | Filen håller på att kopieras. Vänta tills det är klart. |
| Det gick inte att analysera | Kontrollera att filen går att spela upp och att programmet kan läsa den. Analysen görs om när filen ändras eller när en timme har gått sedan felet. Välj då **Uppdatera** i **Filer**. |

### Kön väntar

| Meddelande | Lösning |
| --- | --- |
| Indatamappen är tom eller inte tillgänglig | Kontrollera att NAS:en är monterad och att [behörigheterna](#mappbehörigheter) stämmer. Kön fortsätter av sig själv när mappen visar originalen igen. |
| Utdatamappen är inte tillgänglig | Kontrollera att utdatamappen är monterad. Kön fortsätter av sig själv när mappen svarar. |
| Det finns inte tillräckligt med utrymme i utdatamappen | Frigör [utrymme](#ledigt-utrymme). Meddelandet anger hur mycket som behövs. |
| Det finns inte tillräckligt med ledigt utrymme för den perceptuella analysen | Frigör utrymme på containerns disk eller gör den större. |
| Alla GPU:er är reserverade, eller de GPU:er som är kompatibla med jobbet är reserverade | Slå på reglaget för ett kort i **GPU-acceleration**. För att använda ett annat ändrar du **GPU:er för bearbetning** i regeln och [lägger tillbaka videon i kön](#konverteringsregler). |
| GPU:erna som valts för jobbet hittas inte | Kortet som anges i regeln finns inte i containern. [Tilldela det](#lägga-till-eller-ta-bort-kort) eller välj ett annat i regeln och [lägg tillbaka videon i kön](#konverteringsregler). |
| GPU:n svarar inte. Den kontrolleras med några minuters mellanrum | Om den inte återhämtar sig kontrollerar du drivrutinen på servern och startar om containern. |
| GPU:n har inte tillräckligt med ledigt minne för jobbet | Ett annat program använder kortets minne. Jobbet startar när minnet frigörs. |

### Misslyckade konverteringar

| Meddelande | Lösning |
| --- | --- |
| En kompatibel GPU krävs för att bearbeta videor | Kontrollera att containern får kortet och använd **Kontrollera GPU**. |
| Ingen GPU klarar hela videovägen | Kortet stöder inte kombinationen av format, filter och kodek. Prova en annan kodek för utdata eller stäng av filtren. |
| Inget ljudspår matchar de valda språken | Lägg till ett av filens språk i regeln. |
| MKV stöder inte undertexterna i spår … | Uteslut det undertextspråket i regeln. |
| MP4: ljudspåret … är inte tillåtet för kompatibel kopiering | Välj **MKV** som container. |
| Originalet har ändrats sedan det lades till i kön | Lägg till filen igen när den har slutat ändras. |
| Utdatavideon är ofullständig | Kontrollera att originalet går att spela upp till slutet och försök igen. |
| Utdatafilen finns redan. Den skrivs inte över | Det finns redan en fil med det namnet i utdatamappen. Flytta den eller byt namn på den. |
| Jobbet behöver … ledigt utrymme och utdatamappen har … totalt | Använd en större disk för `/output`. |
| För att behålla HDR krävs HEVC/H.265, 10 bitar eller MKV | Anpassa utdataformatet enligt [HDR och Dolby Vision](#hdr-och-dolby-vision). |
| Avbildningen är krypterad | Använd en okrypterad ISO. |
| En vald titel använder en kodek som är avstängd för ISO | Markera kodeken för indata i den regel som godtar ISO. |
| Avbröts vid omstarten; du kan försöka igen | Använd **Försök igen med misslyckade**. |

### Katalog

| Symtom | Lösning |
| --- | --- |
| En film väntar fortfarande på identifiering | Bekräfta titeln och året i **Bearbetade**. För en serie även säsong och avsnitt. |
| Titeluppgifterna visas på ett annat språk | Vänta tills översättningen har laddats. Den kan saknas i TMDB. |

## Mer information

- [Perceptuellt läge](modo-perceptual.md): avstånd, gränser och mätningar.
- [GPU-validering](validacion-perfiles-gpu.md): resultat med tre kort.
- [Teknisk referens](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) (på engelska): variabler, driftsättning och utveckling.
