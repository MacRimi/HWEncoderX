# Perceptuellt läge

Det perceptuella läget i HWEncoderX använder VMAF för att anpassa konvertering eller omkomprimering till din skärm och ditt tittavstånd. Grafikprocessorn kodar scener ur originalet med flera inställningar. Kodningsmotorn jämför klippen och söker efter den inställning som sparar mest utrymme inom kvalitetsgränserna.

## Hur långt från TV:n sitter du?

Mät avståndet **D** från skärmen till dina ögon när du sitter i soffan. Storleken i tum avser diagonalen. HWEncoderX beräknar skärmens höjd **H** och delar D med H. Flytta reglagen för att se hur modellen ändras.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Avståndet mellan TV:n och ögonen på en person i soffan" width="2172" height="724">
    <span class="height">H = <b data-height>0,81</b> m</span>
    <span class="distance">D = <b data-distance>3,00</b> m</span>
  </div>
  <div class="controls">
    <label>Skärmens diagonal <b><output data-inches>65</output>″</b>
      <input type="range" name="inches" min="10" max="200" value="65" step="1">
    </label>
    <label>Avstånd till ögonen <b><output data-meters>3,00</output> m</b>
      <input type="range" name="distance" min="0.3" max="12" value="3" step="0.1">
    </label>
  </div>
  <output class="result" aria-live="polite">D / H = <b data-ratio>3,71</b> · 4K <b data-model>3H</b> · SDR <b data-target>6 / 9</b></output>
  <p>Exempel för en 4K-skärm i formatet 16:9. Bilden är schematisk. Resultatet visar modellen och gränserna för medelförlust och P95 i SDR.</p>
</div>

En 65-tumsskärm är cirka 81 cm hög. Vid 3 m motsvarar avståndet 3,71 skärmhöjder och vid 1,5 m motsvarar det 1,85. På nära håll tar detaljer och bildfel större plats i synfältet. Med en egen inställning väljer HWEncoderX 4K-modellen 1,5H under 2,25H och 3H från den gränsen. Full HD använder 3H.

## Så mäts kvalitetsförlusten

**VMAF** (*Video Multi-Method Assessment Fusion*) är ett mått på visuell kvalitet som Netflix utvecklade tillsammans med universitetsforskare och publicerade som ett [projekt med öppen källkod på GitHub](https://github.com/Netflix/vmaf). Modellerna kombinerar mätningar av bilden för att uppskatta hur tittare skulle bedöma videokvaliteten. De tränas på omdömen som samlats in under kontrollerade förhållanden. En yta som förlorar detaljer eller en himmel där färgband uppstår kan ge ett lägre värde.

HWEncoderX väljer VMAF-modell efter målskärmen och videons dynamiska omfång (SDR eller HDR). Från 48 bildrutor per sekund används varianten för hög bildfrekvens.

För en 90 minuter lång film tar HWEncoderX sex prover från olika delar av videon. Programmet synkroniserar bildrutorna och jämför originalet med sig självt och med varje komprimerad version. För 4K bedöms båda bilderna i 3840 × 2160. För HDR10+ och Dolby Vision 8.1 mäts det kompatibla HDR-baslagret och metadata kontrolleras separat.

Förlusten per bildruta är referenspoängen minus resultatets poäng. Negativa värden räknas som noll. En minskning från 98 till 94 ger en förlust på 4 poäng. **Medelvärdet** sammanfattar scenen. **95:e percentilen (P95)** visar förluster som medelvärdet kan dölja. Ett P95 på 7 poäng betyder att minst 95 % av de uppmätta bildrutorna förlorade högst 7 poäng.

## Varifrån kommer gränsvärdena?

HWEncoderX fastställde gränserna genom komprimeringstester med olika GPU:er. VMAF ger poängen. Projektet bestämmer godtagbar förlust för varje visningsförhållande. Båda gränserna gäller varje scen. Maxvärdena kan förekomma i olika scener. VMAF-poäng anger varken utrymmesbesparing eller garanterad bildlikhet.

| Display / Modell | SDR-mål | HDR-mål |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K vid normalt avstånd · 3H | 6 / 9 | 7,5 / 11 |
| 4K nära · 1,5H | 3 / 6 | 4 / 8 |

Vid normalt 4K-avstånd är gränsen för genomsnittlig förlust i SDR 6 poäng. När gränsen sänktes till 4,5 poäng för video 1 på NVIDIA minskade klippets videobesparing från 94,67 % till 91,04 %. Den högsta medelförlusten sjönk från 5,95 till 4,34 poäng.

## En video på tre skärmar

Ett H.264-klipp i 1920 × 960 som konverterades till HEVC med Intel Quick Sync (ICQ 14) blev 30,69 % mindre.

| Display / Modell | Medelvärde / P95 | SDR | Resultat |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Båda godkända |
| 4K vid normalt avstånd · 3H | 6,52 / 7,63 | 6 / 9 | För högt medelvärde |
| 4K nära · 1,5H | 5,89 / 7,16 | 3 / 6 | Båda överskrids |

## Skapa en regel

Välj konvertering eller omkomprimering i konverteringsprofilen, aktivera det perceptuella läget och välj skärm. För en 1080p-film på en 4K-TV väljer du avståndet och behåller originalupplösningen. Analysen simulerar 4K och filen förblir i 1080p.

Analysen tar upp till 90 sekunder. För en fristående video behåller HWEncoderX originalet om ingen inställning sparar utrymme och klarar båda gränserna. Programmet kontrollerar även slutstorlek och bithastighet. För ISO prioriteras att slutföra titeln och rapportera avvikelser. Under Filer kan du jämföra en scen.

Om ingen inställning minskar H.265-videon inom kvalitetsgränserna kontrollerar HWEncoderX ljudfiltret. Om filtret tar bort spår kopieras originalvideon och de valda spåren sparas bara om slutfilen blir mindre. Om alla ljudspår behålls hoppas jobbet över.

## Källor och mätningar

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Perceptuellt läge](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Tester med tre GPU:er](validacion-perfiles-gpu.md)
