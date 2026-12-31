<div class="intro" markdown="1">

<div class="intro-feature" markdown="1">

HWEncoderX konvertuje videá a znova ich komprimuje pomocou GPU servera. Perceptuálny režim porovnáva pomocou VMAF scény originálu s ich komprimovanými verziami a hľadá najväčšiu úsporu, ktorá dodrží limity kvality pre danú obrazovku a vzdialenosť sledovania.

[Perceptuálny režim](modo-perceptual.md){ .md-button .md-button--primary }

</div>

<div class="intro-links" markdown="1">

- [Nastavenie servera](guia-hwencoderx.md#nastavenie-servera)
- [Spracovanie prvého videa](guia-hwencoderx.md#prvá-úloha)
- [Aktualizácia HWEncoderX](guia-hwencoderx.md#aktualizácia-hwencoderx)

</div>

</div>

## Čo chcete urobiť?

<div class="grid cards" markdown="1">

-   **[Konvertovať H.264 na H.265](guia-hwencoderx.md#príklady-pravidiel)**

    Vybrať výstupný kodek, zachovať pôvodné rozlíšenie a zvoliť zvukové stopy a titulky.

-   **[Používať viac GPU](guia-hwencoderx.md#viac-gpu-naraz)**

    Konvertovať na každej karte jedno video, rezervovať kartu pre inú aplikáciu a určiť, ktoré karty používa každé pravidlo.

-   **[Ovládať front](guia-hwencoderx.md#front-úloh)**

    Skenovať priečinok, pozastaviť front, zrušiť čakajúce úlohy a zopakovať neúspešné.

-   **[Vypočítať vzdialenosť a limity kvality](modo-perceptual.md)**

    Zadať uhlopriečku televízora v palcoch a vzdialenosť od pohovky a zistiť, ktorý model VMAF sa použije.

-   **[Spracovať ISO z disku Blu-ray alebo UHD](guia-hwencoderx.md#obrazy-iso)**

    Vybrať tituly z nezašifrovaného disku a identifikovať epizódy seriálu.

-   **[Identifikovať filmy a epizódy](guia-hwencoderx.md#katalóg-a-metadáta)**

    Vyhľadať údaje v TMDB, skontrolovať zhody a uložiť údaje o titule a obaly k videu.

</div>

## Časté otázky

- [Nastavenie oprávnení priečinkov](guia-hwencoderx.md#oprávnenia-priečinkov)
- [Prečo sa video preskočilo](guia-hwencoderx.md#preskočené-videá)
- [Porovnanie originálu a výsledku](guia-hwencoderx.md#porovnanie)
- [Oznámenia cez Telegram](guia-hwencoderx.md#telegram)
- [Zmena jazyka rozhrania a údajov o tituloch](guia-hwencoderx.md#jazyky)
- [Riešenie problémov](guia-hwencoderx.md#riešenie-problémov)

## Výsledky testov

[Správa o overení](validacion-perfiles-gpu.md) obsahuje výsledky celých filmov a úsekov na troch GPU: NVIDIA Quadro P1000, Intel Alder Lake-P GT1 (UHD Graphics) a AMD Rembrandt Radeon 680M.
