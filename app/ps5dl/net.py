"""Réseau : lecture JSON / texte, téléchargement avec reprise et progression."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from . import paths

USER_AGENT = f"PS5FedoraDownloadManager/{paths.APP_VERSION} (+{paths.REPO_URL})"
Progress = Callable[[int, "int | None"], None]


class NetError(RuntimeError):
    """Erreur réseau, message lisible par l'utilisateur."""


def fetch_text(url: str, timeout: int = 20) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise NetError(str(exc)) from exc


def fetch_json(url: str, timeout: int = 20) -> Any:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise NetError(str(exc)) from exc
    try:
        return json.loads(payload.decode("utf-8"))
    except ValueError as exc:
        raise NetError("Réponse JSON invalide") from exc


def download(
    url: str,
    destination: Path,
    *,
    progress: Progress | None = None,
    resume: bool = True,
    timeout: int = 30,
    speed_limit_kbps: int = 0,
) -> int:
    """Télécharge ``url`` vers ``destination`` ; renvoie le nombre d'octets.

    Le fichier est écrit dans ``<destination>.part`` puis renommé à la fin.
    Si un fichier ``.part`` existe et ``resume`` est vrai, la reprise utilise
    l'en-tête HTTP ``Range``. Le fichier ``.part`` est conservé en cas d'arrêt.
    Les adresses ``ftp://`` sont acceptées (sans reprise ``Range``).
    ``speed_limit_kbps`` limite le débit en Ko/s (0 = illimité).
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".part")
    is_ftp = str(url).lower().startswith("ftp://")
    existing = temporary.stat().st_size if (resume and not is_ftp and temporary.is_file()) else 0
    headers = {"User-Agent": USER_AGENT}
    if existing:
        headers["Range"] = f"bytes={existing}-"
    limit_bytes = max(0, int(speed_limit_kbps)) * 1024
    started = time.monotonic()
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            length_header = response.headers.get("Content-Length")
            try:
                length = int(length_header) if length_header else 0
            except ValueError:
                length = 0
            if existing and status == 206:
                mode = "ab"
                total: int | None = (existing + length) if length else None
            else:
                mode = "wb"
                existing = 0
                total = length or None
            written = existing
            if progress is not None:
                progress(written, total)
            with temporary.open(mode) as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    written += len(chunk)
                    if limit_bytes:
                        expected = written / limit_bytes
                        elapsed = time.monotonic() - started
                        if expected > elapsed:
                            time.sleep(expected - elapsed)
                    if progress is not None:
                        progress(written, total)
        temporary.replace(destination)
        if progress is not None:
            progress(written, written or None)
        return written
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and temporary.is_file():
            # Plage refusée : le fichier .part est déjà complet.
            size = temporary.stat().st_size
            temporary.replace(destination)
            return size
        raise NetError(f"HTTP {exc.code}") from exc
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise NetError(str(exc)) from exc


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(256 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
