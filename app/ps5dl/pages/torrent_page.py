"""Page Torrents : magnet et fichiers .torrent, tableau, pause, reprise, retrait.

Le moteur est libtorrent (``torrents.py``). Sans libtorrent, la page explique
comment l'installer.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gio, Gtk, Pango  # noqa: E402

from .. import i18n  # noqa: E402
from .common import WidePage, icon_button, open_folder  # noqa: E402
from .downloads import StatTile, human_size, human_speed  # noqa: E402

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

        self.header_buttons = [
            (
                "folder-open-symbolic",
                i18n.T("downloads.open_folder"),
                lambda: open_folder(self.controller.downloads.directory),
            ),
            ("view-refresh-symbolic", i18n.T("torrents.refresh"), self.refresh),
        ]

        page = WidePage()

        # ------------------------------------------------------ statistiques
        stats_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, homogeneous=True)
        self.tile_down = StatTile(i18n.T("torrents.stats.down"))
        self.tile_up = StatTile(i18n.T("torrents.stats.up"))
        self.tile_active = StatTile(i18n.T("torrents.stats.active"))
        self.tile_total = StatTile(i18n.T("torrents.stats.total"))
        for tile in (self.tile_down, self.tile_up, self.tile_active, self.tile_total):
            stats_box.append(tile)
        page.add(stats_box)

        # --------------------------------------------------------------- ajout
        add_group = Adw.PreferencesGroup(
            title=i18n.T("torrents.add"), description=i18n.T("torrents.add.sub")
        )
        self.magnet_row = Adw.EntryRow(title=i18n.T("torrents.magnet"))
        self.magnet_row.connect("apply", self._on_add_magnet)
        self.magnet_row.add_suffix(
            icon_button("list-add-symbolic", i18n.T("torrents.add.button"), self._on_add_magnet)
        )
        add_group.add(self.magnet_row)
        self.file_row = Adw.EntryRow(title=i18n.T("torrents.file"))
        browse_button = icon_button(
            "document-open-symbolic", i18n.T("torrents.browse"), self._browse
        )
        self.file_row.add_suffix(browse_button)
        self.file_row.add_suffix(
            icon_button("list-add-symbolic", i18n.T("torrents.add.button"), self._on_add_file)
        )
        add_group.add(self.file_row)
        page.add(add_group)

        if not self.manager_available():
            info_group = Adw.PreferencesGroup(title=i18n.T("torrents.unavailable.title"))
            info_row = Adw.ActionRow(
                title=i18n.T("torrents.unavailable.title"),
                subtitle=i18n.T("torrents.unavailable.sub"),
            )
            try:
                info_row.set_subtitle_lines(3)
            except Exception:  # noqa: BLE001
                pass
            info_group.add(info_row)
            page.add(info_group)

        # ------------------------------------------------------------- tableau
        list_group = Adw.PreferencesGroup(title=i18n.T("torrents.list"))
        self.table = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.table.add_css_class("card")
        header = Gtk.Box(spacing=12, margin_start=12, margin_end=12, margin_top=8, margin_bottom=8)
        for text, expand, width in (
            (i18n.T("torrents.col.name"), True, -1),
            (i18n.T("torrents.col.progress"), False, 190),
            (i18n.T("torrents.col.speed"), False, 110),
            (i18n.T("torrents.col.actions"), False, 110),
        ):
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
        holder = Adw.PreferencesRow(activatable=False)
        holder.set_child(self.table)
        list_group.add(holder)
        page.add(list_group)
        self.set_child(page)
        self.refresh()

    def manager_available(self) -> bool:
        try:
            from .. import torrents

            return torrents.available()
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------ actions
    def _on_add_magnet(self, *_args) -> None:
        uri = self.magnet_row.get_text().strip()
        if not uri:
            return
        try:
            self.manager.add_magnet(uri)
        except Exception as exc:  # noqa: BLE001 - TorrentError ou erreur libtorrent
            self.window.toast(str(exc))
            return
        self.magnet_row.set_text("")
        self.window.toast(i18n.T("torrents.added"))
        self.refresh()

    def _on_add_file(self, *_args) -> None:
        path = self.file_row.get_text().strip()
        if not path:
            return
        try:
            self.manager.add_file(path)
        except Exception as exc:  # noqa: BLE001
            self.window.toast(str(exc))
            return
        self.file_row.set_text("")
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
                self.file_row.set_text(path)

    # ------------------------------------------------------------------ tableau
    def refresh(self) -> None:
        stats = self.manager.stats()
        self.tile_down.set_value(human_speed(stats.get("down_speed")))
        self.tile_up.set_value(human_speed(stats.get("up_speed")))
        self.tile_active.set_value(str(stats.get("active", 0)))
        self.tile_total.set_value(str(stats.get("total", 0)))
        items = self.manager.to_list()
        ids = [str(item["id"]) for item in items]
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
            return
        for index, item in enumerate(items):
            if index:
                self.rows_box.append(Gtk.Separator())
            self.rows_box.append(self._make_row(item))
            self._row_ids.append(str(item["id"]))

    def _status_text(self, item: dict) -> str:
        status = str(item.get("status") or "downloading")
        text = i18n.T(STATUS_KEYS.get(status, "torrents.status.downloading"))
        if item.get("error"):
            text += " — " + str(item["error"])
        elif int(item.get("peers") or 0):
            text += " · " + i18n.T("torrents.peers", count=int(item.get("peers") or 0))
        return text

    def _update_row(self, row: dict, item: dict) -> None:
        status = str(item.get("status") or "downloading")
        received = int(item.get("received") or 0)
        total = int(item.get("total") or 0)
        row["bar"].set_fraction(min(1.0, float(item.get("progress") or 0.0)))
        row["size"].set_text(
            f"{human_size(received)} / {human_size(total)}" if total else human_size(received)
        )
        row["status_label"].set_text(self._status_text(item))
        down = human_speed(item.get("down_speed")) if status == "downloading" else "—"
        if status == "seeding":
            down = human_speed(item.get("up_speed"))
        row["speed"].set_text(down)
        row["status"] = status

    def _make_row(self, item: dict) -> Gtk.Widget:
        row = Gtk.Box(spacing=12, margin_start=12, margin_end=12, margin_top=8, margin_bottom=8)
        icon = Gtk.Image.new_from_icon_name("folder-remote-symbolic")
        icon.set_pixel_size(22)
        icon.set_valign(Gtk.Align.CENTER)
        row.append(icon)

        name_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        name_box.set_valign(Gtk.Align.CENTER)
        name_label = Gtk.Label(label=str(item.get("name") or item.get("id") or ""), xalign=0)
        name_label.set_ellipsize(Pango.EllipsizeMode.END)
        name_label.set_tooltip_text(str(item.get("dest") or ""))
        status_label = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
        status_label.set_ellipsize(Pango.EllipsizeMode.END)
        name_box.append(name_label)
        name_box.append(status_label)
        row.append(name_box)

        progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        progress_box.set_valign(Gtk.Align.CENTER)
        progress_box.set_size_request(190, -1)
        bar = Gtk.ProgressBar()
        size_label = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
        progress_box.append(bar)
        progress_box.append(size_label)
        row.append(progress_box)

        speed_label = Gtk.Label(xalign=0, css_classes=["numeric"])
        speed_label.set_size_request(110, -1)
        speed_label.set_valign(Gtk.Align.CENTER)
        row.append(speed_label)

        buttons = Gtk.Box(spacing=2, valign=Gtk.Align.CENTER)
        buttons.set_size_request(110, -1)
        buttons.set_halign(Gtk.Align.END)
        info_hash = str(item["id"])
        status = str(item.get("status") or "downloading")
        if status == "paused":
            buttons.append(
                icon_button(
                    "media-playback-start-symbolic",
                    i18n.T("torrents.resume"),
                    lambda h=info_hash: (self.manager.resume(h), self._scheduled_refresh()),
                )
            )
        else:
            buttons.append(
                icon_button(
                    "media-playback-pause-symbolic",
                    i18n.T("torrents.pause"),
                    lambda h=info_hash: (self.manager.pause(h), self._scheduled_refresh()),
                )
            )
        buttons.append(
            icon_button(
                "user-trash-symbolic",
                i18n.T("torrents.remove"),
                lambda h=info_hash: (self.manager.remove(h), self._scheduled_refresh()),
            )
        )
        row.append(buttons)

        self._rows[info_hash] = {
            "status": status,
            "bar": bar,
            "size": size_label,
            "speed": speed_label,
            "status_label": status_label,
        }
        self._update_row(self._rows[info_hash], item)
        return row

    def _scheduled_refresh(self) -> None:
        self.refresh()
