# PS5 Fedora - Download Manager — Documentation

Cette documentation complète la présentation du [README](../../README.md).
Elle est en français ; la version anglaise est dans
[docs/en/guide.md](../en/guide.md).

Version de l'application : **0.0.16**.

## 1. Présentation

**PS5 Fedora - Download Manager** est le gestionnaire de téléchargements de
PS5 Fedora pour le bureau Fedora (GTK 4 / Libadwaita). Il repose sur la base
commune PS5 Fedora : interface, Accueil à trois onglets, terminal, mises à
jour, 13 langues, contrôle web, désinstallation et paquets.

L'application ajoute ses propres pages et réglages : **Téléchargements**,
**Historique**, dossier de destination, téléchargements simultanés, limite de
vitesse, reprise automatique et notifications.

## 2. Installation

### 2.1 En une ligne (recommandé)

Dans un terminal Fedora :

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Download-Manager/main/install.sh | bash
```

Puis lance l'application :

```bash
ps5-download-manager
```

Ou depuis le menu des applications : **PS5 Fedora - Download Manager**.

Ce que fait l'installateur :

- il copie l'application dans `~/.local/share/ps5-download-manager` ;
- il crée le lien `~/.local/bin/ps5-download-manager` ;
- il ajoute l'entrée du menu (`~/.local/share/applications`) et les icônes ;
- il installe les paquets manquants (Python 3, PyGObject, GTK 4, Libadwaita,
  libtorrent, yt-dlp, ffmpeg, megatools) avec `dnf` après **une seule**
  demande de mot de passe administrateur graphique (`pkexec`). Rien à
  chercher.

Seuls les fichiers de l'application sont copiés : le code, les langues, les
icônes, la page web, la version et la licence. Jamais la documentation.

### 2.2 Avec les paquets

- **RPM** : `ps5-download-manager-<version>.rpm` (ou `-latest.rpm`) dans les
  releases GitHub. Installation :
  `sudo dnf install ./ps5-download-manager-0.0.16-1.fc41.noarch.rpm`.
- **AppImage légère** : `ps5-download-manager-<version>-x86_64.AppImage`.
  Rends-la exécutable et lance-la. Elle contient l'application et utilise
  Python 3 et GTK 4 du système ; si un paquet manque, l'application l'installe.
  Si FUSE n'est pas installé, lance-la avec `--appimage-extract-and-run`.
- **Archive** : `ps5-download-manager-<version>.tar.gz` avec `install.sh` à
  l'intérieur : `./install.sh` depuis le dossier décompressé.

### 2.3 Options de l'installateur

```text
--source DIR   installe depuis un dossier app/ donné
--uninstall    supprime l'application (garde les réglages)
--no-deps      n'installe aucun paquet système
-h, --help     affiche l'aide
```

## 3. Premier lancement

1. La fenêtre s'ouvre sur **Accueil → Informations**.
2. Au **premier lancement seulement**, une popup bilingue (français /
   anglais) demande la langue de l'application. Choisis une langue, puis
   clique sur **Continuer · Continue**.
   Si tu fermes la popup sans choisir, l'application prend la langue du
   système si elle existe, sinon l'anglais.
3. La langue se change ensuite dans **Accueil → Réglages → Langue**.
4. La page de contrôle web démarre automatiquement sur le port **8787**.

## 4. Interface

### 4.1 En-tête

- **Au centre** : l'icône et le titre de l'application.
- **À droite** : la version (`v0.0.16`), le bouton de mise à jour (icône de
  flèche), l'icône du terminal.

### 4.2 Barre latérale

Le premier élément est toujours **Accueil**. Viennent ensuite les pages de
l'application : **Téléchargements** et **Historique**.

### 4.3 Accueil : trois onglets

- **Informations** : version, mode d'installation, langue, licence, adresse de
  la page web, accès web, notes de version, dépôt GitHub, désinstallation.
- **Mises à jour** : version installée, dernière version, état, boutons
  « Vérifier les mises à jour » et « Installer la mise à jour », réglages de
  mise à jour.
- **Réglages** : apparence, langue, application (démarrage, dossier de
  destination, téléchargements simultanés, limite de vitesse, reprise
  automatique, notifications), contrôle web, compte.

### 4.4 Terminal

Clique sur l'icône terminal en haut à droite : la page **Terminal** s'ouvre en
plein écran, avec une flèche de retour. En haut, le journal coloré des commandes
et des téléchargements en direct ; en bas, un champ pour taper une commande
(flèches haut/bas pour l'historique). Boutons : arrêter, copier, effacer. Les
commandes tapées sur la page web s'affichent aussi dans ce terminal.

### 4.5 Barre de progression

En bas de la fenêtre, une barre suit les téléchargements et les tâches. Elle
apparaît quand une tâche tourne et reste visible même si le terminal est fermé.

### 4.6 Notes de version

Elles s'ouvrent **en plein écran dans l'application** (Accueil → Informations →
Notes de version, ou onglet Mises à jour). La flèche de retour revient à la
page précédente.

## 5. Langues

Langues fournies : anglais (langue principale), français, espagnol, allemand,
italien, portugais du Brésil, espagnol d'Argentine, russe, chinois simplifié,
japonais, arabe, turc, arabe du Maroc.

- Un fichier par langue dans `app/langs/<code>.json`.
- Une clé absente est lue en anglais.
- L'arabe s'affiche de droite à gauche (fenêtre et page web).
- Le changement de langue dans les Réglages s'applique tout de suite, dans la
  fenêtre et sur la page web.
- La documentation (README, CHANGELOG, ce guide) existe seulement en français
  et en anglais.

## 6. Mises à jour

- Au démarrage, si « Vérifier les mises à jour » est coché, l'application
  vérifie GitHub Releases (repli : `app/version.txt` de la branche `main`).
- Si une version plus récente existe et que « Installer automatiquement » est
  coché : téléchargement, installation, redémarrage sur la nouvelle version.
- Le bouton en haut à droite lance la vérification (ou l'installation si une
  version est disponible).
- Modes couverts : installation `~/.local` (archive), RPM (`dnf`), AppImage
  (remplacement du fichier).
- Les réglages de l'utilisateur sont toujours conservés.

## 7. Contrôle web

- Adresse : `http://<ip-du-pc>:8787/` (l'adresse exacte est dans **Accueil →
  Informations → Adresse de la page web**).
