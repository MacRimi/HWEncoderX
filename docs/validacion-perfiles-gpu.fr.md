# Validation des profils GPU de HWEncoderX

Le banc d’essai comprenait trois GPU répartis sur deux systèmes. Le système principal utilisait une NVIDIA Quadro P1000 avec NVENC et un Intel Alder Lake-P GT1 (UHD Graphics) avec Quick Sync. Le second utilisait une AMD Rembrandt Radeon 680M avec VAAPI.

## 1. Résumé

Nous avons effectué sept recompressions intégrales sur trois vidéos 4K HEVC de 10 bits en mode Automatique · Standard. Nous avons comparé 36 combinaisons de GPU et de mode sur des clips de trois sources UHD et 12 sur un clip AVC HD. Les résultats ont conservé la résolution, le taux d'images, la plage dynamique, l'audio et les sous-titres. Les sept vérifications d'intégrité, y compris HDR10 et la conservation Dolby Vision 8.1, le cas échéant. Six positions par film ont donné 42 mesures.

- Vidéo de test 1 a réalisé des économies substantielles avec de faibles pertes. NVIDIA a économisé 65,19% de la taille du fichier et Intel a économisé 69,47%. Les deux versions semblaient identiques dans la revue visuelle.
- Pour Vidéo de test 2, NVIDIA a économisé 47,17% et Intel a économisé 41,69%. Intel a subi une perte moyenne maximale plus faible sur les six scènes (6,11 contre 7,76).
- Vidéo de test 3 était la source la plus exigeante. NVIDIA a économisé 30,29%, Intel 20,01% et AMD 12,86%. Intel et AMD ont enregistré des pertes moyennes maximales similaires de 7,39 et 7,42 points. NVIDIA a atteint 8,49.
- Les profils standard UHD SDR donnent des résultats cohérents. HDR10 et Dolby Vision exigent un équilibre entre économies et détails, en particulier sur NVIDIA dans les scènes exigeantes.
- La validation a permis d'identifier et de corriger une erreur de précision dans la vérification de synchronisation audio. Les données sources copiées sont demeurées intactes.

Les résultats décrivent ces GPU, les pilotes, les sources et les configurations. La section 9 détaille les 27 réglages de révision. Les mesures en longueur correspondent aux profils énumérés pour chaque essai.

## 2. Périmètre et méthodologie

### Matériel et environnement

| GPU | Encodeur | Chauffeur | Environnement d'essai |
| --- | --- | --- | --- |
| NVIDIA Quadro P1000 (Pascal) | NVENC HEVC P6 | nvidia 580.173.02 | LXC avec entrée et sortie sur le NAS |
| Intel Alder Lake-P GT1 (UHD Graphics) | Quick Sync HEVC (QSV) | i915 | LXC avec entrée et sortie sur le NAS |
| AMD Rembrandt Radeon 680M | VAAPI HEVC | amdgpu | LXC avec entrée et sortie locale |

Les tests ont utilisé Jellyfin FFmpeg 7.1.4 avec MKVToolNix, dovi_tool et hdr10plus_tool pour reconstruire et vérifier HDR. AMD a passé des tests HEVC 8 bits et 10 bits en utilisant QP matérielle et VBR. QVBR limitée reste non vérifié. Tests HEVC VBR adaptatifs 10 bits Intel passé. Le module noyau identifie le pilote pour Intel et AMD.

NVIDIA et Intel ont utilisé le profil 24 pour six encodes complets. AMD a utilisé le profil diagnostique 26. L'étalonnage AMD s'applique à Rembrandt / Radeon 680M. Les tests ont utilisé des files d'attente et des dossiers séparés avec les fichiers sources montés en lecture seule.

### Sources et paramètres

| Source | Format | Taille (GiB) | Résolution | Gamme dynamique | Durée du conteneur | Débit vidéo original | Pistes audio et sous-titres | Clip demandé |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: | --- |
| Vidéo de test 1 | MKV · HEVC | 91,57 | 3840 × 2160 · 10 bits | SDR | 02:06:50 | 92,13 Mbps | 8 / 3 | 00:31:42 · 15 s |
| Vidéo de test 2 | MKV · HEVC | 91,46 | 3840 × 2160 · 10 bits | HDR10 | 02:56:47 | 64,20 Mbps | 5 / 7 | 00:44:11 · 15 s |
| Vidéo de test 3 | MKV · HEVC | 58,43 | 3840 × 2160 · 10 bits | Dolby Vision 8.1 | 01:30:01 | 87,46 Mbps | 3 / 8 | 00:22:30 · 15 s |
| Vidéo de test 4 | MKV · AVC | 3,59 | 1920 × 1080 · 8 bits | SDR | 01:04:03 | 7,82 Mbps | 2 / 3 | 00:22:31 · 15 s |
| Vidéo de test 5 | MKV · AVC | 3,40 | 1920 × 960 · 8 bits | SDR | 00:47:50 | 8,89 Mbps | 2 / 3 | 00:11:57 · 15 s |

Tous les tests ont retenu MKV, résolution originale, profondeur 10 bits et toutes les pistes. Les filtres d'image, l'échelle, les limites de compression et le mode perceptuel ont été désactivés. Chaque encodeur a utilisé le même clip vidéo. L'alignement des images a donné 372, 384 et 408 images, d'une durée de 15.515, 16.058 et 17.141 secondes.

### Évaluation qualité

1. Chaque clip est copié avec la vidéo originale. Chaque GPU traite le même bloc dans le mode sélectionné. Nous vérifions les dimensions, le nombre de cadres et la portée dynamique. Les métadonnées HDR sont restaurées et vérifiées.
2. Nous décodons l'original et la sortie séquentiellement et comparons les images identiques. Nous mesurons l'original contre lui-même et contre la sortie. Cela entraîne une perte relative en utilisant les modèles SDR et HDR VMAF du projet pour 4K à distance de vision normale (`3d0h`).
3. Pour chaque film, nous extrayons 24 cadres alignés à six positions, 10%, 25%, 40%, 55%, 70% et 85% de sa durée. Chaque comparaison utilise le même décodeur pour les deux versions, QSV sur le système principal et VAAPI sur AMD. Le décodage peut différer légèrement d'un système à l'autre. L'analyse HDR mesure la couche de base compatible et vérifie séparément les métadonnées dynamiques.
4. Pour chaque image, nous calculons `max(0, VMAF_reference - VMAF_result)`. Nous enregistrons la moyenne et le 95e centile (P95) de ces pertes. Les comparaisons utilisent la pire moyenne et la pire P95 pour six postes. Une perte plus faible indique une plus grande fidélité dans le cadre du modèle. La mesure couvre les scènes échantillonnées.
5. Pour HDR, nous vérifions les hachages SHA-256, les nombres et le calendrier des paquets pour chaque piste copiée. Pour le DTS, nous utilisons FFmpeg streamhash pour chaque piste. Langues, drapeaux, profondeur des bits, résolution et signalisation dynamique de portée sont préservés.

