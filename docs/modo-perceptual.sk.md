# Perceptuálny režim

Perceptuálny režim HWEncoderX využíva VMAF pri konverzii alebo opätovnej kompresii videa podľa vašej obrazovky a vzdialenosti sledovania. GPU zakóduje scény z pôvodného videa s rôznymi nastaveniami. Kódovací modul porovná ukážky a hľadá nastavenie, ktoré pri dodržaní limitov kvality ušetrí najviac miesta.

## Ako ďaleko sedíte od televízora?

Zmerajte vzdialenosť **D** od obrazovky k očiam v sede na pohovke. Veľkosť v palcoch udáva uhlopriečku. HWEncoderX vypočíta výšku obrazovky **H** a vydelí D hodnotou H. Posuvníkmi môžete sledovať zmenu modelu.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Vzdialenosť od televízora k očiam osoby sediacej na pohovke" width="2172" height="724">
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
  <p>Príklad pre 4K obrazovku s pomerom strán 16:9. Nákres je schematický. Výsledok zobrazuje model a limity priemernej straty a P95 pre SDR.</p>
</div>

Obrazovka s uhlopriečkou 65 palcov je vysoká asi 81 cm. Pri 3 m je vzdialenosť 3,71-násobkom výšky obrazovky, pri 1,5 m je to 1,85-násobok. Zblízka zaberajú detaily aj chyby väčšiu časť zorného poľa. Pri vlastnom nastavení použije HWEncoderX pre 4K model 1,5H pod hranicou 2,25H a model 3H od tejto hranice. Full HD používa 3H.

## Ako sa meria strata kvality

**VMAF** (*Video Multi-Method Assessment Fusion*) je metrika vizuálnej kvality, ktorú Netflix vyvinul v spolupráci s výskumníkmi z univerzít a zverejnil ako [projekt s otvoreným zdrojovým kódom na GitHube](https://github.com/Netflix/vmaf). Modely kombinujú merania obrazu a odhadujú, ako by kvalitu videa hodnotili diváci. Pri tréningu sa používajú hodnotenia získané v kontrolovaných podmienkach. Strata detailov v textúre alebo farebné pásy na oblohe môžu znížiť skóre.

HWEncoderX vyberá model VMAF podľa cieľovej obrazovky a dynamického rozsahu videa (SDR alebo HDR). Pri 48 snímkach za sekundu a viac používa variant pre vysokú snímkovú frekvenciu.

Pri 90-minútovom filme HWEncoderX vyberie šesť vzoriek z rôznych častí videa. Zarovná snímky a porovná originál so sebou samým aj s každou komprimovanou verziou. Pre 4K televízor vyhodnotí oba obrazy pri 3840 × 2160. Pri HDR10+ a Dolby Vision 8.1 meria kompatibilnú základnú vrstvu HDR a samostatne kontroluje metadáta.

Strata snímky je rozdiel medzi referenčným skóre a výsledkom. Záporné hodnoty sa počítajú ako nula. Pokles z 98 na 94 je strata 4 bodov. **Priemer** opisuje scénu. **95. percentil (P95)** odhalí straty, ktoré môže priemer skryť. Ak je P95 na úrovni 7 bodov, aspoň 95 % hodnotených snímok stratilo najviac 7 bodov.

## Odkiaľ pochádzajú limity

HWEncoderX určil limity na základe testov kompresie s rôznymi GPU. VMAF poskytuje skóre. Projekt určuje prijateľnú stratu pri každom spôsobe sledovania. Oba limity platia pre každú scénu. Maximá môžu byť v rôznych scénach. Body VMAF nevyjadrujú úsporu ani nezaručujú zhodný obraz.

| Zobrazenie / Model | Cieľ SDR | Cieľ HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K pri normálnej vzdialenosti pozorovania · 3H | 6 / 9 | 7,5 / 11 |
| 4K zblízka · 1,5H | 3 / 6 | 4 / 8 |

Pri 4K z bežnej vzdialenosti je limit priemernej straty SDR 6 bodov. Pri videu 1 na NVIDIA zníženie limitu na 4,5 bodu zmenilo úsporu videa vo vzorke z 94,67 % na 91,04 %. Najvyšší priemer straty klesol z 5,95 na 4,34 bodu.

## Jedno video na troch obrazovkách

Vzorka H.264 s rozlíšením 1920 × 960 po konverzii na HEVC cez Intel Quick Sync (ICQ 14) zaberala o 30,69 % menej miesta.

| Zobrazenie / Model | Priemer / P95 | SDR | Výsledok |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Oba splnené |
| 4K pri normálnej vzdialenosti pozorovania · 3H | 6,52 / 7,63 | 6 / 9 | Priemer nad limitom |
| 4K zblízka · 1,5H | 5,89 / 7,16 | 3 / 6 | Oba prekročené |

## Nastavenie pravidla

V profile konverzie vyberte konverziu alebo opätovnú kompresiu, zapnite perceptuálny režim a zvoľte obrazovku. Pri filme 1080p na 4K televízore zadajte vzdialenosť a ponechajte pôvodné rozlíšenie. Analýza simuluje prehrávanie v 4K a súbor zostáva v 1080p.

Analýza trvá najviac 90 sekúnd. Pri samostatnom videu HWEncoderX ponechá originál, ak žiadne nastavenie nešetrí miesto a zároveň nespĺňa oba limity. Skontroluje aj veľkosť a dátový tok výsledku. Pri ISO má prednosť dokončenie titulu a zobrazenie odchýlok. V časti Súbory môžete porovnať scénu.

Ak žiadne nastavenie nezmenší video H.265 pri dodržaní limitov kvality, HWEncoderX skontroluje zvukový filter. Ak filter odstráni stopy, program skopíruje pôvodné video a uloží vybrané stopy len vtedy, ak je výsledný súbor menší. Ak zostanú všetky zvukové stopy, úloha sa preskočí.

## Zdroje a merania

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Perceptuálny režim](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Testy na troch GPU](validacion-perfiles-gpu.md)
