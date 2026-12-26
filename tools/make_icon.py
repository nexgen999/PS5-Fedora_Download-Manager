#!/usr/bin/env python3
"""Génère l'icône de PS5 Fedora - Download Manager (SVG + PNG 48 → 512).

Dessin géométrique aux couleurs PS5 Fedora : flèche de téléchargement vers le
bas au-dessus d'une barre. Pillow est requis pour les PNG.
Usage : python3 tools/make_icon.py
"""

from __future__ import annotations

from pathlib import Path

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent
SLUG = "ps5-download-manager"
ICONS = ROOT / "app" / "icons"
SIZES = (48, 64, 128, 256, 512)
MASTER = 1024

COLOR_A = (37, 99, 235)
COLOR_B = (124, 58, 237)

SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#2563eb"/>
      <stop offset="1" stop-color="#7c3aed"/>
    </linearGradient>
  </defs>
  <rect x="0" y="0" width="512" height="512" rx="112" fill="url(#bg)"/>
  <rect x="226" y="90" width="60" height="170" rx="24" fill="#ffffff"/>
  <polygon points="256,380 135,230 377,230" fill="#ffffff"/>
  <rect x="100" y="395" width="312" height="34" rx="17" fill="#dbe4ff"/>
</svg>
"""


def _draw_master() -> "Image.Image":
    img = Image.new("RGBA", (MASTER, MASTER), (0, 0, 0, 0))
    gradient = Image.new("RGBA", (MASTER, MASTER))
    pixels = gradient.load()
    for y in range(MASTER):
        for x in range(MASTER):
            t = (x + y) / (2 * MASTER)
            pixels[x, y] = (
                int(COLOR_A[0] + (COLOR_B[0] - COLOR_A[0]) * t),
                int(COLOR_A[1] + (COLOR_B[1] - COLOR_A[1]) * t),
                int(COLOR_A[2] + (COLOR_B[2] - COLOR_A[2]) * t),
                255,
            )
    mask = Image.new("L", (MASTER, MASTER), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, MASTER - 1, MASTER - 1), radius=int(MASTER * 0.22), fill=255
    )
    img.paste(gradient, (0, 0), mask)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((452, 180, 572, 520), radius=48, fill=(255, 255, 255, 255))
    draw.polygon([(512, 760), (270, 460), (754, 460)], fill=(255, 255, 255, 255))
    draw.rounded_rectangle((200, 790, 824, 858), radius=34, fill=(219, 228, 255, 255))
    return img


def main() -> int:
    ICONS.mkdir(parents=True, exist_ok=True)
    (ICONS / f"{SLUG}.svg").write_text(SVG, encoding="utf-8")
    if Image is None:
        print("Pillow absent : seul le SVG a été écrit.")
        return 0
    master = _draw_master()
    for size in SIZES:
        folder = ICONS / str(size)
        folder.mkdir(parents=True, exist_ok=True)
        master.resize((size, size), Image.LANCZOS).save(folder / f"{SLUG}.png")
    master.resize((512, 512), Image.LANCZOS).save(ICONS / f"{SLUG}.png")
    master.resize((256, 256), Image.LANCZOS).save(ROOT / "app" / "web" / "icon.png")
    print("Icônes écrites dans", ICONS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
