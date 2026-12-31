# Mode perceptuel

Le mode perceptuel adapte la compression de chaque vidéo à l’écran sur lequel elle est regardée et à la distance depuis le canapé. Le GPU encode des scènes de l’original avec plusieurs réglages. HWEncoderX compare chaque échantillon à l’original avec VMAF et recherche le réglage qui économise le plus d’espace dans les limites de qualité.

## À quelle distance regardez-vous la télévision ?

Mesurez la distance **D** entre l’écran et vos yeux lorsque vous êtes assis sur le canapé. La taille en pouces correspond à la diagonale. HWEncoderX calcule la hauteur **H** de l’écran et divise D par H. Déplacez les curseurs pour voir comment le modèle change.

<div class="viewing" data-viewing>
  <div class="diagram">
    <img src="../../assets/viewing-distance.png" alt="Distance entre l’écran et les yeux d’une personne assise sur un canapé" width="2172" height="724">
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
  <p>Exemple pour un écran 4K au format 16:9. L’illustration est schématique. Le résultat indique le modèle et les limites de perte moyenne et de P95 en SDR.</p>
</div>

Un écran de 65 pouces mesure environ 81 cm de haut. À 3 m, la distance représente 3,71 hauteurs d’écran. À 1,5 m, elle en représente 1,85. De près, les détails et les défauts occupent davantage de place dans le champ de vision. Avec **Personnalisé**, HWEncoderX utilise le modèle 4K 1,5H en dessous de 2,25H et le modèle 3H à partir de cette valeur. Le Full HD utilise 3H.

<span id="comment-mesurer-la-perte-de-qualité"></span>

## Comment se mesure la perte de qualité

