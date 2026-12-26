"""Téléchargement de vidéos et d'audio en streaming avec yt-dlp.

YouTube, Vimeo, Dailymotion, Twitch, TikTok, SoundCloud… tout ce que gère
yt-dlp. La qualité vidéo et le format audio (MP3, FLAC, M4A) viennent des
réglages. ffmpeg sert à la fusion, à la conversion MP4 et à l'extraction audio.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path
from typing import Callable

from . import net

Progress = Callable[[int, "int | None"], None]

# Sites vidéo / audio reconnus sans interrogation du réseau.
VIDEO_HOSTS = (
    "youtube.com", "youtu.be", "youtube-nocookie.com", "music.youtube.com",
    "vimeo.com", "dailymotion.com", "dai.ly", "twitch.tv", "clips.twitch.tv",
    "tiktok.com", "twitter.com", "x.com", "facebook.com", "fb.watch",
    "instagram.com", "reddit.com", "redd.it", "streamable.com", "rumble.com",
    "odysee.com", "bitchute.com", "bilibili.com", "nicovideo.jp", "soundcloud.com",
    "bandcamp.com", "mixcloud.com", "deezer.com", "twitter.com", "vk.com",
    "ok.ru", "rutube.ru", "archive.org", "pornhub.com", "xvideos.com", "xnxx.com",
    "audiomack.com", "ted.com", "imdb.com", "bbc.co.uk", "francetvinfo.fr",
    "arte.tv", "bfmtv.com", "cnews.fr", "tf1.fr", "m6.fr", "france.tv",
)

QUALITY_CHOICES = (
    ("best", "dl.video.quality.best"),
    ("2160", "dl.video.quality.2160"),
    ("1440", "dl.video.quality.1440"),
    ("1080", "dl.video.quality.1080"),
    ("720", "dl.video.quality.720"),
    ("480", "dl.video.quality.480"),
    ("360", "dl.video.quality.360"),
    ("audio", "dl.video.quality.audio"),
)

AUDIO_FORMATS = ("mp3", "flac", "m4a")


class VideoError(net.NetError):
    """Erreur yt-dlp, message lisible par l'utilisateur."""


def _module_available() -> bool:
    try:
        import yt_dlp  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def command() -> list[str] | None:
    """Commande yt-dlp : module Python si présent, sinon binaire du PATH."""
    if _module_available():
        return [sys.executable, "-m", "yt_dlp"]
    binary = shutil.which("yt-dlp")
    if binary:
        return [binary]
    return None


def available() -> bool:
    return command() is not None


def version() -> str:
    try:
        from yt_dlp.version import __version__  # type: ignore

        return str(__version__)
    except Exception:  # noqa: BLE001
        binary = shutil.which("yt-dlp")
        if not binary:
            return ""
        try:
            out = subprocess.run(
                [binary, "--version"], capture_output=True, text=True, timeout=8, check=False
            )
            return out.stdout.strip().splitlines()[-1] if out.stdout.strip() else ""
        except (OSError, subprocess.SubprocessError):
            return ""


def ffmpeg_args() -> list[str]:
    """Emplacement de ffmpeg pour yt-dlp (binaire du PATH ou dossier local)."""
    binary = shutil.which("ffmpeg")
    if binary:
        return ["--ffmpeg-location", binary]
    return []


def ffmpeg_available() -> bool:
    return bool(shutil.which("ffmpeg") or shutil.which("ffmpeg.exe"))


def is_video_url(url: str) -> bool:
    """Vrai si l'adresse appartient à un site géré par yt-dlp."""
    if not str(url).lower().startswith(("http://", "https://")):
        return False
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return False
    return any(host == suffix or host.endswith("." + suffix) for suffix in VIDEO_HOSTS)


def _format_args(quality: str, audio_format: str, convert_mp4: bool) -> list[str]:
    args: list[str] = []
    audio_only = quality == "audio"
    if audio_only:
        fmt = audio_format if audio_format in AUDIO_FORMATS else "mp3"
        args += ["-f", "ba/b", "-x", "--audio-format", fmt, "--audio-quality", "0"]
    else:
        if quality == "best":
            selector = "bv*+ba/b"
        else:
            height = "".join(ch for ch in str(quality) if ch.isdigit()) or "1080"
            selector = f"bv*[height<={height}]+ba/b[height<={height}]/b"
        args += ["-f", selector, "--merge-output-format", "mp4"]
        if convert_mp4:
            # Force la conversion ffmpeg quand les pistes ne sont pas déjà en MP4.
            args += ["--recode-video", "mp4"]
        else:
            args += ["--remux-video", "mp4"]
    args += ffmpeg_args()
    return args


