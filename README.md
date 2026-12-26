<p align="center">
  <img src="app/icons/ps5-download-manager.png" width="120" alt="PS5 Fedora - Download Manager">
</p>

<h1 align="center">PS5 Fedora - Download Manager</h1>

<p align="center">
  <img alt="version" src="https://img.shields.io/badge/version-0.0.15-blue">
  <img alt="licence" src="https://img.shields.io/badge/licence-GPL--3.0--or--later-green">
  <img alt="Fedora" src="https://img.shields.io/badge/Fedora-41%2B-51A2DA?logo=fedora&logoColor=white">
  <img alt="GTK 4" src="https://img.shields.io/badge/GTK-4-4A90D9?logo=gtk&logoColor=white">
  <img alt="Libadwaita" src="https://img.shields.io/badge/Libadwaita-1-613583">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="RPM" src="https://img.shields.io/badge/RPM-noarch-red">
  <img alt="AppImage" src="https://img.shields.io/badge/AppImage-x86__64-4A90D9">
</p>

<p align="center">
  <a href="README_en.md">English</a> · <a href="docs/fr/guide.md">Documentation complète</a>
</p>

---

## Présentation

**PS5 Fedora - Download Manager** est le gestionnaire de téléchargements de
PS5 Fedora pour le bureau Fedora (GTK 4 / Libadwaita). Il repose sur la base
commune PS5 Fedora : même interface, Accueil à 3 onglets, barre latérale,
terminal en page pleine, notes de version, mises à jour, 13 langues, contrôle
web, désinstallation et paquets.

Fonctions propres à l'application :

- **Téléchargements** : tableau avec icône, progression, taille, vitesse et
  boutons Démarrer / Arrêter / Effacer ; panneau de statistiques (vitesse
  totale, actifs, terminés, reçus, taille restante).
- **Téléchargements simultanés** : de 1 à 5 fichiers en même temps.
- **Limite de vitesse** (Ko/s) et **reprise automatique** des téléchargements
  non terminés au démarrage.
