"""Gestionnaire de téléchargements.

File d'attente avec plusieurs téléchargements en parallèle (1 à 5), progression
avec vitesse et temps restant, pause / reprise (en-tête HTTP Range), annulation,
limite de débit, historique et reprise automatique des téléchargements non
terminés au redémarrage.

Types d'adresses :
- ``http(s)://`` direct, dont les pages d'hébergeurs résolues (gofile.io,
  mediafire.com, akirabox.com, vikingfile.com, mega.nz) ;
- ``ftp://`` (gestionnaire FTP ou adresse directe) ;
- vidéos et sons en streaming via yt-dlp (YouTube, Vimeo…).

Les téléchargements vont dans le dossier choisi dans les Réglages, par défaut
``~/Downloads/<slug>/``.
"""

from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
import urllib.parse
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

from . import hosters, net, video

ChangeCallback = Callable[[], None]
LogCallback = Callable[..., None]
DoneCallback = Callable[[Any], None]


class _Stopped(Exception):
    """Arrêt demandé par l'utilisateur (pause ou annulation)."""


@dataclass
class DownloadItem:
    id: int
    url: str
    name: str
    dest: str
    kind: str = "http"
    status: str = "queued"
    received: int = 0
    total: int | None = None
    error: str = ""
    speed: float = 0.0
    site: str = ""
    quality: str = ""
    audio_format: str = ""
    created: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["url"] = public_url(self.url)
        speed = float(self.speed or 0.0)
        total = self.total
        received = int(self.received or 0)
        data["progress"] = (
            max(0.0, min(1.0, received / total)) if total else (1.0 if self.status == "done" else 0.0)
        )
        data["eta"] = (
            int((total - received) / speed) if total and speed > 0 and total > received else None
        )
        return data


def public_url(url: str) -> str:
    """Adresse sans mot de passe (pour l'affichage et la page web)."""
    try:
        parsed = urllib.parse.urlsplit(str(url))
        if parsed.password is None:
            return str(url)
        host = parsed.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        netloc = f"{parsed.username or ''}:***@{host}"
        if parsed.port:
            netloc += f":{parsed.port}"
        return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))
    except ValueError:
        return str(url)


