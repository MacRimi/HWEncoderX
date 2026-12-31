# Perceptuellt läge

Det perceptuella läget anpassar komprimeringen av varje video till skärmen den visas på och till avståndet från soffan. GPU:n kodar scener ur originalet med flera inställningar. HWEncoderX jämför varje testklipp med originalet med hjälp av VMAF och söker den inställning som sparar mest utrymme inom kvalitetsgränserna.

## Hur långt från TV:n sitter du?

Mät avståndet **D** från skärmen till dina ögon när du sitter i soffan. Storleken i tum anger diagonalen. HWEncoderX beräknar skärmens höjd **H** och delar D med H. Flytta reglagen för att se hur modellen ändras.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Avståndet mellan skärmen och ögonen på en person i soffan" width="2172" height="724">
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
  <p>Exempel för en 4K-skärm i formatet 16:9. Bilden är schematisk. Resultatet visar modellen och gränserna för genomsnittlig förlust och P95 i SDR.</p>
</div>

En skärm på 65 tum är cirka 81 cm hög. På 3 m motsvarar avståndet 3,71 skärmhöjder och på 1,5 m motsvarar det 1,85. På nära håll tar detaljer och bildfel större plats i synfältet. Med **Anpassad** använder HWEncoderX 4K-modellen för 1,5H under 2,25H och modellen för 3H från och med det värdet. Full HD använder 3H.

## Så mäts kvalitetsförlusten

**VMAF** (*Video Multi-Method Assessment Fusion*) är ett mått på visuell kvalitet som Netflix utvecklade tillsammans med universitetsforskare och publicerade som ett [projekt med öppen källkod på GitHub](https://github.com/Netflix/vmaf). Modellerna kombinerar mätningar av bilden för att uppskatta hur tittare skulle bedöma videokvaliteten. De tränas på omdömen som samlats in under kontrollerade förhållanden. En yta som förlorar detaljer eller en himmel där färgband uppstår kan ge lägre poäng.

HWEncoderX väljer VMAF-modell efter målskärmen och resultatets dynamiska omfång (SDR eller HDR). Om en regel konverterar HDR till SDR gäller modellen och gränserna för SDR. Från 48 bildrutor per sekund används varianten för hög bildfrekvens.

I en film på 90 minuter tar HWEncoderX sex testklipp från olika delar av videon. Bildrutorna synkroniseras och originalet jämförs med sig självt och med varje komprimerad version. För en 4K-TV visas båda bilderna i 3840 × 2160 under analysen. För HDR10+ och Dolby Vision 8.1 mäts det kompatibla HDR-lagret, och metadata kontrolleras separat.

Förlusten för en bildruta är referensens poäng minus resultatets. En negativ skillnad räknas som noll. En minskning från 98 till 94 innebär en förlust på 4 poäng. **Medelvärdet** sammanfattar scenen. **95:e percentilen (P95)** hjälper till att upptäcka förluster som medelvärdet kan dölja. Ett P95 på 7 poäng betyder att minst 95 % av de uppmätta bildrutorna förlorade 7 poäng eller mindre.

<span id="varifrån-kommer-gränsvärdena"></span>

## Varifrån gränserna kommer

VMAF ger poängen. HWEncoderX fastställer den godtagbara förlusten utifrån [komprimeringstester med tre GPU:er](validacion-perfiles-gpu.md). I varje scen måste medelvärdet och P95 ligga inom sina respektive gränser. Det sämsta medelvärdet och det sämsta P95 kan förekomma i olika scener. Värdena är VMAF-poäng, och när de uppfylls betyder det att testklippen klarade provet.

| Skärm / Modell | Mål för SDR | Mål för HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K på normalt avstånd · 3H | 6 / 9 | 7,5 / 11 |
| 4K nära skärmen · 1,5H | 3 / 6 | 4 / 8 |

För 4K på normalt avstånd är gränsen för genomsnittlig förlust i SDR 6 poäng. När en gräns på 4,5 poäng testades med NVIDIA på testvideo 1 gick klippets videobesparing från 94,67 % till 91,04 %. Den högsta genomsnittliga förlusten sjönk från 5,95 till 4,34 poäng. Jämförelsen visar hur mycket utrymme det kostade att behålla fler detaljer i det klippet.

<span id="en-video-på-tre-skärmar"></span>

## Samma video under tre visningsförhållanden

Ett H.264-klipp i 1920 × 960 som konverterades till HEVC med Intel Quick Sync (ICQ 14) tog 30,69 % mindre plats.

| Skärm / Modell | Genomsnittlig förlust / P95 | Gräns för SDR | Resultat |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Klarar båda |
| 4K på normalt avstånd · 3H | 6,52 / 7,63 | 6 / 9 | Överskrider gränsen för medelvärdet |
| 4K nära skärmen · 1,5H | 5,89 / 7,16 | 3 / 6 | Överskrider båda |

Om du ser videon på en 4K-TV på normalt avstånd söker det perceptuella läget en annan inställning. Om du väljer Full HD klarar den här inställningen båda gränserna. Hela filens besparing beror på övriga scener och på ljud- och undertextspåren.

<span id="skapa-en-regel"></span>

## Så konfigurerar du en regel

1. Öppna en regel med **Konvertera video** eller **Komprimera om video** i **Konverteringsprofil**.
2. Aktivera **Perceptuellt läge** och välj **Målskärm**: **Full HD · 1080p**, **4K · Normalt avstånd**, **4K · Nära skärmen** eller **Anpassad**, där du anger skärmens upplösning, antal tum och avstånd.
3. Låt **Utdataupplösning** stå på **Original** i **Konvertera video**. **Komprimera om video** visar inte det fältet och behåller alltid upplösningen. En film i 1080p för en 4K-TV förblir i 1080p, och analysen simulerar uppspelning i 4K. Vid konvertering till SDR kan analysen med **Automatisk · Efter visningsförhållanden** även välja en lägre upplösning.
4. Spara regeln och använd **Filer → Testa inställningar** för att undersöka en scen innan hela videon bearbetas.

Analysen tar upp till 90 sekunder per video och behöver [tillfälligt utrymme på containerns disk](guia-hwencoderx.md#ledigt-utrymme).

### Om ingen inställning klarar gränserna

| Video | Resultat |
| --- | --- |
| Fristående video | Den hoppas över och originalet behålls. |
| **Komprimera om video** i H.265 med ett ljudfilter som tar bort spår | Videon kopieras oförändrad med de valda spåren. Resultatet sparas bara om det tar mindre plats. |
| Titel i en ISO | Det bästa uppmätta alternativet sparas, med en varning. |

För en ISO föredras det minsta resultat som klarar gränserna och sparar utrymme. Om de bara klaras med en större fil väljs den minsta av dem. Om inget alternativ klarar dem väljs det med bäst kvalitet bland dem som sparar utrymme eller, om alla blir större, det med bäst uppmätt kvalitet. Om tiden för analysen tar slut görs valet bland de alternativ som redan har mätts. När det inte finns någon användbar mätning används **Prioritera kvalitet**.

## Källor och mätningar

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Perceptuellt läge](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Tester med tre GPU:er](validacion-perfiles-gpu.md)