- **Dossier de destination** modifiable dans les Réglages.
- **Notifications** de bureau à la fin d'un téléchargement.
- **Historique** : page dédiée, conservée entre deux lancements.
- **FTP** (fenêtre de l'application **et** page web) : onglet dédié en deux
  temps. D'abord un gestionnaire de serveurs
  en **tuiles** ou en **liste** (recherche, icône et couleur personnalisables,
  connexion, test, modification, duplication, suppression). Une fois connecté,
  un explorateur en deux volets (local / distant) avec fil d'Ariane, menus
  d'actions animés (clic droit ou bouton ⋮ sur chaque ligne), **renommer**,
  **chmod** (cases r/w/x ou code octal), envoyer / télécharger (fichiers et
  dossiers), créer un dossier, supprimer, copier le chemin. Les adresses
  `ftp://` directes marchent toujours.
- **Dépôts Git** (fenêtre de l'application **et** page web) : nouveau menu
  pour ajouter des dépôts **GitHub, GitLab, Gitea et Forgejo** (hôtes
  auto-hébergés acceptés), avec icône personnalisable et pastille du serveur.
  **Releases et assets** : voir les releases, le badge « Dernière », les notes,
  puis **télécharger l'asset de son choix** (jeton transmis aux dépôts privés).
  **Catégories et sous-catégories** (arbre illimité, icône, couleur),
  **trois vues** (tuiles, liste, tableau), recherche, filtre par serveur,
  favoris, « Sans catégorie ». Dépôts **entièrement modifiables** :
  adresse, serveur, hôte, nom, description, icône, couleur, catégorie ;
  dupliquer, supprimer, **déplacer** (sous-menu « Déplacer vers »), copier le
  lien ou `git clone`, ouvrir sur le serveur, actualiser. **Jetons d'accès**
  par serveur et par hôte (ajout, test réel, édition en gardant le jeton,
  suppression, affichage masqué, stockage local en permissions 600).
- **Torrents** : onglet dédié avec tableau, liens magnet et fichiers
  `.torrent` (libtorrent), pause, reprise, retrait.
- **Vidéo et streaming** : YouTube et tous les sites gérés par **yt-dlp**,
  choix de la qualité vidéo (4K à 360p) et de l'audio (MP3, FLAC, M4A),
  conversion MP4 avec **ffmpeg**.
- **Hébergeurs** : gofile.io, mediafire.com, akirabox.com, vikingfile.com,
  mega.nz (avec `megatools`).
- **Réglages par catégorie** : application, HTTP, FTP, torrents, vidéo,
  contrôle web.

## Captures d'écran

### Page web de contrôle (captures réelles)

<p align="center">
  <img src="docs/screenshots/mockup-web.png" width="820" alt="Page web · Tableau de bord">
</p>

| Téléchargements | FTP : serveurs (tuiles) |
| --- | --- |
| ![Téléchargements](docs/screenshots/mockup-web-telechargements-fr.png) | ![FTP serveurs](docs/screenshots/mockup-web-ftp-sites.png) |

| FTP : explorateur (local / distant) | FTP : permissions (chmod) |
| --- | --- |
| ![FTP explorateur](docs/screenshots/mockup-web-ftp.png) | ![FTP chmod](docs/screenshots/mockup-web-ftp-chmod.png) |

| Dépôts Git : tuiles | Dépôts Git : menu et sous-menu « Déplacer vers » |
| --- | --- |
| ![Dépôts Git](docs/screenshots/web-git-tiles-fr.png) | ![Menu Git](docs/screenshots/web-git-menu-fr.png) |

| Dépôts Git : releases et assets | Dépôts Git : catégories et sous-catégories |
| --- | --- |
| ![Releases Git](docs/screenshots/web-git-releases-fr.png) | ![Catégories Git](docs/screenshots/web-git-categories-fr.png) |

| Dépôts Git : jetons d'accès | Dépôts Git : tableau |
| --- | --- |
| ![Jetons Git](docs/screenshots/web-git-tokens-fr.png) | ![Tableau Git](docs/screenshots/web-git-table-fr.png) |

| Dépôts Git : mode sombre | Dépôts Git : mobile |
| --- | --- |
| ![Git sombre](docs/screenshots/web-git-dark-fr.png) | ![Git mobile](docs/screenshots/web-git-mobile-fr.png) |

| Réglages par catégorie | Torrents |
| --- | --- |
| ![Réglages](docs/screenshots/mockup-web-reglages.png) | ![Torrents](docs/screenshots/mockup-web-torrents.png) |

| Terminal | Mises à jour |
| --- | --- |
| ![Terminal](docs/screenshots/mockup-web-terminal.png) | ![Mises à jour](docs/screenshots/mockup-web-updates.png) |

| Connexion | Compte |
| --- | --- |
| ![Connexion](docs/screenshots/mockup-web-connexion.png) | ![Compte](docs/screenshots/mockup-web-compte.png) |

| Tablette (820 px) | Mode sombre |
| --- | --- |
| ![Tablette](docs/screenshots/mockup-web-tablette.png) | ![Mode sombre](docs/screenshots/mockup-web-sombre.png) |

| Arabe (droite à gauche) |
| --- |
| ![Arabe](docs/screenshots/mockup-web-rtl.png) |

### Fenêtre GTK

Les captures de la fenêtre GTK seront refaites sur Fedora avec la nouvelle interface (tableau des téléchargements, FTP, dépôts Git, torrents). Voir aussi le guide [`docs/fr/guide.md`](docs/fr/guide.md).

## Installation

**Une seule ligne** (Fedora, GTK 4 / Libadwaita) :

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Download-Manager/main/install.sh | bash
```

Puis lance l'application : `ps5-download-manager` (ou depuis le menu :
**PS5 Fedora - Download Manager**).

- L'installation se fait dans `~/.local`, **sans mot de passe admin**.
- Les paquets manquants sont installés automatiquement (`pkexec` + `dnf`) :
  GTK 4, Libadwaita, PyGObject, `rb_libtorrent-python3`, `yt-dlp`, `ffmpeg`,
  `megatools`. Rien à chercher.
- Autres paquets : `ps5-download-manager-<version>.rpm` et
  `ps5-download-manager-<version>-x86_64.AppImage` dans les releases GitHub.
- Seuls les fichiers de l'application sont copiés : le code, les langues, les
  icônes, la page web, la version et la licence. Jamais la documentation.

## Désinstallation

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Download-Manager/main/install.sh | bash -s -- --uninstall
```

ou dans l'application : **Accueil → Informations → Désinstaller l'application**.
Les réglages (`~/.config/ps5-download-manager`), l'historique et les
téléchargements (`~/Downloads/ps5-download-manager`) sont conservés.

## Spécificités

- **Titre et icône** de l'app toujours en haut au centre.
- En haut à droite : **version**, **bouton de mise à jour**, **icône terminal**.
- **Barre latérale** avec « Accueil » en premier, puis **Téléchargements**,
  **FTP**, **Dépôts Git**, **Torrents** et **Historique**.
- **Accueil à 3 onglets** : Informations, Mises à jour, Réglages.
- **Terminal en page pleine**, **notes de version en plein écran**, **barre de
  progression** toujours disponible.
- **13 langues** : anglais (principal), français, espagnol, allemand, italien,
  portugais du Brésil, espagnol d'Argentine, russe, chinois simplifié, japonais,
  arabe, turc, arabe du Maroc. Popup bilingue au premier lancement seulement.
- **Mise à jour automatique** depuis GitHub Releases (repli sur `version.txt`).
- **Contrôle web** sur le réseau local, port **8787** par défaut (style
  Synology / macOS, utilisable sur tablette) : réglages par catégorie,
  tableau de bord avec actions rapides, téléchargements en tableau, FTP en
  deux volets, dépôts Git (releases et assets), torrents, terminal, mises à
  jour, compte facultatif.
- **Désinstallation** dans l'application, avec confirmation.

## Prérequis

- Fedora 41 ou plus récent (bureau GNOME / GTK 4).
- Python 3.10+, PyGObject, GTK 4, Libadwaita (installés automatiquement).
- `xdg-utils` pour ouvrir les dossiers et les liens.
- Installés automatiquement : `yt-dlp` et `ffmpeg` (vidéo et audio),
  `rb_libtorrent-python3` (torrents), `megatools` (mega.nz) :
  `sudo dnf install yt-dlp ffmpeg rb_libtorrent-python3 megatools` si besoin.

## Tableau des ports web

| App | Port par défaut |
| --- | --- |
| Base / app témoin | 8780 |
| System Manager | 8781 |
| Gaming Center | 8782 |
| Waydroid Assistant | 8783 |
| Desktop Themer | 8784 |
| Web-Server-Manager | 8785 |
| First-Run Assistant | 8786 |
| **Download Manager** | **8787** |

## Structure du projet

```text
app/                 lanceur, code (ps5dl), langues, icônes, page web
install.sh           installation / désinstallation en une ligne
packaging/           RPM (spec), AppImage légère, archive
docs/fr, docs/en     documentation complète (français, anglais)
docs/mockup/         générateur de mockups (mockup.py) et manifeste (mockups.json)
docs/screenshots/    captures d'écran
tools/               icône (make_icon.py), langues (translate.py)
.github/workflows/   release.yml (archive, RPM, AppImage, release, badge)
CHANGELOG.md         notes de version (français)
CHANGELOG_en.md      notes de version (anglais)
```

## Licence

GPL-3.0-or-later. Voir [LICENSE](LICENSE).
Chacun peut forker et modifier l'application. Un projet redistribué reste
libre et ouvert, et son code source reste public.
