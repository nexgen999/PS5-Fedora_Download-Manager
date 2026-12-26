# Notes de version

<!--
Règle : l'application commence en 0.0.1 et reste en 0.0.x.
Seul l'auteur décide du passage à 0.1.0, 0.2.0…
La version est dans app/version.txt (source unique).
-->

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
