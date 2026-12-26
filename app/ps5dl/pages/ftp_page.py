"""Page FTP : gestionnaire de serveurs puis explorateur local / distant.

Étape 1 : les serveurs enregistrés, en tuiles ou en liste, avec recherche,
icône et couleur personnalisables, test de connexion, modification,
duplication et suppression. Un clic droit (ou le bouton ⋯) ouvre le menu.

Étape 2 : après « Connecter », l'explorateur montre les dossiers locaux à
gauche et ceux du serveur à droite, avec fil d'Ariane, menus d'actions
(clic droit ou bouton ⋯ sur chaque ligne) : ouvrir, envoyer, télécharger,
nouveau dossier, renommer, permissions (chmod), copier le chemin, supprimer.
"""

from __future__ import annotations

import re
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

from .. import i18n  # noqa: E402
from ..ftp import FtpError  # noqa: E402
from .common import WidePage, icon_button, open_folder  # noqa: E402
from .downloads import human_size  # noqa: E402

# Couleurs d'accent proposées pour un serveur : (code hexadécimal, classe CSS).
COLOR_CHOICES = (
    ("", ""),
    ("#3584e4", "c-blue"),
    ("#8b6cf6", "c-violet"),
    ("#e0567a", "c-rose"),
    ("#f0a020", "c-amber"),
    ("#26a269", "c-green"),
    ("#14a3b8", "c-teal"),
    ("#64748b", "c-slate"),
)
COLOR_CLASSES = {hex_value: css for hex_value, css in COLOR_CHOICES if hex_value}

ICON_CHOICES = ("🌐", "🖥️", "🗄️", "📡", "🔐", "☁️", "🏠", "🎮", "🎬", "🎵", "📦", "⚡", "🛠️", "🧪", "🏢", "🔒")
CHMOD_PRESETS = ("644", "755", "600", "700", "775", "777")

