"""Gestion des torrents (magnet et fichiers .torrent) avec libtorrent.

libtorrent (paquet Fedora ``rb_libtorrent-python3``) est facultatif : sans lui,
l'onglet Torrents explique comment l'installer. Les torrents ajoutés sont
mémorisés et remis en route au lancement suivant (``on_change`` prévient
l'interface à chaque changement d'état).
"""

from __future__ import annotations

import base64
import json
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import paths

ChangeCallback = Callable[[], None]
LogCallback = Callable[..., None]


class TorrentError(RuntimeError):
    """Erreur torrent, message lisible par l'utilisateur."""


_import_error = ""


def _libtorrent():
    global _import_error
    try:
        import libtorrent as lt  # type: ignore

        _import_error = ""
        return lt
    except Exception as exc:  # noqa: BLE001
        _import_error = str(exc)
        return None


def available() -> bool:
    return _libtorrent() is not None


def import_error() -> str:
    """Erreur du dernier essai d'import de libtorrent (vide si le module charge)."""
    return _import_error


def install_hint() -> str:
    return "Installe libtorrent pour les torrents : sudo dnf install rb_libtorrent-python3"


STATUS_KEYS = {
    "queued": "torrents.status.queued",
    "downloading": "torrents.status.downloading",
    "seeding": "torrents.status.seeding",
    "paused": "torrents.status.paused",
    "checking": "torrents.status.checking",
    "error": "torrents.status.error",
}


def _error_text(value: Any) -> str:
    """Texte d'erreur libtorrent, vide si tout va bien."""
    try:
        text = str(value).strip()
    except Exception:  # noqa: BLE001
        return ""
    if text.lower() in ("", "success", "no error", "ok", "none"):
        return ""
    return text


