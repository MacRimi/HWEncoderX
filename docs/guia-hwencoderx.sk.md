# HWEncoderX · Sprievodca užívateľom a administrátorom

HWEncoderX spracováva videá a obrázky Blu-ray alebo UHD ISO vo vstupnom priečinku. Udržuje originál, overuje výsledok a ukladá ho vo výstupnom priečinku. Použite prehliadač na správu fronty a kontrolu spracovaných videí.

[Nastavenie servera](#nastavenie-servera) · [Aktualizácia HWEncoderX](#aktualizácia-hwencoderx) · [Jazyky](#jazyky) · [Pravidlá konverzie](#pravidlá-konverzie) · [Kvalita a veľkosť](#kvalita-a-veľkosť) · [Obrazy ISO](#obrazy-iso) · [Katalóg a metadáta](#katalóg-a-metadáta) · [Riešenie problémov](#riešenie-problémov)

## Nastavenie servera

HWEncoderX je dostupný pre Linux amd64 v registroch [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) a [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx). Použite Docker Compose alebo nainštalujte natívny kontajner LXC cez **OCI manager Apps v ProxMenux** na Proxmox VE 9.1 alebo novšom.

Oba registre ponúkajú rovnaký obraz. Príklady používajú `macrimi/hwencoderx:latest`. Pre GitHub použite `ghcr.io/macrimi/hwencoderx:latest`. Webové rozhranie sa spustí aj bez GPU a umožní vám prehliadať súbory a meniť nastavenia. Na spracovanie videí potrebujete kompatibilnú GPU. Ak používate NAS, pred spustením skontrolujte jeho pripojenie.

Pri prvom spustení HWEncoderX vytvorí účet `admin` s heslom nastaveným v `HWENCODERX_ADMIN_PASSWORD`. Použite 8 až 256 znakov. Heslo môžete vygenerovať príkazom `openssl rand -hex 32`.

| Funkcia | Cesta vnútri kontajnera | Príklad na hostiteľovi |
| --- | --- | --- |
| Originály | `/input`, len na čítanie | `./data/input` |
| Výsledky | `/output`, čítanie a zápis | `./data/output` |
| Konfigurácia, fronta a vyrovnávacia pamäť | `/config`, čítanie a zápis | `./data/config` |

Používateľ aplikácie (UID 10001) potrebuje prístup ku GPU a oprávnenia uvedené v tabuľke. Pri aktualizácii zachovajte `/config`. Obsahuje front v `/config/queue.sqlite3`, prihlasovacie údaje v `/config/providers.json` a obrázky v `/config/artwork`.

### Docker Compose

V adresári projektu skopírujte [.env.example](https://github.com/MacRimi/HWEncoderX/blob/main/.env.example) do `.env`. Nastavte `HWENCODERX_ADMIN_PASSWORD`, `INPUT_PATH`, `OUTPUT_PATH` a `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. Pre prístup z iného zariadenia nastavte `BIND_ADDRESS` na lokálnu IP adresu servera.

Pre Intel alebo AMD pridajte `COMPOSE_FILE=compose.yaml:compose.dri.yaml` do `.env` a nastavte skupiny video a render. Na spustenie samotného webového rozhrania použite základnú konfiguráciu.

```bash
docker compose pull
docker compose up -d --no-build
```

Pre NVIDIA nastavte na hostiteľovi NVIDIA Container Toolkit, prostredie NVIDIA a špecifikáciu CDI. Pridajte [compose.nvidia.yaml](https://github.com/MacRimi/HWEncoderX/blob/main/compose.nvidia.yaml).

```bash
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### ProxMenux · OCI manager Apps

Na uzle Proxmox otvorte [OCI manager Apps](https://proxmenux.com/sk/docs/oci-manager/) a zvoľte inštaláciu obrazu mimo katalógu. Vyberte možnosť vložiť súbor Compose do terminálu, vložte tento blok a stlačte Ctrl+D.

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

1. Cestu k `.env` nechajte prázdnu a na výzvu `HWENCODERX_ADMIN_PASSWORD` zadajte úvodné heslo. Vyberte **rozšírenú inštaláciu**.
2. V časti **ďalšie cesty** pripojte adresáre uzla do `/input` a `/output`. Pre `/input` povoľte iba čítanie. Pre `/config` vytvorte trvalý zväzok.
3. Ak chcete spustiť iba webové rozhranie, preskočte priradenie zariadení. V časti [zariadenia](https://proxmenux.com/sk/docs/oci-manager/hardware/) pridajte vykresľovací uzol Intel alebo AMD (napríklad `/dev/dri/renderD128`) alebo vyberte prostredie NVIDIA s knižnicami ovládača hostiteľa. Pred vytvorením LXC skontrolujte oprávnenia.

V prehliadači otvorte port `8098` na adrese `BIND_ADDRESS` pre Docker alebo na IP adrese LXC pre ProxMenux. Prihláste sa a skontrolujte GPU v časti akcelerácie GPU. Pri prístupe mimo lokálnej siete použite HTTPS cez reverzný proxy server.

### Správcovia

Prihláste sa ako `admin` s úvodným heslom. V časti **Nastavenia → Správcovia** vyberte pri svojom mene možnosť **Zmeniť heslo**, dvakrát zadajte nové heslo a uložte ho. Všetky relácie účtu sa ukončia. Znova sa prihláste s novým heslom.

Môžete pridať správcov a odstrániť iné účty. V bočnom paneli použite **Odhlásiť sa**. Odtlačky hesiel sa ukladajú do `/config/admins.json`. Po vytvorení súboru môžete úvodné heslo odstrániť z `.env`.

## Aktualizácia HWEncoderX

<span id="prechod-na-hwencoderx-40"></span>

Ak chcete zostať pri verzii 3, nastavte v pôvodnej konfigurácii `macrimi/hwencoderx:3.0`.

### Z verzie 3

1. Ak používate `latest`, pozastavte automatické aktualizácie. Uložte pôvodný súbor Compose alebo príkaz na spustenie a poznačte si cesty pre `/input` a `/output`. Počkajte na dokončenie úlohy a zastavte verziu 3. `docker compose stop` (Compose) · `docker stop hwencoderx` (Docker).
2. Nainštalujte 4.0 do nového adresára podľa časti [Nastavenie servera](#nastavenie-servera). Originály pripojte do `/input` iba na čítanie. Vyberte samostatný výstupný adresár mimo vstupného adresára. Ak boli cesty rovnaké, ponechajte kópie `_HEVC` mimo vstupu, aby sa znova nespracovali.
3. Vytvorte trvalý zväzok pre `/config` a nastavte úvodné heslo v `HWENCODERX_ADMIN_PASSWORD`. Pre Compose použite súbory verzie 4.0 a v `.env` nastavte `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. Pri [`docker run`](https://github.com/MacRimi/HWEncoderX#docker-run) zvoľte nový názov, napríklad `hwencoderx-v4`, aby ste zachovali pôvodný kontajner.
4. Prihláste sa cez port `8098` a skontrolujte GPU. Znova vytvorte pravidlá v **profile konverzie** a nastavte Telegram v **nastaveniach**. Pred zapnutím automatického režimu vyskúšajte jedno video.

Ak sa chcete vrátiť k verzii 3, zastavte 4.0 a spustite pôvodný kontajner príkazom `docker compose start` v pôvodnom projekte alebo `docker start hwencoderx`, ak ste použili tento názov.

### Zo staršieho obrazu 4.0

Počkajte na dokončenie úloh, zastavte službu a zálohujte `/config`. Zachovajte pripojenia a nastavenia GPU. Ak už existuje `/config/admins.json`, zachovajte účty. Ak ste používali spoločný kľúč, nahraďte `HWENCODERX_TOKEN` premennou `HWENCODERX_ADMIN_PASSWORD` a pred spustením nastavte nové heslo.

Použite aktualizované súbory Compose a zopakujte príkazy z časti [Nastavenie servera](#nastavenie-servera). Pri `docker run` vytvorte kontajner znova s rovnakými pripojeniami. V ProxMenux upravte prostredie LXC pred aktualizáciou obrazu.

## Jazyky

Použite volič v hornom pravom rohu pre zmenu jazyka rozhrania bez opätovného načítania. Menu zvýrazňuje aktívny jazyk. Pomocou klávesov so šípkami pre navigáciu, Zadajte pre potvrdenie a uniknúť zavrieť. Prispôsobia sa aj dátumy, desatinné čísla, názvy krajín a názvy jazykov. Prehliadač si pamätá na výber. Pri vašej prvej návšteve používa HWEncoderX prvý podporovaný jazyk prehliadača a spadá späť do španielčiny.

| Jazyk | Kód rozhrania | TMDB locale |
| --- | --- | --- |
| Español | es | es-ES |
| English | en | en-US |
| Deutsch | de | de-DE |
| Français | fr | fr-FR |
| Italiano | it | it-IT |
| Português | pt | pt-PT |
| Slovenčina | sk | sk-SK |
| Svenska | sv | sv-SE |

### Čo sa zmení pri výbere jazyka

- **Rozhranie.** Menu, ovládacie prvky a správy sa menia, keď sú k dispozícii preklady. Názvy súborov, pravidiel a zariadení sú dáta. Externé nástroje môžu vrátiť technické správy v pôvodnom jazyku.
- **Spracované.** TMDB vyhľadávanie a metadáta používajú jazyk prehliadača. Knižnica získa potvrdené zhody pomocou ID TMDB. Môžete vidieť uložený záznam, zatiaľ čo prekladateľské zaťaženie. cache zabraňuje opakovaným dotazom pri obnovovaní.
- **Nové úlohy.** Manuálne výbery a skeny prehliadača používajú vybraný jazyk pri pridávaní úlohy. Automatické skeny používajú jazyk aktívny, keď umožňujete automatický režim. Nové potvrdené záznamy používajú jazyk dotazu.
- **Existujúce súbory.** Zmena rozhrania zachová cesty, potvrdené zápasy, NFO súbory a umelecké diela. Dva prehliadače môžu zobraziť rôzne tituly pre ten istý film. Osobné metadáta a miestne NFO súbory uchovávajú svoj pôvodný text.
- **Audio a titulky.** Každé pravidlo vyberá tieto skladby samostatne. Môžete použiť rozhranie v angličtine a udržať len španielsky zvuk.

Ak TMDB chýba preklad, záznam môže zobraziť pôvodný názov, prázdny popis alebo existujúce dáta. Dostupnosť sa líši podľa filmu a epizód.

## Prvá úloha

1. Otvorte zrýchlenie GPU a skontrolujte, či je karta pripravená. Použite GPU na opakovanie testov po aktualizácii ovládača alebo obrázku.
2. V profile konverzie vytvorte pravidlo a vyberte vstupné formáty a kodeky. Nastavte prevádzku, kvalitu a stopy.
3. Prejdite do súborov a vyberte Obnoviť. Otvorte video pre preskúmanie jeho detailov. Použite nastavenia testovania pre porovnanie klipu alebo procesu pre frontu súboru.
4. Postupujte podľa úlohy v činnosti. Keď sa skončí, otvorte riadok v dokončenom vidieť záznam a spracovanie detaily.
5. V Spracovanom, prehodnoťte výsledok, úspory a stav identifikácie. Stiahnite si súbor alebo spustite novú verziu.

Skenovať priečinok v aktívnych frontoch oprávnených súborov. Obnoviť súbory aktualizuje inventár. Automatické kontroly režimu pre nové súbory každých 30 sekúnd. Vypnúť vypnutie zastaví nové skeny a umožní dokončiť úlohy v čakacom rade.

Radové skupiny pracovných miest do Active, Completed, Issues and Skipped. Problémy ukazujú chyby a zrušenia. Preskočené obsahuje súbory vylúčené pravidlami alebo kritériami sporenia.

## Pravidlá konverzie

Aktívne pravidlá bežia zhora nadol. Uplatňuje sa prvé pravidlo zodpovedajúce vstupnému formátu, kodeku, dynamickému rozsahu, veľkosti a hraniciam dátového toku. Ak sa žiadny nezhoduje, HWEncoderX používa predvolený profil alebo preskočí súbor podľa vašej preferencie.

| Činnosť | Výsledok | Príklad |
| --- | --- | --- |
| Previesť video | Kód s vybraným kodek a konfigurovať filtre, rozlíšenie a farbu | H.264 a H.265 |
| Rekomprimovať video | Re-encode s pôvodnými kodek a video vlastnosti | HEVC 4K a HEVC 4K |
| Udržať video | Skopírujte video s vybranými skladbami a kontajnerom | Odstrániť nežiaduce zvukové stopy zo súboru MKV |

### Vzorové pravidlá

| Článok | Vstup | Činnosť |
| --- | --- | --- |
| H.264 a H.265 | MKV s H.264 | Previesť na HEVC v MKV pri pôvodnom rozlíšení |
| Blu-ray AVC | ISO s H.264 | Previesť na HEVC v MKV s vybranými zvukovými a titulkami |
| UHD | ISO alebo MKV s HEVC | Rekomprimovať a zachovať dynamický rozsah |
| Vyberte jazyky | MKV s kodekom, ktorý si chcete nechať | Udržať video a filtrovať stopy |

Nastavte výstupné rozlíšenie pod Konvertovať video. Udržujte pôvodné zachováva rozmery videa. Rozlíšenie rešpektuje pomer strán. Pre prepletený materiál skontrolujte deinterlacing a otestujte klip pred spracovaním série.

### Stopy a kontajnery

MKV podporuje viac typov zvuku a titulkov. Nekompatibilná trať MP4 môže vyžadovať MKV. HWEncoderX skopíruje vybrané skladby v pôvodných kodekoch. Ak filter odstráni každú platnú audio skladbu, aplikácia vás požiada o preskúmanie výberu.

Každá skladba je filtrovaná jeho deklarovaným jazykom. Stopy s neznámym jazykom sú zachované. Môžete pridať jazykové kódy v profile. Ak je predvolený zvuk vylúčený, prvý zadržaný zvuk so známym jazykom sa môže stať predvoleným.

## Kvalita a veľkosť

**Automatický · Štandard používa vstupné hodnoty pre kóder a typ videa**. Uprednostňujete kvalitu detailov. Uprednostňujete kompresiu s cieľom dosiahnuť väčšie úspory. Manuál vám umožňuje vybrať hodnotu enkoderu. Rovnaké číslo má rôzne významy v Intel QSV, NVIDIA NVENC a AMD VAAPI.

Úspory závisia od materiálu, predchádzajúcej kompresie, GPU a zadržaných skladieb. Na porovnanie výsledkov použite reprezentatívnu scénu z rovnakého zdroja.

### Perceptuálny režim

Perceptuálny režim HWEncoderX využíva VMAF pri konverzii alebo opätovnej kompresii videa podľa vašej obrazovky a vzdialenosti sledovania. GPU zakóduje scény z pôvodného videa s rôznymi nastaveniami. Kódovací modul porovná ukážky a hľadá nastavenie, ktoré pri dodržaní limitov kvality ušetrí najviac miesta.

**[Vypočítajte vzdialenosť a skontrolujte limity kvality](modo-perceptual.md)**

Ak žiadne nastavenie nezmenší video H.265 pri dodržaní limitov kvality, HWEncoderX skontroluje zvukový filter. Ak filter odstráni stopy, program skopíruje pôvodné video a uloží vybrané stopy len vtedy, ak je výsledný súbor menší. Ak zostanú všetky zvukové stopy, úloha sa preskočí.

### Ciele kompresie

- **Redukcia pôvodného dátového toku.** 25% zníženie na 20 Mbps video nastaví 15 Mbps video cieľ.
- **Maximálny priemerný dátový tok.** Nastavte cieľ video v Mbps.
- **Maximálna celková veľkosť.** Zahŕňa video, zadržané stopy a kontajner.

Aplikácia zmeria výsledok a zaznamená splnenie cieľa. Pri samostatnom videu vynechá výstup, ak sa zvýši veľkosť súboru alebo dátový tok videa. Percepčný režim vyžaduje aj menší súbor a cieľovú kvalitu vzoriek. Pre tituly ISO platia pravidlá v nasledujúcej časti.

### Porovnanie

Otvorte video v súboroch a vyberte testovacie nastavenia. Vyberte scénu, trvanie a prevádzku. Obe verzie používajú rovnaký klip iba videa. Vystrihnutie sa môže zladiť s kľúčovými rámmi. Porovnajte snímky, prehrajte klipy alebo si ich stiahnite. Ukladanie vzorky sa môže líšiť od celého filmu.

## Obrazy ISO

1. Umiestnite Blu-ray alebo UHD ISO do vstupného priečinka a zapnite ISO v príslušnom pravidle.

    !!! note "Poznámka"
        **HWEncoderX** podporuje iba nešifrované obrazy ISO. Nedešifruje disky ani neodstraňuje ochranu proti kopírovaniu.

2. Vyberte vstupné kodeky, ktoré chcete prijať. HEVC ISO vyžaduje pravidlo akceptujúce HEVC.
3. Otvorte nešifrovanú ISO v súboroch. Preskúmajte navrhované tituly, audio a titulky. Môžete tiež zobraziť všetky tituly a vybrať si, ktoré z nich spracovať.
4. Vyberte proces pomocou profilu. Automatické skenovanie vyberá navrhované názvy, ktoré zodpovedajú povoleným kodekom.

Motor extrahuje každý titul do dočasného súboru a uplatňuje prvé zodpovedajúce pravidlo. Udržujte video kopíruje pôvodný prúd. Konvertovať a Recompress produkovať overený kód, aj keď výstup rastie alebo chýba vnímavý cieľ. Práca hlási varovanie.

Vnímavá analýza uprednostňuje najmenšiu možnosť, ako splniť cieľ a ušetriť priestor. Ak len väčšie výsledky spĺňajú cieľ, vyberie najmenší z nich. Ak žiadny z nich spĺňa cieľ, uprednostňuje najvyššiu meranej kvality medzi menšími výstupmi. Ak všetci rastú, vyberie najvyššiu nameranú kvalitu. Keď analýza vyprší čas, práca oznamuje, že používa Prvoradú kvalitu.

### Identifikácia epizód

Systém interpretuje názov disku, dotazy TMDB, číta tituly na obrazovke a môže použiť index špecifický pre vydanie. Index sa zhoduje s playlistom, veľkosťou a trvaním do sezóny a epizód. Objednávka disku sa môže líšiť od objednávky vysielania.

Identifikovaná séria je organizovaná show a sezóna.

```text
Series/Serie 01/
  Séria 01/
    Serie 01 S01E06.mkv
```

Ak je zhoda neistá, názov čaká na identifikáciu v Spracované. Otvorte záznam a potvrdiť epizódu. Indexy vydania sú uložené v `/config/disc-index/`.

## Katalóg a metadáta

Oficiálne obrazy oboch registrov obsahujú aplikačný kľúč TMDB pre HWEncoderX. Filmy a epizódy môžete vyhľadávať a získavať ich údaje a obaly bez účtu TMDB alebo vlastného kľúča. Kľúč projektu je verejný a možno ho získať z obrazu. Server vyhľadáva v TMDB vo vybranom jazyku a opakovane používa uložené obrázky. V časti **Nastavenia → Katalóg a metadáta** nájdete stav TMDB a možnosť **Skontrolovať pripojenie**. Pole na zadanie kľúča sa zobrazí len vtedy, keď server nemá prístup.

- **Automatický · Presný názov a rok.** Overené zápasy umožňujú export výstupných organizácií a metaúdajov. Ambiciózne výsledky vyžadujú preskúmanie.
- **Recenzia v Spracované.** Otvorte záznam, hľadať názov, skontrolujte rok a zadajte sezónu a epizódu pre sériu. Potvrdiť zápas a vybrať, kedy exportovať alebo organizovať.

Export metaúdaje vytvára NFO súbory a obrázky vedľa videa. Organizujte výstupné skupiny výsledkov podľa obsahu a exportujú záznam. Kompatibilné knižnice si môžu prečítať tieto samostatné súbory.

Aplikácia uchováva existujúce súbory a obrázky NFO. Ukladá a znovu používa plagáty a epizódy. Obnoviť metadáta vyhľadávať nevybavené zápasy a aktualizácie záznamov, ktoré potrebujú novú katalógovú recenziu.

Dáta a umelecké diela pochádzajú z TMDB. HWEncoderX používa TMDB API a nie je schválený ani certifikovaný TMDB.

### Pomoc umelej inteligencie

AI je voliteľná. V Nastaveniach nakonfigurujte poskytovateľa dokončenia HTTPS chat, jeho model a kľúč API. Uložte nastavenia, skontrolujte pripojenie a povoľte pomoc AI. V časti **Model** vyberte model poskytovateľa. Ak zoznam nie je dostupný, zadajte názov ručne.

UI navrhuje názov a rok od názvu súboru. Pomáha manuálnym vyhľadávaním a identifikácii ISO pri zlyhaní pravidelného vyhľadávania. TMDB poskytuje potvrdený záznam. Rozpoznávanie textu na obrazovke beží lokálne. Žiadosť UI posiela názov súboru.

### Telegram

V Nastaveniach → Upozornenia na telegram, zadajte token bota a ID chatu alebo kanála. Vyberte udalosti, zapnite upozornenia a uložte. Pri prvom zapnutí upozornení bot odošle uvítaciu správu s logom HWEncoderX. Logo môžete uložiť a použiť ako profilový obrázok bota v @BotFather. Ak ho chcete dostať znova, vyberte **Odoslať test**.

Doplňujúca správa môže obsahovať umelecké diela, formáty, GPU, veľkosť vstupov a výstupov a zmenu veľkosti. Váha titulov ISO vygeneruje jeden súhrn po dokončení. Oznámenia používajú serverové záznamy a správy Telegram sú v španielčine.

## Zrýchlenie GPU a HDR

HWEncoderX testuje každý GPU s nainštalovaným ovládačom a encoderom. Dostupné možnosti závisia od zariadenia a súboru. V Nastaveniach vyberte GPU alebo použite automatickú priradenie. Každý fyzický GPU môže spracovať jednu video prácu naraz. Intel QSV a VAAPI môžu zdieľať rovnakú kartu.

Konverzia vyžaduje kompatibilné dekódovanie, filtrovanie a kódovanie. Kopírovať režim zachová video bez opätovného kódovania. GPU akcelerácia ukazuje aktivitu, zdroje a podrobnosti o kompatibilite. Voliteľné kalibrácia používa klipy z knižnice.

Pre HDR10, HDR10+ a Dolby Vision skontrolujte dostupnú cestu konzervácie. Dolby Vision 8.1 a HDR10+ vyžadujú overené 10-bitové HEVC v MKV. Profily s vrstvami vylepšenia môžu vyžadovať Keep video. Pre konverziu SDR vyberte metódu mapovania tónu. Skontrolujte výstupný rozsah v detailoch výsledku.

## Riešenie problémov

| Symptómy | Skontrolovať |
| --- | --- |
| Priečinok sa zdá prázdny | Skontrolujte NAS pripojenie, vstupnú cestu a práva. Vyberte Obnoviť. |
| A video does not enter the queue | Preskúmajte prvé pravidlo párovania, kodeky, formáty, rozsah a prahové hodnoty. |
| ISO sa nespracúva | Skontrolujte, či ISO a kodek pre každý názov sú povolené. Prečítajte si navrhované názvy. |
| Záznam sa objavuje v inom jazyku | Počkajte, kým sa preklad načíta. Skontrolujte TMDB a dostupnosť dát pre tento jazyk. |
| Film stále potrebuje identifikáciu | Potvrďte názov a rok v Spracované. Pre sériu, tiež skontrolujte sezónu a epizódu. |
| Práca zlyhá pri zachovaní HDR | Skontrolujte dostupnú cestu a údaje o chybe v rámci problémov. |
| Úspory sa objavujú bez dodatočného voľného miesta | Redukcia porovnáva veľkosť výstupu s ponechanými originálmi. |
| Grafy ukazujú nulu | Kontrola aktívnych pracovných miest. Transkódovacie metriky odrážajú súčasnú aktivitu. |

## Údržba prekladov

Výber jazyka sa nachádza v `hwencoderx/static/index.html`. Skript `i18n.js` načíta slovníky JSON z `static/locales/` a používa španielčinu ako zdrojový jazyk. Zachovajte zástupné symboly, napríklad `{v1}`, a skontrolujte popisy pre čítačky obrazovky.

API prijíma `X-HWEncoderX-Language`. Modul `catalog.py` priradí kód jazyka k miestnym nastaveniam TMDB. Modul `library.py` ukladá preklady do `localized_catalog` oddelene od potvrdených záznamov. Sťahovanie prebieha na pozadí. Pri dočasnej chybe sa zopakuje po piatich minútach.

Ak chcete pridať jazyk, vytvorte možnosť v ponuke, slovník JSON a položku v `catalog.LANGUAGES`. Overte prepínanie, uloženie jazyka, dynamické správy a mobilné zobrazenie. Otestujte film a epizódu s TMDB a miestnymi metadátami.

```bash
python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

Validácia profilu GPU zahŕňa testy a merania kvality. Technická referencia vysvetľuje zavedenie, závislosti a konfiguračné premenné. [Overenie profilu GPU](validacion-perfiles-gpu.md) [technický odkaz](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md)
