"""Partie propre à PS5 Fedora - Download Manager.

Réglages de l'application (section « application »), actions et état. Le
moteur de téléchargement est celui de la base (``downloads.py``) ; ce module
lui donne le dossier de destination, le nombre de téléchargements simultanés,
la limite de débit, la reprise automatique et les notifications.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from . import i18n, paths

DL_SCHEMA = [
    {
        "key": "dl_folder",
        "type": "string",
        "section": "application",
        "title": "dl.setting.folder",
        "subtitle": "dl.setting.folder.sub",
        "apply": "downloads",
    },
    {
        "key": "dl_simultaneous",
        "type": "int",
        "section": "application",
        "title": "dl.setting.simultaneous",
        "subtitle": "dl.setting.simultaneous.sub",
        "min": 1,
        "max": 5,
        "step": 1,
        "apply": "downloads",
    },
    {
        "key": "dl_speed_limit",
        "type": "int",
        "section": "application",
        "title": "dl.setting.speed",
        "subtitle": "dl.setting.speed.sub",
        "min": 0,
        "max": 1_048_576,
        "step": 64,
        "apply": "downloads",
    },
    {
        "key": "dl_auto_resume",
        "type": "bool",
        "section": "application",
        "title": "dl.setting.auto_resume",
        "subtitle": "dl.setting.auto_resume.sub",
        "apply": "downloads",
    },
    {
        "key": "dl_notifications",
        "type": "bool",
        "section": "application",
        "title": "dl.setting.notifications",
        "subtitle": "dl.setting.notifications.sub",
        "apply": "none",
    },
]

DL_DEFAULTS = {
    "dl_folder": "",
    "dl_simultaneous": 2,
    "dl_speed_limit": 0,
    "dl_auto_resume": True,
    "dl_notifications": True,
}


def download_folder(controller) -> Path:
    """Dossier de destination : réglage s'il est rempli, sinon dossier par défaut."""
    raw = str(controller.config.get("dl_folder") or "").strip()
    if raw:
        return Path(raw).expanduser()
    return paths.DOWNLOADS_DIR


def _notify_done(controller, item) -> None:
    if not controller.config.get("dl_notifications"):
        return
    body = i18n.T("dl.notify.done", name=item.name)
    try:
        from gi.repository import Gio

        application = Gio.Application.get_default()
        if application is not None:
            note = Gio.Notification.new(paths.APP_NAME)
            note.set_body(body)
            application.send_notification("download-done", note)
            return
    except Exception:  # noqa: BLE001 - notification facultative
        pass
    try:
        subprocess.Popen(
            ["notify-send", paths.APP_NAME, body],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass


def _open_folder(folder: Path) -> None:
    for command in (["xdg-open", str(folder)],):
        try:
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except OSError:
            continue


def apply_settings(controller) -> None:
    """Pousse les réglages de l'app vers le gestionnaire de téléchargements."""
    folder = download_folder(controller)
    controller.downloads.configure(
        directory=folder,
        max_parallel=int(controller.config.get("dl_simultaneous") or 1),
        speed_limit_kbps=int(controller.config.get("dl_speed_limit") or 0),
    )


def register(controller) -> None:
    """Inscrit les actions, l'état et le comportement propres à l'application."""
    downloads = controller.downloads
    downloads.on_done = lambda item: _notify_done(controller, item)
    apply_settings(controller)

    def _on_event(kind, payload) -> None:
        if kind == "config" and isinstance(payload, dict):
            key = str(payload.get("key") or "")
            if key.startswith("dl_"):
                apply_settings(controller)

    controller.subscribe(_on_event)

    if controller.config.get("dl_auto_resume"):
        downloads.restore_pending()

    def open_folder(ctrl, **_kwargs):
        folder = downloads.directory
        _open_folder(folder)
        return {"ok": True, "message": i18n.T("dl.action.open_folder.result", folder=str(folder))}

    def pause_all(ctrl, **_kwargs):
        count = downloads.pause_all()
        return {"ok": True, "message": i18n.T("dl.action.pause_all.result", count=count)}

    def resume_all(ctrl, **_kwargs):
        count = downloads.resume_all()
        return {"ok": True, "message": i18n.T("dl.action.resume_all.result", count=count)}

    def clear_finished(ctrl, **_kwargs):
        downloads.clear_finished()
        return {"ok": True, "message": i18n.T("dl.action.clear_finished.result")}

    def clear_history(ctrl, **_kwargs):
        downloads.clear_history()
        return {"ok": True, "message": i18n.T("dl.history.cleared")}

    controller.register_action("dl.open_folder", "dl.action.open_folder", open_folder)
    controller.register_action("dl.pause_all", "dl.action.pause_all", pause_all)
    controller.register_action("dl.resume_all", "dl.action.resume_all", resume_all)
    controller.register_action("dl.clear_finished", "dl.action.clear_finished", clear_finished)
    controller.register_action(
        "dl.clear_history", "dl.action.clear_history", clear_history, danger=True
    )

    def state() -> dict:
        items = downloads.to_list()
        return {
            "folder": str(downloads.directory),
            "active": sum(1 for i in items if i.get("status") in ("queued", "running")),
            "done": sum(1 for i in items if i.get("status") == "done"),
            "paused": sum(1 for i in items if i.get("status") in ("paused", "error", "cancelled")),
            "history": len(downloads.history_list()),
            "parallel": downloads.max_parallel,
            "speed_limit": downloads.speed_limit_kbps,
        }

    controller.register_state(state)
