"""Page Téléchargements : tableau, statistiques, ajout, pause, reprise, retrait.

Le tableau montre chaque téléchargement (icône, nom, état, progression, taille,
vitesse) avec les boutons Démarrer / Arrêter / Effacer. Un panneau au-dessus
affiche les informations globales : vitesse totale, données reçues, taille
restante, nombre de téléchargements actifs.
"""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gtk, Pango  # noqa: E402

from .. import i18n  # noqa: E402
from .common import WidePage, icon_button, open_folder  # noqa: E402

STATUS_KEYS = {
    "queued": "downloads.status.queued",
    "running": "downloads.status.running",
    "paused": "downloads.status.paused",
    "done": "downloads.status.done",
    "error": "downloads.status.error",
    "cancelled": "downloads.status.cancelled",
}

KIND_ICONS = {
    "video": "video-x-generic-symbolic",
    "audio": "audio-x-generic-symbolic",
    "ftp": "network-workgroup-symbolic",
}

# Choix proposés à l'ajout : (libellé, kind, qualité, format audio).
ADD_CHOICES = (
    ("downloads.add.kind.auto", None, None, None),
    ("downloads.add.kind.video", "video", None, None),
    ("downloads.add.kind.1080", "video", "1080", None),
    ("downloads.add.kind.720", "video", "720", None),
    ("downloads.add.kind.480", "video", "480", None),
    ("downloads.add.kind.mp3", "audio", "audio", "mp3"),
    ("downloads.add.kind.flac", "audio", "audio", "flac"),
)


def human_size(value: int | float | None) -> str:
    if not value:
        return "0 o"
    size = float(value)
    for unit in ("o", "Ko", "Mo", "Go"):
        if size < 1024 or unit == "Go":
            return f"{size:.0f} {unit}" if unit == "o" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} Go"


def human_speed(value: int | float | None) -> str:
    speed = float(value or 0)
    if speed <= 0:
        return "—"
    if speed < 1024:
        return f"{speed:.0f} o/s"
    if speed < 1024 * 1024:
        return f"{speed / 1024:.1f} Ko/s"
    return f"{speed / (1024 * 1024):.2f} Mo/s"


def human_eta(seconds: int | None) -> str:
    if seconds is None or seconds < 0:
        return "—"
    if seconds < 60:
        return f"{int(seconds)} s"
    if seconds < 3600:
        return f"{int(seconds // 60)} min {int(seconds % 60)} s"
    return f"{int(seconds // 3600)} h {int((seconds % 3600) // 60)} min"


def kind_icon(item: dict) -> str:
    kind = str(item.get("kind") or "http")
    if kind == "video":
        if str(item.get("quality") or "") == "audio":
            return KIND_ICONS["audio"]
        return KIND_ICONS["video"]
    if kind == "ftp":
        return KIND_ICONS["ftp"]
    site = str(item.get("site") or "")
    if site and "." in site:
        return "web-browser-symbolic"
    name = str(item.get("name") or "").lower()
    if name.endswith((".mp3", ".flac", ".m4a", ".wav", ".ogg", ".opus")):
        return KIND_ICONS["audio"]
    if name.endswith((".mp4", ".mkv", ".webm", ".avi", ".mov", ".ts", ".m2ts")):
        return KIND_ICONS["video"]
    return "folder-download-symbolic"


class StatTile(Gtk.Box):
    """Petite carte d'information (titre + valeur)."""

    def __init__(self, title: str) -> None:
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=2,
            hexpand=True,
            css_classes=["card"],
            margin_top=4,
            margin_bottom=4,
            margin_start=4,
            margin_end=4,
        )
        self.set_margin_top(8)
        self.set_margin_bottom(8)
        self.title = Gtk.Label(label=title, xalign=0, css_classes=["dim-label", "caption"])
        self.value = Gtk.Label(label="—", xalign=0, css_classes=["title-4"])
        self.value.set_ellipsize(Pango.EllipsizeMode.END)
        self.append(self.title)
        self.append(self.value)

    def set_value(self, text: str) -> None:
        self.value.set_text(text)


class DownloadsPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title=i18n.T("nav.downloads"), tag="downloads")
        self.window = window
        self.controller = window.controller
        self._row_ids: list[int] = []
        self._rows: dict[int, dict] = {}
        self._list_rows: list[Gtk.Widget] = []

        # Boutons de la barre du haut quand cette page est ouverte.
        self.header_buttons = [
            (
                "folder-open-symbolic",
                i18n.T("downloads.open_folder"),
                lambda: open_folder(self.controller.downloads.directory),
            ),
            ("user-trash-symbolic", i18n.T("downloads.clear"), self._clear),
        ]

        page = WidePage()

        # ----------------------------------------------------- panneau d'infos
        self.stats_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0, homogeneous=True)
        self.tile_speed = StatTile(i18n.T("downloads.stats.speed"))
        self.tile_active = StatTile(i18n.T("downloads.stats.active"))
        self.tile_done = StatTile(i18n.T("downloads.stats.done"))
        self.tile_received = StatTile(i18n.T("downloads.stats.received"))
        self.tile_total = StatTile(i18n.T("downloads.stats.total"))
        for tile in (
            self.tile_speed,
            self.tile_active,
            self.tile_done,
            self.tile_received,
            self.tile_total,
        ):
            self.stats_box.append(tile)
        page.add(self.stats_box)

        # --------------------------------------------------------------- ajout
        add_group = Adw.PreferencesGroup(
            title=i18n.T("downloads.add"), description=i18n.T("downloads.add.sub")
        )
        self.url_row = Adw.EntryRow(title=i18n.T("downloads.url"))
        self.url_row.connect("apply", self._on_add)
        self.url_row.add_suffix(
            icon_button("list-add-symbolic", i18n.T("downloads.add.button"), self._on_add)
        )
        add_group.add(self.url_row)

        self.kind_row = Adw.ComboRow(title=i18n.T("downloads.add.kind"))
        labels = [i18n.T(choice[0]) for choice in ADD_CHOICES]
        self.kind_row.set_model(Gtk.StringList.new(labels))
        try:
            self.kind_row.set_subtitle(i18n.T("downloads.add.kind.sub"))
        except Exception:  # noqa: BLE001
            pass
        self.kind_row.set_selected(0)
        add_group.add(self.kind_row)
        page.add(add_group)

        # ------------------------------------------------------------- tableau
        self.list_group = Adw.PreferencesGroup(title=i18n.T("downloads.list"))
        self.table = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.table.add_css_class("card")
        header = Gtk.Box(spacing=12, margin_start=12, margin_end=12, margin_top=8, margin_bottom=8)
        for text, expand, width in (
            (i18n.T("downloads.col.name"), True, -1),
            (i18n.T("downloads.col.progress"), False, 190),
            (i18n.T("downloads.col.speed"), False, 96),
            (i18n.T("downloads.col.actions"), False, 150),
        ):
            label = Gtk.Label(label=text, xalign=0, css_classes=["dim-label", "caption-heading"])
            if expand:
                label.set_hexpand(True)
            if width > 0:
                label.set_size_request(width, -1)
            header.append(label)
        self.table.append(header)
        self.table.append(Gtk.Separator())
        self.empty_row = Gtk.Label(
            label=i18n.T("downloads.empty"),
            css_classes=["dim-label"],
            margin_top=24,
            margin_bottom=24,
        )
        self.rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.table.append(self.rows_box)
        holder = Adw.PreferencesRow(activatable=False)
        holder.set_child(self.table)
        self.list_group.add(holder)
        page.add(self.list_group)
        self.set_child(page)
        self.refresh()

    # ------------------------------------------------------------------ actions
    def _on_add(self, *_args) -> None:
        url = self.url_row.get_text().strip()
        if not url:
            return
        index = int(self.kind_row.get_selected())
        if index < 0 or index >= len(ADD_CHOICES):
            index = 0
        _label, kind, quality, audio_format = ADD_CHOICES[index]
        try:
            self.controller.downloads.add(
                url, kind=kind, quality=quality, audio_format=audio_format
            )
        except ValueError as exc:
            self.window.toast(str(exc))
            return
        self.url_row.set_text("")
        self.refresh()

    def _clear(self) -> None:
        self.controller.downloads.clear_finished()
        self.refresh()

    # ------------------------------------------------------------------ tableau
    def refresh(self) -> None:
        """Met à jour les statistiques et le tableau (sans clignotement)."""
        downloads = self.controller.downloads
        stats = downloads.stats()
        self.tile_speed.set_value(human_speed(stats.get("speed")))
        self.tile_active.set_value(
            i18n.T("downloads.stats.active.value", active=stats.get("active", 0), queued=stats.get("queued", 0))
        )
        self.tile_done.set_value(str(stats.get("done", 0)))
        self.tile_received.set_value(human_size(stats.get("received")))
        self.tile_total.set_value(human_size(stats.get("total")))
        items = downloads.to_list()
        ids = [int(item["id"]) for item in items]
        structure_changed = ids != self._row_ids
        if not structure_changed:
            for item in items:
                row = self._rows.get(int(item["id"]))
                if row is None or row["status"] != item.get("status"):
                    structure_changed = True
                    break
        if structure_changed:
            self._rebuild(items)
            return
        for item in items:
            self._update_row(self._rows[int(item["id"])], item)

    def _rebuild(self, items: list[dict]) -> None:
        child = self.rows_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.rows_box.remove(child)
            child = next_child
        self._rows = {}
        self._row_ids = []
        if not items:
            self.rows_box.append(self.empty_row)
            return
        for index, item in enumerate(items):
            widget = self._make_row(item)
            if index:
                self.rows_box.append(Gtk.Separator())
            self.rows_box.append(widget)
            self._row_ids.append(int(item["id"]))

    def _update_row(self, row: dict, item: dict) -> None:
        status = str(item.get("status") or "queued")
        received = int(item.get("received") or 0)
        total = item.get("total")
        row["status_label"].set_text(self._status_text(item))
        if total:
            row["bar"].set_fraction(min(1.0, received / max(1, int(total))))
            row["bar"].set_visible(True)
        elif status == "running":
            row["bar"].set_visible(True)
        else:
            row["bar"].set_visible(False)
        if total:
            row["size"].set_text(f"{human_size(received)} / {human_size(total)}")
        else:
            row["size"].set_text(human_size(received) if received else "—")
        row["speed"].set_text(
            human_speed(item.get("speed")) if status in ("running", "queued") else "—"
        )
        if item.get("error"):
            row["status_label"].set_text(f"{i18n.T(STATUS_KEYS.get(status, 'downloads.status.error'))} — {item['error']}")
        row["status"] = status

    def _status_text(self, item: dict) -> str:
        status = str(item.get("status") or "queued")
        text = i18n.T(STATUS_KEYS.get(status, "downloads.status.queued"))
        if status == "done" and item.get("site"):
            text += f" · {item['site']}"
        return text

    def _make_row(self, item: dict) -> Gtk.Widget:
        row = Gtk.Box(spacing=12, margin_start=12, margin_end=12, margin_top=8, margin_bottom=8)
        icon = Gtk.Image.new_from_icon_name(kind_icon(item))
        icon.set_pixel_size(22)
        icon.set_valign(Gtk.Align.CENTER)
        row.append(icon)

        name_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        name_box.set_valign(Gtk.Align.CENTER)
        name_label = Gtk.Label(label=str(item.get("name") or item.get("url") or ""), xalign=0)
        name_label.set_ellipsize(Pango.EllipsizeMode.END)
        try:
            name_label.set_max_width_chars(48)
        except Exception:  # noqa: BLE001
            pass
        status_label = Gtk.Label(label=self._status_text(item), xalign=0, css_classes=["dim-label", "caption"])
        status_label.set_ellipsize(Pango.EllipsizeMode.END)
        name_box.append(name_label)
        name_box.append(status_label)
        row.append(name_box)

        progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        progress_box.set_valign(Gtk.Align.CENTER)
        progress_box.set_size_request(190, -1)
        bar = Gtk.ProgressBar()
        bar.set_valign(Gtk.Align.CENTER)
        received = int(item.get("received") or 0)
        total = item.get("total")
        status = str(item.get("status") or "queued")
        if total:
            bar.set_fraction(min(1.0, received / max(1, int(total))))
        size_label = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"])
        progress_box.append(bar)
        progress_box.append(size_label)
        row.append(progress_box)

        speed_label = Gtk.Label(xalign=0, css_classes=["numeric"])
        speed_label.set_size_request(96, -1)
        speed_label.set_valign(Gtk.Align.CENTER)
        row.append(speed_label)

        buttons = Gtk.Box(spacing=2, valign=Gtk.Align.CENTER)
        buttons.set_size_request(150, -1)
        buttons.set_halign(Gtk.Align.END)
        downloads = self.controller.downloads
        item_id = int(item["id"])
        if status in ("running", "queued"):
            buttons.append(
                icon_button(
                    "media-playback-pause-symbolic",
                    i18n.T("downloads.pause"),
                    lambda i=item_id: (downloads.pause(i), self.refresh()),
                )
            )
            buttons.append(
                icon_button(
                    "process-stop-symbolic",
                    i18n.T("downloads.cancel"),
                    lambda i=item_id: (downloads.cancel(i), self.refresh()),
                    ["flat"],
                )
            )
        elif status in ("paused", "error", "cancelled"):
            buttons.append(
                icon_button(
                    "media-playback-start-symbolic",
                    i18n.T("downloads.resume"),
                    lambda i=item_id: (downloads.resume(i), self.refresh()),
                )
            )
            buttons.append(
                icon_button(
                    "user-trash-symbolic",
                    i18n.T("downloads.remove"),
                    lambda i=item_id: (downloads.remove(i), self.refresh()),
                )
            )
        elif status == "done":
            destination = str(item.get("dest") or "")
            buttons.append(
                icon_button(
                    "folder-open-symbolic",
                    i18n.T("downloads.open_folder"),
                    lambda p=destination: open_folder(Path(p).parent if p else downloads.directory),
                )
            )
            buttons.append(
                icon_button(
                    "user-trash-symbolic",
                    i18n.T("downloads.remove"),
                    lambda i=item_id: (downloads.remove(i), self.refresh()),
                )
            )
        row.append(buttons)

        self._rows[item_id] = {
            "status": status,
            "bar": bar,
            "size": size_label,
            "speed": speed_label,
            "status_label": status_label,
        }
        self._update_row(self._rows[item_id], item)
        return row