**VMAF** (*Video Multi-Method Assessment Fusion*) est une métrique de qualité visuelle que Netflix a développée avec des chercheurs universitaires et publiée comme [projet open source sur GitHub](https://github.com/Netflix/vmaf). Ses modèles combinent des mesures de l’image pour estimer la note que des spectateurs donneraient à la qualité de la vidéo. Ils sont entraînés avec des évaluations recueillies dans des conditions contrôlées. Une texture qui perd ses détails ou un ciel où apparaissent des bandes de couleur peuvent faire baisser le score.

HWEncoderX choisit le modèle VMAF selon l’écran cible et la plage dynamique du résultat (SDR ou HDR). Si une règle convertit le HDR en SDR, le modèle et les limites SDR s’appliquent. À partir de 48 images par seconde, il utilise la variante conçue pour les cadences élevées.

Pour un film de 90 minutes, HWEncoderX prélève six échantillons répartis sur toute la vidéo. Il aligne les images et compare l’original à lui-même, puis à chaque version compressée. Pour un téléviseur 4K, les deux images sont présentées en 3840 × 2160 pendant l’analyse. En HDR10+ et en Dolby Vision 8.1, il mesure la couche HDR compatible et vérifie les métadonnées séparément.

La perte de chaque image est le score de référence moins celui du résultat. Une différence négative compte pour zéro. Passer de 98 à 94 représente une perte de 4 points. La **moyenne** résume la scène. Le **95e percentile (P95)** aide à repérer des pertes que la moyenne peut masquer. Un P95 de 7 points signifie qu’au moins 95 % des images mesurées ont perdu 7 points ou moins.

<span id="doù-viennent-les-seuils"></span>

## D’où viennent les limites

VMAF fournit les scores. HWEncoderX fixe la perte acceptable à partir de [tests de compression sur trois GPU](validacion-perfiles-gpu.md). Dans chaque scène, la moyenne et le P95 doivent rester dans leurs limites respectives. La pire moyenne et le pire P95 peuvent provenir de scènes différentes. Les valeurs sont des points VMAF, et leur respect indique que les échantillons ont réussi le test.

| Écran / Modèle | Objectif SDR | Objectif HDR |
| --- | ---: | ---: |
| Full HD · 3H | 3,5 / 7 | 5 / 9 |
| 4K à distance habituelle · 3H | 6 / 9 | 7,5 / 11 |
| 4K de près · 1,5H | 3 / 6 | 4 / 8 |

En 4K à distance habituelle, la limite de perte moyenne en SDR est de 6 points. Avec une limite de 4,5 points, testée avec NVIDIA sur la vidéo de test 1, l’économie vidéo de l’extrait est passée de 94,67 % à 91,04 %. La perte moyenne maximale est descendue de 5,95 à 4,34 points. Cette comparaison montre l’espace qu’a coûté la conservation de détails supplémentaires dans cet extrait.

<span id="une-vidéo-sur-trois-écrans"></span>

## Une même vidéo dans trois conditions de visionnage

Un échantillon H.264 de 1920 × 960 converti en HEVC avec Intel Quick Sync (ICQ 14) a occupé 30,69 % d’espace en moins.

| Écran / Modèle | Perte moyenne / P95 | Limite SDR | Résultat |
| --- | ---: | ---: | --- |
| Full HD · 3H | 3,40 / 4,30 | 3,5 / 7 | Respecte les deux |
| 4K à distance habituelle · 3H | 6,52 / 7,63 | 6 / 9 | Dépasse la limite de la moyenne |
| 4K de près · 1,5H | 5,89 / 7,16 | 3 / 6 | Dépasse les deux |

Si la vidéo est regardée sur un téléviseur 4K à distance habituelle, le mode perceptuel recherche un autre réglage. Si vous choisissez Full HD, ce réglage respecte les deux limites. L’économie sur le fichier complet dépend des autres scènes ainsi que des pistes audio et des sous-titres.

## Configurer une règle

1. Dans **Profil de conversion**, ouvrez une règle qui utilise **Convertir la vidéo** ou **Recomprimer la vidéo**.
2. Activez **Mode perceptuel** et choisissez l’**Écran cible** : **Full HD · 1080p**, **4K · Distance habituelle**, **4K · Visionnage rapproché** ou **Personnalisé**, qui demande la résolution de l’écran, sa taille en pouces et la distance.
3. Dans **Convertir la vidéo**, laissez **Résolution de sortie** sur **Original**. **Recomprimer la vidéo** n’affiche pas ce champ et conserve toujours la résolution. Un film 1080p destiné à un téléviseur 4K reste en 1080p, et l’analyse simule sa lecture en 4K. Lors d’une conversion en SDR, **Automatique · Selon le visionnage** permet à l’analyse de choisir aussi une résolution inférieure.
4. Enregistrez la règle et utilisez **Fichiers → Tester les réglages** pour examiner une scène avant de traiter la vidéo complète.

L’analyse dure jusqu’à 90 secondes par vidéo et nécessite un [espace temporaire sur le disque du conteneur](guia-hwencoderx.md#espace-libre).

### Si aucun réglage ne respecte les limites

| Vidéo | Résultat |
| --- | --- |
| Vidéo indépendante | Elle est ignorée et l’original est conservé. |
| **Recomprimer la vidéo** en H.265 avec un filtre audio qui supprime des pistes | La vidéo est copiée intacte avec les pistes choisies. Le résultat n’est enregistré que s’il occupe moins d’espace. |
| Titre d’une ISO | La meilleure option mesurée est enregistrée, avec un avertissement. |

Pour une ISO, la priorité va au plus petit résultat qui respecte les limites et économise de l’espace. Si seuls des fichiers plus volumineux les respectent, le plus petit d’entre eux est retenu. Si aucune option ne les respecte, HWEncoderX retient celle de meilleure qualité parmi celles qui économisent de l’espace ou, si toutes augmentent la taille, celle dont la qualité mesurée est la meilleure. Si le temps d’analyse est épuisé, le choix se fait parmi les options déjà mesurées. Lorsqu’aucune mesure n’est utilisable, **Privilégier la qualité** s’applique.

## Sources et mesures

- [Toward a Better Quality Metric for the Video Community · Netflix](https://netflixtechblog.com/toward-a-better-quality-metric-for-the-video-community-7ed94e752a30)
- [VMAF v1 · Netflix](https://netflixtechblog.com/vmaf-v1-good-is-not-good-enough-60d7e4244ea8)
- [VMAF · SDR / HDR · 1080p / 4K](https://github.com/Netflix/vmaf/blob/159f2da61118d3b9f20f0ae39cf6bfa7a6057a82/resource/doc/models_v1.md)
- [HWEncoderX · Mode perceptuel](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/perceptual.py#L14-L24) · [D / H](https://github.com/MacRimi/HWEncoderX/blob/main/hwencoderx/profiles.py#L28-L43)
- [Tests sur trois GPU](validacion-perfiles-gpu.md)
