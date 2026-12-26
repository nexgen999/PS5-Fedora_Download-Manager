"""Vérification et installation automatique des dépendances système.

La base utilise Python et GTK 4 du système (AppImage légère). Au lancement,
si un paquet manque, il est installé avec ``dnf`` après la demande de mot de
passe administrateur graphique (``pkexec``). L'utilisateur n'a rien à chercher.

Les outils des téléchargements (libtorrent, yt-dlp, ffmpeg, megatools) sont
installés de la même façon : à l'installation, après une mise à jour et au
lancement quand ils manquent. Un paquet absent des dépôts (ffmpeg sans RPM
Fusion) n'empêche pas l'application de démarrer.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from importlib import import_module
from typing import Callable

Log = Callable[[str], None]

# Paquets Fedora nécessaires à l'interface.
GUI_PACKAGES = ["python3-gobject", "gtk4", "libadwaita"]

# Paquets Fedora facultatifs mais installés automatiquement :
# (nom du paquet, module Python ou commande à trouver).
# Sur Fedora, les liaisons Python de libtorrent-rasterbar sont dans
# rb_libtorrent-python3 (le paquet « libtorrent » est un autre logiciel).
_RUNTIME_CHECKS = (
    ("rb_libtorrent-python3", ("module", "libtorrent")),
    ("yt-dlp", ("any", ("module", "yt_dlp"), ("bin", "yt-dlp"))),
    ("ffmpeg", ("bin", "ffmpeg")),
    ("megatools", ("bin", "megadl")),
)

# (module GIR, version, paquet Fedora).
_GIR_CHECKS = (("Gtk", "4.0", "gtk4"), ("Adw", "1", "libadwaita"))


def _has_module(name: str) -> bool:
    try:
        import_module(name)
        return True
    except Exception:  # noqa: BLE001 - module absent ou cassé
        return False


def _has(check: tuple) -> bool:
    kind = check[0]
    if kind == "module":
        return _has_module(check[1])
    if kind == "bin":
        return shutil.which(check[1]) is not None
    if kind == "any":
        return any(_has(option) for option in check[1:])
    return False


def missing_gui_packages() -> list[str]:
    """Liste des paquets Fedora manquants pour lancer l'interface."""
    if not _has_module("gi"):
        return list(GUI_PACKAGES)
    missing: list[str] = []
    for module, version, package in _GIR_CHECKS:
        try:
            import gi

            gi.require_version(module, version)
            import_module(f"gi.repository.{module}")
        except Exception:  # noqa: BLE001 - typelib absente
            missing.append(package)
    return missing


def missing_runtime_packages() -> list[str]:
    """Liste des paquets Fedora manquants pour les téléchargements."""
    return [package for package, check in _RUNTIME_CHECKS if not _has(check)]


# Script lancé une seule fois avec les droits admin : il installe d'abord
# tous les paquets ensemble, puis retente chaque paquet seul si le groupe a
# échoué (paquet absent des dépôts). Une seule demande de mot de passe.
_INSTALL_SCRIPT = (
    'dnf_bin="$1"; shift\n'
    'if "$dnf_bin" install -y "$@"; then exit 0; fi\n'
    'status=0\n'
    'for pkg in "$@"; do "$dnf_bin" install -y "$pkg" || status=1; done\n'
    'exit "$status"\n'
)


def install_packages(packages: list[str], log: Log | None = None) -> bool:
    """Installe des paquets Fedora avec dnf (et pkexec si besoin).

    Tout se fait en une seule commande : une seule demande de mot de passe,
    même si l'installation groupée échoue et que chaque paquet est retenté
    seul (le nouvel essai reste dans la même session administrateur).
    """
    say = log or print
    if not packages:
        return True
    dnf = shutil.which("dnf")
    if not dnf:
        say("dnf introuvable : installe à la main : sudo dnf install " + " ".join(packages))
        return False
    shell = shutil.which("sh") or "/bin/sh"
    command = [shell, "-c", _INSTALL_SCRIPT, "ps5dl", dnf, *packages]
    if os.geteuid() != 0:
        pkexec = shutil.which("pkexec")
        if not pkexec:
            say("Mot de passe admin requis : lance sudo dnf install " + " ".join(packages))
            return False
        command = [pkexec, *command]
    say("Installation des dépendances : " + " ".join(packages))
    try:
        result = subprocess.run(command, check=False)
    except OSError as exc:
        say(f"Échec de l'installation : {exc}")
        return False
    if result.returncode != 0:
        say("Installation incomplète (mot de passe refusé ou paquet indisponible).")
        return False
    return True


