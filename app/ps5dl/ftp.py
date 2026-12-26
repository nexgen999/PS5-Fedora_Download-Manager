"""Gestionnaire de sites FTP et opérations distantes (bibliothèque standard).

Les sites sont enregistrés dans ``<état>/ftp_sites.json`` (permissions 600).
Chaque opération ouvre sa propre connexion : utilisable depuis la fenêtre, la
page web et le gestionnaire de téléchargements sans état partagé.
"""

from __future__ import annotations

import ftplib
import json
import os
import posixpath
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable

from . import paths

ChangeCallback = Callable[[], None]


class FtpError(RuntimeError):
    """Erreur FTP, message lisible par l'utilisateur."""


def _entry(name: str, full: str, size: int = 0, mtime: int = 0, is_dir: bool = False) -> dict[str, Any]:
    return {
        "name": name,
        "path": full,
        "size": int(size or 0),
        "mtime": int(mtime or 0),
        "is_dir": bool(is_dir),
    }


class FtpManager:
    def __init__(
        self,
        directory: Path,
        sites_file: Path | None = None,
        on_change: ChangeCallback | None = None,
        passive: bool = True,
        timeout: int = 30,
    ) -> None:
        self.directory = Path(directory)
        self.sites_file = Path(sites_file) if sites_file else paths.STATE_HOME / "ftp_sites.json"
        self.on_change = on_change
        self.passive = bool(passive)
        self.timeout = max(5, int(timeout))
        self._lock = threading.RLock()
        self._local_path = str(self.directory)

    def configure(self, directory: Path | str | None = None, passive: bool | None = None, timeout: int | None = None) -> None:
        """Applique les réglages FTP (dossier local par défaut, mode passif, délai)."""
        if directory is not None:
            folder = Path(directory).expanduser()
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
            if str(folder) != str(self.directory):
                self.directory = folder
                self._local_path = str(folder)
        if passive is not None:
            self.passive = bool(passive)
        if timeout is not None:
            self.timeout = max(5, int(timeout))
        self._say()

    # ------------------------------------------------------------- persistance
    def _say(self) -> None:
        if self.on_change is not None:
            try:
                self.on_change()
            except Exception:  # noqa: BLE001
                pass

    def _load(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.sites_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        return [entry for entry in data if isinstance(entry, dict) and entry.get("id")]

    def _write(self, sites: list[dict[str, Any]]) -> None:
        try:
            self.sites_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.sites_file.with_name(self.sites_file.name + ".tmp")
            temporary.write_text(json.dumps(sites, ensure_ascii=False, indent=2), encoding="utf-8")
            try:
                os.chmod(temporary, 0o600)
            except OSError:
                pass
            temporary.replace(self.sites_file)
        except OSError as exc:
            raise FtpError(f"Enregistrement des sites impossible : {exc}") from exc

    @staticmethod
    def _clean_site(entry: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": str(entry.get("id") or ""),
            "name": str(entry.get("name") or ""),
            "host": str(entry.get("host") or ""),
            "port": int(entry.get("port") or 21),
            "user": str(entry.get("user") or ""),
            "password": str(entry.get("password") or ""),
            "tls": bool(entry.get("tls")),
            "passive": bool(entry.get("passive", True)),
            "remote_dir": str(entry.get("remote_dir") or "/"),
            "local_dir": str(entry.get("local_dir") or ""),
        }

    def sites(self, mask: bool = True) -> list[dict[str, Any]]:
        with self._lock:
            entries = [self._clean_site(entry) for entry in self._load()]
        if mask:
            for entry in entries:
                entry["password"] = ""
                entry["has_password"] = bool(entry["id"])
        return entries

    def site(self, site_id: str | None) -> dict[str, Any]:
        with self._lock:
            for entry in self._load():
                if str(entry.get("id")) == str(site_id):
                    return self._clean_site(entry)
        raise FtpError("Site FTP introuvable")

    def save_site(self, data: dict[str, Any]) -> dict[str, Any]:
        name = str(data.get("name") or "").strip()
        host = str(data.get("host") or "").strip()
        if host.startswith("ftp://"):
            host = host[6:]
        host = host.strip("/")
        if not host:
            raise FtpError("Adresse du serveur FTP attendue")
        try:
            port = int(data.get("port") or 21)
        except (TypeError, ValueError):
            port = 21
        if port < 1 or port > 65535:
            raise FtpError("Port FTP invalide (1 à 65535)")
        if not name:
            name = host
        with self._lock:
            sites = self._load()
            site_id = str(data.get("id") or "")
            existing = next((entry for entry in sites if str(entry.get("id")) == site_id), None)
            password = str(data.get("password") or "")
            if existing is not None and not password:
                password = str(existing.get("password") or "")
            if existing is None:
                site_id = site_id or f"s{int(time.time() * 1000)}"
                existing = {}
            cleaned = self._clean_site(
                {
                    "id": site_id,
                    "name": name,
                    "host": host,
                    "port": port,
                    "user": str(data.get("user") or "").strip(),
                    "password": password,
                    "tls": bool(data.get("tls")),
                    "passive": bool(data.get("passive", True)),
                    "remote_dir": str(data.get("remote_dir") or existing.get("remote_dir") or "/"),
                    "local_dir": str(data.get("local_dir") or existing.get("local_dir") or ""),
                }
            )
            if existing:
                sites = [cleaned if str(entry.get("id")) == site_id else entry for entry in sites]
            else:
                sites.append(cleaned)
            self._write(sites)
        self._say()
        return self._clean_site(cleaned)

    def delete_site(self, site_id: str) -> bool:
        with self._lock:
            sites = self._load()
            remaining = [entry for entry in sites if str(entry.get("id")) != str(site_id)]
            if len(remaining) == len(sites):
                return False
            self._write(remaining)
        self._say()
        return True

    # -------------------------------------------------------------- connexion
    def _connect(self, site_id: str) -> ftplib.FTP:
        site = self.site(site_id)
        user = site["user"] or "anonymous"
        password = site["password"] or "anonymous@"
        timeout = self.timeout
        try:
            if site["tls"]:
                client: ftplib.FTP = ftplib.FTP_TLS(timeout=timeout)
            else:
                client = ftplib.FTP(timeout=timeout)
            client.connect(site["host"], site["port"])
            client.login(user, password)
            if isinstance(client, ftplib.FTP_TLS):
                client.prot_p()  # type: ignore[attr-defined]
            client.set_pasv(bool(site.get("passive", self.passive)))
            try:
                client.encoding = "utf-8"
            except Exception:  # noqa: BLE001
                pass
            return client
        except (ftplib.all_errors, OSError) as exc:
            raise FtpError(f"Connexion FTP impossible : {exc}") from exc

    @staticmethod
    def _close(client: ftplib.FTP | None) -> None:
        if client is None:
            return
        try:
            client.quit()
        except Exception:  # noqa: BLE001
            try:
                client.close()
            except Exception:  # noqa: BLE001
                pass

    def _with_client(self, site_id: str, action: Callable[[ftplib.FTP], Any]) -> Any:
        client = self._connect(site_id)
        try:
            return action(client)
        except FtpError:
            raise
        except (ftplib.all_errors, OSError) as exc:
            raise FtpError(str(exc)) from exc
        finally:
            self._close(client)

    # ----------------------------------------------------------- liste locale
    def local_dir(self) -> str:
        return self._local_path

    def list_local(self, path: str | None = None) -> dict[str, Any]:
        target = Path(path).expanduser() if path else Path(self._local_path)
        try:
            target = target.resolve()
        except OSError:
            pass
        if not target.is_dir():
            raise FtpError(f"Dossier local introuvable : {target}")
        self._local_path = str(target)
        entries: list[dict[str, Any]] = []
        try:
            for child in target.iterdir():
                try:
                    stat = child.stat()
                except OSError:
                    continue
                entries.append(
                    _entry(
                        child.name,
                        str(child),
                        stat.st_size if child.is_file() else 0,
                        int(stat.st_mtime),
                        child.is_dir(),
                    )
                )
        except OSError as exc:
            raise FtpError(str(exc)) from exc
        entries.sort(key=lambda item: (not item["is_dir"], item["name"].lower()))
        parent = str(target.parent) if target.parent != target else ""
        return {"path": str(target), "parent": parent, "entries": entries}

    # ---------------------------------------------------------- liste distante
    @staticmethod
    def _normalize_remote(path: str) -> str:
        raw = str(path or "/").replace("\\", "/")
        if not raw.startswith("/"):
            raw = "/" + raw
        normalized = posixpath.normpath(raw)
        if not normalized.startswith("/"):
            normalized = "/" + normalized
        return normalized

    def list_remote(self, site_id: str, path: str | None = None) -> dict[str, Any]:
        remote = self._normalize_remote(path if path is not None else self.site(site_id)["remote_dir"])

        def action(client: ftplib.FTP) -> dict[str, Any]:
            entries: list[dict[str, Any]] = []
            try:
                listing = list(client.mlsd(remote))
                for name, facts in listing:
                    if name in (".", ".."):
                        continue
                    kind = str(facts.get("type") or "")
                    is_dir = kind in ("dir", "cdir", "pdir")
                    modified = str(facts.get("modify") or "")
                    mtime = 0
                    if modified:
                        try:
                            mtime = int(time.mktime(time.strptime(modified[:14], "%Y%m%d%H%M%S")))
                        except ValueError:
                            mtime = 0
                    try:
                        size = int(facts.get("size") or 0)
                    except ValueError:
                        size = 0
                    entries.append(_entry(name, posixpath.join(remote, name), size, mtime, is_dir))
            except ftplib.error_perm:
                client.cwd(remote)
                names = client.nlst()
                for full in names:
                    name = posixpath.basename(full.rstrip("/"))
                    if name in ("", ".", ".."):
                        continue
                    child = posixpath.join(remote, name)
                    is_dir = False
                    try:
                        client.cwd(child)
                        is_dir = True
                        client.cwd(remote)
                    except ftplib.error_perm:
                        is_dir = False
                    entries.append(_entry(name, child, 0, 0, is_dir))
            entries.sort(key=lambda item: (not item["is_dir"], item["name"].lower()))
            parent = posixpath.dirname(remote.rstrip("/")) or "/"
            return {"path": remote, "parent": parent, "entries": entries}

        return self._with_client(site_id, action)

    def mkdir_remote(self, site_id: str, path: str) -> str:
        remote = self._normalize_remote(path)
        self._with_client(site_id, lambda client: client.mkd(remote))
        return remote

    def delete_remote(self, site_id: str, path: str, is_dir: bool = False) -> bool:
        remote = self._normalize_remote(path)
        if remote == "/":
            raise FtpError("Impossible de supprimer la racine du serveur")

        def action(client: ftplib.FTP) -> bool:
            if is_dir:
                client.rmd(remote)
            else:
                client.delete(remote)
            return True

        return bool(self._with_client(site_id, action))

    def rename_remote(self, site_id: str, old: str, new: str) -> str:
        source = self._normalize_remote(old)
        destination = self._normalize_remote(new)
        self._with_client(site_id, lambda client: client.rename(source, destination))
        return destination

    def test_site(self, site_id: str) -> str:
        return str(self._with_client(site_id, lambda client: client.pwd()))

    # ---------------------------------------------------------------- transfert
    def download_spec(self, site_id: str, remote_path: str) -> dict[str, str]:
        """Adresse FTP (avec identifiants) à confier au gestionnaire de téléchargements."""
        site = self.site(site_id)
        remote = self._normalize_remote(remote_path)
        user = urllib.parse.quote(site["user"] or "anonymous", safe="")
        password = urllib.parse.quote(site["password"] or "anonymous@", safe="")
        host = site["host"]
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        path = urllib.parse.quote(remote, safe="/")
        url = f"ftp://{user}:{password}@{host}:{int(site['port'])}{path}"
        return {"url": url, "name": posixpath.basename(remote.rstrip("/")) or "fichier", "site": site["name"]}

    def upload(
        self,
        site_id: str,
        local_path: str,
        remote_dir: str = "/",
        progress: Callable[[int, int | None], None] | None = None,
    ) -> str:
        source = Path(local_path).expanduser()
        if not source.is_file():
            raise FtpError(f"Fichier local introuvable : {source}")
        remote = self._normalize_remote(remote_dir)
        if remote == "/":
            target = "/" + source.name
        else:
            target = remote.rstrip("/") + "/" + source.name
        size = source.stat().st_size

        def action(client: ftplib.FTP) -> str:
            try:
                client.cwd(remote)
            except ftplib.error_perm:
                client.mkd(remote)
                client.cwd(remote)
            with source.open("rb") as handle:
                if progress is not None:
                    progress(0, size)
                client.storbinary(f"STOR {source.name}", handle, callback=lambda n: progress(n, size) if progress else None)
            return target

        return str(self._with_client(site_id, action))
