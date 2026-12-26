"""Partie propre à PS5 Fedora - Download Manager.

Réglages de l'application répartis par catégorie (application, HTTP, FTP,
torrents, vidéo), actions et état. Le moteur de téléchargement est celui de la
base (``downloads.py``) ; ce module lui donne le dossier de destination, le
nombre de téléchargements simultanés, la limite de débit, la reprise
automatique, les notifications, les réglages HTTP / vidéo et branche les
gestionnaires FTP (``ftp.py``) et torrents (``torrents.py``).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from . import deps, ftp, git, i18n, paths, torrents, video

DL_SCHEMA = [
    # ------------------------------------------------------------- application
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
    # -------------------------------------------------------------------- HTTP
    {
        "key": "dl_http_user_agent",
        "type": "choice",
        "section": "http",
        "title": "dl.http.user_agent",
        "subtitle": "dl.http.user_agent.sub",
        "choices": [
            ("chrome", "dl.http.ua.chrome"),
            ("firefox", "dl.http.ua.firefox"),
            ("edge", "dl.http.ua.edge"),
            ("safari", "dl.http.ua.safari"),
            ("opera", "dl.http.ua.opera"),
            ("brave", "dl.http.ua.brave"),
            ("vivaldi", "dl.http.ua.vivaldi"),
            ("android", "dl.http.ua.android"),
            ("ios", "dl.http.ua.ios"),
        ],
        "apply": "downloads",
    },
    {
        "key": "dl_http_retries",
        "type": "int",
        "section": "http",
        "title": "dl.http.retries",
        "subtitle": "dl.http.retries.sub",
        "min": 0,
        "max": 10,
        "step": 1,
        "apply": "downloads",
    },
    {
        "key": "dl_gofile_token",
        "type": "string",
        "section": "http",
        "title": "dl.http.gofile_token",
        "subtitle": "dl.http.gofile_token.sub",
        "apply": "downloads",
    },
    # --------------------------------------------------------------------- FTP
    {
        "key": "dl_ftp_passive",
        "type": "bool",
        "section": "ftp",
        "title": "dl.ftp.passive",
        "subtitle": "dl.ftp.passive.sub",
        "apply": "ftp",
    },
    {
        "key": "dl_ftp_timeout",
        "type": "int",
        "section": "ftp",
        "title": "dl.ftp.timeout",
        "subtitle": "dl.ftp.timeout.sub",
        "min": 5,
        "max": 300,
        "step": 5,
        "apply": "ftp",
    },
    # ----------------------------------------------------------------- torrent
    {
        "key": "dl_torrent_port",
        "type": "int",
        "section": "torrent",
        "title": "dl.torrent.port",
        "subtitle": "dl.torrent.port.sub",
        "min": 1024,
        "max": 65535,
        "step": 1,
        "apply": "torrent",
    },
    {
        "key": "dl_torrent_seed",
        "type": "bool",
        "section": "torrent",
        "title": "dl.torrent.seed",
        "subtitle": "dl.torrent.seed.sub",
        "apply": "torrent",
    },
    {
        "key": "dl_torrent_peers",
        "type": "int",
        "section": "torrent",
        "title": "dl.torrent.peers",
        "subtitle": "dl.torrent.peers.sub",
        "min": 10,
        "max": 500,
        "step": 10,
        "apply": "torrent",
    },
    # ------------------------------------------------------------------- vidéo
    {
        "key": "dl_video_quality",
        "type": "choice",
        "section": "video",
        "title": "dl.video.quality",
        "subtitle": "dl.video.quality.sub",
        "choices": list(video.QUALITY_CHOICES),
        "apply": "downloads",
    },
    {
        "key": "dl_video_audio",
        "type": "choice",
        "section": "video",
        "title": "dl.video.audio",
        "subtitle": "dl.video.audio.sub",
        "choices": [
            ("mp3", "dl.video.audio.mp3"),
            ("flac", "dl.video.audio.flac"),
            ("m4a", "dl.video.audio.m4a"),
        ],
        "apply": "downloads",
    },
    {
        "key": "dl_video_mp4",
        "type": "bool",
        "section": "video",
        "title": "dl.video.mp4",
        "subtitle": "dl.video.mp4.sub",
        "apply": "downloads",
    },
]

DL_DEFAULTS = {
    "dl_folder": "",
    "dl_simultaneous": 2,
    "dl_speed_limit": 0,
    "dl_auto_resume": True,
    "dl_notifications": True,
    "dl_http_user_agent": "chrome",
    "dl_http_retries": 2,
    "dl_gofile_token": "",
    "dl_ftp_passive": True,
    "dl_ftp_timeout": 30,
    "dl_torrent_port": 6881,
    "dl_torrent_seed": False,
    "dl_torrent_peers": 100,
    "dl_video_quality": "best",
    "dl_video_audio": "mp3",
    "dl_video_mp4": True,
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
    """Pousse les réglages de l'app vers les gestionnaires (téléchargements, FTP, torrents)."""
    folder = download_folder(controller)
    config = controller.config
    controller.downloads.configure(
        directory=folder,
        max_parallel=int(config.get("dl_simultaneous") or 1),
        speed_limit_kbps=int(config.get("dl_speed_limit") or 0),
        user_agent=str(config.get("dl_http_user_agent") or ""),
        retries=int(config.get("dl_http_retries") or 0),
        gofile_token=str(config.get("dl_gofile_token") or ""),
        video_quality=str(config.get("dl_video_quality") or "best"),
        video_audio_format=str(config.get("dl_video_audio") or "mp3"),
        video_convert_mp4=bool(config.get("dl_video_mp4")),
    )
    if controller.ftp is not None:
        controller.ftp.configure(
            directory=controller.downloads.directory,
            passive=bool(config.get("dl_ftp_passive")),
            timeout=int(config.get("dl_ftp_timeout") or 30),
        )
    if controller.torrents is not None:
        controller.torrents.configure(
            directory=controller.downloads.directory,
            seed=bool(config.get("dl_torrent_seed")),
            port=int(config.get("dl_torrent_port") or 6881),
            max_peers=int(config.get("dl_torrent_peers") or 100),
        )


