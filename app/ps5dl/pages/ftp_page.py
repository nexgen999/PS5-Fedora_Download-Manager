"""Page FTP : gestionnaire de sites et vue en deux volets (local / distant).

À gauche les dossiers locaux, à droite les dossiers du serveur FTP, comme un
client FTP classique. Les fichiers distants se téléchargent via le gestionnaire
de téléchargements (onglet Téléchargements) ; les fichiers locaux s'envoient
sur le serveur.
"""

from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, GLib, Gtk, Pango  # noqa: E402

from .. import i18n  # noqa: E402
from ..ftp import FtpError  # noqa: E402
from .common import WidePage, icon_button  # noqa: E402
from .downloads import human_size  # noqa: E402


class SiteDialog(Adw.Window):
    """Fenêtre d'ajout / modification d'un site FTP."""

    def __init__(self, parent, site: dict | None, on_save) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=i18n.T("ftp.site.edit" if site else "ftp.site.new"),
            default_width=480,
            default_height=560,
        )
        self.on_save = on_save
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
        for row in (
            self.name_row,
            self.host_row,
            self.port_row,
            self.user_row,
            self.password_row,
            self.tls_row,
            self.passive_row,
            self.remote_row,
        ):
            group.add(row)
        page.add(group)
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
        self.local_path = str(self.manager.local_dir())
        self.remote_path = "/"
        self.local_entries: list[dict] = []
        self.remote_entries: list[dict] = []
        self.local_selected: dict | None = None
        self.remote_selected: dict | None = None
        self._updating_sites = False

        self.header_buttons = [
            ("view-refresh-symbolic", i18n.T("ftp.refresh"), self.refresh),
        ]

        page = WidePage()

        # ------------------------------------------------------- gestion des sites
        sites_group = Adw.PreferencesGroup(
            title=i18n.T("ftp.sites"), description=i18n.T("ftp.sites.sub")
        )
        self.site_row = Adw.ComboRow(title=i18n.T("ftp.site.current"))
        self.site_row.connect("notify::selected", self._on_site_selected)
        sites_group.add(self.site_row)
        buttons = Gtk.Box(spacing=6, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        new_button = Gtk.Button(label=i18n.T("ftp.site.new"), icon_name="list-add-symbolic")
        new_button.connect("clicked", lambda *_: self._edit_site(None))
        self.edit_button = Gtk.Button(label=i18n.T("ftp.site.edit"), icon_name="document-edit-symbolic")
        self.edit_button.connect("clicked", lambda *_: self._edit_site(self._current_site()))
        self.delete_button = Gtk.Button(
            label=i18n.T("ftp.site.delete"),
            icon_name="user-trash-symbolic",
            css_classes=["destructive-action"],
        )
        self.delete_button.connect("clicked", lambda *_: self._delete_site())
        buttons.append(new_button)
        buttons.append(self.edit_button)
        buttons.append(self.delete_button)
        holder = Adw.PreferencesRow(activatable=False)
        holder.set_child(buttons)
        sites_group.add(holder)
        page.add(sites_group)

        # ----------------------------------------------------- deux volets
        self.paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True, vexpand=True)
        try:
            self.paned.set_wide_handle(True)
            self.paned.set_position(470)
        except Exception:  # noqa: BLE001
            pass
        self.paned.set_size_request(-1, 430)
        self.paned.set_start_child(self._build_local_pane())
        self.paned.set_end_child(self._build_remote_pane())
        # Parts égales à la première ouverture, selon la largeur de la fenêtre.
        self._paned_sized = False
        self.paned.connect("map", self._init_paned_position)
        page.add(self.paned)
        self.set_child(page)

        self.refresh()

    # ------------------------------------------------------------------ volets
    def _init_paned_position(self, *_args) -> None:
        """Coupe la vue en deux volets de largeur égale (une seule fois)."""
        if self._paned_sized:
            return
        width = self.paned.get_width()
        if width <= 0:
            return
        self._paned_sized = True
        self.paned.set_position(max(320, width // 2))

    def _pane_header(self, title: str, buttons: list[tuple[str, str, object]]) -> Gtk.Box:
        box = Gtk.Box(spacing=6, margin_top=4, margin_bottom=4)
        label = Gtk.Label(label=title, xalign=0, hexpand=True, css_classes=["heading"])
        label.set_ellipsize(Pango.EllipsizeMode.END)
        box.append(label)
        for icon_name, tooltip, callback in buttons:
            box.append(icon_button(icon_name, tooltip, callback))
        return box

    def _build_pane(self, side: str) -> Gtk.Box:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_start=4, margin_end=4)
        box.set_hexpand(True)
        box.set_vexpand(True)
        path_label = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
        path_label.set_ellipsize(Pango.EllipsizeMode.START)
        path_label.set_tooltip_text("")
        if side == "local":
            path_label.set_label(self.local_path)
            header = self._pane_header(
                i18n.T("ftp.local"),
                [
                    ("folder-new-symbolic", i18n.T("ftp.mkdir"), self._local_mkdir),
                    ("user-trash-symbolic", i18n.T("ftp.delete"), self._local_delete),
                    ("folder-open-symbolic", i18n.T("ftp.open"), self._local_open),
                ],
            )
            transfer_icon, transfer_tip, transfer_cb = (
                "go-up-symbolic",
                i18n.T("ftp.upload"),
                self._upload,
            )
            up_icon, up_tip, up_cb = ("go-up-symbolic", i18n.T("ftp.parent"), self._local_up)
            refresh_cb = lambda: self._load_local(self.local_path)  # noqa: E731
        else:
            path_label.set_label(self.remote_path)
            header = self._pane_header(
                i18n.T("ftp.remote"),
                [
                    ("folder-new-symbolic", i18n.T("ftp.mkdir"), self._remote_mkdir),
                    ("user-trash-symbolic", i18n.T("ftp.delete"), self._remote_delete),
                ],
            )
            transfer_icon, transfer_tip, transfer_cb = (
                "go-down-symbolic",
                i18n.T("ftp.download"),
                self._download,
            )
            up_icon, up_tip, up_cb = ("go-up-symbolic", i18n.T("ftp.parent"), self._remote_up)
            refresh_cb = lambda: self._load_remote(self.remote_path)  # noqa: E731
        # Barre d'outils : parent, envoyer/télécharger, actualiser.
        toolbar = Gtk.Box(spacing=6)
        toolbar.append(Gtk.Image.new_from_icon_name("folder-symbolic"))
        toolbar.append(path_label)
        toolbar.append(icon_button(up_icon, up_tip, up_cb))
        toolbar.append(icon_button(transfer_icon, transfer_tip, transfer_cb))
        toolbar.append(icon_button("view-refresh-symbolic", i18n.T("ftp.refresh"), refresh_cb))
        box.append(header)
        box.append(toolbar)

        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, css_classes=["boxed-list"])
        listbox.set_valign(Gtk.Align.START)
        listbox.set_hexpand(True)
        listbox.connect("row-selected", self._on_row_selected, side)
        listbox.connect("row-activated", self._on_row_activated, side)
        scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_child(listbox)
        scroller.set_min_content_height(320)
        box.append(scroller)

        if side == "local":
            self.local_path_label = path_label
            self.local_list = listbox
        else:
            self.remote_path_label = path_label
            self.remote_list = listbox
        return box

    def _build_local_pane(self) -> Gtk.Box:
        return self._build_pane("local")

    def _build_remote_pane(self) -> Gtk.Box:
        return self._build_pane("remote")

    # ------------------------------------------------------------------ sites
    def _current_site(self) -> dict | None:
        for site in self._sites:
            if str(site.get("id")) == self._site_id:
                return site
        return None

    def _reload_sites(self, keep: str | None = None) -> None:
        self._sites = self.manager.sites(mask=True)
        self._updating_sites = True
        try:
            labels = [str(site.get("name") or site.get("host") or "?") for site in self._sites]
            if not labels:
                labels = [i18n.T("ftp.site.none")]
            self.site_row.set_model(Gtk.StringList.new(labels))
            wanted = keep if keep is not None else self._site_id
            index = 0
            for position, site in enumerate(self._sites):
                if str(site.get("id")) == str(wanted):
                    index = position
                    break
            if self._sites:
                self.site_row.set_selected(index)
                self._site_id = str(self._sites[index].get("id"))
            else:
                self._site_id = ""
                self.site_row.set_selected(0)
        finally:
            self._updating_sites = False
        has_site = bool(self._current_site())
        self.edit_button.set_sensitive(has_site)
        self.delete_button.set_sensitive(has_site)

    def _on_site_selected(self, comborow, _pspec) -> None:
        if self._updating_sites or not self._sites:
            return
        index = int(comborow.get_selected())
        if index < 0 or index >= len(self._sites):
            return
        site = self._sites[index]
        self._site_id = str(site.get("id"))
        self.remote_selected = None
        self.remote_path = str(site.get("remote_dir") or "/")
        self.remote_path_label.set_label(self.remote_path)
        self._load_remote(self.remote_path)

    def _edit_site(self, site: dict | None) -> None:
        full = None
        if site is not None:
            try:
                full = self.manager.site(str(site.get("id")))
            except FtpError as exc:
                self.window.toast(str(exc))
                return

        def save(data: dict) -> bool:
            try:
                saved = self.manager.save_site(data)
            except FtpError as exc:
                self.window.toast(str(exc))
                return False
            self._site_id = str(saved.get("id"))
            self._reload_sites(self._site_id)
            site_data = self._current_site() or saved
            self.remote_path = str(site_data.get("remote_dir") or "/")
            self.remote_path_label.set_label(self.remote_path)
            self._load_remote(self.remote_path)
            self.window.toast(i18n.T("ftp.site.saved"))
            return True

        dialog = SiteDialog(self.window, full, save)
        dialog.present()

    def _delete_site(self) -> None:
        site = self._current_site()
        if site is None:
            return
        name = str(site.get("name") or "")

        def remove() -> None:
            self.manager.delete_site(str(site.get("id")))
            self._site_id = ""
            self.remote_selected = None
            self.remote_entries = []
            self._fill_list(self.remote_list, [], "remote")
            self._reload_sites()
            self.window.toast(i18n.T("ftp.site.deleted", name=name))

        self.window.confirm(
            i18n.T("ftp.site.delete.title"),
            i18n.T("ftp.site.delete.body", name=name),
            i18n.T("ftp.site.delete"),
            remove,
        )

    # ------------------------------------------------------------------ local
    def _load_local(self, path: str) -> None:
        try:
            result = self.manager.list_local(path)
        except FtpError as exc:
            self.window.toast(str(exc))
            return
        self.local_path = str(result["path"])
        self.local_entries = list(result["entries"])
        self.local_selected = None
        self.local_path_label.set_label(self.local_path)
        self.local_path_label.set_tooltip_text(self.local_path)
        self._fill_list(self.local_list, self.local_entries, "local")

    def _local_up(self) -> None:
        parent = Path(self.local_path).parent
        if str(parent) == self.local_path:
            return
        self._load_local(str(parent))

    def _local_open(self) -> None:
        from .common import open_folder

        open_folder(self.local_path)

    def _local_mkdir(self) -> None:
        def create(name: str) -> None:
            name = name.strip().strip("/")
            if not name:
                return
            try:
                (Path(self.local_path) / name).mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                self.window.toast(str(exc))
                return
            self._load_local(self.local_path)

        self._prompt(i18n.T("ftp.mkdir.local"), "", create)

    def _local_delete(self) -> None:
        entry = self.local_selected
        if entry is None:
            self.window.toast(i18n.T("ftp.select.first"))
            return

        def remove() -> None:
            target = Path(str(entry["path"]))
            try:
                if entry.get("is_dir"):
                    target.rmdir()
                else:
                    target.unlink()
            except OSError as exc:
                self.window.toast(str(exc))
                return
            self._load_local(self.local_path)
            self.window.toast(i18n.T("ftp.deleted", name=str(entry["name"])))

        self.window.confirm(
            i18n.T("ftp.delete.title"),
            i18n.T("ftp.delete.body", name=str(entry["name"])),
            i18n.T("ftp.delete"),
            remove,
        )

    # ------------------------------------------------------------------ distant
    def _load_remote(self, path: str | None = None) -> None:
        site = self._current_site()
        if site is None:
            self._fill_list(self.remote_list, [], "remote", placeholder=i18n.T("ftp.site.none"))
            return
        target = path if path is not None else self.remote_path
        site_id = str(site.get("id"))
        self.remote_entries = []
        self.remote_selected = None
        self._fill_list(
            self.remote_list, [], "remote", placeholder=i18n.T("common.loading")
        )

        def worker() -> None:
            try:
                result = self.manager.list_remote(site_id, target)
            except FtpError as exc:
                GLib.idle_add(self._remote_failed, str(exc))
                return
            GLib.idle_add(self._apply_remote, result)

        threading.Thread(target=worker, daemon=True).start()

    def _remote_failed(self, message: str) -> bool:
        self._fill_list(self.remote_list, [], "remote", placeholder=message)
        self.window.toast(message)
        return False

    def _apply_remote(self, result: dict) -> bool:
        if self._current_site() is None:
            return False
        self.remote_path = str(result.get("path") or "/")
        self.remote_entries = list(result.get("entries") or [])
        self.remote_path_label.set_label(self.remote_path)
        self.remote_path_label.set_tooltip_text(self.remote_path)
        self._fill_list(self.remote_list, self.remote_entries, "remote")
        return False

    def _remote_up(self) -> None:
        parent = str(self.remote_path).rstrip("/").rsplit("/", 1)[0] or "/"
        if parent == self.remote_path:
            return
        self._load_remote(parent)

    def _remote_mkdir(self) -> None:
        site = self._current_site()
        if site is None:
            self.window.toast(i18n.T("ftp.site.none"))
            return

        def create(name: str) -> None:
            name = name.strip().strip("/")
            if not name:
                return
            target = self.remote_path.rstrip("/") + "/" + name
            site_id = str(site.get("id"))

            def worker() -> None:
                try:
                    self.manager.mkdir_remote(site_id, target)
                except FtpError as exc:
                    GLib.idle_add(self._remote_failed, str(exc))
                    return
                GLib.idle_add(self._remote_reload)

            threading.Thread(target=worker, daemon=True).start()

        self._prompt(i18n.T("ftp.mkdir.remote"), "", create)

    def _remote_reload(self) -> bool:
        self._load_remote(self.remote_path)
        return False

    def _remote_delete(self) -> None:
        site = self._current_site()
        entry = self.remote_selected
        if site is None or entry is None:
            self.window.toast(i18n.T("ftp.select.first"))
            return
        site_id = str(site.get("id"))
        site_name = str(site.get("name") or "")

        def remove() -> None:
            def worker() -> None:
                try:
                    self.manager.delete_remote(site_id, str(entry["path"]), bool(entry.get("is_dir")))
                except FtpError as exc:
                    GLib.idle_add(self._remote_failed, str(exc))
                    return
                GLib.idle_add(self._remote_reload)
                GLib.idle_add(lambda: (self.window.toast(i18n.T("ftp.deleted", name=str(entry["name"]))), False)[1])

            threading.Thread(target=worker, daemon=True).start()

        self.window.confirm(
            i18n.T("ftp.delete.title"),
            i18n.T("ftp.delete.body", name=f"{site_name} : {entry['name']}"),
            i18n.T("ftp.delete"),
            remove,
        )

    def _download(self) -> None:
        site = self._current_site()
        entry = self.remote_selected
        if site is None or entry is None:
            self.window.toast(i18n.T("ftp.select.first"))
            return
        if entry.get("is_dir"):
            self.window.toast(i18n.T("ftp.select.file"))
            return
        try:
            spec = self.manager.download_spec(str(site.get("id")), str(entry["path"]))
            self.controller.downloads.add(spec["url"], name=spec["name"], kind="ftp")
        except (FtpError, ValueError) as exc:
            self.window.toast(str(exc))
            return
        self.window.toast(i18n.T("ftp.download.added", name=str(entry["name"])))

    def _upload(self) -> None:
        site = self._current_site()
        entry = self.local_selected
        if site is None:
            self.window.toast(i18n.T("ftp.site.none"))
            return
        if entry is None:
            self.window.toast(i18n.T("ftp.select.first"))
            return
        if entry.get("is_dir"):
            self.window.toast(i18n.T("ftp.select.file"))
            return
        site_id = str(site.get("id"))
        remote_dir = self.remote_path
        name = str(entry["name"])
        local = str(entry["path"])
        self.window.toast(i18n.T("ftp.upload.start", name=name))

        def worker() -> None:
            try:
                self.manager.upload(site_id, local, remote_dir)
            except FtpError as exc:
                GLib.idle_add(self._remote_failed, str(exc))
                return
            GLib.idle_add(lambda: (self.window.toast(i18n.T("ftp.upload.done", name=name)), self._remote_reload())[1])

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------------ listes
    def _fill_list(
        self, listbox: Gtk.ListBox, entries: list[dict], side: str, placeholder: str = ""
    ) -> None:
        child = listbox.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            listbox.remove(child)
            child = next_child
        if not entries:
            row = Gtk.ListBoxRow(activatable=False, selectable=False)
            label = Gtk.Label(
                label=placeholder or i18n.T("ftp.empty"),
                css_classes=["dim-label"],
                margin_top=18,
                margin_bottom=18,
            )
            row.set_child(label)
            listbox.append(row)
            return
        for entry in entries:
            row = Gtk.ListBoxRow()
            row.entry = entry  # type: ignore[attr-defined]
            box = Gtk.Box(spacing=10, margin_start=10, margin_end=10, margin_top=6, margin_bottom=6)
            icon_name = "folder-symbolic" if entry.get("is_dir") else "text-x-generic-symbolic"
            box.append(Gtk.Image.new_from_icon_name(icon_name))
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
            name = Gtk.Label(label=str(entry.get("name") or ""), xalign=0)
            name.set_ellipsize(Pango.EllipsizeMode.END)
            text.append(name)
            if not entry.get("is_dir"):
                text.append(Gtk.Label(label=human_size(entry.get("size")), xalign=0, css_classes=["dim-label", "caption"]))
            box.append(text)
            row.set_child(box)
            listbox.append(row)

    def _on_row_selected(self, _listbox, row, side: str) -> None:
        entry = getattr(row, "entry", None) if row is not None else None
        if side == "local":
            self.local_selected = entry
        else:
            self.remote_selected = entry

    def _on_row_activated(self, _listbox, row, side: str) -> None:
        entry = getattr(row, "entry", None)
        if entry is None:
            return
        if not entry.get("is_dir"):
            return
        if side == "local":
            self._load_local(str(entry["path"]))
        else:
            self._load_remote(str(entry["path"]))

    # ------------------------------------------------------------------ outils
    def _prompt(self, title: str, initial: str, callback) -> None:
        dialog = Adw.MessageDialog(transient_for=self.window, modal=True, heading=title)
        entry = Gtk.Entry(text=initial, activatable=True)
        entry.set_placeholder_text(i18n.T("ftp.name.placeholder"))
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", i18n.T("common.cancel"))
        dialog.add_response("ok", i18n.T("common.ok"))
        dialog.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("ok")
        dialog.set_close_response("cancel")

        def on_response(_dlg, response: str) -> None:
            if response == "ok":
                callback(entry.get_text())

        dialog.connect("response", on_response)
        dialog.present()

    def refresh(self) -> None:
        self._reload_sites()
        self._load_local(self.local_path)
        if self._current_site() is not None:
            self._load_remote(self.remote_path)
        else:
            self._fill_list(self.remote_list, [], "remote", placeholder=i18n.T("ftp.site.none"))