FILE_ICONS = {
    "image": ("png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "ico"),
    "video": ("mp4", "mkv", "avi", "mov", "webm", "ts", "m2ts"),
    "audio": ("mp3", "flac", "wav", "ogg", "m4a", "aac"),
    "archive": ("zip", "rar", "7z", "tar", "gz", "xz", "bz2"),
    "app": ("pkg", "exe", "run", "appimage", "deb", "rpm"),
    "text": ("json", "js", "ts", "py", "sh", "html", "css", "xml", "yml", "yaml", "txt", "md"),
}
FILE_ICON_NAMES = {
    "image": "image-x-generic-symbolic",
    "video": "video-x-generic-symbolic",
    "audio": "audio-x-generic-symbolic",
    "archive": "package-x-generic-symbolic",
    "app": "application-x-executable-symbolic",
    "text": "text-x-generic-symbolic",
}


def _clear(box: Gtk.Widget) -> None:
    child = box.get_first_child()
    while child is not None:
        next_child = child.get_next_sibling()
        box.remove(child)
        child = next_child


def _file_type(entry: dict) -> str:
    if entry.get("is_dir"):
        return "dir"
    name = str(entry.get("name") or "").lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    for kind, extensions in FILE_ICONS.items():
        if ext in extensions:
            return kind
    return "other"


def _file_icon(entry: dict) -> str:
    kind = _file_type(entry)
    if kind == "dir":
        return "folder-symbolic"
    return FILE_ICON_NAMES.get(kind, "text-x-generic-symbolic")


def _file_emoji(entry: dict) -> str:
    return {
        "dir": "📁",
        "image": "🖼️",
        "video": "🎬",
        "audio": "🎵",
        "archive": "🗜️",
        "app": "📦",
        "text": "📜",
    }.get(_file_type(entry), "📄")


def _date(stamp) -> str:
    try:
        value = int(stamp or 0)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    import time as _time

    try:
        return _time.strftime("%d/%m/%y %H:%M", _time.localtime(value))
    except (OverflowError, OSError, ValueError):
        return ""


def _parent_path(side: str, path: str) -> str:
    current = str(path or "/").replace("\\", "/").rstrip("/")
    if not current:
        return "/"
    index = current.rfind("/")
    parent = current[:index] if index > 0 else "/"
    return parent or "/"


def _join_path(directory: str, name: str) -> str:
    base = str(directory or "/").strip().rstrip("/")
    leaf = str(name).strip().lstrip("/")
    return f"{base}/{leaf}" if base else f"/{leaf}"


def _mode_short(entry: dict) -> str:
    mode = str(entry.get("mode") or "")
    return mode[-3:] if re.fullmatch(r"[0-7]{3,4}", mode) else ""


class SiteDialog(Adw.Window):
    """Fenêtre d'ajout / modification d'un site FTP."""

    def __init__(self, parent, site: dict | None, on_save, manager=None) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=i18n.T("ftp.site.edit" if site else "ftp.site.new"),
            default_width=520,
            default_height=680,
        )
        self.on_save = on_save
        self.manager = manager
        self.site = dict(site or {})
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        cancel_button = Gtk.Button(label=i18n.T("common.cancel"))
        cancel_button.connect("clicked", lambda *_: self.close())
        save_button = Gtk.Button(label=i18n.T("common.save"), css_classes=["suggested-action"])
        save_button.connect("clicked", lambda *_: self._save())
        header.pack_start(cancel_button)
        header.pack_end(save_button)
        toolbar.add_top_bar(header)

        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=i18n.T("ftp.site.group"))
        self.name_row = Adw.EntryRow(title=i18n.T("ftp.site.name"))
        self.host_row = Adw.EntryRow(title=i18n.T("ftp.site.host"))
        self.port_row = Adw.SpinRow(
            title=i18n.T("ftp.site.port"),
            adjustment=Gtk.Adjustment(
                lower=1,
                upper=65535,
                step_increment=1,
                page_increment=10,
                value=float(self.site.get("port") or 21),
            ),
            digits=0,
            climb_rate=1.0,
        )
        self.user_row = Adw.EntryRow(title=i18n.T("ftp.site.user"))
        self.password_row = self._password_row()
        self.tls_row = Adw.SwitchRow(title=i18n.T("ftp.site.tls"))
        self.passive_row = Adw.SwitchRow(title=i18n.T("ftp.site.passive"))
        self.remote_row = Adw.EntryRow(title=i18n.T("ftp.site.remote_dir"))
        self.icon_row = Adw.EntryRow(title=i18n.T("ftp.site.icon"))
        self.icon_row.set_text(str(self.site.get("icon") or "🌐"))
        self.icon_row.set_max_length(8)
        self.color_row = Adw.ComboRow(title=i18n.T("ftp.site.color"))
        color_labels = [i18n.T("ftp.site.color.default")] + [code for code, _css in COLOR_CHOICES[1:]]
        self.color_row.set_model(Gtk.StringList.new(color_labels))
        current_color = str(self.site.get("color") or "")
        color_index = 0
        for index, (code, _css) in enumerate(COLOR_CHOICES):
            if code == current_color:
                color_index = index
                break
        try:
            self.color_row.set_selected(color_index)
        except Exception:  # noqa: BLE001
            pass
        for row in (
            self.name_row,
            self.host_row,
            self.port_row,
            self.user_row,
            self.password_row,
            self.tls_row,
            self.passive_row,
            self.remote_row,
            self.icon_row,
            self.color_row,
        ):
            group.add(row)
        page.add(group)

        if site and site.get("id") and manager is not None:
            test_group = Adw.PreferencesGroup()
            self.test_status = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"], wrap=True)
            test_button = Gtk.Button(label=i18n.T("ftp.site.test"), icon_name="network-transmit-receive-symbolic")
            test_button.connect("clicked", lambda *_: self._test())
            test_button.set_sensitive(False)
            test_box = Gtk.Box(spacing=8, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
            test_box.append(self.test_status)
            test_box.append(Gtk.Box(hexpand=True))
            test_box.append(test_button)
            holder = Adw.PreferencesRow(activatable=False)
            holder.set_child(test_box)
            test_group.add(holder)
            page.add(test_group)
        else:
            self.test_status = None

        toolbar.set_content(page)
        self.set_content(toolbar)

        self.name_row.set_text(str(self.site.get("name") or ""))
        self.host_row.set_text(str(self.site.get("host") or ""))
        self.user_row.set_text(str(self.site.get("user") or ""))
        self.tls_row.set_active(bool(self.site.get("tls")))
        self.passive_row.set_active(bool(self.site.get("passive", True)))
        self.remote_row.set_text(str(self.site.get("remote_dir") or "/"))
        if site and site.get("password"):
            self.password_row.set_text(str(site["password"]))

    def _test(self) -> None:
        if self.test_status is None or self.manager is None:
            return
        self.test_status.set_text(i18n.T("ftp.site.testing"))

        def worker() -> None:
            try:
                path = self.manager.test_site(str(self.site.get("id") or ""))
            except FtpError as exc:
                GLib.idle_add(self._test_done, False, str(exc))
                return
            GLib.idle_add(self._test_done, True, str(path or "/"))

        threading.Thread(target=worker, daemon=True).start()

    def _test_done(self, ok: bool, text: str) -> bool:
        if self.test_status is None:
            return False
        if ok:
            self.test_status.set_text("✓ " + i18n.T("ftp.site.test.ok", path=text))
        else:
            self.test_status.set_text("✕ " + i18n.T("ftp.site.test.fail", error=text))
        return False

    @staticmethod
    def _password_row():
        try:
            return Adw.PasswordEntryRow(title=i18n.T("ftp.site.password"))
        except Exception:  # noqa: BLE001 - libadwaita plus ancienne
            row = Adw.EntryRow(title=i18n.T("ftp.site.password"))
            try:
                row.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            except Exception:  # noqa: BLE001
                pass
            return row

    def _save(self) -> None:
        try:
            color_index = int(self.color_row.get_selected())
        except Exception:  # noqa: BLE001
            color_index = 0
        if color_index < 0 or color_index >= len(COLOR_CHOICES):
            color_index = 0
        data = {
            "id": str(self.site.get("id") or ""),
            "name": self.name_row.get_text().strip(),
            "host": self.host_row.get_text().strip(),
            "port": int(self.port_row.get_value()),
            "user": self.user_row.get_text().strip(),
            "password": self.password_row.get_text(),
            "tls": bool(self.tls_row.get_active()),
            "passive": bool(self.passive_row.get_active()),
            "remote_dir": self.remote_row.get_text().strip() or "/",
            "icon": self.icon_row.get_text().strip() or "🌐",
            "color": COLOR_CHOICES[color_index][0],
        }
        if self.on_save(data):
            self.close()


class FTPPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title=i18n.T("nav.ftp"), tag="ftp")
        self.window = window
        self.controller = window.controller
        self.manager = window.controller.ftp
        self._sites: list[dict] = []
        self._site_id = ""
        self._connected = False
        self._view_mode = "tiles"
        self._filter = ""
        self.local_path = str(self.manager.local_dir())
        self.remote_path = "/"
        self.local_entries: list[dict] = []
        self.remote_entries: list[dict] = []
        self.local_selected: dict | None = None
        self.remote_selected: dict | None = None
        self._remote_token = 0
        self._remote_loading = False
        self._remote_error = ""
        self._paned_sized = False
        self._updating_lists = False

        # Widgets de la vue serveurs.
        self.sites_holder: Gtk.Box | None = None
        self.search_entry: Gtk.SearchEntry | None = None
        self.count_label: Gtk.Label | None = None
        self.view_buttons: dict[str, Gtk.ToggleButton] = {}
        # Widgets de l'explorateur.
        self.local_list: Gtk.ListBox | None = None
        self.remote_list: Gtk.ListBox | None = None
        self.local_crumbs: Gtk.Box | None = None
        self.remote_crumbs: Gtk.Box | None = None
        self.local_info: Gtk.Label | None = None
        self.remote_info: Gtk.Label | None = None
        self.upload_button: Gtk.Button | None = None
        self.download_button: Gtk.Button | None = None
        self.conn_title: Gtk.Label | None = None
        self.conn_sub: Gtk.Label | None = None
        self.conn_site_icon: Gtk.Label | None = None
        self._paned: Gtk.Paned | None = None
        self._active_popover: Gtk.Popover | None = None

        self.header_buttons = [
            ("view-refresh-symbolic", i18n.T("ftp.refresh"), self.refresh),
        ]

        self.page = WidePage()
        self.holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.page.add(self.holder)
        self.set_child(self.page)

        self.refresh()

    # ------------------------------------------------------------------ outils
    def _toast(self, message: str) -> None:
        self.window.toast(message)

    def _copy(self, text: str) -> None:
        value = str(text or "")
        try:
            clipboard = Gdk.Display.get_default().get_clipboard()
            clipboard.set(value)
        except Exception:  # noqa: BLE001
            pass
        self._toast(i18n.T("ftp.site.copied", text=value))

    def _style_site_icon(self, label: Gtk.Label, site: dict) -> None:
        label.set_text(str(site.get("icon") or "🌐"))
        for css in COLOR_CLASSES.values():
            label.remove_css_class(css)
        css = COLOR_CLASSES.get(str(site.get("color") or ""))
        if css:
            label.add_css_class(css)

    def _site_icon(self, site: dict, small: bool = False) -> Gtk.Label:
        icon = Gtk.Label(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        icon.add_css_class("ps5-ftp-icon")
        if small:
            icon.add_css_class("small")
        self._style_site_icon(icon, site)
        return icon

    def _chip(self, text: str) -> Gtk.Label:
        label = Gtk.Label(label=text, css_classes=["caption", "ps5-ftp-chip"], valign=Gtk.Align.CENTER)
        return label

    # ----------------------------------------------------------- menus popup
    def _fill_popover_box(self, popover: Gtk.Popover, box: Gtk.Box, items: list) -> None:
        _clear(box)
        for item in items:
            if item is None:
                box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
                continue
            icon_name, label, callback = item[0], item[1], item[2]
            extra_css = item[3] if len(item) > 3 else None
            button = Gtk.Button(css_classes=["flat"])
            content = Gtk.Box(spacing=10)
            if icon_name:
                image = Gtk.Image.new_from_icon_name(icon_name)
                image.set_pixel_size(16)
                content.append(image)
            text = Gtk.Label(label=label, xalign=0, hexpand=True)
            content.append(text)
            button.set_child(content)
            if extra_css:
                button.add_css_class(extra_css)
            button.connect("clicked", lambda _b, cb=callback, pop=popover: _pop_and_call(pop, cb))
            box.append(button)

    def _make_popover(self, build_items) -> Gtk.Popover:
        popover = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        popover.set_child(box)

        def _on_show(*_args) -> None:
            self._fill_popover_box(popover, box, list(build_items() or []))

        popover.connect("show", _on_show)
        return popover

    def _menu_button(self, build_items, tooltip: str) -> Gtk.MenuButton:
        popover = self._make_popover(build_items)
        button = Gtk.MenuButton(
            icon_name="view-more-symbolic",
            tooltip_text=tooltip,
            popover=popover,
            valign=Gtk.Align.CENTER,
            css_classes=["flat"],
        )
        return button

    def _popover_at(self, anchor: Gtk.Widget, build_items) -> None:
        """Ouvre le menu au clic droit, ancré sur le widget touché."""
        if self._active_popover is not None:
            try:
                self._active_popover.popdown()
            except Exception:  # noqa: BLE001
                pass
            self._active_popover = None
        try:
            popover = self._make_popover(build_items)
            popover.set_parent(anchor)
            popover.connect("closed", lambda pop: self._drop_popover(pop))
            self._active_popover = popover
            popover.popup()
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _drop_popover(popover: Gtk.Popover) -> None:
        try:
            popover.unparent()
        except Exception:  # noqa: BLE001
            pass

    def _right_click(self, widget: Gtk.Widget, build_items, before=None) -> None:
        gesture = Gtk.GestureClick(button=3)

        def _pressed(_gesture, _n_press, _x, _y) -> None:
            if before is not None:
                try:
                    before()
                except Exception:  # noqa: BLE001
                    pass
            self._popover_at(widget, build_items)

        gesture.connect("pressed", _pressed)
        widget.add_controller(gesture)

    def _double_click(self, widget: Gtk.Widget, callback) -> None:
        gesture = Gtk.GestureClick(button=1)
        gesture.connect("pressed", lambda _g, n_press, _x, _y: callback() if n_press == 2 else None)
        widget.add_controller(gesture)

    # ------------------------------------------------------------------ sites
    def _current_site(self) -> dict | None:
        for site in self._sites:
            if str(site.get("id")) == str(self._site_id):
                return site
        return None

    def _reload_sites(self, keep: str | None = None) -> None:
        """Recharge les sites enregistrés (appelé aussi après un changement)."""
        try:
            self._sites = self.manager.sites(mask=True)
        except FtpError:
            self._sites = []
        wanted = keep if keep is not None else self._site_id
        if any(str(site.get("id")) == str(wanted) for site in self._sites):
            self._site_id = str(wanted)
        elif self._sites:
            self._site_id = str(self._sites[0].get("id"))
        else:
            self._site_id = ""
        if self._connected:
            self._update_conn_bar()
        elif self.sites_holder is not None:
            self._render_sites()

    def _site_menu_items(self, site: dict) -> list:
        return [
            ("media-playback-start-symbolic", i18n.T("ftp.site.connect"), lambda: self._connect(site)),
            ("network-transmit-receive-symbolic", i18n.T("ftp.site.test"), lambda: self._test_site(site)),
            ("document-edit-symbolic", i18n.T("ftp.site.edit"), lambda: self._edit_site(site)),
            ("edit-copy-symbolic", i18n.T("ftp.site.duplicate"), lambda: self._duplicate_site(site)),
            (
                "edit-copy-symbolic",
                i18n.T("ftp.site.copy_host"),
                lambda: self._copy(f"{site.get('host')}:{site.get('port')}"),
            ),
            None,
            (
                "user-trash-symbolic",
                i18n.T("ftp.site.delete"),
                lambda: self._delete_site(site),
                "destructive-action",
            ),
        ]

    def _site_tags(self, site: dict) -> Gtk.Box:
        tags = Gtk.Box(spacing=6)
        if site.get("tls"):
            tags.append(self._chip("🔒 FTPS"))
        if site.get("passive", True):
            tags.append(self._chip(i18n.T("ftp.site.passive")))
        tags.append(self._chip(str(site.get("remote_dir") or "/")))
        return tags

    def _site_card(self, site: dict) -> Gtk.Widget:
        card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            css_classes=["card", "ps5-ftp-card"],
            width_request=240,
            hexpand=True,
            margin_top=4,
            margin_bottom=4,
            margin_start=4,
            margin_end=4,
        )
        top = Gtk.Box(spacing=10)
        top.append(self._site_icon(site))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        name = Gtk.Label(label=str(site.get("name") or site.get("host") or ""), xalign=0, css_classes=["heading"])
        name.set_ellipsize(Pango.EllipsizeMode.END)
        sub = Gtk.Label(
            label=f"{site.get('user') or 'anonymous'}@{site.get('host')}:{site.get('port')}",
            xalign=0,
            css_classes=["dim-label", "caption"],
        )
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        text.append(name)
        text.append(sub)
        top.append(text)
        top.append(
            self._menu_button(
                lambda s=site: self._site_menu_items(s),
                i18n.T("ftp.site.more"),
            )
        )
        card.append(top)
        card.append(self._site_tags(site))
        actions = Gtk.Box(spacing=6)
        connect_button = Gtk.Button(label=i18n.T("ftp.site.connect"), icon_name="media-playback-start-symbolic")
        connect_button.add_css_class("suggested-action")
        connect_button.set_hexpand(True)
        connect_button.connect("clicked", lambda *_, s=site: self._connect(s))
        actions.append(connect_button)
        actions.append(icon_button("document-edit-symbolic", i18n.T("ftp.site.edit"), lambda s=site: self._edit_site(s)))
        card.append(actions)
        self._right_click(card, lambda s=site: self._site_menu_items(s))
        self._double_click(card, lambda s=site: self._connect(s))
        return card

    def _site_row(self, site: dict) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow(activatable=False)
        box = Gtk.Box(spacing=10, margin_start=10, margin_end=10, margin_top=8, margin_bottom=8)
        box.append(self._site_icon(site, small=True))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        name = Gtk.Label(label=str(site.get("name") or site.get("host") or ""), xalign=0, css_classes=["heading"])
        name.set_ellipsize(Pango.EllipsizeMode.END)
        sub = Gtk.Label(
            label=f"{site.get('user') or 'anonymous'}@{site.get('host')}:{site.get('port')} · {site.get('remote_dir') or '/'}",
            xalign=0,
            css_classes=["dim-label", "caption"],
        )
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        text.append(name)
        text.append(sub)
        box.append(text)
        box.append(self._site_tags(site))
        connect_button = Gtk.Button(label=i18n.T("ftp.site.connect"), icon_name="media-playback-start-symbolic")
        connect_button.add_css_class("suggested-action")
        connect_button.set_valign(Gtk.Align.CENTER)
        connect_button.connect("clicked", lambda *_, s=site: self._connect(s))
        box.append(connect_button)
        box.append(icon_button("document-edit-symbolic", i18n.T("ftp.site.edit"), lambda s=site: self._edit_site(s)))
        box.append(self._menu_button(lambda s=site: self._site_menu_items(s), i18n.T("ftp.site.more")))
        row.set_child(box)
        self._right_click(row, lambda s=site: self._site_menu_items(s))
        return row

    def _render_sites(self) -> None:
        if self.sites_holder is None:
            return
        _clear(self.sites_holder)
        query = self._filter.strip().lower()
        sites = [
            site
            for site in self._sites
            if not query
            or any(
                query in str(site.get(field) or "").lower()
                for field in ("name", "host", "user")
            )
        ]
        if self.count_label is not None:
            self.count_label.set_text(i18n.T("ftp.sites.count", count=len(self._sites)))
        if not self._sites:
            empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, css_classes=["card"], margin_top=8, margin_bottom=8)
            empty.set_halign(Gtk.Align.CENTER)
            empty.set_valign(Gtk.Align.START)
            empty.set_margin_top(24)
            art = Gtk.Label(label="📡", css_classes=["ps5-ftp-empty-art"])
            title = Gtk.Label(label=i18n.T("ftp.sites.empty.title"), css_classes=["title-3"])
            sub = Gtk.Label(
                label=i18n.T("ftp.sites.empty.sub"),
                css_classes=["dim-label"],
                wrap=True,
                justify=Gtk.Justification.CENTER,
                max_width_chars=42,
            )
            add_button = Gtk.Button(label=i18n.T("ftp.site.new"), icon_name="list-add-symbolic")
            add_button.add_css_class("suggested-action")
            add_button.set_halign(Gtk.Align.CENTER)
            add_button.connect("clicked", lambda *_: self._edit_site(None))
            for widget in (art, title, sub, add_button):
                empty.append(widget)
            wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            wrapper.set_halign(Gtk.Align.CENTER)
            wrapper.set_hexpand(True)
            wrapper.append(empty)
            self.sites_holder.append(wrapper)
            return
        if not sites:
            label = Gtk.Label(label=i18n.T("ftp.sites.search"), css_classes=["dim-label"], margin_top=24, margin_bottom=24)
            self.sites_holder.append(label)
            return
        if self._view_mode == "list":
            listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
            for site in sites:
                listbox.append(self._site_row(site))
            self.sites_holder.append(listbox)
        else:
            flow = Gtk.FlowBox()
            flow.set_selection_mode(Gtk.SelectionMode.NONE)
            flow.set_homogeneous(True)
            flow.set_valign(Gtk.Align.START)
            flow.set_column_spacing(8)
            flow.set_row_spacing(8)
            try:
                flow.set_min_children_per_line(1)
                flow.set_max_children_per_line(4)
            except Exception:  # noqa: BLE001
                pass
            for site in sites:
                flow.append(self._site_card(site))
            self.sites_holder.append(flow)

    def _build_sites_view(self) -> Gtk.Widget:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        top = Gtk.Box(spacing=8, margin_top=4)
        self.search_entry = Gtk.SearchEntry(
            placeholder_text=i18n.T("ftp.sites.search"), hexpand=True, valign=Gtk.Align.CENTER
        )
        self.search_entry.set_text(self._filter)
        self.search_entry.connect("search-changed", self._on_search_changed)
        top.append(self.search_entry)

        switcher = Gtk.Box(css_classes=["linked"], valign=Gtk.Align.CENTER)
        self.view_buttons = {}
        for mode, icon_name, key in (
            ("tiles", "view-grid-symbolic", "ftp.view.tiles"),
            ("list", "view-list-symbolic", "ftp.view.list"),
        ):
            button = Gtk.ToggleButton(icon_name=icon_name, tooltip_text=i18n.T(key))
            button.set_active(mode == self._view_mode)
            button.connect("toggled", self._on_view_toggled, mode)
            switcher.append(button)
            self.view_buttons[mode] = button
        top.append(switcher)

        new_button = Gtk.Button(label=i18n.T("ftp.site.new"), icon_name="list-add-symbolic")
        new_button.add_css_class("suggested-action")
        new_button.set_valign(Gtk.Align.CENTER)
        new_button.connect("clicked", lambda *_: self._edit_site(None))
        top.append(new_button)
        root.append(top)

        self.count_label = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
        root.append(self.count_label)
        self.sites_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.append(self.sites_holder)
        self._render_sites()
        return root

    def _on_search_changed(self, entry) -> None:
        self._filter = str(entry.get_text() or "")
        self._render_sites()

    def _on_view_toggled(self, button, mode: str) -> None:
        if not button.get_active():
            return
        self._view_mode = mode
        for other_mode, other in self.view_buttons.items():
            if other_mode != mode:
                other.set_active(False)
        self._render_sites()

    def _show_sites(self) -> None:
        self._connected = False
        self._active_popover = None
        self._clear_browser_refs()
        _clear(self.holder)
        self.holder.append(self._build_sites_view())

    def _clear_browser_refs(self) -> None:
        self.local_list = None
        self.remote_list = None
        self.local_crumbs = None
        self.remote_crumbs = None
        self.local_info = None
        self.remote_info = None
        self.upload_button = None
        self.download_button = None
        self.conn_title = None
        self.conn_sub = None
        self.conn_site_icon = None
        self._paned = None
        self._paned_sized = False

    # ------------------------------------------------------------------ sites : actions
    def _edit_site(self, site: dict | None) -> None:
        full = None
        if site is not None:
            try:
                full = self.manager.site(str(site.get("id")))
            except FtpError as exc:
                self._toast(str(exc))
                return

        def save(data: dict) -> bool:
            try:
                saved = self.manager.save_site(data)
            except FtpError as exc:
                self._toast(str(exc))
                return False
            self._site_id = str(saved.get("id"))
            self._reload_sites(self._site_id)
            if self._connected:
                self._update_conn_bar()
            elif self.sites_holder is not None:
                self._render_sites()
            self._toast(i18n.T("ftp.site.saved"))
            return True

        dialog = SiteDialog(self.window, full, save, manager=self.manager)
        dialog.present()

    def _duplicate_site(self, site: dict) -> None:
        try:
            copy = self.manager.duplicate_site(str(site.get("id")))
        except FtpError as exc:
            self._toast(str(exc))
            return
        self._site_id = str(copy.get("id"))
        self._reload_sites(self._site_id)
        if self.sites_holder is not None and not self._connected:
            self._render_sites()
        self._toast(i18n.T("ftp.site.saved"))

    def _delete_site(self, site: dict) -> None:
        name = str(site.get("name") or site.get("host") or "")
        site_id = str(site.get("id"))

        def remove() -> None:
            try:
                self.manager.delete_site(site_id)
            except FtpError as exc:
                self._toast(str(exc))
                return
            if self._connected and str(self._site_id) == site_id:
                self._disconnect()
            self._site_id = ""
            self._reload_sites("")
            if self.sites_holder is not None and not self._connected:
                self._render_sites()
            self._toast(i18n.T("ftp.site.deleted", name=name))

        self.window.confirm(
            i18n.T("ftp.site.delete.title"),
            i18n.T("ftp.site.delete.body", name=name),
            i18n.T("ftp.site.delete"),
            remove,
        )

    def _test_site(self, site: dict) -> None:
        self._toast(i18n.T("ftp.site.testing"))

        def worker() -> None:
            try:
                path = self.manager.test_site(str(site.get("id")))
            except FtpError as exc:
                GLib.idle_add(self._test_site_done, False, str(exc))
                return
            GLib.idle_add(self._test_site_done, True, str(path or "/"))

        threading.Thread(target=worker, daemon=True).start()

    def _test_site_done(self, ok: bool, text: str) -> bool:
        if ok:
            self._toast(i18n.T("ftp.site.test.ok", path=text))
        else:
            self._toast(i18n.T("ftp.site.test.fail", error=text))
        return False

    # ------------------------------------------------------------------ connexion
    def _connect(self, site: dict) -> None:
        try:
            full = self.manager.site(str(site.get("id")))
        except FtpError as exc:
            self._toast(str(exc))
            return
        self._site_id = str(full.get("id"))
        self._connected = True
        self._remote_path_reset(full)
        if full.get("local_dir"):
            try:
                result = self.manager.list_local(full["local_dir"])
                self.local_path = str(result["path"])
                self.local_entries = list(result["entries"])
                self.local_selected = None
            except FtpError:
                pass
        self._remote_entries_reset()
        self._remote_token += 1
        token = self._remote_token
        self._remote_loading = True
        self._remote_error = ""
        self._toast(i18n.T("ftp.connecting", name=full.get("name") or full.get("host")))
        self._show_browser()
        self._load_local(self.local_path)
        self._load_remote_async(token, self.remote_path)

    def _remote_path_reset(self, site: dict) -> None:
        self.remote_path = str(site.get("remote_dir") or "/")

    def _remote_entries_reset(self) -> None:
        self.remote_entries = []
        self.remote_selected = None

    def _disconnect(self) -> None:
        self._remote_token += 1
        self.remote_entries = []
        self.remote_selected = None
        self._remote_loading = False
        self._remote_error = ""
        self._show_sites()

    # ------------------------------------------------------------ barre de connexion
    def _update_conn_bar(self) -> None:
        site = self._current_site()
        if site is None or self.conn_title is None or self.conn_sub is None:
            return
        self.conn_title.set_text(str(site.get("name") or site.get("host") or ""))
        self.conn_sub.set_text(f"{site.get('user') or 'anonymous'}@{site.get('host')}:{site.get('port')}")
        if self.conn_site_icon is not None:
            self._style_site_icon(self.conn_site_icon, site)

    def _build_browser_view(self) -> Gtk.Widget:
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        site = self._current_site() or {}
        bar = Gtk.Box(spacing=10, css_classes=["card"], margin_top=4, margin_bottom=4, margin_start=4, margin_end=4)
        bar.append(icon_button("go-previous-symbolic", i18n.T("ftp.back"), self._disconnect))
        icon = self._site_icon(site, small=True)
        self.conn_site_icon = icon
        bar.append(icon)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
        self.conn_title = Gtk.Label(xalign=0, css_classes=["heading"])
        self.conn_title.set_ellipsize(Pango.EllipsizeMode.END)
        self.conn_sub = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
        self.conn_sub.set_ellipsize(Pango.EllipsizeMode.END)
        text.append(self.conn_title)
        text.append(self.conn_sub)
        bar.append(text)
        bar.append(Gtk.Label(label="● " + i18n.T("ftp.site.connected"), css_classes=["caption", "success"], valign=Gtk.Align.CENTER))
        if site.get("tls"):
            bar.append(self._chip("🔒 FTPS"))
        refresh_button = Gtk.Button(label=i18n.T("ftp.refresh"), icon_name="view-refresh-symbolic")
        refresh_button.connect("clicked", lambda *_: self._refresh_browser())
        bar.append(refresh_button)
        disconnect_button = Gtk.Button(label=i18n.T("ftp.site.disconnect"))
        disconnect_button.connect("clicked", lambda *_: self._disconnect())
        bar.append(disconnect_button)
        root.append(bar)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True, vexpand=True)
        try:
            paned.set_wide_handle(True)
            paned.set_position(470)
        except Exception:  # noqa: BLE001
            pass
        paned.set_size_request(-1, 470)
        paned.set_start_child(self._build_pane("local"))
        paned.set_end_child(self._build_pane("remote"))
        self._paned = paned
        self._paned_sized = False
        paned.connect("map", self._init_paned_position)
        root.append(paned)
        return root

    def _init_paned_position(self, *_args) -> None:
        """Coupe la vue en deux volets de largeur égale (une seule fois)."""
        if self._paned_sized or self._paned is None:
            return
        width = self._paned.get_width()
        if width <= 0:
            return
        self._paned_sized = True
        self._paned.set_position(max(320, width // 2))

    def _build_pane(self, side: str) -> Gtk.Widget:
        is_local = side == "local"
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=4, margin_end=4, hexpand=True, vexpand=True)
        head = Gtk.Box(spacing=6, margin_top=2, margin_bottom=2)
        dot = Gtk.Label(label="●", css_classes=["caption", "success" if is_local else "accent"], valign=Gtk.Align.CENTER)
        title = Gtk.Label(label=i18n.T("ftp.local" if is_local else "ftp.remote"), xalign=0, hexpand=True, css_classes=["heading"])
        head.append(dot)
        head.append(title)
        menu = self._menu_button(lambda s=side: self._folder_menu_items(s), i18n.T("ftp.more"))
        head.append(menu)
        head.append(icon_button("folder-new-symbolic", i18n.T("ftp.mkdir"), lambda s=side: self._mkdir_dialog(s)))
        head.append(icon_button("go-up-symbolic", i18n.T("ftp.parent"), lambda s=side: self._go_up(s)))
        head.append(icon_button("view-refresh-symbolic", i18n.T("ftp.refresh"), lambda s=side: self._reload_side(s)))
        box.append(head)

        crumbs_scroller = Gtk.ScrolledWindow()
        crumbs_scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        crumbs_scroller.set_propagate_natural_height(True)
        crumbs = Gtk.Box(spacing=2)
        crumbs_scroller.set_child(crumbs)
        box.append(crumbs_scroller)

        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["boxed-list"])
        try:
            listbox.set_activate_on_single_click(False)
        except Exception:  # noqa: BLE001
            pass
        listbox.set_valign(Gtk.Align.START)
        listbox.set_hexpand(True)
        listbox.connect("row-selected", self._on_row_selected, side)
        listbox.connect("row-activated", self._on_row_activated, side)
        scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_child(listbox)
        scroller.set_min_content_height(320)
        box.append(scroller)

        foot = Gtk.Box(spacing=8, margin_top=2, margin_bottom=2)
        info = Gtk.Label(xalign=0, hexpand=True, css_classes=["dim-label", "caption"])
        info.set_ellipsize(Pango.EllipsizeMode.END)
        transfer = Gtk.Button(
            label=i18n.T("ftp.upload" if is_local else "ftp.download"),
            icon_name="go-up-symbolic" if is_local else "go-down-symbolic",
            css_classes=["suggested-action"],
        )
        transfer.set_sensitive(False)
        transfer.connect("clicked", lambda *_: self._upload_selected() if is_local else self._download_selected())
        foot.append(info)
        foot.append(transfer)
        box.append(foot)

        if is_local:
            self.local_list = listbox
            self.local_crumbs = crumbs
            self.local_info = info
            self.upload_button = transfer
        else:
            self.remote_list = listbox
            self.remote_crumbs = crumbs
            self.remote_info = info
            self.download_button = transfer
        return box

    def _show_browser(self) -> None:
        self._clear_browser_refs()
        _clear(self.holder)
        self.holder.append(self._build_browser_view())
        self._render_browser()

    # ------------------------------------------------------------------ listes
    def _render_browser(self) -> None:
        if self.local_list is None or self.remote_list is None:
            return
        self._set_crumbs("local", self.local_path or "/")
        self._set_crumbs("remote", self.remote_path or "/")
        local_placeholder = i18n.T("ftp.empty")
        self._fill_list(self.local_list, self.local_entries, "local", local_placeholder)
        if self._remote_loading:
            self._fill_list(self.remote_list, [], "remote", i18n.T("common.loading"))
        elif self._remote_error:
            self._fill_list(self.remote_list, [], "remote", self._remote_error)
        else:
            self._fill_list(self.remote_list, self.remote_entries, "remote", i18n.T("ftp.empty"))
        self._update_info("local")
        self._update_info("remote")
        self._update_transfer_buttons()

    def _set_crumbs(self, side: str, path: str) -> None:
        box = self.local_crumbs if side == "local" else self.remote_crumbs
        if box is None:
            return
        _clear(box)
        root_button = Gtk.Button(label="/", css_classes=["flat", "caption"])
        root_button.set_tooltip_text("/")
        root_button.connect("clicked", lambda *_: self._navigate(side, "/"))
        box.append(root_button)
        current = ""
        for part in [p for p in str(path or "/").split("/") if p]:
            current += "/" + part
            sep = Gtk.Label(label="›", css_classes=["dim-label", "caption"], valign=Gtk.Align.CENTER)
            box.append(sep)
            button = Gtk.Button(label=part, css_classes=["flat", "caption"])
            button.set_tooltip_text(current)
            target = current
            button.connect("clicked", lambda *_, t=target: self._navigate(side, t))
            box.append(button)

    def _navigate(self, side: str, path: str) -> None:
        if side == "local":
            self._load_local(path)
        else:
            self.remote_path = path
            self._remote_token += 1
            self._remote_loading = True
            self._remote_error = ""
            self._render_browser()
            self._load_remote_async(self._remote_token, path)

    def _fill_list(self, listbox: Gtk.ListBox, entries: list[dict], side: str, placeholder: str = "") -> None:
        self._updating_lists = True
        try:
            child = listbox.get_first_child()
            while child is not None:
                next_child = child.get_next_sibling()
                listbox.remove(child)
                child = next_child
        finally:
            self._updating_lists = False
        if not entries:
            row = Gtk.ListBoxRow(activatable=False, selectable=False)
            label = Gtk.Label(
                label=placeholder or i18n.T("ftp.empty"),
                css_classes=["dim-label"],
                margin_top=18,
                margin_bottom=18,
                wrap=True,
            )
            row.set_child(label)
            listbox.append(row)
            return
        for entry in entries:
            row = Gtk.ListBoxRow()
            row.entry = entry  # type: ignore[attr-defined]
            box = Gtk.Box(spacing=10, margin_start=10, margin_end=6, margin_top=6, margin_bottom=6)
            icon = Gtk.Image.new_from_icon_name(_file_icon(entry))
            icon.set_pixel_size(20)
            icon.set_valign(Gtk.Align.CENTER)
            box.append(icon)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
            name = Gtk.Label(label=str(entry.get("name") or ""), xalign=0)
            name.set_ellipsize(Pango.EllipsizeMode.END)
            meta_parts = [i18n.T("ftp.folder") if entry.get("is_dir") else human_size(entry.get("size"))]
            date = _date(entry.get("mtime"))
            if date:
                meta_parts.append(date)
            meta = Gtk.Label(label=" · ".join(meta_parts), xalign=0, css_classes=["dim-label", "caption"])
            meta.set_ellipsize(Pango.EllipsizeMode.END)
            text.append(name)
            text.append(meta)
            box.append(text)
            mode = _mode_short(entry)
            if mode:
                box.append(
                    Gtk.Label(
                        label=mode,
                        css_classes=["caption", "dim-label", "ps5-ftp-mode"],
                        valign=Gtk.Align.CENTER,
                        tooltip_text=i18n.T("ftp.perms"),
                    )
                )
            box.append(self._menu_button(lambda s=side, e=entry: self._file_menu_items(s, e), i18n.T("ftp.more")))
            row.set_child(box)
            self._right_click(
                row,
                lambda s=side, e=entry: self._file_menu_items(s, e),
                before=lambda r=row: self._select_row(listbox, r),
            )
            listbox.append(row)

    def _select_row(self, listbox: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        try:
            listbox.select_row(row)
        except Exception:  # noqa: BLE001
            pass

    def _on_row_selected(self, _listbox, row, side: str) -> None:
        if self._updating_lists:
            return
        entry = getattr(row, "entry", None) if row is not None else None
        if side == "local":
            self.local_selected = entry
        else:
            self.remote_selected = entry
        self._update_info(side)
        self._update_transfer_buttons()

    def _on_row_activated(self, _listbox, row, side: str) -> None:
        entry = getattr(row, "entry", None)
        if entry is None or not entry.get("is_dir"):
            return
        self._open_entry(side, entry)

    def _update_info(self, side: str) -> None:
        info = self.local_info if side == "local" else self.remote_info
        if info is None:
            return
        entry = self.local_selected if side == "local" else self.remote_selected
        if entry is None:
            info.set_text("")
            info.set_tooltip_text("")
            return
        parts = [str(entry.get("name") or ""), i18n.T("ftp.folder") if entry.get("is_dir") else human_size(entry.get("size"))]
        mode = _mode_short(entry)
        if mode:
            parts.append("chmod " + mode)
        info.set_text(" · ".join(parts))
        info.set_tooltip_text(str(entry.get("path") or ""))

    def _update_transfer_buttons(self) -> None:
        if self.upload_button is not None:
            self.upload_button.set_sensitive(self.local_selected is not None and self._current_site() is not None)
        if self.download_button is not None:
            self.download_button.set_sensitive(self.remote_selected is not None and self._current_site() is not None)

    # ------------------------------------------------------------------ chargement
    def _load_local(self, path: str) -> None:
        try:
            result = self.manager.list_local(path)
        except FtpError as exc:
            self._toast(str(exc))
            return
        self.local_path = str(result["path"])
        self.local_entries = list(result["entries"])
        self.local_selected = None
        self._render_browser()

    def _load_remote_async(self, token: int, path: str | None) -> None:
        site = self._current_site()
        if site is None:
            self._remote_loading = False
            self._remote_error = i18n.T("ftp.site.none")
            self._render_browser()
            return
        site_id = str(site.get("id"))
        self._remote_loading = True
        self._remote_error = ""
        self._render_browser()

        def worker() -> None:
            try:
                result = self.manager.list_remote(site_id, path)
            except FtpError as exc:
                GLib.idle_add(self._remote_failed, token, str(exc))
                return
            GLib.idle_add(self._apply_remote, token, result)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_remote(self, token: int, result: dict) -> bool:
        if token != self._remote_token or not self._connected:
            return False
        self._remote_loading = False
        self._remote_error = ""
        self.remote_path = str(result.get("path") or "/")
        self.remote_entries = list(result.get("entries") or [])
        self.remote_selected = None
        self._render_browser()
        return False

    def _remote_failed(self, token: int, message: str) -> bool:
        if token != self._remote_token or not self._connected:
            return False
        self._remote_loading = False
        self._remote_error = message
        self.remote_entries = []
        self.remote_selected = None
        self._render_browser()
        self._toast(message)
        return False

    def _reload_side(self, side: str) -> None:
        if side == "local":
            self._load_local(self.local_path)
        else:
            self._remote_token += 1
            self._load_remote_async(self._remote_token, self.remote_path)

    def _refresh_browser(self) -> None:
        if not self._connected:
            self.refresh()
            return
        self._load_local(self.local_path)
        self._remote_token += 1
        self._load_remote_async(self._remote_token, self.remote_path)

    def _go_up(self, side: str) -> None:
        if side == "local":
            parent = _parent_path("local", self.local_path)
            if parent == self.local_path:
                return
            self._load_local(parent)
        else:
            parent = _parent_path("remote", self.remote_path)
            if parent == self.remote_path:
                return
            self._navigate("remote", parent)

    def _open_entry(self, side: str, entry: dict) -> None:
        if not entry.get("is_dir"):
            return
        if side == "local":
            self._load_local(str(entry["path"]))
        else:
            self._navigate("remote", str(entry["path"]))

    # --------------------------------------------------------------- menus d'actions
    def _file_menu_items(self, side: str, entry: dict) -> list:
        is_local = side == "local"
        items: list = []
        if entry.get("is_dir"):
            items.append(("folder-open-symbolic", i18n.T("ftp.open"), lambda: self._open_entry(side, entry)))
        if is_local:
            items.append(("go-up-symbolic", i18n.T("ftp.upload"), lambda: self._upload_entry(entry)))
        else:
            items.append(("go-down-symbolic", i18n.T("ftp.download"), lambda: self._download_entry(entry)))
        items.append(None)
        items.append(("folder-new-symbolic", i18n.T("ftp.mkdir"), lambda: self._mkdir_dialog(side)))
        items.append(("view-refresh-symbolic", i18n.T("ftp.refresh"), lambda: self._reload_side(side)))
        items.append(None)
        if is_local:
            items.append(("document-edit-symbolic", i18n.T("ftp.rename"), lambda: self._rename_dialog("local", entry)))
        else:
            items.append(("document-edit-symbolic", i18n.T("ftp.rename"), lambda: self._rename_dialog("remote", entry)))
        items.append(("emblem-system-symbolic", i18n.T("ftp.chmod"), lambda: self._chmod_dialog(side, entry)))
        items.append(("edit-copy-symbolic", i18n.T("ftp.copy_path"), lambda: self._copy(str(entry.get("path") or ""))))
        if is_local:
            items.append(
                (
                    "folder-open-symbolic",
                    i18n.T("ftp.open_in_manager"),
                    lambda: open_folder(entry["path"] if entry.get("is_dir") else self.local_path),
                )
            )
        items.append(None)
        items.append(
            ("user-trash-symbolic", i18n.T("ftp.delete"), lambda: self._delete_entry(side, entry), "destructive-action")
        )
        return items

    def _folder_menu_items(self, side: str) -> list:
        is_local = side == "local"
        path = self.local_path if is_local else self.remote_path
        items: list = [
            ("folder-new-symbolic", i18n.T("ftp.mkdir"), lambda: self._mkdir_dialog(side)),
        ]
        parent = _parent_path(side, path)
        if parent != str(path).rstrip("/"):
            items.append(("go-up-symbolic", i18n.T("ftp.parent"), lambda: self._go_up(side)))
        items.append(("view-refresh-symbolic", i18n.T("ftp.refresh"), lambda: self._reload_side(side)))
        items.append(("edit-copy-symbolic", i18n.T("ftp.copy_path"), lambda: self._copy(path)))
        if is_local:
            items.append(("folder-open-symbolic", i18n.T("ftp.open_in_manager"), lambda: open_folder(path)))
        else:
            site = self._current_site()
            if site is not None:
                items.append(None)
                items.append(("network-transmit-receive-symbolic", i18n.T("ftp.site.test"), lambda s=site: self._test_site(s)))
        return items

    # ------------------------------------------------------------------ commandes
    def _mkdir_dialog(self, side: str) -> None:
        is_local = side == "local"
        if not is_local and self._current_site() is None:
            self._toast(i18n.T("ftp.site.none"))
            return

        def create(name: str) -> None:
            name = name.strip().strip("/")
            if not name:
                return
            if "/" in name:
                self._toast(i18n.T("ftp.name.invalid"))
                return
            try:
                if is_local:
                    self.manager.mkdir_local(_join_path(self.local_path, name))
            except FtpError as exc:
                self._toast(str(exc))
                return
            if is_local:
                self._load_local(self.local_path)
                return
            site = self._current_site()
            if site is None:
                return
            site_id = str(site.get("id"))
            target = _join_path(self.remote_path, name)

            def worker() -> None:
                try:
                    self.manager.mkdir_remote(site_id, target)
                except FtpError as exc:
                    GLib.idle_add(self._remote_action_failed, str(exc))
                    return
                GLib.idle_add(self._remote_reload)

            threading.Thread(target=worker, daemon=True).start()

        self._prompt(i18n.T("ftp.mkdir.local" if is_local else "ftp.mkdir.remote"), "", create)

    def _rename_dialog(self, side: str, entry: dict) -> None:
        is_local = side == "local"
        if not is_local and self._current_site() is None:
            self._toast(i18n.T("ftp.site.none"))
            return

        def rename(name: str) -> None:
            name = name.strip()
            if not name or name == str(entry.get("name") or ""):
                return
            if "/" in name:
                self._toast(i18n.T("ftp.name.invalid"))
                return
            new_path = _join_path(_parent_path(side, str(entry.get("path") or "")), name)
            if is_local:
                try:
                    self.manager.rename_local(str(entry["path"]), new_path)
                except FtpError as exc:
                    self._toast(str(exc))
                    return
                self._toast(i18n.T("ftp.renamed", name=name))
                self._load_local(self.local_path)
                return
            site = self._current_site()
            if site is None:
                return
            site_id = str(site.get("id"))

            def worker() -> None:
                try:
                    self.manager.rename_remote(site_id, str(entry["path"]), new_path)
                except FtpError as exc:
                    GLib.idle_add(self._remote_action_failed, str(exc))
                    return
                GLib.idle_add(self._remote_action_done, i18n.T("ftp.renamed", name=name))

            threading.Thread(target=worker, daemon=True).start()

        self._prompt(i18n.T("ftp.rename.title", name=str(entry.get("name") or "")), str(entry.get("name") or ""), rename)

    def _chmod_dialog(self, side: str, entry: dict) -> None:
        is_local = side == "local"
        if not is_local and self._current_site() is None:
            self._toast(i18n.T("ftp.site.none"))
            return
        mode = str(entry.get("mode") or "")
        current = mode[-3:] if re.fullmatch(r"[0-7]{3,4}", mode) else ("755" if entry.get("is_dir") else "644")
        name = str(entry.get("name") or "")

        dialog = Adw.MessageDialog(
            transient_for=self.window,
            modal=True,
            heading=i18n.T("ftp.chmod.title", name=name),
        )
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=6)
        file_row = Gtk.Label(
            label=f"{_file_emoji(entry)}  {name}",
            xalign=0,
            css_classes=["heading"],
        )
        file_row.set_ellipsize(Pango.EllipsizeMode.END)
        content.append(file_row)

        groups = (("owner", i18n.T("ftp.chmod.owner")), ("group", i18n.T("ftp.chmod.group")), ("other", i18n.T("ftp.chmod.other")))
        bits = (("r", i18n.T("ftp.chmod.read")), ("w", i18n.T("ftp.chmod.write")), ("x", i18n.T("ftp.chmod.exec")))
        grid = Gtk.Grid(column_spacing=14, row_spacing=4, column_homogeneous=False)
        checks: dict[str, Gtk.CheckButton] = {}
        for column, (_key, title) in enumerate(groups):
            head = Gtk.Label(label=title, css_classes=["caption", "dim-label"], hexpand=True)
            grid.attach(head, column + 1, 0, 1, 1)
        for row_index, (bit, bit_title) in enumerate(bits, start=1):
            grid.attach(Gtk.Label(label=bit_title, xalign=0, css_classes=["caption"]), 0, row_index, 1, 1)
        for column, (group, _title) in enumerate(groups):
            for row_index, (bit, _bit_title) in enumerate(bits, start=1):
                check = Gtk.CheckButton()
                check.set_halign(Gtk.Align.CENTER)
                checks[f"{group}-{bit}"] = check
                grid.attach(check, column + 1, row_index, 1, 1)
        content.append(grid)

        octal_row = Gtk.Box(spacing=10)
        octal_entry = Gtk.Entry(max_length=4, width_chars=5, text=current, placeholder_text=i18n.T("ftp.chmod.octal"))
        octal_row.append(octal_entry)
        presets = Gtk.Box(spacing=6)
        presets.append(Gtk.Label(label=i18n.T("ftp.chmod.presets"), css_classes=["caption", "dim-label"]))
        content.append(octal_row)
        octal_row.append(presets)
        content.append(Gtk.Label(label=i18n.T("ftp.chmod.octal"), xalign=0, css_classes=["caption", "dim-label"]))

        syncing = {"on": False}

        def set_boxes(code: str) -> None:
            clean = re.sub(r"[^0-7]", "", str(code or ""))[-3:].rjust(3, "0")
            if len(clean) != 3:
                return
            syncing["on"] = True
            try:
                for group_index, (group, _title) in enumerate(groups):
                    value = int(clean[group_index])
                    checks[f"{group}-r"].set_active(bool(value & 4))
                    checks[f"{group}-w"].set_active(bool(value & 2))
                    checks[f"{group}-x"].set_active(bool(value & 1))
            finally:
                syncing["on"] = False

        def code_from_boxes() -> str:
            out = ""
            for group, _title in groups:
                value = 0
                if checks[f"{group}-r"].get_active():
                    value += 4
                if checks[f"{group}-w"].get_active():
                    value += 2
                if checks[f"{group}-x"].get_active():
                    value += 1
                out += str(value)
            return out

        def on_check(_check) -> None:
            if syncing["on"]:
                return
            syncing["on"] = True
            try:
                octal_entry.set_text(code_from_boxes())
            finally:
                syncing["on"] = False

        for check in checks.values():
            check.connect("toggled", on_check)
        set_boxes(current)

        def on_octal_changed(_entry) -> None:
            if syncing["on"]:
                return
            clean = re.sub(r"[^0-7]", "", octal_entry.get_text())[:3]
            if len(clean) == 3:
                set_boxes(clean)

        octal_entry.connect("changed", on_octal_changed)

        def preset_handler(code: str) -> None:
            octal_entry.set_text(code)
            set_boxes(code)

        for code in CHMOD_PRESETS:
            button = Gtk.Button(label=code, css_classes=["flat", "pill"])
            button.connect("clicked", lambda _b, c=code: preset_handler(c))
            presets.append(button)

        dialog.set_extra_child(content)
        dialog.add_response("cancel", i18n.T("common.cancel"))
        dialog.add_response("ok", i18n.T("common.ok"))
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("ok")
        dialog.set_close_response("cancel")

        def on_response(dlg, response: str) -> None:
            dlg.close()
            if response != "ok":
                return
            code = re.sub(r"[^0-7]", "", octal_entry.get_text())
            if len(code) < 3:
                self._toast(i18n.T("ftp.chmod.octal"))
                return
            code = code[-3:]
            mode_value = "0" + code
            if is_local:
                try:
                    self.manager.chmod_local(str(entry["path"]), mode_value)
                except FtpError as exc:
                    self._toast(str(exc))
                    return
                self._toast(i18n.T("ftp.chmod.done", name=name, mode=code))
                self._load_local(self.local_path)
                return
            site = self._current_site()
            if site is None:
                return
            site_id = str(site.get("id"))

            def worker() -> None:
                try:
                    self.manager.chmod_remote(site_id, str(entry["path"]), mode_value)
                except FtpError as exc:
                    GLib.idle_add(self._remote_action_failed, str(exc))
                    return
                GLib.idle_add(self._remote_action_done, i18n.T("ftp.chmod.done", name=name, mode=code))

            threading.Thread(target=worker, daemon=True).start()

        dialog.connect("response", on_response)
        dialog.present()

    def _delete_entry(self, side: str, entry: dict) -> None:
        is_local = side == "local"
        if not is_local and self._current_site() is None:
            self._toast(i18n.T("ftp.site.none"))
            return
        name = str(entry.get("name") or "")
        body = i18n.T("ftp.delete.body", name=name)
        if entry.get("is_dir"):
            body += "\n\n⚠️ " + i18n.T("ftp.delete.folder.warn")
        site = self._current_site() if not is_local else None
        site_id = str(site.get("id")) if site is not None else ""
        target = str(entry.get("path") or "")
        is_dir = bool(entry.get("is_dir"))

        def remove() -> None:
            if is_local:
                try:
                    self.manager.delete_local(target, is_dir=is_dir)
                except FtpError as exc:
                    self._toast(str(exc))
                    return
                self._toast(i18n.T("ftp.deleted", name=name))
                self._load_local(self.local_path)
                return

            def worker() -> None:
                try:
                    self.manager.delete_remote(site_id, target, is_dir=is_dir)
                except FtpError as exc:
                    GLib.idle_add(self._remote_action_failed, str(exc))
                    return
                GLib.idle_add(self._remote_action_done, i18n.T("ftp.deleted", name=name))

            threading.Thread(target=worker, daemon=True).start()

        self.window.confirm(i18n.T("ftp.delete.title"), body, i18n.T("ftp.delete"), remove)

    def _remote_reload(self) -> bool:
        if not self._connected:
            return False
        self._remote_token += 1
        self._load_remote_async(self._remote_token, self.remote_path)
        return False

    def _remote_action_done(self, message: str) -> bool:
        if message:
            self._toast(message)
        return self._remote_reload()

    def _remote_action_failed(self, message: str) -> bool:
        self._toast(str(message))
        return False

    # ------------------------------------------------------------------ transferts
    def _upload_selected(self) -> None:
        entry = self.local_selected
        if entry is None:
            self._toast(i18n.T("ftp.select.first"))
            return
        self._upload_entry(entry)

    def _upload_entry(self, entry: dict) -> None:
        site = self._current_site()
        if site is None:
            self._toast(i18n.T("ftp.site.none"))
            return
        site_id = str(site.get("id"))
        remote_dir = self.remote_path
        name = str(entry.get("name") or "")
        local = str(entry.get("path") or "")
        is_dir = bool(entry.get("is_dir"))
        self._toast(
            i18n.T("ftp.upload.folder.start" if is_dir else "ftp.upload.start", name=name)
        )

        def worker() -> None:
            try:
                self.manager.upload_tree(site_id, local, remote_dir)
            except FtpError as exc:
                GLib.idle_add(self._remote_action_failed, str(exc))
                return
            GLib.idle_add(
                self._remote_action_done,
                i18n.T("ftp.upload.folder.done" if is_dir else "ftp.upload.done", name=name),
            )

        threading.Thread(target=worker, daemon=True).start()

    def _download_selected(self) -> None:
        entry = self.remote_selected
        if entry is None:
            self._toast(i18n.T("ftp.select.first"))
            return
        self._download_entry(entry)

    def _download_entry(self, entry: dict) -> None:
        site = self._current_site()
        if site is None:
            self._toast(i18n.T("ftp.site.none"))
            return
        if entry.get("is_dir"):
            self._toast(i18n.T("ftp.select.file"))
            return
        try:
            spec = self.manager.download_spec(str(site.get("id")), str(entry.get("path") or ""))
            self.controller.downloads.add(spec["url"], name=spec["name"], kind="ftp")
        except (FtpError, ValueError) as exc:
            self._toast(str(exc))
            return
        self._toast(i18n.T("ftp.download.added", name=str(entry.get("name") or "")))

    # ------------------------------------------------------------------ outils
    def _prompt(self, title: str, initial: str, callback, icon: str = "") -> None:
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True, heading=title)
        entry = Gtk.Entry(text=initial, activatable=True)
        entry.set_placeholder_text(i18n.T("ftp.name.placeholder"))
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", i18n.T("common.cancel"))
        dialog.add_response("ok", i18n.T("common.ok"))
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("ok")
        dialog.set_close_response("cancel")

        def on_response(dlg, response: str) -> None:
            dlg.close()
            if response == "ok":
                callback(entry.get_text())

        dialog.connect("response", on_response)
        dialog.present()
        try:
            GLib.idle_add(lambda: (entry.grab_focus(), False)[1])
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ cycle de vie
    def refresh(self) -> None:
        self._reload_sites(keep=self._site_id or None)
        if self._connected and self._current_site() is not None:
            self._refresh_browser()
        else:
            self._show_sites()


def _pop_and_call(popover, callback) -> None:
    try:
        if popover is not None:
            popover.popdown()
    except Exception:  # noqa: BLE001
        pass
    if callback is not None:
        try:
            callback()
        except Exception as exc:  # noqa: BLE001
            print(f"FTP action error: {exc}")
