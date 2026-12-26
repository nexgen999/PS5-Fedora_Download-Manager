<p align="center">
  <img src="app/icons/ps5-download-manager.png" width="120" alt="PS5 Fedora - Download Manager">
</p>

<h1 align="center">PS5 Fedora - Download Manager</h1>

<p align="center">
  <img alt="version" src="https://img.shields.io/badge/version-0.0.16-blue">
  <img alt="license" src="https://img.shields.io/badge/license-GPL--3.0--or--later-green">
  <img alt="Fedora" src="https://img.shields.io/badge/Fedora-41%2B-51A2DA?logo=fedora&logoColor=white">
  <img alt="GTK 4" src="https://img.shields.io/badge/GTK-4-4A90D9?logo=gtk&logoColor=white">
  <img alt="Libadwaita" src="https://img.shields.io/badge/Libadwaita-1-613583">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="RPM" src="https://img.shields.io/badge/RPM-noarch-red">
  <img alt="AppImage" src="https://img.shields.io/badge/AppImage-x86__64-4A90D9">
</p>

<p align="center">
  <a href="README.md">Français</a> · <a href="docs/en/guide.md">Full documentation</a>
</p>

---

## Overview

**PS5 Fedora - Download Manager** is the PS5 Fedora download manager for the
Fedora desktop (GTK 4 / Libadwaita). It is built on the common PS5 Fedora base:
same interface, Home with 3 tabs, sidebar, full-page terminal, release notes,
updates, 13 languages, web control, uninstall and packages.

App-specific features:

- **Downloads**: table with icon, progress, size, speed and Start / Stop /
  Delete buttons; statistics panel (total speed, active, finished, received,
  remaining size).
- **Simultaneous downloads**: 1 to 5 files at the same time.
- **Speed limit** (KB/s) and **automatic resume** of unfinished downloads at
  startup.
- **Destination folder** set in Settings.
- Desktop **notifications** when a download finishes.
- **History**: dedicated page, kept between two launches.
- **FTP** (application window **and** web page): dedicated tab in two steps.
  First a server manager in **tiles** or
  **list** view (search, custom icon and color, connect, test, edit,
  duplicate, delete). Once connected, a two-pane explorer (local / remote)
  with breadcrumbs, animated action menus (right-click or ⋮ button on each
  row), **rename**, **chmod** (r/w/x boxes or octal code), upload / download
  (files and folders), new folder, delete, copy path. Direct `ftp://`
  addresses still work.
- **Git repositories** (application window **and** web page): new menu to add
  **GitHub, GitLab, Gitea and Forgejo** repositories (self-hosted hosts
  accepted), with custom icon and server badge. **Releases and assets**: view
  releases, the "Latest" badge and notes, then **download the asset of your
  choice** (token passed to private repositories). **Categories and
  subcategories** (unlimited tree, icon, colour), **three views** (tiles,
  list, table), search, server filter, favourites, "No category". Fully
  **editable repositories**: address, server, host, name, description, icon,
  colour, category; duplicate, delete, **move** ("Move to" submenu), copy the
  link or `git clone`, open on the server, refresh. **Access tokens** per
  server and per host (add, real test, edit keeping the token, delete, masked
  display, local storage with mode 600).
- **Torrents**: dedicated tab with table, magnet links and `.torrent` files
  (libtorrent), pause, resume, remove.
- **Video and streaming**: YouTube and every site supported by **yt-dlp**,
  video quality choice (4K to 360p) and audio format (MP3, FLAC, M4A), MP4
  conversion with **ffmpeg**.
- **File hosts**: gofile.io, mediafire.com, akirabox.com, vikingfile.com,
  mega.nz (with `megatools`).
- **Settings by category**: application, HTTP, FTP, torrents, video, web
  control.

## Screenshots

### Web control page (real screenshots)

<p align="center">
  <img src="docs/screenshots/mockup-web-en.png" width="820" alt="Web page · Dashboard">
</p>

| Downloads | FTP: servers (tiles) |
| --- | --- |
| ![Downloads](docs/screenshots/mockup-web-telechargements.png) | ![FTP servers](docs/screenshots/mockup-web-ftp-sites-en.png) |

| FTP: explorer (local / remote) | FTP: permissions (chmod) |
| --- | --- |
| ![FTP explorer](docs/screenshots/mockup-web-ftp-en.png) | ![FTP chmod](docs/screenshots/mockup-web-ftp-chmod.png) |

| Git repositories: tiles | Git repositories: menu and "Move to" submenu |
| --- | --- |
| ![Git repositories](docs/screenshots/web-git-tiles-fr.png) | ![Git menu](docs/screenshots/web-git-menu-fr.png) |

| Git repositories: releases and assets | Git repositories: categories and subcategories |
| --- | --- |
| ![Git releases](docs/screenshots/web-git-releases-fr.png) | ![Git categories](docs/screenshots/web-git-categories-fr.png) |

