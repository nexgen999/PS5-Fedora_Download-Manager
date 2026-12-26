"""Point d'entrée GTK 4 / Libadwaita de PS5 Fedora - Download Manager."""

from __future__ import annotations

import subprocess
import sys
import traceback

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from . import deps, downloadmgr, i18n, paths  # noqa: E402
from .controller import Controller  # noqa: E402
from .theme import ThemeSync  # noqa: E402
from .webserver import WebServer  # noqa: E402
from .window import MainWindow  # noqa: E402


class DownloadManagerApplication(Adw.Application):
    def __init__(self, initial_page: str | None = None) -> None:
        # Chaque lancement ouvre sa propre fenêtre : une ancienne instance
        # bloquée ne peut plus empêcher l'application de s'ouvrir.
        super().__init__(
            application_id=paths.APP_ID,
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        self.initial_page = initial_page
        self.window: MainWindow | None = None
        self.controller: Controller | None = None
        self.server: WebServer | None = None
        self.theme: ThemeSync | None = None
        self._restarting = False
        self.connect("shutdown", self._on_shutdown)

    def do_activate(self) -> None:  # noqa: N802 - API GTK
        try:
            self._activate()
        except Exception as exc:  # noqa: BLE001 - erreur visible, pas de processus fantôme
            traceback.print_exc()
            deps.show_error(
                paths.APP_NAME,
                "Impossible de démarrer l'interface / Cannot start the interface:\n"
                + str(exc),
            )
            self.quit()

    def _activate(self) -> None:
        paths.ensure_dirs()
        if self.controller is None:
            self.controller = Controller(
                extra_schema=downloadmgr.DL_SCHEMA, extra_defaults=downloadmgr.DL_DEFAULTS
            )
            downloadmgr.register(self.controller)
            self.controller.subscribe(self._on_event)
        self.theme = ThemeSync()
        self.theme.apply(self.controller)
        self._apply_server()
        try:
            Gtk.Window.set_default_icon_name(paths.APP_SLUG)
        except Exception:  # noqa: BLE001
            pass
        if self.window is None:
            self.window = MainWindow(self, self.controller, self.initial_page)
            self.window.present()
            self.window.maybe_language_dialog()
            if self.controller.config.get("check_updates"):
                GLib.timeout_add(1500, self._auto_check)
        else:
            self.window.present()

    def _auto_check(self) -> bool:
        if self.controller is not None:
            self.controller.check_update_async(auto=True)
        return False

    def _apply_server(self) -> None:
        controller = self.controller
        if controller is None:
            return
        if self.server is not None:
            self.server.stop()
            self.server = None
        if not controller.config.get("api_enabled"):
            controller.web = {"running": False, "host": "", "port": 0, "error": ""}
            return
        host = str(controller.config.get("api_host") or "0.0.0.0")
        port = int(controller.config.get("api_port") or paths.DEFAULT_PORT)
        server = WebServer(controller, host, port)
        ok = server.start()
        self.server = server
        controller.web = {"running": ok, "host": host, "port": port, "error": server.error}
        if ok:
            controller.log(i18n.T("log.web.started", host=host, port=port), "info")
        else:
            controller.log(i18n.T("log.web.error", error=server.error), "err")

    def _on_event(self, kind: str, payload) -> None:
        try:
            GLib.idle_add(self._handle_event, kind, payload)
        except Exception:  # noqa: BLE001
            pass

    def _handle_event(self, kind: str, payload) -> bool:
        try:
            if (
                kind == "config"
                and isinstance(payload, dict)
                and payload.get("key") in ("api_enabled", "api_host", "api_port", "api_user")
            ):
                self._apply_server()
                if self.window is not None:
                    self.window.refresh_all()
            elif kind == "restart":
                self.restart_app()
            elif kind == "uninstall" and payload and payload.get("ok"):
                self.quit()
        except Exception as exc:  # noqa: BLE001
            if self.controller is not None:
                self.controller.log(str(exc), "err")
        return False

    def restart_app(self) -> None:
        """Relance l'application sur la nouvelle version, puis ferme l'ancienne.

        Un seul redémarrage par lancement : l'événement « restart » est reçu
        par la fenêtre et par l'application, et le poser deux fois ouvrait
        deux fenêtres.
        """
        if self._restarting:
            return
        self._restarting = True
        if self.controller is not None and not self.controller.config.get("auto_restart"):
            self.controller.log(i18n.T("updates.restart.manual"), "info")
            self.quit()
            return
        launcher = paths.launcher_path()
        try:
            subprocess.Popen([launcher], start_new_session=True, close_fds=True)
        except OSError as exc:
            self._restarting = False
            if self.controller is not None:
                self.controller.log(str(exc), "err")
            return
        self.quit()

    def _on_shutdown(self, *_args) -> None:
        if self.server is not None:
            self.server.stop()
            self.server = None
        if self.controller is not None:
            try:
                self.controller.downloads.cancel_all()
            except Exception:  # noqa: BLE001
                pass
            try:
                if self.controller.torrents is not None:
                    self.controller.torrents.shutdown()
            except Exception:  # noqa: BLE001
                pass


def _claim_launch(window_seconds: float = 12.0) -> bool:
    """Refuse un lancement en double juste après un démarrage.

    Après une mise à jour, une ancienne version relançait l'application deux
    fois. La première instance prend le verrou et continue ; la seconde voit
    qu'une instance vient de démarrer et s'arrête sans ouvrir de fenêtre.
    """
    import fcntl
    import json
    import os
    import time

    paths.ensure_dirs()
    lock_path = paths.STATE_HOME / "launch.lock"
    try:
        handle = open(lock_path, "a+", encoding="utf-8")
    except OSError:
        return True
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        handle.seek(0)
        raw = handle.read()
        now = time.time()
        previous: dict = {}
        try:
            loaded = json.loads(raw) if raw.strip() else {}
            if isinstance(loaded, dict):
                previous = loaded
        except ValueError:
            previous = {}
        try:
            pid = int(previous.get("pid") or 0)
            started = float(previous.get("ts") or 0)
        except (TypeError, ValueError):
            pid, started = 0, 0.0
        if pid and pid != os.getpid() and 0 <= now - started < window_seconds:
            alive = True
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                alive = False
            except PermissionError:
                alive = True
            if alive:
                return False
        handle.seek(0)
        handle.truncate()
        handle.write(json.dumps({"pid": os.getpid(), "ts": now}))
        handle.flush()
        return True
    except OSError:
        return True
    finally:
        try:
            handle.close()
        except OSError:
            pass


def main(initial_page: str | None = None, remaining: list[str] | None = None) -> int:
    if not _claim_launch():
        return 0
    application = DownloadManagerApplication(initial_page)
    argv = [sys.argv[0], *(remaining or [])]
    return application.run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