HWEncoderX utilise des cibles de qualité internes. La référence standard UHD SDR est la perte moyenne de 4,5 et 7 P95. Pour UHD HDR/DV, les valeurs sont de 6 et 9. Les cibles perceptives de distance normale sont 6/9 pour le DTS et 7.5/11 pour le DDH. Les préréglages automatiques utilisent des réglages étalonnés et ces critères guident leur examen. Le mode perceptuel mesure la source et sélectionne les paramètres en fonction de ses scènes. H.264 à HEVC utilise des références distinctes.

## 3. Résultats sur des films complets

### Taille et débit

| Vidéo | GPU | Réglage standard | Original (Gib) | Produit (Gib) | Total des économies | Économies vidéo | Original → sortie vidéo (Mbps) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Vidéo de test 1 | NVIDIA P1000 | CQ 23 | 91,57 | 31,88 | 65,19 % | 73,21 % | 92,13 → 24,68 |
| Vidéo de test 1 | Intel QSV | VBR 20,27 Mbps | 91,57 | 27,95 | 69,47 % | 78,02 % | 92,13 → 20,25 |
| Vidéo de test 2 | NVIDIA P1000 | CQ 22 | 91,46 | 48,31 | 47,17 % | 55,75 % | 64,20 → 28,41 |
| Vidéo de test 2 | Intel QSV | VBR 32,74 Mbps | 91,46 | 53,33 | 41,69 % | 49,26 % | 64,20 → 32,57 |
| Vidéo de test 3 | NVIDIA P1000 | CQ 20 | 58,43 | 40,73 | 30,29 % | 32,18 % | 87,46 → 59,31 |
| Vidéo de test 3 | Intel QSV | VBR 69,97 Mbps | 58,43 | 46,74 | 20,01 % | 21,27 % | 87,46 → 68,86 |
| Vidéo de test 3 | AMD 680M | VBR 76,96 Mbps | 58,43 | 50,92 | 12,86 % | 13,67 % | 87,46 → 75,50 |

One GiB equals 2³⁰ bytes and Mbps means 10⁶ bits per second. Les économies totales comprennent l'audio, les sous-titres et les frais généraux des conteneurs.

### Qualité, intégrité et performance

| Vidéo | GPU | Moyenne sur 6 scènes | La pire moyenne | Pire P95 | Scènes | Titres (audio / sous-titres) | HDR vérifié | Durée totale (minute) | Vitesse de codage |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| Vidéo de test 1 | NVIDIA P1000 | 2,46 | 2,81 | 2,98 | 6/6 | 8 / 3 · intacts | SDR | 64,8 | 2,52× |
| Vidéo de test 1 | Intel QSV | 2,52 | 2,85 | 3,64 | 6/6 | 8 / 3 · intacts | SDR | 93,3 | 1,63× |
| Vidéo de test 2 | NVIDIA P1000 | 4,98 | 7,76 | 9,00 | 6/6 | 5 / 7 · intacts | Oui · HDR10 | 142,2 | 2,25× |
| Vidéo de test 2 | Intel QSV | 3,66 | 6,11 | 8,53 | 6/6 | 5 / 7 · intacts | Oui · HDR10 | 260,8 | 1,14× |
| Vidéo de test 3 | NVIDIA P1000 | 6,50 | 8,49 | 8,76 | 6/6 | 3 / 8 · intacts | Oui · Dolby Vision | 200,8 | 2,08× |
| Vidéo de test 3 | Intel QSV | 5,25 | 7,39 | 9,28 | 6/6 | 3 / 8 · intacts | Oui · Dolby Vision | 181,5 | 1,22× |
| Vidéo de test 3 | AMD 680M | 5,73 | 7,42 | 7,73 | 6/6 | 3 / 8 · intacts | Oui · Dolby Vision | 67,2 | 2,29× |

Les temps de réponse comprennent l'analyse initiale, l'encodage, la restauration et la vérification du HDR. La vitesse vient du statut d'encodage final. Les heures NVIDIA et Intel incluent les E/S NAS et le travail GPU simultané. AMD a utilisé le disque local. Le transfert initial d'Vidéo de test 3 à AMD a pris 89 minutes sur un lien de 100 Mbps. Les transferts et les vérifications supplémentaires de récupération ont été programmés séparément. La table mesure l'ensemble du flux de travail. Les journaux périodiques utilisent des horloges différentes sur chaque système. La durée totale de la file d'attente et la vitesse d'encodage déclarée sont les mesures les plus fiables.

### Perte par scène pour chaque film

Chaque cellule montre la perte moyenne / P95 pour les mêmes positions vidéo.

#### Vidéo de test 1