| Git repositories: access tokens | Git repositories: table |
| --- | --- |
| ![Git tokens](docs/screenshots/web-git-tokens-fr.png) | ![Git table](docs/screenshots/web-git-table-fr.png) |

| Git repositories: dark mode | Git repositories: mobile |
| --- | --- |
| ![Git dark](docs/screenshots/web-git-dark-fr.png) | ![Git mobile](docs/screenshots/web-git-mobile-fr.png) |

| Settings by category | Torrents |
| --- | --- |
| ![Settings](docs/screenshots/mockup-web-settings-en.png) | ![Torrents](docs/screenshots/mockup-web-torrents-en.png) |

| Terminal | Updates |
| --- | --- |
| ![Terminal](docs/screenshots/mockup-web-terminal.png) | ![Updates](docs/screenshots/mockup-web-updates.png) |

| Log in | Account |
| --- | --- |
| ![Log in](docs/screenshots/mockup-web-connexion.png) | ![Account](docs/screenshots/mockup-web-compte.png) |

| Tablet (820 px) | Dark mode |
| --- | --- |
| ![Tablet](docs/screenshots/mockup-web-tablette.png) | ![Dark mode](docs/screenshots/mockup-web-sombre.png) |

| Arabic (right to left) |
| --- |
| ![Arabic](docs/screenshots/mockup-web-rtl.png) |

### GTK window

The GTK window screenshots will be retaken on Fedora with the new interface (download table, FTP, Git repositories, torrents). Captures below are in French. See also the guide [`docs/en/guide.md`](docs/en/guide.md).

## Installation

**One line** (Fedora, GTK 4 / Libadwaita):

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Download-Manager/main/install.sh | bash
```

Then start the app: `ps5-download-manager` (or from the menu:
**PS5 Fedora - Download Manager**).

- Installation goes to `~/.local`, **without the admin password**.
- Missing packages are installed automatically (`pkexec` + `dnf`): GTK 4,
  Libadwaita, PyGObject, `rb_libtorrent-python3`, `yt-dlp`, `ffmpeg`,
  `megatools`. Nothing to look for.
- Other packages: `ps5-download-manager-<version>.rpm` and
  `ps5-download-manager-<version>-x86_64.AppImage` on GitHub releases.
- Only the app files are copied: code, languages, icons, web page, version and
  license. Never the documentation.

## Uninstall

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Download-Manager/main/install.sh | bash -s -- --uninstall
```

or inside the app: **Home → Information → Uninstall the application**.
Your settings (`~/.config/ps5-download-manager`), history and downloads
(`~/Downloads/ps5-download-manager`) are kept.

## Features

- **Title and icon** of the app always at the top centre.
- Top right: **version**, **update button**, **terminal icon**.
- **Sidebar** with "Home" first, then **Downloads**, **FTP**, **Git repositories**,
  **Torrents** and **History**.
- **Home with 3 tabs**: Information, Updates, Settings.
- **Terminal as a full page**, **release notes full screen**, **progress bar**
  always available.
- **13 languages**: English (main), French, Spanish, German, Italian, Brazilian
  Portuguese, Argentinian Spanish, Russian, Simplified Chinese, Japanese,
  Arabic, Turkish, Moroccan Arabic. Bilingual popup on first launch only.
- **Automatic update** from GitHub Releases (fallback to `version.txt`).
- **Web control** on the local network, default port **8787** (Synology /
  macOS style, usable on a tablet): dashboard with quick actions, settings,
  downloads, FTP, Git repositories (releases and assets), torrents, terminal,
  updates, optional account.
- **Uninstall** inside the app, with confirmation.

## Requirements

- Fedora 41 or newer (GNOME desktop / GTK 4).
- Python 3.10+, PyGObject, GTK 4, Libadwaita (installed automatically).
- `xdg-utils` to open folders and links.
- Installed automatically: `yt-dlp` and `ffmpeg` (video and audio),
  `rb_libtorrent-python3` (torrents), `megatools` (mega.nz):
  `sudo dnf install yt-dlp ffmpeg rb_libtorrent-python3 megatools` if needed.

## Web control port table

| App | Default port |
| --- | --- |
| Base / demo app | 8780 |
| System Manager | 8781 |
| Gaming Center | 8782 |
| Waydroid Assistant | 8783 |
| Desktop Themer | 8784 |
| Web-Server-Manager | 8785 |
| First-Run Assistant | 8786 |
| **Download Manager** | **8787** |

## Project layout

```text
app/                 launcher, code (ps5dl), languages, icons, web page
install.sh           one-line install / uninstall
packaging/           RPM (spec), light AppImage, archive
docs/fr, docs/en     full documentation (French, English)
docs/mockup/         mockup generator (mockup.py) and manifest (mockups.json)
docs/screenshots/    screenshots
tools/               icon (make_icon.py), languages (translate.py)
.github/workflows/   release.yml (archive, RPM, AppImage, release, badge)
CHANGELOG.md         release notes (French)
CHANGELOG_en.md      release notes (English)
```

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
Everyone can fork and modify the application. A redistributed project stays
free and open, and its source code stays public.
