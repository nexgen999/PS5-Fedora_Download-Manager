"""Résolveurs pour les hébergeurs de fichiers.

Transforme une page de partage en adresse directe téléchargeable :

- ``gofile.io``   : compte invité + API des contenus (ou jeton Premium fourni
  dans les réglages) ;
- ``mediafire.com`` : bouton de téléchargement de la page ;
- ``akirabox.com``  : API publique ``/api/files`` ;
- ``vikingfile.com`` : lien direct de la page ``/f/...`` ou ``/d/...`` ;
- ``mega.nz``      : commande externe ``megadl`` (paquet ``megatools``).

Un résolveur renvoie un ``Resolved`` (adresse directe, en-têtes, nom de
fichier) ou ``None`` quand l'adresse n'a pas besoin d'être résolue.
"""

from __future__ import annotations

import base64
import html
import re
import shutil
import urllib.parse
from dataclasses import dataclass, field

from . import net

GOFILE_API = "https://api.gofile.io"
GOFILE_DEFAULT_WT = "4fd6sg89d7s6"

# Un lien direct de fichier se reconnaît à son extension ou à son chemin.
FILE_EXT = re.compile(
    r"\.(?:zip|rar|7z|tar|gz|xz|bz2|iso|img|bin|exe|msi|apk|pkg|pdf|epub|mp3|flac|wav|m4a|"
    r"ogg|opus|mp4|mkv|avi|mov|webm|ts|m2ts|nsp|xci|nca|rpx|wux|wud|exfat|ffpkg|ffpfs|"
    r"jpg|jpeg|png|gif|webp|txt|doc|docx|xls|xlsx|ppt|pptx|json|csv|torrent)(?:[?#]|$)",
    re.IGNORECASE,
)


class HosterError(net.NetError):
    """Adresse d'hébergeur non résoluble, message lisible."""


@dataclass
class Resolved:
    url: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    filename: str = ""
    command: list[list[str]] = field(default_factory=list)  # suite de commandes externes


