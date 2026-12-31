# Perceptuálny režim

Perceptuálny režim prispôsobuje kompresiu každého videa obrazovke, na ktorej sa sleduje, a vzdialenosti od pohovky. GPU zakóduje scény originálu s viacerými nastaveniami. HWEncoderX porovná každú vzorku s originálom pomocou VMAF a hľadá nastavenie, ktoré v rámci limitov kvality ušetrí najviac miesta.

## Ako ďaleko sedíte od televízora?

Zmerajte vzdialenosť **D** od obrazovky k očiam v sede na pohovke. Veľkosť v palcoch udáva uhlopriečku. HWEncoderX vypočíta výšku obrazovky **H** a vydelí D hodnotou H. Posúvaním ovládačov zistíte, ako sa mení model.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Vzdialenosť medzi obrazovkou a očami osoby sediacej na pohovke" width="2172" height="724">
    <span class="height">H = <b data-height>0,81</b> m</span>
    <span class="distance">D = <b data-distance>3,00</b> m</span>
  </div>
  <div class="controls">
    <label>Uhlopriečka obrazovky <b><output data-inches>65</output>″</b>
      <input type="range" name="inches" min="10" max="200" value="65" step="1">
    </label>
    <label>Vzdialenosť k očiam <b><output data-meters>3,00</output> m</b>
      <input type="range" name="distance" min="0.3" max="12" value="3" step="0.1">
    </label>
  </div>
  <output class="result" aria-live="polite">D / H = <b data-ratio>3,71</b> · 4K <b data-model>3H</b> · SDR <b data-target>6 / 9</b></output>
  <p>Príklad pre obrazovku 4K s pomerom strán 16:9. Obrázok je schematický. Výsledok zobrazuje model a limity priemernej straty a P95 pre SDR.</p>
</div>

Obrazovka s uhlopriečkou 65 palcov je vysoká asi 81 cm. Pri 3 m zodpovedá vzdialenosť 3,71 výšky obrazovky, pri 1,5 m je to 1,85. Zblízka zaberajú detaily aj chyby obrazu väčšiu časť zorného poľa. Pri voľbe **Vlastná** používa HWEncoderX pod hranicou 2,25H model 4K pre 1,5H a od tejto hodnoty model pre 3H. Full HD používa 3H.

## Ako sa meria strata kvality