class TorrentManager:
    def __init__(
        self,
        directory: Path,
        state_file: Path | None = None,
        on_change: ChangeCallback | None = None,
        on_log: LogCallback | None = None,
        seed: bool = False,
        port: int = 6881,
        max_peers: int = 100,
        restore: bool = True,
    ) -> None:
        self.directory = Path(directory)
        self.state_file = Path(state_file) if state_file else paths.STATE_HOME / "torrents.json"
        self.torrents_dir = self.state_file.parent / "torrents"
        self.on_change = on_change
        self.on_log = on_log
        self.seed = bool(seed)
        self.port = int(port)
        self.max_peers = max(10, int(max_peers))
        self._lock = threading.RLock()
        self._lt = _libtorrent()
        self._restore_on_start = bool(restore)
        self._restored = False
        self._session = None
        self._handles: dict[str, Any] = {}
        self._handles_lock = threading.RLock()
        self._added: dict[str, float] = {}
        self._last_emit = 0.0
        self._wake = threading.Event()
        self._stop = False
        self._thread: threading.Thread | None = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        if self._lt is not None:
            self._start_session()
            if restore:
                self._restore()
                self._restored = True
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        self._changed()

    # ------------------------------------------------------------------ outils
    def _say(self, line: str, tag: str = "info") -> None:
        if self.on_log is not None:
            try:
                self.on_log(line, tag)
            except TypeError:
                self.on_log(line)

    def _changed(self) -> None:
        if self.on_change is not None:
            try:
                self.on_change()
            except Exception:  # noqa: BLE001
                pass

    def _start_session(self) -> None:
        lt = self._lt
        settings = {
            "listen_interfaces": f"0.0.0.0:{self.port}",
            "alert_mask": lt.alert.category_t.error_notification
            | lt.alert.category_t.status_notification,
            "stop_tracker_timeout": 5,
            "enable_dht": True,
        }
        try:
            self._session = lt.session(settings)
        except Exception:  # noqa: BLE001
            try:
                self._session = lt.session()
                self._session.listen_on(self.port, self.port + 10)
            except Exception as exc:  # noqa: BLE001
                self._session = None
                self._say(f"libtorrent indisponible : {exc}", "err")

    def reload_engine(self) -> bool:
        """Charge libtorrent s'il vient d'être installé, puis démarre le moteur.

        Sans effet si le moteur tourne déjà. Renvoie True si le moteur est prêt.
        """
        if self._lt is not None and self._session is not None:
            return True
        with self._lock:
            lt = _libtorrent()
            if lt is None:
                return False
            self._lt = lt
            self._start_session()
            if self._session is None:
                return False
            if self._restore_on_start and not self._restored:
                self._restore()
                self._restored = True
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, daemon=True)
                self._thread.start()
        self._changed()
        return True

    def configure(self, directory: Path | str | None = None, seed: bool | None = None, port: int | None = None, max_peers: int | None = None) -> None:
        if directory is not None:
            folder = Path(directory).expanduser()
            try:
                folder.mkdir(parents=True, exist_ok=True)
                self.directory = folder
            except OSError:
                pass
        if seed is not None:
            self.seed = bool(seed)
        if max_peers is not None:
            self.max_peers = max(10, int(max_peers))
        if port is not None and int(port) != self.port:
            self.port = int(port)
            if self._session is not None:
                try:
                    self._session.listen_on(self.port, self.port + 10)
                except Exception:  # noqa: BLE001
                    pass
        self._wake.set()
        self._changed()

    # ------------------------------------------------------------- persistance
    def _load_state(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [entry for entry in data if isinstance(entry, dict)] if isinstance(data, list) else []

    def _save_state(self, entries: list[dict[str, Any]]) -> None:
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.state_file.with_name(self.state_file.name + ".tmp")
            temporary.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
            temporary.replace(self.state_file)
        except OSError:
            pass

    def _remember(self, entry: dict[str, Any]) -> None:
        with self._lock:
            entries = [item for item in self._load_state() if item.get("hash") != entry.get("hash")]
            entries.append(entry)
            self._save_state(entries)

    def _forget(self, info_hash: str) -> None:
        with self._lock:
            entries = [item for item in self._load_state() if item.get("hash") != info_hash]
            self._save_state(entries)

    def _restore(self) -> None:
        for entry in self._load_state():
            try:
                source = entry.get("magnet") or ""
                torrent_path = entry.get("file") or ""
                added = float(entry.get("added") or 0.0) or None
                if torrent_path and Path(torrent_path).is_file():
                    self._add_file_locked(Path(torrent_path), paused=False, added=added)
                elif source:
                    self._add_magnet_locked(str(source), paused=False, added=added)
            except (TorrentError, OSError, TypeError, ValueError):
                continue

    # ------------------------------------------------------------------- ajout
    def _require(self) -> None:
        if self._lt is None or self._session is None:
            raise TorrentError(install_hint())

    def _add_magnet_locked(self, uri: str, paused: bool = False, added: float | None = None) -> str:
        lt = self._lt
        self._require()
        params = lt.parse_magnet_uri(uri)
        params.save_path = str(self.directory)
        handle = self._session.add_torrent(params)
        if paused:
            handle.pause()
        info_hash = str(handle.info_hash())
        with self._handles_lock:
            self._handles[info_hash] = handle
        stamp = float(added or time.time())
        self._added[info_hash] = stamp
        self._remember({"hash": info_hash, "magnet": uri, "added": stamp})
        return info_hash

    def _add_file_locked(self, path: Path, paused: bool = False, added: float | None = None) -> str:
        lt = self._lt
        self._require()
        params = lt.add_torrent_params()
        params.ti = lt.torrent_info(str(path))
        params.save_path = str(self.directory)
        handle = self._session.add_torrent(params)
        if paused:
            handle.pause()
        info_hash = str(handle.info_hash())
        with self._handles_lock:
            self._handles[info_hash] = handle
        saved = self.torrents_dir / f"{info_hash}.torrent"
        try:
            self.torrents_dir.mkdir(parents=True, exist_ok=True)
            saved.write_bytes(Path(path).read_bytes())
        except OSError:
            saved = path
        stamp = float(added or time.time())
        self._added[info_hash] = stamp
        self._remember({"hash": info_hash, "file": str(saved), "added": stamp})
        return info_hash

    def add_magnet(self, uri: str) -> str:
        uri = str(uri or "").strip()
        if not uri.lower().startswith("magnet:"):
            raise TorrentError("Lien magnet: attendu")
        self._require()
        with self._lock:
            return self._add_magnet_locked(uri)

    def add_file(self, path: str | Path) -> str:
        source = Path(path).expanduser()
        if not source.is_file():
            raise TorrentError(f"Fichier .torrent introuvable : {source}")
        if source.suffix.lower() != ".torrent":
            raise TorrentError("Fichier .torrent attendu")
        self._require()
        with self._lock:
            return self._add_file_locked(source)

    def add_bytes(self, data: bytes, _name: str = "fichier.torrent") -> str:
        self._require()
        self.torrents_dir.mkdir(parents=True, exist_ok=True)
        temporary = self.torrents_dir / f".upload-{int(time.time() * 1000)}.torrent"
        try:
            temporary.write_bytes(data)
            return self.add_file(temporary)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass

    # ----------------------------------------------------------------- actions
    def _get(self, info_hash: str):
        with self._handles_lock:
            handle = self._handles.get(str(info_hash))
        if handle is None:
            raise TorrentError("Torrent introuvable")
        return handle

    def pause(self, info_hash: str) -> bool:
        self._get(info_hash).pause()
        self._wake.set()
        return True

    def resume(self, info_hash: str) -> bool:
        self._get(info_hash).resume()
        self._wake.set()
        return True

    def pause_all(self) -> int:
        with self._handles_lock:
            handles = list(self._handles.values())
        count = 0
        for handle in handles:
            try:
                handle.pause()
                count += 1
            except Exception:  # noqa: BLE001
                continue
        self._wake.set()
        return count

    def resume_all(self) -> int:
        with self._handles_lock:
            handles = list(self._handles.values())
        count = 0
        for handle in handles:
            try:
                handle.resume()
                count += 1
            except Exception:  # noqa: BLE001
                continue
        self._wake.set()
        return count

    def remove(self, info_hash: str, delete_files: bool = False) -> bool:
        lt = self._lt
        info_hash = str(info_hash)
        with self._handles_lock:
            handle = self._handles.pop(info_hash, None)
        if handle is None:
            return False
        if self._session is not None:
            try:
                flags = lt.session.delete_files if delete_files else 0
                self._session.remove_torrent(handle, flags)
            except Exception:  # noqa: BLE001
                pass
        self._added.pop(info_hash, None)
        self._forget(info_hash)
        self._changed()
        return True

    def remove_all(self, delete_files: bool = False) -> int:
        with self._handles_lock:
            hashes = list(self._handles)
        return sum(1 for info_hash in hashes if self.remove(info_hash, delete_files=delete_files))

    # ------------------------------------------------------------------- état
    def _status(self, handle: Any) -> str:
        lt = self._lt
        try:
            flags = handle.flags()
            if flags & lt.torrent_flags.paused:
                return "paused"
            status = handle.status()
            if _error_text(status.error):
                return "error"
            if not status.has_metadata:
                return "downloading"
            if status.is_seeding:
                return "seeding"
            states = lt.torrent_status
            checking = {
                states.checking_files,
                states.checking_resume_data,
                states.queued_for_checking,
            }
            if getattr(status, "state", None) in checking:
                return "checking"
            return "downloading"
        except Exception:  # noqa: BLE001
            return "error"

    def _describe(self, handle: Any, info_hash: str) -> dict[str, Any]:
        try:
            status = handle.status()
        except Exception as exc:  # noqa: BLE001
            return {
                "id": info_hash,
                "name": info_hash,
                "status": "error",
                "progress": 0.0,
                "received": 0,
                "total": 0,
                "down_speed": 0,
                "up_speed": 0,
                "peers": 0,
                "ratio": 0.0,
                "dest": str(self.directory),
                "error": str(exc),
            }
        total = int(getattr(status, "total_wanted", 0) or status.total or 0)
        received = int(getattr(status, "total_wanted_done", 0) or 0)
        progress = float(getattr(status, "progress", 0.0) or 0.0)
        name = ""
        try:
            if status.has_metadata and status.torrent_file is not None:
                name = str(status.torrent_file.name() or "")
        except Exception:  # noqa: BLE001
            name = ""
        if not name:
            try:
                name = str(handle.name() or "")
            except Exception:  # noqa: BLE001
                name = ""
        if not name:
            name = info_hash[:12]
        error = _error_text(getattr(status, "error", ""))
        down_speed = int(getattr(status, "download_rate", 0) or 0)
        eta = None
        if down_speed > 0 and total > received:
            eta = int((total - received) / down_speed)
        return {
            "id": info_hash,
            "name": name,
            "status": self._status(handle),
            "progress": max(0.0, min(1.0, progress)),
            "received": received,
            "total": total,
            "down_speed": down_speed,
            "up_speed": int(getattr(status, "upload_rate", 0) or 0),
            "peers": int(getattr(status, "num_peers", 0) or 0),
            "ratio": float(getattr(status, "ratio", 0.0) or 0.0),
            "dest": str(self.directory),
            "created": float(self._added.get(info_hash, 0.0) or 0.0),
            "eta": eta,
            "error": error,
        }

    def to_list(self) -> list[dict[str, Any]]:
        if self._lt is None:
            return []
        with self._handles_lock:
            handles = list(self._handles.items())
        items = [self._describe(handle, info_hash) for info_hash, handle in handles]
        items.sort(key=lambda item: (item["status"] == "seeding", item["name"].lower()))
        return items

    def stats(self) -> dict[str, Any]:
        items = self.to_list()
        return {
            "available": self._lt is not None,
            "active": sum(1 for item in items if item["status"] in ("downloading", "checking")),
            "total": len(items),
            "down_speed": sum(item["down_speed"] for item in items),
            "up_speed": sum(item["up_speed"] for item in items),
            "done": sum(1 for item in items if item["status"] in ("seeding", "paused") and item["progress"] >= 1.0),
        }

    # -------------------------------------------------------------- surveillance
    def _loop(self) -> None:
        while not self._stop:
            self._wake.wait(1.0)
            self._wake.clear()
            if self._stop:
                break
            now = time.time()
            if now - self._last_emit >= 0.5:
                self._last_emit = now
                self._apply_seed_policy()
                self._changed()

    def _apply_seed_policy(self) -> None:
        lt = self._lt
        if lt is None:
            return
        with self._handles_lock:
            handles = list(self._handles.values())
        for handle in handles:
            try:
                status = handle.status()
                if not status.has_metadata:
                    continue
                if status.is_seeding and not self.seed:
                    if not (handle.flags() & lt.torrent_flags.paused):
                        handle.pause()
            except Exception:  # noqa: BLE001
                continue

    def shutdown(self) -> None:
        self._stop = True
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)


def decode_upload(data: str) -> bytes:
    """Décode un fichier .torrent envoyé en base64 par la page web."""
    text = str(data or "")
    if "," in text and text.strip().startswith("data:"):
        text = text.split(",", 1)[1]
    try:
        return base64.b64decode(text, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise TorrentError("Fichier .torrent invalide") from exc
