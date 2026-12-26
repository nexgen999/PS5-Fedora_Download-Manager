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
from importlib import import_module
from typing import Callable

Log = Callable[[str], None]

# Paquets Fedora nécessaires à l'interface.
GUI_PACKAGES = ["python3-gobject", "gtk4", "libadwaita"]

# Paquets Fedora facultatifs mais installés automatiquement :
# (nom du paquet, module Python ou commande à trouver).
_RUNTIME_CHECKS = (
    ("python3-libtorrent", ("module", "libtorrent")),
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


def install_packages(packages: list[str], log: Log | None = None) -> bool:
    """Installe des paquets Fedora avec dnf (et pkexec si besoin).

    Si l'installation groupée échoue (un paquet absent des dépôts), chaque
    paquet est retenté seul pour que les autres soient installés quand même.
    """
    say = log or print
    if not packages:
        return True
    dnf = shutil.which("dnf")
    if not dnf:
        say("dnf introuvable : installe à la main : sudo dnf install " + " ".join(packages))
        return False
    base = [dnf, "install", "-y"]
    if os.geteuid() != 0:
        pkexec = shutil.which("pkexec")
        if not pkexec:
            say("Mot de passe admin requis : lance sudo dnf install " + " ".join(packages))
            return False
        base = [pkexec, *base]

    def _run(names: list[str]) -> bool:
        say("Installation des dépendances : " + " ".join(names))
        try:
            result = subprocess.run([*base, *names], check=False)
        except OSError as exc:
            say(f"Échec de l'installation : {exc}")
            return False
        return result.returncode == 0

    if _run(packages):
        return True
    if len(packages) == 1:
        return False
    ok = True
    for package in packages:
        if not _run([package]):
            ok = False
    return ok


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


def ensure_runtime_dependencies(log: Log | None = None) -> tuple[bool, list[str]]:
    """Installe les outils des téléchargements (libtorrent, yt-dlp, ffmpeg…)."""
    say = log or print
    missing = missing_runtime_packages()
    if not missing:
        return True, []
    say("Outils manquants : " + ", ".join(missing))
    install_packages(missing, say)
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
    """Installe tout : interface puis outils. Renvoie (interface ok, manquants GUI, manquants outils)."""
    _gui_ok, gui_missing = ensure_gui_dependencies(log)
    _rt_ok, runtime_missing = ensure_runtime_dependencies(log)
    return (not gui_missing), gui_missing, runtime_missing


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