def _file_name(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    name = urllib.parse.unquote(Path(parsed.path).name) if parsed.path else ""
    name = name.strip().strip(".") or "fichier"
    return name[:120]


def _host_label(url: str) -> str:
    host = hosters.describe(url)
    return host.removeprefix("www.")


class DownloadManager:
    def __init__(
        self,
        directory: Path,
        history_file: Path | None = None,
        on_change: ChangeCallback | None = None,
        on_log: LogCallback | None = None,
        on_done: DoneCallback | None = None,
        max_parallel: int = 1,
        speed_limit_kbps: int = 0,
    ) -> None:
        self.directory = Path(directory)
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        self.history_file = Path(history_file) if history_file else None
        self.pending_file = (
            Path(history_file).with_name("pending.json") if history_file else None
        )
        self.on_change = on_change
        self.on_log = on_log
        self.on_done = on_done
        self.max_parallel = max(1, int(max_parallel))
        self.speed_limit_kbps = max(0, int(speed_limit_kbps))
        # Réglages par catégorie (poussés par downloadmgr.apply_settings).
        self.http_user_agent = ""
        self.http_retries = 2
        self.gofile_token = ""
        self.video_quality = "best"
        self.video_audio_format = "mp3"
        self.video_convert_mp4 = True
        self._lock = threading.RLock()
        self._items: list[DownloadItem] = []
        self._next_id = 1
        self._running = 0
        self._queue: "queue.Queue[int]" = queue.Queue()
        self._flags: dict[int, threading.Event] = {}
        self._reasons: dict[int, str] = {}
        self._headers: dict[int, dict[str, str]] = {}
        self._last_emit: dict[int, float] = {}
        self._started: dict[int, float] = {}
        self._last_bytes: dict[int, tuple[float, int]] = {}
        self.history: list[dict[str, Any]] = []
        self._workers: list[threading.Thread] = []
        self._load_history()
        self._ensure_workers()

    # ------------------------------------------------------------ utilitaires
    def _say(self, line: str, tag: str = "out") -> None:
        if self.on_log is not None:
            try:
                self.on_log(line, tag)
            except TypeError:
                self.on_log(line)

    def _changed(self, persist: bool = False) -> None:
        if persist:
            self._save_pending()
        if self.on_change is not None:
            try:
                self.on_change()
            except Exception:  # noqa: BLE001 - notification sans conséquence
                pass

    def _ensure_workers(self) -> None:
        with self._lock:
            while len(self._workers) < self.max_parallel:
                worker = threading.Thread(target=self._work, daemon=True)
                self._workers.append(worker)
                worker.start()

    def configure(
        self,
        directory: Path | str | None = None,
        max_parallel: int | None = None,
        speed_limit_kbps: int | None = None,
        user_agent: str | None = None,
        retries: int | None = None,
        gofile_token: str | None = None,
        video_quality: str | None = None,
        video_audio_format: str | None = None,
        video_convert_mp4: bool | None = None,
    ) -> None:
        """Applique les réglages de l'application (dossier, parallélisme, débit…)."""
        if directory is not None:
            folder = Path(directory).expanduser()
            try:
                folder.mkdir(parents=True, exist_ok=True)
                self.directory = folder
            except OSError:
                pass
        if max_parallel is not None:
            self.max_parallel = max(1, min(5, int(max_parallel)))
        if speed_limit_kbps is not None:
            self.speed_limit_kbps = max(0, int(speed_limit_kbps))
        if user_agent is not None:
            self.http_user_agent = net.user_agent_for(str(user_agent or "")) if str(user_agent or "").strip() else ""
        if retries is not None:
            self.http_retries = max(0, min(10, int(retries)))
        if gofile_token is not None:
            self.gofile_token = str(gofile_token or "").strip()
        if video_quality is not None:
            self.video_quality = str(video_quality or "best")
        if video_audio_format is not None:
            self.video_audio_format = str(video_audio_format or "mp3")
        if video_convert_mp4 is not None:
            self.video_convert_mp4 = bool(video_convert_mp4)
        self._ensure_workers()
        self._changed()

    def _find(self, item_id: int) -> DownloadItem | None:
        for item in self._items:
            if item.id == item_id:
                return item
        return None

    def _unique_dest(self, name: str, folder: Path | None = None) -> Path:
        base = folder or self.directory
        candidate = base / name
        stem = candidate.stem
        suffix = candidate.suffix
        index = 1
        while candidate.exists() or candidate.with_name(candidate.name + ".part").exists():
            candidate = base / f"{stem} ({index}){suffix}"
            index += 1
        return candidate

    # -------------------------------------------------------------- historique
    def _load_history(self) -> None:
        if not self.history_file:
            return
        try:
            data = json.loads(self.history_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(data, list):
            self.history = [entry for entry in data if isinstance(entry, dict)][:200]

    def _write_history(self) -> None:
        if not self.history_file:
            return
        try:
            self.history_file.parent.mkdir(parents=True, exist_ok=True)
            self.history_file.write_text(
                json.dumps(self.history, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except OSError:
            pass

    def _save_history(self, item: DownloadItem) -> None:
        self.history.insert(
            0,
            {
                "url": public_url(item.url),
                "name": item.name,
                "dest": item.dest,
                "size": item.total or item.received,
                "kind": item.kind,
                "site": item.site,
                "time": int(time.time()),
            },
        )
        self.history = self.history[:200]
        self._write_history()

    def history_list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(entry) for entry in self.history]

    def clear_history(self) -> None:
        with self._lock:
            self.history = []
            self._write_history()

    # ------------------------------------------------------- reprise au départ
    def _save_pending(self) -> None:
        if not self.pending_file:
            return
        with self._lock:
            pending = [
                {
                    "url": item.url,
                    "name": item.name,
                    "dest": item.dest,
                    "kind": item.kind,
                    "status": item.status,
                    "received": item.received,
                    "total": item.total,
                    "error": item.error,
                    "quality": item.quality,
                    "audio_format": item.audio_format,
                }
                for item in self._items
                if item.status in ("queued", "running", "paused", "error")
                and item.kind in ("http", "ftp")
            ]
        try:
            self.pending_file.parent.mkdir(parents=True, exist_ok=True)
            if pending:
                self.pending_file.write_text(
                    json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            else:
                self.pending_file.unlink(missing_ok=True)
        except OSError:
            pass

    def restore_pending(self) -> int:
        """Remet en file les téléchargements non terminés d'un lancement précédent."""
        if not self.pending_file:
            return 0
        try:
            data = json.loads(self.pending_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        if not isinstance(data, list):
            return 0
        restored: list[int] = []
        with self._lock:
            for entry in data:
                if not isinstance(entry, dict):
                    continue
                url = str(entry.get("url") or "").strip()
                dest = str(entry.get("dest") or "").strip()
                kind = str(entry.get("kind") or "http")
                if not url.startswith(("http://", "https://", "ftp://")) or not dest:
                    continue
                if kind not in ("http", "ftp"):
                    kind = "http"
                if any(item.url == url and item.dest == dest for item in self._items):
                    continue
                item = DownloadItem(
                    id=self._next_id,
                    url=url,
                    name=str(entry.get("name") or _file_name(url)),
                    dest=dest,
                    kind=kind,
                    status="queued",
                    received=int(entry.get("received") or 0),
                    total=entry.get("total") if isinstance(entry.get("total"), int) else None,
                    site=_host_label(url) if kind != "ftp" else "FTP",
                    created=time.time(),
                )
                self._next_id += 1
                self._items.append(item)
                self._flags[item.id] = threading.Event()
                restored.append(item.id)
        for item_id in restored:
            self._queue.put(item_id)
        if restored:
            self._say(f"Reprise de {len(restored)} téléchargement(s) non terminé(s).", "info")
            self._changed(persist=True)
        return len(restored)

    # ------------------------------------------------------------------ actions
    @staticmethod
    def detect_kind(url: str) -> str:
        """Devine le type d'adresse : http, ftp ou video."""
        lower = str(url or "").lower()
        if lower.startswith(("magnet:",)):
            raise ValueError("Lien magnet : utilise l'onglet Torrents")
        if lower.startswith("ftp://"):
            return "ftp"
        if not lower.startswith(("http://", "https://")):
            raise ValueError("Adresse http://, https://, ftp:// ou vidéo attendue")
        if video.is_video_url(url):
            return "video"
        return "http"

    def add(
        self,
        url: str,
        name: str | None = None,
        kind: str | None = None,
        quality: str | None = None,
        audio_format: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> DownloadItem:
        url = str(url or "").strip()
        explicit = str(kind or "").strip().lower()
        detected = self.detect_kind(url)
        if explicit in ("http", "ftp", "video"):
            item_kind = explicit
            if explicit == "http" and detected == "ftp":
                item_kind = "ftp"
        elif explicit == "audio":
            item_kind, quality = "video", "audio"
        else:
            item_kind = detected
        if item_kind == "ftp" and not url.lower().startswith("ftp://"):
            raise ValueError("Adresse ftp:// attendue")
        if item_kind != "ftp" and item_kind != "video" and not url.lower().startswith(("http://", "https://")):
            raise ValueError("Adresse http(s) attendue")
        with self._lock:
            site = _host_label(url) if item_kind != "ftp" else "FTP"
            filename = _file_name(name or url)
            if item_kind == "video":
                chosen_quality = str(quality or self.video_quality or "best")
                chosen_audio = str(audio_format or self.video_audio_format or "mp3")
                if chosen_quality == "audio":
                    ext = "." + (chosen_audio if chosen_audio in video.AUDIO_FORMATS else "mp3")
                    filename = Path(filename).stem + ext if Path(filename).suffix else filename + ext
                elif not Path(filename).suffix or Path(filename).suffix.lower() not in (".mp4", ".mkv", ".webm", ".mov", ".ts"):
                    filename = filename + ".mp4"
                destination = self._unique_dest(filename)
                item = DownloadItem(
                    id=self._next_id,
                    url=url,
                    name=destination.name,
                    dest=str(destination),
                    kind="video",
                    site=video_site_label(url),
                    quality=chosen_quality,
                    audio_format=chosen_audio,
                    created=time.time(),
                )
            else:
                destination = self._unique_dest(filename)
                item = DownloadItem(
                    id=self._next_id,
                    url=url,
                    name=destination.name,
                    dest=str(destination),
                    kind=item_kind,
                    site=site,
                    created=time.time(),
                )
            self._next_id += 1
            self._items.append(item)
            self._flags[item.id] = threading.Event()
            self._reasons.pop(item.id, None)
            if headers:
                self._headers[item.id] = dict(headers)
            self._changed(persist=True)
        self._queue.put(item.id)
        return item

    def _stop(self, item_id: int, reason: str) -> bool:
        with self._lock:
            item = self._find(item_id)
            if item is None:
                return False
            if item.status in ("done",):
                return False
            self._reasons[item_id] = reason
            flag = self._flags.setdefault(item_id, threading.Event())
            flag.set()
            if item.status in ("queued", "paused", "error"):
                item.status = "paused" if reason == "paused" else "cancelled"
                item.speed = 0.0
            self._changed(persist=True)
            return True

    def pause(self, item_id: int) -> bool:
        return self._stop(item_id, "paused")

    def cancel(self, item_id: int) -> bool:
        ok = self._stop(item_id, "cancelled")
        if ok:
            with self._lock:
                item = self._find(item_id)
                if item is not None and item.status not in ("running", "queued"):
                    if item.kind == "video":
                        self._remove_partial_video(item)
                    else:
                        self._remove_part(item)
                    item.received = 0
        return ok

    def resume(self, item_id: int) -> bool:
        with self._lock:
            item = self._find(item_id)
            if item is None or item.status not in ("paused", "error", "cancelled"):
                return False
            if item.kind == "video" and item.status == "cancelled":
                self._remove_partial_video(item)
            item.status = "queued"
            item.error = ""
            item.speed = 0.0
            self._reasons.pop(item_id, None)
            flag = self._flags.setdefault(item_id, threading.Event())
            flag.clear()
            self._changed(persist=True)
        self._queue.put(item_id)
        return True

    def start(self, item_id: int) -> bool:
        """Bouton Démarrer : relance un téléchargement arrêté, en pause ou en erreur."""
        return self.resume(item_id)

    def pause_all(self) -> int:
        with self._lock:
            ids = [item.id for item in self._items if item.status in ("queued", "running")]
        return sum(1 for item_id in ids if self.pause(item_id))

    def resume_all(self) -> int:
        with self._lock:
            ids = [
                item.id
                for item in self._items
                if item.status in ("paused", "error", "cancelled")
            ]
        return sum(1 for item_id in ids if self.resume(item_id))

    def remove(self, item_id: int) -> bool:
        """Retire l'élément de la liste. Un fichier terminé est conservé.

        Pour supprimer aussi le fichier du disque, utiliser ``delete_file``.
        """
        with self._lock:
            item = self._find(item_id)
            if item is None or item.status == "running":
                return False
            self._items = [entry for entry in self._items if entry.id != item_id]
            self._flags.pop(item_id, None)
            self._reasons.pop(item_id, None)
            self._headers.pop(item_id, None)
            if item.kind == "video":
                self._remove_partial_video(item)
            elif item.status != "done":
                self._remove_part(item)
            self._changed(persist=True)
            return True

    def delete_file(self, item_id: int) -> bool:
        """Supprime le fichier téléchargé du disque et retire l'élément de la liste."""
        with self._lock:
            item = self._find(item_id)
            if item is None or item.status == "running":
                return False
            destination = Path(item.dest)
        try:
            if destination.is_file():
                destination.unlink()
        except OSError:
            return False
        return self.remove(item_id)

    def clear_finished(self) -> None:
        """Retire de la liste les terminés et annulés. Les fichiers restent sur le disque."""
        with self._lock:
            removed = [item.id for item in self._items if item.status in ("done", "cancelled")]
            self._items = [
                item for item in self._items if item.status not in ("done", "cancelled")
            ]
            for item_id in removed:
                self._headers.pop(item_id, None)
            self._changed(persist=True)

    def _remove_part(self, item: DownloadItem) -> None:
        part = Path(item.dest + ".part")
        try:
            part.unlink(missing_ok=True)
        except OSError:
            pass

    def _remove_partial_video(self, item: DownloadItem) -> None:
        """Supprime les fichiers .part laissés par yt-dlp pour cette vidéo."""
        try:
            for part in self.directory.glob(Path(item.dest).stem.split(" (")[0] + "*.part"):
                part.unlink(missing_ok=True)
        except OSError:
            pass

    def to_list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [item.to_dict() for item in self._items]

    def stats(self) -> dict[str, Any]:
        """Informations globales pour le panneau de statistiques."""
        with self._lock:
            items = list(self._items)
            active = [item for item in items if item.status == "running"]
            return {
                "count": len(items),
                "active": len(active),
                "queued": sum(1 for item in items if item.status == "queued"),
                "paused": sum(1 for item in items if item.status == "paused"),
                "done": sum(1 for item in items if item.status == "done"),
                "errors": sum(1 for item in items if item.status == "error"),
                "speed": sum(float(item.speed or 0.0) for item in active),
                "received": sum(int(item.received or 0) for item in items if item.status != "done")
                + sum(int(item.total or item.received or 0) for item in items if item.status == "done"),
                "total": sum(
                    int(item.total or 0) for item in items if item.status in ("running", "queued", "paused", "error")
                ),
                "folder": str(self.directory),
                "parallel": self.max_parallel,
                "speed_limit": self.speed_limit_kbps,
                "history": len(self.history),
            }

    def cancel_all(self) -> None:
        with self._lock:
            ids = [item.id for item in self._items if item.status in ("queued", "running")]
        for item_id in ids:
            self.cancel(item_id)

    # ------------------------------------------------------------------ travail
    def _work(self) -> None:
        while True:
            item_id = self._queue.get()
            with self._lock:
                item = self._find(item_id)
                if item is None or item.status != "queued":
                    continue
                flag = self._flags.setdefault(item_id, threading.Event())
                if flag.is_set():
                    continue
                if self._running >= self.max_parallel:
                    self._queue.put(item_id)
                    item = None
                else:
                    self._running += 1
                    item.status = "running"
                    item.error = ""
                    self._started[item_id] = time.monotonic()
                    self._last_bytes[item_id] = (time.monotonic(), int(item.received or 0))
            if item is None:
                time.sleep(0.1)
                continue
            self._changed(persist=True)
            try:
                self._download(item, flag)
            finally:
                with self._lock:
                    self._running -= 1
                    item.speed = 0.0
                    self._started.pop(item_id, None)
                    self._last_bytes.pop(item_id, None)

    def _track_speed(self, item: DownloadItem, received: int) -> None:
        now = time.monotonic()
        last_time, last_bytes = self._last_bytes.get(item.id, (now, received))
        elapsed = now - last_time
        if elapsed >= 0.25:
            instant = max(0.0, (received - last_bytes) / elapsed)
            item.speed = instant if item.speed <= 0 else (item.speed * 0.6 + instant * 0.4)
            self._last_bytes[item.id] = (now, received)

    def _download(self, item: DownloadItem, flag: threading.Event) -> None:
        def on_progress(received: int, total: int | None) -> None:
            if flag.is_set():
                raise _Stopped()
            item.received = received
            if total:
                item.total = total
            self._track_speed(item, received)
            now = time.time()
            if now - self._last_emit.get(item.id, 0.0) > 0.2:
                self._last_emit[item.id] = now
                self._changed()

        destination = Path(item.dest)
        try:
            if item.kind == "video":
                final = video.download(
                    item.url,
                    self.directory,
                    quality=item.quality or self.video_quality,
                    audio_format=item.audio_format or self.video_audio_format,
                    convert_mp4=self.video_convert_mp4,
                    progress=on_progress,
                    should_stop=flag,
                )
                if flag.is_set():
                    raise _Stopped()
                item.dest = str(final)
                item.name = final.name
                size = final.stat().st_size
                item.received = size
                item.total = size
            else:
                size = self._download_direct(item, destination, on_progress, flag)
        except _Stopped:
            reason = self._reasons.get(item.id, "paused")
            with self._lock:
                item.status = "paused" if reason == "paused" else "cancelled"
                item.speed = 0.0
            self._say(
                f"{'Pause' if reason == 'paused' else 'Annulation'} : {item.name}",
                "warning",
            )
            self._changed(persist=True)
            return
        except video._StoppedByUser:
            reason = self._reasons.get(item.id, "paused")
            with self._lock:
                item.status = "paused" if reason == "paused" else "cancelled"
                item.speed = 0.0
            self._say(
                f"{'Pause' if reason == 'paused' else 'Annulation'} : {item.name}",
                "warning",
            )
            self._changed(persist=True)
            return
        except net.NetError as exc:
            with self._lock:
                item.status = "error"
                item.error = str(exc)
                item.speed = 0.0
            self._say(f"Échec du téléchargement de {item.name} : {exc}", "err")
            self._changed(persist=True)
            return
        except (OSError, ValueError) as exc:
            with self._lock:
                item.status = "error"
                item.error = str(exc)
                item.speed = 0.0
            self._say(f"Échec du téléchargement de {item.name} : {exc}", "err")
            self._changed(persist=True)
            return
        with self._lock:
            item.status = "done"
            item.received = size
            item.total = size
            item.speed = 0.0
            item.error = ""
            self._save_history(item)
        self._say(f"Téléchargement terminé : {item.name}", "ok")
        self._changed(persist=True)
        if self.on_done is not None:
            try:
                self.on_done(item)
            except Exception:  # noqa: BLE001 - notification sans conséquence
                pass

    def _download_direct(
        self,
        item: DownloadItem,
        destination: Path,
        on_progress: Callable[[int, "int | None"], None],
        flag: threading.Event,
    ) -> int:
        """HTTP direct, page d'hébergeur résolue, ou FTP."""
        headers: dict[str, str] = dict(self._headers.get(item.id) or {})
        url = item.url
        resolved = hosters.resolve(
            url, user_agent=self.http_user_agent, gofile_token=self.gofile_token
        )
        if resolved is not None:
            if resolved.filename:
                new_dest = destination.with_name(resolved.filename)
                if new_dest != destination and not new_dest.exists():
                    with self._lock:
                        dest = self._unique_dest(resolved.filename)
                        item.dest = str(dest)
                        item.name = dest.name
                        destination = dest
            headers.update(resolved.headers)
            if resolved.command:
                return self._run_commands(item, resolved.command, on_progress, flag)
            if resolved.url:
                url = resolved.url
        return net.download(
            url,
            destination,
            progress=on_progress,
            resume=True,
            speed_limit_kbps=self.speed_limit_kbps,
            headers=headers,
            retries=self.http_retries,
        )

    def _run_commands(
        self,
        item: DownloadItem,
        commands: list[list[str]],
        on_progress: Callable[[int, "int | None"], None],
        flag: threading.Event,
    ) -> int:
        """Téléchargement par commande externe (ex. megadl) avec suivi de taille."""
        destination = Path(item.dest)
        folder = destination.parent
        folder.mkdir(parents=True, exist_ok=True)
        known = {entry.name: entry.stat().st_mtime for entry in folder.iterdir() if entry.is_file()}
        created: list[Path] = []
        for command in commands:
            args = [part.replace("%DEST%", str(folder)) for part in command]
            proc = subprocess.Popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
                bufsize=1,
            )
            lines: "queue.Queue[str]" = queue.Queue()

            def _reader(stream=proc.stdout) -> None:
                try:
                    assert stream is not None
                    for raw in stream:
                        lines.put(raw.rstrip("\n"))
                except (OSError, ValueError):
                    pass
                finally:
                    lines.put("\x00")

            reader = threading.Thread(target=_reader, daemon=True)
            reader.start()
            output: list[str] = []
            while True:
                if flag.is_set():
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    raise _Stopped()
                try:
                    line = lines.get(timeout=0.2)
                except queue.Empty:
                    line = None
                if line == "\x00":
                    break
                if line is not None:
                    output.append(line)
                newest = 0
                for entry in folder.iterdir():
                    try:
                        if not entry.is_file():
                            continue
                        if entry.name not in known or entry.stat().st_mtime > known[entry.name]:
                            newest += entry.stat().st_size
                    except OSError:
                        continue
                if newest:
                    on_progress(newest, None)
            reader.join(timeout=1.0)
            code = proc.wait()
            if code != 0:
                detail = [line for line in output if line and not line.startswith("[")]
                message = detail[-1] if detail else f"commande terminée avec le code {code}"
                raise net.NetError(message)
            for line in output:
                if not line or line.startswith("["):
                    continue
                candidate = Path(line)
                if candidate.is_file():
                    created.append(candidate)
                elif (folder / line).is_file():
                    created.append(folder / line)
        if not created:
            newest_entry: Path | None = None
            newest_time = 0.0
            for entry in folder.iterdir():
                try:
                    if not entry.is_file():
                        continue
                    stamp = entry.stat().st_mtime
                    if (entry.name not in known or stamp > known[entry.name]) and stamp >= newest_time:
                        newest_entry, newest_time = entry, stamp
                except OSError:
                    continue
            if newest_entry is not None:
                created.append(newest_entry)
        if created:
            produced = created[0]
            with self._lock:
                item.name = produced.name
                item.dest = str(produced)
            size = produced.stat().st_size
            on_progress(size, size)
            return size
        raise net.NetError("fichier téléchargé introuvable")


def video_site_label(url: str) -> str:
    label = _host_label(url)
    return label or "video"