**VMAF** (*Video Multi-Method Assessment Fusion*) je metrika vizuálnej kvality, ktorú Netflix vyvinul s výskumníkmi z univerzít a zverejnil ako [projekt s otvoreným zdrojovým kódom na GitHube](https://github.com/Netflix/vmaf). Jej modely spájajú merania obrazu a odhadujú, ako by kvalitu videa hodnotili diváci. Trénujú sa na hodnoteniach získaných v kontrolovaných podmienkach. Skóre môže znížiť textúra, ktorá stratí detaily, alebo obloha, na ktorej sa objavia farebné pásy.

HWEncoderX vyberá model VMAF podľa cieľovej obrazovky a dynamického rozsahu výsledku (SDR alebo HDR). Ak pravidlo konvertuje HDR na SDR, použijú sa model a limity pre SDR. Od 48 snímok za sekundu používa variant pre vysokú snímkovú frekvenciu.

Z 90-minútového filmu HWEncoderX odoberie šesť vzoriek z rôznych častí videa. Zarovná snímky a porovná originál so sebou samým a s každou komprimovanou verziou. Pre televízor 4K sa oba obrazy počas analýzy zobrazujú v rozlíšení 3840 × 2160. Pri HDR10+ a Dolby Vision 8.1 meria kompatibilnú vrstvu HDR a metadáta kontroluje osobitne.

Strata snímky je referenčné skóre mínus skóre výsledku. Záporný rozdiel sa počíta ako nula. Pokles z 98 na 94 znamená stratu 4 bodov. **Priemer** vystihuje celú scénu. **95. percentil (P95)** pomáha odhaliť straty, ktoré môže priemer skryť. P95 s hodnotou 7 bodov znamená, že aspoň 95 % meraných snímok stratilo najviac 7 bodov.

## Odkiaľ pochádzajú limity

VMAF poskytuje skóre. Prijateľnú stratu určuje HWEncoderX na základe [testov kompresie s tromi GPU](validacion-perfiles-gpu.md). V každej scéne musia byť priemer aj P95 v rámci svojich limitov. Najhorší priemer a najhorší P95 sa môžu vyskytnúť v rôznych scénach. Hodnoty sú body VMAF a ich splnenie znamená, že vzorky v teste uspeli.

| Obrazovka / Model | Cieľ pre SDR | Cieľ pre HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K z bežnej vzdialenosti · 3H | 6 / 9 | 7,5 / 11 |
| 4K zblízka · 1,5H | 3 / 6 | 4 / 8 |

Pri 4K z bežnej vzdialenosti je limit priemernej straty pre SDR 6 bodov. Pri teste limitu 4,5 bodu s NVIDIA na testovacom videu 1 klesla úspora videa v úseku z 94,67 % na 91,04 %. Najvyššia priemerná strata sa znížila z 5,95 na 4,34 bodu. Porovnanie ukazuje, koľko miesta stálo zachovanie väčšieho množstva detailov v tomto úseku.

<span id="jedno-video-na-troch-obrazovkách"></span>

## Rovnaké video v troch podmienkach sledovania

Vzorka H.264 s rozlíšením 1920 × 960 zaberala po konverzii na HEVC cez Intel Quick Sync (ICQ 14) o 30,69 % menej miesta.

| Obrazovka / Model | Priemerná strata / P95 | Limit pre SDR | Výsledok |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Spĺňa oba |
| 4K z bežnej vzdialenosti · 3H | 6,52 / 7,63 | 6 / 9 | Prekračuje limit priemeru |
| 4K zblízka · 1,5H | 5,89 / 7,16 | 3 / 6 | Prekračuje oba |

Ak video sledujete na televízore 4K z bežnej vzdialenosti, perceptuálny režim vyhľadá iné nastavenie. Ak zvolíte Full HD, toto nastavenie spĺňa oba limity. Úspora celého súboru závisí od ostatných scén a od zvukových stôp a titulkov.

## Nastavenie pravidla

1. V časti **Profil konverzie** otvorte pravidlo s operáciou **Konvertovať video** alebo **Znova komprimovať video**.
2. Zapnite **Perceptuálny režim** a vyberte položku **Cieľová obrazovka**: **Full HD · 1080p**, **4K · Bežná vzdialenosť**, **4K · Sledovanie zblízka** alebo **Vlastná**, pri ktorej sa zadáva rozlíšenie obrazovky, uhlopriečka v palcoch a vzdialenosť.
3. Pri operácii **Konvertovať video** ponechajte v položke **Výstupné rozlíšenie** hodnotu **Originál**. **Znova komprimovať video** túto položku nezobrazuje a rozlíšenie vždy zachová. Film v 1080p určený pre televízor 4K zostane v 1080p a analýza simuluje jeho prehrávanie v 4K. Pri konverzii na SDR môže analýza s voľbou **Automatické · Podľa sledovania** vybrať aj nižšie rozlíšenie.
4. Uložte pravidlo a cez **Súbory → Vyskúšať nastavenia** preskúmajte jednu scénu, kým spracujete celé video.

Analýza trvá najviac 90 sekúnd na video a potrebuje [dočasné miesto na disku kontajnera](guia-hwencoderx.md#voľné-miesto).

### Ak limity nespĺňa žiadne nastavenie

| Video | Výsledok |
| --- | --- |
| Samostatné video | Preskočí sa a originál zostane zachovaný. |
| **Znova komprimovať video** v H.265 so zvukovým filtrom, ktorý odstraňuje stopy | Video sa skopíruje bez zmeny so zvolenými stopami. Výsledok sa uloží, iba ak zaberá menej miesta. |
| Titul z ISO | Uloží sa najlepšia nameraná možnosť s upozornením. |

Pri ISO má prednosť najmenší výsledok, ktorý spĺňa limity a šetrí miesto. Ak ich spĺňajú iba väčšie súbory, vyberie sa najmenší z nich. Ak limity nespĺňa žiadna možnosť, vyberie sa tá s najlepšou kvalitou spomedzi možností, ktoré šetria miesto, alebo, ak sú všetky väčšie, tá s najlepšou nameranou kvalitou. Ak čas na analýzu vyprší, vyberá sa z už nameraných možností. Ak nie je k dispozícii žiadne použiteľné meranie, použije sa **Uprednostniť kvalitu**.

## Zdroje a merania

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Perceptuálny režim](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Testy s tromi GPU](validacion-perfiles-gpu.md)
