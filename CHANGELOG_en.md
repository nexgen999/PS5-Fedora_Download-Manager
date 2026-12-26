# Release notes

<!--
Rule: the application starts at 0.0.1 and stays in 0.0.x.
Only the author decides when to move to 0.1.0, 0.2.0…
The version lives in app/version.txt (single source).
-->

## 0.0.19 — 2026-12-26

### Navigation: "View README" no longer goes back

- A real click on **View README** opened the page and then returned to the
  list. Moving focus to the sidebar selected the "Git repositories" row and
  `row-selected` replaced the whole navigation stack.
- The pushed page now stays open; other pushed pages (releases, changelog,
  terminal) are protected too.

## 0.0.18 — 2026-12-26

### Markdown rendering (GTK app)

- **SVG badges and images**: SVG files are rasterized to PNG before
  display. Badge text is no longer shifted or clipped.
- **Images in tables**: README table screenshots now show (500 px
  thumbnails). HTML `width` / `height` attributes are honored (120 px
  icon, 820 px web screenshot).
- **Automatic selection**: the first paragraph is no longer highlighted
  on open.
- **Links with inline code**: looping fragment restoration removes the
  invalid Pango markup (cut text or empty block).
- Full README checked in real GTK 4 (kstuff-ng and this repository) down
  to the last section.

## 0.0.17 — 2026-12-26

### Repository details page (app)

- **Double-click** a repository or **Details** in the ⋯ menu / right-click:
  the details open in a full page, with the header back button like the
  releases.
- Content: icon, name, path, server / category / language chips, **full
  description**, **`git clone` command** with copy button, **latest release
  notes** (tag, name, date, release and asset counts) and access to all
  releases.
- Buttons: **Releases**, **Refresh**, **Edit**, **Delete** (after
  confirmation, then back to the list) and Open on the server.

## 0.0.12 — 2026-12-26

### Release notes: the real changelog after an update

- **Cause**: during an update of a user install, the release notes were
  looked up in `app/` inside the archive, but they sit at its root. The
  installed file stayed at the one from the first install, so an old
  changelog was shown.
- **Fix**: the archive now also contains `CHANGELOG.md`, `CHANGELOG_en.md`
  and `LICENSE` inside `app/`. Already installed versions (including 0.0.11)
  therefore copy them when updating to 0.0.12.
- The update code also looks for these files at the archive root.

## 0.0.11 — 2026-12-26

### Git repositories: airier and clearer interface

- **Gap** between the category sidebar and the repository list: 18 px left
  margin on the content, the sidebar no longer touches the separator.
- **Tiles view**: at most 3 cards per row, 14 px spacing, larger cards
  (280 px minimum) with icon, name, path, 2-line description, server,
  category and language chips, release summary and a full-width Releases
  button.
- **List view**: each row is reorganised into readable columns: icon, name,
  path, description, chips, then a right-aligned column for the latest
  release, its date, release and asset counts, and finally the Releases
  button, Edit and the menu. Larger margins and spacing, long texts
  shortened with a tooltip.
- **Table view**: larger row margins and spacing, wider columns, errors
  shortened with a tooltip.
- **Sidebar**: taller, rounded category buttons.

## 0.0.10 — 2026-12-26

### Git table view: row height

- The table view no longer uses an inner scroll area: the page already
  scrolls. Rows get their normal height again and the table fills the full
  window width.

## 0.0.9 — 2026-12-26

### Git fixes and reading comfort

- **Table view (app)**: the sidebar keeps a fixed width and the table fills
  the remaining width. Columns are adjusted and long texts are shortened
  with a tooltip. The table no longer squeezes into a corner of the page.
- **Repository releases**: they now open in a **full page** with the header
  back button (like the changelog) instead of a window. The Refresh button
  stays available in the header.
- **Double launch**: after an update, a double launch within 12 seconds of
  startup is ignored. The window no longer opens twice, even when an older
  version relaunches the app twice.

## 0.0.8 — 2026-12-26

### Git repositories: new menu in the app and the web page

- **Git menu** in the GTK sidebar **and** in the web page: each repository
  has its own **custom icon** (emoji) and a **server badge** (🐙 GitHub,
  🦊 GitLab, 🍵 Gitea, 🛠️ Forgejo).
