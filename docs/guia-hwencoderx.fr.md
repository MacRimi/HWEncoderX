# HWEncoderX · Guide d’utilisation et d’administration

HWEncoderX convertit des vidéos et des images ISO de Blu-ray et d’UHD avec le GPU du serveur. L’application lit les originaux dans un dossier, vérifie chaque résultat et l’enregistre dans un autre. Les originaux ne sont jamais modifiés ni supprimés.

Le guide suit l’ordre d’utilisation : installer l’application, convertir la première vidéo, créer des règles et laisser la file d’attente travailler avec un ou plusieurs GPU. Pour résoudre un message précis, consultez [Dépannage](#dépannage).

## Préparer le serveur

À la fin de cette section, l’application répond sur le port 8098, lit les originaux et peut enregistrer les résultats. Il existe deux façons de l’installer :

- **Sur Proxmox VE 9.1 ou ultérieur**, depuis le catalogue [OCI manager Apps de ProxMenux](#proxmenux-oci-manager-apps). L’installation crée un conteneur LXC, sans Docker.
- **Sur un serveur Linux amd64 avec Docker**, au moyen de [Docker Compose](#docker-compose).

Dans les deux cas, trois dossiers sont utilisés :

| Contenu | Chemin dans le conteneur | Accès |
| --- | --- | --- |
| Originaux | `/input` | Lecture seule |
| Résultats | `/output` | Lecture et écriture |
| Configuration, file d’attente, comptes et jaquettes | `/config` | Lecture et écriture |

L’entrée et la sortie doivent être des dossiers indépendants : aucun ne peut se trouver dans l’autre. Le dossier `/config` est conservé lors des mises à jour et il est conseillé de l’inclure dans les sauvegardes.

L’interface fonctionne sans GPU et permet de consulter les fichiers, de modifier les paramètres et d’utiliser l’opération **Conserver la vidéo**. Pour convertir ou recomprimer, il faut un GPU compatible avec Intel Quick Sync, NVIDIA NVENC ou VAAPI.

### ProxMenux OCI manager Apps

HWEncoderX est une application du catalogue. L’assistant propose toutes les valeurs et ne demande que les dossiers, le réseau et le GPU.

**Avant de commencer**

- Le dossier des vidéos doit être accessible sur le nœud Proxmox. S’il se trouve sur un NAS, montez d’abord le partage sur le nœud.
- Pour utiliser des cartes NVIDIA, installez sur le nœud le pilote et NVIDIA Container Toolkit. L’[installateur NVIDIA de ProxMenux](https://proxmenux.com/fr/docs/oci-manager/hardware/) prépare les deux.

**Installation**

1. Dans le menu de ProxMenux, ouvrez **OCI manager Apps (Technology Preview)** et choisissez **Recherche des applications**. Saisissez `HWEncoderX` et sélectionnez l’application. Elle figure aussi dans **Toutes les demandes**, sous la catégorie **Médias et streaming**. Si elle n’apparaît pas, utilisez **Actualiser le catalogue**.
2. Choisissez **Installer avec les paramètres par défaut**.
3. Répondez aux questions de l’assistant :

    | Question | Réponse à donner |
    | --- | --- |
    | **Stockage du conteneur et de ses données** | Le stockage Proxmox où créer le conteneur. La question n’apparaît que s’il y en a plusieurs. |
    | **Chemin de l’hôte pour /input** | Le dossier du nœud qui contient les originaux. La valeur proposée est `/mnt/oci-shared/hwencoderx/input`. Il est monté en lecture seule. |
    | **Où conserver /output** | **Volume des conteneurs (inclus dans les sauvegardes)** crée un disque de 128 GB, dont la taille est modifiable. **Répertoire hôte (non inclus dans les sauvegardes Proxmox)** enregistre les résultats dans un dossier du nœud, par exemple celui du NAS. |
    | Adresse IPv4 | DHCP ou une adresse fixe. |
    | **GPU pour le traitement vidéo** | Les cartes attribuées au conteneur, selon le tableau suivant. |
    | **Démarrez avec Proxmox** et **Démarrer à la fin** | Si le conteneur démarre avec le nœud et à la fin de l’installation. |
    | Surveillance | Si ProxMenux redémarre l’application en cas de défaillance. |

4. Si l’assistant propose de donner accès au dossier de sortie, acceptez. S’il signale que HWEncoderX ne peut pas lire les originaux, notez le chemin et appliquez les [droits d’accès aux dossiers](#droits-daccès-aux-dossiers).
5. Vérifiez le **Résumé de l’installation** et confirmez.

À la fin s’affichent l’adresse de l’application, l’utilisateur `admin` et son **Mot de passe**, généré de façon aléatoire. Conservez-le pour la [première connexion](#administrateurs).

**Quel GPU choisir**

L’assistant ne présente que les options possibles sur le nœud et propose la plus complète.

| Option | Cartes attribuées au conteneur |
| --- | --- |
| **Intel Quick Sync / AMD VA-API** | Toutes les cartes Intel et AMD |
| **NVIDIA NVENC** | Toutes les cartes NVIDIA du nœud |
| **Intel / AMD + NVIDIA** | Toutes les précédentes |
| **Interface web seule (sans GPU)** | Aucune. Il est possible d’en ajouter plus tard. |

Si une carte NVIDIA doit rester libre pour une autre application, [réservez-la dans HWEncoderX](#réserver-un-gpu).

**Installer avec les paramètres avancés** permet en outre de choisir le mot de passe initial, les cœurs, la mémoire, la taille des disques, le réseau et les cartes Intel ou AMD à attribuer. Les valeurs par défaut correspondent à un conteneur non privilégié avec 2 cœurs, 2 GB de mémoire, 8 GB de disque pour le système et un volume de 8 GB pour `/config`.

La même application peut être installée depuis l’onglet **Menux** de ProxMenux Monitor.

### Docker Compose

L’image est publiée sur [Docker Hub](https://hub.docker.com/r/macrimi/hwencoderx) sous le nom `macrimi/hwencoderx:latest` et sur [GitHub Container Registry](https://github.com/MacRimi/HWEncoderX/pkgs/container/hwencoderx) sous le nom `ghcr.io/macrimi/hwencoderx:latest`. Elle est identique dans les deux registres.

**Préparer le dossier d’installation**

```bash
mkdir -p ~/hwencoderx
cd ~/hwencoderx
mkdir -p data/input data/output data/config
sudo chown 10001:10001 data/output data/config
(umask 077; set -C; printf 'HWENCODERX_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
```

La commande enregistre le mot de passe initial du compte `admin` dans `.env`. Ce fichier permet aussi de définir les chemins et les identifiants de groupe du serveur. Si vous changez de dossier de sortie, accordez à l’utilisateur 10001 le droit d’y écrire.

| Variable | Valeur |
| --- | --- |
| `HWENCODERX_ADMIN_PASSWORD` | Mot de passe initial de `admin`, de 8 à 256 caractères |
| `BIND_ADDRESS` | Adresse IP du serveur sur le réseau local. Avec `127.0.0.1`, l’accès n’est possible que depuis le serveur lui-même. |
| `INPUT_PATH`, `OUTPUT_PATH` | Dossiers des originaux et des résultats |
| `MEDIA_GID` | Groupe numérique autorisé à lire les originaux |
| `RENDER_GID`, `VIDEO_GID` | Groupes numériques des périphériques Intel et AMD, obtenus avec `stat -c '%n %g' /dev/dri/*` |

Pour utiliser vos dossiers vidéo existants, ajoutez ces lignes dans `.env` et adaptez les chemins.

```dotenv
INPUT_PATH=/srv/media/originals
OUTPUT_PATH=/srv/media/converted
```

Choisissez l’onglet correspondant à votre matériel et copiez l’exemple complet dans un fichier nommé `compose.yaml`, à côté de `.env`.

=== "Intel / AMD"

    ```yaml
    --8<-- "intel-amd.yaml"
    ```

=== "NVIDIA"

    ```yaml
    --8<-- "nvidia.yaml"
    ```

=== "Intel / AMD + NVIDIA"

    ```yaml
    --8<-- "mixed.yaml"
    ```

=== "Interface web seule (sans GPU)"

    ```yaml
    --8<-- "web.yaml"
    ```

NVIDIA nécessite le pilote, NVIDIA Container Toolkit et sa spécification CDI sur le serveur. Compose limite l’application à 2 cœurs et 2 GB de mémoire. Avec plusieurs GPU, augmentez `HWENCODERX_CPUS` et `HWENCODERX_MEMORY`.

**Téléchargez l’image et démarrez l’application**

```bash
docker compose pull
docker compose up -d
```

### Droits d’accès aux dossiers

HWEncoderX s’exécute avec un utilisateur sans privilèges, qui doit pouvoir lire les originaux et écrire dans la sortie. Son numéro dépend de l’installation :

| Installation | Utilisateur vu depuis le serveur |
| --- | --- |
| Docker | `10001` |
| ProxMenux, conteneur non privilégié | `110001` |

Dans un conteneur non privilégié, Proxmox ajoute 100000 au numéro de chaque utilisateur. L’utilisateur 10001 de l’application est donc le 110001 du nœud.

Les règles ACL donnent accès à cet utilisateur sans changer le propriétaire ni les droits des autres. Sur le nœud Proxmox, remplacez les chemins et exécutez ces commandes. Si `setfacl` est absent, installez le paquet `acl`.

```bash
# Lecture des originaux
setfacl -R -m u:110001:rX /mnt/videos
setfacl -R -d -m u:110001:rX /mnt/videos

# Lecture et écriture dans la sortie
setfacl -R -m u:110001:rwX /mnt/convertis
setfacl -R -d -m u:110001:rwX /mnt/convertis
```

La deuxième ligne de chaque paire applique le même droit aux fichiers ajoutés par la suite. Avec Docker, utilisez `10001` au lieu de `110001`.

Tenez compte des cas suivants :

- **Dossiers parents.** L’utilisateur doit pouvoir traverser tous les dossiers du chemin. Si l’un d’eux est fermé, ajoutez `setfacl -m u:110001:x` sur ce dossier.
- **Partages CIFS/SMB.** Les droits sont fixés au montage du partage, avec les options `uid=110001,gid=110001` ou avec `file_mode` et `dir_mode`.
- **Partages NFS.** Les droits sont attribués sur le NAS.
- **ZFS.** Le jeu de données doit avoir `acltype=posixacl`.

Les dossiers créés par ProxMenux pendant l’installation ont déjà le bon propriétaire.

### Administrateurs

Ouvrez `http://` suivi de l’adresse du serveur et du port `8098`. Connectez-vous en tant que `admin` avec le mot de passe initial.

Dans **Paramètres → Administrateurs** :

- À côté de votre compte, choisissez **Modifier le mot de passe**. Saisissez deux fois le nouveau mot de passe (8 à 256 caractères), puis choisissez **Enregistrer**. Toutes les sessions du compte sont fermées. Reconnectez-vous avec le même identifiant et le nouveau mot de passe.
- **Ajouter un administrateur** crée un autre compte avec les mêmes droits.
- **Supprimer** retire un compte et ferme ses sessions. Le bouton n’apparaît pas pour le compte avec lequel vous êtes connecté.

Le mot de passe initial ne sert que tant que `/config/admins.json` n’existe pas. La session se ferme 30 minutes après la fermeture ou le masquage de la page et, au plus tard, au bout de 12 heures.

### Accès en HTTPS

Pour se connecter depuis l’extérieur du réseau local, publiez l’application derrière un proxy inverse en HTTPS et définissez `HWENCODERX_SECURE_COOKIES=1`. Avec cette variable, le navigateur n’envoie la session que sur des connexions chiffrées. L’accès direct en `http://` ne permet plus de se connecter.

- **ProxMenux.** Ouvrez **Gérer les applications OCI installées**, choisissez HWEncoderX, **Modifier : éditer les ressources, le réseau, les chemins et le GPU** puis **Variables**.
- **Docker Compose.** Ajoutez la variable à `.env` et relancez `docker compose up -d`.

`FORWARDED_ALLOW_IPS` indique l’adresse du proxy. Avec Docker, utilisez celle que voit le conteneur : la passerelle de son réseau Docker si le proxy se trouve sur le serveur, ou l’adresse IP du conteneur du proxy. L’application reconnaît ainsi l’adresse réelle de chaque visiteur lorsqu’elle limite les tentatives de connexion.

<span id="première-tâche"></span>

## Traiter la première vidéo

Ce parcours convertit un seul fichier et permet de juger le résultat avant de traiter toute la bibliothèque.

1. Dans **Accélération GPU**, vérifiez que la carte apparaît comme **Libre**. **Vérifier les GPU** relance les tests, par exemple après un changement de pilote.
2. Dans **Profil de conversion**, passez en revue le profil par défaut : codec de sortie, qualité et pistes. Cliquez sur **Enregistrer le profil** en cas de modification.
3. Dans **Fichiers**, cliquez sur **Actualiser** et ouvrez une vidéo.
4. Cliquez sur **Tester les réglages** pour [comparer une scène](#comparateur), ou sur **Traiter** pour convertir la vidéo complète.
5. Suivez la progression dans **Activité**. À la fin, la vidéo passe dans **Terminées**.
6. Dans **Vidéos traitées**, ouvrez le résultat pour voir l’économie, les pistes et la fiche. Vous pouvez aussi le télécharger ou choisir **Traiter à nouveau**.

Le fichier de sortie indique le format dans son nom, par exemple `Film_HEVC_SDR.mkv`. Si deux originaux portent le même nom, comme `Film.avi` et `Film.mkv`, le second résultat est numéroté. Une nouvelle version ne remplace pas non plus la précédente.

Si le titre et l’année correspondent exactement à ceux de TMDB, le résultat est enregistré dans le dossier de son film ou de sa série, sous le nom du [catalogue](#catalogue-et-métadonnées).

**Réduction nette** compare la taille des résultats à celle de leurs originaux. Le disque ne gagne pas d’espace tant que les deux sont conservés.

## Règles de conversion

Les règles permettent de traiter différemment chaque type de vidéo, par exemple de convertir le H.264 et de laisser intacte la vidéo HEVC. Elles se créent dans **Profil de conversion** avec **+ Nouvelle règle**.

Chaque fichier parcourt les règles actives de haut en bas et utilise la première qui correspond. **Si aucune règle ne correspond** détermine le sort des autres fichiers : **Utiliser le profil par défaut** ou **Ignorer le fichier**.

Une règle comporte deux parties :

1. **Fichiers à traiter.** Conteneurs et codecs d’entrée, plage dynamique, taille et débit. **Ignorer les vidéos qui correspondent déjà au profil** évite de réencoder ce qui est déjà au format choisi. Cette option n’agit ni avec le mode perceptuel ni avec un objectif de compression : dans ces cas, décochez dans **Codecs vidéo d’entrée** ceux que vous ne souhaitez pas traiter.
2. **Traitement à appliquer.** L’opération, le format de sortie, la qualité, les pistes et les [GPU](#utiliser-plusieurs-gpu).

| Opération | Résultat | Exemple |
| --- | --- | --- |
| **Convertir la vidéo** | Encode dans le codec choisi et permet de changer la résolution, les couleurs et les filtres | H.264 vers H.265 |
| **Recomprimer la vidéo** | Encode à nouveau avec le codec et les caractéristiques de l’original | HEVC 4K vers HEVC 4K |
| **Conserver la vidéo** | Copie la vidéo sans réencodage et applique la sélection de pistes et de conteneur | Supprimer des pistes audio d’un MKV |

Les modifications s’appliquent aux prochaines tâches et aux nouvelles tentatives. Une vidéo déjà présente dans la file d’attente garde la règle et les GPU qu’elle avait lors de son ajout. Pour les titres d’une ISO, la règle et les GPU sont choisis au moment de leur extraction. Pour appliquer la nouvelle règle et les nouveaux GPU à une vidéo en attente, utilisez **Annuler les tâches en attente**, puis **Remettre en file d’attente** dans **Incidents**.

### Exemples de règles

| Règle | Entrée | Opération et sortie |
| --- | --- | --- |
| H.264 vers H.265 | MKV avec H.264 | **Convertir la vidéo**, HEVC, MKV, résolution d’origine |
| Blu-ray | ISO avec H.264 | **Convertir la vidéo**, HEVC, MKV, langues choisies |
| UHD | ISO ou MKV avec HEVC | **Recomprimer la vidéo**, qui conserve la plage dynamique |
| Sélectionner les langues | MKV avec n’importe quel codec | **Conserver la vidéo** et filtrer les pistes |

**De la règle au premier essai : un MKV H.265 avec votre langue audio**

1. Dans **Profil de conversion** → **+ Nouvelle règle**, nommez la règle. Sélectionnez uniquement MKV et H.265 / HEVC en entrée. Placez la règle avant toute règle plus générale qui correspond aux mêmes fichiers.
2. Choisissez **Recomprimer la vidéo**, activez **Mode perceptuel** et indiquez votre écran et votre distance de visionnage. Sous Audio, choisissez **Filtrer par langue** et votre langue. Réglez séparément les sous-titres. Choisissez **Enregistrer la règle**.
3. Dans **Fichiers**, actualisez la liste, ouvrez un MKV correspondant et vérifiez le nom de la règle. Avec **Tester les réglages**, comparez une scène en mouvement. Vérifiez les détails et la taille, traitez ce fichier et contrôlez les pistes audio de sortie avant d’activer le mode automatique.

Pour un MKV HEVC complet, si aucun réglage ne satisfait les critères de qualité et de gain mais que le filtre retire une piste audio, la vidéo originale est copiée avec les pistes sélectionnées. Seule une sortie plus petite est conservée. Sans piste audio à retirer, le fichier est ignoré. Pour les titres ISO, voir la section sur les images disque.

| Objectif | Opération | Qualité et taille |
| --- | --- | --- |
| Adapter à l’écran | **Convertir la vidéo** / **Recomprimer la vidéo** | **Mode perceptuel** choisit la qualité et désactive le réglage de qualité et la limite de compression. |
| Choisir la qualité | **Convertir la vidéo** / **Recomprimer la vidéo** | Préréglage automatique ou valeur manuelle, avec un objectif de compression compatible en option. |
| Réduire le débit vidéo de 25 % | **Convertir la vidéo** / **Recomprimer la vidéo** | Désactivez le mode perceptuel, sélectionnez la réduction de débit et saisissez 25. Désactivez le mode de qualité pour utiliser uniquement cet objectif. |
| Retirer des pistes sans réencoder | **Conserver la vidéo** | Choisissez le conteneur et les langues. Les réglages de qualité et de débit ne s’appliquent pas. |

Les options disponibles dépendent du GPU, du codec et de la profondeur de couleur. La qualité manuelle et un objectif ne peuvent être associés que si le GPU prend en charge cette combinaison.

**Résolution de sortie** est disponible dans **Convertir la vidéo**. **Original** garde les dimensions, et les limites comme 1080p respectent les proportions. Réduire la résolution d’une vidéo HDR la convertit en SDR. Pour les enregistrements de télévision ou les DVD qui présentent des lignes horizontales sur les mouvements, activez **Désentrelacer** et testez un extrait.

### Pistes et conteneurs

Dans **Audio et sous-titres**, vous pouvez conserver toutes les pistes ou choisir **Filtrer par langue**. Le filtre utilise la langue déclarée dans le fichier et conserve toujours les pistes dont la langue est inconnue. Si la piste audio par défaut est exclue, elle est remplacée par la première piste audio conservée dont la langue est identifiée.

Les pistes conservées sont copiées sans réencodage. Le conteneur détermine celles qu’il peut accueillir :

| Conteneur | Audio | Sous-titres |
| --- | --- | --- |
| **MKV** | Presque tous les formats. L’audio LPCM des Blu-ray et des DVD est enregistré en PCM standard, sans perte. | Ceux au format texte et les sous-titres graphiques des Blu-ray et des DVD. Les sous-titres texte des MP4 sont enregistrés en SRT. |
| **MP4** | AAC, AC-3, E-AC-3, MP3 et ALAC | Texte MP4 |

MKV n’accepte pas le télétexte, CEA-608, TTML ni XSUB. Si une piste choisie n’est pas compatible avec le conteneur, la tâche ne continue pas et le message indique laquelle. La solution consiste à choisir MKV ou à exclure sa langue.

### Vidéos ignorées

Une vidéo ignorée n’est pas une erreur : l’application a déterminé qu’il ne faut pas la traiter ou qu’il n’y a pas d’intérêt à le faire. Dans **Fichiers**, le filtre **Ignorées** indique le motif de chacune. **Activité → Ignorées** ne contient que celles qui sont écartées après leur entrée dans la file d’attente, par exemple parce que la sortie est plus volumineuse que l’original.

| Motif | À vérifier |
| --- | --- |
| Conteneur, codec d’entrée ou plage dynamique désactivé | **Fichiers à traiter**, dans la règle ou le profil |
| Taille ou débit d’entrée hors condition | Les limites de **Taille et débit d’entrée** |
| **Recomprimer la vidéo** n’est pas disponible pour le codec | Utilisez **Convertir la vidéo** pour ce codec. Il est grisé dans **Codecs vidéo d’entrée**. |
| Aucune règle ne correspond au fichier | **Si aucune règle ne correspond** |
| Correspond déjà au profil de sortie | **Ignorer les vidéos qui correspondent déjà au profil** |
| Le fichier ne contient déjà que les pistes choisies | Il n’y a pas de pistes à supprimer |
| La sortie est plus volumineuse ou dépasse le débit vidéo de l’original | La qualité choisie est élevée pour ce fichier. Essayez **Privilégier la compression** ou le mode perceptuel. |
| Aucun réglage n’atteint l’objectif de qualité tout en réduisant la taille | L’original est déjà très compressé pour cet écran et cette distance |

Pour traiter un fichier que les règles excluent, modifiez la règle ou le profil, cliquez sur **Actualiser** dans **Fichiers**, puis sur **Traiter**. Si la vidéo a été ignorée après son entrée dans la file d’attente, le bouton est **Réessayer**.

<span id="accélération-du-gpu-et-hdr"></span>

## Utiliser plusieurs GPU

Avec plusieurs cartes, HWEncoderX convertit une vidéo sur chacune. Aucune configuration n’est nécessaire : **Accélération GPU** détecte et teste toutes celles du conteneur, même si elles sont de fabricants différents.

**Vidéos simultanées** apparaît lorsqu’il y a plus d’une carte. **Automatique · Une par GPU** utilise toutes celles qui sont activées. Un nombre inférieur limite la charge du serveur. Chaque GPU convertit une seule vidéo, si bien qu’un nombre supérieur à celui des cartes n’ajoute pas de tâches.

| État | Signification |
| --- | --- |
| **Libre** | Attend une tâche compatible. |
| **Conversion en cours** | Traite une vidéo. |
| **Réservé** | Ne reçoit pas de nouvelles tâches. |
| **Non disponible** | Ne répond pas ou échoue au test d’encodage. |
| **Vérification…** | Ses fonctions sont en cours de test ou un calibrage est en cours. |

Le GPU qui se libère prend la tâche la plus ancienne qu’il peut exécuter. Une vidéo qui a besoin d’une carte occupée ne bloque pas les autres. **Conserver la vidéo** et l’extraction des titres ISO n’utilisent pas de GPU et sont traitées une par une.

### Réserver un GPU

Réserver une carte la laisse libre pour une autre application, comme un serveur multimédia. Dans **Accélération GPU**, désactivez son interrupteur. Si une conversion est en cours, elle se termine et la carte n’en reçoit pas d’autre.

La réservation dure jusqu’à ce que l’interrupteur soit réactivé. Si toutes les cartes sont réservées, la file d’attente patiente.

### Choisir les GPU d’un profil

Par défaut, chaque vidéo utilise le premier GPU libre et compatible. Pour envoyer un type de vidéo vers des cartes précises, ouvrez la règle ou le profil par défaut et réglez **GPU de traitement** sur **Choisir les GPU**. Cochez-en un ou plusieurs.

Vous pouvez par exemple envoyer les vidéos HDR à la carte la plus puissante et laisser le reste sur **Automatique · Tout GPU activé**. Les vidéos d’une règle n’utilisent que les GPU cochés. S’ils sont réservés ou ne répondent pas, elles attendent.

L’option apparaît à partir de deux cartes et ne s’affiche pas pour **Conserver la vidéo**.

### Si un GPU ne répond plus

Lorsqu’une conversion échoue, l’application teste la carte avec une vidéo générée :

- **La carte ne répond pas.** La tâche revient dans la file d’attente et continue sur un autre GPU compatible. La carte passe à **Non disponible**, est vérifiée toutes les quelques minutes et reçoit de nouveau des tâches dès qu’elle répond. Telegram signale les deux changements si **Incidents** est activé.
- **La carte fonctionne.** Le problème vient du fichier ou des réglages. Si l’échec survient pendant la préparation de la conversion, une autre chaîne compatible est essayée et, si aucune ne convient, la vidéo passe dans **Incidents**. S’il survient pendant la conversion, la vidéo passe directement dans **Incidents**.

Une même tâche revient dans la file d’attente pour cette raison deux fois au maximum.

### Ajouter ou retirer des cartes

Lorsque les cartes du serveur changent, attribuez-les aussi au conteneur :

- **ProxMenux.** Ouvrez **Gérer les applications OCI installées**, choisissez HWEncoderX puis **Modifier : éditer les ressources, le réseau, les chemins et le GPU**. Dans **Accélération**, sélectionnez l’option qui convient. Utilisez ensuite **Vérifier et appliquer** et confirmez. Sur le même écran, **Cœurs CPU** et **RAM en MiB** permettent de donner plus de ressources à un conteneur doté de plusieurs GPU.
- **Docker Compose.** Pour changer de GPU, adaptez `compose.yaml` et exécutez `docker compose up -d`.

## File d’attente

La file d’attente contient les vidéos à traiter et les répartit entre les GPU. Elle se gère depuis **Activité**, qui classe les tâches en **Actives**, **Terminées**, **Incidents** et **Ignorées**.

### Ajouter des vidéos

| Méthode | Quand l’utiliser |
| --- | --- |
| **Fichiers → Traiter** | Pour une vidéo précise |
| **Scanner le dossier** | Pour ajouter en une fois tout ce qui correspond aux règles |
| **Mode automatique** | Pour traiter les nouvelles vidéos sans intervention. La recherche a lieu toutes les 30 secondes. |

**Scanner le dossier** ouvre une fenêtre de confirmation avec le dossier, le nombre de fichiers et les profils qui seront appliqués. **Ajouter à la file d’attente** lance le scan. Les vidéos déjà présentes dans l’historique ne sont pas ajoutées de nouveau.

Un fichier en cours de copie est ajouté après 30 secondes sans modification. Désactiver le mode automatique arrête la recherche, et les tâches déjà présentes dans la file d’attente continuent.

### Mettre en pause, annuler et relancer

- **Mettre la file d’attente en pause.** Les vidéos en cours se terminent et aucune autre ne commence. La pause est conservée après un redémarrage. **Reprendre la file d’attente** relance le traitement. Les comparaisons de **Tester les réglages** sont générées même pendant la pause.
- **Annuler les tâches en attente.** Retire toutes les tâches en attente, après confirmation. Celles qui sont en cours continuent. Pour en arrêter une, utilisez **Annuler** sur sa ligne.
- **Relancer les échecs.** Dans **Incidents**, ajoute de nouveau les tâches en erreur ou interrompues dont l’original n’a pas changé.
- **Remettre en file d’attente.** Dans **Incidents**, récupère les tâches annulées dont l’original n’a pas changé.

### Tâches en attente

Lorsqu’une tâche ne peut pas commencer, **Activité** affiche l’avis **La file d’attente patiente.** ou, si d’autres vidéos sont en cours de conversion, **Des vidéos sont en attente.** Le motif de la première tâche qui ne peut pas commencer apparaît en dessous : l’espace manque, les GPU sont réservés ou ne répondent pas, ou la carte n’a pas de mémoire libre. Les autres tâches continuent.

Si le dossier d’entrée est vide ou n’est pas disponible, ou si le dossier de sortie ne répond pas, toute la file d’attente patiente. Dans tous les cas, les tâches commencent d’elles-mêmes lorsque le motif disparaît.

### Espace libre

Avant de commencer, chaque tâche vérifie l’espace du dossier de sortie :

| Tâche | Espace libre approximatif |
| --- | --- |
| Conversion habituelle | 1,2 fois la taille de l’original |
| HEVC en MKV qui conserve HDR10, HDR10+ ou Dolby Vision | 3,5 fois la taille de l’original |
| Titre d’une ISO | La taille du titre, en plus de ce qui précède |

Le mode perceptuel a aussi besoin d’espace temporaire dans `/tmp`, sur le disque du conteneur : environ 3 GB par analyse et jusqu’à 5 GB pour les vidéos 4K à 50 ou 60 images par seconde. Les analyses se font une par une, donc cette quantité n’augmente pas avec le nombre de GPU. Le disque de 8 GB proposé par ProxMenux tient compte de cet usage.

Si l’espace manque, la tâche attend. Elle n’échoue que si elle a besoin de plus d’espace que n’en offre le disque de sortie tout entier.

### Redémarrages et coupures de courant

Les tâches qui attendaient restent dans la file d’attente après un redémarrage du conteneur ou une coupure de courant. Le sort de celles qui étaient en cours dépend du mode :

| Mode automatique | Conversion interrompue |
| --- | --- |
| Activé | Revient dans la file d’attente et repart du début, deux fois au maximum |
| Désactivé | Passe dans **Incidents**, où **Relancer les échecs** est disponible |

Les fichiers incomplets sont supprimés au démarrage. Un résultat enregistré avant la coupure compte comme terminé. Les échantillons de **Tester les réglages** ne sont pas repris.

### Vérifications avant l’enregistrement

Un résultat n’apparaît dans le dossier de sortie que lorsqu’il est complet. L’application vérifie d’abord que :

- la durée, la fin de la vidéo et le nombre d’images correspondent à l’original ;
- toutes les pistes choisies sont présentes ;
- les métadonnées HDR sont conservées, si le profil le demande ;
- l’original n’a pas changé pendant la conversion.

Les fichiers existants ne sont jamais écrasés, y compris sur les disques exFAT ou les partages réseau sans liens physiques.

## Qualité et taille

L’objectif est de réduire la taille sans perte visible. Il existe trois façons de choisir la qualité, par ordre croissant de contrôle :

| Méthode | Fonctionnement |
| --- | --- |
| **Mode perceptuel** | Mesure des scènes de chaque vidéo et recherche le réglage adapté à l’écran indiqué |
| **Automatique** | Applique un réglage de départ selon le GPU, le codec et la résolution. **Standard** équilibre la qualité et la taille, **Privilégier la qualité** conserve plus de détails et **Privilégier la compression** réduit davantage. |
| **Manuel · Contrôle de la qualité** | Permet de choisir la valeur de l’encodeur. Le même nombre a des effets différents sur Intel, NVIDIA et AMD. |

L’économie dépend de l’original, de sa compression antérieure, du GPU et des pistes conservées. Une vidéo indépendante est ignorée si le résultat est plus volumineux que l’original ou augmente le débit vidéo.

### Codecs de sortie

**Codec de sortie** propose trois formats pour convertir une vidéo :

| Codec | Quand le choisir | GPU nécessaire |
| --- | --- | --- |
| H.264 | Pour les lecteurs et téléviseurs anciens | Intel, AMD ou NVIDIA avec encodeur H.264 |
| HEVC (H.265) | Équilibre entre taille et compatibilité. C’est le seul qui conserve le HDR. | Intel, AMD ou NVIDIA avec encodeur HEVC |
| AV1 | Compression plus forte, avec un GPU et un lecteur récents. Il ne conserve pas le HDR : un original HDR doit être converti en SDR. | Intel Arc ou Core Ultra · NVIDIA RTX 40 ou ultérieure · AMD Radeon RX 7000 ou ultérieure, et puces graphiques intégrées comme la Radeon 780M |

HWEncoderX vérifie chaque codec par un test réel et n’utilise jamais le CPU en remplacement. Si le GPU ne peut pas créer un format, l’option est désactivée. Beaucoup de GPU lisent l’AV1 mais ne peuvent pas le créer. **Recomprimer la vidéo** conserve le codec de l’original et est disponible pour H.264, HEVC et AV1, si le GPU peut les créer. Avec un autre codec, la règle ne s’applique pas à cette vidéo et la suivante est utilisée. Si aucune ne l’accepte, elle est ignorée. Pour la traiter, utilisez **Convertir la vidéo**. **Accélération GPU** indique **Testé** ou **Non disponible** pour chaque codec.

Les GPU du banc d’essai ne créent pas d’AV1. Avant de convertir une collection dans ce format, vérifiez la taille et l’image d’une scène avec **Tester les réglages**.

### Comparateur

**Tester les réglages** montre l’effet d’un profil sur une scène avant de traiter la vidéo. La vidéo doit durer au moins 3 secondes et un GPU non réservé est nécessaire.

1. Dans **Fichiers**, ouvrez une vidéo et cliquez sur **Tester les réglages**. La fenêtre s’ouvre avec les réglages de la règle qui correspond à la vidéo ou ceux du profil par défaut. **Repartir de zéro** les efface et **Revenir aux réglages enregistrés** les rétablit. Avec une règle **Conserver la vidéo**, il faut choisir l’opération.
2. Choisissez la **Scène** et une durée de 3 à 45 secondes. Les scènes sombres, avec du grain ou beaucoup de mouvement sont les plus exigeantes.
3. Cliquez sur **Générer la comparaison**. L’original et le résultat s’affichent sur le même extrait, sans audio.
4. Si le résultat convient, **Traiter** convertit la vidéo complète avec ces réglages. Pour en essayer d’autres, ouvrez **Configurer le profil de sortie** et générez une nouvelle comparaison. Si l’échantillon est plus volumineux ou n’atteint pas l’objectif de qualité, **Modifier les réglages** ouvre cette même section.

L’économie affichée correspond à cette scène et peut varier sur la vidéo complète. Les échantillons sont temporaires et ne comptent pas dans l’économie totale.

### Mode perceptuel

Le mode perceptuel répond à une question : jusqu’où peut-on compresser cette vidéo sans que cela se voie sur un écran donné et à une distance donnée ? Il compare avec VMAF des scènes de l’original à plusieurs versions compressées et choisit la plus petite qui respecte les limites de qualité.

Activez-le dans la règle et indiquez l’**Écran cible**. Tant qu’il est actif, il choisit lui-même la qualité et remplace les objectifs de compression.

La page [Mode perceptuel](modo-perceptual.md) permet de calculer la distance, présente les limites et explique ce qui se passe lorsqu’aucun réglage ne les respecte.

### Objectifs de compression

**Objectif de compression (facultatif)** fixe une limite lorsque la taille compte plus que la qualité :

- **Réduction du débit vidéo (%).** Une réduction de 25 % sur une vidéo de 20 Mbps fixe un objectif de 15 Mbps.
- **Débit moyen cible (Mbps).** Fixe le débit de la vidéo.
- **Taille totale cible (GB).** Inclut la vidéo, les pistes conservées et le conteneur.

Le résultat indique si l’objectif a été atteint.

### HDR et Dolby Vision

**Couleur et plage dynamique** détermine si le HDR de l’original est conservé ou converti en SDR pour les écrans qui ne le prennent pas en charge.

| Original | Conserver lors d’une conversion ou d’une recompression | Autres options |
| --- | --- | --- |
| HDR10 et HLG | Avec HEVC 10 bits et la résolution d’origine | Convertir en SDR |
| HDR10+ et Dolby Vision 8.1 | Avec HEVC 10 bits, MKV et la résolution d’origine | Convertir en SDR ou ne garder que HDR10 |
| Dolby Vision 5 et profils 8 autres que le 8.1, comme le 8.4 | Non disponible | Convertir en SDR ou **Conserver la vidéo** |
| Dolby Vision 7 et autres profils | Non disponible | **Conserver la vidéo** |

Chaque GPU est testé séparément, et les options dépendent des tests réussis. **Accélération GPU → Compatibilité et diagnostic** affiche le détail.

## Images ISO

Une image ISO de Blu-ray ou d’UHD contient plusieurs titres : le film, les épisodes d’une série ou les bonus. HWEncoderX extrait ceux qui sont choisis et les traite comme des vidéos indépendantes.

!!! note "Remarque"
    **HWEncoderX** n’accepte que les images ISO non chiffrées. Il ne déchiffre pas les disques et ne supprime pas les protections anticopie.

1. Dans la règle ou le profil, activez **ISO** parmi les conteneurs d’entrée et cochez le codec des titres. Un UHD utilise généralement HEVC et un Blu-ray, H.264.
2. Copiez l’ISO dans le dossier d’entrée. Dans **Fichiers**, cliquez sur son nom pour ouvrir la fenêtre **Analyser l’ISO**. Le bouton **Traiter** de la liste ajoute directement les titres suggérés.
3. Passez en revue les titres suggérés, avec leur durée, leurs pistes audio et leurs sous-titres. **Afficher les … titres** montre aussi les autres.
4. Cliquez sur **Traiter selon le profil**.

Le scan et le mode automatique ajoutent les titres suggérés dont le codec est activé.

Le résultat d’une ISO est enregistré dès qu’il réussit les vérifications, même s’il est plus volumineux que l’original ou n’atteint pas l’objectif de qualité. La tâche affiche l’avertissement correspondant. Pour copier la vidéo sans réencodage, utilisez **Conserver la vidéo**.

### Identification des épisodes

Sur le disque d’une série, l’ordre des titres peut différer de l’ordre de diffusion. Pour les associer, l’application utilise le nom du disque, TMDB, les textes affichés dans la vidéo elle-même et, s’il existe, un index de l’édition enregistré dans `/config/disc-index/`.

Les épisodes identifiés sont classés par série et par saison. Le dossier de la saison garde son nom espagnol, `Temporada` :

```text
Series/Serie 01/
  Temporada 01/
    Serie 01 S01E06.mkv
```

Sans correspondance sûre, le titre reste en attente dans **Vidéos traitées**. Ouvrez sa fiche et confirmez l’épisode.

## Catalogue et métadonnées

Le catalogue ajoute un titre, une description et une jaquette à chaque résultat, et peut organiser le dossier de sortie pour un serveur multimédia. Les données proviennent de TMDB. Les images officielles incluent l’accès, sans compte ni clé personnelle. **Tester la connexion**, dans **Paramètres → Catalogue et métadonnées**, confirme que tout fonctionne.

**Identification des vidéos après conversion** offre deux options. Après avoir choisi, cliquez sur **Enregistrer les paramètres** :

- **Automatique · Titre et année exacts.** C’est l’option par défaut. Si la correspondance est sûre, le résultat est organisé et sa fiche enregistrée. Les cas douteux restent à vérifier.
- **Vérifier dans Vidéos traitées.** Chaque identification est confirmée à la main, sauf pour les titres d’une ISO reconnus avec certitude et les vidéos qui ont déjà un fichier NFO.

Pour identifier une vidéo, ouvrez-la dans **Vidéos traitées**, cherchez le titre et vérifiez l’année. Pour une série, indiquez aussi la saison et l’épisode. Une fois la fiche confirmée :

- **Exporter les métadonnées** crée le fichier NFO et les images à côté de la vidéo.
- **Organiser la sortie** place en outre la vidéo dans le dossier de son film ou de sa série.

Les NFO et les images qui existent déjà sont conservés. **Actualiser les métadonnées** relance la recherche pour les vidéos en attente.

HWEncoderX utilise l’API de TMDB, mais n’est ni certifié ni parrainé par TMDB.

<span id="assistance-par-ia"></span>

### Assistance IA

L’IA est facultative et aide à interpréter les noms de fichiers difficiles : elle propose un titre et une année à rechercher dans TMDB, qui fournit la fiche. Elle sert à identifier une ISO, si la recherche normale échoue, et dans les recherches manuelles : dans **Vidéos traitées**, ouvrez la vidéo, dépliez **Identifier ou changer la fiche** et cliquez sur **Assistance IA**. L’identification automatique des autres vidéos ne l’utilise pas.

1. Dans **Paramètres** → **Catalogue et métadonnées**, ouvrez **Configurer le fournisseur d’IA**. Pour Gemini, créez une clé dans [Google AI Studio](https://aistudio.google.com/apikey), collez-la dans **Clé d’API** et saisissez `https://generativelanguage.googleapis.com/v1beta/openai` comme URL. HWEncoderX ajoute les chemins des modèles et de Chat Completions.
2. Choisissez **Actualiser les modèles**, puis un modèle de texte accessible avec votre clé. Si le fournisseur ne renvoie aucune liste, choisissez **Saisir un modèle manuellement** et saisissez l’identifiant exact du modèle indiqué par le fournisseur.
3. Choisissez **Enregistrer le fournisseur**, puis **Tester l’IA**. En cas d’échec, vérifiez l’URL de base, la clé et l’accès au modèle. Une fois le test réussi, activez **Assistance IA** et choisissez **Enregistrer les paramètres**.
4. Dans **Vidéos traitées**, ouvrez une vidéo au nom de fichier difficile à interpréter, dépliez **Identifier ou changer la fiche** et choisissez **Assistance IA**. La recherche affiche le titre proposé et les correspondances éventuelles de TMDB. Vérifiez l’année avant de choisir la fiche.

Vous pouvez aussi utiliser un autre fournisseur HTTPS compatible avec Chat Completions. Si le bouton d’assistance manque dans les vidéos traitées, vérifiez que TMDB est configuré et que l’activation de l’IA a bien été enregistrée.

Chaque requête envoie le nom du fichier au fournisseur. La vidéo ne quitte pas le serveur.

### Telegram

Les notifications permettent de suivre la file d’attente sans ouvrir l’application.

**Créer le bot et choisir le destinataire**

1. Dans Telegram, ouvrez [@BotFather](https://t.me/BotFather), envoyez `/newbot`, puis choisissez un nom et un nom d’utilisateur pour le bot. Conservez le jeton fourni par BotFather pour HWEncoderX.
2. **Conversation privée :** ouvrez le nouveau bot et envoyez `/start`. **Canal :** ajoutez le bot comme administrateur autorisé à publier et publiez un nouveau message dans le canal. Pour un canal public, vous pouvez saisir directement son nom d’utilisateur, par exemple `@mon_canal`, dans HWEncoderX.

Pour obtenir l’identifiant numérique d’une conversation ou d’un canal, exécutez ce bloc dans un terminal équipé de Python 3 et saisissez le jeton à l’invite. Repérez le destinataire et copiez le nombre entier, signe moins compris. Si le destinataire manque, envoyez-y un nouveau message et relancez la commande. [Telegram Bot API](https://core.telegram.org/bots/api#getupdates)

```bash
--8<-- "telegram-chat-id.sh"
```

**Connecter HWEncoderX et vérifier la réception**

1. Dans **Paramètres → Notifications Telegram**, ouvrez **Configurer le bot et les notifications**.
2. Saisissez le **Jeton du bot** et l’**ID du chat ou du canal**.
3. Cochez les notifications : **Terminées**, **Incidents** et **Identification en attente**.
4. Activez les notifications, cliquez sur **Enregistrer Telegram**, puis sur **Envoyer un test**.

Vérifiez que le message de test arrive à destination. Sinon, contrôlez l’identifiant et vérifiez que vous avez engagé la conversation privée ou autorisé le bot à publier dans le canal.

La notification d’une vidéo terminée indique les formats, le GPU, la taille et l’économie. Un lot de titres d’une même ISO produit un seul résumé. **Incidents** inclut aussi les vidéos ignorées après leur entrée dans la file d’attente, et prévient lorsqu’un GPU cesse de répondre et lorsqu’il se rétablit. Les notifications sont envoyées en espagnol. Le message de bienvenue et celui de test utilisent la langue de l’interface.

Le message de bienvenue contient le logo de HWEncoderX, qui peut servir de photo du bot dans @BotFather.

## Langues

Le sélecteur situé en haut à droite change la langue de l’interface, des dates et des fiches du catalogue. Le choix est enregistré dans chaque navigateur. Lors de la première visite, l’application utilise la première langue du navigateur qu’elle prend en charge ou, à défaut, l’anglais.

Les langues disponibles sont l’espagnol, l’anglais, l’allemand, le français, l’italien, le portugais, le slovaque et le suédois.

<span id="ce-qui-change-lorsque-vous-sélectionnez-une-langue"></span>

### Ce que change le choix d’une langue

- **Interface.** Les menus et les messages changent. Les noms de fichiers, de règles et de périphériques restent identiques, tout comme certains messages techniques d’outils externes.
- **Vidéos traitées.** Les fiches TMDB s’affichent dans la langue choisie. Si la traduction manque, le titre original ou les données disponibles apparaissent.
- **Nouvelles tâches.** Les fiches sont enregistrées dans la langue du navigateur qui ajoute la tâche. Le mode automatique utilise la langue dans laquelle il a été activé.
- **Fichiers existants.** Les chemins, les NFO et les jaquettes enregistrés ne changent pas.
- **Audio et sous-titres.** Ils dépendent de chaque règle, et non de la langue de l’interface.

## Mettre à jour HWEncoderX

La mise à jour remplace l’application et conserve la configuration, la file d’attente, les comptes et les vidéos. Elle arrête le conteneur : cliquez d’abord sur **Mettre la file d’attente en pause** et attendez la fin des vidéos en cours. Ensuite, **Reprendre la file d’attente** poursuit avec le reste. Pour revenir à une image antérieure, il faut restaurer la sauvegarde de `/config` effectuée avant la mise à jour.

**Avec ProxMenux**

1. Dans **OCI manager Apps (Technology Preview)**, ouvrez **Gérer les applications OCI installées** et choisissez HWEncoderX.
2. Sélectionnez **Mettre à jour l’image avec la configuration enregistrée** et confirmez.

ProxMenux crée une sauvegarde, remplace le système du conteneur et vérifie que l’application démarre. En cas d’échec, il restaure la version précédente. Les mises à jour apparaissent aussi dans ProxMenux Monitor.

**Avec Docker Compose**

Faites une copie de `data/config` et exécutez dans le répertoire du projet :

```bash
docker compose pull
docker compose up -d
```

<span id="passer-à-hwencoderx-40"></span>

### Depuis la version 3

La version 4 est une application différente, avec une interface web et sa propre configuration. Elle s’installe séparément, de sorte que la version 3 reste disponible en cas de retour en arrière.

1. Notez les dossiers qu’utilise la version 3 et conservez son fichier Compose ou sa commande de démarrage. Lorsque la vidéo en cours est terminée, arrêtez le conteneur.
2. Suivez [Préparer le serveur](#préparer-le-serveur) dans un nouveau répertoire. Utilisez les mêmes originaux et un dossier de sortie situé hors de l’entrée. Si la version 3 enregistrait les fichiers `_HEVC` à côté des originaux, déplacez-les hors de l’entrée pour qu’ils ne soient pas traités de nouveau.
3. Recréez les règles dans **Profil de conversion** et configurez Telegram dans **Paramètres**. Testez une vidéo avant d’activer le **Mode automatique**.

Pour revenir à la version 3, arrêtez le conteneur de la version 4 et démarrez l’ancien. Pour rester en version 3, fixez l’image `macrimi/hwencoderx:3.0`.

### Depuis une image 4.0 antérieure

Procédez comme pour toute autre version. Si l’installation utilise la variable `HWENCODERX_TOKEN`, remplacez-la d’abord par `HWENCODERX_ADMIN_PASSWORD` avec un mot de passe d’au moins 8 caractères. Les comptes de `/config/admins.json` sont conservés.

## Dépannage

Les erreurs se consultent dans **Activité → Incidents**. **Voir les détails** affiche le message complet lorsqu’il est long.

### Accès et dossiers

| Message ou symptôme | Solution |
| --- | --- |
| Nom d’utilisateur ou mot de passe incorrect | Lors de la première installation, utilisez `admin` et le mot de passe initial. Si des comptes existent dans `/config`, le mot de passe initial n’a aucun effet. |
| Trop de tentatives. Patientez avant de réessayer | Attendez de 1 à 15 minutes, selon le nombre de tentatives. |
| Le mot de passe est correct, mais la page de connexion revient | Avec `HWENCODERX_SECURE_COOKIES=1`, la connexion n’est possible qu’en HTTPS. |
| Le dossier d’entrée n’est pas disponible, ou apparaît vide | Vérifiez le montage du NAS et les [droits d’accès](#droits-daccès-aux-dossiers). Cliquez ensuite sur **Actualiser**. |
| Fichier récent : attendez au moins 30 secondes après la dernière écriture | Le fichier est en cours de copie. Attendez la fin de l’opération. |
| Analyse impossible | Vérifiez que le fichier peut être lu par un lecteur vidéo et que l’application y a accès. L’analyse est relancée lorsque le fichier change ou une heure après l’échec. Cliquez alors sur **Actualiser** dans **Fichiers**. |

### La file d’attente patiente

| Message | Solution |
| --- | --- |
| Le dossier d’entrée est vide ou n’est pas disponible | Vérifiez le montage du NAS et les [droits d’accès](#droits-daccès-aux-dossiers). La file d’attente reprend d’elle-même lorsque les originaux sont de nouveau visibles dans le dossier. |
| Le dossier de sortie n’est pas disponible | Vérifiez le montage de la sortie. La file d’attente reprend d’elle-même lorsque le dossier répond. |
| Espace insuffisant dans le dossier de sortie | Libérez de l’[espace](#espace-libre). Le message indique la quantité nécessaire. |
| Espace libre insuffisant pour l’analyse perceptuelle | Libérez de l’espace sur le disque du conteneur ou agrandissez-le. |
| Tous les GPU sont réservés, ou ceux compatibles avec la tâche le sont | Activez l’interrupteur d’une carte dans **Accélération GPU**. Pour en utiliser une autre, modifiez **GPU de traitement** dans la règle et [remettez la vidéo en file d’attente](#règles-de-conversion). |
| Les GPU choisis pour la tâche ne sont pas détectés | La carte indiquée dans la règle n’est pas dans le conteneur. [Attribuez-la](#ajouter-ou-retirer-des-cartes), ou choisissez-en une autre dans la règle et [remettez la vidéo en file d’attente](#règles-de-conversion). |
| Le GPU ne répond pas. Une vérification a lieu toutes les quelques minutes | S’il ne se rétablit pas, vérifiez le pilote sur le serveur et redémarrez le conteneur. |
| Le GPU n’a pas assez de mémoire libre pour la tâche | Une autre application occupe la mémoire de la carte. La tâche commence lorsqu’elle se libère. |

### Conversions en erreur

| Message | Solution |
| --- | --- |
| Un GPU compatible est nécessaire pour traiter les vidéos | Vérifiez que la carte est attribuée au conteneur et utilisez **Vérifier les GPU**. |
| Aucun GPU ne réussit le test de la chaîne vidéo complète | La carte n’accepte pas cette combinaison de format, de filtres et de codec. Essayez un autre codec de sortie ou désactivez les filtres. |
| Aucune piste audio ne correspond aux langues sélectionnées | Ajoutez dans la règle l’une des langues du fichier. |
| MKV ne prend pas en charge les sous-titres de la piste… | Excluez cette langue de sous-titres dans la règle. |
| MP4 : la piste audio… n’est pas autorisée | Choisissez **MKV** comme conteneur. |
| L’original a changé depuis son ajout à la file d’attente | Ajoutez de nouveau le fichier lorsqu’il ne change plus. |
| La vidéo de sortie est incomplète | Vérifiez que l’original se lit jusqu’à la fin et réessayez. |
| La sortie existe déjà. Elle ne sera pas remplacée | Un autre fichier porte ce nom dans la sortie. Déplacez-le ou renommez-le. |
| La tâche a besoin de … libres et le dossier de sortie dispose de … au total | Utilisez un disque plus grand pour `/output`. |
| Conserver le HDR nécessite HEVC/H.265, 10 bits ou MKV | Ajustez le format de sortie selon [HDR et Dolby Vision](#hdr-et-dolby-vision). |
| L’image est chiffrée | Utilisez une ISO non chiffrée. |
| Un titre sélectionné utilise un codec désactivé pour les ISO | Cochez ce codec d’entrée dans la règle qui accepte les ISO. |
| Interrompu par le redémarrage ; vous pouvez réessayer | Utilisez **Relancer les échecs**. |

### Catalogue

| Symptôme | Solution |
| --- | --- |
| Un film reste en attente d’identification | Confirmez le titre et l’année dans **Vidéos traitées**. Pour une série, confirmez aussi la saison et l’épisode. |
| La fiche apparaît dans une autre langue | Attendez le chargement de la traduction. TMDB peut ne pas en avoir. |

## En savoir plus

- [Mode perceptuel](modo-perceptual.md) : distance, limites et mesures.
- [Validation des GPU](validacion-perfiles-gpu.md) : résultats avec trois cartes.
- [Référence technique](https://github.com/MacRimi/HWEncoderX/blob/main/TECHNICAL.md) (en anglais) : variables, déploiement et développement.
