# PS5 Fedora - Download Manager — Documentation

This guide completes the presentation in the [README](../../README_en.md).
It is in English; the French version is in [docs/fr/guide.md](../fr/guide.md).

Application version: **0.0.1**.

## 1. Overview

**PS5 Fedora - Download Manager** is the PS5 Fedora download manager for the
Fedora desktop (GTK 4 / Libadwaita). It is built on the common PS5 Fedora
base: interface, Home with three tabs, terminal, updates, 13 languages, web
control, uninstall and packages.

The app adds its own pages and settings: **Downloads**, **History**,
destination folder, simultaneous downloads, speed limit, automatic resume and
notifications.

## 2. Installation

### 2.1 One line (recommended)

In a Fedora terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Download-Manager/main/install.sh | bash
```

Then start the app:

```bash
ps5-download-manager
```

Or from the applications menu: **PS5 Fedora - Download Manager**.

What the installer does:

- it copies the app to `~/.local/share/ps5-download-manager`;
- it creates the link `~/.local/bin/ps5-download-manager`;
- it adds the menu entry (`~/.local/share/applications`) and the icons;
- it installs missing packages (Python 3, PyGObject, GTK 4, Libadwaita) with
  `dnf` after the graphical admin password request (`pkexec`). Nothing to
  look for.

Only the app files are copied: code, languages, icons, web page, version and
license. Never the documentation.

### 2.2 With packages

- **RPM**: `ps5-download-manager-<version>.rpm` (or `-latest.rpm`) on GitHub
  releases. Install:
  `sudo dnf install ./ps5-download-manager-0.0.1-1.fc41.noarch.rpm`.
- **Light AppImage**: `ps5-download-manager-<version>-x86_64.AppImage`. Make it
  executable and run it. It contains the app and uses Python 3 and GTK 4 from
  the system; if a package is missing, the app installs it. If FUSE is not
  installed, run it with `--appimage-extract-and-run`.
- **Archive**: `ps5-download-manager-<version>.tar.gz` with `install.sh`
  inside: run `./install.sh` from the extracted folder.

### 2.3 Installer options

```text
--source DIR   install from a given app/ folder
--uninstall    remove the app (settings are kept)
--no-deps      do not install any system package
-h, --help     show help
```

## 3. First launch

1. The window opens on **Home → Information**.
2. On the **first launch only**, a bilingual popup (French / English) asks the
   application language. Pick a language, then click **Continuer · Continue**.
   If the popup is closed without a choice, the app uses the system language
   when it exists, otherwise English.
3. The language can be changed later in **Home → Settings → Language**.
4. The web control page starts automatically on port **8787**.

## 4. Interface

### 4.1 Header

- **Centre**: the app icon and title.
- **Right**: the version (`v0.0.1`), the update button (arrow icon), the
  terminal icon.

### 4.2 Sidebar

The first item is always **Home**. Then come the app pages: **Downloads** and
**History**.

### 4.3 Home: three tabs

- **Information**: version, installation mode, language, license, web page
  address, web access, release notes, GitHub repository, uninstall.
- **Updates**: installed version, latest version, state, buttons "Check for
  updates" and "Install update", update settings.
- **Settings**: appearance, language, application (startup, destination
  folder, simultaneous downloads, speed limit, automatic resume,
  notifications), web control, account.

### 4.4 Terminal

Click the terminal icon at the top right: the **Terminal** page opens full
screen, with a back arrow. At the top, the coloured log of commands and
downloads live; at the bottom, a field to type a command (up/down arrows for
history). Buttons: stop, copy, clear. Commands typed on the web page also
appear in this terminal.

### 4.5 Progress bar

At the bottom of the window, a bar follows downloads and tasks. It appears
when a task runs and stays visible even if the terminal is closed.

### 4.6 Release notes

They open **full screen inside the app** (Home → Information → Release notes,
or the Updates tab). The back arrow returns to the previous page.

## 5. Languages

Included languages: English (main), French, Spanish, German, Italian, Brazilian
Portuguese, Argentinian Spanish, Russian, Simplified Chinese, Japanese, Arabic,
Turkish, Moroccan Arabic.

- One file per language in `app/langs/<code>.json`.
- A missing key is read in English.
- Arabic displays right to left (window and web page).
- Changing the language in Settings applies at once, in the window and on the
  web page.
- The documentation (README, CHANGELOG, this guide) exists only in French and
  English.

## 6. Updates

- At startup, if "Check for updates" is checked, the app checks GitHub
  Releases (fallback: `app/version.txt` on branch `main`).
- If a newer version exists and "Install updates automatically" is checked:
  download, install, restart on the new version.
- The top-right button starts the check (or the install when a version is
  available).
- Modes covered: `~/.local` install (archive), RPM (`dnf`), AppImage (file
  replacement).
- User settings are always kept.

## 7. Web control

- Address: `http://<pc-ip>:8787/` (the exact address is in **Home →
  Information → Web page address**).
