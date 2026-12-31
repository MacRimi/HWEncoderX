# HWEncoderX · Användar- och administratörsguide

HWEncoderX bearbetar videor och Blu-ray eller UHD ISO-bilder i inmatningsmappen. Den håller originalet, verifierar resultatet och lagrar det i utgångsmappen. Använd webbläsaren för att hantera kö och granska bearbetade videor.

[Konfigurera servern](#konfigurera-servern) · [Uppdatera HWEncoderX](#uppdatera-hwencoderx) · [Språk](#språk) · [Konverteringsregler](#konverteringsregler) · [Kvalitet och storlek](#kvalitet-och-storlek) · [ISO-avbilder](#iso-avbilder) · [Katalog och metadata](#katalog-och-metadata) · [Felsökning](#felsökning)

## Konfigurera servern

HWEncoderX finns för Linux amd64 på [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) och [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx). Använd Docker Compose eller installera en LXC-container med **OCI manager Apps i ProxMenux** på Proxmox VE 9.1 eller senare.

Båda registren publicerar samma avbildning. Exemplen använder `macrimi/hwencoderx:latest`. För GitHub använder du `ghcr.io/macrimi/hwencoderx:latest`. Webbgränssnittet startar utan GPU så att du kan bläddra bland filer och ändra inställningarna. Videobearbetning kräver en kompatibel GPU. Kontrollera att din NAS är monterad före start om du använder en sådan.

Vid första starten skapar HWEncoderX kontot `admin` med lösenordet i `HWENCODERX_ADMIN_PASSWORD`. Använd 8–256 tecken. Du kan skapa ett lösenord med `openssl rand -hex 32`.

| Funktion | Sökväg i containern | Exempel på värden |
| --- | --- | --- |
| Original | `/input`, skrivskyddad | `./data/input` |
| Resultat | `/output`, läsning och skrivning | `./data/output` |
| Konfiguration, kö och cache | `/config`, läsning och skrivning | `./data/config` |

Programanvändaren (UID 10001) behöver åtkomst till GPU:n och behörigheterna i tabellen. Behåll `/config` vid uppdateringar. Den innehåller kön i `/config/queue.sqlite3`, autentiseringsuppgifter i `/config/providers.json` och bilder i `/config/artwork`.

### Docker Compose

Kopiera [.env.example](https://github.com/MacRimi/HWEncoderX/blob/main/.env.example) till `.env` i projektmappen. Ange `HWENCODERX_ADMIN_PASSWORD`, `INPUT_PATH`, `OUTPUT_PATH` och `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. För åtkomst från en annan dator anger du serverns lokala IP-adress i `BIND_ADDRESS`.

För Intel eller AMD lägger du till `COMPOSE_FILE=compose.yaml:compose.dri.yaml` i `.env` och anger grupperna video och render. Använd grundkonfigurationen för att starta enbart webbgränssnittet.

```bash
docker compose pull
docker compose up -d --no-build
```

För NVIDIA konfigurerar du NVIDIA Container Toolkit, NVIDIA:s körmiljö och en CDI-specifikation på värden. Ta med [compose.nvidia.yaml](https://github.com/MacRimi/HWEncoderX/blob/main/compose.nvidia.yaml).

```bash
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### ProxMenux · OCI manager Apps

Öppna [OCI manager Apps](https://proxmenux.com/sv/docs/oci-manager/) på Proxmox-noden och välj att installera en avbildning utanför katalogen. Välj alternativet att klistra in en Compose-fil i terminalen, klistra in detta block och tryck på Ctrl+D.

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

1. Lämna sökvägen till `.env` tom och ange det första lösenordet när guiden frågar efter `HWENCODERX_ADMIN_PASSWORD`. Välj **avancerad installation**.
2. Under **ytterligare sökvägar** monterar du nodens mappar på `/input` och `/output`. Gör `/input` skrivskyddad. Skapa en beständig volym för `/config`.
3. Hoppa över tilldelningen av enheter för att starta enbart webbgränssnittet. Under [enheter](https://proxmenux.com/sv/docs/oci-manager/hardware/) lägger du till renderingsnoden för Intel eller AMD (till exempel `/dev/dri/renderD128`) eller väljer NVIDIA:s körmiljö med värdens drivrutinsbibliotek. Kontrollera behörigheterna innan du skapar LXC-containern.

Öppna port `8098` i webbläsaren med adressen `BIND_ADDRESS` för Docker eller LXC-containerns IP-adress för ProxMenux. Logga in och kontrollera GPU:n under GPU-acceleration. Använd HTTPS via en omvänd proxy för åtkomst utanför det lokala nätverket.

### Administratörer

Logga in som `admin` med det första lösenordet. Under **Inställningar → Administratörer** väljer du **Ändra lösenord** bredvid ditt namn. Ange det nya lösenordet två gånger och spara. Alla sessioner för kontot avslutas. Logga in igen med det nya lösenordet.

Du kan lägga till administratörer och ta bort andra konton. Välj **Logga ut** i sidomenyn. Lösenordens hashvärden lagras i `/config/admins.json`. När filen finns kan du ta bort det första lösenordet från `.env`.

## Uppdatera HWEncoderX

<span id="uppgradera-till-hwencoderx-40"></span>

Ange `macrimi/hwencoderx:3.0` i den gamla konfigurationen om du vill fortsätta använda version 3.

### Från version 3

1. Pausa automatiska uppdateringar om du använder `latest`. Spara den gamla Compose-filen eller startkommandot och anteckna sökvägarna för `/input` och `/output`. Vänta tills det aktiva jobbet är klart och stoppa version 3. `docker compose stop` (Compose) · `docker stop hwencoderx` (Docker).
2. Installera 4.0 i en ny mapp enligt [Konfigurera servern](#konfigurera-servern). Montera originalen skrivskyddade på `/input`. Välj en separat utdatamapp utanför indatamappen. Om båda sökvägarna var identiska, håll befintliga `_HEVC`-kopior utanför indatamappen så att de inte bearbetas igen.
3. Skapa en beständig volym för `/config` och ange det första lösenordet i `HWENCODERX_ADMIN_PASSWORD`. För Compose använder du filerna för 4.0 och anger `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` i `.env`. Med [`docker run`](https://github.com/MacRimi/HWEncoderX#docker-run) väljer du ett annat namn, till exempel `hwencoderx-v4`, för att behålla den gamla containern.
4. Logga in via port `8098` och kontrollera GPU:n. Skapa reglerna på nytt i **konverteringsprofilen** och konfigurera Telegram under **inställningar**. Testa en video innan du aktiverar automatiskt läge.

För att återgå till version 3 stoppar du 4.0 och startar den gamla containern med `docker compose start` i det ursprungliga projektet eller `docker start hwencoderx` om du använde det namnet.

### Från en tidigare 4.0-avbildning

Vänta tills jobben är klara, stoppa tjänsten och säkerhetskopiera `/config`. Behåll monteringar och GPU-inställningar. Behåll kontona om `/config/admins.json` redan finns. Om du använde den gemensamma nyckeln ersätter du `HWENCODERX_TOKEN` med `HWENCODERX_ADMIN_PASSWORD` och anger ett nytt lösenord före start.

Använd de uppdaterade Compose-filerna och upprepa kommandona för hämtning och start i [Konfigurera servern](#konfigurera-servern). Med `docker run` återskapar du containern med samma monteringar. I ProxMenux ändrar du LXC-miljön innan du uppdaterar avbildningen.

## Språk

Använd väljaren i övre höger för att ändra gränssnittsspråket utan att ladda om. Menyn belyser det aktiva språket. Använd piltangenterna för att navigera, Ange för att bekräfta och fly för att stänga. Datum, decimal separatorer, landsnamn och språknamn anpassar sig också. Webbläsaren kommer ihåg valet. Vid ditt första besök använder HWEncoderX det första stödda webbläsarspråket och faller tillbaka till spanska.

| Språkspråk | Interface code | TMDB lokal |
| --- | --- | --- |
| Español | es | es-ES |
| English | en | en-US |
| Deutsch | de | de-DE |
| Français | fr | fr-FR |
| Italiano | it | it-IT |
| Português | pt | pt-PT |
| Slovenčina | sk | sk-SK |
| Svenska | sv | sv-SE |

### Vad ändras när du väljer ett språk

- **Menyer, kontroller och meddelanden ändras när översättningar finns tillgängliga.** Fil, regel och enhetsnamn är data. Externa verktyg kan returnera tekniska meddelanden på sitt ursprungliga språk.
- **Bearbetad.** TMDB-sökningar och metadata använder webbläsarspråket. Biblioteket hämtar bekräftade matcher med TMDB ID. Du kan se den sparade posten medan översättningsbelastningen förhindrar upprepade frågor på uppfrisk.
- **Nya jobb.** Manuella val och webbläsarskanningar använder det valda språket när du lägger till jobbet. Automatiska skanningar använder språket aktivt när du aktiverar automatiskt läge. Nya bekräftade poster använder språket i frågan.
- **Befintliga filer.** Ändra gränssnittet bevarar vägar, bekräftade matcher, NFO-filer och konstverk. Två webbläsare kan visa olika titlar för samma film. Personliga metadata och lokala NFO-filer behåller sin ursprungliga text.
- **Ljud och undertexter.** Varje regel väljer dessa spår separat. Du kan använda gränssnittet på engelska och hålla bara spanskt ljud.

Om TMDB saknar en översättning kan posten visa den ursprungliga titeln, en tom beskrivning eller befintlig data. Tillgängligheten varierar beroende på film och episod.

## Första jobbet

1. Öppna GPU-acceleration och kontrollera att kortet är klart. Använd Kontrollera GPU för att upprepa testerna efter uppdatering av drivrutinen eller bilden.
2. I konverteringsprofil, skapa en regel och välj inmatningsformat och codecs. Ställ in operation, kvalitet och spår.
3. Gå till filer och välj Skicka. Öppna en video för att granska dess detaljer. Använd testinställningar för att jämföra ett klipp eller Process för att köa filen.
4. Följ jobbet i Aktivitet. När det slutar öppnar du raden under Slutförd för att se rekord- och bearbetningsdetaljerna.
5. I Bearbetad, granska resultatet, sparande och identifieringsstatus. Ladda ner filen eller starta en ny version.

Skanna mappen i Aktivitetsköer berättigade filer. Uppdatera i filer uppdaterar inventeringen. Automatisk läge kontroller för nya filer var 30: e sekunder. Stäng av det stoppar nya skanningar och tillåter köade jobb att slutföra.

Kögrupperna jobb i Aktiva, Slutförda, Problem och Skipped. Problem visar fel och avbokningar. Skipped innehåller filer som utesluts av regler eller sparkriterier.

## Konverteringsregler

Aktiva regler går från topp till botten. Den första regeln som matchar ingångsformatet, codec, dynamiskt intervall, storlek och bitrate gränser gäller. Om ingen matchar använder HWEncoderX standardprofilen eller hoppar över filen enligt din preferens.

| Operation | Resultat | Exempel |
| --- | --- | --- |
| Konvertera video | Kod med de valda codec och konfigurera filter, upplösning och färg | H.264 a H.265 |
| Rekomprimera video | Re-encode med original codec och videoegenskaper | HEVC 4K a HEVC 4K |
| Håll videon | Kopiera videon med de valda spåren och behållaren | Ta bort oönskade ljudspår från en MKV-fil |

### Exempelregler

| Regel | Input | Operation |
| --- | --- | --- |
| H.264 a H.265 | MKV med H.264 | Konvertera till HEVC i MKV vid den ursprungliga upplösningen |
| Blu-ray AVC | ISO med H.264 | Konvertera till HEVC i MKV med utvalda ljud och undertexter |
| UHD | ISO eller MKV med HEVC | Rekomprimera och bevara dynamiskt intervall |
| Välj språk | MKV med codec du vill behålla | Håll video- och filterspår |

Ställ in utgångsresolutionen under Convert video. Håll originalet bevarar videodimensionerna. Resolutionsgränserna respekterar bildförhållandet. För interlaced material, kontrollera deinterlacing och testa ett klipp innan du bearbetar serien.

### Spår och behållare

MKV stöder fler typer av ljud och undertexter. En inkompatibel MP4-spår kan kräva MKV. HWEncoderX kopior valda spår i sina ursprungliga codecs. Om ett filter tar bort alla giltiga ljudspår, ber appen dig att granska valet.

Varje spår filtreras av sitt deklarerade språk. Spår med ett okänt språk behålls. Du kan lägga till språkkoder i profilen. Om standardljudet är uteslutet kan det första behållna ljudet med ett känt språk bli standard.

## Kvalitet och storlek

**Automatisk · Standard använder startvärdena för kodare och videotyp**. Prioritera kvalitetsfavoriter detaljer. Prioritera komprimering söker större besparingar. Manual låter dig välja kodare värde. Samma nummer har olika betydelser i Intel QSV, NVIDIA NVENC och AMD VAAPI.

Spar beror på materialet, tidigare komprimering, GPU och behållna spår. För att jämföra resultat, använd en representativ scen från samma källa.

### Perceptuellt läge

Det perceptuella läget i HWEncoderX använder VMAF för att anpassa konvertering eller omkomprimering till din skärm och ditt tittavstånd. Grafikprocessorn kodar scener ur originalet med flera inställningar. Kodningsmotorn jämför klippen och söker efter den inställning som sparar mest utrymme inom kvalitetsgränserna.

**[Beräkna avståndet och kontrollera kvalitetsgränserna](modo-perceptual.md)**

Om ingen inställning minskar H.265-videon inom kvalitetsgränserna kontrollerar HWEncoderX ljudfiltret. Om filtret tar bort spår kopieras originalvideon och de valda spåren sparas bara om slutfilen blir mindre. Om alla ljudspår behålls hoppas jobbet över.

### Komprimeringsmål

- **Original bitrate reduktion.** En 25% reduktion på en 20 Mbps video sätter ett 15 Mbps videomål.
- **Maximal genomsnittlig bitrate.** Ställ in ett videomål i Mbps.
- **Maximal total storlek.** Inkluderar video, behållna spår och behållaren.

Programmet mäter resultatet och registrerar om målet nåddes. För enskilda videor utelämnas resultatet om filstorleken eller videons bithastighet ökar. Perceptuellt läge kräver också en mindre fil och att proverna uppnår kvalitetsmålet. ISO-titlar följer reglerna i nästa avsnitt.

### Jämförelse

Öppna en video i Filer och välj Testinställningar. Välj scenen, varaktighet och drift. Båda versionerna använder samma video-bara klipp. Skärmen kan anpassas med keyframes. Jämför ramar, spela klippen eller ladda ner dem. Besparingar för ett prov kan skilja sig från hela filmen.

## ISO-avbilder

1. Placera Blu-ray eller UHD ISO i inmatningsmappen och aktivera ISO i tillämplig regel.

    !!! note "Observera"
        **HWEncoderX** stöder endast okrypterade ISO-avbilder. Programmet dekrypterar inte skivor och tar inte bort kopieringsskydd.

2. Välj input codecs att acceptera. En HEVC ISO kräver en regel som accepterar HEVC.
3. Öppna den okrypterade ISO i filer. Granska de föreslagna titlarna, ljudet och undertexterna. Du kan också visa alla titlar och välja vilka som ska bearbetas.
4. Välj Process med profil. Automatisk skanning väljer föreslagna titlar som matchar de aktiverade codecs.

Motorn extraherar varje titel till en tillfällig fil och tillämpar den första matchande regeln. Håll videokopior den ursprungliga strömmen. Konvertera och Recompress producerar en verifierad kod även om utgången växer eller missar det perceptuella målet. Jobbet rapporterar varningen.

Perceptuell analys föredrar det minsta alternativet som möter målet och spara utrymmet. Om endast större resultat uppfyller målet, väljer den den minsta av dem. Om ingen uppfyller målet, gynnar den högsta mätta kvaliteten bland mindre utgångar. Om allt växer, väljer den den högsta mätta kvaliteten. När analysen går ut ur tiden, rapporterar jobbet att den använde Prioritera kvalitet.

### Episod identifiering

Systemet tolkar skivnamnet, frågorna TMDB, läser på skärmen titlar och kan använda ett utgåva-specifikt index. Indexet matchar spellista, storlek och varaktighet till en säsong och episod. Skivorder kan skilja sig från sändningsorder.

En identifierad serie är organiserad av show och säsong.

```text
Series/Serie 01/
  Säsong 01/
    Serie 01 S01E06.mkv
```

När en match är osäker väntar titeln på identifiering i bearbetad. Öppna rekordet och bekräfta avsnittet. Editionsindex lagras i `/config/disc-index/`.

## Katalog och metadata

De officiella avbildningarna i båda registren innehåller HWEncoderX-programmets TMDB-nyckel. Du kan söka efter filmer och avsnitt och hämta metadata och omslag utan ett TMDB-konto eller en egen nyckel. Projektets nyckel är offentlig och kan hämtas ur avbildningen. Servern söker i TMDB på det valda språket och återanvänder sparade bilder. Under **Inställningar → Katalog och metadata** visas TMDB-status och **Kontrollera anslutningen**. Fältet för nyckeln visas bara om servern saknar åtkomst.

- **Automatisk · Exakt titel och år.** Verifierade matcher tillåter utgångsorganisation och metadataexport. tvetydiga resultat kräver granskning.
- **Öppna rekordet, sök efter titeln, kontrollera året och ange säsongen och avsnittet för en serie.** Bekräfta matchen och välj när du ska exportera eller organisera.

Exportmetadata skapar NFO-filer och bilder tillsammans med videon. Organisera utgångsgrupper resultatet av innehåll och exportera rekordet. Kompatibla bibliotek kan läsa dessa separata filer.

Appen bevarar befintliga NFO-filer och bilder. Det cachar och återanvänder affischer och episod stills. Refresh metadata söker efter pågående matcher och uppdateringar poster som behöver en ny kataloggranskning.

Data och konstverk kommer från TMDB. HWEncoderX använder TMDB API och är inte godkänd eller certifierad av TMDB.

### AI-stöd

AI är valfritt. I Inställningar konfigurerar du en HTTPS Chat Completions-leverantör, dess modell och API-nyckel. Spara inställningarna, kontrollera anslutningen och aktivera AI-hjälp. Under **Modell** väljer du en av leverantörens modeller. Om listan inte är tillgänglig anger du namnet manuellt.

AI föreslår en titel och år från filnamnet. Det hjälper manuella sökningar och ISO-identifiering när den vanliga sökningen misslyckas. TMDB levererar det bekräftade rekordet. På skärmen textigenkänning körs lokalt. AI-förfrågan skickar filnamnet.

### Telegram

I Inställningar → Telegram meddelanden, ange bot token och chatt eller kanal ID. Välj händelser, aktivera meddelanden och spara. När du aktiverar aviseringar för första gången skickar boten ett välkomstmeddelande med HWEncoderX-logotypen. Du kan spara den och använda den som botens profilbild i @BotFather. Välj **Skicka test** för att få den igen.

Ett slutförande meddelande kan innehålla konstverk, format, GPU, ingångs- och utgångsstorlekar och storleksändringen. En sats av ISO-titlar producerar en sammanfattning när den slutar. Meddelanden använder serverposterna och Telegram-meddelandena är på spanska.

## GPU acceleration och HDR

HWEncoderX testar varje GPU med installerad drivrutin och kodare. Tillgängliga alternativ beror på enheten och filen. I Inställningar, välj en GPU eller använd automatisk uppgift. Varje fysisk GPU kan bearbeta ett videojobb åt gången. Intel QSV och VAAPI kan dela samma kort.

Omvandling kräver kompatibel avkodning, filtrering och kodning. Kopieringsläge behåller videon utan omkodning. GPU-acceleration visar aktivitet, resurser och kompatibilitetsdetaljer. Optionell kalibrering använder klipp från biblioteket.

För HDR10, HDR10+ och Dolby Vision, kontrollera den tillgängliga bevarandevägen. Dolby Vision 8.1 och HDR10+ kräver verifierad 10-bitars HEVC i MKV. Profiler med förbättringslager kan kräva Håll video. För SDR-omvandling väljer du en tonkartläggningsmetod. Kontrollera utgångsområdet i resultatdetaljerna.

## Felsökning

| Symptom | Kontrollera |
| --- | --- |
| Mappen visas tom | Kontrollera NAS-fäste, ingångsväg och behörigheter. välj Refresh. |
| En video går inte in i köen | Granska den första matchande regeln, codecs, format, intervall och trösklar. |
| En ISO bearbetas inte | Kontrollera att ISO och codec för varje titel är aktiverad. Granska de föreslagna titlarna. |
| Rekordet visas på ett annat språk | Vänta på översättningen för att ladda. Kontrollera TMDB och datatillgänglighet för det språket. |
| En film behöver fortfarande identifiering | Bekräfta titeln och året i Bearbetad. För en serie, kontrollera också säsongen och avsnittet. |
| Ett jobb misslyckas när du bevarar HDR | Kontrollera tillgänglig väg och felinformation under Problem. |
| Besparingar visas utan extra ledigt utrymme | Minskningen jämför utgångsstorlekar med de behållna originalen. |
| Diagrammen visar noll | Kontrollera aktiva jobb. Transkodningsmetri återspeglar aktuell aktivitet. |

## Underhåll av språk

Språkvalet finns i `hwencoderx/static/index.html`. Skriptet `i18n.js` läser JSON-ordlistor från `static/locales/` och använder spanska som källspråk. Behåll platshållare som `{v1}` och kontrollera tillgänglighetsetiketter.

API:et tar emot `X-HWEncoderX-Language`. Modulen `catalog.py` kopplar språkkoden till TMDB:s språkinställning. Modulen `library.py` lagrar översättningarna i `localized_catalog`, separat från bekräftade poster. Hämtningen sker i bakgrunden. Vid tillfälliga fel görs ett nytt försök efter fem minuter.

Lägg till ett val, en JSON-ordlista och en språkinställning i `catalog.LANGUAGES` för ett nytt språk. Kontrollera språkbyte, sparade val, dynamiska meddelanden och mobilvyn. Testa en film och ett avsnitt med TMDB och lokala metadata.

```bash
python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

GPU-profil validering täcker tester och kvalitetsmätningar. Den tekniska referensen förklarar distribution, beroenden och konfigurationsvariabler. [GPU profil validering](validacion-perfiles-gpu.md) [Teknisk referens](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md)
