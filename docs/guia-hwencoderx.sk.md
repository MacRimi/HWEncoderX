# HWEncoderX · Používateľská a správcovská príručka

HWEncoderX konvertuje videá a obrazy ISO z diskov Blu-ray a UHD pomocou GPU servera. Originály číta z jedného priečinka, každý výsledok skontroluje a uloží ho do iného. Originály sa nikdy nemenia ani neodstraňujú.

Príručka sleduje postup používania: inštalácia aplikácie, konverzia prvého videa, vytvorenie pravidiel a spustenie frontu s jednou alebo viacerými GPU. Ak hľadáte riešenie konkrétneho hlásenia, pozrite si časť [Riešenie problémov](#riešenie-problémov).

## Nastavenie servera

Na konci tejto časti aplikácia odpovedá na porte 8098, číta originály a môže ukladať výsledky. Nainštalovať ju možno dvoma spôsobmi:

- **V Proxmox VE 9.1 alebo novšom** z katalógu [OCI manager Apps v ProxMenux](#proxmenux-oci-manager-apps). Vytvorí sa kontajner LXC a Docker nie je potrebný.
- **Na serveri Linux amd64 s Dockerom** pomocou [Docker Compose](#docker-compose).

V oboch prípadoch sa používajú tri priečinky:

| Obsah | Cesta v kontajneri | Prístup |
| --- | --- | --- |
| Originály | `/input` | Iba na čítanie |
| Výsledky | `/output` | Čítanie a zápis |
| Nastavenia, front, účty a obaly | `/config` | Čítanie a zápis |

Vstup a výstup musia byť nezávislé priečinky: žiadny z nich nesmie byť vnútri druhého. Priečinok `/config` sa pri aktualizácii zachováva a odporúča sa zahrnúť ho do záloh.

Rozhranie funguje aj bez GPU. Umožňuje prezerať súbory, meniť nastavenia a používať operáciu **Zachovať video**. Na konverziu alebo opätovnú kompresiu je potrebná GPU kompatibilná s Intel Quick Sync, NVIDIA NVENC alebo VAAPI.

### ProxMenux OCI manager Apps

HWEncoderX je jednou z aplikácií katalógu. Sprievodca navrhne všetky hodnoty a pýta sa iba na priečinky, sieť a GPU.

**Skôr než začnete**

- Priečinok s videami musí byť dostupný na uzle Proxmox. Ak je na NAS, najprv pripojte zdieľaný priečinok k uzlu.
- Ak chcete používať karty NVIDIA, nainštalujte na uzol ovládač a NVIDIA Container Toolkit. [Inštalátor NVIDIA v ProxMenux](https://proxmenux.com/sk/docs/oci-manager/hardware/) pripraví oboje.

**Inštalácia**

1. V ponuke ProxMenux otvorte **Správca OCI aplikácií (Technology Preview)** a zvoľte **Hľadať aplikácie**. Zadajte `HWEncoderX` a vyberte aplikáciu. Nájdete ju aj v časti **Všetky aplikácie** v kategórii **Médiá a streaming**. Ak sa nezobrazuje, použite **Aktualizovať katalóg**.
2. Zvoľte **Inštalovať so štandardnými nastaveniami**.
3. Odpovedzte na otázky sprievodcu:

    | Otázka | Čo zadať |
    | --- | --- |
    | **Úložisko pre kontajner a jeho údaje** | Úložisko Proxmoxu, v ktorom sa vytvorí kontajner. Zobrazí sa, iba ak ich je viac. |
    | **Cesta na hostiteľovi pre /input** | Priečinok uzla s originálmi. Predvolená hodnota je `/mnt/oci-shared/hwencoderx/input`. Pripojí sa iba na čítanie. |
    | **Kde uchovávať /output** | **Trvalé úložisko aplikácie (zahrnuté v zálohách)** vytvorí disk s veľkosťou 128 GB, ktorú možno upraviť. **Adresár na serveri (nie je v zálohách Proxmoxu)** ukladá výsledky do priečinka uzla, napríklad na NAS. |
    | Adresa IPv4 | DHCP alebo pevná adresa. |
    | **GPU na spracovanie videa** | Karty, ktoré kontajner dostane, podľa nasledujúcej tabuľky. |
    | **Spúšťať spolu so spustením Proxmoxu** a **Spustiť po dokončení** | Či sa má kontajner spúšťať s uzlom a po skončení inštalácie. |
    | Watchdog | Či má ProxMenux aplikáciu po zlyhaní reštartovať. |

4. Ak sprievodca ponúkne nastavenie prístupu k výstupnému priečinku, potvrďte ho. Ak upozorní, že HWEncoderX nemôže čítať originály, poznačte si cestu a nastavte [oprávnenia priečinkov](#oprávnenia-priečinkov).
5. Skontrolujte **Zhrnutie inštalácie** a potvrďte ho.

Na konci sa zobrazí adresa aplikácie, používateľ `admin` a jeho náhodne vygenerované **Heslo**. Uložte si ho na [prvé prihlásenie](#správcovia).

**Ktorú GPU zvoliť**

Sprievodca ponúka iba možnosti, ktoré uzol umožňuje, a navrhne najúplnejšiu z nich.

| Možnosť | Karty, ktoré kontajner dostane |
| --- | --- |
| **Intel Quick Sync / AMD VA-API** | Všetky karty Intel a AMD |
| **NVIDIA NVENC** | Všetky karty NVIDIA v uzle |
| **Intel / AMD + NVIDIA** | Všetky uvedené |
| **Iba webové rozhranie (bez GPU)** | Žiadne. Možno ich pridať neskôr. |

Ak má niektorá karta NVIDIA zostať voľná pre inú aplikáciu, [rezervujte ju v HWEncoderX](#rezervovanie-gpu).

Voľba **Inštalovať s pokročilým nastavením** umožňuje určiť aj počiatočné heslo, jadrá, pamäť, veľkosť diskov, sieť a pridelené karty Intel alebo AMD. Predvolene sa vytvorí neprivilegovaný kontajner s 2 jadrami, 2 GB pamäte, 8 GB systémovým diskom a 8 GB zväzkom pre `/config`.

Tú istú aplikáciu možno nainštalovať aj z karty **Menux** v ProxMenux Monitor.

### Docker Compose

Obraz sa zverejňuje na [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) ako `macrimi/hwencoderx:latest` a v [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) ako `ghcr.io/macrimi/hwencoderx:latest`. V oboch registroch je rovnaký.

**Príprava inštalačného priečinka**

```bash
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

Príkaz uloží počiatočné heslo účtu `admin` do súboru `.env`. V tom istom súbore môžete nastaviť cesty a identifikátory skupín na serveri. Ak zmeníte výstupný priečinok, prideľte používateľovi 10001 právo zapisovať doň.

| Premenná | Hodnota |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Počiatočné heslo používateľa `admin`, 8 až 256 znakov |
| `BIND_ADDRESS` | IP adresa servera v lokálnej sieti. S hodnotou `127.0.0.1` je prístup možný iba zo samotného servera. |
| `INPUT_PATH`, `OUTPUT_PATH` | Priečinky s originálmi a s výsledkami |
| `MEDIA_GID` | Číselné ID skupiny, ktorá môže čítať originály |
| `RENDER_GID`, `VIDEO_GID` | Číselné ID skupín zariadení Intel a AMD, ktoré zistíte príkazom `stat -c '%n %g' /dev/dri/*` |

Ak chcete použiť existujúce priečinky s videami, pridajte do súboru `.env` tieto riadky a upravte cesty.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

Vyberte kartu podľa svojho hardvéru a celý príklad skopírujte do súboru s názvom `compose.yaml` vedľa súboru `.env`.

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

=== "Iba webové rozhranie (bez GPU)"

    ```yaml
    --8<-- "web.yaml"
    ```

NVIDIA vyžaduje na serveri ovládač, NVIDIA Container Toolkit a jeho špecifikáciu CDI. Compose obmedzuje aplikáciu na 2 jadrá a 2 GB pamäte. Pri viacerých GPU zvýšte hodnoty `HWENCODERX_CPUS` a `HWENCODERX_MEMORY`.

**Stiahnite obraz a spustite aplikáciu**

```bash
docker compose pull
docker compose up -d
```

### Oprávnenia priečinkov

HWEncoderX beží pod neprivilegovaným používateľom, ktorý musí mať možnosť čítať originály a zapisovať do výstupu. Jeho číslo závisí od inštalácie:

| Inštalácia | Používateľ z pohľadu servera |
| --- | --- |
| Docker | `10001` |
| ProxMenux, neprivilegovaný kontajner | `110001` |

V neprivilegovanom kontajneri Proxmox pripočíta k číslu každého používateľa 100000. Používateľ 10001 v aplikácii je preto na uzle používateľom 110001.

Pravidlá ACL dajú tomuto používateľovi prístup bez zmeny vlastníka a oprávnení ostatných. Nahraďte cesty a spustite tieto príkazy na uzle Proxmox. Ak chýba `setfacl`, nainštalujte balík `acl`.

```bash
# Čítanie originálov
setfacl -R -m u:110001:rX /mnt/videos
setfacl -R -d -m u:110001:rX /mnt/videos

# Čítanie a zápis výstupu
setfacl -R -m u:110001:rwX /mnt/konvertovane
setfacl -R -d -m u:110001:rwX /mnt/konvertovane
```

Druhý riadok každej dvojice nastaví rovnaké oprávnenie aj pre súbory pridané neskôr. V Dockeri použite `10001` namiesto `110001`.

Pamätajte na tieto prípady:

- **Nadradené priečinky.** Používateľ musí mať možnosť prejsť všetkými priečinkami cesty. Ak je niektorý z nich uzavretý, použite naň `setfacl -m u:110001:x`.
- **Zdieľané priečinky CIFS/SMB.** Oprávnenia sa určujú pri pripojení, a to voľbami `uid=110001,gid=110001` alebo `file_mode` a `dir_mode`.
- **Zdieľané priečinky NFS.** Oprávnenia sa prideľujú na NAS.
- **ZFS.** Dataset potrebuje `acltype=posixacl`.

Priečinky, ktoré vytvorí ProxMenux počas inštalácie, majú správneho vlastníka.

### Správcovia

Otvorte `http://`, za ktorým nasleduje adresa servera a port `8098`. Prihláste sa ako `admin` s počiatočným heslom.

V časti **Nastavenia → Správcovia**:

- Pri svojom účte vyberte **Zmeniť heslo**. Dvakrát zadajte nové heslo (8 až 256 znakov) a vyberte **Uložiť**. Všetky relácie účtu sa ukončia. Znova sa prihláste s rovnakým menom a novým heslom.
- **Pridať správcu** vytvorí ďalší účet s rovnakými oprávneniami.
- **Odstrániť** odstráni účet a ukončí jeho relácie. Pri účte, cez ktorý ste prihlásení, sa nezobrazuje.

Počiatočné heslo sa používa, iba kým neexistuje `/config/admins.json`. Relácia sa ukončí 30 minút po zatvorení alebo skrytí stránky, najneskôr však po 12 hodinách.

### Prístup cez HTTPS

Ak sa chcete pripájať mimo lokálnej siete, sprístupnite aplikáciu cez reverzný proxy server s HTTPS a nastavte `HWENCODERX_SECURE_COOKIES=1`. S touto premennou prehliadač posiela reláciu iba cez šifrované pripojenia. Priame prihlásenie cez `http://` potom prestane fungovať.

- **ProxMenux.** Otvorte **Spravovať nainštalované aplikácie OCI**, vyberte HWEncoderX, **Upraviť: upraviť zdroje, sieť, cesty a GPU** a **Premenné**.
- **Docker Compose.** Pridajte premennú do `.env` a znova spustite `docker compose up -d`.

`FORWARDED_ALLOW_IPS` určuje adresu proxy servera. Pri Dockeri použite adresu, ktorú vidí kontajner: bránu jeho siete Docker, ak proxy beží na serveri, alebo IP adresu kontajnera s proxy. Aplikácia tak pri obmedzovaní pokusov o prihlásenie rozozná skutočnú adresu každého návštevníka.

<span id="prvá-úloha"></span>

## Spracovanie prvého videa

Týmto postupom skonvertujete jediný súbor a posúdite výsledok skôr, než spracujete celú knižnicu.

1. V časti **Akcelerácia GPU** skontrolujte, či má karta stav **Voľná**. **Skontrolovať GPU** zopakuje testy, napríklad po zmene ovládača.
2. V časti **Profil konverzie** skontrolujte predvolený profil: výstupný kodek, kvalitu a stopy. Ak niečo zmeníte, kliknite na **Uložiť profil**.
3. V časti **Súbory** kliknite na **Obnoviť** a otvorte video.
4. Kliknite na **Vyskúšať nastavenia**, ak chcete [porovnať scénu](#porovnanie), alebo na **Spracovať**, ak chcete skonvertovať celé video.
5. Priebeh sledujte v časti **Aktivita**. Po skončení sa video presunie medzi **Dokončené**.
6. V časti **Spracované** otvorte výsledok a pozrite si úsporu, stopy a údaje o titule. Odtiaľ ho možno stiahnuť alebo použiť **Spracovať znova**.

Názov výstupného súboru obsahuje formát, napríklad `Film_HEVC_SDR.mkv`. Ak majú dva originály rovnaký názov, napríklad `Film.avi` a `Film.mkv`, druhý výsledok dostane číslo. Ani nová verzia nenahrádza predchádzajúcu.

Ak sa názov a rok presne zhodujú s TMDB, výsledok sa uloží do priečinka príslušného filmu alebo seriálu pod názvom z [katalógu](#katalóg-a-metadáta).

**Čisté zmenšenie** porovnáva veľkosť výsledkov s veľkosťou ich originálov. Kým sú uložené oboje, miesto na disku sa neuvoľní.

## Pravidlá konverzie

Pravidlá umožňujú zaobchádzať s každým typom videa inak, napríklad konvertovať H.264 a video HEVC ponechať bez zmeny. Vytvárajú sa v časti **Profil konverzie** cez **+ Nové pravidlo**.

Každý súbor prechádza aktívnymi pravidlami zhora nadol a použije prvé, ktoré mu vyhovuje. **Ak nevyhovuje žiadne pravidlo** určuje, čo sa stane s ostatnými: **Použiť predvolený profil** alebo **Preskočiť súbor**.

Pravidlo má dve časti:

1. **Ktoré súbory spracovať.** Vstupné kontajnery a kodeky, dynamický rozsah, veľkosť a dátový tok. Voľba **Preskočiť videá, ktoré už zodpovedajú profilu** zabráni opätovnému kódovaniu videí, ktoré už majú zvolený formát. Neuplatní sa pri perceptuálnom režime ani pri cieli kompresie: v týchto prípadoch zrušte v položke **Vstupné kodeky videa** označenie kodekov, ktoré nechcete spracovať.
2. **Čo s nimi urobiť.** Operácia, výstupný formát, kvalita, stopy a [GPU](#viac-gpu-naraz).

| Operácia | Výsledok | Príklad |
| --- | --- | --- |
| **Konvertovať video** | Kóduje do zvoleného kodeku a umožňuje zmeniť rozlíšenie, farbu a filtre | H.264 na H.265 |
| **Znova komprimovať video** | Kóduje znova s kodekom a vlastnosťami originálu | HEVC 4K na HEVC 4K |
| **Zachovať video** | Skopíruje video bez opätovného kódovania a použije výber stôp a kontajnera | Odstránenie zvukových stôp z MKV |

Zmeny platia pre ďalšie úlohy a opakované pokusy. Video, ktoré už je vo fronte, si ponechá pravidlo a GPU platné v čase pridania. Pri tituloch z ISO sa pravidlo a GPU vyberajú pri ich extrahovaní. Ak chcete na video použiť nové, zvoľte **Zrušiť čakajúce** a potom **Vrátiť do frontu** v časti **Problémy**.

<span id="vzorové-pravidlá"></span>

### Príklady pravidiel

| Pravidlo | Vstup | Operácia a výstup |
| --- | --- | --- |
| H.264 na H.265 | MKV s H.264 | **Konvertovať video**, HEVC, MKV, pôvodné rozlíšenie |
| Blu-ray | ISO s H.264 | **Konvertovať video**, HEVC, MKV, zvolené jazyky |
| UHD | ISO alebo MKV s HEVC | **Znova komprimovať video**, dynamický rozsah zostane zachovaný |
| Výber jazykov | MKV s ľubovoľným kodekom | **Zachovať video** a filtrovať stopy |

**Od pravidla k prvej skúške: MKV H.265 so zvukom vo vašom jazyku**

1. V časti **Profil konverzie** → **+ Nové pravidlo** pomenujte pravidlo. Ako vstup vyberte iba MKV a H.265 / HEVC. Pravidlo umiestnite nad všeobecnejšie pravidlá, ktoré prijímajú rovnaké súbory.
2. Vyberte **Znova komprimovať video**, zapnite **Perceptuálny režim** a nastavte obrazovku a pozorovaciu vzdialenosť. Pri zvuku zvoľte **Filtrovať podľa jazykov** a svoj jazyk. Titulky nastavte samostatne. Vyberte **Uložiť pravidlo**.
3. V časti **Súbory** obnovte zoznam, otvorte zodpovedajúci MKV a skontrolujte názov pravidla. Pomocou **Vyskúšať nastavenia** porovnajte scénu s pohybom. Skontrolujte detaily a veľkosť, spracujte tento súbor a pred zapnutím automatického režimu overte zvukové stopy výstupu.

Ak pri celom súbore MKV s HEVC žiadne nastavenie nesplní požadovanú kvalitu aj úsporu, ale filter odstráni zvukovú stopu, pôvodné video sa skopíruje s vybranými stopami. Výstup sa uloží len vtedy, ak je menší. Ak sa nemá odstrániť žiadna zvuková stopa, súbor sa preskočí. Pre tituly ISO platí postup v časti o obrazoch diskov.

| Cieľ | Operácia | Kvalita a veľkosť |
| --- | --- | --- |
| Prispôsobiť obrazovke | **Konvertovať video** / **Znova komprimovať video** | **Perceptuálny režim** vyberie kvalitu a vypne ovládanie kvality aj limit kompresie. |
| Vybrať kvalitu | **Konvertovať video** / **Znova komprimovať video** | Automatická predvoľba alebo ručná kvalita s voliteľným kompatibilným cieľom kompresie. |
| Znížiť dátový tok videa o 25 % | **Konvertovať video** / **Znova komprimovať video** | Vypnite percepčný režim, vyberte zníženie dátového toku a zadajte 25. Pre použitie samotného cieľa vypnite režim kvality. |
| Odstrániť stopy bez prekódovania | **Zachovať video** | Vyberte kontajner a jazyky. Nastavenia kvality a dátového toku sa nepoužijú. |

Dostupné možnosti závisia od GPU, kodeku a farebnej hĺbky. Ručnú kvalitu môžete kombinovať s cieľom len vtedy, ak GPU túto kombináciu podporuje.

**Výstupné rozlíšenie** je dostupné pri operácii **Konvertovať video**. **Originál** zachová rozmery, zatiaľ čo limity ako 1080p zachovajú pomer strán. Znížením rozlíšenia sa video HDR konvertuje na SDR. Pri televíznych záznamoch alebo DVD s vodorovnými čiarami v pohybe zapnite **Odstrániť prekladanie** a vyskúšajte krátky úsek.

### Stopy a kontajnery

V časti **Zvuk a titulky** možno ponechať všetky stopy alebo zvoliť **Filtrovať podľa jazykov**. Filter používa jazyk uvedený v súbore a stopy bez známeho jazyka vždy ponechá. Ak sa vylúči predvolená zvuková stopa, nahradí ju prvá ponechaná zvuková stopa s určeným jazykom.

Ponechané stopy sa kopírujú bez opätovného kódovania. Ktoré z nich možno uložiť, závisí od kontajnera:

| Kontajner | Zvuk | Titulky |
| --- | --- | --- |
| **MKV** | Takmer všetky formáty. Zvuk LPCM z Blu-ray a DVD sa bezstratovo uloží ako štandardné PCM. | Textové a grafické titulky z Blu-ray a DVD. Textové titulky z MP4 sa uložia ako SRT. |
| **MP4** | AAC, AC-3, E-AC-3, MP3 a ALAC | Text MP4 |

MKV nepodporuje teletext, CEA-608, TTML ani XSUB. Ak zvolenú stopu nemožno do kontajnera uložiť, úloha nepokračuje a hlásenie uvedie, o ktorú stopu ide. Riešením je zvoliť MKV alebo vylúčiť jej jazyk.

### Preskočené videá

Preskočené video nie je chyba: aplikácia zistila, že sa nemá spracovať alebo že sa to neoplatí. V časti **Súbory** zobrazuje filter **Preskočené** dôvod pri každom videu. **Aktivita → Preskočené** obsahuje iba videá, ktoré sa vyradia až po zaradení do frontu, napríklad preto, že výstup je väčší než originál.

| Dôvod | Čo skontrolovať |
| --- | --- |
| Kontajner, vstupný kodek alebo dynamický rozsah je vypnutý | **Ktoré súbory spracovať** v pravidle alebo profile |
| Veľkosť alebo dátový tok vstupu nespĺňa podmienku | Limity v časti **Veľkosť a dátový tok vstupu** |
| **Znova komprimovať video** nie je pre kodek dostupné | Pre tento kodek použite **Konvertovať video**. V časti **Vstupné kodeky videa** je zobrazený sivou farbou. |
| Súboru nevyhovuje žiadne pravidlo | **Ak nevyhovuje žiadne pravidlo** |
| Už zodpovedá výstupnému profilu | **Preskočiť videá, ktoré už zodpovedajú profilu** |
| Súbor už obsahuje len zvolené stopy | Nie sú stopy, ktoré by sa dali odstrániť |
| Výstup je väčší alebo prekračuje dátový tok videa v origináli | Zvolená kvalita je pre tento súbor privysoká. Vyskúšajte **Uprednostniť kompresiu** alebo perceptuálny režim. |
| Žiadne nastavenie nespĺňa cieľ kvality a zároveň nezmenšuje veľkosť | Originál je pre danú obrazovku a vzdialenosť už veľmi komprimovaný |

Ak chcete spracovať súbor, ktorý pravidlá vylučujú, zmeňte pravidlo alebo profil, v časti **Súbory** kliknite na **Obnoviť** a potom na **Spracovať**. Ak sa video preskočilo až po zaradení do frontu, tlačidlo má názov **Skúsiť znova**.

<span id="zrýchlenie-gpu-a-hdr"></span>

## Viac GPU naraz

Ak je kariet viac, HWEncoderX konvertuje na každej jedno video. Nič netreba nastavovať: **Akcelerácia GPU** nájde a otestuje všetky karty, ktoré kontajner dostane, aj od rôznych výrobcov.

Položka **Videá naraz** sa zobrazí, keď je kariet viac než jedna. **Automaticky · Jedno na GPU** využíva všetky povolené karty. Nižší počet obmedzí zaťaženie servera. Každá GPU konvertuje iba jedno video, preto počet vyšší než počet kariet nepridá ďalšie úlohy.

| Stav | Význam |
| --- | --- |
| **Voľná** | Čaká na vhodnú úlohu. |
| **Konvertuje sa** | Spracúva video. |
| **Rezervovaná** | Nedostáva nové úlohy. |
| **Nedostupné** | Neodpovedá alebo neprešla testom kódovania. |
| **Kontroluje sa…** | Testujú sa jej funkcie alebo prebieha kalibrácia. |

Uvoľnená GPU prevezme najstaršiu úlohu, ktorú dokáže vykonať. Video, ktoré potrebuje zaneprázdnenú kartu, nezdržiava ostatné. **Zachovať video** a extrakcia titulov ISO nepoužívajú GPU a spracúvajú sa po jednom.

### Rezervovanie GPU

Rezervovaná karta zostáva voľná pre inú aplikáciu, napríklad pre multimediálny server. V časti **Akcelerácia GPU** vypnite jej prepínač. Ak práve konvertuje, dokončí rozpracované video a ďalšie už nedostane.

Rezervácia trvá, kým prepínač znova nezapnete. Ak sú rezervované všetky karty, front čaká.

### Výber GPU pre profil

Predvolene každé video používa prvú voľnú a kompatibilnú GPU. Ak chcete určitý typ videa posielať na konkrétne karty, otvorte pravidlo alebo predvolený profil a zmeňte položku **GPU na spracovanie** na **Vybrať GPU**. Označte jednu alebo viac kariet.

Videá HDR možno napríklad posielať na najvýkonnejšiu kartu a pre ostatné ponechať **Automaticky · Ľubovoľná povolená GPU**. Videá pravidla používajú iba označené GPU. Ak sú rezervované alebo neodpovedajú, videá čakajú.

Možnosť sa zobrazí pri dvoch a viacerých kartách a pri operácii **Zachovať video** nie je dostupná.

### Ak GPU prestane odpovedať

Keď konverzia zlyhá, aplikácia otestuje kartu pomocou vygenerovaného videa:

- **Karta neodpovedá.** Úloha sa vráti do frontu a pokračuje na inej kompatibilnej GPU. Karta prejde do stavu **Nedostupné**, kontroluje sa každých pár minút a úlohy začne znova dostávať hneď, ako odpovie. Telegram oznámi obe zmeny, ak je zapnutá voľba **Problémy**.
- **Karta funguje.** Problém je v súbore alebo v nastaveniach. Ak zlyhá príprava konverzie, vyskúša sa iná kompatibilná cesta, a ak nevyhovuje žiadna, video sa presunie medzi **Problémy**. Ak chyba nastane počas konverzie, video sa medzi **Problémy** presunie priamo.

Tá istá úloha sa z tohto dôvodu vráti do frontu najviac dvakrát.

### Pridanie alebo odobratie kariet

Ak v serveri vymeníte karty, prideľte ich aj kontajneru:

- **ProxMenux.** Otvorte **Spravovať nainštalované aplikácie OCI**, vyberte HWEncoderX a **Upraviť: upraviť zdroje, sieť, cesty a GPU**. V časti **Zrýchlenie** vyberte príslušnú možnosť. Potom použite **Skontrolovať a použiť** a potvrďte. Na tej istej obrazovke môžete cez **Počet jadier CPU** a **RAM v MiB** prideliť viac prostriedkov kontajneru s viacerými GPU.
- **Docker Compose.** Ak chcete zmeniť GPU, upravte súbor `compose.yaml` a spustite `docker compose up -d`.

## Front úloh

Front uchováva čakajúce videá a rozdeľuje ich medzi GPU. Ovláda sa z časti **Aktivita**, ktorá úlohy delí na **Aktívne**, **Dokončené**, **Problémy** a **Preskočené**.

### Pridávanie videí

| Spôsob | Kedy je vhodný |
| --- | --- |
| **Súbory → Spracovať** | Pre konkrétne video |
| **Skenovať priečinok** | Na jednorazové pridanie všetkého, čo vyhovuje pravidlám |
| **Automatický režim** | Na spracovanie nových videí bez zásahu. Vyhľadáva každých 30 sekúnd. |

**Skenovať priečinok** otvorí potvrdzovacie okno s priečinkom, počtom súborov a profilmi, ktoré sa použijú. **Pridať do frontu** spustí skenovanie. Videá, ktoré už sú v histórii, sa znova nepridajú.

Súbor, ktorý sa ešte kopíruje, sa pridá, keď sa 30 sekúnd nezmení. Vypnutím automatického režimu sa vyhľadávanie zastaví a úlohy, ktoré už sú vo fronte, pokračujú.

### Pozastavenie, zrušenie a opakovanie

- **Pozastaviť front.** Rozpracované videá sa dokončia a ďalšie sa nezačnú. Pozastavenie pretrvá aj po reštarte. Pokračuje sa cez **Obnoviť front**. Porovnania cez **Vyskúšať nastavenia** sa vytvárajú aj počas pozastavenia.
- **Zrušiť čakajúce.** Po potvrdení odstráni všetky čakajúce úlohy. Prebiehajúce pokračujú. Ak chcete zastaviť niektorú z nich, použite **Zrušiť** v jej riadku.
- **Zopakovať neúspešné.** V časti **Problémy** znova pridá chybné alebo prerušené úlohy, ktorých originál sa nezmenil.
- **Vrátiť do frontu.** V časti **Problémy** obnoví zrušené úlohy, ktorých originál sa nezmenil.

### Čakajúce úlohy

Keď niektorá úloha nemôže začať, v časti **Aktivita** sa zobrazí upozornenie **Front čaká.** alebo, ak sa práve konvertujú iné videá, **Niektoré videá čakajú.** Pod ním je uvedený dôvod pri prvej úlohe, ktorá nemôže začať: chýba miesto, GPU sú rezervované alebo neodpovedajú, prípadne na karte nie je voľná pamäť. Ostatné úlohy pokračujú.

Ak je vstupný priečinok prázdny alebo nedostupný, prípadne ak výstupný priečinok neodpovedá, čaká celý front. Vo všetkých prípadoch sa úlohy začnú samy, keď dôvod pominie.

### Voľné miesto

Každá úloha pred začatím skontroluje miesto vo výstupnom priečinku:

| Úloha | Približné voľné miesto |
| --- | --- |
| Bežná konverzia | 1,2-násobok veľkosti originálu |
| HEVC v MKV so zachovaním HDR10, HDR10+ alebo Dolby Vision | 3,5-násobok veľkosti originálu |
| Titul z ISO | Veľkosť titulu navyše k uvedeným hodnotám |

Perceptuálny režim potrebuje aj dočasné miesto v `/tmp` na disku kontajnera: asi 3 GB na analýzu a až 5 GB pri videách 4K s 50 alebo 60 snímkami za sekundu. Analýzy prebiehajú po jednej, takže toto množstvo nerastie s počtom GPU. Disk s veľkosťou 8 GB, ktorý navrhuje ProxMenux, s týmto využitím počíta.

Ak miesto chýba, úloha čaká. Zlyhá iba vtedy, keď potrebuje viac, než sa zmestí na celý výstupný disk.

### Reštarty a výpadky prúdu

Čakajúce úlohy zostávajú vo fronte aj po reštarte kontajnera alebo výpadku prúdu. Čo sa stane s prebiehajúcimi, závisí od režimu:

| Automatický režim | Prerušená konverzia |
| --- | --- |
| Zapnutý | Vráti sa do frontu a začne od začiatku, najviac dvakrát |
| Vypnutý | Presunie sa medzi **Problémy**, kde možno použiť **Zopakovať neúspešné** |

Nedokončené súbory sa pri spustení odstránia. Výsledok uložený pred výpadkom sa počíta ako dokončený. Vzorky z voľby **Vyskúšať nastavenia** sa neobnovujú.

### Kontroly pred uložením

Výsledok sa vo výstupnom priečinku objaví až vtedy, keď je úplný. Predtým sa overí, že:

- dĺžka, koniec videa a počet snímok zodpovedajú originálu;
- sú prítomné všetky zvolené stopy;
- metadáta HDR zostali zachované, ak to profil vyžaduje;
- originál sa počas konverzie nezmenil.

Existujúce súbory sa nikdy neprepisujú, a to ani na diskoch exFAT alebo sieťových priečinkoch bez pevných odkazov.

## Kvalita a veľkosť

Cieľom je zmenšiť veľkosť bez viditeľnej straty. Kvalitu možno zvoliť tromi spôsobmi, zoradenými od najmenšej po najväčšiu kontrolu:

| Spôsob | Čo robí |
| --- | --- |
| **Perceptuálny režim** | Meria scény každého videa a hľadá nastavenie pre určenú obrazovku |
| **Automaticky** | Použije východiskové nastavenie podľa GPU, kodeku a rozlíšenia. **Štandard** vyvažuje kvalitu a veľkosť, **Uprednostniť kvalitu** zachová viac detailov a **Uprednostniť kompresiu** zmenšuje viac. |
| **Ručne · Riadenie kvality** | Umožňuje zvoliť hodnotu enkodéra. Rovnaké číslo má na Intel, NVIDIA a AMD odlišný účinok. |

Úspora závisí od originálu, jeho predchádzajúcej kompresie, GPU a ponechaných stôp. Samostatné video sa preskočí, ak je výsledok väčší než originál alebo ak sa zvýši dátový tok videa.

### Výstupné kodeky

**Výstupný kodek** ponúka pri konverzii videa tri formáty:

| Kodek | Kedy ho zvoliť | Potrebná GPU |
| --- | --- | --- |
| H.264 | Pre staršie prehrávače a televízory | Intel, AMD alebo NVIDIA s enkodérom H.264 |
| HEVC (H.265) | Vyvážený pomer veľkosti a kompatibility. Ako jediný zachováva HDR. | Intel, AMD alebo NVIDIA s enkodérom HEVC |
| AV1 | Vyššia kompresia, s novšou GPU a novším prehrávačom. HDR nezachováva: originál s HDR treba previesť na SDR. | Intel Arc alebo Core Ultra · NVIDIA RTX 40 alebo novšia · AMD Radeon RX 7000 alebo novšia a integrovaná grafika, napríklad Radeon 780M |

HWEncoderX overuje každý kodek skutočným testom a nikdy ho nenahrádza výpočtom na CPU. Ak GPU nedokáže formát vytvoriť, možnosť je vypnutá. Mnohé GPU dokážu AV1 prehrať, ale nie vytvoriť. **Znova komprimovať video** zachováva kodek originálu a je dostupné pre H.264, HEVC a AV1, ak ich GPU dokáže vytvoriť. Pri inom kodeku sa pravidlo na toto video nepoužije a použije sa ďalšie. Ak mu nevyhovuje žiadne, preskočí sa. Na jeho spracovanie použite **Konvertovať video**. **Akcelerácia GPU** zobrazuje pri každom kodeku **Otestované** alebo **Nedostupné**.

GPU v testovacej zostave nedokážu vytvoriť AV1. Pred konverziou zbierky do tohto formátu skontrolujte veľkosť a obraz jednej scény cez **Vyskúšať nastavenia**.

### Porovnanie

**Vyskúšať nastavenia** ukáže účinok profilu na jednej scéne ešte pred spracovaním videa. Video musí trvať aspoň 3 sekundy a je potrebná GPU, ktorá nie je rezervovaná.

1. V časti **Súbory** otvorte video a kliknite na **Vyskúšať nastavenia**. Okno sa otvorí s nastaveniami pravidla, ktoré sa na video vzťahuje, alebo predvoleného profilu. **Začať odznova** ich vymaže a **Späť na uložené nastavenia** ich obnoví. Pri pravidle s operáciou **Zachovať video** treba operáciu vybrať.
2. Vyberte **Scéna** a dĺžku 3 až 45 sekúnd. Najnáročnejšie sú tmavé scény, scény so zrnom alebo s množstvom pohybu.
3. Kliknite na **Vytvoriť porovnanie**. Originál a výsledok sa zobrazia na tom istom úseku bez zvuku.
4. Ak ste s výsledkom spokojní, **Spracovať** skonvertuje celé video s týmito nastaveniami. Ak chcete vyskúšať iné, otvorte **Nastaviť výstupný profil** a vytvorte ďalšie porovnanie. Ak je vzorka väčšia než originál alebo nedosahuje cieľ kvality, **Zmeniť nastavenia** otvorí tú istú časť.

Zobrazená úspora platí pre danú scénu a pri celom videu sa môže líšiť. Vzorky sú dočasné a do celkovej úspory sa nepočítajú.

### Perceptuálny režim

Perceptuálny režim odpovedá na jednu otázku: do akej miery možno toto video komprimovať, aby to na konkrétnej obrazovke a z konkrétnej vzdialenosti nebolo vidieť. Pomocou VMAF porovná scény originálu s viacerými komprimovanými verziami a vyberie najmenšiu, ktorá dodrží limity kvality.

Zapnite ho v pravidle a nastavte položku **Cieľová obrazovka**. Kým je zapnutý, volí kvalitu sám a nahrádza ciele kompresie.

Na stránke [Perceptuálny režim](modo-perceptual.md) si môžete vypočítať vzdialenosť. Uvádza aj limity a vysvetľuje, čo sa stane, ak ich nespĺňa žiadne nastavenie.

### Ciele kompresie

**Cieľ kompresie (voliteľný)** určuje hranicu, keď je veľkosť dôležitejšia než kvalita:

- **Zníženie dátového toku videa (%).** Hodnota 25 % pri videu s 20 Mbps znamená cieľ 15 Mbps.
- **Cieľový priemerný dátový tok (Mbps).** Určuje dátový tok videa.
- **Cieľová celková veľkosť (GB).** Zahŕňa video, ponechané stopy a kontajner.

Pri výsledku sa uvádza, či sa cieľ dosiahol.

### HDR a Dolby Vision

**Farba a dynamický rozsah** určuje, či sa HDR originálu zachová, alebo sa konvertuje na SDR pre obrazovky, ktoré HDR nepodporujú.

| Originál | Zachovanie pri konverzii alebo opätovnej kompresii | Ďalšie možnosti |
| --- | --- | --- |
| HDR10 a HLG | S 10-bitovým HEVC a pôvodným rozlíšením | Konverzia na SDR |
| HDR10+ a Dolby Vision 8.1 | S 10-bitovým HEVC, MKV a pôvodným rozlíšením | Konverzia na SDR alebo ponechanie iba HDR10 |
| Dolby Vision 5 a profily 8 okrem 8.1, napríklad 8.4 | Nedostupné | Konverzia na SDR alebo **Zachovať video** |
| Dolby Vision 7 a iné profily | Nedostupné | **Zachovať video** |

Každá GPU sa testuje samostatne a dostupné možnosti závisia od testov, ktorými prešla. Podrobnosti zobrazuje **Akcelerácia GPU → Kompatibilita a diagnostika**.

## Obrazy ISO

Obraz ISO z disku Blu-ray alebo UHD obsahuje viac titulov: film, epizódy seriálu alebo bonusy. HWEncoderX extrahuje zvolené tituly a spracuje ich ako samostatné videá.

!!! note "Poznámka"
    **HWEncoderX** podporuje iba nezašifrované obrazy ISO. Disky nedešifruje a neodstraňuje ochranu proti kopírovaniu.

1. V pravidle alebo profile zapnite medzi vstupnými kontajnermi **ISO** a označte kodek titulov. UHD zvyčajne používa HEVC a Blu-ray H.264.
2. Skopírujte ISO do vstupného priečinka. V časti **Súbory** kliknite na jeho názov, čím otvoríte okno **Analyzovať ISO**. Tlačidlo **Spracovať** v zozname pridá navrhnuté tituly priamo.
3. Skontrolujte navrhnuté tituly, ich dĺžku, zvukové stopy a titulky. **Zobraziť všetky tituly (…)** zobrazí aj ostatné.
4. Kliknite na **Spracovať podľa profilu**.

Skenovanie a automatický režim pridávajú navrhnuté tituly, ktorých kodek je zapnutý.

Výsledok z ISO sa uloží vždy, keď prejde kontrolami, aj keď je väčší než originál alebo nedosiahne cieľ kvality. Úloha zobrazí príslušné upozornenie. Ak chcete video skopírovať bez opätovného kódovania, použite **Zachovať video**.

### Identifikácia epizód

Na disku so seriálom sa poradie titulov môže líšiť od poradia vysielania. Na ich priradenie aplikácia používa názov disku, TMDB, titulkové karty v samotnom videu a, ak existuje, index vydania uložený v `/config/disc-index/`.

Identifikované epizódy sa usporiadajú podľa seriálu a série. Priečinok série si ponecháva španielsky názov `Temporada`:

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Bez spoľahlivej zhody zostane titul čakať v časti **Spracované**. Otvorte jeho údaje a potvrďte epizódu.

## Katalóg a metadáta

Katalóg pridáva ku každému výsledku názov, opis a obal a dokáže usporiadať výstupný priečinok pre multimediálny server. Údaje pochádzajú z TMDB. Oficiálne obrazy už obsahujú prístup, takže netreba účet ani vlastný kľúč. **Overiť pripojenie** v časti **Nastavenia → Katalóg a metadáta** potvrdí, že funguje.

**Identifikácia videí po konverzii** ponúka dve možnosti. Po výbere kliknite na **Uložiť nastavenia**:

- **Automatická · Presný názov a rok.** Je to predvolená možnosť. Pri spoľahlivej zhode výsledok usporiada a uloží jeho údaje o titule. Nejasné prípady čakajú na kontrolu.
- **Skontrolovať v časti Spracované.** Každá identifikácia sa potvrdzuje ručne okrem spoľahlivo rozpoznaných titulov z ISO a videí, ktoré už majú súbor NFO.

Ak chcete identifikovať video, otvorte ho v časti **Spracované**, vyhľadajte názov a skontrolujte rok. Pri seriáli zadajte aj sériu a epizódu. Po potvrdení údajov o titule:

- **Exportovať metadáta** vytvorí súbor NFO a obrázky vedľa videa.
- **Usporiadať výstup** ho navyše presunie do priečinka jeho filmu alebo seriálu.

Existujúce súbory NFO a obrázky sa zachovajú. **Aktualizovať metadáta** zopakuje vyhľadávanie pre čakajúce videá.

HWEncoderX používa rozhranie API služby TMDB, ale TMDB ho necertifikuje ani nesponzoruje.

<span id="pomoc-umelej-inteligencie"></span>

### Pomoc AI

AI je voliteľná a pomáha pri zložitých názvoch súborov: navrhne názov a rok na vyhľadanie v TMDB, ktoré poskytne údaje o titule. Používa sa pri identifikácii ISO, ak bežné vyhľadávanie zlyhá, a pri ručnom vyhľadávaní: v časti **Spracované** otvorte video, rozbaľte **Identifikovať alebo zmeniť údaje o titule** a kliknite na **Pomoc AI**. Automatická identifikácia ostatných videí ju nepoužíva.

1. V časti **Nastavenia** → **Katalóg a metadáta** otvorte **Nastaviť poskytovateľa AI**. Pre Gemini vytvorte kľúč v [Google AI Studio](https://aistudio.google.com/apikey), vložte ho do poľa **Kľúč API** a ako URL zadajte `https://generativelanguage.googleapis.com/v1beta/openai`. HWEncoderX doplní cesty pre modely a Chat Completions.
2. Vyberte **Obnoviť modely** a textový model dostupný s vaším kľúčom. Ak poskytovateľ nevráti zoznam, zvoľte **Zadať model ručne** a zadajte presný identifikátor modelu od poskytovateľa.
3. Vyberte **Uložiť poskytovateľa** a potom **Overiť AI**. Pri chybe skontrolujte základnú URL, kľúč a prístup k modelu. Po úspešnom teste zapnite **Pomoc AI** a vyberte **Uložiť nastavenia**.
4. V časti **Spracované** otvorte video s nejasným názvom súboru, rozbaľte **Identifikovať alebo zmeniť údaje o titule** a vyberte **Pomoc AI**. Vyhľadávanie zobrazí navrhnutý názov a prípadné zhody z TMDB. Pred výberom skontrolujte rok.

Môžete použiť aj iného poskytovateľa HTTPS kompatibilného s Chat Completions. Ak v spracovaných videách chýba tlačidlo pomoci, skontrolujte nastavenie TMDB a uložte zapnutú pomoc AI.

Pri každej požiadavke sa poskytovateľovi odošle názov súboru. Video server neopustí.

### Telegram

Oznámenia umožňujú sledovať front bez otvorenia aplikácie.

**Vytvorenie bota a výber cieľa oznámení**

1. V Telegrame otvorte [@BotFather](https://t.me/BotFather), odošlite `/newbot` a vyberte názov a používateľské meno bota. Token od BotFather si uložte pre HWEncoderX.
2. **Súkromný chat:** otvorte nového bota a odošlite `/start`. **Kanál:** pridajte bota ako správcu s právom uverejňovať príspevky a zverejnite v kanáli nový príspevok. Pri verejnom kanáli môžete do HWEncoderX priamo zadať jeho používateľské meno, napríklad `@moj_kanal`.

Ak potrebujete číselné ID chatu alebo kanála, spustite tento blok v termináli s Pythonom 3 a po výzve zadajte token. Nájdite názov cieľa a skopírujte celé číslo vrátane prípadného znamienka mínus. Ak cieľ chýba, pošlite tam novú správu a príkaz zopakujte. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

```bash
--8<-- "telegram-chat-id.sh"
```

**Pripojenie HWEncoderX a overenie doručenia**

1. V časti **Nastavenia → Oznámenia Telegram** otvorte **Nastaviť bota a oznámenia**.
2. Zadajte **Token bota** a **ID chatu alebo kanála**.
3. Označte oznámenia: **Dokončené**, **Problémy** a **Čaká na identifikáciu**.
4. Zapnite oznámenia, kliknite na **Uložiť Telegram** a potom na **Odoslať test**.

Overte, že skúšobná správa prišla na vybrané miesto. Ak neprišla, skontrolujte ID a overte, že ste začali súkromný chat alebo povolili botovi uverejňovať príspevky v kanáli.

Oznámenie o dokončenom videu obsahuje formáty, GPU, veľkosť a úsporu. Skupina titulov z jedného ISO vytvorí jediný súhrn. Voľba **Problémy** zahŕňa aj videá preskočené až po zaradení do frontu a upozorní na to, že GPU prestala odpovedať a že je opäť v poriadku. Oznámenia sa odosielajú v španielčine. Uvítacia a testovacia správa používajú jazyk rozhrania.

Uvítacia správa obsahuje logo HWEncoderX, ktoré možno v @BotFather použiť ako obrázok bota.

## Jazyky

Výber v pravom hornom rohu mení jazyk rozhrania, dátumov a údajov o tituloch v katalógu. Voľba sa ukladá v každom prehliadači zvlášť. Pri prvej návšteve sa použije prvý podporovaný jazyk prehliadača, a ak žiadny nie je, angličtina.

Dostupné jazyky sú španielčina, angličtina, nemčina, francúzština, taliančina, portugalčina, slovenčina a švédčina.

### Čo sa zmení pri výbere jazyka

- **Rozhranie.** Zmenia sa ponuky a hlásenia. Názvy súborov, pravidiel a zariadení zostávajú, rovnako ako niektoré technické hlásenia externých nástrojov.
- **Spracované.** Údaje z TMDB sa zobrazujú vo zvolenom jazyku. Ak preklad chýba, zobrazí sa pôvodný názov alebo dostupné údaje.
- **Nové úlohy.** Údaje o titule sa ukladajú v jazyku prehliadača, ktorý úlohu pridá. Automatický režim používa jazyk, v ktorom bol zapnutý.
- **Existujúce súbory.** Uložené cesty, súbory NFO a obaly sa nemenia.
- **Zvuk a titulky.** Závisia od jednotlivých pravidiel, nie od jazyka rozhrania.

## Aktualizácia HWEncoderX

Aktualizácia nahradí aplikáciu a zachová nastavenia, front, účty a videá. Kontajner sa pri nej zastaví: najprv kliknite na **Pozastaviť front** a počkajte, kým sa dokončia rozpracované videá. Potom voľba **Obnoviť front** pokračuje so zvyškom. Na návrat k staršiemu obrazu treba obnoviť zálohu `/config` vytvorenú pred aktualizáciou.

**Cez ProxMenux**

1. V ponuke **Správca OCI aplikácií (Technology Preview)** otvorte **Spravovať nainštalované aplikácie OCI** a vyberte HWEncoderX.
2. Zvoľte **Aktualizovať obraz s uloženými nastaveniami** a potvrďte.

ProxMenux vytvorí zálohu, nahradí systém kontajnera a overí, či sa aplikácia spustí. Ak zlyhá, obnoví predchádzajúcu verziu. Aktualizácie sa zobrazujú aj v ProxMenux Monitor.

**Cez Docker Compose**

Uložte si kópiu `data/config` a v adresári projektu spustite:

```bash
docker compose pull
docker compose up -d
```

<span id="prechod-na-hwencoderx-40"></span>

### Z verzie 3

Verzia 4 je iná aplikácia s webovým rozhraním a vlastnými nastaveniami. Inštaluje sa samostatne, takže verzia 3 zostáva k dispozícii na prípadný návrat.

1. Poznačte si priečinky, ktoré používa verzia 3, a uložte jej súbor Compose alebo spúšťací príkaz. Po dokončení rozpracovaného videa kontajner zastavte.
2. V novom adresári postupujte podľa časti [Nastavenie servera](#nastavenie-servera). Použite tie isté originály a výstupný priečinok mimo vstupu. Ak verzia 3 ukladala súbory `_HEVC` k originálom, presuňte ich mimo vstupu, aby sa znova nespracovali.
3. V časti **Profil konverzie** znova vytvorte pravidlá a v časti **Nastavenia** nastavte Telegram. Pred zapnutím voľby **Automatický režim** vyskúšajte jedno video.

Ak sa chcete vrátiť k verzii 3, zastavte kontajner verzie 4 a spustite pôvodný. Ak pri nej chcete zostať, nastavte obraz `macrimi/hwencoderx:3.0`.

### Zo staršieho obrazu 4.0

Aktualizujte rovnako ako pri ktorejkoľvek inej verzii. Ak inštalácia používa premennú `HWENCODERX_TOKEN`, najprv ju nahraďte premennou `HWENCODERX_ADMIN_PASSWORD` s heslom dlhým aspoň 8 znakov. Účty v `/config/admins.json` zostanú zachované.

## Riešenie problémov

Chyby nájdete v časti **Aktivita → Problémy**. Pri dlhom hlásení zobrazí celý text voľba **Zobraziť podrobnosti**.

### Prístup a priečinky

| Hlásenie alebo príznak | Riešenie |
| --- | --- |
| Nesprávne používateľské meno alebo heslo | Pri prvej inštalácii použite `admin` a počiatočné heslo. Ak v `/config` už existujú účty, počiatočné heslo nemá účinok. |
| Príliš veľa pokusov. Pred ďalším pokusom počkajte | Podľa počtu pokusov počkajte 1 až 15 minút. |
| Heslo je správne, ale prihlásenie sa zobrazí znova | S `HWENCODERX_SECURE_COOKIES=1` sa možno prihlásiť iba cez HTTPS. |
| Vstupný priečinok nie je dostupný alebo sa zobrazuje prázdny | Skontrolujte pripojenie NAS a [oprávnenia](#oprávnenia-priečinkov). Potom kliknite na **Obnoviť**. |
| Nový súbor: od posledného zápisu počkajte aspoň 30 sekúnd | Súbor sa kopíruje. Počkajte, kým sa kopírovanie dokončí. |
| Analýza zlyhala | Skontrolujte, či sa súbor dá prehrať a či ho aplikácia môže čítať. Analýza sa zopakuje, keď sa súbor zmení alebo keď od zlyhania uplynie hodina. Potom v časti **Súbory** kliknite na **Obnoviť**. |

### Čakajúci front

| Hlásenie | Riešenie |
| --- | --- |
| Vstupný priečinok je prázdny alebo nie je dostupný | Skontrolujte pripojenie NAS a [oprávnenia](#oprávnenia-priečinkov). Front pokračuje sám, keď priečinok opäť zobrazí originály. |
| Výstupný priečinok nie je dostupný | Skontrolujte pripojenie výstupného priečinka. Front pokračuje sám, keď priečinok odpovie. |
| Vo výstupnom priečinku nie je dosť miesta | Uvoľnite [miesto](#voľné-miesto). Hlásenie uvádza, koľko ho treba. |
| Na perceptuálnu analýzu nie je dosť voľného miesta | Uvoľnite miesto na disku kontajnera alebo disk zväčšite. |
| Všetky GPU sú rezervované alebo sú rezervované GPU kompatibilné s úlohou | V časti **Akcelerácia GPU** zapnite prepínač niektorej karty. Ak chcete použiť inú, zmeňte v pravidle položku **GPU na spracovanie** a [vráťte video do frontu](#pravidlá-konverzie). |
| GPU zvolené pre úlohu sa nenašli | Karta uvedená v pravidle nie je v kontajneri. [Prideľte ju](#pridanie-alebo-odobratie-kariet) alebo v pravidle vyberte inú a [vráťte video do frontu](#pravidlá-konverzie). |
| GPU neodpovedá. Kontroluje sa každých pár minút | Ak sa neobnoví, skontrolujte ovládač na serveri a reštartujte kontajner. |
| GPU nemá dosť voľnej pamäte pre úlohu | Pamäť karty zaberá iná aplikácia. Úloha sa začne, keď sa pamäť uvoľní. |

### Neúspešné konverzie

| Hlásenie | Riešenie |
| --- | --- |
| Na spracovanie videí je potrebná kompatibilná GPU | Skontrolujte, či kontajner dostáva kartu, a použite **Skontrolovať GPU**. |
| Žiadna GPU neprešla testom úplnej cesty videa | Karta nepodporuje túto kombináciu formátu, filtrov a kodeku. Vyskúšajte iný výstupný kodek alebo vypnite filtre. |
| Žiadna zvuková stopa nezodpovedá vybraným jazykom | Pridajte do pravidla niektorý z jazykov súboru. |
| MKV nepodporuje titulky stopy… | V pravidle vylúčte tento jazyk titulkov. |
| MP4: zvuková stopa… nie je povolená na kompatibilné kopírovanie | Ako kontajner zvoľte **MKV**. |
| Originál sa od pridania do frontu zmenil | Keď sa súbor prestane meniť, pridajte ho znova. |
| Výstupné video je neúplné | Skontrolujte, či sa originál dá prehrať až do konca, a skúste to znova. |
| Výstup už existuje. Neprepíše sa | Vo výstupe je iný súbor s týmto názvom. Presuňte ho alebo premenujte. |
| Úloha potrebuje … voľného miesta a výstupný priečinok má celkovo … | Použite pre `/output` väčší disk. |
| Zachovanie HDR vyžaduje HEVC/H.265, 10 bitov alebo MKV | Upravte výstupný formát podľa časti [HDR a Dolby Vision](#hdr-a-dolby-vision). |
| Obraz je zašifrovaný | Použite nezašifrované ISO. |
| Niektorý z vybraných titulov používa kodek, ktorý je pre ISO vypnutý | Označte tento vstupný kodek v pravidle, ktoré prijíma ISO. |
| Prerušené reštartom; môžete to skúsiť znova | Použite **Zopakovať neúspešné**. |

### Katalóg

| Príznak | Riešenie |
| --- | --- |
| Film stále čaká na identifikáciu | Potvrďte názov a rok v časti **Spracované**. Pri seriáli aj sériu a epizódu. |
| Údaje o titule sa zobrazujú v inom jazyku | Počkajte, kým sa preklad načíta. TMDB ho nemusí mať. |

## Ďalšie informácie

- [Perceptuálny režim](modo-perceptual.md): vzdialenosť, limity a merania.
- [Overenie GPU](validacion-perfiles-gpu.md): výsledky s tromi kartami.
- [Technická referencia](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) (v angličtine): premenné, nasadenie a vývoj.