def host_of(url: str) -> str:
    try:
        return (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _clean_name(value: str) -> str:
    name = urllib.parse.unquote(str(value or "")).strip().strip("/")
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", name)
    return name[:160]


def _is_direct(url: str) -> bool:
    """Vrai si l'adresse ressemble déjà à un fichier téléchargeable."""
    return bool(FILE_EXT.search(urllib.parse.urlsplit(url).path or ""))


def _find_file_links(page: str, base: str) -> list[str]:
    links: list[str] = []
    for match in re.finditer(r'''(?:href|src|action|data-url|value)=["']([^"']+)["']''', page):
        raw = html.unescape(match.group(1)).strip()
        if not raw or raw.startswith(("javascript:", "mailto:", "#", "data:")):
            continue
        absolute = urllib.parse.urljoin(base, raw)
        if FILE_EXT.search(urllib.parse.urlsplit(absolute).path or ""):
            links.append(absolute)
    return links


# --------------------------------------------------------------------- gofile
def _gofile_guest_token(user_agent: str) -> str:
    try:
        payload = net.fetch_json(
            f"{GOFILE_API}/accounts",
            headers={"User-Agent": user_agent, "Content-Type": "application/json"},
            data=b"",
        )
    except net.NetError:
        return ""
    data = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(data, dict):
        return str(data.get("token") or "")
    return ""


def _gofile_contents(content_id: str, token: str, user_agent: str) -> dict:
    headers = {
        "User-Agent": user_agent,
        "Authorization": f"Bearer {token}",
        "Cookie": f"accountToken={token}",
    }
    url = f"{GOFILE_API}/contents/{content_id}?wt={GOFILE_DEFAULT_WT}&cache=true"
    try:
        payload = net.fetch_json(url, headers=headers)
    except net.NetError as exc:
        raise HosterError(f"Gofile : {exc}") from exc
    if not isinstance(payload, dict):
        raise HosterError("Gofile : réponse invalide")
    status = str(payload.get("status") or "")
    if status.startswith("error"):
        if status == "error-notPremium":
            raise HosterError(
                "Gofile : l'API de listage demande un compte Premium. "
                "Ajoute ton jeton Gofile dans Réglages → HTTP."
            )
        raise HosterError(f"Gofile : {status}")
    data = payload.get("data")
    return data if isinstance(data, dict) else {}


def _gofile_resolve(url: str, user_agent: str, token: str = "") -> Resolved:
    parsed = urllib.parse.urlsplit(url)
    host = (parsed.hostname or "").lower()
    # Lien direct d'un serveur de stockage : il faut le cookie du compte.
    if host.endswith("gofile.io") and host != "gofile.io":
        headers = {"User-Agent": user_agent}
        if token:
            headers["Cookie"] = f"accountToken={token}"
        return Resolved(url=url, headers=headers)
    parts = [part for part in parsed.path.split("/") if part]
    content_id = ""
    for index, part in enumerate(parts):
        if part in ("d", "file") and index + 1 < len(parts):
            content_id = parts[index + 1]
            break
    if not content_id and parts and parts[-1] not in ("download", "folder"):
        content_id = parts[-1]
    if not content_id:
        raise HosterError("Gofile : identifiant du partage introuvable dans l'adresse")
    if not token:
        token = _gofile_guest_token(user_agent)
    if not token:
        raise HosterError("Gofile : impossible de créer un compte invité")
    data = _gofile_contents(content_id, token, user_agent)
    headers = {
        "User-Agent": user_agent,
        "Cookie": f"accountToken={token}",
        "Referer": "https://gofile.io/",
    }
    if str(data.get("type") or "") == "folder":
        children = data.get("children") or {}
        entries = list(children.values()) if isinstance(children, dict) else children
        files = [entry for entry in entries if isinstance(entry, dict) and entry.get("link")]
        if not files:
            raise HosterError("Gofile : dossier vide ou protégé")
        # Le premier fichier peut être un sous-dossier : on prend le plus gros fichier.
        files.sort(key=lambda entry: int(entry.get("size") or 0), reverse=True)
        entry = files[0]
    else:
        entry = data
    link = str(entry.get("link") or "")
    if not link:
        raise HosterError("Gofile : lien de téléchargement absent")
    return Resolved(
        url=link,
        headers=headers,
        filename=_clean_name(str(entry.get("name") or "")),
    )


# ------------------------------------------------------------------- mediafire
def _mediafire_resolve(url: str, user_agent: str, _token: str = "") -> Resolved:
    try:
        page = net.fetch_text(
            url,
            headers={
                "User-Agent": user_agent,
                "Accept": "text/html,application/xhtml+xml",
                "Referer": "https://www.mediafire.com/",
            },
        )
    except net.NetError as exc:
        raise HosterError(f"MediaFire : page inaccessible ({exc})") from exc
    match = re.search(
        r'''id=["']downloadButton["'][^>]*href=["']([^"']+)["']''', page, re.IGNORECASE
    )
    if not match:
        match = re.search(
            r'''href=["'](https?://download[^"']+mediafire\.com/[^"']+)["']''', page, re.IGNORECASE
        )
    if not match:
        match = re.search(r'''https?://download[^"'\s<>]+''', page, re.IGNORECASE)
    if not match:
        raise HosterError("MediaFire : lien de téléchargement introuvable (lien valide ?)")
    link = html.unescape(match.group(1) if match.lastindex else match.group(0))
    name = ""
    name_match = re.search(r'''id=["']downloadButton["'][^>]*data-filename=["']([^"']+)''', page)
    if not name_match:
        name_match = re.search(r'''<title>([^<]+)''', page)
    if name_match:
        name = _clean_name(name_match.group(1).replace(" - MediaFire", "").strip())
    return Resolved(
        url=link,
        headers={"User-Agent": user_agent, "Referer": url},
        filename=name,
    )


# -------------------------------------------------------------------- akirabox
def _akirabox_resolve(url: str, user_agent: str, _token: str = "") -> Resolved:
    headers = {"User-Agent": user_agent, "Referer": "https://akirabox.com/"}
    api = "https://akirabox.com/api/files?url=" + urllib.parse.quote(url, safe="")
    try:
        payload = net.fetch_json(api, headers=headers)
    except net.NetError:
        payload = None
    data = None
    if isinstance(payload, dict):
        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if isinstance(data, dict) and data.get("link"):
        return Resolved(
            url=str(data["link"]),
            headers=headers,
            filename=_clean_name(str(data.get("name") or "")),
        )
    # Repli : la page contient souvent un lien direct ou un formulaire.
    try:
        page = net.fetch_text(url, headers=headers)
    except net.NetError as exc:
        raise HosterError(f"AkiraBox : page inaccessible ({exc})") from exc
    links = _find_file_links(page, url)
    if links:
        return Resolved(url=links[0], headers=headers)
    raise HosterError("AkiraBox : lien de téléchargement introuvable (lien valide ?)")


# ------------------------------------------------------------------- vikingfile
def _vikingfile_resolve(url: str, user_agent: str, _token: str = "") -> Resolved:
    headers = {
        "User-Agent": user_agent,
        "Referer": "https://vikingfile.com/",
        "Accept": "text/html,application/xhtml+xml",
    }
    parsed = urllib.parse.urlsplit(url)
    if parsed.path.startswith("/d/"):
        return Resolved(url=url, headers=headers)
    try:
        page = net.fetch_text(url, headers=headers)
    except net.NetError as exc:
        raise HosterError(f"VikingFile : page inaccessible ({exc})") from exc
    candidates: list[str] = []
    for pattern in (
        r'''href=["']([^"']*?/d/[A-Za-z0-9]+[^"']*)["']''',
        r'''href=["']([^"']*?download[^"']*)["']''',
        r'''(https?://[^\s"'<>]*?/d/[A-Za-z0-9]+[^\s"'<>]*)''',
    ):
        for match in re.finditer(pattern, page, re.IGNORECASE):
            link = html.unescape(match.group(1)).strip()
            if link and link not in candidates and "vikingfile.com/" in link or link.startswith("/d/"):
                candidates.append(urllib.parse.urljoin(url, link))
    for link in candidates:
        if link.rstrip("/") == url.rstrip("/"):
            continue
        return Resolved(url=link, headers=headers)
    links = _find_file_links(page, url)
    if links:
        return Resolved(url=links[0], headers=headers)
    raise HosterError(
        "VikingFile : lien direct introuvable (un captcha ou une page intermédiaire est peut-être requis)"
    )


# ------------------------------------------------------------------------- mega
def _mega_public_key(key: str) -> bytes:
    """Clé AES 128 bits d'un lien MEGA (base64url modifié)."""
    text = key.replace("-", "+").replace("_", "/")
    text += "=" * (-len(text) % 4)
    raw = base64.b64decode(text)
    if len(raw) < 16:
        raise HosterError("MEGA : clé de déchiffrement invalide")
    return raw[:16]


def _mega_resolve(url: str, _user_agent: str, _token: str = "") -> Resolved:
    megadl = shutil.which("megadl")
    if not megadl:
        raise HosterError(
            "MEGA : installe megatools pour télécharger les liens mega.nz "
            "(sudo dnf install megatools)"
        )
    return Resolved(command=[[megadl, "--print-names", "--path", "%DEST%", url]])


def mega_key(url: str) -> bytes | None:
    """Clé du fichier si l'adresse est un lien de fichier megadlable."""
    try:
        fragment = urllib.parse.urlsplit(url).fragment
        if not fragment:
            return None
        return _mega_public_key(fragment.split("/")[0])
    except (HosterError, ValueError):
        return None


# ------------------------------------------------------------------ résolution
def hoster_name(url: str) -> str:
    """Nom court de l'hébergeur, pour l'affichage."""
    host = host_of(url)
    for label, suffix in (
        ("gofile.io", "gofile.io"),
        ("mediafire.com", "mediafire.com"),
        ("akirabox.com", "akirabox.com"),
        ("vikingfile.com", "vikingfile.com"),
        ("mega.nz", "mega.nz"),
    ):
        if host == suffix or host.endswith("." + suffix):
            return label
    return ""


def needs_resolve(url: str) -> bool:
    """Vrai pour une page d'hébergeur à transformer en adresse directe."""
    if not url.lower().startswith(("http://", "https://")):
        return False
    host = host_of(url)
    if host.endswith("gofile.io"):
        return not _is_direct(url) or host == "gofile.io"
    for suffix, paths in (
        ("mediafire.com", ("/file/", "/folder/", "/download/")),
        ("akirabox.com", ("/",)),
        ("vikingfile.com", ("/f/", "/file/", "/")),
        ("mega.nz", ("/",)),
    ):
        if host == suffix or host.endswith("." + suffix):
            if _is_direct(url) and suffix not in ("mega.nz", "gofile.io"):
                return False
            return True
    return False


def resolve(url: str, *, user_agent: str = "", gofile_token: str = "") -> Resolved | None:
    """Renvoie l'adresse directe pour une page d'hébergeur, sinon ``None``."""
    if not needs_resolve(url):
        return None
    host = host_of(url)
    user_agent = user_agent or net.BROWSER_UA
    if host.endswith("gofile.io"):
        return _gofile_resolve(url, user_agent, gofile_token)
    if host.endswith("mediafire.com"):
        return _mediafire_resolve(url, user_agent)
    if host.endswith("akirabox.com"):
        return _akirabox_resolve(url, user_agent)
    if host.endswith("vikingfile.com"):
        return _vikingfile_resolve(url, user_agent)
    if host.endswith("mega.nz"):
        return _mega_resolve(url, user_agent)
    return None


def describe(url: str) -> str:
    return hoster_name(url) or (urllib.parse.urlsplit(url).hostname or "")
