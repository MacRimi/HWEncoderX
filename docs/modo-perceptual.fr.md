# Mode perceptuel

Le mode perceptuel de HWEncoderX adapte la compression de chaque vidéo à votre écran et à votre distance de visionnage. Le GPU teste plusieurs réglages sur des scènes de la vidéo originale. HWEncoderX recherche le fichier le plus petit qui respecte les limites de qualité.

## À quelle distance regardez-vous la télévision ?

Mesurez la distance **D** entre l’écran et vos yeux lorsque vous êtes assis. La taille en pouces correspond à la diagonale. HWEncoderX calcule la hauteur **H** de l’écran et divise D par H. Déplacez les curseurs pour voir le modèle changer.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Distance entre le téléviseur et les yeux d’une personne assise sur un canapé" width="2172" height="724">
    <span class="height">H = <b data-height>0,81</b> m</span>
    <span class="distance">D = <b data-distance>3,00</b> m</span>
  </div>
  <div class="controls">
    <label>Diagonale de l’écran <b><output data-inches>65</output>″</b>
      <input type="range" name="inches" min="10" max="200" value="65" step="1">
    </label>
    <label>Distance jusqu’aux yeux <b><output data-meters>3,00</output> m</b>
      <input type="range" name="distance" min="0.3" max="12" value="3" step="0.1">
    </label>
  </div>
  <output class="result" aria-live="polite">D / H = <b data-ratio>3,71</b> · 4K <b data-model>3H</b> · SDR <b data-target>6 / 9</b></output>
  <p>Exemple pour un écran 4K au format 16:9. Le schéma indique le modèle et les limites de perte moyenne et de P95 en SDR.</p>
</div>

Un écran de 65 pouces mesure environ 81 cm de haut. À 3 m, la distance représente 3,71 hauteurs d’écran. À 1,5 m, elle représente 1,85 hauteur. De près, les détails et les défauts occupent davantage de votre champ de vision. En mode personnalisé, HWEncoderX utilise le modèle 4K 1,5H en dessous de 2,25H et le modèle 3H à partir de ce seuil. Le Full HD utilise 3H.

## Comment mesurer la perte de qualité ?

**VMAF** est une métrique de qualité visuelle conçue par Netflix et des universités. Ses modèles relient les mesures de l’image aux évaluations de spectateurs dans des conditions contrôlées. Ils détectent notamment la perte de détail et les bandes dans les dégradés. HWEncoderX utilise des modèles distincts pour le SDR et le HDR et une variante à fréquence élevée dès 48 images/s.

Pour un film de 90 minutes, HWEncoderX prélève six échantillons répartis sur la vidéo. Il aligne les images et compare l’original à lui-même puis à chaque version compressée. Sur un téléviseur 4K, les deux images sont évaluées en 3840 × 2160. Pour HDR10+ et Dolby Vision 8.1, le logiciel mesure la couche HDR compatible et vérifie les métadonnées séparément.

La perte par image est la différence entre le score de référence et le score obtenu. Une différence négative compte pour zéro. Passer de 98 à 94 représente une perte de 4 points. La **moyenne** résume la scène. Pour 95 % des images mesurées, la perte est inférieure ou égale au **95e percentile (P95)**. Celui-ci révèle les pertes élevées que la moyenne peut masquer.

## D’où viennent les seuils ?

HWEncoderX a fixé ces seuils à partir de tests de compression sur plusieurs GPU. VMAF fournit les scores. Le projet détermine la perte acceptable pour chaque condition de visionnage. Les deux limites s’appliquent à chaque scène. Les maxima peuvent provenir de scènes différentes. Ces points VMAF ne représentent ni un pourcentage d’économie ni une garantie d’identité visuelle.

| Affichage / Modèle | Cible de SDR | Cible HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K à distance de vision normale · 3H | 6 / 9 | 7,5 / 11 |
| 4K de près · 1,5H | 3 / 6 | 4 / 8 |

En 4K à distance habituelle, la limite de perte moyenne en SDR est de 6 points. Pour la vidéo 1 sur NVIDIA, un seuil de 4,5 points a fait passer l’économie vidéo de l’extrait de 94,67 % à 91,04 %. La perte moyenne maximale est passée de 5,95 à 4,34 points.

## Une vidéo sur trois écrans

Un extrait H.264 de 1920 × 960 converti en HEVC avec Intel Quick Sync (ICQ 14) a perdu 30,69 % de sa taille.

| Affichage / Modèle | Moyenne / P95 | SDR | Résultat |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Deux seuils respectés |
| 4K à distance de vision normale · 3H | 6,52 / 7,63 | 6 / 9 | Moyenne trop élevée |
| 4K de près · 1,5H | 5,89 / 7,16 | 3 / 6 | Deux seuils dépassés |

## Configurer une règle

Dans le profil de conversion, choisissez la conversion ou la recompression, activez le mode perceptuel et sélectionnez l’écran. Pour un film 1080p sur un téléviseur 4K, choisissez votre distance et conservez la résolution originale. L’analyse simule la lecture en 4K et le fichier reste en 1080p.

L’analyse dure jusqu’à 90 secondes. Pour une vidéo indépendante, HWEncoderX conserve l’original si aucun réglage ne réduit la taille tout en respectant les deux limites. Il vérifie aussi la taille et le débit du résultat. Pour une ISO, la priorité est de traiter le titre complet et de signaler les écarts. Dans Fichiers, vous pouvez comparer une scène avant de choisir.

Si aucun réglage ne réduit la taille de la vidéo H.265 dans les limites de qualité, HWEncoderX vérifie le filtre audio. Si des pistes sont exclues, il copie la vidéo originale et enregistre les pistes choisies uniquement si le fichier final est plus petit. Si toutes les pistes audio sont conservées, la tâche est ignorée.

## Sources et mesures

- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Mode perceptuel](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Tests sur trois GPU](validacion-perfiles-gpu.md)