def ensure_gui_dependencies(log: Log | None = None) -> tuple[bool, list[str]]:
    """Vérifie les dépendances de l'interface, les installe si besoin."""
    say = log or print
    missing = missing_gui_packages()
    if not missing:
        return True, []
    say("Paquets manquants : " + ", ".join(missing))
    install_packages(missing, say)
    remaining = missing_gui_packages()
    return (not remaining), remaining


def _pip_libtorrent(log: Log) -> bool:
    """Dernier recours pour libtorrent : roue PyPI dans le dossier de l'utilisateur.

    Sans mot de passe admin. Utile si le paquet Fedora n'existe pas pour la
    version de Python de la distribution (ou si le nom du paquet change).
    """
    python = sys.executable or shutil.which("python3")
    if not python:
        return False
    for extra in (["--break-system-packages"], []):
        command = [python, "-m", "pip", "install", "--user", "--quiet", *extra, "libtorrent"]
        log("Essai de libtorrent depuis PyPI (pip --user)…")
        try:
            result = subprocess.run(command, check=False, capture_output=True, text=True)
        except OSError as exc:
            log(f"pip indisponible : {exc}")
            return False
        if result.returncode == 0:
            return True
        error = (result.stderr or "").lower()
        if "no such option" not in error and "unknown option" not in error:
            break
    return False


def ensure_runtime_dependencies(log: Log | None = None) -> tuple[bool, list[str]]:
    """Installe les outils des téléchargements (libtorrent, yt-dlp, ffmpeg…)."""
    say = log or print
    missing = missing_runtime_packages()
    if not missing:
        return True, []
    say("Outils manquants : " + ", ".join(missing))
    install_packages(missing, say)
    remaining = missing_runtime_packages()
    if "rb_libtorrent-python3" in remaining and _pip_libtorrent(say):
        remaining = missing_runtime_packages()
    if remaining:
        say(
            "Outils encore manquants : "
            + ", ".join(remaining)
            + " (sudo dnf install "
            + " ".join(remaining)
            + ")"
        )
    return (not remaining), remaining


def ensure_all_dependencies(log: Log | None = None) -> tuple[bool, list[str], list[str]]:
    """Installe tout d'un coup : interface et outils, en une seule commande dnf.

    Une seule demande de mot de passe pour l'ensemble des paquets manquants.
    Renvoie (interface ok, manquants GUI, manquants outils).
    """
    say = log or print
    gui_missing = missing_gui_packages()
    runtime_missing = missing_runtime_packages()
    packages = list(gui_missing)
    for package in runtime_missing:
        if package not in packages:
            packages.append(package)
    if packages:
        if gui_missing:
            say("Paquets manquants : " + ", ".join(gui_missing))
        if runtime_missing:
            say("Outils manquants : " + ", ".join(runtime_missing))
        install_packages(packages, say)
    gui_left = missing_gui_packages()
    runtime_left = missing_runtime_packages()
    if "rb_libtorrent-python3" in runtime_left and _pip_libtorrent(say):
        runtime_left = missing_runtime_packages()
    if runtime_left:
        say(
            "Outils encore manquants : "
            + ", ".join(runtime_left)
            + " (sudo dnf install "
            + " ".join(runtime_left)
            + ")"
        )
    return (not gui_left), gui_left, runtime_left


def show_error(title: str, message: str) -> None:
    """Boîte d'erreur simple (zenity / kdialog), sinon message dans le terminal."""
    for command in (
        ["zenity", "--error", f"--title={title}", f"--text={message}"],
        ["kdialog", "--title", title, "--error", message],
    ):
        if shutil.which(command[0]):
            try:
                subprocess.run(command, check=False)
                return
            except OSError:
                continue
    print(f"{title} : {message}")
