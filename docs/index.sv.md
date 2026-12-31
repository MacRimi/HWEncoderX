<div class="intro" markdown="1">

# Dokumentation för HWEncoderX 4

HWEncoderX anpassar komprimeringen av varje video till skärmen och tittavståndet i det perceptuella läget. GPU:n testar flera inställningar på scener från originalet. HWEncoderX söker efter den minsta filen som klarar kvalitetsgränserna.

[Perceptuellt läge](modo-perceptual.md){ .md-button .md-button--primary }
[Konfigurera servern](guia-hwencoderx.md#konfigurera-servern){ .md-button }
[Uppgradera till HWEncoderX 4.0](guia-hwencoderx.md#uppgradera-till-hwencoderx-40){ .md-button }
[Bearbeta din första video](guia-hwencoderx.md#första-jobbet){ .md-button }

</div>

## Vad vill du göra?

<div class="grid cards" markdown="1">

-   **[Konvertera H.264 till H.265](guia-hwencoderx.md#exempelregler)**

    Välj utdata codec, håll den ursprungliga upplösningen och välj ljud- och undertextspår.

-   **[Bearbeta en Blu-ray- eller UHD-ISO](guia-hwencoderx.md#iso-avbilder)**

    Granska titlarna på en okrypterad skiva och se hur HWEncoderX identifierar och organiserar episoder.

-   **[Beräkna avståndet och kontrollera kvalitetsgränserna](modo-perceptual.md)**

    Ange TV:ns storlek och avståndet från soffan för att se vilken VMAF-modell som används.

-   **[Identifiera filmer och episoder](guia-hwencoderx.md#katalog-och-metadata)**

    Konfigurera TMDB, granska matcher och spara metadata och konstverk tillsammans med videon.

</div>

## Vanliga uppgifter

- [Ändra gränssnittet och metadataspråket](guia-hwencoderx.md#språk)
- [Jämför originalet och resultatet](guia-hwencoderx.md#jämförelse)
- [Ta emot aviseringar via Telegram](guia-hwencoderx.md#telegram)
- [Felsökning av kö och GPU](guia-hwencoderx.md#felsökning)

## Testresultat

[Valideringsrapporten](validacion-perfiles-gpu.md) visar resultat för hela filmer och klipp som testades på tre GPU:er. Testerna använde NVIDIA Quadro P1000, Intel Alder Lake-P GT1 (UHD Graphics) och AMD Rembrandt Radeon 680M.
