# Release notes

<!--
Rule: the application starts at 0.0.1 and stays in 0.0.x.
Only the author decides when to move to 0.1.0, 0.2.0…
The version lives in app/version.txt (single source).
-->

## 0.0.1 — 2026-12-26

First version of **PS5 Fedora - Download Manager**, built from the common
PS5 Fedora base.

### Download manager

- Add an `http://`, `https://` or `ftp://` address with live progress.
- Pause, resume (HTTP `Range`), cancel, remove, open the folder.
- Simultaneous downloads: 1 to 5 files (2 by default).
- Speed limit in KB/s (0 = unlimited).
- Automatic resume of unfinished downloads at startup.
- Destination folder set in Settings (default:
  `~/Downloads/ps5-download-manager/`).
- Desktop notification when a download finishes.
- **History** page: finished downloads, size, date, folder, clear history.
- Actions: open folder, pause all, resume all, clear finished list, clear
  history.

### Common interface (PS5 Fedora base)

- GTK 4 / Libadwaita window with a sidebar (Home, Downloads, History),
  centred Home with 3 tabs (Information, Updates, Settings), full-page
  terminal, full-screen release notes, progress bar, light / dark / system
  theme, right-to-left Arabic.
- 13 languages with English fallback and a bilingual popup on first launch.

### Application

- Automatic update from GitHub Releases (fallback to `version.txt`).
- User installation in `~/.local`, without the admin password.
- Web control on the local network, default port **8787**, Synology / macOS
  style page, optional account.
- Uninstall from inside the app, with confirmation.

### Packages and publishing

- One-line install, noarch RPM package, light AppImage, archive.
- GitHub Actions workflow: archive, RPM, AppImage, SHA256 sums, README version
  badge, GitHub release.