- **GitHub, GitLab, Gitea and Forgejo repositories** (automatic detection
  from the address, self-hosted hosts accepted: Gitea, Forgejo, GitLab,
  GitHub Enterprise). Fully **editable repositories**: address, server, host,
  name, description, icon, colour, category, favourite; **duplicate**,
  **delete** (after confirmation), **move** to another category ("Move to"
  submenu), copy the link or the `git clone` command, open on the server,
  refresh one repository or **refresh all**.
- **Releases and assets**: releases window (notes, date, "Latest" badge,
  pre-release), **download of the chosen asset** through the download manager
  (the server token is passed to the download for private repositories),
  copy an asset link, local release cache kept when the network fails (clear
  messages: 401, 403, rate limit…).
- **Categories and subcategories**: unlimited tree, icon and colour, create,
  edit, delete (repositories and subcategories move up to the parent
  category), category filter that includes subcategories, guided move
  submenu, safeguards (duplicates, cycles forbidden).
- **Three views**: tiles, compact list and table (remembered on the web
  page), **search**, **server** filter, favourites, "No category".
- **Access tokens per server and per host**: add, edit (keep the existing
  token), **test** (real request to the server), delete, masked display
  (`••••1234`), stored locally with mode 600
  (`~/.local/state/ps5-download-manager/git_repos.json`), never sent back to
  the web page. A token lifts request limits and opens private repositories.
- Interface: category sidebar, popup menus with submenus (right-click,
  Enter / Esc keys), animated windows, dark mode, RTL, mobile; dashboard
  with the **Git repositories** row and a quick button.
- All 13 languages completed (new `git.*`, `nav.git` keys).

### Fix: app started twice after an update

- The automatic update restarted the app **twice**: the restart request was
  handled both by the application and by the main window. Only one restart
  is now requested and `restart_app()` is idempotent (a double call restarts
  only once).
- The "restart automatically" option is respected: when disabled, a message
  simply asks to restart the app by hand.

## 0.0.7 — 2026-12-26

### FTP: the same new interface in the application window

- The **FTP** page of the GTK window is redone like the web page:
  - **servers in tiles or list**, search, custom icon (emoji) and accent
    color, **Connect** button, ⋯ menu and **right-click** (Connect, Test
    connection, Edit, Duplicate, Copy address, Delete);
  - **explorer** local / remote after **Connect**: clickable breadcrumbs,
    file-type icons, size, date, permissions, ⋯ button and **right-click** on
    each row or on the folder;
  - **rename**, **permissions (chmod)** (r/w/x boxes, octal code, presets),
    **upload** and **download** files and folders, **new folder**, **delete**
    (whole folder after confirmation), **copy path**, **open in file
    manager**;
  - site window with icon, color and **Test connection**.

## 0.0.6 — 2026-12-26

### FTP redesigned in two steps

- **Server manager**: nice tiles or compact list (your choice, remembered),
  search, custom icon (emoji) and accent color. Add, edit, test connection,
  duplicate, delete, copy address; right-click or animated ⋯ menu on each
  server.
- **Explorer** after **Connect**: local and remote panes with breadcrumbs,
  file-type icons, size, date, permissions, ⋮ button and **right-click** for
  every command: open, upload, download, new folder, refresh, rename,
  **permissions (chmod)** with r/w/x boxes, octal code and presets, copy path,
  open in file manager, delete.
- Uploading and deleting whole **folders**; local create, rename, chmod and
  delete too.
- Animated popup menus and windows, Enter / F2 / Del / Esc shortcuts.
- Fix: FTP network errors now show a readable message (before: internal
  error on a refused connection).

## 0.0.5 — 2026-12-26

### Fix: libtorrent package on Fedora

- The Fedora package with the Python bindings for libtorrent is
  **`rb_libtorrent-python3`** (not `python3-libtorrent`, which does not exist).
  The automatic install, the **Install missing tools** button and the help
  message now use the right name.
- If the Fedora package fails, a last try installs `libtorrent` from PyPI in
  the user folder (`pip --user`), without a password.

## 0.0.4 — 2026-12-26

### Web page: libtorrent and tools

- The dashboard shows **Install missing tools** when yt-dlp, ffmpeg or
  libtorrent is missing. One click installs them (one single password prompt),
  without restarting the app.
- The torrent engine loads libtorrent as soon as it is installed, without a
  restart.
- If libtorrent fails to load, the reason shows on hover over the line.

### Web page: theme