def register(controller) -> None:
    """Inscrit les actions, l'état et le comportement propres à l'application."""
    downloads = controller.downloads
    downloads.on_done = lambda item: _notify_done(controller, item)

    controller.ftp = ftp.FtpManager(
        downloads.directory,
        sites_file=paths.STATE_HOME / "ftp_sites.json",
        on_change=lambda: controller.emit("ftp", None),
        passive=bool(controller.config.get("dl_ftp_passive")),
        timeout=int(controller.config.get("dl_ftp_timeout") or 30),
    )
    controller.git = git.GitManager(
        state_file=paths.STATE_HOME / "git_repos.json",
        on_change=lambda: controller.emit("git", None),
    )
    controller.torrents = torrents.TorrentManager(
        downloads.directory,
        state_file=paths.STATE_HOME / "torrents.json",
        on_change=lambda: controller.emit("torrents", None),
        on_log=controller.log,
        seed=bool(controller.config.get("dl_torrent_seed")),
        port=int(controller.config.get("dl_torrent_port") or 6881),
        max_peers=int(controller.config.get("dl_torrent_peers") or 100),
        restore=bool(controller.config.get("dl_auto_resume")),
    )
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

    def install_tools(ctrl, **_kwargs):
        """Installe les outils manquants (une seule demande de mot de passe)."""
        _ok, remaining = deps.ensure_runtime_dependencies(
            log=lambda line: ctrl.log(str(line), "out")
        )
        if ctrl.torrents is not None:
            try:
                ctrl.torrents.reload_engine()
            except Exception:  # noqa: BLE001
                pass
        if remaining:
            return {
                "ok": False,
                "message": i18n.T(
                    "dl.action.install_tools.failed", tools=", ".join(remaining)
                ),
            }
        return {"ok": True, "message": i18n.T("dl.action.install_tools.done")}

    controller.register_action("dl.open_folder", "dl.action.open_folder", open_folder)
    controller.register_action("dl.pause_all", "dl.action.pause_all", pause_all)
    controller.register_action("dl.resume_all", "dl.action.resume_all", resume_all)
    controller.register_action("dl.clear_finished", "dl.action.clear_finished", clear_finished)
    controller.register_action(
        "dl.clear_history", "dl.action.clear_history", clear_history, danger=True
    )
    controller.register_action("dl.install_tools", "dl.action.install_tools", install_tools)

    def state() -> dict:
        items = downloads.to_list()
        stats = downloads.stats()
        torrent_stats = controller.torrents.stats() if controller.torrents is not None else {}
        top = {
            "downloads": items,
            "download_stats": stats,
            "torrents": controller.torrents.to_list() if controller.torrents is not None else [],
            "torrent_stats": torrent_stats,
            "ftp_sites": controller.ftp.sites() if controller.ftp is not None else [],
            "git": controller.git.summary() if controller.git is not None else {},
            "history": downloads.history_list()[:20],
            "capabilities": {
                "yt_dlp": video.available(),
                "yt_dlp_version": video.version(),
                "ffmpeg": video.ffmpeg_available(),
                "libtorrent": torrents.available(),
                "libtorrent_error": torrents.import_error(),
            },
        }
        summary = {
            "folder": str(downloads.directory),
            "active": sum(1 for i in items if i.get("status") in ("queued", "running")),
            "done": sum(1 for i in items if i.get("status") == "done"),
            "paused": sum(1 for i in items if i.get("status") in ("paused", "error", "cancelled")),
            "history": len(downloads.history_list()),
            "parallel": downloads.max_parallel,
            "speed_limit": downloads.speed_limit_kbps,
            "torrents": torrent_stats.get("total", 0),
            "ftp_sites": len(top["ftp_sites"]),
            "git_repos": int((top.get("git") or {}).get("repos", 0)),
        }
        return {"state": summary, "top": top}

    controller.register_state(state)
