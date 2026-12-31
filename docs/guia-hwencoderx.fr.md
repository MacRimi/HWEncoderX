# HWEncoderX · Guide utilisateur et administrateur

HWEncoderX traite les vidéos et les images Blu-ray ou UHD ISO dans le dossier d'entrée. Il conserve l'original, vérifie le résultat et le stocke dans le dossier de sortie. Utilisez le navigateur pour gérer la file d'attente et examiner les vidéos traitées.

[Préparer le serveur](#préparer-le-serveur) · [Mettre à jour HWEncoderX](#mettre-à-jour-hwencoderx) · [Langues](#langues) · [Règles de conversion](#règles-de-conversion) · [Qualité et taille](#qualité-et-taille) · [Images ISO](#images-iso) · [Catalogue et métadonnées](#catalogue-et-métadonnées) · [Dépannage](#dépannage)

## Préparer le serveur

HWEncoderX est disponible pour Linux amd64 sur [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) et [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx). Utilisez Docker Compose ou installez un LXC natif avec **OCI manager Apps de ProxMenux** sur Proxmox VE 9.1 ou ultérieur.

Les deux registres publient la même image. Les exemples utilisent `macrimi/hwencoderx:latest`. Pour GitHub, utilisez `ghcr.io/macrimi/hwencoderx:latest`. L’interface web démarre sans GPU et permet de consulter les fichiers et de modifier les paramètres. Le traitement vidéo nécessite un GPU compatible. Si vous utilisez un NAS, vérifiez le montage avant le démarrage.

Au premier démarrage, HWEncoderX crée le compte `admin` avec le mot de passe défini dans `HWENCODERX_ADMIN_PASSWORD`. Utilisez 8 à 256 caractères. Vous pouvez générer un mot de passe avec `openssl rand -hex 32`.

| Fonction | Chemin dans le conteneur | Exemple sur l’hôte |
| --- | --- | --- |
| Originaux | `/input`, en lecture seule | `./data/input` |
| Résultats | `/output`, lecture et écriture | `./data/output` |
| Configuration, file d'attente et cache | `/config`, lecture et écriture | `./data/config` |

Le compte de l’application (UID 10001) doit avoir accès au GPU et disposer des droits indiqués dans le tableau. Conservez `/config` lors des mises à jour. Il contient la file d’attente dans `/config/queue.sqlite3`, les identifiants dans `/config/providers.json` et les images dans `/config/artwork`.

### Docker Compose

Dans le répertoire du projet, copiez [.env.example](https://github.com/MacRimi/HWEncoderX/blob/main/.env.example) vers `.env`. Définissez `HWENCODERX_ADMIN_PASSWORD`, `INPUT_PATH`, `OUTPUT_PATH` et `HWENCODERX_IMAGE=macrimi/hwencoderx:latest`. Pour un accès depuis un autre appareil, attribuez à `BIND_ADDRESS` l’adresse IP locale du serveur.

Pour Intel ou AMD, ajoutez `COMPOSE_FILE=compose.yaml:compose.dri.yaml` dans `.env` et définissez les groupes vidéo et render. Pour lancer uniquement l’interface web, utilisez la configuration de base.

```bash
docker compose pull
docker compose up -d --no-build
```

Pour NVIDIA, configurez NVIDIA Container Toolkit, le moteur d’exécution NVIDIA et la spécification CDI sur l’hôte. Ajoutez [compose.nvidia.yaml](https://github.com/MacRimi/HWEncoderX/blob/main/compose.nvidia.yaml).

```bash
docker compose -f compose.yaml -f compose.nvidia.yaml pull
docker compose -f compose.yaml -f compose.nvidia.yaml up -d --no-build
```

### ProxMenux · OCI manager Apps

Sur le nœud Proxmox, ouvrez [OCI manager Apps](https://proxmenux.com/fr/docs/oci-manager/) et choisissez l’installation d’une image hors catalogue. Sélectionnez l’option permettant de coller un fichier Compose dans le terminal, collez ce bloc et appuyez sur Ctrl+D.

```yaml
services:
  hwencoderx:
    image: macrimi/hwencoderx:latest
    user: "10001:10001"
    ports:
      - "8098:8098"
    environment:
      HWENCODERX_ADMIN_PASSWORD: ${HWENCODERX_ADMIN_PASSWORD}
```

1. Laissez le chemin de `.env` vide et saisissez le mot de passe initial à la demande de `HWENCODERX_ADMIN_PASSWORD`. Choisissez l’**installation avancée**.
2. Dans les **chemins supplémentaires**, montez les dossiers du nœud dans `/input` et `/output`. Activez la lecture seule pour `/input`. Créez un volume persistant pour `/config`.
3. Pour lancer uniquement l’interface web, ignorez l’attribution des périphériques. Dans les [périphériques](https://proxmenux.com/fr/docs/oci-manager/hardware/), ajoutez le nœud de rendu Intel ou AMD (par exemple `/dev/dri/renderD128`) ou sélectionnez le moteur NVIDIA avec les bibliothèques du pilote de l’hôte. Vérifiez les droits avant de créer le LXC.

Dans le navigateur, ouvrez le port `8098` à l’adresse `BIND_ADDRESS` pour Docker ou à l’adresse IP du LXC pour ProxMenux. Connectez-vous et vérifiez le GPU dans la section d’accélération GPU. Pour un accès extérieur au réseau local, utilisez HTTPS via un proxy inverse.

### Administrateurs

Connectez-vous avec `admin` et le mot de passe initial. Dans **Paramètres → Administrateurs**, choisissez **Modifier le mot de passe** à côté de votre nom, saisissez deux fois le nouveau mot de passe et enregistrez. Toutes les sessions du compte sont fermées. Reconnectez-vous avec le nouveau mot de passe.

Vous pouvez ajouter des administrateurs et supprimer d’autres comptes. Utilisez **Se déconnecter** dans la barre latérale. Les empreintes des mots de passe sont stockées dans `/config/admins.json`. Une fois le fichier créé, vous pouvez retirer le mot de passe initial de `.env`.

## Mettre à jour HWEncoderX

<span id="passer-à-hwencoderx-40"></span>

Pour rester en version 3, indiquez `macrimi/hwencoderx:3.0` dans votre ancienne configuration.

### Depuis la version 3

1. Si vous utilisez `latest`, suspendez les mises à jour automatiques. Conservez votre fichier Compose ou votre commande de lancement et notez les chemins de `/input` et `/output`. Attendez la fin de la tâche en cours et arrêtez la v3. `docker compose stop` (Compose) · `docker stop hwencoderx` (Docker).
2. Installez la 4.0 dans un nouveau répertoire en suivant [Préparer le serveur](#préparer-le-serveur). Montez les originaux en lecture seule dans `/input`. Choisissez un dossier de sortie distinct, hors du dossier d’entrée. Si les deux chemins étaient identiques, gardez les copies `_HEVC` hors du dossier d’entrée pour éviter de les traiter à nouveau.
3. Créez un volume persistant pour `/config` et définissez le mot de passe initial dans `HWENCODERX_ADMIN_PASSWORD`. Avec Compose, utilisez les fichiers de la version 4.0 et définissez `HWENCODERX_IMAGE=macrimi/hwencoderx:latest` dans `.env`. Avec [`docker run`](https://github.com/MacRimi/HWEncoderX#docker-run), choisissez un autre nom, par exemple `hwencoderx-v4`, pour conserver l’ancien conteneur.
4. Connectez-vous sur le port `8098` et vérifiez le GPU. Recréez vos règles dans le **profil de conversion** et configurez Telegram dans les **paramètres**. Testez une vidéo avant d’activer le mode automatique.

Pour revenir à la v3, arrêtez la 4.0 et redémarrez l’ancien conteneur avec `docker compose start` dans le projet d’origine ou `docker start hwencoderx` si vous avez utilisé ce nom.

### Depuis une image 4.0 antérieure

Attendez la fin des tâches, arrêtez le service et sauvegardez `/config`. Conservez les montages et les réglages GPU. Si `/config/admins.json` existe déjà, conservez vos comptes. Si vous utilisiez la clé commune, remplacez `HWENCODERX_TOKEN` par `HWENCODERX_ADMIN_PASSWORD` et choisissez un nouveau mot de passe avant le démarrage.

Utilisez les fichiers Compose à jour et reprenez les commandes de téléchargement et de démarrage de [Préparer le serveur](#préparer-le-serveur). Avec `docker run`, recréez le conteneur avec les mêmes montages. Dans ProxMenux, modifiez l’environnement du LXC avant de mettre à jour l’image.

## Langues

Utilisez le sélecteur en haut à droite pour changer le langage de l'interface sans recharger. Le menu met en évidence la langue active. Utilisez les touches fléchées pour naviguer, Entrée pour confirmer et Échapper pour fermer. Les dates, les séparateurs décimaux, les noms de pays et les noms de langues s'adaptent également. Le navigateur se souvient du choix. Lors de votre première visite, HWEncoderX utilise la première langue du navigateur pris en charge et retourne à l'espagnol.

| Langue | Code de l'interface | TMDB locale |
| --- | --- | --- |
| Español | es | es-ES |
| English | en | en-US |
| Deutsch | de | de-DE |
| Français | fr | fr-FR |
| Italiano | it | it-IT |
| Português | pt | pt-PT |
| Slovenčina | sk | sk-SK |
| Svenska | sv | sv-SE |

### Ce qui change lorsque vous sélectionnez une langue

- **Interface.** Les menus, les commandes et les messages changent lorsque les traductions sont disponibles. Les noms de fichiers, de règles et d'appareils sont des données.
- **Traitement.** Les recherches et métadonnées TMDB utilisent le langage du navigateur. La bibliothèque récupère les correspondances confirmées par l'ID TMDB. Vous pouvez voir l'enregistrement enregistré pendant que la traduction charge. Le cache empêche les requêtes répétées sur le rafraîchissement.
- **Nouveaux travaux.** Les sélections manuelles et les analyses de navigateur utilisent la langue sélectionnée lorsque vous ajoutez le travail. Les analyses automatiques utilisent la langue active lorsque vous activez le mode automatique. Les nouveaux enregistrements confirmés utilisent la langue de la requête.
- **La modification de l'interface permet de préserver les chemins, les correspondances confirmées, les fichiers NFO et les œuvres d'art.** Deux navigateurs peuvent afficher des titres différents pour le même film.
- **Audio et sous-titres.** Chaque règle sélectionne ces pistes séparément. Vous pouvez utiliser l'interface en anglais et ne conserver que l'audio espagnol.

Si TMDB manque de traduction, l'enregistrement peut afficher le titre original, une description vide ou des données existantes. La disponibilité varie selon le film et l'épisode.

## Première tâche

1. Ouvrez l'accélération GPU et vérifiez que la carte est prête. Utilisez Check GPU pour répéter les tests après la mise à jour du pilote ou de l'image.
2. Dans Profil de conversion, créez une règle et sélectionnez les formats d'entrée et les codecs. Définissez l'opération, la qualité et les pistes.
3. Allez dans les fichiers et sélectionnez Actualiser. Ouvrez une vidéo pour revoir ses détails. Utilisez les paramètres de test pour comparer un clip ou un processus à la file d'attente du fichier.
4. Suivez le travail dans Activité. Lorsqu'il se termine, ouvrez la ligne sous Terminé pour voir les détails de l'enregistrement et du traitement.
5. Dans Traitement, examinez le résultat, les économies et l'état d'identification. Téléchargez le fichier ou démarrez une nouvelle version.

Dossier d'analyse dans les files d'attente d'activité. Rafraîchir les fichiers met à jour l'inventaire. Le mode automatique vérifie les nouveaux fichiers toutes les 30 secondes.

La file d'attente regroupe les tâches dans Active, Complété, Problèmes et Passé. Les problèmes montrent des erreurs et des annulations.

## Règles de conversion

Les règles actives s'appliquent de haut en bas. La première règle correspondant au format d'entrée, au codec, à la plage dynamique, à la taille et aux limites de débit s'applique. Si aucun ne correspond, HWEncoderX utilise le profil par défaut ou saute le fichier selon votre préférence.

| Fonctionnement | Résultat | Exemple |
| --- | --- | --- |
| Convertir la vidéo | Encoder avec le codec sélectionné et configurer les filtres, résolution et couleur | H.264 a H.265 |
| Récompresser la vidéo | Réencoder avec les propriétés originales du codec et de la vidéo | HEVC 4K a HEVC 4K |
| Garder la vidéo | Copier la vidéo avec les pistes et conteneurs sélectionnés | Supprimer les pistes audio indésirables d'un fichier MKV |

### Exemples de règles

| Règle | Entrée | Fonctionnement |
| --- | --- | --- |
| H.264 a H.265 | MKV avec H.264 | Convertir en HEVC en MKV à la résolution originale |
| Blu-ray AVC | ISO avec H.264 | Convertir en HEVC en MKV avec audio et sous-titres sélectionnés |
| UHD | ISO ou MKV avec HEVC | Recompresser et préserver la plage dynamique |
| Choisir les langues | MKV avec le codec que vous voulez garder | Garder les pistes vidéo et filtrantes |

Définir la résolution de sortie sous Convert video. Conserver l'original préserve les dimensions de la vidéo. Les limites de résolution respectent le rapport d'aspect. Pour les matériaux entrelacés, vérifier la désentrelacement et tester un clip avant de traiter la série.

### Pistes et conteneurs

MKV prend en charge plus de types d'audio et de sous-titres. Une piste MP4 incompatible peut nécessiter MKV. HWEncoderX copie les pistes sélectionnées dans leurs codecs originaux. Si un filtre supprime chaque piste audio valide, l'application vous demande de revoir la sélection.

Chaque piste est filtrée par sa langue déclarée. Les pistes avec une langue inconnue sont conservées. Vous pouvez ajouter des codes de langue dans le profil. Si l'audio par défaut est exclu, le premier audio conservé avec une langue connue peut devenir la langue par défaut.

## Qualité et taille

**Automatique · Standard utilise les valeurs de départ pour l'encodeur et le type vidéo**. Prioriser la qualité favorise le détail. Prioriser la compression cherche plus d'économies. Manuel vous permet de choisir la valeur de l'encodeur. Le même nombre a des significations différentes dans Intel QSV, NVIDIA NVENC et AMD VAAPI.

Les économies dépendent du matériel, de la compression précédente, du GPU et des pistes conservées. Pour comparer les résultats, utilisez une scène représentative de la même source.

### Mode perceptuel

Le mode perceptuel de HWEncoderX s’appuie sur VMAF pour adapter la conversion ou la recompression à votre écran et à votre distance de visionnage. Le GPU encode des scènes de la vidéo originale avec plusieurs réglages. Le moteur d’encodage compare les extraits et recherche le réglage qui économise le plus d’espace dans les limites de qualité fixées.

**[Calculer la distance et vérifier les seuils de qualité](modo-perceptual.md)**

Si aucun réglage ne réduit la taille de la vidéo H.265 dans les limites de qualité, HWEncoderX vérifie le filtre audio. Si des pistes sont exclues, il copie la vidéo originale et enregistre les pistes choisies uniquement si le fichier final est plus petit. Si toutes les pistes audio sont conservées, la tâche est ignorée.

### Objectifs de compression

- **Réduction originale du débit.** Une réduction de 25% sur une vidéo de 20 Mbps définit une cible vidéo de 15 Mbps.
- **Débit moyen maximum.** Définissez une cible vidéo en Mbps.
- **Taille totale maximale.** Comprend la vidéo, les pistes conservées et le conteneur.

Le moteur mesure le résultat et enregistre si l’objectif est atteint. Pour une vidéo indépendante, il écarte le résultat si la taille du fichier ou le débit vidéo augmente. Le mode perceptuel exige aussi un fichier plus petit et la qualité cible sur les échantillons. Les titres ISO suivent les règles de la section suivante.

### Comparateur

Ouvrez une vidéo dans les fichiers et sélectionnez Paramètres de test. Choisissez la scène, la durée et le fonctionnement. Les deux versions utilisent le même clip vidéo seulement. La coupe peut s'aligner avec les images clés. Comparez les images, lisez les clips ou téléchargez-les.

## Images ISO

1. Placez le Blu-ray ou l'ISO UHD dans le dossier d'entrée et activez l'ISO dans la règle applicable.

    !!! note "Remarque"
        **HWEncoderX** prend uniquement en charge les images ISO non chiffrées. Il ne déchiffre pas les disques et ne supprime pas les protections anticopie.

2. Sélectionnez les codecs d'entrée à accepter. Une norme ISO HEVC nécessite une règle d'acceptation HEVC.
3. Ouvrez l'ISO non chiffré dans les fichiers. Passez en revue les titres, audio et sous-titres suggérés. Vous pouvez également afficher tous les titres et choisir ceux à traiter.
4. Sélectionnez Processus en utilisant le profil. La numérisation automatique sélectionne les titres suggérés qui correspondent aux codecs activés.

Le moteur extrait chaque titre d'un fichier temporaire et applique la première règle de correspondance. Gardez la vidéo copie le flux original. Convertir et Recompresser produisent un encode vérifié même si la sortie augmente ou manque la cible perceptuelle. L'emploi signale l'avertissement.

L'analyse perceptuelle préfère la plus petite option atteignant la cible et économisant de l'espace. Si seulement les résultats plus grands atteignent la cible, elle choisit la plus petite d'entre elles. Si aucune n'atteint la cible, elle favorise la plus haute qualité mesurée parmi les plus petits extrants. Si tous croissent, elle choisit la plus haute qualité mesurée.

### Identification des épisodes

Le système interprète le nom du disque, interroge TMDB, lit les titres à l'écran et peut utiliser un index spécifique à l'édition. L'index correspond à la liste de lecture, la taille et la durée à une saison et un épisode.

Une série identifiée est organisée par spectacle et par saison.

```text
Series/Serie 01/
  Saison 01/
    Serie 01 S01E06.mkv
```

Lorsqu'un match est incertain, le titre attend l'identification dans Processed. Ouvrez l'enregistrement et confirmez l'épisode. Les index d'édition sont stockés dans `/config/disc-index/`.

## Catalogue et métadonnées

Les images officielles des deux registres incluent la clé d’application TMDB de HWEncoderX. Vous pouvez rechercher des films et des épisodes et obtenir leurs fiches et affiches sans compte TMDB ni clé personnelle. La clé du projet est publique et peut être extraite de l’image. Le serveur interroge TMDB dans la langue choisie et réutilise les images en cache. Dans **Paramètres → Catalogue et métadonnées**, vous voyez l’état de TMDB et **Vérifier la connexion**. Le champ de saisie de la clé apparaît uniquement si le serveur ne dispose pas d’un accès.

- **Automatique · Titre exact et année.** Les correspondances vérifiées permettent l'exportation de l'organisation et des métadonnées.
- **Revue dans Processed.** Ouvrez le disque, recherchez le titre, vérifiez l'année et spécifiez la saison et l'épisode d'une série. Confirmez le match et choisissez quand exporter ou organiser.

Exporter les métadonnées crée des fichiers et des images NFO à côté de la vidéo. Organiser les groupes de sortie par contenu et exporter l'enregistrement. Les bibliothèques compatibles peuvent lire ces fichiers séparés.

L'application conserve les fichiers et images NFO existants. Elle cache et réutilise des affiches et des stores d'épisodes. Rafraîchir les recherches de métadonnées pour les correspondances en attente et mettre à jour les dossiers qui nécessitent un nouvel examen du catalogue.

Les données et les œuvres d'art proviennent de TMDB. HWEncoderX utilise l'API TMDB et n'est ni approuvé ni certifié par TMDB.

### Assistance par IA

L'IA est optionnelle. Dans Paramètres, configurer un fournisseur HTTPS Chat Completions, son modèle et sa clé API. Enregistrer les paramètres, vérifier la connexion et activer l'assistance AI. Dans **Modèle**, choisissez un modèle du fournisseur. Si la liste est indisponible, saisissez le nom manuellement.

AI suggère un titre et une année à partir du nom du fichier. Il aide les recherches manuelles et l'identification ISO lorsque la recherche régulière échoue. TMDB fournit l'enregistrement confirmé. La reconnaissance de texte à l'écran fonctionne localement. La requête AI envoie le nom du fichier.

### Telegram

Dans Paramètres → Notifications par télégramme, entrez le jeton bot et l'identifiant de chat ou de canal. Sélectionnez les événements, activez les notifications et enregistrez. Lorsque vous activez les notifications pour la première fois, le bot envoie un message de bienvenue avec le logo de HWEncoderX. Vous pouvez l’enregistrer et l’utiliser comme photo de profil du bot dans @BotFather. Sélectionnez **Envoyer un test** pour le recevoir à nouveau.

Un message d'achèvement peut inclure des images, des formats, des GPU, des tailles d'entrée et de sortie et le changement de taille. Un lot de titres ISO produit un résumé quand il se termine.

## Accélération du GPU et HDR

HWEncoderX teste chaque GPU avec le pilote et l'encodeur installés. Les options disponibles dépendent de l'appareil et du fichier. Dans Paramètres, choisissez un GPU ou utilisez une affectation automatique. Chaque GPU physique peut traiter un travail vidéo à la fois. Intel QSV et VAAPI peuvent partager la même carte.

La conversion nécessite un décodage, un filtrage et un encodage compatibles. Le mode Copie conserve la vidéo sans réencodage. L'accélération GPU affiche l'activité, les ressources et les détails de compatibilité.

Pour HDR10, HDR10+ et Dolby Vision, vérifiez le chemin de conservation disponible. Dolby Vision 8.1 et HDR10+ doivent être vérifiés HEVC 10 bits dans MKV. Les profils avec des couches d'amélioration peuvent nécessiter Garder la vidéo. Pour la conversion du DTS, choisissez une méthode de mappage des tons. Vérifiez la plage de sortie dans les détails du résultat.

## Dépannage

| Symptôme | Vérifier |
| --- | --- |
| Le dossier apparaît vide | Vérifiez le montage du NAS, le chemin d'entrée et les permissions. |
| Une vidéo ne rentre pas dans la file d'attente | Examiner la première règle de couplage, les codecs, les formats, la plage et les seuils. |
| Une ISO n'est pas traitée | Vérifiez que l'ISO et le codec pour chaque titre sont activés. Examinez les titres proposés. |
| L'enregistrement apparaît dans une autre langue | Attendez la traduction à charger. Vérifiez la TMDB et la disponibilité des données pour cette langue. |
| Un film doit encore être identifié. | Confirmez le titre et l'année dans Processed. Pour une série, vérifiez également la saison et l'épisode. |
| Un travail échoue quand on préserve le HDR | Vérifiez le chemin disponible et les détails d'erreur sous Problèmes. |
| Les économies apparaissent sans espace libre supplémentaire | La réduction compare les tailles de sortie avec les originaux retenus. |
| Les graphiques montrent zéro | Vérifiez les emplois actifs. Les mesures de transcodage reflètent l'activité actuelle. |

## Maintenance des langues

Le sélecteur se trouve dans `hwencoderx/static/index.html`. Le script `i18n.js` charge les dictionnaires JSON de `static/locales/` et utilise l’espagnol comme langue source. Conservez les paramètres tels que `{v1}` et vérifiez les libellés accessibles.

L’API reçoit `X-HWEncoderX-Language`. Le module `catalog.py` associe le code de langue aux paramètres régionaux de TMDB. Le module `library.py` met les traductions en cache dans `localized_catalog`, séparément des fiches confirmées. Le téléchargement se fait en arrière-plan. En cas d’échec temporaire, une nouvelle tentative a lieu après cinq minutes.

Pour ajouter une langue, créez une option, son dictionnaire JSON et une entrée dans `catalog.LANGUAGES`. Vérifiez le changement de langue, la mémorisation, les messages dynamiques et l’affichage mobile. Testez un film et un épisode avec TMDB et des métadonnées locales.

```bash
python -m unittest discover -s tests
node tests/test_gpu_ui.cjs
```

La validation du profil GPU couvre les essais et les mesures de qualité. La [référence technique](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) explique le déploiement, les dépendances et les variables de configuration. [Validation du profil GPU](validacion-perfiles-gpu.md)