- 🎨 button in the top bar: colour (blue, purple, green, orange, red, pink)
  and appearance (system, light, dark) for the web page only. The choice is
  kept in the browser, without touching the app theme.

## 0.0.3 — 2026-12-26

### Wider window

- Downloads, Torrents and FTP pages use the full window width (24 px margin).
  Text pages (Home, History) stay centred at 980 px.
- FTP: both panes (local / remote) share the width in equal parts at open.

### History

- **Clear history** button at the top of the History page, with confirmation;
  files stay on the disk. The top-bar trash button also asks for confirmation.

### Web page

- New **dashboard**: status banner (version, update, account), indicators
  (active downloads, torrents, total speed, history), quick actions, tool
  status (yt-dlp, ffmpeg, libtorrent, FTP), active transfers and recent
  history.
- The **Actions** tab is removed: actions are in the dashboard quick actions
  and in the Downloads and Torrents toolbars.

### One-shot install

- One single password prompt for all missing packages (interface and tools
  together).
- If the grouped install fails, per-package retries run in the same admin
  session, without asking for the password again.

## 0.0.2 — 2026-12-26

### Automatic tool install

- `install.sh` also installs `python3-libtorrent`, `yt-dlp`, `ffmpeg` and
  `megatools`, in addition to GTK 4, Libadwaita and PyGObject.
- If the grouped install fails (for example `ffmpeg` without RPM Fusion), each
  package is retried alone, so the others are installed anyway.
- At app start and after an update, missing tools are installed automatically
  (`pkexec` + `dnf`).
- `--deps` lists missing packages and tools; `--install-deps` installs them
  all.

### Automatic update

- Version 0.0.2: version 0.0.1 will offer this update.
- Without a published GitHub release, the app installs the archive of the
  `main` branch, then the missing tools.

### Downloads and Torrents pages

- Toolbar: Add URL / torrent, Start Queue, Stop Queue, Stop All, Open Folder,
  Settings.
- Table with checkboxes, file type icon, name and type, size, status with a
  coloured progress bar, speed, time left and relative date added.
- Multi-selection: resume, pause, remove from list, delete files.
- Footer: item count and total speed.
- Same look in the GTK window and on the web page.

### Remove or delete

- **Remove** takes the item out of the list and keeps the downloaded file.
- **Delete** removes the file from disk after confirmation, then removes the
  item from the list.
- "Remove finished from the list" no longer deletes any file.
- Torrents: **Remove** keeps the files, **Delete** removes the downloaded
  files.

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

### Table, statistics and fix

- **Fix**: the "Open folder" button in the window opens the configured folder
  (no longer the default folder). More reliable opening (`Gio.AppInfo`, then
  `xdg-open`).
- Downloads shown as a **table**: icon, name, status, progress, size, speed,
  Start / Stop / Delete buttons.
- **Information panel**: total speed, active, finished, received data, remaining
  size.
- Type choice on add: automatic, video (best, 1080p, 720p, 480p), MP3 or FLAC
  audio.
- **Web page**: download table, statistics, type choice, bulk actions,
  settings grouped by category.

### FTP

- **FTP tab** with a site manager (name, server, port, user, password, FTPS,
  passive mode, starting folder); passwords stored in
  `~/.local/state/ps5-download-manager/ftp_sites.json` (mode 600).
- **Two-pane view**: local folders on the left, remote folders on the right;
  navigation, new folder, delete, upload and download.
- Direct `ftp://` addresses still go through the download manager.

### Torrents

- **Torrents tab**: magnet links, `.torrent` files, table (name, progress,
  size, speed), pause, resume, remove, statistics.
- Optional **libtorrent** engine (`python3-libtorrent`); torrents are saved and
  started again at launch.

### Video and streaming

- **YouTube** and video sites through **yt-dlp** (4K to 360p quality, audio
  only MP3 / FLAC / M4A).
- **MP4** conversion with **ffmpeg** when needed.

### File hosts

- Pages from **gofile.io**, **mediafire.com**, **akirabox.com**,
  **vikingfile.com** and **mega.nz** (`megatools`) are resolved before
  download.
- Optional Gofile token in HTTP settings.

### Settings by category

- New sections: **HTTP** (User-Agent, retries, Gofile token), **FTP** (passive
  mode, timeout), **Torrents** (port, sharing, peers), **Video** (quality,
  audio format, MP4 conversion).
