# Notes de version

<!--
Règle : l'application commence en 0.0.1 et reste en 0.0.x.
Seul l'auteur décide du passage à 0.1.0, 0.2.0…
La version est dans app/version.txt (source unique).
-->

## 0.0.19 — 26/12/2026

### Navigation : « Voir le README » ne revient plus en arrière

- Un clic réel sur **Voir le README** ouvrait la page puis revenait à la
  liste. Le passage du focus vers la barre latérale sélectionnait la ligne
  « Dépôts Git » et `row-selected` remplaçait toute la pile de navigation.
- La page poussée reste maintenant ouverte ; les autres pages poussées
  (releases, notes de version, terminal) sont protégées aussi.

## 0.0.18 — 26/12/2026

### Rendu Markdown (application GTK)

- **Badges et images SVG** : le SVG est rasterisé en PNG avant affichage.
  Le texte des badges n'est plus décalé ni coupé.
- **Images dans les tableaux** : les captures des tableaux du README
  s'affichent (vignettes 500 px). Les attributs HTML `width` / `height`
  sont respectés (icône 120 px, capture web 820 px).
- **Sélection automatique** : le premier paragraphe n'est plus surligné
  à l'ouverture.
- **Liens avec code en ligne** : la restauration en boucle des fragments
  supprime le balisage Pango invalide (texte coupé ou bloc vide).
- README complet vérifié en GTK 4 réel (kstuff-ng et ce dépôt) jusqu'à
  la dernière section.

## 0.0.17 — 26/12/2026

### Fiche dépôt en page pleine (application)

- **Double-clic** sur un dépôt ou **Détails** dans le menu ⋯ / clic droit :
  la fiche s'ouvre en page pleine, avec le bouton retour de l'en-tête comme
  les releases.