| Fonction | Heure(s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 761,010 | 2,32 / 2,61 | 2,33 / 2,77 |
| 25 % | 1902,484 | 1,99 / 2,59 | 1,94 / 3,08 |
| 40 % | 3043,958 | 2,74 / 2,98 | 2,85 / 3,54 |
| 55 % | 4185,431 | 2,50 / 2,73 | 2,81 / 3,62 |
| 70 % | 5326,905 | 2,38 / 2,49 | 2,33 / 2,96 |
| 85 % | 6468,379 | 2,81 / 2,92 | 2,85 / 3,64 |

#### Vidéo de test 2

| Fonction | Heure(s) | NVIDIA P1000 | Intel QSV |
| --- | ---: | ---: | ---: |
| 10 % | 1060,726 | 5,33 / 7,64 | 4,23 / 8,53 |
| 25 % | 2651,774 | 1,76 / 3,68 | 1,05 / 3,28 |
| 40 % | 4242,780 | 4,77 / 5,28 | 2,96 / 3,99 |
| 55 % | 5833,828 | 5,01 / 6,86 | 3,63 / 4,64 |
| 70 % | 7424,876 | 7,76 / 9,00 | 6,11 / 6,75 |
| 85 % | 9015,924 | 5,23 / 5,60 | 3,97 / 4,79 |

#### Vidéo de test 3

| Fonction | Heure(s) | NVIDIA P1000 | Intel QSV | AMD 680M |
| --- | ---: | ---: | ---: | ---: |
| 10 % | 540,165 | 8,49 / 8,76 | 7,39 / 9,28 | 7,42 / 7,73 |
| 25 % | 1350,391 | 6,69 / 6,82 | 5,39 / 6,91 | 6,15 / 6,95 |
| 40 % | 2160,575 | 6,61 / 7,09 | 5,41 / 6,89 | 5,59 / 5,76 |
| 55 % | 2970,801 | 6,25 / 6,77 | 5,21 / 6,36 | 5,97 / 6,45 |
| 70 % | 3781,027 | 5,57 / 7,37 | 4,30 / 6,31 | 4,72 / 6,04 |
| 85 % | 4591,212 | 5,42 / 8,12 | 3,81 / 8,29 | 4,55 / 7,67 |

## 4. Comparaison des modes sur les clips HEVC UHD

CQ (NVIDIA), ICQ (Intel) et QP (AMD) sont des échelles spécifiques à l'encodeur. VBR est le débit variable cible en Mbps calculé à partir du débit vidéo source complète. Des économies s'appliquent ici aux clips vidéo. Les dernières mesures alignées pour chaque réglage comprennent des essais avant la révision finale du profil. Les résultats NVIDIA Dolby Vision pour CQ 18/20/22 sont regroupés par valeur testée, correspondant à la qualité, la norme et la compression en révision 24.

### Vidéo de test 1 · 4K SDR

| GPU | Mode | Réglage testé | Économies vidéo | Perte moyenne maximale | P95 | Cible perceptible |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualité | CQ 20 | 60,22 % | 1,99 | 2,16 | — |
| NVIDIA NVENC | Norme | CQ 23 | 73,98 % | 2,48 | 2,67 | — |
| NVIDIA NVENC | Compression | CQ 26 | 84,11 % | 3,18 | 3,44 | — |
| NVIDIA NVENC | Perceptuel | CQ 32 | 94,67 % | 5,95 | 6,33 | Objectif atteint |
| Intel QSV | Qualité | VBR 30,40 Mbps | 67,74 % | 1,84 | 2,45 | — |
| Intel QSV | Norme | VBR 20,27 Mbps | 78,48 % | 2,32 | 2,74 | — |
| Intel QSV | Compression | VBR 16,58 Mbps | 82,21 % | 2,58 | 3,04 | — |
| Intel QSV | Perceptuel | ICQ 18 | 93,30 % | 5,47 | 6,69 | Objectif atteint |
| AMD VAAPI | Qualité | QP 15 | 71,52 % | 2,51 | 2,57 | — |
| AMD VAAPI | Norme | QP 18 | 85,72 % | 3,38 | 3,50 | — |
| AMD VAAPI | Compression | QP 22 | 90,57 % | 4,39 | 4,64 | — |
| AMD VAAPI | Perceptuel | QP 25 | 94,01 % | 5,67 | 6,01 | Objectif atteint |

### Vidéo de test 2 · 4K HDR10

| GPU | Mode | Réglage testé | Économies vidéo | Perte moyenne maximale | P95 | Cible perceptible |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualité | CQ 18 | 19,90 % | 0,61 | 2,46 | — |
| NVIDIA NVENC | Norme | CQ 22 | 51,10 % | 2,03 | 5,04 | — |
| NVIDIA NVENC | Compression | CQ 24 | 62,93 % | 3,51 | 7,86 | — |
| NVIDIA NVENC | Perceptuel | CQ 25 | 67,23 % | 4,36 | 9,48 | Objectif atteint |
| Intel QSV | Qualité | VBR 43,65 Mbps | 38,82 % | 1,02 | 3,49 | — |
| Intel QSV | Norme | VBR 32,74 Mbps | 54,18 % | 1,75 | 5,65 | — |
| Intel QSV | Compression | VBR 25,68 Mbps | 64,04 % | 3,16 | 8,89 | — |
| Intel QSV | Perceptuel | ICQ 11 | 71,86 % | 4,92 | 9,85 | Objectif atteint |
| AMD VAAPI | Qualité | QP 14 | 51,67 % | 2,29 | 5,87 | — |
| AMD VAAPI | Norme | QP 16 | 60,33 % | 3,67 | 6,67 | — |
| AMD VAAPI | Compression | QP 18 | 72,19 % | 5,74 | 9,68 | — |
| AMD VAAPI | Perceptuel | QP 19 | 74,81 % | 6,49 | 9,99 | Objectif atteint |

### Vidéo de test 3 · 4K DV 8.1

| GPU | Mode | Réglage testé | Économies vidéo | Perte moyenne maximale | P95 | Cible perceptible |
| --- | --- | --- | ---: | ---: | ---: | --- |
| NVIDIA NVENC | Qualité | CQ 18 | 1,75 % | 6,66 | 7,19 | — |
| NVIDIA NVENC | Norme | CQ 20 | 29,19 % | 8,34 | 8,84 | — |
| NVIDIA NVENC | Compression | CQ 22 | 44,57 % | 9,27 | 9,90 | — |
| NVIDIA NVENC | Perceptuel | CQ 19 | 14,44 % | 7,34 | 8,05 | Objectif atteint |
| Intel QSV | Qualité | VBR 79,59 Mbps | 9,68 % | 6,02 | 8,55 | — |
| Intel QSV | Norme | VBR 69,97 Mbps | 19,91 % | 6,76 | 9,65 | — |
| Intel QSV | Compression | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | — |
| Intel QSV | Perceptuel | VBR 64,72 Mbps | 26,06 % | 7,07 | 9,69 | Objectif atteint |
| AMD VAAPI | Qualité | VBR 83,96 Mbps | 6,96 % | 7,35 | 8,24 | — |
| AMD VAAPI | Norme | VBR 76,96 Mbps | 12,04 % | 7,46 | 8,21 | — |
| AMD VAAPI | Compression | VBR 64,72 Mbps | 24,41 % | 8,60 | 9,44 | — |
| AMD VAAPI | Perceptuel | VBR 79,22 Mbps | 10,04 % | 7,40 | 7,95 | Objectif atteint |

### Interprétation de l'étalonnage

- Le Vidéo de test 1 présente une marge d'épargne substantielle. Les trois modes suivent l'ordre prévu d'économies et de pertes. Pour NVENC et QSV, les économies vidéo standard sont proches des résultats du clip. Les trois encodeurs ont atteint la cible perceptuelle de l'échantillon avec des économies supérieures à 93%. Les économies d'échantillons peuvent différer des résultats complets.
- Pour Vidéo de test 2, les trois profils Standard répondent à la cible perceptuelle du clip. La scène la plus exigeante de l'analyse complète change le résultat sur NVIDIA. Les 36 essais supportent des profils séparés par le GPU et le signal pour le DTS et le HDR.
- Dans Vidéo de test 3, NVENC CQ 18 n'a enregistré que 1,75% de la vidéo dans l'échantillon. CQ 20 a économisé 29,19% avec une perte plus élevée. Le QSV avec ICQ 3 a produit un fichier de 90,28% plus grand lors du premier test, tandis que le ICQ 6 l'a augmenté de 25,27%. Mode perceptuel QSV plus tôt sélectionné ICQ 8 avec des économies de 0,21% et une perte maximale de 7,18. La révision de la recherche 24 VBR a atteint 26,06% avec 7,07 points et P95 de 9,69. Cela prend en charge la synchronisation rapide adaptative VBR pour UHD haute densité.
- Sur Radeon, QP a mieux fonctionné que l'utilisation de bits Intel pour SDR et HDR10. Dans Dolby Vision, QP 14 a augmenté la taille de 17,75%. Le VBR calibré a évité cette augmentation de l'échantillon. Le mode perceptuel a économisé 10,04% avec une perte maximale de 7,40. Les nouveaux paramètres AMD conservent QP pour SDR et HDR10 et utilisent VBR pour Dolby Vision dense lorsque disponible.

### Paramètres des sources à haut débit testées

| GPU / signal | Qualité | Norme | Compression |
| --- | ---: | ---: | ---: |
| NVIDIA SDR | CQ 20 | CQ 23 | CQ 26 |
| NVIDIA HDR10 | CQ 18 | CQ 22 | CQ 24 |
| NVIDIA Dolby Vision | CQ 18 | CQ 20 | CQ 22 |
| Intel SDR | VBR 33 % | VBR 22 % | VBR 18 % |
| Intel HDR10 | VBR 68 % | VBR 51 % | VBR 40 % |
| Intel Dolby Vision | VBR 91 % | VBR 80 % | VBR 74 % |
| AMD SDR | QP 15 | QP 18 | QP 22 |
| AMD HDR10 | QP 14 | QP 16 | QP 18 |
| AMD Dolby Vision | VBR 96 % | VBR 88 % | VBR 74 % |

Les pourcentages VBR expriment le débit vidéo cible en fraction du débit source. Le code applique les paramètres aux sources haute densité et les ajuste en fonction des bits par pixel par image.

## 5. Conversion HD AVC vers HEVC

| GPU | Mode | Valeur | Économies vidéo | Perte moyenne maximale | P95 | Cible perceptible |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| NVIDIA P1000 | Qualité | CQ 25 | 12,42 % | 7,81 | 8,04 | — |
| NVIDIA P1000 | Norme | CQ 26 | 23,29 % | 8,27 | 8,91 | — |
| NVIDIA P1000 | Compression | CQ 29 | 54,91 % | 10,40 | 10,71 | — |
| NVIDIA P1000 | Perceptuel | CQ 25 | 12,42 % | 7,81 | 8,04 | Manque |
| Intel QSV | Qualité | ICQ 13 | 36,95 % | 8,68 | 10,12 | — |
| Intel QSV | Norme | ICQ 14 | 48,76 % | 9,27 | 10,43 | — |
| Intel QSV | Compression | ICQ 16 | 63,95 % | 10,76 | 12,13 | — |
| Intel QSV | Perceptuel | ICQ 11 | 8,55 % | 7,53 | 9,52 | Manque |
| AMD 680M | Qualité | QP 17 | 4,64 % | 7,22 | 7,82 | — |
| AMD 680M | Norme | QP 18 | 51,72 % | 8,97 | 9,41 | — |
| AMD 680M | Compression | QP 20 | 61,01 % | 9,84 | 10,34 | — |
| AMD 680M | Perceptuel | QP 17 | 4,64 % | 7,22 | 7,82 | Manque |

La référence est Vidéo de test 4, avec un clip de 15 secondes demandé à 00:22:31. Le bloc réel a 432 images, dure 18.018 secondes et contient 12 133 049 octets vidéo. Le débit vidéo plein source est de 7,82 Mbps. Cette source HD précédemment compressée offre différentes économies de la recompression UHD.

La dernière vérification isolée des trois préréglages et du mode perceptuel sur P1000 et Intel a utilisé la révision 24 et la même référence que AMD. La norme CQ 26, ICQ 14 et QP 18 ont permis d'économiser 23,29%, 48,76% et 51,72%, avec des pertes maximales de 8,27, 9,27 et 8,97. Dans ce clip difficile, aucun n'a atteint à la fois la cible perceptuelle HD (3.5/7) et l'objectif d'économies. Les lignes perceptuelles indiquent le candidat à l'essai disponible et la cible manquée. Dans Vidéo de test 5, ICQ 14 a économisé 30,69% avec une perte de 3,21 et de 95,4 P30, atteignant l'objectif. Gardez des paramètres séparés pour la conversion AVC et la recompression UHD.

Les tests de qualité de Prioritize initiaux avec CQ 19 et ICQ 7 ont augmenté la taille de 94,52% et 54,39%. Les valeurs par défaut révisées évitent ces paramètres pour cette classe. Sur Radeon, Prioritize compression passe de QP 22 (68,14% d'économies, 11,00 pertes) à QP 20 (61,01% d'économies, 9,84 pertes) après avoir testé des valeurs intermédiaires.

## 6. Correction de vérification audio HDR

Au cours de la vérification de Vidéo de test 2 et Vidéo de test 3, la soustraction de points flottants a provoqué l'échec de certaines recompressions. MKVToolNix peut déplacer certains horodatages de paquets DTS de 3 ms. Sur un long film, une différence de 3 ms exacte peut être représentée par 3.000000000156 ms, déclenchant incorrectement l'état `> 0.003`.

La vérification NVIDIA complète pour Vidéo de test 2 a couvert cinq pistes audio et sept pistes sous-titrées. Elle a identifié 486 faux rejets dans des paquets DTS, avec des différences maximales de exactement 3 000 μs, des nombres identiques et des hachages correspondants sur chaque piste. Vidéo de test 3 sur AMD a montré huit faux refus DTS avec la même différence exacte. Les résultats d'Intel pour Vidéo de test 2 et Vidéo de test 3 ont été récupérés en répétant une vérification complète.

La nouvelle fonction `hdr.timeline_matches` compare les timestamps microseconde entiers à la précision ffprobe. Elle conserve la tolérance de 3 ms pour la restauration du HDR et de 2 ms, le cas échéant. Copier la vérification, la recompression HDR et les échantillons l'utilisent. Un essai de régression couvre la limite exacte et les valeurs au-delà. La vérification des métadonnées Hash, du nombre de paquets et HDR reste active. Les fichiers récupérés n'ont été publiés qu'après vérification de toutes les pistes, métadonnées et calendrier.

La première exécution complète d'AMD a été répétée parce que la sortie temporaire avait été nettoyée après la panne. Les tests ultérieurs ont maintenu les fichiers temporaires isolés pour une vérification explicite, permettant la récupération des encodes finis. La deuxième exécution d'AMD et les récupérations d'Intel/NVIDIA ont validé la correction sur des fichiers complets.

## 7. Conclusions d ' étalonnage et révision proposée

### Paramètres à conserver

- Conserver les valeurs actuelles de NVENC et de QSV pour la recompression UHD SDR HEVC à haut débit. Les films complets montrent des pertes maximales de 2,81 et 2,85 points, avec des économies vidéo de 73,21% et 78,02%. Les deux ont été examinés visuellement.
- Conserver les paramètres séparés par encodeur et plage dynamique, préserver la géométrie, la profondeur des bits et les pistes, et conserver les commandes Quick Sync et Radeon Dolby Vision VBR spécifiques. Gardez AMD QP pour SDR/HDR10 sur les systèmes Rembrandt testés.
- Inclure le correctif de précision de l'horodatage dans la révision 26 après examen.

### Paramètres pour les essais ultérieurs

| Source / GPU | Observation complète | Essai proposé |
| --- | --- | --- |
| Vidéo de test 2 · NVENC | 47,17% d'économies, la pire moyenne 7,76 / P95 9,00. La moyenne dépasse la référence HDR standard du 6/9. | Comparez les CQ 21 et 20 à CQ 22 à 7424.876 s (70%) et une autre scène difficile. Gardez le réglage qui réduit les pertes tout en maintenant des économies adéquates. |
| Vidéo de test 2 · QSV | 41.69 h., 6.11/8.53 est très proche du DH de référence standard. | Commencez par VBR 51% et testez 53-55% pour récupérer la marge de 0,11 point sur la scène à 70%. |
| Vidéo de test 3 · NVENC | 30,29% d'économies, 8,49 / 8,76. La plus grande réduction Dolby Vision et la perte moyenne la plus élevée des trois encodeurs. | Test CQ 19 contre 20 à 540.165 s (10%). L'essai perceptuel précédent a sélectionné CQ 19 et a rencontré 7.5/11 avec des économies plus faibles. |
| Vidéo de test 3 · QSV | 20.01, 7.39 / 9.28. Il répond à l'objectif spécifique 4K utilisé, avec une marge réduite. | Comparer le VBR 88% à 80% et, si nécessaire, 91%. Conserver le réglage en respectant l'objectif de fidélité choisi. |
| Vidéo de test 3 · Radeon | 12,86% d'économies, 7,42 / 7,73. Les métadonnées et les pistes sont conservées. L'augmentation du débit de 88% à 96% améliore à peine l'échantillon. | Mantener 88 % como referencia de equilibrio y revisar el perceptual por escena. Probar la zona intermedia y verificar si el aumento de bitrate mejora realmente el detalle. |

Ces paramètres sont des candidats pour la prochaine révision. Testez-les sur des scènes exigeantes pour équilibrer la compression et la qualité.

### Limites de l'étude

- Trois GPU spécifiques ont été mesurés. Le nouveau matériel et les révisions du pilote nécessitent leurs propres tests.
- Les trois modes automatiques et le mode perceptuel ont été comparés dans 36 essais de clips HEVC UHD et 12 essais AVC HD. Les tests complets couvrent le mode Standard.
- Radeon a complété la source Dolby Vision. Les résultats du DTS et du HDR10 sont pour les clips. Les temps de traitement reflètent les différences dans les E/S et la restauration des métadonnées.
- Les mesures de la couche de base du HDR et les vérifications des métadonnées de Dolby Vision fournissent des preuves objectives. L'évaluation subjective dépend du mode de télévision et d'affichage. Vidéo de test 1 a été revu visuellement.
- Les économies dépendent du débit de source, du contenu, du grain, du mouvement, de la plage dynamique et des pistes retenues.

## 8. Vérification des résultats

Les sept sorties ont passé le nombre de paquets, conservé le hash de piste et les vérifications de chronométrage. La copie AMD a également passé la taille et la vérification SHA-256. Les sections 3 à 5 donnent des mesures pour les films et les clips.

Les vidéos et les journaux bruts appartiennent à l'environnement de test. Ce rapport publie les mesures et les paramètres.

## 9. Deuxième étalonnage HDR10 et Dolby Vision · révision 27

82 essais de recompression HEVC UHD valides ont utilisé deux clips supplémentaires de Vidéo de test 2 (HDR10, 64,20 Mbps) et deux de Vidéo de test 3 (Dolby Vision 8.1, 87,46 Mbps). Les scènes étaient à 10% et 70% de Vidéo de test 2 et 10% et 85% d'Vidéo de test 3, correspondant aux tests de longueur complète. Chaque clip contient 377 à 387 images, environ 16 secondes. Nous avons comparé deux fenêtres de 24 images par clip, à l'instant vérifié et cinq secondes plus tard. Toutes les 82 sorties ont passé le cadre, la résolution, la profondeur et la vérification des métadonnées HDR. Nous avons utilisé la méthode VMAF et le modèle 4K de la section 2. Les économies combinées utilisent le total des octets vidéo sur les deux clips. La perte moyenne et la P95 montrent la pire des quatre fenêtres pour chaque réglage.

Les cadres finals de certains clips avaient une cadence irrégulière à la frontière du GOP. Quatre essais QSV initiaux avec réorganisation du cadre ont échoué parce que les valeurs de DTS étaient non-monotoniques. Ils ont été répétés avec `qsv_no_b_frames`. Les résultats de QSV ici utilisent ce chemin d'échantillonnage. Les premiers essais de longueur totale ont fait appel à la réorganisation du cadre adaptatif. Les quatre échantillons utilisaient la même méthode QSV. De nouveaux tests complets sont nécessaires avant de comparer ces économies avec la section 3.

### Paramètres sélectionnés et comparaison avec le profil précédent

| Signal | GPU | Mode | Précédent → nouveau réglage | Économies vidéo | Perte moyenne maximale | Maximum P95 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | Qualité | CQ 18 → CQ 18 | 20,73 → 20,73 % | 5,18 → 5,18 | 5,96 → 5,96 |
| HDR10 | NVIDIA P1000 | Norme | CQ 22 → CQ 19 | 54,44 → 30,80 % | 7,79 → 5,79 | 9,07 → 6,68 |
| HDR10 | NVIDIA P1000 | Compression | CQ 24 → CQ 21 | 66,93 → 47,51 % | 8,74 → 7,13 | 10,64 → 8,08 |
| HDR10 | Intel QSV | Qualité | VBR 68 % → VBR 68 % | 35,75 → 35,75 % | 5,51 → 5,51 | 5,84 → 5,84 |
| HDR10 | Intel QSV | Norme | VBR 51 % → VBR 60 % | 51,67 → 43,18 % | 6,11 → 5,81 | 6,40 → 6,39 |
| HDR10 | Intel QSV | Compression | VBR 40 % → VBR 40 % | 62,12 → 62,12 % | 6,86 → 6,86 | 7,36 → 7,36 |
| HDR10 | AMD 680M | Qualité | QP 14 → QP 8 | 67,31 → 17,63 % | 9,03 → 4,84 | 10,07 → 5,72 |
| HDR10 | AMD 680M | Norme | QP 16 → QP 10 | 75,69 → 37,65 % | 10,70 → 5,98 | 11,91 → 7,08 |
| HDR10 | AMD 680M | Compression | QP 18 → QP 11 | 86,36 → 47,71 % | 12,73 → 6,96 | 13,44 → 8,30 |
| Dolby Vision | NVIDIA P1000 | Qualité | CQ 18 → CQ 18 | 8,54 → 8,54 % | 9,92 → 9,92 | 12,17 → 12,17 |
| Dolby Vision | NVIDIA P1000 | Norme | CQ 20 → CQ 19 | 29,97 → 21,39 % | 11,36 → 10,34 | 13,86 → 12,37 |
| Dolby Vision | NVIDIA P1000 | Compression | CQ 22 → CQ 20 | 48,61 → 29,97 % | 13,52 → 11,36 | 16,20 → 13,86 |
| Dolby Vision | Intel QSV | Qualité | VBR 91 % → VBR 91 % | 9,60 → 9,60 % | 8,89 → 8,89 | 10,64 → 10,64 |
| Dolby Vision | Intel QSV | Norme | VBR 80 % → VBR 85 % | 20,07 → 15,23 % | 9,63 → 9,00 | 11,93 → 10,54 |
| Dolby Vision | Intel QSV | Compression | VBR 74 % → VBR 80 % | 25,90 → 20,07 % | 10,15 → 9,63 | 13,89 → 11,93 |
| Dolby Vision | AMD 680M | Qualité | VBR 96 % → VBR 96 % | 6,17 → 6,17 % | 9,33 → 9,33 | 11,06 → 11,06 |
| Dolby Vision | AMD 680M | Norme | VBR 88 % → VBR 90 % | 13,86 → 11,90 % | 10,06 → 9,85 | 12,18 → 11,78 |
| Dolby Vision | AMD 680M | Compression | VBR 74 % → VBR 80 % | 27,72 → 21,46 % | 11,30 → 10,78 | 13,27 → 13,34 |

- HDR10 Standard. NVIDIA CQ 19, Intel VBR 60% et AMD QP 10 répondent à la référence 6/9 sur les quatre fenêtres, avec des économies d'environ 31%, 43% et 38%. Intel à 58% a également atteint 5.98 points. Le réglage de 60% donne une petite marge de fidélité. La DMLA a besoin d'une réduction plus importante de la QP que ce qui avait été initialement proposé. La compression utilise le QP 11 parce que le QP 12 dépasse légèrement la valeur de référence moyenne de la perte de 7,5.
- Dolby Vision. Les nouvelles valeurs réduisent la perte mesurée tout en conservant des économies positives sur les deux clips. Dans la deuxième fenêtre à 85% de l'Vidéo de test 3, même les modes de fidélité les plus élevés dépassent la référence de perte moyenne standard de 6 points. Les extraits proches de l'original donnent des rendements décroissants. L'analyse perceptuelle par fichier conserve ses cibles et ses points de départ originaux. NVIDIA CQ 20 est préféré à CQ 21 pour la compression dans cette fenêtre. Intel VBR 80% améliore P95 sur 78%. AMD VBR 90% équilibre la qualité et les économies mieux que 92%.
- Les changements s'appliquent à la recompression automatique des sources de haute densité et de leurs points d'interpolation. La conversion SDR, AVC et les paramètres perceptuels conservent des profils séparés.
- La révision 27 est prête à être revue. Ces mesures couvrent les clips. Les résultats complets ci-dessus utilisent des profils antérieurs.

### Deuxième étalonnage

| Signal | GPU | Réglage | Économies combinées | Perte moyenne maximale | Maximum P95 |
| --- | --- | --- | ---: | ---: | ---: |
| HDR10 | NVIDIA P1000 | CQ 18 | 20,73 % | 5,18 | 5,96 |
| HDR10 | NVIDIA P1000 | CQ 19 | 30,80 % | 5,79 | 6,68 |
| HDR10 | NVIDIA P1000 | CQ 20 | 41,65 % | 6,34 | 7,28 |
| HDR10 | NVIDIA P1000 | CQ 21 | 47,51 % | 7,13 | 8,08 |
| HDR10 | NVIDIA P1000 | CQ 22 | 54,44 % | 7,79 | 9,07 |
| HDR10 | NVIDIA P1000 | CQ 23 | 60,70 % | 8,01 | 9,54 |
| HDR10 | NVIDIA P1000 | CQ 24 | 66,93 % | 8,74 | 10,64 |
| HDR10 | Intel QSV | VBR 40 % | 62,12 % | 6,86 | 7,36 |
| HDR10 | Intel QSV | VBR 51 % | 51,67 % | 6,11 | 6,40 |
| HDR10 | Intel QSV | VBR 54 % | 48,80 % | 6,11 | 6,50 |
| HDR10 | Intel QSV | VBR 58 % | 45,07 % | 5,98 | 6,40 |
| HDR10 | Intel QSV | VBR 60 % | 43,18 % | 5,81 | 6,39 |
| HDR10 | Intel QSV | VBR 68 % | 35,75 % | 5,51 | 5,84 |
| HDR10 | AMD 680M | QP 8 | 17,63 % | 4,84 | 5,72 |
| HDR10 | AMD 680M | QP 9 | 26,16 % | 5,31 | 6,20 |
| HDR10 | AMD 680M | QP 10 | 37,65 % | 5,98 | 7,08 |
| HDR10 | AMD 680M | QP 11 | 47,71 % | 6,96 | 8,30 |
| HDR10 | AMD 680M | QP 12 | 53,46 % | 7,55 | 8,61 |
| HDR10 | AMD 680M | QP 13 | 60,31 % | 8,28 | 9,39 |
| HDR10 | AMD 680M | QP 14 | 67,31 % | 9,03 | 10,07 |
| HDR10 | AMD 680M | QP 15 | 71,40 % | 9,71 | 10,91 |
| HDR10 | AMD 680M | QP 16 | 75,69 % | 10,70 | 11,91 |
| HDR10 | AMD 680M | QP 17 | 78,58 % | 11,74 | 12,28 |
| HDR10 | AMD 680M | QP 18 | 86,36 % | 12,73 | 13,44 |
| Dolby Vision | NVIDIA P1000 | CQ 18 | 8,54 % | 9,92 | 12,17 |
| Dolby Vision | NVIDIA P1000 | CQ 19 | 21,39 % | 10,34 | 12,37 |
| Dolby Vision | NVIDIA P1000 | CQ 20 | 29,97 % | 11,36 | 13,86 |
| Dolby Vision | NVIDIA P1000 | CQ 21 | 39,34 % | 12,62 | 15,18 |
| Dolby Vision | NVIDIA P1000 | CQ 22 | 48,61 % | 13,52 | 16,20 |
| Dolby Vision | Intel QSV | VBR 74 % | 25,90 % | 10,15 | 13,89 |
| Dolby Vision | Intel QSV | VBR 78 % | 21,90 % | 9,68 | 12,00 |
| Dolby Vision | Intel QSV | VBR 80 % | 20,07 % | 9,63 | 11,93 |
| Dolby Vision | Intel QSV | VBR 85 % | 15,23 % | 9,00 | 10,54 |
| Dolby Vision | Intel QSV | VBR 88 % | 12,36 % | 9,26 | 11,38 |
| Dolby Vision | Intel QSV | VBR 91 % | 9,60 % | 8,89 | 10,64 |
| Dolby Vision | AMD 680M | VBR 74 % | 27,72 % | 11,30 | 13,27 |
| Dolby Vision | AMD 680M | VBR 80 % | 21,46 % | 10,78 | 13,34 |
| Dolby Vision | AMD 680M | VBR 88 % | 13,86 % | 10,06 | 12,18 |
| Dolby Vision | AMD 680M | VBR 90 % | 11,90 % | 9,85 | 11,78 |
| Dolby Vision | AMD 680M | VBR 92 % | 9,82 % | 9,82 | 11,98 |
| Dolby Vision | AMD 680M | VBR 96 % | 6,17 % | 9,33 | 11,06 |

## Évaluation perceptuelle du contenu HD sur les écrans 4K

L'analyse perceptive indépendante utilise une toile de lecture 3840 × 2160 et le modèle VMAF pour la distance de visionnement sélectionnée lorsque la cible est 4K. Les deux signaux sont montés sur la même toile en utilisant Lanczos, avec des barres où le rapport d'aspect les nécessite. La résolution originale préserve les dimensions codées. Les mesures du profilage complet HD et automatique gardent leur calibrage précédent.

Les essais ont porté sur les vidéos de test 4 et 5 en AVC SDR. Nous avons comparé 18 encodes GPU HEVC avec deux fenêtres alignées de 24 images par fichier, chacune dans trois conditions d'affichage. Les critères de perte moyenne/P95 sont 3.5/7 pour Full HD, 6/9 pour 4K à distance normale et 3/6 pour fermer 4K.

| Vidéo | GPU | Réglage fixe | Échantillon d'économies | Moyenne HD complète/P95 | 4K distance normale moyenne/P95 | Moyenne de 4K proche/P95 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Vidéo de test 4 | NVIDIA P1000 | 24 | -1,61 % | 7,26/7,73 | 9,43/9,76 | 12,49/12,77 |
| Vidéo de test 4 | NVIDIA P1000 | 25 | 12,42 % | 7,81/8,04 | 10,19/10,37 | 13,74/14,19 |
| Vidéo de test 4 | NVIDIA P1000 | 26 | 23,29 % | 8,27/8,91 | 10,80/11,50 | 14,43/15,20 |
| Vidéo de test 4 | Intel QSV | 11 | 8,55 % | 7,53/9,52 | 9,64/12,49 | 12,22/14,89 |
| Vidéo de test 4 | Intel QSV | 13 | 36,95 % | 8,68/10,12 | 11,16/13,60 | 14,33/16,63 |
| Vidéo de test 4 | Intel QSV | 14 | 48,76 % | 9,27/10,43 | 12,07/14,13 | 15,58/17,72 |
| Vidéo de test 4 | AMD 680M | 16 | -7,55 % | 6,26/6,58 | 7,76/7,98 | 10,36/10,92 |
| Vidéo de test 4 | AMD 680M | 17 | 4,64 % | 7,22/7,82 | 8,83/9,20 | 11,64/11,84 |
| Vidéo de test 4 | AMD 680M | 18 | 51,72 % | 8,97/9,41 | 11,53/12,35 | 14,98/15,26 |
| Vidéo de test 5 | NVIDIA P1000 | 23 | 7,83 % | 3,84/4,31 | 7,28/7,57 | 7,16/7,56 |
| Vidéo de test 5 | NVIDIA P1000 | 24 | 21,74 % | 4,22/4,48 | 7,81/8,54 | 7,85/8,14 |
| Vidéo de test 5 | NVIDIA P1000 | 26 | 44,82 % | 5,00/5,23 | 8,84/9,44 | 9,33/9,98 |
| Vidéo de test 5 | Intel QSV | 12 | -5,52 % | 2,72/3,57 | 5,61/7,03 | 4,58/6,04 |
| Vidéo de test 5 | Intel QSV | 14 | 30,69 % | 3,40/4,30 | 6,52/7,63 | 5,89/7,16 |
| Vidéo de test 5 | Intel QSV | 16 | 56,56 % | 4,24/5,15 | 7,53/8,78 | 7,26/8,46 |
| Vidéo de test 5 | AMD 680M | 16 | -25,06 % | 2,77/3,07 | 5,70/6,21 | 4,79/5,08 |
| Vidéo de test 5 | AMD 680M | 17 | -6,59 % | 3,21/3,51 | 6,26/6,73 | 5,67/5,99 |
| Vidéo de test 5 | AMD 680M | 18 | 46,18 % | 4,02/4,42 | 7,32/7,54 | 7,06/7,38 |

Dans la vidéo de test 5, Intel ICQ 14 a réduit la taille de 30,69%. La perte moyenne Full HD de 3,40 atteint la cible 3.5. La simulation d'un affichage 4K à distance normale augmente la perte moyenne à 6,52 points, au-dessus de la cible de 6. Cela montre pourquoi la toile d'affichage est importante pour les sources HD.

### Validation de la recherche perceptive

L'optimiseur a fonctionné sur les deux clips avec trois GPU et trois conditions d'affichage. Les résultats décrivent les économies d'échantillon réelles et la cible mesurée.

| Vidéo | GPU | Affichage | Résultat | Temps d'analyse |
| --- | --- | --- | --- | ---: |
| Vidéo de test 5 | NVIDIA P1000 | Full HD | Conserver l'original | 18,5 s |
| Vidéo de test 5 | NVIDIA P1000 | 4K à distance normale | Conserver l'original | 26,9 s |
| Vidéo de test 5 | NVIDIA P1000 | 4K vers le haut | Conserver l'original | 31,1 s |
| Vidéo de test 5 | Intel QSV | Full HD |  30,69 % | 12,5 s |
| Vidéo de test 5 | Intel QSV | 4K à distance normale | Conserver l'original | 24,3 s |
| Vidéo de test 5 | Intel QSV | 4K vers le haut | Conserver l'original | 32,5 s |
| Vidéo de test 4 | NVIDIA P1000 | Full HD | Conserver l'original | 18,7 s |
| Vidéo de test 4 | NVIDIA P1000 | 4K à distance normale | Conserver l'original | 29,0 s |
| Vidéo de test 4 | NVIDIA P1000 | 4K vers le haut | Conserver l'original | 34,7 s |
| Vidéo de test 4 | Intel QSV | Full HD | Conserver l'original | 30,9 s |
| Vidéo de test 4 | Intel QSV | 4K à distance normale | Conserver l'original | 40,1 s |
| Vidéo de test 4 | Intel QSV | 4K vers le haut | Conserver l'original | 48,9 s |
| Vidéo de test 5 | AMD 680M | Full HD | Conserver l'original | 11,4 s |
| Vidéo de test 5 | AMD 680M | 4K à distance normale | Conserver l'original | 23,3 s |
| Vidéo de test 5 | AMD 680M | 4K vers le haut | Conserver l'original | 35,7 s |
| Vidéo de test 4 | AMD 680M | Full HD | Conserver l'original | 15,5 s |
| Vidéo de test 4 | AMD 680M | 4K à distance normale | Conserver l'original | 28,6 s |
| Vidéo de test 4 | AMD 680M | 4K vers le haut | Conserver l'original | 35,4 s |

Dans la vidéo de test 5, Intel ICQ 14 a atteint l'objectif Full HD avec 30,69% d'économies. À la distance normale de 4K, ICQ 13 a économisé 13,67% mais a perdu 6,21 points dans la fenêtre la plus exigeante (objectif 6). ICQ 12 a perdu 5,72 points mais le clip a augmenté de 5,52%.

Nous avons également testé le chemin de l'épisode complet sur Intel QSV, en utilisant cinq fenêtres sur le parcours 47:50 de la vidéo de test 5. L'analyse s'est terminée en 17,3 secondes dans le budget de 90 secondes. Aucun réglage n'a atteint à la fois des objectifs de qualité et d'économie. ICQ 3 a atteint une perte de 3,97/6,55 avec une croissance estimée de 262,2% dans les fenêtres. L'original a été conservé et l'épisode complet a été laissé non encodé.

La nouvelle toile perceptuelle a passé 223 tests Python et la suite UI. NVIDIA et les routes Intel ont été vérifiées avec la révision 24 profils.

## Comparaison des cibles perceptuelles pour 4K à la distance normale de visionnement

Neuf paires de films et de GPU ont été comparées dans des environnements isolés. Le test comprenait 30 essais d'optimisation sur cinq clips, trois GPU et deux cibles, avec deux relevés pour une cadence irrégulière. Chaque recherche avait une limite de 90 secondes. Le DTS a comparé l'objectif 6/9 actuel à 4,5/7. HDR10 et Dolby Vision ont comparé 7.5/11 à 6/9. Les valeurs sont la perte moyenne maximale et la P95 en points VMAF.

Nous avons utilisé le clip Vidéo de test 1 original et le second clip de calibrage de Vidéo de test 2 à 10% et 70% et Vidéo de test 3 à 10% et 85%. SHA-256 a vérifié les cinq fichiers dans tous les systèmes. Chaque clip a été optimisé indépendamment. L'évaluation subséquente a utilisé deux fenêtres alignées de 24 images par clip. Les tests HDR ont mesuré la scène sélectionnée et une autre fenêtre cinq secondes plus tard. La résolution, la profondeur, la portée, le calendrier et les métadonnées ont été vérifiés.

| Vidéo | GPU | Économies courantes et perte moyenne/P95 | Réductions et pertes moyennes proposées/P95 |
| --- | --- | --- | --- |
| Vidéo de test 1 | NVIDIA P1000 | 94,67 % · 5,95/6,33 | 91,04 % · 4,34/4,41 |
| Vidéo de test 1 | Intel QSV | 93,30 % · 5,47/6,69 | 88,69 % · 4,22/5,27 |
| Vidéo de test 1 | AMD 680M | 94,01 % · 5,67/6,01 | 90,57 % · 4,39/4,64 |
| Vidéo de test 2 | NVIDIA P1000 | 59,61 % · 7,20/9,77 | 37,16 % · 5,34/7,54 |
| Vidéo de test 2 | Intel QSV | 61,33 % · 7,96/11,90 (rejeté) | Conserver l'original |
| Vidéo de test 2 | AMD 680M | 64,03 % · 8,83/11,91 (rejeté) | 48,37 % · 6,64/9,39 (rejeté) |
| Vidéo de test 3 | NVIDIA P1000 | Conserver l'original | Conserver l'original |
| Vidéo de test 3 | Intel QSV | Conserver l'original | Conserver l'original |
| Vidéo de test 3 | AMD 680M | Conserver l'original | Conserver l'original |

Les trois GPU ont atteint les deux objectifs du Vidéo de test 1. La proposition a permis de réaliser des économies de 91,04% sur NVIDIA, de 90,57% sur AMD et de 88,69% sur Intel. Pour Vidéo de test 2, seule la NVIDIA répondait aux critères dans les deux scènes. Maximum mean loss fell from 7.20 to 5.34 and P95 from 9.77 to 7.54, with savings down 22.45 percentage points. Les scènes utilisaient différents paramètres. L'essai complet a utilisé un réglage tout au long de l'essai.

Des vérifications indépendantes ont révélé des cibles manquées que la recherche automatique avait négligées. Le clip HDR10 à 10% sur AMD a atteint 6.64/9.39 contre une cible de 6/9. Intel a répété la scène de 70% avec la réorganisation de l'image B désactivée en ICQ parce que les valeurs DTS étaient non-monotoniques à la fin du clip. Le réservoir d'essai a appliqué cette protection. Certaines recherches d'Intel et de NVIDIA ont atteint la limite de 90 secondes. Les cas omis indiquent qu'aucun produit valide n'a été trouvé dans ce budget.

### Résultats complets avec l'objectif proposé

**Vidéo de test 1 · NVIDIA P1000**. Encodé et vérifié. Économies totales 68,81%, CQ 24, perte moyenne maximale 3,11 et maximum P95 3,37 sur 6 scènes. Les deux limites ont été respectées.

**Vidéo de test 2 · NVIDIA P1000**. Encodé et vérifié. Économies totales 35,93%, 20, perte moyenne maximale 6,36 et maximum P95 7,31 sur 6 scènes. La scène à 70% a dépassé la limite moyenne de perte de 6 points. L'optimiseur mesurait six positions différentes et choisissait CQ 20 avec une perte maximale de 5,52 points. Une évaluation indépendante de 70% a permis de constater 6,36 points. L'étalonnage antérieur avec le CQ 19 a atteint 5,79/6,68 sur les deux scènes exigeantes. C'est un candidat pour un autre procès complet.

Pour Vidéo de test 3, la réserve d'espace de la file d'attente AMD dépassait la capacité disponible. L'optimiseur fonctionnait directement sur l'original en lecture seule à six positions. Les trois candidats ont échoué aux deux limites au troisième poste, que l'optimiseur a d'abord testé. La perte moyenne la plus faible était de 7,05 et la P95 de 11,83. L'analyse a duré 27,6 secondes et l'original a été conservé.

### Vérification audio et sous-titres

Pour Vidéo de test 1, les vérifications ont couvert huit pistes audio et trois pistes sous-titrées à l'aide de hachages, de comptages de paquets et de comparaisons de temps. La différence maximale était de 0 μs. Un diagnostic indépendant a répété le contrôle en utilisant des microsecondes entières.

La sortie HDR10 de Vidéo de test 2 n'a pas permis de vérifier le chronométrage des points flottants. Une vérification indépendante a permis de constater 546 faux rejets sur trois pistes DTS. Les hachages et les comptages des paquets ont été vérifiés sur cinq pistes audio et sept pistes sous-titrées. La différence maximale par rapport à la vidéo était exactement de 3 000 μs, dans la limite de 3 ms. Le résultat a été récupéré dans une file d'attente isolée et les métadonnées HDR10 ont été validées. La section 6 décrit la valeur de la microseconde entière.

Par rapport aux tests NVIDIA Standard précédents, Vidéo de test 1 a économisé 3,62 points de pourcentage de plus avec une augmentation de 0,30 en perte moyenne maximale. Vidéo de test 2 a économisé 11,24 points de pourcentage de moins et réduit la perte moyenne maximale de 1,40. Ces tests excluaient les encodes de pleine longueur avec la cible perceptive précédente.

Les cibles 4K de distance normale demeurent 6/9 pour le DTS et 7.5/11 pour le DH.