- Active on first launch, without a password.
- The port changes in **Settings → Web control → Web port**. Each app has its
  own port: Base 8780, System Manager 8781, Gaming Center 8782, Waydroid 8783,
  Desktop Themer 8784, Web-Server-Manager 8785, First-Run Assistant 8786,
  Download Manager 8787.
- **Network access**: "Local network" (default) or "This computer only".
- **Optional account**: Settings → Account (or web page → Account). Create a
  user name and a password to protect the access. The password is stored
  hashed (PBKDF2-SHA256, 200,000 rounds). After that, the page asks for login;
  "Remove the password" restores open access.
- The web page has a dashboard style (Synology / macOS type), usable on a
  tablet: dashboard, settings, actions, downloads, terminal, updates, account,
  application (including uninstall).
- Every change made on the web page applies at once in the window, and the
  other way round.
- The page works only while the application is open.
- If the port is blocked by the Fedora firewall, open it for example with:
  `sudo firewall-cmd --add-port=8787/tcp --permanent && sudo firewall-cmd --reload`.

## 8. Downloads

### 8.1 Downloads page

Add an `http://`, `https://` or `ftp://` address. Each line shows the name,
state, progress and size. Buttons: pause, resume (HTTP `Range` resume), cancel,
remove, open the folder. In the top bar: open the downloads folder and clear
the finished list.

- Files go to `~/Downloads/ps5-download-manager/` by default, or to the folder
  set in **Settings → Application → Destination folder**.
- A running file is written as `.part` and renamed at the end: never an
  incomplete file.
- Several downloads can run at the same time (1 to 5, default 2).
- The speed limit (KB/s) applies to each download; 0 = unlimited.
- A desktop notification appears when a download finishes (if the option is
  checked).
- If "Automatic resume" is checked, unfinished downloads resume at the next
  start of the application.

### 8.2 History page

Lists finished downloads: name, date, size, folder. The folder button opens
the file folder; the trash button in the top bar clears the history. History
is kept in `~/.local/state/ps5-download-manager/downloads.json` (100 entries
maximum).

### 8.3 Actions (web page)

The same actions are available on the web page: open folder, pause all, resume
all, clear finished list, clear history.

## 9. Settings

| Setting | Effect |
| --- | --- |
| Theme | Light, dark or system |
| Accent colour | System or blue, teal, green, yellow, orange, red, pink, purple |
| Animations | Window transitions |
| Density | Comfortable or compact |
| Language | Interface and web page language |
| Check for updates | At startup; also installs the update |
| Install automatically | Without asking |
| Restart after an update | Reopens the app on the new version |
| Start with the session | Creates `~/.config/autostart/ps5-download-manager.desktop` (off by default) |
| Destination folder | Empty = `~/Downloads/ps5-download-manager/` |
| Simultaneous downloads | 1 to 5 files at the same time (default 2) |
| Speed limit | In KB/s; 0 = no limit |
| Automatic resume | Resume unfinished downloads at startup |
| Notifications | Desktop notification when a download finishes |
| Web control | Enables / disables the web page |
| Network access | Local network or this computer only |
| Web port | 1024 to 65535 (default 8787); the server restarts on the new port |
| Account | Optional user name + password |

Settings live in `~/.config/ps5-download-manager/config.json`.

## 10. Uninstall

- Inside the app: **Home → Information → Uninstall the application**
  (confirmation asked, the app closes afterwards).
- Command line:
  `curl -fsSL https://raw.githubusercontent.com/nexgen999/PS5-Fedora_Download-Manager/main/install.sh | bash -s -- --uninstall`
- Or: `~/.local/share/ps5-download-manager/install.sh --uninstall`.

The app files are removed. Settings
(`~/.config/ps5-download-manager`), history and downloads
(`~/Downloads/ps5-download-manager`) are kept.

## 11. Version

- The application starts at **0.0.1** and stays in `0.0.x`.
- Only the author decides when to move to `0.1.0`, `0.2.0`…
- The version lives in `app/version.txt` (single source). The release tag is
  `v0.0.1`, `v0.1.0`, etc.

## 12. Troubleshooting

- **The app does not start**: run `ps5-download-manager --deps` to see missing
  packages, then `ps5-download-manager --install-deps` to install them.
- **Web page unreachable**: check the port in Home → Information, choose
  "Local network", and open the port in the firewall.
- **Download error**: the error shows on the line; fix the address or the
  connection, then click resume.
- **Update fails**: check the Internet connection; logs are in the terminal.
- **Development**: `python3 app/ps5-download-manager --page downloads` from the
  repository. `PS5DL_LANG=fr` forces the language; `PS5DL_SKIP_DEPS=1` skips
  the dependency check.

## 13. License

GPL-3.0-or-later. See [LICENSE](../../LICENSE).
