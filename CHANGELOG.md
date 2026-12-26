# Notes de version

<!--
Règle : l'application commence en 0.0.1 et reste en 0.0.x.
Seul l'auteur décide du passage à 0.1.0, 0.2.0…
La version est dans app/version.txt (source unique).
-->

## 0.0.7 — 26/12/2026

### FTP : la même nouvelle interface dans la fenêtre de l'application

- La page **FTP** de la fenêtre GTK est refaite comme la page web :
  - **serveurs en tuiles ou en liste**, recherche, icône personnalisable
    (emoji) et couleur d'accent, bouton **Connecter**, menu ⋯ et **clic
    droit** (Connecter, Tester la connexion, Modifier, Dupliquer, Copier
    l'adresse, Supprimer) ;
  - **explorateur** local / distant après **Connecter** : fil d'Ariane
    cliquable, icônes par type de fichier, taille, date, permissions, bouton
    ⋯ et **clic droit** sur chaque ligne ou sur le dossier ;
  - **renommer**, **permissions (chmod)** (cases r/w/x, code octal,
    préréglages), **envoyer** et **télécharger** fichiers et dossiers,
    **nouveau dossier**, **supprimer** (dossier complet après confirmation),
    **copier le chemin**, **ouvrir dans le gestionnaire de fichiers** ;
  - fenêtre de site avec icône, couleur et **Tester la connexion**.

## 0.0.6 — 26/12/2026

### FTP repensé en deux étapes

- **Gestionnaire de serveurs** : belles tuiles ou liste compacte (au choix,
  mémorisé), recherche, icône personnalisable (emoji) et couleur d'accent.
  Ajout, modification, test de connexion, duplication, suppression, copie de
  l'adresse ; clic droit ou menu ⋯ animé sur chaque serveur.
- **Explorateur** après **Connecter** : volets local et distant avec fil
  d'Ariane, icônes par type de fichier, taille, date, permissions, bouton ⋮
  et **clic droit** pour toutes les commandes : ouvrir, envoyer, télécharger,
  nouveau dossier, actualiser, renommer, **permissions (chmod)** avec cases
  r/w/x, code octal et préréglages, copier le chemin, ouvrir dans le
  gestionnaire de fichiers, supprimer.
- Envoi et suppression de **dossiers** complets ; création, renommage,
  chmod et suppression côté local aussi.
- Menus popup et fenêtres animés, raccourcis Entrée / F2 / Suppr / Échap.
- Correction : les erreurs réseau FTP s'affichent avec un message lisible
  (avant : erreur interne sur une connexion refusée).

## 0.0.5 — 26/12/2026

### Correction : paquet libtorrent sur Fedora

- Le paquet Fedora des liaisons Python de libtorrent est
  **`rb_libtorrent-python3`** (et non `python3-libtorrent`, qui n'existe pas).
  L'installation automatique, le bouton **Installer les outils manquants** et
  le message d'aide utilisent maintenant le bon nom.
- Si le paquet Fedora échoue, un dernier essai installe `libtorrent` depuis
  PyPI dans le dossier de l'utilisateur (`pip --user`), sans mot de passe.

## 0.0.4 — 26/12/2026

### Page web : libtorrent et outils

- Le tableau de bord affiche **Installer les outils manquants** quand yt-dlp,
  ffmpeg ou libtorrent manque. Un clic les installe (une seule demande de mot
  de passe), sans relancer l'application.
- Le moteur de torrents charge libtorrent dès qu'il est installé, sans
  redémarrage.
- Si libtorrent ne se charge pas, la raison s'affiche au survol de la ligne.

### Page web : thème

- Bouton 🎨 dans la barre du haut : couleur (bleu, violet, vert, orange,
  rouge, rose) et apparence (système, clair, sombre) de la page web
  uniquement. Le choix est gardé dans le navigateur, sans toucher au thème de
  l'application.

## 0.0.3 — 26/12/2026

### Fenêtre plus large

- Les pages Téléchargements, Torrents et FTP prennent toute la largeur de la
  fenêtre (marge de 24 px). Les pages de texte (Accueil, Historique) restent
  centrées à 980 px.
- FTP : les deux volets (local / distant) se partagent la largeur en parts
  égales à l'ouverture.

### Historique

- Bouton **Effacer l'historique** en haut de la page Historique, avec
  confirmation ; les fichiers restent sur le disque. La corbeille de la barre
  du haut demande aussi confirmation.

### Page web

- Nouveau **tableau de bord** : bandeau d'état (version, mise à jour, compte),
  indicateurs (téléchargements actifs, torrents, vitesse totale, historique),
  actions rapides, état des outils (yt-dlp, ffmpeg, libtorrent, FTP),
  transferts en cours et historique récent.
- L'onglet **Actions** est retiré : les actions sont dans les actions rapides
  du tableau de bord et dans les barres d'outils Téléchargements et Torrents.

### Installation en une fois

- Une seule demande de mot de passe pour tous les paquets manquants
  (interface et outils ensemble).
- Si l'installation groupée échoue, les essais paquet par paquet se font dans
  la même session administrateur, sans redemander le mot de passe.

## 0.0.2 — 26/12/2026

### Installation automatique des outils

- `install.sh` installe aussi `python3-libtorrent`, `yt-dlp`, `ffmpeg` et
  `megatools`, en plus de GTK 4, Libadwaita et PyGObject.
- Si l'installation groupée échoue (par exemple `ffmpeg` sans RPM Fusion),
  chaque paquet est retenté seul : les autres sont installés quand même.
- Au lancement de l'application et après une mise à jour, les outils manquants
  sont installés automatiquement (`pkexec` + `dnf`).
- `--deps` liste les paquets et outils manquants ; `--install-deps` installe
  tout.

### Mise à jour automatique

- Version 0.0.2 : la version 0.0.1 proposera cette mise à jour.
- Sans release GitHub publiée, l'application installe l'archive de la branche
  `main`, puis les outils manquants.

### Pages Téléchargements et Torrents

- Barre d'outils : Ajouter une URL / un torrent, Démarrer la file, Arrêter la
  file, Tout arrêter, Ouvrir le dossier, Réglages.
- Tableau avec cases à cocher, icône par type de fichier, nom et type, taille,
  état avec barre de progression colorée, vitesse, temps restant et date
  d'ajout relative.
- Sélection multiple : reprendre, mettre en pause, retirer de la liste,
  supprimer les fichiers.
- Pied de page : nombre d'éléments et vitesse totale.
- Même présentation dans la fenêtre GTK et dans la page web.

### Retirer ou supprimer

- **Retirer** enlève l'élément de la liste et conserve le fichier téléchargé.
- **Supprimer** efface le fichier du disque après confirmation, puis retire
  l'élément de la liste.
- « Vider la liste des terminés » ne supprime plus aucun fichier.
- Torrents : **Retirer** garde les fichiers, **Supprimer** efface les fichiers
  téléchargés.

## 0.0.1 — 26/12/2026

Première version de **PS5 Fedora - Download Manager**, construite à partir de
la base commune PS5 Fedora.

### Gestionnaire de téléchargements

- Ajout d'une adresse `http://`, `https://` ou `ftp://` avec progression.
- Pause, reprise (HTTP `Range`), annulation, retrait, ouverture du dossier.
- Téléchargements simultanés de 1 à 5 fichiers (2 par défaut).
- Limite de vitesse en Ko/s (0 = illimité).
- Reprise automatique des téléchargements non terminés au démarrage.
- Dossier de destination modifiable dans les Réglages (défaut :
  `~/Downloads/ps5-download-manager/`).
- Notification de bureau à la fin d'un téléchargement.
- Page **Historique** : téléchargements terminés, taille, date, dossier,
  effacement de l'historique.
- Actions : ouvrir le dossier, tout mettre en pause, tout reprendre, vider la
  liste des terminés, effacer l'historique.

### Tableau, statistiques et correction

- **Correction** : le bouton « Ouvrir le dossier » de la fenêtre ouvre le
  dossier configuré (et plus le dossier par défaut). Ouverture plus fiable
  (`Gio.AppInfo` puis `xdg-open`).
- Téléchargements présentés en **tableau** : icône, nom, état, progression,
  taille, vitesse, boutons Démarrer / Arrêter / Effacer.
- **Panneau d'informations** : vitesse totale, actifs, terminés, données
  reçues, taille restante.
- Choix du type à l'ajout : automatique, vidéo (meilleure, 1080p, 720p, 480p),
  audio MP3 ou FLAC.
- **Page web** : tableau des téléchargements, statistiques, choix du type,
  actions groupées, réglages groupés par catégorie.

### FTP

- **Onglet FTP** avec gestionnaire de sites (nom, serveur, port, utilisateur,
  mot de passe, FTPS, mode passif, dossier de départ) ; mots de passe stockés
  dans `~/.local/state/ps5-download-manager/ftp_sites.json` (permissions 600).
- **Vue en deux volets** : dossiers locaux à gauche, dossiers distants à
  droite ; navigation, nouveau dossier, suppression, envoi et téléchargement.
- Les adresses `ftp://` directes passent toujours par le gestionnaire de
  téléchargements.

### Torrents

- **Onglet Torrents** : liens magnet, fichiers `.torrent`, tableau (nom,
  progression, taille, vitesse), pause, reprise, retrait, statistiques.
- Moteur **libtorrent** facultatif (`python3-libtorrent`) ; les torrents sont
  mémorisés et relancés au démarrage.

### Vidéo et streaming

- Téléchargement **YouTube** et sites vidéo via **yt-dlp** (qualité 4K à 360p,
  audio seul MP3 / FLAC / M4A).
- Conversion **MP4** avec **ffmpeg** quand c'est nécessaire.

### Hébergeurs

- Résolution des pages **gofile.io**, **mediafire.com**, **akirabox.com**,
  **vikingfile.com** et **mega.nz** (`megatools`) avant téléchargement.
- Jeton Gofile facultatif dans les réglages HTTP.

### Réglages par catégorie

- Nouvelles sections : **HTTP** (User-Agent, nouveaux essais, jeton Gofile),
  **FTP** (mode passif, délai), **Torrents** (port, partage, pairs), **Vidéo**
  (qualité, format audio, conversion MP4).

### Interface commune (base PS5 Fedora)

- Fenêtre GTK 4 / Libadwaita avec barre latérale (Accueil, Téléchargements,
  Historique), Accueil centré à 3 onglets (Informations, Mises à jour,
  Réglages), terminal en page pleine, notes de version en plein écran, barre
  de progression, thème clair / sombre / système, arabe de droite à gauche.
- 13 langues avec repli anglais et popup bilingue au premier lancement.

### Application

- Mise à jour automatique depuis GitHub Releases (repli sur `version.txt`).
- Installation utilisateur dans `~/.local`, sans mot de passe admin.
- Contrôle web sur le réseau local, port **8787** par défaut, page style
  Synology / macOS, compte facultatif.
- Désinstallation depuis l'application, avec confirmation.

### Paquets et publication

- Installation en une seule ligne, paquet RPM noarch, AppImage légère, archive.
- Workflow GitHub Actions : archive, RPM, AppImage, sommes SHA256, badge de
  version des README, release GitHub.
