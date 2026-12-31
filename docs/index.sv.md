<div class="intro" markdown="1">

<div class="intro-feature" markdown="1">

HWEncoderX konverterar och komprimerar om videor med serverns GPU. Det perceptuella läget använder VMAF för att jämföra scener ur originalet med deras komprimerade versioner och söker den största besparing som håller sig inom kvalitetsgränserna för skärmen och betraktningsavståndet.

[Perceptuellt läge](modo-perceptual.md){ .md-button .md-button--primary }

</div>

<div class="intro-links" markdown="1">

- [Konfigurera servern](guia-hwencoderx.md#konfigurera-servern)
- [Bearbeta den första videon](guia-hwencoderx.md#första-jobbet)
- [Uppdatera HWEncoderX](guia-hwencoderx.md#uppdatera-hwencoderx)

</div>

</div>

## Vad vill du göra?

<div class="grid cards" markdown="1">

-   **[Konvertera H.264 till H.265](guia-hwencoderx.md#exempel-på-regler)**

    Välj kodek för utdata, behåll originalupplösningen och välj ljud- och undertextspår.

-   **[Använda flera GPU:er](guia-hwencoderx.md#flera-gpuer-samtidigt)**

    Konvertera en video på varje kort, reservera ett kort för ett annat program och välj vilka kort varje regel använder.

-   **[Styra kön](guia-hwencoderx.md#jobbkö)**

    Skanna mappen, pausa, avbryt det som väntar och försök igen med det som misslyckats.

-   **[Beräkna avståndet och kvalitetsgränserna](modo-perceptual.md)**

    Ange TV:ns storlek i tum och avståndet från soffan för att se vilken VMAF-modell som används.

-   **[Bearbeta en ISO från Blu-ray eller UHD](guia-hwencoderx.md#iso-avbildningar)**

    Välj titlar på en okrypterad skiva och identifiera avsnitten i en serie.

-   **[Identifiera filmer och avsnitt](guia-hwencoderx.md#katalog-och-metadata)**

    Sök i TMDB, granska träffarna och spara titeluppgifter och omslag bredvid videon.

</div>

## Vanliga frågor

- [Ge mapparna rätt behörigheter](guia-hwencoderx.md#mappbehörigheter)
- [Ta reda på varför en video hoppas över](guia-hwencoderx.md#överhoppade-videor)
- [Jämför originalet och resultatet](guia-hwencoderx.md#jämförelse)
- [Få aviseringar via Telegram](guia-hwencoderx.md#telegram)
- [Byt språk i gränssnittet och titeluppgifterna](guia-hwencoderx.md#språk)
- [Lös problem](guia-hwencoderx.md#felsökning)

## Testresultat

[Valideringsrapporten](validacion-perfiles-gpu.md) samlar resultaten för hela filmer och klipp på tre GPU:er: en NVIDIA Quadro P1000, en Intel Alder Lake-P GT1 (UHD Graphics) och en AMD Rembrandt Radeon 680M.