- Contenu : icône, nom, chemin, échantillons serveur / catégorie / langue,
  **description complète**, **commande `git clone`** avec bouton copier,
  **notes de la dernière release** (tag, nom, date, nombre de releases et
  d'assets) et accès à toutes les releases.
- Boutons : **Releases**, **Actualiser**, **Modifier**, **Supprimer**
  (après confirmation, puis retour à la liste) et Ouvrir sur le serveur.

## 0.0.12 — 26/12/2026

### Notes de version : le vrai changelog après mise à jour

- **Cause** : lors d'une mise à jour d'une installation utilisateur, les
  notes de version étaient cherchées dans `app/` de l'archive, alors
  qu'elles sont à sa racine. Le fichier installé restait celui de la
  première installation, d'où un ancien changelog affiché.
- **Correction** : l'archive contient maintenant `CHANGELOG.md`,
  `CHANGELOG_en.md` et `LICENSE` aussi dans `app/`. Les versions déjà
  installées (dont la 0.0.11) les copient donc au moment de la mise à jour
  vers la 0.0.12.
- Le code de mise à jour cherche aussi ces fichiers à la racine de l'archive.

## 0.0.11 — 26/12/2026

### Dépôts Git : interface plus aérée et plus lisible

- **Espace** entre la barre des catégories et la liste des dépôts : marge de
  18 px à gauche du contenu, la barre latérale ne touche plus la séparation.
- **Vue tuiles** : 3 cartes par ligne au maximum, espacement de 14 px,
  cartes plus grandes (280 px minimum) avec icône, nom, chemin, description
  sur 2 lignes, étiquettes serveur/catégorie/langue, résumé de release et
  bouton Releases pleine largeur.
- **Vue liste** : chaque ligne est réorganisée en colonnes lisibles : icône,
  nom, chemin, description, étiquettes, puis une colonne alignée à droite
  pour la dernière release, sa date, le nombre de releases et d'assets, et
  enfin les boutons Releases, Modifier et le menu. Marges et espacements
  augmentés, textes longs coupés avec info-bulle.
- **Vue tableau** : marges et espacements des lignes augmentés, colonnes
  élargies, erreurs coupées avec info-bulle.
- **Barre latérale** : boutons de catégories plus hauts et arrondis.

## 0.0.10 — 26/12/2026

### Vue tableau Git : hauteur des lignes

- La vue tableau n'utilise plus de volet défilant interne : la page défile
  déjà. Les lignes reprennent leur hauteur normale et le tableau occupe
  toute la largeur de la fenêtre.

## 0.0.9 — 26/12/2026

### Corrections Git et confort de lecture

- **Vue tableau (application)** : la barre latérale garde une largeur fixe et
  le tableau occupe toute la largeur restante. Les colonnes sont ajustées et
  les textes trop longs sont coupés avec une info-bulle. Le tableau ne se
  tasse plus dans un coin de la page.
- **Releases d'un dépôt** : elles s'ouvrent maintenant dans une **page
  pleine** avec le bouton retour de l'en-tête (comme le journal des versions)
  au lieu d'une fenêtre. Le bouton Actualiser reste disponible dans
  l'en-tête.
- **Double lancement** : après une mise à jour, un lancement en double dans
  les 12 secondes qui suivent le démarrage est ignoré. La fenêtre ne
  s'ouvre plus deux fois, même quand une ancienne version relance
  l'application deux fois.

## 0.0.8 — 26/12/2026

### Dépôts Git : nouveau menu dans l'application et la page web

- **Menu Git** dans la barre latérale de l'application GTK **et** dans la
  page web : chaque dépôt porte son **icône personnalisable** (emoji) et une
  **pastille du serveur** (🐙 GitHub, 🦊 GitLab, 🍵 Gitea, 🛠️ Forgejo).
- **Dépôts GitHub, GitLab, Gitea et Forgejo** (détection automatique par
  l'adresse, hôtes auto-hébergés acceptés : Gitea, Forgejo, GitLab, GitHub
  Enterprise). Dépôts **entièrement modifiables** : adresse, serveur, hôte,
  nom, description, icône, couleur, catégorie, favori ; **dupliquer**,
  **supprimer** (après confirmation), **déplacer** de catégorie (sous-menu
  « Déplacer vers »), copier le lien ou la commande `git clone`, ouvrir sur
  le serveur, actualiser un dépôt ou **tout actualiser**.
- **Releases et assets** : fenêtre des releases (notes, date, badge
  « Dernière », pré-version), **téléchargement de l'asset choisi** via le
  gestionnaire de téléchargements (le jeton du serveur est transmis au
  téléchargement pour les dépôts privés), copie du lien d'un asset, cache
  local des releases conservé si le réseau échoue (message clair : 401, 403,
  limite de requêtes…).
- **Catégories et sous-catégories** : arbre illimité, icône et couleur,
  création, modification, suppression (les dépôts et sous-catégories
  remontent dans la catégorie parente), filtre par catégorie qui inclut les
  sous-catégories, déplacement guidé par sous-menu, garde-fous (doublons,
  cycles interdits).
- **Trois vues** : tuiles, liste compacte et tableau (mémorisé dans la page
  web), **recherche**, filtre par **serveur**, favoris, « Sans catégorie ».
- **Jetons d'accès par serveur et par hôte** : ajout, modification (garder le
  jeton existant), **test** (connexion réelle au serveur), suppression,
  affichage masqué (`••••1234`), stockage local en permissions 600
  (`~/.local/state/ps5-download-manager/git_repos.json`), jamais renvoyé à la
  page web. Un jeton lève les limites de requêtes et ouvre les dépôts privés.
- Interface : barre latérale de catégories, menus popup avec sous-menus
  (clic droit, touche Entrée / Échap), fenêtres animées, mode sombre, RTL,
  mobile ; tableau de bord avec la ligne **Dépôts Git** et un bouton rapide.
- 13 langues complétées (nouvelles clés `git.*`, `nav.git`).

### Correction : double lancement après une mise à jour

- La mise à jour automatique relançait l'application **deux fois** : la
  demande de redémarrage était traitée à la fois par l'application et par la
  fenêtre principale. Un seul redémarrage est maintenant demandé et
  `restart_app()` est idempotent (un double appel ne relance qu'une fois).
- L'option « relancer automatiquement » est respectée : désactivée, un
  message demande simplement de relancer l'application à la main.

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