- Actif au premier lancement, sans mot de passe.
- Le port se change dans **Réglages → Contrôle web → Port web**. Chaque app a
  son port : Base 8780, System Manager 8781, Gaming Center 8782, Waydroid 8783,
  Desktop Themer 8784, Web-Server-Manager 8785, First-Run Assistant 8786,
  Download Manager 8787.
- **Accès réseau** : « Réseau local » (défaut) ou « Cet ordinateur seulement ».
- **Compte facultatif** : Réglages → Compte (ou page web → Compte). Crée un
  nom d'utilisateur et un mot de passe pour protéger l'accès. Le mot de passe
  est stocké haché (PBKDF2-SHA256, 200 000 tours). Ensuite, la page demande la
  connexion ; « Retirer le mot de passe » remet l'accès libre.
- La page web a un style tableau de bord (type Synology / macOS), utilisable
  sur tablette : tableau de bord (vue d'ensemble, actions rapides, transferts
  en cours, historique récent), réglages, téléchargements, FTP, torrents,
  terminal, mises à jour, compte, application (dont désinstallation).
- Chaque changement fait sur la page web s'applique tout de suite dans la
  fenêtre, et l'inverse aussi.
- La page fonctionne seulement tant que l'application est ouverte.
- Si le port est bloqué par le pare-feu Fedora, ouvre-le par exemple avec :
  `sudo firewall-cmd --add-port=8787/tcp --permanent && sudo firewall-cmd --reload`.

## 8. Téléchargements

### 8.1 Page Téléchargements

Ajoute une adresse `http://`, `https://`, `ftp://` ou une page vidéo (bouton
**Ajouter une URL**). Chaque ligne montre une icône de type, le nom et le
type, la taille, l'état avec une barre de progression, la vitesse, le temps
restant et la date d'ajout. Barre d'outils : Ajouter une URL, Démarrer la
file, Arrêter la file, Tout arrêter, Ouvrir le dossier, Réglages.

