<div class="intro" markdown="1">

<div class="intro-feature" markdown="1">

HWEncoderX convertit et recomprime des vidéos avec le GPU du serveur. Le mode perceptuel s’appuie sur VMAF pour comparer des scènes de l’original à leurs versions compressées et recherche la plus forte économie qui respecte les limites de qualité pour l’écran et la distance de visionnage.

[Mode perceptuel](modo-perceptual.md){ .md-button .md-button--primary }

</div>

<div class="intro-links" markdown="1">

- [Préparer le serveur](guia-hwencoderx.md#préparer-le-serveur)
- [Traiter la première vidéo](guia-hwencoderx.md#traiter-la-première-vidéo)
- [Mettre à jour HWEncoderX](guia-hwencoderx.md#mettre-à-jour-hwencoderx)

</div>

</div>

## Que souhaitez-vous faire ?

<div class="grid cards" markdown="1">

-   **[Convertir du H.264 en H.265](guia-hwencoderx.md#exemples-de-règles)**

    Choisir le codec de sortie, garder la résolution d’origine et sélectionner les pistes audio et les sous-titres.

-   **[Utiliser plusieurs GPU](guia-hwencoderx.md#utiliser-plusieurs-gpu)**

    Convertir une vidéo sur chaque carte, en réserver une à une autre application et choisir celles qu’utilise chaque règle.

-   **[Gérer la file d’attente](guia-hwencoderx.md#file-dattente)**

    Scanner le dossier, mettre en pause, annuler les tâches en attente et relancer les échecs.

-   **[Calculer la distance et les limites de qualité](modo-perceptual.md)**

    Indiquer la taille du téléviseur en pouces et la distance depuis le canapé pour savoir quel modèle VMAF s’applique.

-   **[Traiter une ISO Blu-ray ou UHD](guia-hwencoderx.md#images-iso)**

    Choisir les titres d’un disque non chiffré et identifier les épisodes d’une série.

-   **[Identifier des films et des épisodes](guia-hwencoderx.md#catalogue-et-métadonnées)**

    Interroger TMDB, vérifier les correspondances et enregistrer les fiches et les jaquettes à côté de la vidéo.

</div>

## Questions fréquentes

- [Donner accès aux dossiers](guia-hwencoderx.md#droits-daccès-aux-dossiers)
- [Savoir pourquoi une vidéo est ignorée](guia-hwencoderx.md#vidéos-ignorées)
- [Comparer l’original et le résultat](guia-hwencoderx.md#comparateur)
- [Recevoir des notifications Telegram](guia-hwencoderx.md#telegram)
- [Changer la langue de l’interface et des fiches](guia-hwencoderx.md#langues)
- [Résoudre les incidents](guia-hwencoderx.md#dépannage)

## Résultats des tests

Le [rapport de validation](validacion-perfiles-gpu.md) réunit les résultats obtenus sur des films complets et des extraits avec trois GPU : une NVIDIA Quadro P1000, un Intel Alder Lake-P GT1 (UHD Graphics) et une AMD Rembrandt Radeon 680M.
