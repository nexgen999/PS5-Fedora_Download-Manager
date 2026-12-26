"""Page Historique : liste des téléchargements terminés, ouvrir, effacer."""

from __future__ import annotations

import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from .. import i18n, paths  # noqa: E402
from .common import WidePage, icon_button, open_folder  # noqa: E402
from .downloads import human_size  # noqa: E402


class HistoryPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title=i18n.T("nav.history"), tag="history")
        self.window = window
        self.controller = window.controller
        self._rows: list[Gtk.Widget] = []

        self.header_buttons = [
            (
                "folder-open-symbolic",
                i18n.T("downloads.open_folder"),
                lambda: open_folder(self.controller.downloads.directory),
            ),
            ("user-trash-symbolic", i18n.T("dl.action.clear_history"), self._confirm_clear),
        ]

        page = WidePage(max_width=980)

        # Bouton visible en haut de la page pour vider l'historique.
        bar = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        self.clear_button = Gtk.Button(
            label=i18n.T("dl.action.clear_history"),
            icon_name="user-trash-symbolic",
            css_classes=["destructive-action"],
        )
        self.clear_button.connect("clicked", lambda *_: self._confirm_clear())
        bar.append(self.clear_button)
        page.add(bar)
        self.group = Adw.PreferencesGroup(
            title=i18n.T("dl.history.title"), description=i18n.T("dl.history.sub")
        )
        page.add(self.group)
        self._empty_row = Adw.ActionRow(
            title=i18n.T("dl.history.empty"), subtitle=i18n.T("dl.history.empty.sub")
        )
        self.set_child(page)
        self.reload()

    def _confirm_clear(self) -> None:
        self.window.confirm(
            i18n.T("dl.history.clear.title"),
            i18n.T("dl.history.clear.body"),
            i18n.T("dl.action.clear_history"),
            self._clear,
        )

    def _clear(self) -> None:
        self.controller.downloads.clear_history()
        self.reload()

    def reload(self) -> None:
        for row in self._rows:
            self.group.remove(row)
        self._rows = []
        entries = self.controller.downloads.history_list()
        self.clear_button.set_sensitive(bool(entries))
        if not entries:
            self.group.add(self._empty_row)
            self._rows.append(self._empty_row)
            return
        for entry in entries:
            row = self._make_row(entry)
            self.group.add(row)
            self._rows.append(row)

    def _make_row(self, entry: dict) -> Gtk.Widget:
        name = str(entry.get("name") or entry.get("url") or "")
        dest = str(entry.get("dest") or "")
        size = human_size(entry.get("size"))
        try:
            stamp = time.strftime("%d/%m/%Y %H:%M", time.localtime(int(entry.get("time") or 0)))
        except (OverflowError, OSError, ValueError):
            stamp = ""
        parts = [part for part in (stamp, size) if part]
        folder = str(Path(dest).parent) if dest else ""
        if folder:
            parts.append(folder)
        row = Adw.ActionRow(title=name, subtitle=" · ".join(parts))
        try:
            row.set_subtitle_lines(2)
        except Exception:  # noqa: BLE001
            pass
        if folder:
            row.add_suffix(
                icon_button(
                    "folder-open-symbolic",
                    i18n.T("downloads.open_folder"),
                    lambda p=folder: open_folder(p),
                )
            )
        return row
