# PS5 Fedora - Download Manager — Documentation

This guide completes the presentation in the [README](../../README_en.md).
It is in English; the French version is in [docs/fr/guide.md](../fr/guide.md).

Application version: **0.0.17**.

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
- it installs missing packages (Python 3, PyGObject, GTK 4, Libadwaita,
  libtorrent, yt-dlp, ffmpeg, megatools) with `dnf` after **one single**
  graphical admin password request (`pkexec`). Nothing to look for.

Only the app files are copied: code, languages, icons, web page, version and
license. Never the documentation.

### 2.2 With packages

- **RPM**: `ps5-download-manager-<version>.rpm` (or `-latest.rpm`) on GitHub
  releases. Install:
  `sudo dnf install ./ps5-download-manager-0.0.17-1.fc41.noarch.rpm`.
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
- **Right**: the version (`v0.0.17`), the update button (arrow icon), the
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
  tablet: dashboard (overview, quick actions, active transfers, recent
  history), settings, downloads, FTP, torrents, terminal, updates, account,
  application (including uninstall).
- Every change made on the web page applies at once in the window, and the
  other way round.
- The page works only while the application is open.
- If the port is blocked by the Fedora firewall, open it for example with:
  `sudo firewall-cmd --add-port=8787/tcp --permanent && sudo firewall-cmd --reload`.

## 8. Downloads

### 8.1 Downloads page

Add an `http://`, `https://`, `ftp://` address or a video page (**Add URL**
button). Each line shows a type icon, name and type, size, status with a
progress bar, speed, time left and date added. Toolbar: Add URL, Start Queue,
Stop Queue, Stop All, Open Folder, Settings.

- **Remove** takes the line out of the list and **keeps the file** in the
downloads folder.
- **Delete** removes the file from disk after confirmation.
- "Remove finished from the list" deletes no file.
- Tick lines to act on several downloads at once.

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
the file folder. The **Clear history** button at the top of the page (or the
trash button in the top bar) empties the list after confirmation; files stay
on the disk. History is kept in
`~/.local/state/ps5-download-manager/downloads.json` (100 entries maximum).

### 8.3 Actions (web page)

The web page has no Actions tab: each action is in its right place.

- **Dashboard**: indicators (active downloads, torrents, total speed, history),
  quick actions (Start Queue, Stop Queue, Stop All, Open folder, Remove
  finished from the list, Clear history), tool status (yt-dlp, ffmpeg,
  libtorrent, FTP), active transfers and recent history.
- **Downloads** and **Torrents**: their toolbars (add, start, stop, open
  folder, settings, remove, delete).
- **Updates**: check and install the update.
- **Tools**: when yt-dlp, ffmpeg or libtorrent is missing, the dashboard shows
  **Install missing tools**. One click starts the install (one single password
  prompt) and the torrent engine starts without a restart.
- **Web page theme**: the 🎨 button in the top bar changes the colour (blue,
  purple, green, orange, red, pink) and the appearance (system, light, dark)
  of the web page only. The choice is kept in the browser, not in the app
  settings.

The Downloads, Torrents and FTP pages use the full available width; the FTP
two-pane view splits the width in equal parts.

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

- The application started at **0.0.1** and stays in `0.0.x`.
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

## Full manager: table, FTP, torrents, video and file hosts

### Download table

The **Downloads** page shows a table: icon, name, status, progress bar with
received / total size, speed and **Start** (▶), **Stop** (⏸ / ⏹) and
**Delete** (🗑) buttons. A panel on top sums up total speed, active downloads,
finished downloads, received data and remaining size. The type selector forces
a video (best, 1080p, 720p, 480p) or audio (MP3, FLAC); in "Automatic" mode
the app recognises videos, FTP addresses and file host pages by itself.

### FTP

The new **FTP** tab is the same in the application window and in the web
page: same server screen, same explorer, same action menus.

The **FTP** tab works in two steps.

**1. Servers.** A grid of **tiles** (or a **list**, picked with the ▦ / ☰
switch and remembered by the browser), a search box and a **New site**
button. Each server has an icon (default emoji or custom) and an accent
color. The add / edit window asks for a name, server, port, user, password,
FTPS encryption, passive mode, starting remote folder, icon and color; it
also has **Test connection**. Right-click a tile (or the ⋯ button) to open
the menu: **Connect**, **Test connection**, **Edit**, **Duplicate**, **Copy
address**, **Delete**. Double-clicking a server connects directly.

**2. The explorer.** After **Connect**, the page shows **local** folders on
the left and **remote** folders on the right, each with a clickable
breadcrumb:

- each row has a file-type icon, size, date and permission code, plus a **⋮**
  button that opens the action menu;
- **right-click** a file or folder (or the empty area of a folder) to open
  the same animated menu: **Open**, **Download** / **Upload**, **New folder**,
  **Refresh**, **Rename**, **Permissions (chmod)**, **Copy path**, **Open in
  file manager** (local), **Delete**;
- **Permissions (chmod)**: Read / Write / Execute boxes for Owner, Group and
  Others, or a direct octal code, with presets 644, 755, 600, 700, 775, 777.
  On the remote side the `SITE CHMOD` command is sent to the server (if the
  server refuses, a clear message is shown);
- **Upload** (⤴) sends the selected local file or folder into the displayed
  remote folder; **Download** (⤵) adds the remote file to the download
  manager;
