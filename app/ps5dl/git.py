"""Gestionnaire de dépôts Git (GitHub, GitLab, Gitea, Forgejo).

Les dépôts, catégories (et sous-catégories) et jetons d'accès sont enregistrés
dans ``<état>/git_repos.json`` (permissions 600). Les releases et leurs assets
sont mis en cache avec le dépôt ; ``refresh_repo`` les recharge depuis l'API du
serveur. Les jetons ne sortent jamais vers la page web (masqués).

Bibliothèque standard seulement. Utilisable depuis la fenêtre GTK, la page web
et le gestionnaire de téléchargements sans état partagé (chaque appel HTTP est
indépendant).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from . import paths

ChangeCallback = Callable[[], None]

USER_AGENT = f"PS5FedoraDownloadManager/{paths.APP_VERSION} (+{paths.REPO_URL})"

# Fournisseurs reconnus : nom affiché, hôte par défaut.
PROVIDERS: dict[str, dict[str, str]] = {
    "github": {"label": "GitHub", "host": "github.com", "icon": "🐙"},
    "gitlab": {"label": "GitLab", "host": "gitlab.com", "icon": "🦊"},
    "gitea": {"label": "Gitea", "host": "gitea.com", "icon": "🍵"},
    "forgejo": {"label": "Forgejo", "host": "codeberg.org", "icon": "🛠️"},
}

DEFAULT_ICON = "📦"
DEFAULT_CATEGORY_ICON = "🗂️"
MAX_BODY = 3000
MAX_RELEASES = 20


class GitError(RuntimeError):
    """Erreur Git lisible par l'utilisateur."""


def _clean_color(value: Any) -> str:
    text = str(value or "").strip().lower()
    if len(text) == 7 and text.startswith("#") and all(ch in "0123456789abcdef" for ch in text[1:]):
        return text
    return ""


def _scheme(host: str) -> str:
    bare = str(host or "").split(":")[0].lower()
    if bare in ("localhost", "127.0.0.1", "::1", "[::1]"):
        return "http"
    return "https"


def _host_only(host: str) -> str:
    text = str(host or "").strip().lower()
    return text.split("/")[0]


def api_base(provider: str, host: str) -> str:
    """Adresse de base de l'API du serveur (gère github.com et les instances)."""
    scheme = _scheme(host)
    bare = _host_only(host).split(":")[0]
    if provider == "github":
        if bare in ("github.com", "www.github.com"):
            return "https://api.github.com"
        return f"{scheme}://{host}/api/v3"
    if provider == "gitlab":
        return f"{scheme}://{host}/api/v4"
    # Gitea et Forgejo partagent l'API /api/v1.
    return f"{scheme}://{host}/api/v1"


def detect_provider(host: str) -> str:
    bare = _host_only(host).split(":")[0]
    if bare in ("github.com", "www.github.com") or bare.startswith("github."):
        return "github"
    if bare in ("gitlab.com", "www.gitlab.com") or "gitlab" in bare:
        return "gitlab"
    if bare in ("codeberg.org", "www.codeberg.org"):
        return "forgejo"
    return "gitlab" if "gitlab" in bare else "gitea"


def parse_repo_url(text: str, provider: str = "", host: str = "") -> dict[str, str]:
    """Analyse une adresse de dépôt (https, ssh ou ``owner/repo``).

    Renvoie ``provider``, ``host``, ``path`` et ``url`` (adresse web).
    """
    raw = str(text or "").strip()
    if not raw:
        raise GitError("Adresse du dépôt attendue")
    raw_host = ""
    if raw.startswith("git@"):
        raw_host, _, raw_path = raw[4:].partition(":")
    elif "://" in raw:
        parsed = urllib.parse.urlsplit(raw)
        raw_host = parsed.netloc.rsplit("@", 1)[-1]
        raw_path = parsed.path
    else:
        parts = raw.strip("/").split("/")
        if len(parts) >= 2 and ("." in parts[0] or ":" in parts[0]):
            raw_host = parts[0]
            raw_path = "/".join(parts[1:])
        else:
            raw_path = raw.strip("/")
    raw_path = raw_path.strip().strip("/")
    if raw_path.lower().endswith(".git"):
        raw_path = raw_path[:-4]
    raw_path = re.sub(r"/{2,}", "/", raw_path).strip("/")
    segments = [part for part in raw_path.split("/") if part]
    if len(segments) < 2 or any(" " in part for part in segments):
        raise GitError("Adresse de dépôt invalide (ex. github.com/proprietaire/depot)")
    chosen_host = _host_only(raw_host) if raw_host else _host_only(host)
    chosen_provider = str(provider or "").strip().lower()
    if chosen_provider not in PROVIDERS:
        chosen_provider = ""
    if not chosen_host:
        chosen_host = PROVIDERS.get(chosen_provider or "github", {}).get("host", "github.com")
    if not raw_host and not provider:
        if not host:
            chosen_host = PROVIDERS["github"]["host"]
    if not chosen_provider:
        chosen_provider = detect_provider(chosen_host)
    path = "/".join(segments)
    scheme = _scheme(chosen_host)
    return {
        "provider": chosen_provider,
        "host": chosen_host,
        "path": path,
        "url": f"{scheme}://{chosen_host}/{path}",
    }