- **Retirer** enlève la ligne de la liste et **garde le fichier** dans le
dossier de téléchargements.
- **Supprimer** efface le fichier du disque après confirmation.
- « Vider la liste des terminés » ne supprime aucun fichier.
- Coche des lignes pour agir sur plusieurs téléchargements à la fois.

- Les fichiers vont dans `~/Downloads/ps5-download-manager/` par défaut, ou
  dans le dossier choisi dans **Réglages → Application → Dossier de
  destination**.
- Un fichier en cours est écrit en `.part` puis renommé à la fin : jamais de
  fichier incomplet.
- Plusieurs téléchargements peuvent tourner en même temps (1 à 5, défaut 2).
- La limite de vitesse (Ko/s) s'applique à chaque téléchargement ; 0 = illimité.
- À la fin d'un téléchargement, une notification de bureau s'affiche (si
  l'option est cochée).
- Si « Reprise automatique » est coché, les téléchargements non terminés
  reprennent au prochain démarrage de l'application.

### 8.2 Page Historique

Liste les téléchargements terminés : nom, date, taille, dossier. Le bouton
dossier ouvre le dossier du fichier. Le bouton **Effacer l'historique** en
haut de la page (ou la corbeille de la barre du haut) vide la liste après
confirmation ; les fichiers restent sur le disque. L'historique est conservé
dans `~/.local/state/ps5-download-manager/downloads.json` (100 entrées au
maximum).

### 8.3 Actions (fenêtre web)

La page web n'a pas d'onglet Actions : chaque action est à sa place.

- **Tableau de bord** : indicateurs (téléchargements actifs, torrents,
  vitesse totale, historique), actions rapides (Démarrer la file, Arrêter la
  file, Tout arrêter, Ouvrir le dossier, Retirer les terminés de la liste,
  Effacer l'historique), état des outils (yt-dlp, ffmpeg, libtorrent, FTP),
  transferts en cours et historique récent.
- **Téléchargements** et **Torrents** : leurs barres d'outils (ajouter,
  démarrer, arrêter, ouvrir le dossier, réglages, retirer, supprimer).
- **Mises à jour** : vérifier et installer la mise à jour.
- **Outils** : quand yt-dlp, ffmpeg ou libtorrent manque, le tableau de bord
  affiche **Installer les outils manquants**. Un clic lance l'installation
  (une seule demande de mot de passe) et le moteur de torrents démarre sans
  redémarrage.
- **Thème de la page web** : le bouton 🎨 de la barre du haut change la
  couleur (bleu, violet, vert, orange, rouge, rose) et l'apparence (système,
  clair, sombre) de la page web seulement. Le choix est gardé dans le
  navigateur, pas dans les réglages de l'application.

Les fenêtres Téléchargements, Torrents et FTP prennent toute la largeur
disponible ; la vue FTP en deux volets partage la largeur en parts égales.

## 9. Réglages

| Réglage | Effet |
| --- | --- |
| Thème | Clair, sombre ou système |
| Couleur d'accentuation | Système ou bleu, bleu-vert, vert, jaune, orange, rouge, rose, violet |
| Animations | Transitions de la fenêtre |
| Densité | Confortable ou compacte |
| Langue | Langue de l'interface et de la page web |
| Vérifier les mises à jour | Au démarrage ; installe aussi la mise à jour |
| Installer automatiquement | Sans question |
| Redémarrer après une mise à jour | Rouvre l'app sur la nouvelle version |
| Lancer au démarrage | Crée `~/.config/autostart/ps5-download-manager.desktop` (désactivé par défaut) |
| Dossier de destination | Vide = `~/Downloads/ps5-download-manager/` |
| Téléchargements simultanés | 1 à 5 fichiers en même temps (défaut 2) |
| Limite de vitesse | En Ko/s ; 0 = illimité |
| Reprise automatique | Reprend les téléchargements non terminés au démarrage |
| Notifications | Notification de bureau à la fin d'un téléchargement |
| Contrôle web | Active / désactive la page web |
| Accès réseau | Réseau local ou cet ordinateur seulement |
| Port web | 1024 à 65535 (défaut 8787) ; le serveur redémarre sur le nouveau port |
| Compte | Nom + mot de passe facultatifs |

