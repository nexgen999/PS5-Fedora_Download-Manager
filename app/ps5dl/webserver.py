"""API de contrôle web + page web statique (bibliothèque standard seulement).

Accès : http://<ip>:<port>/ (port dans les Réglages, actif au premier
lancement, sans mot de passe). Compte facultatif : nom + mot de passe créés
dans les Réglages ; la session utilise un cookie.

Routes JSON (/api/...) :
  GET  /api/auth            état de l'authentification
  POST /api/login           {"user", "password"}
  POST /api/logout
  GET  /api/lang            textes de la langue active
  GET  /api/state           état complet (app, réglages, tâches, MAJ, web)
  GET  /api/settings        schéma + valeurs
  POST /api/settings        {"key", "value"}
  POST /api/account         {"user", "password"} ou {"clear": true}
  POST /api/action          {"name"} (+ arguments)
  POST /api/command         {"command"}  /  POST /api/command/stop
  GET  /api/logs?since=N    /  POST /api/logs/clear
  POST /api/update/check    /  POST /api/update/install
  POST /api/downloads/add   {"url", "kind", "quality", "audio_format"}
  POST /api/downloads/<pause|resume|cancel|remove|clear>   {"id"}
  GET  /api/statuses        état des moteurs (yt-dlp, ffmpeg, libtorrent)
  POST /api/torrents/add    {"magnet"} ou {"path"} ou {"data"} (base64)
  POST /api/torrents/<pause|resume|remove>   {"id"}
  GET  /api/ftp/sites       liste des sites (mots de passe masqués)
  POST /api/ftp/sites       {"action": "save"|"delete", ...}
  POST /api/ftp/local       {"path"}  /  POST /api/ftp/list  {"site_id", "path"}
  POST /api/ftp/test        {"site_id"}  (vérifie la connexion)
  POST /api/ftp/mkdir       {"site_id", "path"}
  POST /api/ftp/delete      {"site_id", "path", "is_dir"}
  POST /api/ftp/rename      {"site_id", "old", "new"}
  POST /api/ftp/chmod       {"site_id", "path", "mode"}  (SITE CHMOD)
  POST /api/ftp/download    {"site_id", "path"}  (ajoute au gestionnaire)
  POST /api/ftp/upload      {"site_id", "local", "remote_dir"}  (fichier ou dossier)
  POST /api/ftp/local/mkdir | rename | delete | chmod | open
  GET  /api/git/repos       dépôts, catégories, jetons (masqués), fournisseurs
  POST /api/git/repos       {"action": "save"|"delete"|"duplicate"|"move"|"pin"|"refresh"|"refresh_all"|"clear_cache", ...}
  POST /api/git/releases    {"repo_id", "refresh"}  (releases + assets)
  POST /api/git/categories  {"action": "save"|"delete", ...}
  POST /api/git/tokens      {"action": "save"|"delete"|"test", ...}
  POST /api/git/readme      {"repo_id"}  (texte du README, sans navigateur)
  POST /api/git/download    {"repo_id", "tag", "asset"}  (ajoute au gestionnaire)
  POST /api/uninstall
"""

from __future__ import annotations

import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from . import i18n, paths
from .controller import ActionError

SESSION_COOKIE = "ps5dl_session"
SESSION_TTL = 12 * 3600

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def _translate_choice_label(label: str) -> str:
    return i18n.T(label) if "." in label else label


def translated_schema(controller) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    order = {key: index for index, (key, _label) in enumerate(controller.sections())}
    schema = sorted(
        controller.schema(), key=lambda entry: order.get(str(entry.get("section", "")), 999)
    )
    for entry in schema:
        item = dict(entry)
        item["title"] = i18n.T(str(entry.get("title", "")))
        item["subtitle"] = i18n.T(str(entry.get("subtitle", "")))
        item["section_title"] = i18n.T(dict(controller.sections()).get(entry.get("section", ""), ""))
        if item.get("type") in ("choice", "language"):
            item["choices"] = [
                [value, _translate_choice_label(label)]
                for value, label in entry.get("choices", [])
            ]
        if item.get("type") == "language":
            item["choices"] = [
                [code, name] for code, name in i18n.language_choices()
            ]
        entries.append(item)
    return entries