def build_command(
    url: str,
    dest_dir: Path,
    *,
    quality: str = "best",
    audio_format: str = "mp3",
    convert_mp4: bool = True,
) -> list[str] | None:
    base = command()
    if base is None:
        return None
    args: list[str] = [
        *base,
        "--newline",
        "--no-playlist",
        "--no-colors",
        "--no-overwrites",
        "--progress",
        "--progress-template",
        "download:PS5DLDL %(progress.downloaded_bytes)s %(progress.total_bytes)s "
        "%(progress.total_bytes_estimate)s",
        "--print",
        "after_move:PS5DLFILE %(filepath)s",
        "-P",
        str(dest_dir),
        "-o",
        "%(title).150B.%(ext)s",
        *_format_args(quality, audio_format, convert_mp4),
        "--",
        url,
    ]
    return args


def _to_int(value: str) -> int | None:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    if number < 0:
        return None
    return number


def download(
    url: str,
    dest_dir: Path,
    *,
    quality: str = "best",
    audio_format: str = "mp3",
    convert_mp4: bool = True,
    progress: Progress | None = None,
    should_stop: threading.Event | None = None,
) -> Path:
    """Télécharge une vidéo ou un son avec yt-dlp ; renvoie le fichier créé."""
    args = build_command(
        url,
        Path(dest_dir),
        quality=quality,
        audio_format=audio_format,
        convert_mp4=convert_mp4,
    )
    if args is None:
        raise VideoError(
            "yt-dlp est requis pour les vidéos en streaming. "
            "Installe-le : sudo dnf install yt-dlp (ou pip install yt-dlp)"
        )
    if not ffmpeg_available() and (quality == "audio" or convert_mp4 or "+" in " ".join(args)):
        # yt-dlp échoue proprement sans ffmpeg ; on prévient avant de commencer.
        if quality == "audio":
            raise VideoError(
                "ffmpeg est requis pour extraire l'audio. Installe-le : sudo dnf install ffmpeg"
            )
    Path(dest_dir).mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            bufsize=1,
            start_new_session=(os.name != "nt"),
        )
    except OSError as exc:
        raise VideoError(str(exc)) from exc
    final_path = ""
    errors: list[str] = []
    try:
        assert proc.stdout is not None
        for raw in proc.stdout:
            line = raw.strip()
            if should_stop is not None and should_stop.is_set():
                _stop_process(proc)
                raise _StoppedByUser()
            if line.startswith("PS5DLDL "):
                parts = line.split()
                if len(parts) >= 4:
                    received = _to_int(parts[1]) or 0
                    total = _to_int(parts[2]) or _to_int(parts[3])
                    if progress is not None:
                        progress(received, total)
            elif line.startswith("PS5DLFILE "):
                final_path = line[len("PS5DLFILE "):].strip()
            elif line.startswith("ERROR:"):
                errors.append(line[len("ERROR:"):].strip())
            elif "ERROR:" in line and not line.startswith("["):
                errors.append(line.split("ERROR:", 1)[1].strip())
        code = proc.wait()
    except _StoppedByUser:
        raise
    except OSError as exc:
        _stop_process(proc)
        raise VideoError(str(exc)) from exc
    if should_stop is not None and should_stop.is_set():
        _stop_process(proc)
        raise _StoppedByUser()
    if code != 0:
        message = errors[-1] if errors else f"yt-dlp a échoué (code {code})"
        raise VideoError(message)
    if final_path and Path(final_path).is_file():
        size = Path(final_path).stat().st_size
        if progress is not None:
            progress(size, size)
        return Path(final_path)
    # Repli : plus gros fichier récent du dossier.
    best = None
    best_time = 0.0
    for entry in Path(dest_dir).iterdir():
        if entry.is_file() and entry.suffix != ".part":
            stamp = entry.stat().st_mtime
            if stamp >= best_time:
                best, best_time = entry, stamp
    if best is None:
        raise VideoError("yt-dlp : fichier de sortie introuvable")
    size = best.stat().st_size
    if progress is not None:
        progress(size, size)
    return best


class _StoppedByUser(Exception):
    """Arrêt demandé (pause ou annulation) pendant un téléchargement vidéo."""


def _stop_process(proc: subprocess.Popen) -> None:
    try:
        if os.name != "nt":
            os.killpg(os.getpgid(proc.pid), 15)
        else:
            proc.terminate()
    except OSError:
        try:
            proc.terminate()
        except OSError:
            pass
