"""Réseau : lecture JSON / texte, téléchargement avec reprise et progression."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from . import paths

USER_AGENT = f"PS5FedoraDownloadManager/{paths.APP_VERSION} (+{paths.REPO_URL})"
BROWSER_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
# Profils de navigateur proposés dans les réglages (clé -> User-Agent).
BROWSER_UAS: dict[str, str] = {
    "chrome": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "firefox": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "edge": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0"
    ),
    "safari": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/18.1 Safari/605.1.15"
    ),
    "opera": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 OPR/114.0.0.0"
    ),
    "brave": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "vivaldi": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Vivaldi/6.9"
    ),
    "android": (
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
    ),
    "ios": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
    ),
}


def user_agent_for(value: str) -> str:
    """Traduit un profil (chrome, firefox…) en User-Agent complet.

    Un ancien User-Agent personnalisé (« Mozilla/… ») reste utilisé tel quel.
    """
    text = str(value or "").strip()
    if not text:
        return BROWSER_UA
    key = text.lower()
    if key in BROWSER_UAS:
        return BROWSER_UAS[key]
    if key.startswith("mozilla/") or key.startswith("opera/"):
        return text
    return BROWSER_UA
Progress = Callable[[int, "int | None"], None]


class NetError(RuntimeError):
    """Erreur réseau, message lisible par l'utilisateur."""


def fetch_text(
    url: str,
    timeout: int = 20,
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
) -> str:
    """Lit une page ou une réponse texte (GET, ou POST si ``data`` est donné)."""
    merged = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    merged.update(headers or {})
    request = urllib.request.Request(url, data=data, headers=merged)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise NetError(str(exc)) from exc


def fetch_json(
    url: str,
    timeout: int = 20,
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
) -> Any:
    merged = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json, application/vnd.github+json",
    }
    merged.update(headers or {})
    request = urllib.request.Request(url, data=data, headers=merged)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise NetError(str(exc)) from exc
    try:
        return json.loads(payload.decode("utf-8"))
    except ValueError as exc:
        raise NetError("Réponse JSON invalide") from exc


def _one_download(
    url: str,
    temporary: Path,
    destination: Path,
    *,
    progress: Progress | None,
    resume: bool,
    timeout: int,
    limit_bytes: int,
    headers: dict[str, str],
) -> int:
    is_ftp = str(url).lower().startswith("ftp://")
    existing = temporary.stat().st_size if (resume and not is_ftp and temporary.is_file()) else 0
    request_headers = {"User-Agent": USER_AGENT}
    request_headers.update(headers or {})
    if existing:
        request_headers["Range"] = f"bytes={existing}-"
    started = time.monotonic()
    request = urllib.request.Request(url, headers=request_headers)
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


def download(
    url: str,
    destination: Path,
    *,
    progress: Progress | None = None,
    resume: bool = True,
    timeout: int = 30,
    speed_limit_kbps: int = 0,
    headers: dict[str, str] | None = None,
    retries: int = 0,
) -> int:
    """Télécharge ``url`` vers ``destination`` ; renvoie le nombre d'octets.

    Le fichier est écrit dans ``<destination>.part`` puis renommé à la fin.
    Si un fichier ``.part`` existe et ``resume`` est vrai, la reprise utilise
    l'en-tête HTTP ``Range``. Le fichier ``.part`` est conservé en cas d'arrêt.
    Les adresses ``ftp://`` sont acceptées (sans reprise ``Range``).
    ``speed_limit_kbps`` limite le débit en Ko/s (0 = illimité).
    ``headers`` ajoute des en-têtes HTTP (Cookie, Referer…).
    ``retries`` relance le téléchargement après une erreur réseau.
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".part")
    limit_bytes = max(0, int(speed_limit_kbps)) * 1024
    attempts = max(1, int(retries) + 1)
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            return _one_download(
                url,
                temporary,
                destination,
                progress=progress,
                resume=resume,
                timeout=timeout,
                limit_bytes=limit_bytes,
                headers=headers or {},
            )
        except NetError as exc:
            last_error = exc
            if attempt + 1 >= attempts or not str(url).lower().startswith(("http://", "https://")):
                raise
            time.sleep(min(5, 1 + attempt))
    raise last_error or NetError("échec du téléchargement")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(256 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def append_query(url: str, **params: str) -> str:
    """Ajoute des paramètres à une adresse sans casser ceux déjà présents."""
    parsed = urllib.parse.urlsplit(url)
    query = dict(urllib.parse.parse_qsl(parsed.query))
    query.update({key: str(value) for key, value in params.items()})
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(query), parsed.fragment)
    )