def _get_json(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> Any:
    merged = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }
    merged.update(headers or {})
    request = urllib.request.Request(url, headers=merged)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            parsed = json.loads(exc.read().decode("utf-8", "replace"))
            if isinstance(parsed, dict):
                detail = str(
                    parsed.get("message")
                    or parsed.get("error")
                    or parsed.get("error_description")
                    or ""
                )
        except Exception:  # noqa: BLE001
            detail = ""
        lowered = detail.lower()
        if exc.code == 401:
            raise GitError("Jeton invalide ou expiré (401)") from exc
        if exc.code == 403 and ("rate limit" in lowered or "limite" in lowered):
            raise GitError("Limite de l'API atteinte : ajoute un jeton dans « Jetons »") from exc
        if exc.code == 403:
            raise GitError("Accès refusé (403) : vérifie le jeton et ses droits") from exc
        if exc.code == 404:
            raise GitError("Dépôt introuvable (404) : vérifie l'adresse ou ajoute un jeton") from exc
        if exc.code == 429:
            raise GitError("Trop de requêtes (429) : réessaie plus tard ou ajoute un jeton") from exc
        raise GitError(f"Erreur du serveur ({exc.code}){(' : ' + detail) if detail else ''}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise GitError(f"Serveur injoignable : {exc}") from exc
    try:
        return json.loads(payload.decode("utf-8"))
    except ValueError as exc:
        raise GitError("Réponse JSON invalide du serveur") from exc


def _get_text(url: str, headers: dict[str, str] | None = None, timeout: int = 20) -> str:
    """Texte brut (README) : même gestion d'erreurs que _get_json."""
    merged = {"User-Agent": USER_AGENT}
    merged.update(headers or {})
    request = urllib.request.Request(url, headers=merged)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(400_000)
            charset = response.headers.get_content_charset() or "utf-8"
            return raw.decode(charset, "replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise GitError("README introuvable (404)") from exc
        if exc.code == 401:
            raise GitError("Jeton invalide ou expiré (401)") from exc
        if exc.code == 403:
            raise GitError("Accès refusé (403) : vérifie le jeton et ses droits") from exc
        raise GitError(f"Erreur du serveur ({exc.code})") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise GitError(f"Serveur injoignable : {exc}") from exc


def _short(text: Any, limit: int) -> str:
    value = str(text or "")
    return value if len(value) <= limit else value[: limit - 1] + "…"


def _asset(name: str, url: str, size: Any = 0, downloads: Any = 0, content_type: str = "") -> dict[str, Any]:
    try:
        size_value = int(size or 0)
    except (TypeError, ValueError):
        size_value = 0
    try:
        downloads_value = int(downloads or 0)
    except (TypeError, ValueError):
        downloads_value = 0
    return {
        "name": str(name or "fichier"),
        "url": str(url or ""),
        "size": max(0, size_value),
        "downloads": max(0, downloads_value),
        "content_type": str(content_type or ""),
    }


def _sort_assets(assets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in assets:
        if not item.get("url") or item["name"] in seen:
            continue
        seen.add(item["name"])
        result.append(item)
    result.sort(key=lambda entry: entry["name"].lower())
    return result


def _readme_bases(provider: str, host: str, path: str, page_url: str) -> tuple[str, str]:
    """Bases d'URL pour les images et liens relatifs d'un README (branche HEAD)."""
    base = (page_url or "").rstrip("/")
    if not base:
        base = f"https://{host}/{path}"
    if provider == "github":
        raw_base = f"https://raw.githubusercontent.com/{path}/HEAD/"
        web_base = f"{base}/blob/HEAD/"
    elif provider == "gitlab":
        raw_base = f"{base}/-/raw/HEAD/"
        web_base = f"{base}/-/blob/HEAD/"
    else:
        raw_base = f"{base}/raw/branch/HEAD/"
        web_base = f"{base}/src/branch/HEAD/"
    return raw_base, web_base


class GitManager:
    def __init__(
        self,
        state_file: "os.PathLike[str] | str | None" = None,
        on_change: ChangeCallback | None = None,
        timeout: int = 20,
    ) -> None:
        self.state_file = paths.STATE_HOME / "git_repos.json" if state_file is None else Path(state_file)
        self.on_change = on_change
        self.timeout = max(5, int(timeout))
        self._lock = threading.RLock()

    # ------------------------------------------------------------- persistance
    def _say(self) -> None:
        if self.on_change is not None:
            try:
                self.on_change()
            except Exception:  # noqa: BLE001
                pass

    def _load(self) -> dict[str, Any]:
        data: Any = {}
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, list):
            data = {"repos": data, "categories": [], "tokens": []}
        if not isinstance(data, dict):
            data = {}

        def _entries(key: str) -> list[dict[str, Any]]:
            value = data.get(key)
            if not isinstance(value, list):
                return []
            return [item for item in value if isinstance(item, dict) and item.get("id")]

        return {
            "repos": _entries("repos"),
            "categories": _entries("categories"),
            "tokens": _entries("tokens"),
        }

    def _write(self, data: dict[str, Any]) -> None:
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.state_file.with_name(self.state_file.name + ".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                os.chmod(temporary, 0o600)
            except OSError:
                pass
            temporary.replace(self.state_file)
        except OSError as exc:
            raise GitError(f"Enregistrement des dépôts impossible : {exc}") from exc

    # ------------------------------------------------------------------ jetons
    def _token_for(self, provider: str, host: str, data: dict[str, Any] | None = None) -> str:
        payload = data if data is not None else self._load()
        host = _host_only(host)
        exact = ""
        wildcard = ""
        for entry in payload.get("tokens", []):
            if str(entry.get("provider") or "") != provider:
                continue
            token = str(entry.get("token") or "")
            if not token:
                continue
            entry_host = _host_only(entry.get("host") or "")
            if entry_host == host:
                exact = token
                break
            if not entry_host:
                wildcard = token
        return exact or wildcard

    @staticmethod
    def _clean_token(entry: dict[str, Any], mask: bool = True) -> dict[str, Any]:
        token = str(entry.get("token") or "")
        result = {
            "id": str(entry.get("id") or ""),
            "provider": str(entry.get("provider") or "github"),
            "host": str(entry.get("host") or ""),
            "label": str(entry.get("label") or ""),
            "has_token": bool(token),
            "token": "",
            "masked": ("••••" + token[-4:]) if len(token) > 4 else ("••••" if token else ""),
            "created": int(entry.get("created") or 0),
        }
        if not mask:
            result["token"] = token
        return result

    def tokens(self, mask: bool = True) -> list[dict[str, Any]]:
        with self._lock:
            payload = self._load()
        return [self._clean_token(entry, mask) for entry in payload["tokens"]]

    def save_token(self, data: dict[str, Any]) -> dict[str, Any]:
        provider = str(data.get("provider") or "github").strip().lower()
        if provider not in PROVIDERS:
            raise GitError("Serveur inconnu pour le jeton")
        host = _host_only(data.get("host") or "")
        token = str(data.get("token") or "").strip()
        label = str(data.get("label") or "").strip()
        with self._lock:
            payload = self._load()
            existing_id = str(data.get("id") or "")
            token_id = existing_id
            existing = next((entry for entry in payload["tokens"] if str(entry.get("id")) == existing_id), None)
            if existing is not None and not token:
                token = str(existing.get("token") or "")
            if not token:
                raise GitError("Jeton vide")
            if existing is None:
                token_id = existing_id or f"t{time.time_ns()}"
                existing = {}
            cleaned = {
                "id": token_id,
                "provider": provider,
                "host": host,
                "label": label or str(existing.get("label") or "") or PROVIDERS[provider]["label"],
                "token": token,
                "created": int(existing.get("created") or time.time()),
            }
            entries = [cleaned if str(entry.get("id")) == token_id else entry for entry in payload["tokens"]]
            if not any(str(entry.get("id")) == token_id for entry in payload["tokens"]):
                entries.append(cleaned)
            payload["tokens"] = entries
            self._write(payload)
        self._say()
        return self._clean_token(cleaned)

    def delete_token(self, token_id: str) -> bool:
        with self._lock:
            payload = self._load()
            remaining = [entry for entry in payload["tokens"] if str(entry.get("id")) != str(token_id)]
            if len(remaining) == len(payload["tokens"]):
                return False
            payload["tokens"] = remaining
            self._write(payload)
        self._say()
        return True

    def test_token(self, provider: str, host: str = "", token: str = "") -> dict[str, Any]:
        """Vérifie un jeton (ou celui enregistré pour ce serveur)."""
        provider = str(provider or "").strip().lower()
        if provider not in PROVIDERS:
            raise GitError("Serveur inconnu pour le jeton")
        host = _host_only(host) or PROVIDERS[provider]["host"]
        value = str(token or "").strip()
        if not value:
            value = self._token_for(provider, host)
        if not value:
            raise GitError("Aucun jeton à tester")
        base = api_base(provider, host)
        headers = self._auth_headers(provider, value)
        payload = _get_json(f"{base}/user", headers, timeout=self.timeout)
        if not isinstance(payload, dict):
            raise GitError("Réponse inattendue du serveur")
        login = str(
            payload.get("login")
            or payload.get("username")
            or payload.get("name")
            or ""
        )
        return {"ok": True, "login": login, "provider": provider, "host": host}

    # ------------------------------------------------------------------ dépôts
    @staticmethod
    def _clean_repo(entry: dict[str, Any]) -> dict[str, Any]:
        provider = str(entry.get("provider") or "github")
        host = _host_only(entry.get("host") or PROVIDERS.get(provider, {}).get("host", "github.com"))
        path = str(entry.get("path") or "").strip("/")
        scheme = _scheme(host)
        releases = entry.get("releases")
        if not isinstance(releases, list):
            releases = []
        try:
            stars = int(entry.get("stars") or 0)
        except (TypeError, ValueError):
            stars = 0
        try:
            fetched_at = float(entry.get("fetched_at") or 0)
        except (TypeError, ValueError):
            fetched_at = 0.0
        return {
            "id": str(entry.get("id") or ""),
            "name": str(entry.get("name") or path.split("/")[-1] or host),
            "provider": provider if provider in PROVIDERS else "github",
            "host": host,
            "path": path,
            "url": str(entry.get("url") or f"{scheme}://{host}/{path}"),
            "clone_url": f"{scheme}://{host}/{path}.git",
            "ssh_url": f"git@{host}:{path}.git",
            "description": str(entry.get("description") or ""),
            "icon": str(entry.get("icon") or DEFAULT_ICON).strip()[:8] or DEFAULT_ICON,
            "color": _clean_color(entry.get("color")),
            "category": str(entry.get("category") or ""),
            "pinned": bool(entry.get("pinned")),
            "avatar": str(entry.get("avatar") or ""),
            "stars": stars,
            "language": str(entry.get("language") or ""),
            "latest_tag": str(entry.get("latest_tag") or ""),
            "latest_name": str(entry.get("latest_name") or ""),
            "latest_published": str(entry.get("latest_published") or ""),
            "release_count": int(entry.get("release_count") or len(releases)),
            "fetched_at": int(fetched_at),
            "fetch_error": str(entry.get("fetch_error") or ""),
            "releases": releases,
        }

    def _public_repo(self, entry: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        repo = self._clean_repo(entry)
        repo["has_token"] = bool(
            self._token_for(repo["provider"], repo["host"], payload)
        )
        return repo

    def repos(self, mask: bool = True) -> list[dict[str, Any]]:
        with self._lock:
            payload = self._load()
            entries = [self._public_repo(entry, payload) for entry in payload["repos"]]
        entries.sort(key=lambda item: (not item["pinned"], item["name"].lower()))
        if mask:
            # Les releases restent dans la réponse (cache pour l'affichage).
            return entries
        return entries

    def repo(self, repo_id: str) -> dict[str, Any]:
        with self._lock:
            payload = self._load()
            for entry in payload["repos"]:
                if str(entry.get("id")) == str(repo_id):
                    return self._public_repo(entry, payload)
        raise GitError("Dépôt introuvable")

    def save_repo(self, data: dict[str, Any]) -> dict[str, Any]:
        raw_url = str(data.get("url") or "").strip()
        provider = str(data.get("provider") or "").strip().lower()
        host = str(data.get("host") or "").strip()
        if raw_url:
            parsed = parse_repo_url(raw_url, provider=provider, host=host)
        else:
            path = str(data.get("path") or "").strip().strip("/")
            if not path or len([part for part in path.split("/") if part]) < 2:
                raise GitError("Adresse du dépôt attendue")
            parsed = parse_repo_url(
                f"{host or PROVIDERS.get(provider, {}).get('host', 'github.com')}/{path}",
                provider=provider,
                host=host,
            )
        with self._lock:
            payload = self._load()
            existing_id = str(data.get("id") or "")
            repo_id = existing_id
            existing = next((entry for entry in payload["repos"] if str(entry.get("id")) == existing_id), None)
            if existing is None:
                repo_id = existing_id or f"r{time.time_ns()}"
                existing = {}
            category = str(data.get("category") if "category" in data else existing.get("category") or "")
            if category:
                known = {str(entry.get("id")) for entry in payload["categories"]}
                if category not in known:
                    category = ""
            name = str(data.get("name") if "name" in data else existing.get("name") or "").strip()
            if not name:
                name = parsed["path"].split("/")[-1]
            cleaned = self._clean_repo(
                {
                    **existing,
                    "id": repo_id,
                    "name": name,
                    "provider": parsed["provider"],
                    "host": parsed["host"],
                    "path": parsed["path"],
                    "url": parsed["url"],
                    "description": str(
                        data.get("description") if "description" in data else existing.get("description") or ""
                    ).strip(),
                    "icon": str(data.get("icon") or existing.get("icon") or DEFAULT_ICON).strip()[:8] or DEFAULT_ICON,
                    "color": _clean_color(data.get("color") if "color" in data else existing.get("color")),
                    "category": category,
                    "pinned": bool(data.get("pinned") if "pinned" in data else existing.get("pinned")),
                }
            )
            same_url = next(
                (
                    entry
                    for entry in payload["repos"]
                    if str(entry.get("id")) != existing_id
                    and str(entry.get("provider")) == cleaned["provider"]
                    and _host_only(entry.get("host") or "") == cleaned["host"]
                    and str(entry.get("path") or "").lower() == cleaned["path"].lower()
                ),
                None,
            )
            if same_url is not None:
                raise GitError("Ce dépôt est déjà dans la liste")
            unchanged_source = (
                existing
                and str(existing.get("provider")) == cleaned["provider"]
                and _host_only(existing.get("host") or "") == cleaned["host"]
                and str(existing.get("path") or "") == cleaned["path"]
            )
            if existing and not unchanged_source:
                # Nouvelle adresse : l'ancien cache de releases ne vaut plus.
                cleaned["releases"] = []
                cleaned["latest_tag"] = ""
                cleaned["latest_name"] = ""
                cleaned["latest_published"] = ""
                cleaned["release_count"] = 0
                cleaned["fetched_at"] = 0
                cleaned["fetch_error"] = ""
            if existing:
                payload["repos"] = [
                    cleaned if str(entry.get("id")) == repo_id else entry for entry in payload["repos"]
                ]
            else:
                payload["repos"].append(cleaned)
            self._write(payload)
            result = self._public_repo(cleaned, payload)
        self._say()
        return result

    def duplicate_repo(self, repo_id: str) -> dict[str, Any]:
        original = self.repo(repo_id)
        copy = dict(original)
        for key in (
            "has_token",
            "releases",
            "avatar",
            "stars",
            "language",
            "latest_tag",
            "latest_name",
            "latest_published",
            "release_count",
            "fetched_at",
            "fetch_error",
            "url",
            "clone_url",
            "ssh_url",
            "path",
            "host",
            "provider",
        ):
            copy.pop(key, None)
        copy.update(
            {
                "id": "",
                "name": f"{original['name']} (copie)",
                "url": original["url"],
                "provider": original["provider"],
                "host": original["host"],
            }
        )
        # Même adresse : autorisé pour une copie (nom différent).
        with self._lock:
            payload = self._load()
            repo_id_new = f"r{time.time_ns()}"
            cleaned = self._clean_repo(
                {
                    "id": repo_id_new,
                    "name": copy.get("name") or original["name"],
                    "provider": original["provider"],
                    "host": original["host"],
                    "path": original["path"],
                    "url": original["url"],
                    "description": original.get("description") or "",
                    "icon": original.get("icon") or DEFAULT_ICON,
                    "color": original.get("color") or "",
                    "category": original.get("category") or "",
                    "pinned": False,
                }
            )
            payload["repos"].append(cleaned)
            self._write(payload)
            result = self._public_repo(cleaned, payload)
        self._say()
        return result

    def delete_repo(self, repo_id: str) -> bool:
        with self._lock:
            payload = self._load()
            remaining = [entry for entry in payload["repos"] if str(entry.get("id")) != str(repo_id)]
            if len(remaining) == len(payload["repos"]):
                return False
            payload["repos"] = remaining
            self._write(payload)
        self._say()
        return True

    def move_repo(self, repo_id: str, category_id: str) -> dict[str, Any]:
        with self._lock:
            payload = self._load()
            target = str(category_id or "")
            if target and target not in {str(entry.get("id")) for entry in payload["categories"]}:
                raise GitError("Catégorie introuvable")
            found = False
            updated: list[dict[str, Any]] = []
            for entry in payload["repos"]:
                if str(entry.get("id")) == str(repo_id):
                    entry = {**entry, "category": target}
                    found = True
                updated.append(entry)
            if not found:
                raise GitError("Dépôt introuvable")
            payload["repos"] = updated
            self._write(payload)
            result = next(self._public_repo(entry, payload) for entry in updated if str(entry.get("id")) == str(repo_id))
        self._say()
        return result

    def set_pinned(self, repo_id: str, pinned: bool) -> dict[str, Any]:
        with self._lock:
            payload = self._load()
            updated: list[dict[str, Any]] = []
            found = False
            for entry in payload["repos"]:
                if str(entry.get("id")) == str(repo_id):
                    entry = {**entry, "pinned": bool(pinned)}
                    found = True
                updated.append(entry)
            if not found:
                raise GitError("Dépôt introuvable")
            payload["repos"] = updated
            self._write(payload)
            result = next(self._public_repo(entry, payload) for entry in updated if str(entry.get("id")) == str(repo_id))
        self._say()
        return result

    def clear_cache(self, repo_id: str | None = None) -> int:
        with self._lock:
            payload = self._load()
            count = 0
            updated: list[dict[str, Any]] = []
            for entry in payload["repos"]:
                if repo_id and str(entry.get("id")) != str(repo_id):
                    updated.append(entry)
                    continue
                updated.append(
                    {
                        **entry,
                        "releases": [],
                        "latest_tag": "",
                        "latest_name": "",
                        "latest_published": "",
                        "release_count": 0,
                        "fetched_at": 0,
                        "fetch_error": "",
                    }
                )
                count += 1
            payload["repos"] = updated
            self._write(payload)
        self._say()
        return count

    # -------------------------------------------------------------- catégories
    def _categories_clean(self, payload: dict[str, Any], mask: bool = True) -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        for repo in payload.get("repos", []):
            key = str(repo.get("category") or "")
            counts[key] = counts.get(key, 0) + 1
        result: list[dict[str, Any]] = []
        for entry in payload.get("categories", []):
            item = {
                "id": str(entry.get("id") or ""),
                "name": str(entry.get("name") or ""),
                "icon": str(entry.get("icon") or DEFAULT_CATEGORY_ICON),
                "color": _clean_color(entry.get("color")),
                "parent": str(entry.get("parent") or ""),
                "count": counts.get(str(entry.get("id") or ""), 0),
            }
            result.append(item)
        return result

    def categories(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._categories_clean(self._load())

    @staticmethod
    def _descendants(categories: list[dict[str, Any]], category_id: str) -> set[str]:
        result = {category_id}
        changed = True
        while changed:
            changed = False
            for entry in categories:
                if str(entry.get("parent") or "") in result and str(entry.get("id")) not in result:
                    result.add(str(entry.get("id")))
                    changed = True
        return result

    def save_category(self, data: dict[str, Any]) -> dict[str, Any]:
        name = str(data.get("name") or "").strip()
        if not name:
            raise GitError("Nom de catégorie attendu")
        if len(name) > 60:
            raise GitError("Nom de catégorie trop long (60 caractères maximum)")
        with self._lock:
            payload = self._load()
            categories = payload["categories"]
            existing_id = str(data.get("id") or "")
            category_id = existing_id
            existing = next((entry for entry in categories if str(entry.get("id")) == existing_id), None)
            parent = str(data.get("parent") if "parent" in data else (existing or {}).get("parent") or "")
            known = {str(entry.get("id")) for entry in categories}
            if parent:
                if parent not in known:
                    raise GitError("Catégorie parente introuvable")
                if existing is not None and parent in self._descendants(self._categories_clean(payload), category_id):
                    raise GitError("Une catégorie ne peut pas être rangée dans sa propre sous-catégorie")
            if existing is None:
                category_id = existing_id or f"c{time.time_ns()}"
                existing = {}
                if any(str(entry.get("name") or "").lower() == name.lower() and str(entry.get("parent") or "") == parent for entry in categories):
                    raise GitError("Une catégorie porte déjà ce nom à cet endroit")
            elif any(
                str(entry.get("id")) != category_id
                and str(entry.get("name") or "").lower() == name.lower()
                and str(entry.get("parent") or "") == parent
                for entry in categories
            ):
                raise GitError("Une catégorie porte déjà ce nom à cet endroit")
            cleaned = {
                "id": category_id,
                "name": name,
                "icon": str(data.get("icon") or existing.get("icon") or DEFAULT_CATEGORY_ICON).strip()[:8] or DEFAULT_CATEGORY_ICON,
                "color": _clean_color(data.get("color") if "color" in data else existing.get("color")),
                "parent": parent,
            }
            updated = [cleaned if str(entry.get("id")) == category_id else entry for entry in categories]
            if not any(str(entry.get("id")) == category_id for entry in categories):
                updated.append(cleaned)
            payload["categories"] = updated
            self._write(payload)
            result = next(
                item for item in self._categories_clean(payload) if item["id"] == category_id
            )
        self._say()
        return result

    def delete_category(self, category_id: str) -> bool:
        """Supprime une catégorie : dépôts et sous-catégories remontent au parent."""
        with self._lock:
            payload = self._load()
            target = next((entry for entry in payload["categories"] if str(entry.get("id")) == str(category_id)), None)
            if target is None:
                return False
            parent = str(target.get("parent") or "")
            payload["categories"] = [
                {**entry, "parent": parent} if str(entry.get("parent") or "") == str(category_id) else entry
                for entry in payload["categories"]
                if str(entry.get("id")) != str(category_id)
            ]
            payload["repos"] = [
                {**entry, "category": parent} if str(entry.get("category") or "") == str(category_id) else entry
                for entry in payload["repos"]
            ]
            self._write(payload)
        self._say()
        return True

    # ------------------------------------------------------------------ réseau
    @staticmethod
    def _auth_headers(provider: str, token: str) -> dict[str, str]:
        if not token:
            return {}
        if provider == "github":
            return {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        if provider == "gitlab":
            return {"PRIVATE-TOKEN": token}
        return {"Authorization": f"token {token}"}

    def _auth_for(self, repo: dict[str, Any], token: str | None = None) -> dict[str, str]:
        value = token if token is not None else self._token_for(repo["provider"], repo["host"])
        return self._auth_headers(repo["provider"], value)

    def _fetch_github(self, base: str, path: str, headers: dict[str, str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        quoted = "/".join(urllib.parse.quote(part, safe="") for part in path.split("/"))
        meta = _get_json(f"{base}/repos/{quoted}", headers, timeout=self.timeout)
        raw_releases = _get_json(f"{base}/repos/{quoted}/releases?per_page={MAX_RELEASES}", headers, timeout=self.timeout)
        owner = meta.get("owner") if isinstance(meta, dict) else {}
        result_meta = {
            "description": str(meta.get("description") or "") if isinstance(meta, dict) else "",
            "avatar": str((owner or {}).get("avatar_url") or "") if isinstance(owner, dict) else "",
            "stars": int(meta.get("stargazers_count") or 0) if isinstance(meta, dict) else 0,
            "language": str(meta.get("language") or "") if isinstance(meta, dict) else "",
            "url": str(meta.get("html_url") or "") if isinstance(meta, dict) else "",
        }
        releases: list[dict[str, Any]] = []
        for item in raw_releases if isinstance(raw_releases, list) else []:
            if not isinstance(item, dict) or item.get("draft"):
                continue
            assets: list[dict[str, Any]] = []
            for asset in item.get("assets") or []:
                if not isinstance(asset, dict):
                    continue
                assets.append(
                    _asset(
                        asset.get("name", ""),
                        asset.get("browser_download_url") or asset.get("url") or "",
                        asset.get("size"),
                        asset.get("download_count"),
                        asset.get("content_type", ""),
                    )
                )
            releases.append(
                {
                    "tag": str(item.get("tag_name") or ""),
                    "name": str(item.get("name") or item.get("tag_name") or ""),
                    "body": _short(item.get("body"), MAX_BODY),
                    "published": str(item.get("published_at") or item.get("created_at") or ""),
                    "html_url": str(item.get("html_url") or ""),
                    "prerelease": bool(item.get("prerelease")),
                    "assets": _sort_assets(assets),
                }
            )
        return result_meta, releases[:MAX_RELEASES]

    def _fetch_gitlab(self, base: str, path: str, headers: dict[str, str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        encoded = urllib.parse.quote(path, safe="")
        meta = _get_json(f"{base}/projects/{encoded}", headers, timeout=self.timeout)
        raw_releases = _get_json(
            f"{base}/projects/{encoded}/releases?per_page={MAX_RELEASES}", headers, timeout=self.timeout
        )
        project_name = path.split("/")[-1] if isinstance(meta, dict) else path.split("/")[-1]
        result_meta = {
            "description": str(meta.get("description") or "") if isinstance(meta, dict) else "",
            "avatar": str(meta.get("avatar_url") or "") if isinstance(meta, dict) else "",
            "stars": int(meta.get("star_count") or 0) if isinstance(meta, dict) else 0,
            "language": "",
            "url": str(meta.get("web_url") or "") if isinstance(meta, dict) else "",
        }
        releases: list[dict[str, Any]] = []
        for item in raw_releases if isinstance(raw_releases, list) else []:
            if not isinstance(item, dict):
                continue
            tag = str(item.get("tag_name") or "")
            assets: list[dict[str, Any]] = []
            asset_block = item.get("assets") if isinstance(item.get("assets"), dict) else {}
            for link in asset_block.get("links") or []:
                if not isinstance(link, dict):
                    continue
                url = str(link.get("direct_asset_url") or link.get("url") or "")
                name = str(link.get("name") or "").strip()
                if not name and url:
                    name = urllib.parse.unquote(url.rstrip("/").split("/")[-1])
                assets.append(_asset(name or "lien", url))
            for source in asset_block.get("sources") or []:
                if not isinstance(source, dict):
                    continue
                url = str(source.get("url") or "")
                fmt = str(source.get("format") or "").strip()
                if not url:
                    continue
                base_name = urllib.parse.unquote(url.rstrip("/").split("/")[-1]) or f"{project_name}-{tag}"
                if fmt and not base_name.endswith("." + fmt):
                    base_name = f"{base_name}.{fmt}"
                assets.append(_asset(base_name, url))
            links = item.get("_links") if isinstance(item.get("_links"), dict) else {}
            releases.append(
                {
                    "tag": tag,
                    "name": str(item.get("name") or tag),
                    "body": _short(item.get("description"), MAX_BODY),
                    "published": str(item.get("released_at") or item.get("created_at") or ""),
                    "html_url": str(links.get("self") or ""),
                    "prerelease": False,
                    "assets": _sort_assets(assets),
                }
            )
        return result_meta, releases[:MAX_RELEASES]

    def _fetch_gitea(self, base: str, path: str, headers: dict[str, str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        quoted = "/".join(urllib.parse.quote(part, safe="") for part in path.split("/"))
        meta = _get_json(f"{base}/repos/{quoted}", headers, timeout=self.timeout)
        raw_releases = _get_json(
            f"{base}/repos/{quoted}/releases?limit={MAX_RELEASES}&page=1", headers, timeout=self.timeout
        )
        owner = meta.get("owner") if isinstance(meta, dict) else {}
        repo_name = path.split("/")[-1]
        result_meta = {
            "description": str(meta.get("description") or "") if isinstance(meta, dict) else "",
            "avatar": str((owner or {}).get("avatar_url") or "") if isinstance(owner, dict) else "",
            "stars": int(meta.get("stars_count") or 0) if isinstance(meta, dict) else 0,
            "language": str(meta.get("language") or "") if isinstance(meta, dict) else "",
            "url": str(meta.get("html_url") or "") if isinstance(meta, dict) else "",
        }
        releases: list[dict[str, Any]] = []
        for item in raw_releases if isinstance(raw_releases, list) else []:
            if not isinstance(item, dict) or item.get("draft"):
                continue
            tag = str(item.get("tag_name") or "")
            assets: list[dict[str, Any]] = []
            for asset in item.get("assets") or []:
                if not isinstance(asset, dict):
                    continue
                assets.append(
                    _asset(
                        asset.get("name", ""),
                        asset.get("browser_download_url") or "",
                        asset.get("size"),
                        asset.get("download_count"),
                        asset.get("type", ""),
                    )
                )
            for key, ext in (("zipball_url", "zip"), ("tarball_url", "tar.gz")):
                url = str(item.get(key) or "")
                if url:
                    assets.append(_asset(f"{repo_name}-{tag or 'source'}.{ext}", url))
            releases.append(
                {
                    "tag": tag,
                    "name": str(item.get("name") or tag),
                    "body": _short(item.get("body"), MAX_BODY),
                    "published": str(item.get("published_at") or item.get("created_at") or ""),
                    "html_url": str(item.get("html_url") or ""),
                    "prerelease": bool(item.get("prerelease")),
                    "assets": _sort_assets(assets),
                }
            )
        return result_meta, releases[:MAX_RELEASES]

    def _fetch(self, repo: dict[str, Any], token: str | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        provider = repo["provider"]
        base = api_base(provider, repo["host"])
        headers = self._auth_for(repo, token)
        if provider == "github":
            return self._fetch_github(base, repo["path"], headers)
        if provider == "gitlab":
            return self._fetch_gitlab(base, repo["path"], headers)
        return self._fetch_gitea(base, repo["path"], headers)

    def refresh_repo(self, repo_id: str) -> dict[str, Any]:
        """Recharge les informations et les releases d'un dépôt depuis le serveur."""
        repo = self.repo(repo_id)
        now = int(time.time())
        try:
            meta, releases = self._fetch(repo)
        except GitError as exc:
            with self._lock:
                payload = self._load()
                updated: list[dict[str, Any]] = []
                for entry in payload["repos"]:
                    if str(entry.get("id")) == str(repo_id):
                        entry = {**entry, "fetch_error": str(exc), "fetched_at": now}
                    updated.append(entry)
                payload["repos"] = updated
                self._write(payload)
            self._say()
            raise
        with self._lock:
            payload = self._load()
            updated = []
            result_entry: dict[str, Any] | None = None
            for entry in payload["repos"]:
                if str(entry.get("id")) == str(repo_id):
                    latest = releases[0] if releases else {}
                    entry = {
                        **entry,
                        "description": meta.get("description") or entry.get("description") or "",
                        "avatar": meta.get("avatar") or entry.get("avatar") or "",
                        "stars": meta.get("stars") or 0,
                        "language": meta.get("language") or "",
                        "url": meta.get("url") or entry.get("url") or "",
                        "releases": releases,
                        "latest_tag": str(latest.get("tag") or ""),
                        "latest_name": str(latest.get("name") or latest.get("tag") or ""),
                        "latest_published": str(latest.get("published") or ""),
                        "release_count": len(releases),
                        "fetched_at": now,
                        "fetch_error": "",
                    }
                    result_entry = entry
                updated.append(entry)
            payload["repos"] = updated
            self._write(payload)
            result = self._public_repo(result_entry, payload) if result_entry is not None else repo
        self._say()
        return result

    def refresh_all(self) -> dict[str, Any]:
        """Recharge tous les dépôts ; renvoie le bilan (ok, échecs)."""
        ok = 0
        errors: list[dict[str, str]] = []
        for repo in self.repos():
            try:
                self.refresh_repo(repo["id"])
                ok += 1
            except GitError as exc:
                errors.append({"id": repo["id"], "name": repo["name"], "error": str(exc)})
        return {"ok": ok, "errors": errors}

    # ---------------------------------------------------------------- assets
    def asset_spec(self, repo_id: str, tag: str, asset_name: str) -> dict[str, Any]:
        """Adresse (et en-têtes d'authentification) pour télécharger un asset."""
        repo = self.repo(repo_id)
        tag = str(tag or "")
        asset_name = str(asset_name or "")
        release = next((entry for entry in repo["releases"] if str(entry.get("tag")) == tag), None)
        asset = next(
            (item for item in (release or {}).get("assets", []) if str(item.get("name")) == asset_name),
            None,
        )
        if asset is None:
            # Cache incomplet ou ancien : on recharge une fois.
            refreshed = self.refresh_repo(repo_id)
            release = next((entry for entry in refreshed["releases"] if str(entry.get("tag")) == tag), None)
            asset = next(
                (item for item in (release or {}).get("assets", []) if str(item.get("name")) == asset_name),
                None,
            )
        if asset is None or not asset.get("url"):
            raise GitError("Asset introuvable dans cette release")
        headers = self._auth_headers(repo["provider"], self._token_for(repo["provider"], repo["host"]))
        return {
            "url": str(asset["url"]),
            "name": str(asset["name"]),
            "headers": headers,
        }

    # ---------------------------------------------------------------- readme
    def readme(self, repo_id: str) -> dict[str, Any]:
        """Lit le README du dépôt depuis le serveur (sans navigateur)."""
        repo = self.repo(repo_id)
        provider = repo["provider"]
        base = api_base(provider, repo["host"])
        headers = self._auth_for(repo)
        path = repo["path"]
        quoted = "/".join(urllib.parse.quote(part, safe="") for part in path.split("/"))
        candidates: list[tuple[str, dict[str, str]]] = []
        if provider == "github":
            candidates.append(
                (
                    f"{base}/repos/{quoted}/readme",
                    {**headers, "Accept": "application/vnd.github.raw+json"},
                )
            )
        elif provider == "gitlab":
            encoded = urllib.parse.quote(path, safe="")
            for ref in ("main", "master", "HEAD"):
                candidates.append(
                    (
                        f"{base}/projects/{encoded}/repository/files/README.md/raw?ref={ref}",
                        headers,
                    )
                )
        else:
            for ref in ("main", "master", "HEAD"):
                candidates.append((f"{base}/repos/{quoted}/raw/README.md?ref={ref}", headers))
        last_error = "README introuvable"
        for url, request_headers in candidates:
            try:
                text = _get_text(url, request_headers, self.timeout)
            except GitError as exc:
                last_error = str(exc)
                continue
            if text.strip():
                page_url = str(repo.get("url") or "")
                raw_base, web_base = _readme_bases(provider, repo.get("host", ""), path, page_url)
                return {
                    "name": "README.md",
                    "text": text[:180_000],
                    "url": page_url,
                    "raw_base": raw_base,
                    "web_base": web_base,
                }
        raise GitError(last_error)

    def summary(self) -> dict[str, Any]:
        with self._lock:
            payload = self._load()
            repos = payload["repos"]
            counts: dict[str, int] = {}
            for entry in repos:
                provider = str(entry.get("provider") or "github")
                counts[provider] = counts.get(provider, 0) + 1
            return {
                "repos": len(repos),
                "categories": len(payload["categories"]),
                "tokens": len(payload["tokens"]),
                "providers": counts,
            }