Les réglages sont dans `~/.config/ps5-download-manager/config.json`.

## 10. Désinstallation

- Depuis l'application : **Accueil → Informations → Désinstaller l'application**
  (confirmation demandée, l'app se ferme ensuite).
- En ligne de commande :
  `curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Download-Manager/main/install.sh | bash -s -- --uninstall`
- Ou : `~/.local/share/ps5-download-manager/install.sh --uninstall`.

Les fichiers de l'application sont supprimés. Les réglages
(`~/.config/ps5-download-manager`), l'historique et les téléchargements
(`~/Downloads/ps5-download-manager`) sont conservés.

## 11. Version

- L'application a commencé en **0.0.1** et reste en `0.0.x`.
- Seul l'auteur décide du passage à `0.1.0`, `0.2.0`…
- La version est dans `app/version.txt` (source unique). Le tag de release est
  `v0.0.1`, `v0.1.0`, etc.

## 12. En cas de problème

- **L'app ne démarre pas** : lance `ps5-download-manager --deps` pour voir les
  paquets manquants, puis `ps5-download-manager --install-deps` pour les
  installer.
- **Page web inaccessible** : vérifie le port dans Accueil → Informations,
  choisis « Réseau local », et ouvre le port dans le pare-feu.
- **Téléchargement en erreur** : l'erreur s'affiche sur la ligne ; corrige
  l'adresse ou la connexion, puis clique sur reprendre.
- **Mise à jour impossible** : vérifie la connexion Internet ; les journaux
  sont dans le terminal.
- **Développement** : `python3 app/ps5-download-manager --page downloads`
  depuis le dépôt. `PS5DL_LANG=fr` force la langue ; `PS5DL_SKIP_DEPS=1`
  saute la vérification des dépendances.

## 13. Licence

GPL-3.0-or-later. Voir [LICENSE](../../LICENSE).

## Gestionnaire complet : tableau, FTP, torrents, vidéo et hébergeurs

### Tableau des téléchargements

La page **Téléchargements** affiche un tableau : icône, nom, état, barre de
progression avec taille reçue / totale, vitesse et boutons **Démarrer**
(▶), **Arrêter** (⏸ / ⏹) et **Effacer** (🗑). En haut, un panneau résume la
vitesse totale, les téléchargements actifs, les terminés, les données reçues
et la taille restante. Le sélecteur de type permet de forcer une vidéo
(meilleure, 1080p, 720p, 480p) ou un audio (MP3, FLAC) ; en « Automatique »,
l'application reconnaît seule une vidéo, une adresse FTP ou une page
d'hébergeur.

### FTP

Le nouvel onglet **FTP** est présent à l'identique dans la fenêtre de
l'application et dans la page web : même écran des serveurs, même explorateur,
mêmes menus d'actions.

L'onglet **FTP** fonctionne en deux temps.

**1. Les serveurs.** Une grille de **tuiles** (ou une **liste**, au choix avec
le sélecteur ▦ / ☰, mémorisé par le navigateur), une recherche, et un bouton
**Nouveau site**. Chaque serveur a une icône (emoji par défaut ou
personnalisée) et une couleur d'accent. La fenêtre d'ajout / modification
demande un nom, le serveur, le port, l'utilisateur, le mot de passe, le
chiffrement FTPS, le mode passif, le dossier distant de départ, l'icône et la
couleur ; retrouve aussi **Tester la connexion**. Un clic droit sur une tuile
(ou le bouton ⋯) ouvre le menu : **Connecter**, **Tester la connexion**,
**Modifier**, **Dupliquer**, **Copier l'adresse**, **Supprimer**. Un
double-clic sur un serveur se connecte directement.

**2. L'explorateur.** Après **Connecter**, la page montre les dossiers
**locaux** à gauche et les **distants** à droite, avec un fil d'Ariane
cliquable dans chaque volet :

- chaque ligne a une icône selon le type de fichier, sa taille, sa date et
  son code de permissions, et un bouton **⋮** qui ouvre le menu d'actions ;
- un **clic droit** sur un fichier ou dossier (ou sur le vide du dossier)
  ouvre le même menu animé : **Ouvrir**, **Télécharger** / **Envoyer**,
  **Nouveau dossier**, **Actualiser**, **Renommer**, **Permissions (chmod)**,
  **Copier le chemin**, **Ouvrir dans le gestionnaire de fichiers** (local),
  **Supprimer** ;
- **Permissions (chmod)** : cases Lecture / Écriture / Exécution pour
  Propriétaire, Groupe et Autres, ou code octal direct, avec les préréglages
  644, 755, 600, 700, 775, 777. En distant, la commande `SITE CHMOD` est
  envoyée au serveur (si celui-ci la refuse, un message clair s'affiche) ;
- **Envoyer** (⤴) envoie le fichier ou le dossier local sélectionné dans le
  dossier distant affiché ; **Télécharger** (⤵) ajoute le fichier distant au
  gestionnaire de téléchargements ;
- **Supprimer** demande confirmation ; pour un dossier, tout son contenu
  part avec lui ;
- raccourcis clavier : **Entrée** ouvre le dossier sélectionné, **F2** le
  renomme, **Suppr** le supprime, **Échap** ferme le menu ou la fenêtre.

L'icône ← en haut à gauche ramène à la liste des serveurs.

Les mots de passe sont enregistrés dans
`~/.local/state/ps5-download-manager/ftp_sites.json` (permissions 600) et ne
sont jamais renvoyés à la page web. Les adresses `ftp://` directes restent
acceptées dans le champ d'ajout des téléchargements.

### Dépôts Git

L'onglet **Dépôts Git** existe dans la fenêtre de l'application (barre
latérale) et dans la page web. Il suit les releases de dépôts **GitHub**,
**GitLab**, **Gitea** et **Forgejo**, y compris sur un serveur auto-hébergé
(Gitea, Forgejo, GitLab, GitHub Enterprise) : saisis l'adresse complète
(`https://github.com/proprietaire/depot`, `git@…:…` ou `hote/groupe/depot`),
le serveur est détecté automatiquement — choisis-le à la main et indique
l'hôte pour un serveur inconnu.

- **Ajouter / modifier un dépôt** : adresse, serveur, hôte, nom affiché,
  description, **icône** (emoji) et **couleur** personnalisables, catégorie,
  favori. Chaque dépôt affiche la **pastille de son serveur** (🐙 GitHub,
  🦊 GitLab, 🍵 Gitea, 🛠️ Forgejo) sur son icône.
- **Actions** (menu ⋯, clic droit ou touche Entrée / Échap) : Releases,
  Actualiser, Ouvrir sur le serveur, Copier le lien, Copier la commande
  `git clone`, Ajouter / retirer des favoris, **Déplacer vers** (sous-menu des
  catégories), Modifier, Dupliquer, Supprimer (après confirmation).
- **Fiche dépôt** (double-clic sur un dépôt ou « Détails » dans le menu) :
  page pleine avec bouton retour, description complète, commande
  `git clone` avec bouton copier, notes de la dernière release, **README**
  rendu en Markdown (titres, listes, tableaux, code, liens cliquables,
  images et badges) avec aperçu et bouton **Lire le README** pour la page
  pleine, et boutons Releases, Actualiser, Modifier et Supprimer. La page
  du serveur s'ouvre par **Ouvrir sur le serveur**. La webui propose la
  même fiche et le même rendu (clic sur le nom, double-clic, touche Entrée
  ou « Détails »).
- **Releases et assets** : la fenêtre des releases montre le tag, le nom, la
  date, le badge « Dernière », « Pré-version », les notes et la liste des
  assets (taille, nombre de téléchargements). **Télécharger** ajoute l'asset
  choisi au gestionnaire de téléchargements ; **📋** copie son lien ; ⟳
  recharge les releases depuis le serveur.
- **Catégories et sous-catégories** : bouton **Gérer les catégories** ou ＋
  dans la barre latérale. Arbre illimité, nom, icône, couleur, catégorie
  parente. Supprimer une catégorie remonte ses dépôts et sous-catégories dans
  la catégorie parente. Les doublons de nom et les cycles sont refusés. Le
  filtre d'une catégorie inclut ses sous-catégories ; « Tous », « Favoris » et
  « Sans catégorie » sont toujours disponibles.
- **Vues** : **tuiles**, **liste** compacte et **tableau** (Dépôt, Serveur,
  Catégorie, Dernière release, Assets, Actions). La page web mémorise la vue
  choisie. Recherche (nom, chemin, description, catégorie, serveur, langage,
  dernier tag) et filtre par serveur.
- **Jetons d'accès** : bouton **Jetons**. Un jeton par serveur et par hôte
  (hôte vide = tous les hôtes du serveur) lève les limites de requêtes (60
  requêtes/heure sans jeton sur GitHub) et donne accès aux dépôts privés.
  Ajout, modification sans ressaisir le jeton (vide = garder), **Tester le
  jeton** (connexion réelle : « Jeton valide : identifiant » ou message
  d'erreur), suppression. Le jeton est affiché masqué (`••••1234`), stocké
  localement dans `~/.local/state/ps5-download-manager/git_repos.json`
  (permissions 600) et n'est **jamais renvoyé** à la page web.
- **Actualiser** un dépôt ou **Tout actualiser** recharge les releases ; en
  cas d'échec réseau, le dernier cache est conservé et le message explique la
  cause (401 jeton refusé, 403 accès interdit, 404 dépôt introuvable,
  limite de requêtes atteinte…).
- Raccourcis : **Entrée** ouvre les releases du dépôt sélectionné, **Échap**
  ferme menu ou fenêtre. Le tableau de bord affiche le nombre de dépôts et un
  bouton rapide vers la page.

### Torrents

L'onglet **Torrents** accepte un lien `magnet:?xt=…` ou un fichier `.torrent`
(bouton **Ajouter un torrent**). Le tableau montre une icône, le nom, la
taille, l'état avec une barre de progression, la vitesse, le temps restant et
la date d'ajout. **Retirer** enlève le torrent de la liste et garde les
fichiers ; **Supprimer** efface les fichiers du disque après confirmation. Le
moteur est **libtorrent**, installé automatiquement (`sudo dnf install
rb_libtorrent-python3`) ; sans lui, la page indique la commande à lancer. Les
torrents sont relancés au démarrage suivant.

### Vidéo et streaming

Colle une adresse YouTube ou d'un autre site géré par yt-dlp, puis choisis le
type dans le sélecteur (Vidéo, 1080p, 720p, 480p, Audio MP3, Audio FLAC), ou
laisse « Automatique » : l'application reconnaît le site. Les formats et la
conversion passent par **ffmpeg** :

```bash
sudo dnf install yt-dlp ffmpeg
```

Les réglages **Vidéo / Streaming** fixent la qualité par défaut, le format
audio (MP3, FLAC, M4A) et la conversion en MP4.

### Hébergeurs de fichiers

Les pages de partage suivantes sont résolues automatiquement avant le
téléchargement :

| Site | Méthode |
| --- | --- |
| gofile.io | API Gofile (compte invité, ou jeton Premium dans Réglages → HTTP) |
| mediafire.com | bouton de téléchargement de la page |
| akirabox.com | API publique `/api/files` |
| vikingfile.com | lien direct de la page `/f/…` |
| mega.nz | commande `megadl` (paquet `megatools`) |

```bash
sudo dnf install megatools
```

### Réglages par catégorie

Les réglages sont séparés en sections : **Application** (dossier, simultanés,
limite de vitesse, reprise, notifications), **HTTP** (profil User-Agent
parmi Chrome, Firefox, Edge, Safari, Opera, Brave, Vivaldi, Chrome Android
et Safari iOS, nouveaux essais, jeton Gofile), **FTP** (mode passif, délai), **Torrents** (port,
partage, pairs), **Vidéo / Streaming** (qualité, audio, MP4) et **Contrôle
web**. Chaque catégorie apparaît dans la fenêtre et dans la page web.