class WebServer:
    def __init__(self, controller, host: str, port: int) -> None:
        self.controller = controller
        self.host = host
        self.port = int(port)
        self.httpd: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.sessions: dict[str, float] = {}
        self._lock = threading.Lock()
        self.error = ""

    @property
    def running(self) -> bool:
        return self.httpd is not None

    def start(self) -> bool:
        if self.httpd is not None:
            return True
        try:
            server = ThreadingHTTPServer((self.host, self.port), Handler)
        except OSError as exc:
            self.error = str(exc)
            return False
        server.daemon_threads = True
        server.controller = self.controller  # type: ignore[attr-defined]
        server.web = self  # type: ignore[attr-defined]
        self.httpd = server
        self.error = ""
        self.thread = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.3}, daemon=True
        )
        self.thread.start()
        return True

    def stop(self) -> None:
        if self.httpd is not None:
            server = self.httpd
            self.httpd = None
            try:
                server.shutdown()
                server.server_close()
            except Exception:  # noqa: BLE001
                pass
        with self._lock:
            self.sessions.clear()


class Handler(BaseHTTPRequestHandler):
    server_version = "PS5FedoraDownloadManager"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------ journalisation
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    # ------------------------------------------------------------ outils
    @property
    def _controller(self):
        return self.server.controller  # type: ignore[attr-defined]

    @property
    def _web(self) -> WebServer:
        return self.server.web  # type: ignore[attr-defined]

    def _auth_required(self) -> bool:
        controller = self._controller
        return bool(controller.config.get("api_user")) and bool(
            controller.config.get("api_password_hash")
        )

    def _token(self) -> str:
        header = self.headers.get("Cookie", "")
        for part in header.split(";"):
            key, _, value = part.strip().partition("=")
            if key == SESSION_COOKIE:
                return value.strip()
        return ""

    def _logged_in(self) -> bool:
        if not self._auth_required():
            return True
        token = self._token()
        if not token:
            return False
        with self._web._lock:
            expiry = self._web.sessions.get(token)
            if expiry and expiry > time.time():
                return True
            self._web.sessions.pop(token, None)
        return False

    def _send(self, status: int, body: bytes, content_type: str, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, payload: dict[str, Any], status: int = 200) -> None:
        headers: dict[str, str] = {}
        if "_set_cookie" in payload:
            token = str(payload.pop("_set_cookie"))
            if token:
                cookie = f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL}"
            else:
                cookie = f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
            headers["Set-Cookie"] = cookie
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", headers)

    # ------------------------------------------------------------ HTTP
    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle("DELETE")

    def _handle(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        if path == "/api" or path.startswith("/api/"):
            length = 0
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            raw = self.rfile.read(length) if length > 0 else b""
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
            except ValueError:
                self._json({"ok": False, "error": "JSON invalide"}, 400)
                return
            if not isinstance(body, dict):
                body = {}
            try:
                status, payload = self._api(method, path, query, body)
            except ActionError as exc:
                status, payload = 400, {"ok": False, "error": str(exc)}
            except ValueError as exc:
                status, payload = 400, {"ok": False, "error": str(exc)}
            except Exception as exc:  # noqa: BLE001
                status, payload = 500, {"ok": False, "error": str(exc)}
            self._json(payload, status)
            return
        if method != "GET":
            self._json({"ok": False, "error": "méthode refusée"}, 405)
            return
        self._static(path)

    # ------------------------------------------------------------ statique
    def _static(self, path: str) -> None:
        name = "index.html" if path in ("", "/") else path.lstrip("/")
        if name.startswith("api/") or ".." in name or name.startswith(".") or "/" in name:
            self._json({"ok": False, "error": "introuvable"}, 404)
            return
        target = (paths.WEB_DIR / name).resolve()
        try:
            target.relative_to(paths.WEB_DIR.resolve())
        except ValueError:
            self._json({"ok": False, "error": "introuvable"}, 404)
            return
        if not target.is_file():
            self._send(404, b"404 - introuvable", "text/plain; charset=utf-8")
            return
        content_type = MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send(200, target.read_bytes(), content_type)

    # ------------------------------------------------------------ API
    def _api(self, method: str, path: str, query: dict[str, list[str]], body: dict[str, Any]):
        controller = self._controller

        # --- routes publiques (sans session)
        if path == "/api/auth" and method == "GET":
            logged = self._logged_in()
            return 200, {
                "ok": True,
                "required": self._auth_required(),
                "logged_in": logged,
                "user": str(controller.config.get("api_user") or "") if logged else "",
            }
        if path == "/api/login" and method == "POST":
            user = str(body.get("user") or "")
            password = str(body.get("password") or "")
            if controller.verify_login(user, password):
                token = secrets.token_urlsafe(32)
                with self._web._lock:
                    self._web.sessions[token] = time.time() + SESSION_TTL
                return 200, {"ok": True, "_set_cookie": token}
            return 401, {"ok": False, "error": i18n.T("login.bad")}
        if path == "/api/logout" and method == "POST":
            token = self._token()
            with self._web._lock:
                self._web.sessions.pop(token, None)
            return 200, {"ok": True, "_set_cookie": ""}
        # Textes de l'interface : publics, la page de connexion en a besoin.
        if path == "/api/lang" and method == "GET":
            return 200, {
                "ok": True,
                "code": controller.language,
                "dir": "rtl" if i18n.is_rtl(controller.language) else "ltr",
                "texts": i18n.texts(controller.language),
                "languages": [[code, name] for code, name in i18n.language_choices()],
                "app_name": paths.APP_NAME,
                "version": paths.APP_VERSION,
            }

        # --- tout le reste demande la session si un compte existe
        if not self._logged_in():
            return 401, {"ok": False, "error": "auth"}

        if path == "/api/state" and method == "GET":
            state = controller.state()
            state["actions"] = [
                {
                    "name": action["name"],
                    "label": i18n.T(action["label_key"]),
                    "danger": action["danger"],
                }
                for action in controller.actions()
            ]
            state["translated"] = {
                "app_name": paths.APP_NAME,
                "sections": [[key, i18n.T(label)] for key, label in controller.sections()],
            }
            return 200, {"ok": True, "state": state}
        if path == "/api/settings" and method == "GET":
            return 200, {
                "ok": True,
                "schema": translated_schema(controller),
                "values": controller.settings(),
                "account": controller.account(),
            }
        if path == "/api/settings" and method == "POST":
            key = str(body.get("key") or "")
            controller.set_setting(key, body.get("value"))
            return 200, {"ok": True, "values": controller.settings()}
        if path == "/api/account" and method == "POST":
            if body.get("clear"):
                controller.clear_account()
                return 200, {"ok": True, "account": controller.account()}
            controller.set_account(str(body.get("user") or ""), str(body.get("password") or ""))
            return 200, {"ok": True, "account": controller.account()}
        if path == "/api/action" and method == "POST":
            name = str(body.get("name") or "")
            args = {key: value for key, value in body.items() if key != "name"}
            result = controller.action(name, **args)
            return 200, {"ok": True, "result": result}
        if path == "/api/command" and method == "POST":
            controller.run_command(str(body.get("command") or ""))
            return 200, {"ok": True}
        if path == "/api/command/stop" and method == "POST":
            return 200, {"ok": True, "stopped": controller.stop_command()}
        if path == "/api/logs" and method == "GET":
            try:
                since = int((query.get("since") or ["0"])[0])
            except ValueError:
                since = 0
            return 200, {
                "ok": True,
                "lines": controller.logs(since),
                "seq": controller.log_seq,
            }
        if path == "/api/logs/clear" and method == "POST":
            controller.clear_log()
            return 200, {"ok": True}
        if path == "/api/update/check" and method == "POST":
            controller.check_update_async()
            return 200, {"ok": True}
        if path == "/api/update/install" and method == "POST":
            controller.install_update_async()
            return 200, {"ok": True}
        if path == "/api/downloads/add" and method == "POST":
            item = controller.downloads.add(
                str(body.get("url") or ""),
                kind=body.get("kind") or None,
                quality=body.get("quality") or None,
                audio_format=body.get("audio_format") or None,
            )
            return 200, {"ok": True, "item": item.to_dict()}
        if path == "/api/torrents/add" and method == "POST":
            from . import torrents as torrents_mod

            if controller.torrents is None:
                raise ValueError("Gestionnaire de torrents indisponible")
            try:
                if body.get("magnet"):
                    info_hash = controller.torrents.add_magnet(str(body["magnet"]))
                elif body.get("path"):
                    info_hash = controller.torrents.add_file(str(body["path"]))
                elif body.get("data"):
                    info_hash = controller.torrents.add_bytes(torrents_mod.decode_upload(str(body["data"])))
                else:
                    raise ValueError("Lien magnet ou fichier .torrent attendu")
            except torrents_mod.TorrentError as exc:
                raise ValueError(str(exc)) from exc
            return 200, {"ok": True, "id": info_hash}
        if path.startswith("/api/torrents/") and method == "POST":
            from . import torrents as torrents_mod

            action = path.rsplit("/", 1)[-1]
            if controller.torrents is None:
                raise ValueError("Gestionnaire de torrents indisponible")
            if action == "remove_all":
                return 200, {
                    "ok": True,
                    "done": controller.torrents.remove_all(delete_files=bool(body.get("delete_files"))),
                }
            if action == "pause_all":
                return 200, {"ok": True, "done": controller.torrents.pause_all()}
            if action == "resume_all":
                return 200, {"ok": True, "done": controller.torrents.resume_all()}
            info_hash = str(body.get("id") or "")
            try:
                if action == "pause":
                    done = controller.torrents.pause(info_hash)
                elif action == "resume":
                    done = controller.torrents.resume(info_hash)
                elif action == "remove":
                    # Retire de la liste. Le fichier reste, sauf demande explicite.
                    done = controller.torrents.remove(info_hash, delete_files=bool(body.get("delete_files")))
                elif action == "delete":
                    done = controller.torrents.remove(info_hash, delete_files=True)
                else:
                    return 404, {"ok": False, "error": "route inconnue"}
            except torrents_mod.TorrentError as exc:
                raise ValueError(str(exc)) from exc
            return 200, {"ok": True, "done": done}
        if path.startswith("/api/ftp/") and method in ("GET", "POST"):
            from . import ftp as ftp_mod

            if controller.ftp is None:
                raise ValueError("Gestionnaire FTP indisponible")
            manager = controller.ftp
            if path == "/api/ftp/sites" and method == "GET":
                return 200, {"ok": True, "sites": manager.sites(mask=True)}
            if path == "/api/ftp/sites" and method == "POST":
                try:
                    if str(body.get("action") or "") == "delete":
                        done = manager.delete_site(str(body.get("id") or ""))
                        return 200, {"ok": True, "done": done}
                    if str(body.get("action") or "") == "duplicate":
                        copy = manager.duplicate_site(str(body.get("id") or ""))
                        copy["password"] = ""
                        copy["has_password"] = True
                        return 200, {"ok": True, "site": copy}
                    saved = manager.save_site(body)
                    saved["password"] = ""
                    saved["has_password"] = True
                    return 200, {"ok": True, "site": saved}
                except ftp_mod.FtpError as exc:
                    raise ValueError(str(exc)) from exc
            try:
                if path == "/api/ftp/local" and method == "POST":
                    return 200, {"ok": True, **manager.list_local(body.get("path") or None)}
                if path == "/api/ftp/local/mkdir" and method == "POST":
                    return 200, {"ok": True, "path": manager.mkdir_local(str(body.get("path") or ""))}
                if path == "/api/ftp/local/rename" and method == "POST":
                    return 200, {
                        "ok": True,
                        "path": manager.rename_local(str(body.get("old") or ""), str(body.get("new") or "")),
                    }
                if path == "/api/ftp/local/delete" and method == "POST":
                    return 200, {
                        "ok": True,
                        "done": manager.delete_local(str(body.get("path") or ""), bool(body.get("is_dir"))),
                    }
                if path == "/api/ftp/local/chmod" and method == "POST":
                    return 200, {
                        "ok": True,
                        "mode": manager.chmod_local(str(body.get("path") or ""), body.get("mode")),
                    }
                if path == "/api/ftp/local/open" and method == "POST":
                    return 200, {"ok": True, "path": manager.open_local(str(body.get("path") or ""))}
                if path == "/api/ftp/test" and method == "POST":
                    return 200, {"ok": True, "path": manager.test_site(str(body.get("site_id") or ""))}
                if path == "/api/ftp/chmod" and method == "POST":
                    return 200, {
                        "ok": True,
                        "mode": manager.chmod_remote(
                            str(body.get("site_id") or ""), str(body.get("path") or ""), body.get("mode")
                        ),
                    }
                if path == "/api/ftp/list" and method == "POST":
                    return 200, {"ok": True, **manager.list_remote(str(body.get("site_id") or ""), body.get("path"))}
                if path == "/api/ftp/mkdir" and method == "POST":
                    created = manager.mkdir_remote(str(body.get("site_id") or ""), str(body.get("path") or ""))
                    return 200, {"ok": True, "path": created}
                if path == "/api/ftp/delete" and method == "POST":
                    done = manager.delete_remote(
                        str(body.get("site_id") or ""), str(body.get("path") or ""), bool(body.get("is_dir"))
                    )
                    return 200, {"ok": True, "done": done}
                if path == "/api/ftp/rename" and method == "POST":
                    renamed = manager.rename_remote(
                        str(body.get("site_id") or ""), str(body.get("old") or ""), str(body.get("new") or "")
                    )
                    return 200, {"ok": True, "path": renamed}
                if path == "/api/ftp/download" and method == "POST":
                    spec = manager.download_spec(str(body.get("site_id") or ""), str(body.get("path") or ""))
                    item = controller.downloads.add(spec["url"], name=spec["name"], kind="ftp")
                    return 200, {"ok": True, "item": item.to_dict()}
                if path == "/api/ftp/upload" and method == "POST":
                    target = manager.upload_tree(
                        str(body.get("site_id") or ""),
                        str(body.get("local") or ""),
                        str(body.get("remote_dir") or "/"),
                    )
                    return 200, {"ok": True, "path": target}
            except ftp_mod.FtpError as exc:
                raise ValueError(str(exc)) from exc
            return 404, {"ok": False, "error": "route inconnue"}
        if path.startswith("/api/git/") and method in ("GET", "POST"):
            from . import git as git_mod

            if controller.git is None:
                raise ValueError("Gestionnaire de dépôts Git indisponible")
            manager = controller.git
            if path == "/api/git/repos" and method == "GET":
                return 200, {
                    "ok": True,
                    "repos": manager.repos(),
                    "categories": manager.categories(),
                    "tokens": manager.tokens(),
                    "providers": git_mod.PROVIDERS,
                    "summary": manager.summary(),
                }
            if path == "/api/git/repos" and method == "POST":
                action = str(body.get("action") or "save")
                repo_id = str(body.get("id") or "")
                try:
                    if action == "delete":
                        return 200, {"ok": True, "done": manager.delete_repo(repo_id)}
                    if action == "duplicate":
                        return 200, {"ok": True, "repo": manager.duplicate_repo(repo_id)}
                    if action == "move":
                        return 200, {"ok": True, "repo": manager.move_repo(repo_id, str(body.get("category") or ""))}
                    if action == "pin":
                        return 200, {"ok": True, "repo": manager.set_pinned(repo_id, bool(body.get("pinned")))}
                    if action == "refresh":
                        return 200, {"ok": True, "repo": manager.refresh_repo(repo_id)}
                    if action == "refresh_all":
                        return 200, {"ok": True, **manager.refresh_all()}
                    if action == "clear_cache":
                        return 200, {"ok": True, "count": manager.clear_cache(repo_id or None)}
                    saved = manager.save_repo(body)
                    return 200, {"ok": True, "repo": saved}
                except git_mod.GitError as exc:
                    raise ValueError(str(exc)) from exc
            if path == "/api/git/releases" and method == "POST":
                repo_id = str(body.get("repo_id") or "")
                try:
                    if body.get("refresh", True):
                        repo = manager.refresh_repo(repo_id)
                    else:
                        repo = manager.repo(repo_id)
                        if not repo.get("fetched_at"):
                            repo = manager.refresh_repo(repo_id)
                except git_mod.GitError as exc:
                    raise ValueError(str(exc)) from exc
                return 200, {"ok": True, "repo": repo}
            if path == "/api/git/categories" and method == "POST":
                action = str(body.get("action") or "save")
                try:
                    if action == "delete":
                        return 200, {"ok": True, "done": manager.delete_category(str(body.get("id") or ""))}
                    saved_cat = manager.save_category(body)
                    return 200, {"ok": True, "category": saved_cat, "categories": manager.categories()}
                except git_mod.GitError as exc:
                    raise ValueError(str(exc)) from exc
            if path == "/api/git/tokens" and method == "POST":
                action = str(body.get("action") or "save")
                try:
                    if action == "delete":
                        return 200, {"ok": True, "done": manager.delete_token(str(body.get("id") or ""))}
                    if action == "test":
                        token_value = str(body.get("token") or "").strip()
                        provider = str(body.get("provider") or "").strip()
                        host = str(body.get("host") or "").strip()
                        token_id = str(body.get("id") or "")
                        if token_id and not token_value:
                            for entry in manager.tokens(mask=False):
                                if str(entry.get("id")) == token_id:
                                    token_value = str(entry.get("token") or "")
                                    provider = provider or str(entry.get("provider") or "")
                                    host = host or str(entry.get("host") or "")
                                    break
                        result = manager.test_token(provider, host, token_value)
                        return 200, {"ok": True, **result}
                    saved_token = manager.save_token(body)
                    return 200, {"ok": True, "token": saved_token, "tokens": manager.tokens()}
                except git_mod.GitError as exc:
                    raise ValueError(str(exc)) from exc
            if path == "/api/git/readme" and method == "POST":
                try:
                    readme = manager.readme(str(body.get("repo_id") or ""))
                except git_mod.GitError as exc:
                    raise ValueError(str(exc)) from exc
                return 200, {"ok": True, **readme}
            if path == "/api/git/download" and method == "POST":
                try:
                    spec = manager.asset_spec(
                        str(body.get("repo_id") or ""),
                        str(body.get("tag") or ""),
                        str(body.get("asset") or ""),
                    )
                except git_mod.GitError as exc:
                    raise ValueError(str(exc)) from exc
                item = controller.downloads.add(
                    spec["url"], name=spec["name"], kind="http", headers=spec["headers"]
                )
                return 200, {"ok": True, "item": item.to_dict()}
            return 404, {"ok": False, "error": "route inconnue"}
        if path.startswith("/api/downloads/") and method == "POST":
            action = path.rsplit("/", 1)[-1]
            if action == "clear":
                # Retire les terminés de la liste. Les fichiers restent sur le disque.
                controller.downloads.clear_finished()
                return 200, {"ok": True}
            if action == "cancel_all":
                controller.downloads.cancel_all()
                return 200, {"ok": True}
            try:
                item_id = int(body.get("id"))
            except (TypeError, ValueError):
                raise ValueError("identifiant attendu")
            if action == "pause":
                done = controller.downloads.pause(item_id)
            elif action == "resume":
                done = controller.downloads.resume(item_id)
            elif action == "cancel":
                done = controller.downloads.cancel(item_id)
            elif action == "remove":
                # Retire de la liste. Un fichier terminé est conservé.
                done = controller.downloads.remove(item_id)
            elif action == "delete":
                # Supprime le fichier du disque et retire l'élément de la liste.
                done = controller.downloads.delete_file(item_id)
            else:
                return 404, {"ok": False, "error": "route inconnue"}
            return 200, {"ok": True, "done": done}
        if path == "/api/uninstall" and method == "POST":
            controller.uninstall_async()
            return 200, {"ok": True}
        return 404, {"ok": False, "error": "route inconnue"}