- **Delete** asks for confirmation; for a folder, all its content goes with
  it;
- keyboard shortcuts: **Enter** opens the selected folder, **F2** renames it,
  **Del** deletes it, **Esc** closes the menu or window.

The ← icon at the top left goes back to the server list.

Passwords are stored in `~/.local/state/ps5-download-manager/ftp_sites.json`
(mode 600) and are never sent back to the web page. Direct `ftp://` addresses
are still accepted in the download URL field.

### Git repositories

The **Git repositories** tab exists in the application window (sidebar) and
on the web page. It follows releases of **GitHub**, **GitLab**, **Gitea** and
**Forgejo** repositories, including on a self-hosted server (Gitea, Forgejo,
GitLab, GitHub Enterprise): enter the full address
(`https://github.com/owner/repo`, `git@…:…` or `host/group/repo`); the server
is detected automatically — pick it by hand and fill the host for an unknown
server.

- **Add / edit a repository**: address, server, host, display name,
  description, custom **icon** (emoji) and **colour**, category, favourite.
  Each repository shows the **badge of its server** (🐙 GitHub, 🦊 GitLab,
  🍵 Gitea, 🛠️ Forgejo) on its icon.
- **Actions** (⋯ menu, right-click or Enter / Esc keys): Releases, Refresh,
  Open on the server, Copy link, Copy `git clone` command, Add / remove
  favourite, **Move to** (category submenu), Edit, Duplicate, Delete (after
  confirmation).
- **Repository details** (double-click a repository or "Details" in the
  menu): full page with back button, full description, `git clone` command
  with copy button, latest release notes, **README** rendered as Markdown
  (headings, lists, tables, code, clickable links, images and badges) with
  a preview and **Read the README** button for the full page, and Releases,
  Refresh, Edit and Delete buttons. The server page opens with **Open on
  the server**. The web UI offers the same page and rendering (name click,
  double-click, Enter key or "Details").
- **Releases and assets**: the releases window shows the tag, name, date,
  "Latest" and "Pre-release" badges, notes and the asset list (size, download
  count). **Download** adds the chosen asset to the download manager; **📋**
  copies its link; ⟳ reloads releases from the server.
- **Categories and subcategories**: **Manage categories** button or ＋ in
  the sidebar. Unlimited tree, name, icon, colour, parent category. Deleting
  a category moves its repositories and subcategories up into the parent
  category. Duplicate names and cycles are refused. A category filter
  includes its subcategories; "All", "Favourites" and "No category" are
  always available.
- **Views**: **tiles**, compact **list** and **table** (Repository, Server,
  Category, Latest release, Assets, Actions). The web page remembers the
  chosen view. Search (name, path, description, category, server, language,
  latest tag) and server filter.
- **Access tokens**: **Tokens** button. One token per server and per host
  (empty host = all hosts of the server) lifts request limits (60 requests per
  hour without a token on GitHub) and gives access to private repositories.
  Add, edit without retyping the token (empty = keep), **Test the token**
  (real request: "Token valid: login" or error message), delete. The token is
  shown masked (`••••1234`), stored locally in
  `~/.local/state/ps5-download-manager/git_repos.json` (mode 600) and is
  **never sent back** to the web page.
- **Refresh** one repository or **Refresh all** reloads releases; on a
  network failure the last cache is kept and the message explains why (401
  token refused, 403 forbidden, 404 repository not found, rate limit…).
- Shortcuts: **Enter** opens the releases of the selected repository,
  **Esc** closes the menu or window. The dashboard shows the repository count
  and a quick button to the page.

### Torrents

The **Torrents** tab accepts a `magnet:?xt=…` link or a `.torrent` file
(**Add Torrent** button). The table shows an icon, name, size, status with a
progress bar, speed, time left and date added. **Remove** takes the torrent
out of the list and keeps the files; **Delete** removes the files from disk
after confirmation. The engine is **libtorrent**, installed automatically
(`sudo dnf install rb_libtorrent-python3`); without it the page shows the command
to run. Torrents start again at the next launch.

### Video and streaming

Paste a YouTube address or any other yt-dlp site, then choose the type in the
selector (Video, 1080p, 720p, 480p, Audio MP3, Audio FLAC), or keep
"Automatic": the app recognises the site. Formats and conversion use
**ffmpeg**:

```bash
sudo dnf install yt-dlp ffmpeg
```

The **Video / Streaming** settings set the default quality, audio format (MP3,
FLAC, M4A) and MP4 conversion.

### File hosts

Share pages from these hosts are resolved automatically before download:

| Site | Method |
| --- | --- |
| gofile.io | Gofile API (guest account, or Premium token in Settings → HTTP) |
| mediafire.com | download button of the page |
| akirabox.com | public `/api/files` API |
| vikingfile.com | direct link of the `/f/…` page |
| mega.nz | `megadl` command (`megatools` package) |

```bash
sudo dnf install megatools
```

### Settings by category

Settings are split into sections: **Application** (folder, parallel downloads,
speed limit, resume, notifications), **HTTP** (User-Agent profile among
Chrome, Firefox, Edge, Safari, Opera, Brave, Vivaldi, Chrome Android and
Safari iOS, retries, Gofile token), **FTP** (passive mode, timeout),
**Torrents** (port, sharing, peers),
**Video / Streaming** (quality, audio, MP4) and **Web control**. Every
category appears in the window and in the web page.
