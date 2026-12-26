"""Démarrage : options de ligne de commande (sans GTK) puis lancement de l'interface."""

from __future__ import annotations

import argparse
import os
import sys

from . import deps, i18n, paths

_BILINGUAL_DEP_ERROR = (
    "Des paquets manquent pour démarrer l'application / Packages are missing to start the app:\n"
    "{packages}\n\n"
    "Installe-les avec : sudo dnf install {packages}"
)


def _print_version() -> int:
    print(paths.APP_VERSION)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog=paths.APP_SLUG,
        description="PS5 Fedora - Download Manager : gestionnaire de téléchargements.",
    )
    parser.add_argument("--version", action="store_true", help="affiche la version et quitte")
    parser.add_argument("--page", default=os.environ.get("PS5DL_PAGE", ""), help="page à ouvrir")
    parser.add_argument(
        "--install-deps",
        action="store_true",
        help=(
            "installe les dépendances manquantes (GTK 4, Libadwaita, PyGObject, "
            "libtorrent, yt-dlp, ffmpeg, megatools) et quitte"
        ),
    )
    parser.add_argument(
        "--deps",
        action="store_true",
        help="affiche les dépendances et outils manquants et quitte",
    )
    args, remaining = parser.parse_known_args(argv)

    if args.version:
        return _print_version()

    if args.deps:
        missing = deps.missing_gui_packages() + deps.missing_runtime_packages()
        print(", ".join(missing) if missing else "ok")
        return 1 if missing else 0

    if args.install_deps:
        ok, gui_missing, runtime_missing = deps.ensure_all_dependencies(log=print)
        if gui_missing:
            print("Paquets encore manquants : " + ", ".join(gui_missing), file=sys.stderr)
        if runtime_missing:
            print("Outils encore manquants : " + ", ".join(runtime_missing), file=sys.stderr)
        return 0 if ok and not runtime_missing else 1

    if os.environ.get("PS5DL_SKIP_DEPS") != "1":
        # Interface et outils des téléchargements : tout est installé en une
        # seule commande dnf, donc une seule demande de mot de passe.
        # Un outil qui échoue (ffmpeg sans RPM Fusion, pas de pkexec) ne
        # bloque pas l'application.
        try:
            ok, remaining_packages, runtime_missing = deps.ensure_all_dependencies()
        except Exception as exc:  # noqa: BLE001
            print("Dépendances : " + str(exc), file=sys.stderr)
            remaining_packages = deps.missing_gui_packages()
            ok = not remaining_packages
            runtime_missing = []
        if not ok:
            names = " ".join(remaining_packages)
            deps.show_error(
                paths.APP_NAME,
                _BILINGUAL_DEP_ERROR.format(packages=names),
            )
            return 1
        if runtime_missing:
            print(
                "Outils de téléchargement encore manquants : " + ", ".join(runtime_missing),
                file=sys.stderr,
            )

    try:
        from . import app as gui_app
    except Exception as exc:  # noqa: BLE001 - interface indisponible
        deps.show_error(
            paths.APP_NAME,
            "Impossible de démarrer l'interface / Cannot start the interface:\n" + str(exc),
        )
        return 1
    return gui_app.main(args.page or None, remaining)


if __name__ == "__main__":
    raise SystemExit(main())
