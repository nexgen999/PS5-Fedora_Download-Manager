"""Page Téléchargements : barre d'outils, tableau avec icônes, sélection.

Le tableau montre chaque téléchargement : case à cocher, icône de type, nom et
type, taille, état avec barre de progression, vitesse, temps restant, date
d'ajout et actions. « Retirer » enlève l'élément de la liste et garde le
fichier ; « Supprimer » efface le fichier du disque après confirmation.
"""

from __future__ import annotations

import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gtk, Pango  # noqa: E402

from .. import i18n  # noqa: E402
from .common import WidePage, icon_button, open_folder  # noqa: E402

STATUS_KEYS = {
    "queued": "downloads.status.added",
    "running": "downloads.status.running",
    "paused": "downloads.status.paused",
    "done": "downloads.status.done",
    "error": "downloads.status.error",
    "cancelled": "downloads.status.cancelled",
}

# Extensions par type de fichier (icône et libellé).
FILE_TYPES = {
    "apps": ("application-x-executable-symbolic", ("apk", "exe", "msi", "deb", "rpm", "appimage", "pkg", "run", "dmg", "flatpak")),
    "music": ("audio-x-generic-symbolic", ("mp3", "flac", "m4a", "wav", "ogg", "opus", "aac", "wma")),
    "video": ("video-x-generic-symbolic", ("mp4", "mkv", "webm", "avi", "mov", "ts", "m2ts", "flv", "wmv", "mpg", "mpeg")),
    "image": ("image-x-generic-symbolic", ("png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "tiff")),
    "document": ("text-x-generic-symbolic", ("pdf", "doc", "docx", "txt", "md", "odt", "rtf", "xls", "xlsx", "csv", "ppt", "pptx", "epub")),
    "archive": ("package-x-generic-symbolic", ("zip", "rar", "7z", "tar", "gz", "bz2", "xz", "iso")),
}
EXTRA_ICONS = {
    "web": "web-browser-symbolic",
    "ftp": "network-workgroup-symbolic",
    "torrent": "folder-remote-symbolic",
    "other": "folder-download-symbolic",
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


def time_ago(stamp: float | None) -> str:
    """Date relative : « il y a 5 min », « il y a 2 h »…"""
    if not stamp:
        return "—"
    minutes = max(0, int((time.time() - float(stamp)) / 60))
    if minutes < 1:
        return i18n.T("time.just_now")
    if minutes < 60:
        return i18n.T("time.minutes", count=minutes)
    hours = minutes // 60
    if hours < 24:
        return i18n.T("time.hours", count=hours)
    return i18n.T("time.days", count=hours // 24)


def file_type(item: dict) -> str:
    name = str(item.get("name") or "").lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    kind = str(item.get("kind") or "http")
    if kind == "ftp":
        return "ftp"
    if kind == "video" and str(item.get("quality") or "") == "audio":
        return "music"
    for type_key, (_icon, exts) in FILE_TYPES.items():
        if ext in exts:
            return type_key
    if kind == "video":
        return "video"
    if kind == "torrent":
        return "torrent"
    site = str(item.get("site") or "")
    if site and "." in site:
        return "web"
    return "other"


def type_icon(type_key: str) -> str:
    if type_key in FILE_TYPES:
        return FILE_TYPES[type_key][0]
    return EXTRA_ICONS.get(type_key, EXTRA_ICONS["other"])


def kind_icon(item: dict) -> str:
    return type_icon(file_type(item))


class StatTile(Gtk.Box):
    """Petite carte d'information (titre + valeur)."""

    def __init__(self, title: str) -> None:
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=2,
            hexpand=True,
            css_classes=["card"],
            margin_top=8,
            margin_bottom=8,
            margin_start=4,
            margin_end=4,
        )
        self.title = Gtk.Label(label=title, xalign=0, css_classes=["dim-label", "caption"])
        self.value = Gtk.Label(label="—", xalign=0, css_classes=["title-4"])
        self.value.set_ellipsize(Pango.EllipsizeMode.END)
        self.append(self.title)
        self.append(self.value)

    def set_value(self, text: str) -> None:
        self.value.set_text(text)


def tool_button(icon_name: str, label: str, callback, toggle: bool = False) -> Gtk.Button:
    """Bouton de barre d'outils : icône au-dessus, libellé en dessous."""
    button = Gtk.ToggleButton() if toggle else Gtk.Button()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, halign=Gtk.Align.CENTER)
    image = Gtk.Image.new_from_icon_name(icon_name)
    image.set_pixel_size(18)
    box.append(image)
    box.append(Gtk.Label(label=label, css_classes=["caption"]))
    button.set_child(box)
    button.set_tooltip_text(label)
    button.add_css_class("flat")
    if callback is not None:
        button.connect("toggled" if toggle else "clicked", lambda *_: callback())
    return button


class DownloadsPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title=i18n.T("nav.downloads"), tag="downloads")
        self.window = window
        self.controller = window.controller
        self._row_ids: list[int] = []
        self._rows: dict[int, dict] = {}
        self._selected: set[int] = set()
        self._bulk_select = False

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

        # --------------------------------------------------------- barre d'outils
        toolbar_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card"])
        toolbar = Gtk.Box(spacing=4)
        self.add_toggle = tool_button(
            "list-add-symbolic", i18n.T("downloads.toolbar.add_url"), self._toggle_add, toggle=True
        )
        toolbar.append(self.add_toggle)
        toolbar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, margin_start=4, margin_end=4))
        toolbar.append(
            tool_button("media-playback-start-symbolic", i18n.T("downloads.toolbar.start_queue"), self._resume_all)
        )
        toolbar.append(
            tool_button("media-playback-pause-symbolic", i18n.T("downloads.toolbar.stop_queue"), self._pause_all)
        )
        toolbar.append(
            tool_button("process-stop-symbolic", i18n.T("downloads.toolbar.stop_all"), self._cancel_all)
        )
        toolbar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, margin_start=4, margin_end=4))
        toolbar.append(
            tool_button(
                "folder-open-symbolic",
                i18n.T("downloads.toolbar.open_folder"),
                lambda: open_folder(self.controller.downloads.directory),
            )
        )
        toolbar.append(
            tool_button(
                "emblem-system-symbolic",
                i18n.T("downloads.toolbar.settings"),
                lambda: self.window.show_page("settings"),
            )
        )
        toolbar_card.append(toolbar)

        # Formulaire d'ajout (masqué par défaut, bouton « Ajouter une URL »).
        self.add_revealer = Gtk.Revealer(reveal_child=False)
        add_box = Gtk.Box(spacing=8, margin_top=4)
        self.url_entry = Gtk.Entry(hexpand=True, placeholder_text=i18n.T("downloads.url"))
        self.url_entry.connect("activate", self._on_add)
        add_box.append(self.url_entry)
        labels = [i18n.T(choice[0]) for choice in ADD_CHOICES]
        self.kind_drop = Gtk.DropDown.new_from_strings(labels)
        self.kind_drop.set_selected(0)
        add_box.append(self.kind_drop)
        add_button = Gtk.Button(label=i18n.T("downloads.add.button"))
        add_button.add_css_class("suggested-action")
        add_button.connect("clicked", self._on_add)
        add_box.append(add_button)
        self.add_revealer.set_child(add_box)
        toolbar_card.append(self.add_revealer)

        # Barre de sélection (visible quand des lignes sont cochées).
        self.selection_bar = Gtk.Box(spacing=6, margin_top=4, visible=False)
        self.selected_label = Gtk.Label(xalign=0, hexpand=True, css_classes=["caption"])
        self.selection_bar.append(self.selected_label)
        self.selection_bar.append(
            icon_button(
                "list-add-symbolic",
                i18n.T("downloads.action.remove_list"),
                self._bulk_remove,
            )
        )
        self.selection_bar.append(
            icon_button(
                "user-trash-symbolic",
                i18n.T("downloads.action.delete_file"),
                self._bulk_delete,
                ["destructive-action"],
            )
        )
        toolbar_card.append(self.selection_bar)
        page.add(toolbar_card)

        # ------------------------------------------------------------- tableau
        self.table = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0, css_classes=["card"])
        header = Gtk.Box(spacing=8, margin_start=10, margin_end=10, margin_top=8, margin_bottom=8)
        self.select_all = Gtk.CheckButton(tooltip_text=i18n.T("downloads.select_all"))
        self.select_all.connect("toggled", self._on_select_all)
        header.append(self.select_all)
        columns = (
            (i18n.T("downloads.col.name"), True, -1),
            (i18n.T("downloads.col.size"), False, 84),
            (i18n.T("downloads.col.status"), False, 170),
            (i18n.T("downloads.col.speed"), False, 88),
            (i18n.T("downloads.col.eta"), False, 104),
            (i18n.T("downloads.col.added"), False, 88),
            (i18n.T("downloads.col.actions"), False, 166),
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
        self.empty_row = Gtk.Label(
            label=i18n.T("downloads.empty"),
            css_classes=["dim-label"],
            margin_top=24,
            margin_bottom=24,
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

    # ------------------------------------------------------------------ actions
    def _toggle_add(self) -> None:
        self.add_revealer.set_reveal_child(bool(self.add_toggle.get_active()))
        if self.add_toggle.get_active():
            self.url_entry.grab_focus()

    def _on_add(self, *_args) -> None:
        url = self.url_entry.get_text().strip()
        if not url:
            return
        index = int(self.kind_drop.get_selected())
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
        self.url_entry.set_text("")
        self.refresh()

    def _clear(self) -> None:
        self.controller.downloads.clear_finished()
        self.refresh()

    def _pause_all(self) -> None:
        self.controller.downloads.pause_all()
        self.refresh()

    def _resume_all(self) -> None:
        self.controller.downloads.resume_all()
        self.refresh()

    def _cancel_all(self) -> None:
        self.controller.downloads.cancel_all()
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

    def _remove_item(self, item_id: int) -> None:
        self.controller.downloads.remove(item_id)
        self._selected.discard(item_id)
        self.window.toast(i18n.T("downloads.removed_list"))
        self.refresh()

    def _delete_item(self, item_id: int) -> None:
        item = next((entry for entry in self.controller.downloads.to_list() if int(entry["id"]) == item_id), None)
        name = str(item.get("name") or "") if item else ""

        def _do() -> None:
            self.controller.downloads.delete_file(item_id)
            self._selected.discard(item_id)
            self.window.toast(i18n.T("downloads.deleted"))
            self.refresh()

        self._confirm(
            i18n.T("downloads.confirm.delete.title"),
            i18n.T("downloads.confirm.delete.sub", name=name),
            i18n.T("downloads.confirm.delete.button"),
            _do,
        )

    def _bulk_remove(self) -> None:
        for item_id in list(self._selected):
            self.controller.downloads.remove(item_id)
        self._selected.clear()
        self.window.toast(i18n.T("downloads.removed_list"))
        self.refresh()

    def _bulk_delete(self) -> None:
        ids = list(self._selected)
        if not ids:
            return

        def _do() -> None:
            for item_id in ids:
                self.controller.downloads.delete_file(item_id)
            self._selected.clear()
            self.window.toast(i18n.T("downloads.deleted"))
            self.refresh()

        self._confirm(
            i18n.T("downloads.confirm.delete.title"),
            i18n.T("downloads.confirm.delete"),
            i18n.T("downloads.confirm.delete.button"),
            _do,
        )

    def _on_select_all(self, _button) -> None:
        if self._bulk_select:
            return
        self._bulk_select = True
        try:
            checked = bool(self.select_all.get_active())
            ids = [int(item["id"]) for item in self.controller.downloads.to_list()]
            self._selected = set(ids) if checked else set()
            for row in self._rows.values():
                row["check"].set_active(checked)
        finally:
            self._bulk_select = False
        self._update_selection()

    def _on_row_check(self, item_id: int, button) -> None:
        if self._bulk_select:
            return
        if button.get_active():
            self._selected.add(item_id)
        else:
            self._selected.discard(item_id)
        self._update_selection()

    def _update_selection(self) -> None:
        count = len(self._selected)
        self.selection_bar.set_visible(count > 0)
        self.selected_label.set_text(i18n.T("downloads.selected", count=count))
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
        """Met à jour le tableau et le pied de page (sans clignotement)."""
        downloads = self.controller.downloads
        items = downloads.to_list()
        ids = [int(item["id"]) for item in items]
        live_ids = set(ids)
        self._selected = {item_id for item_id in self._selected if item_id in live_ids}
        stats = downloads.stats()
        self.footer_count.set_text(i18n.T("downloads.footer.items", count=len(items)))
        self.footer_speed.set_text(
            "⬇ " + i18n.T("downloads.footer.speed", speed=human_speed(stats.get("speed")))
        )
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
            self.rows_box.append(self.empty_row)
            self._update_selection()
            return
        for index, item in enumerate(items):
            widget = self._make_row(item)
            if index:
                self.rows_box.append(Gtk.Separator())
            self.rows_box.append(widget)
            self._row_ids.append(int(item["id"]))
        self._update_selection()

    def _status_text(self, item: dict) -> str:
        status = str(item.get("status") or "queued")
        return i18n.T(STATUS_KEYS.get(status, "downloads.status.added"))

    def _update_row(self, row: dict, item: dict) -> None:
        status = str(item.get("status") or "queued")
        received = int(item.get("received") or 0)
        total = int(item.get("total") or 0)
        progress = float(item.get("progress") or 0.0)
        percent = int(round(max(0.0, min(1.0, progress)) * 100))
        status_text = self._status_text(item)
        show_bar = status in ("running", "paused", "error")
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
            "done": "ps5-progress-done",
            "error": "ps5-progress-error",
        }.get(status, "ps5-progress-running")
        for name in ("ps5-progress-running", "ps5-progress-paused", "ps5-progress-done", "ps5-progress-error"):
            if name == bar_class:
                row["bar"].add_css_class(name)
            else:
                row["bar"].remove_css_class(name)
        row["size"].set_text(human_size(total) if total else (human_size(received) if received else "—"))
        row["speed"].set_text(human_speed(item.get("speed")) if status == "running" else "—")
        eta = item.get("eta")
        row["eta"].set_text(
            i18n.T("downloads.eta.left", eta=human_eta(int(eta)))
            if status == "running" and eta
            else "—"
        )
        row["status"] = status

    def _action_button(self, icon_name: str, tooltip: str, callback, css: list[str] | None = None) -> Gtk.Button:
        return icon_button(icon_name, tooltip, callback, css or ["flat"])

    def _text_button(self, text: str, tooltip: str, callback, css: list[str] | None = None) -> Gtk.Button:
        button = Gtk.Button(label=text)
        button.set_tooltip_text(tooltip)
        button.set_valign(Gtk.Align.CENTER)
        button.add_css_class("flat")
        for name in css or []:
            button.add_css_class(name)
        button.connect("clicked", lambda *_: callback())
        return button

    def _make_row(self, item: dict) -> Gtk.Widget:
        downloads = self.controller.downloads
        item_id = int(item["id"])
        status = str(item.get("status") or "queued")
        type_key = file_type(item)

        row = Gtk.Box(spacing=8, margin_start=10, margin_end=10, margin_top=6, margin_bottom=6)
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        check.set_active(item_id in self._selected)
        check.connect("toggled", lambda button, i=item_id: self._on_row_check(i, button))
        row.append(check)

        icon = Gtk.Image.new_from_icon_name(type_icon(type_key))
        icon.set_pixel_size(22)
        icon.set_valign(Gtk.Align.CENTER)
        row.append(icon)

        name_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
        name_box.set_valign(Gtk.Align.CENTER)
        name_label = Gtk.Label(label=str(item.get("name") or item.get("url") or ""), xalign=0)
        name_label.set_ellipsize(Pango.EllipsizeMode.END)
        name_label.set_tooltip_text(str(item.get("name") or ""))
        subtitle = i18n.T(f"downloads.type.{type_key}")
        if item.get("site"):
            subtitle += f" · {item['site']}"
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
        if status in ("running", "queued"):
            buttons.append(
                self._action_button(
                    "media-playback-pause-symbolic",
                    i18n.T("downloads.pause"),
                    lambda i=item_id: (downloads.pause(i), self.refresh()),
                )
            )
            buttons.append(
                self._action_button(
                    "process-stop-symbolic",
                    i18n.T("downloads.cancel"),
                    lambda i=item_id: (downloads.cancel(i), self.refresh()),
                )
            )
        elif status == "done":
            destination = str(item.get("dest") or "")
            buttons.append(
                self._action_button(
                    "folder-open-symbolic",
                    i18n.T("downloads.open_folder"),
                    lambda p=destination: open_folder(Path(p).parent if p else downloads.directory),
                )
            )
            buttons.append(
                self._text_button(
                    i18n.T("downloads.btn.remove"),
                    i18n.T("downloads.action.remove_list.hint"),
                    lambda i=item_id: self._remove_item(i),
                )
            )
            buttons.append(
                self._text_button(
                    i18n.T("downloads.btn.delete"),
                    i18n.T("downloads.action.delete_file.hint"),
                    lambda i=item_id: self._delete_item(i),
                    ["destructive-action"],
                )
            )
        else:
            buttons.append(
                self._action_button(
                    "media-playback-start-symbolic",
                    i18n.T("downloads.resume"),
                    lambda i=item_id: (downloads.resume(i), self.refresh()),
                )
            )
            buttons.append(
                self._text_button(
                    i18n.T("downloads.btn.remove"),
                    i18n.T("downloads.action.remove_list.hint"),
                    lambda i=item_id: self._remove_item(i),
                )
            )
        row.append(buttons)

        self._rows[item_id] = {
            "status": status,
            "check": check,
            "bar": bar,
            "size": size_label,
            "speed": speed_label,
            "eta": eta_label,
            "status_label": status_label,
        }
        self._update_row(self._rows[item_id], item)
        return row
