"""Page Torrents : barre d'outils, tableau avec icônes, sélection.

Le moteur est libtorrent (``torrents.py``). Sans libtorrent, la page explique
comment l'installer. « Retirer » enlève le torrent de la liste et garde les
fichiers ; « Supprimer » efface les fichiers du disque après confirmation.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gio, Gtk, Pango  # noqa: E402

from .. import i18n  # noqa: E402
from .common import WidePage, icon_button, open_folder  # noqa: E402
from .downloads import file_type, human_eta, human_size, human_speed, time_ago, tool_button, type_icon  # noqa: E402

STATUS_KEYS = {
    "queued": "torrents.status.queued",
    "downloading": "torrents.status.downloading",
    "seeding": "torrents.status.seeding",
    "paused": "torrents.status.paused",
    "checking": "torrents.status.checking",
    "error": "torrents.status.error",
}


class TorrentPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title=i18n.T("nav.torrent"), tag="torrent")
        self.window = window
        self.controller = window.controller
        self.manager = window.controller.torrents
        self._row_ids: list[str] = []
        self._rows: dict[str, dict] = {}
        self._selected: set[str] = set()
        self._bulk_select = False

        self.header_buttons = [
            (
                "folder-open-symbolic",
                i18n.T("downloads.open_folder"),
                lambda: open_folder(self.controller.downloads.directory),
            ),
            ("view-refresh-symbolic", i18n.T("torrents.refresh"), self.refresh),
        ]

        page = WidePage()

        # --------------------------------------------------------- barre d'outils
        toolbar_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card"])
        toolbar = Gtk.Box(spacing=4)
        self.add_toggle = tool_button(
            "list-add-symbolic", i18n.T("torrents.toolbar.add"), self._toggle_add, toggle=True
        )
        toolbar.append(self.add_toggle)
        toolbar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, margin_start=4, margin_end=4))
        toolbar.append(
            tool_button("media-playback-start-symbolic", i18n.T("torrents.toolbar.start_queue"), self._resume_all)
        )
        toolbar.append(
            tool_button("media-playback-pause-symbolic", i18n.T("torrents.toolbar.stop_queue"), self._pause_all)
        )
        toolbar.append(
            tool_button("process-stop-symbolic", i18n.T("torrents.toolbar.stop_all"), self._pause_all)
        )
        toolbar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, margin_start=4, margin_end=4))
        toolbar.append(
            tool_button(
                "folder-open-symbolic",
                i18n.T("torrents.toolbar.open_folder"),
                lambda: open_folder(self.controller.downloads.directory),
            )
        )
        toolbar.append(
            tool_button(
                "emblem-system-symbolic",
                i18n.T("torrents.toolbar.settings"),
                lambda: self.window.show_page("settings"),
            )
        )
        toolbar_card.append(toolbar)

        self.available_label = Gtk.Label(
            label=i18n.T("torrents.unavailable.sub"),
            xalign=0,
            css_classes=["dim-label", "caption"],
            visible=not self.manager_available(),
        )
        toolbar_card.append(self.available_label)

        # Formulaire d'ajout (masqué par défaut).
        self.add_revealer = Gtk.Revealer(reveal_child=False)
        add_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=4)
        magnet_row = Gtk.Box(spacing=8)
        self.magnet_entry = Gtk.Entry(hexpand=True, placeholder_text="magnet:?xt=urn:btih:…")
        self.magnet_entry.connect("activate", self._on_add_magnet)
        magnet_row.append(self.magnet_entry)
        magnet_button = Gtk.Button(label=i18n.T("torrents.add.button"))
        magnet_button.add_css_class("suggested-action")
        magnet_button.connect("clicked", self._on_add_magnet)
        magnet_row.append(magnet_button)
        add_box.append(magnet_row)
        file_row = Gtk.Box(spacing=8)
        self.file_entry = Gtk.Entry(hexpand=True, placeholder_text=i18n.T("torrents.file.placeholder"))
        self.file_entry.connect("activate", self._on_add_file)
        file_row.append(self.file_entry)
        file_row.append(
            icon_button("document-open-symbolic", i18n.T("torrents.browse"), self._browse, ["flat"])
        )
        file_button = Gtk.Button(label=i18n.T("torrents.add.button"))
        file_button.connect("clicked", self._on_add_file)
        file_row.append(file_button)
        add_box.append(file_row)
        self.add_revealer.set_child(add_box)
        toolbar_card.append(self.add_revealer)

        # Barre de sélection.
        self.selection_bar = Gtk.Box(spacing=6, margin_top=4, visible=False)
        self.selected_label = Gtk.Label(xalign=0, hexpand=True, css_classes=["caption"])
        self.selection_bar.append(self.selected_label)
        self.selection_bar.append(
            icon_button("list-add-symbolic", i18n.T("torrents.action.remove_list"), self._bulk_remove)
        )
        self.selection_bar.append(
            icon_button(
                "user-trash-symbolic",
                i18n.T("torrents.action.delete_file"),
                self._bulk_delete,
                ["destructive-action"],
            )
        )
        toolbar_card.append(self.selection_bar)
        page.add(toolbar_card)

        # ------------------------------------------------------------- tableau
        self.table = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, css_classes=["card"])
        header = Gtk.Box(spacing=8, margin_start=10, margin_end=10, margin_top=8, margin_bottom=8)
        self.select_all = Gtk.CheckButton(tooltip_text=i18n.T("torrents.select_all"))
        self.select_all.connect("toggled", self._on_select_all)
        header.append(self.select_all)
        columns = (
            (i18n.T("torrents.col.name"), True, -1),
            (i18n.T("torrents.col.size"), False, 84),
            (i18n.T("torrents.col.status"), False, 170),
            (i18n.T("torrents.col.speed"), False, 88),
            (i18n.T("torrents.col.eta"), False, 104),
            (i18n.T("torrents.col.added"), False, 88),
            (i18n.T("torrents.col.actions"), False, 166),
        )
        for text, expand, width in columns:
            label = Gtk.Label(label=text, xalign=0, css_classes=["dim-label", "caption-heading"])
            if expand:
                label.set_hexpand(True)
            if width > 0:
                label.set_size_request(width, -1)
            header.append(label)
        self.table.append(header)
        self.table.append(Gtk.Separator())
        self.empty_label = Gtk.Label(
            label=i18n.T("torrents.empty"), css_classes=["dim-label"], margin_top=24, margin_bottom=24
        )
        self.rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.table.append(self.rows_box)
        self.table.append(Gtk.Separator())
        footer = Gtk.Box(spacing=8, margin_start=12, margin_end=12, margin_top=8, margin_bottom=8)
        self.footer_count = Gtk.Label(xalign=0, hexpand=True, css_classes=["dim-label", "caption"])
        self.footer_speed = Gtk.Label(xalign=1, css_classes=["dim-label", "caption"])
        footer.append(self.footer_count)
        footer.append(self.footer_speed)
        self.table.append(footer)
        page.add(self.table)
        self.set_child(page)
        self.refresh()

    def manager_available(self) -> bool:
        try:
            from .. import torrents

            return torrents.available()
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------ actions
    def _toggle_add(self) -> None:
        self.add_revealer.set_reveal_child(bool(self.add_toggle.get_active()))
        if self.add_toggle.get_active():
            self.magnet_entry.grab_focus()

    def _on_add_magnet(self, *_args) -> None:
        uri = self.magnet_entry.get_text().strip()
        if not uri:
            return
        try:
            self.manager.add_magnet(uri)
        except Exception as exc:  # noqa: BLE001 - TorrentError ou erreur libtorrent
            self.window.toast(str(exc))
            return
        self.magnet_entry.set_text("")
        self.window.toast(i18n.T("torrents.added"))
        self.refresh()

    def _on_add_file(self, *_args) -> None:
        path = self.file_entry.get_text().strip()
        if not path:
            return
        try:
            self.manager.add_file(path)
        except Exception as exc:  # noqa: BLE001
            self.window.toast(str(exc))
            return
        self.file_entry.set_text("")
        self.window.toast(i18n.T("torrents.added"))
        self.refresh()

    def _browse(self) -> None:
        try:
            dialog = Gtk.FileDialog(title=i18n.T("torrents.file"))
            file_filter = Gtk.FileFilter()
            file_filter.set_name(i18n.T("torrents.file.filter"))
            file_filter.add_pattern("*.torrent")
            filters = Gio.ListStore.new(Gtk.FileFilter)
            filters.append(file_filter)
            dialog.set_filters(filters)
            dialog.open(self.window, None, self._on_file_chosen)
        except Exception:  # noqa: BLE001 - GTK récent requis
            self.window.toast(i18n.T("torrents.browse.hint"))

    def _on_file_chosen(self, dialog, result) -> None:
        try:
            chosen = dialog.open_finish(result)
        except Exception:  # noqa: BLE001 - dialogue annulé
            return
        if chosen is not None:
            path = chosen.get_path()
            if path:
                self.file_entry.set_text(path)

    def _pause_all(self) -> None:
        try:
            self.manager.pause_all()
        except Exception:  # noqa: BLE001
            pass
        self.refresh()

    def _resume_all(self) -> None:
        try:
            self.manager.resume_all()
        except Exception:  # noqa: BLE001
            pass
        self.refresh()

    def _confirm(self, title: str, body: str, button: str, on_ok) -> None:
        try:
            dialog = Adw.MessageDialog(transient_for=self.window, heading=title, body=body)
            dialog.add_response("cancel", i18n.T("common.cancel"))
            dialog.add_response("delete", button)
            dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_default_response("cancel")
            dialog.set_close_response("cancel")

            def _on_response(dlg, response) -> None:
                dlg.close()
                if response == "delete":
                    on_ok()

            dialog.connect("response", _on_response)
            dialog.present()
        except Exception:  # noqa: BLE001 - pas de dialogue possible : action directe
            on_ok()

    def _remove_torrent(self, info_hash: str) -> None:
        try:
            self.manager.remove(info_hash, delete_files=False)
        except Exception as exc:  # noqa: BLE001
            self.window.toast(str(exc))
            return
        self._selected.discard(info_hash)
        self.window.toast(i18n.T("torrents.removed_list"))
        self.refresh()

    def _delete_torrent(self, info_hash: str, name: str) -> None:
        def _do() -> None:
            try:
                self.manager.remove(info_hash, delete_files=True)
            except Exception as exc:  # noqa: BLE001
                self.window.toast(str(exc))
                return
            self._selected.discard(info_hash)
            self.window.toast(i18n.T("torrents.deleted"))
            self.refresh()

        self._confirm(
            i18n.T("torrents.confirm.delete.title"),
            i18n.T("torrents.confirm.delete.sub", name=name),
            i18n.T("torrents.confirm.delete.button"),
            _do,
        )

    def _bulk_remove(self) -> None:
        for info_hash in list(self._selected):
            try:
                self.manager.remove(info_hash, delete_files=False)
            except Exception:  # noqa: BLE001
                continue
        self._selected.clear()
        self.window.toast(i18n.T("torrents.removed_list"))
        self.refresh()

    def _bulk_delete(self) -> None:
        ids = list(self._selected)
        if not ids:
            return

        def _do() -> None:
            for info_hash in ids:
                try:
                    self.manager.remove(info_hash, delete_files=True)
                except Exception:  # noqa: BLE001
                    continue
            self._selected.clear()
            self.window.toast(i18n.T("torrents.deleted"))
            self.refresh()

        self._confirm(
            i18n.T("torrents.confirm.delete.title"),
            i18n.T("torrents.confirm.delete"),
            i18n.T("torrents.confirm.delete.button"),
            _do,
        )

    def _on_select_all(self, _button) -> None:
        if self._bulk_select:
            return
        self._bulk_select = True
        try:
            checked = bool(self.select_all.get_active())
            ids = [str(item["id"]) for item in self.manager.to_list()]
            self._selected = set(ids) if checked else set()
            for row in self._rows.values():
                row["check"].set_active(checked)
        finally:
            self._bulk_select = False
        self._update_selection()

    def _on_row_check(self, info_hash: str, button) -> None:
        if self._bulk_select:
            return
        if button.get_active():
            self._selected.add(info_hash)
        else:
            self._selected.discard(info_hash)
        self._update_selection()

    def _update_selection(self) -> None:
        count = len(self._selected)
        self.selection_bar.set_visible(count > 0)
        self.selected_label.set_text(i18n.T("torrents.selected", count=count))
        total = len(self._rows)
        self._bulk_select = True
        try:
            self.select_all.set_inconsistent(0 < count < total)
            if total:
                self.select_all.set_active(count == total)
            else:
                self.select_all.set_active(False)
        finally:
            self._bulk_select = False

    # ------------------------------------------------------------------ tableau
    def refresh(self) -> None:
        stats = self.manager.stats()
        items = self.manager.to_list()
        ids = [str(item["id"]) for item in items]
        live = set(ids)
        self._selected = {info_hash for info_hash in self._selected if info_hash in live}
        self.footer_count.set_text(i18n.T("torrents.footer.items", count=len(items)))
        self.footer_speed.set_text(
            "⬇ "
            + i18n.T("torrents.footer.speed", speed=human_speed(stats.get("down_speed")))
            + " · ⬆ "
            + human_speed(stats.get("up_speed"))
        )
        structure_changed = ids != self._row_ids
        if not structure_changed:
            for item in items:
                row = self._rows.get(str(item["id"]))
                if row is None or row["status"] != item.get("status"):
                    structure_changed = True
                    break
        if structure_changed:
            self._rebuild(items)
            return
        for item in items:
            self._update_row(self._rows[str(item["id"])], item)
        self._update_selection()

    def _rebuild(self, items: list[dict]) -> None:
        child = self.rows_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.rows_box.remove(child)
            child = next_child
        self._rows = {}
        self._row_ids = []
        if not items:
            self.rows_box.append(self.empty_label)
            self._update_selection()
            return
        for index, item in enumerate(items):
            if index:
                self.rows_box.append(Gtk.Separator())
            self.rows_box.append(self._make_row(item))
            self._row_ids.append(str(item["id"]))
        self._update_selection()

    def _status_text(self, item: dict) -> str:
        status = str(item.get("status") or "downloading")
        text = i18n.T(STATUS_KEYS.get(status, "torrents.status.downloading"))
        if item.get("error"):
            text += " — " + str(item["error"])
        return text

    def _update_row(self, row: dict, item: dict) -> None:
        status = str(item.get("status") or "downloading")
        progress = float(item.get("progress") or 0.0)
        percent = int(round(max(0.0, min(1.0, progress)) * 100))
        show_bar = status in ("downloading", "paused", "checking", "error")
        status_text = self._status_text(item)
        head = (
            i18n.T("downloads.status.percent", percent=percent, status=status_text)
            if show_bar
            else status_text
        )
        row["status_label"].set_text(head)
        row["bar"].set_visible(show_bar)
        row["bar"].set_fraction(max(0.0, min(1.0, progress)))
        bar_class = {
            "paused": "ps5-progress-paused",
            "error": "ps5-progress-error",
            "seeding": "ps5-progress-done",
        }.get(status, "ps5-progress-running")
        for name in ("ps5-progress-running", "ps5-progress-paused", "ps5-progress-done", "ps5-progress-error"):
            if name == bar_class:
                row["bar"].add_css_class(name)
            else:
                row["bar"].remove_css_class(name)
        total = int(item.get("total") or 0)
        received = int(item.get("received") or 0)
        row["size"].set_text(human_size(total) if total else human_size(received))
        down = human_speed(item.get("down_speed")) if status == "downloading" else "—"
        if status == "seeding":
            down = human_speed(item.get("up_speed"))
        row["speed"].set_text(down)
        eta = item.get("eta")
        row["eta"].set_text(
            i18n.T("downloads.eta.left", eta=human_eta(int(eta)))
            if status == "downloading" and eta
            else "—"
        )
        row["status"] = status

    def _make_row(self, item: dict) -> Gtk.Widget:
        info_hash = str(item["id"])
        status = str(item.get("status") or "downloading")
        name = str(item.get("name") or info_hash)
        type_key = file_type({"name": name, "kind": "torrent"})
        if type_key in ("other", "web"):
            type_key = "torrent"

        row = Gtk.Box(spacing=8, margin_start=10, margin_end=10, margin_top=6, margin_bottom=6)
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        check.set_active(info_hash in self._selected)
        check.connect("toggled", lambda button, h=info_hash: self._on_row_check(h, button))
        row.append(check)

        icon = Gtk.Image.new_from_icon_name(type_icon(type_key))
        icon.set_pixel_size(22)
        icon.set_valign(Gtk.Align.CENTER)
        row.append(icon)

        name_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
        name_box.set_valign(Gtk.Align.CENTER)
        name_label = Gtk.Label(label=name, xalign=0)
        name_label.set_ellipsize(Pango.EllipsizeMode.END)
        name_label.set_tooltip_text(str(item.get("dest") or ""))
        subtitle = i18n.T("torrents.type")
        peers = int(item.get("peers") or 0)
        if peers:
            subtitle += " · " + i18n.T("torrents.peers", count=peers)
        sub_label = Gtk.Label(label=subtitle, xalign=0, css_classes=["dim-label", "caption"])
        sub_label.set_ellipsize(Pango.EllipsizeMode.END)
        name_box.append(name_label)
        name_box.append(sub_label)
        row.append(name_box)

        size_label = Gtk.Label(xalign=0, css_classes=["numeric"], width_chars=9)
        size_label.set_size_request(84, -1)
        size_label.set_valign(Gtk.Align.CENTER)
        row.append(size_label)

        status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        status_box.set_valign(Gtk.Align.CENTER)
        status_box.set_size_request(170, -1)
        status_label = Gtk.Label(xalign=0, css_classes=["caption"])
        status_label.set_ellipsize(Pango.EllipsizeMode.END)
        bar = Gtk.ProgressBar()
        bar.set_valign(Gtk.Align.CENTER)
        status_box.append(status_label)
        status_box.append(bar)
        row.append(status_box)

        speed_label = Gtk.Label(xalign=0, css_classes=["numeric", "caption"])
        speed_label.set_size_request(88, -1)
        speed_label.set_valign(Gtk.Align.CENTER)
        row.append(speed_label)

        eta_label = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
        eta_label.set_size_request(104, -1)
        eta_label.set_valign(Gtk.Align.CENTER)
        row.append(eta_label)

        added_label = Gtk.Label(label=time_ago(item.get("created")), xalign=0, css_classes=["dim-label", "caption"])
        added_label.set_size_request(88, -1)
        added_label.set_valign(Gtk.Align.CENTER)
        row.append(added_label)

        buttons = Gtk.Box(spacing=2, valign=Gtk.Align.CENTER)
        buttons.set_size_request(166, -1)
        buttons.set_halign(Gtk.Align.END)
        if status == "paused":
            buttons.append(
                icon_button(
                    "media-playback-start-symbolic",
                    i18n.T("torrents.resume"),
                    lambda h=info_hash: (self.manager.resume(h), self._scheduled_refresh()),
                    ["flat"],
                )
            )
        else:
            buttons.append(
                icon_button(
                    "media-playback-pause-symbolic",
                    i18n.T("torrents.pause"),
                    lambda h=info_hash: (self.manager.pause(h), self._scheduled_refresh()),
                    ["flat"],
                )
            )
        remove_button = Gtk.Button(label=i18n.T("torrents.btn.remove"))
        remove_button.set_tooltip_text(i18n.T("torrents.action.remove_list.hint"))
        remove_button.set_valign(Gtk.Align.CENTER)
        remove_button.add_css_class("flat")
        remove_button.connect("clicked", lambda *_: self._remove_torrent(info_hash))
        buttons.append(remove_button)
        delete_button = Gtk.Button(label=i18n.T("torrents.btn.delete"))
        delete_button.set_tooltip_text(i18n.T("torrents.action.delete_file.hint"))
        delete_button.set_valign(Gtk.Align.CENTER)
        delete_button.add_css_class("flat")
        delete_button.add_css_class("destructive-action")
        delete_button.connect("clicked", lambda *_: self._delete_torrent(info_hash, name))
        buttons.append(delete_button)
        row.append(buttons)

        self._rows[info_hash] = {
            "status": status,
            "check": check,
            "bar": bar,
            "size": size_label,
            "speed": speed_label,
            "eta": eta_label,
            "status_label": status_label,
        }
        self._update_row(self._rows[info_hash], item)
        return row

    def _scheduled_refresh(self) -> None:
        self.refresh()
