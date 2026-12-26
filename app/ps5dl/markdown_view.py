"""Rendu Markdown pour GTK : titres, listes, tableaux, code, liens et images.

Le README d'un dépôt est converti en widgets GTK natifs (pas de navigateur).
Les images (badges, captures) sont téléchargées en arrière-plan puis affichées
avec Gtk.Picture ; un texte de remplacement est montré si l'image échoue.
"""

from __future__ import annotations

import hashlib
import html as html_mod
import re
import threading
import urllib.parse
import urllib.request
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from . import net, paths  # noqa: E402

MAX_IMAGE_BYTES = 6 * 1024 * 1024
MAX_IMAGE_WIDTH = 900
ROW_MAX_WIDTH = 840
_IMAGE_CACHE: dict[str, str] = {}
_IMAGE_LOCK = threading.Lock()


# --------------------------------------------------------------------- outils
def _resolve(url: str, base: str, page_url: str) -> str:
    u = html_mod.unescape(str(url or "")).strip()
    if not u:
        return ""
    if u.startswith("#"):
        return (page_url or base or "") + u
    if re.match(r"^(https?:|mailto:|data:image/)", u, re.I):
        return u
    if u.startswith("//"):
        return "https:" + u
    if base:
        try:
            return urllib.parse.urljoin(base, u)
        except Exception:  # noqa: BLE001
            return u
    return u


def _esc(text: str) -> str:
    return html_mod.escape(str(text or ""), quote=False)


# ---------------------------------------------------------------- inline
def _inline(source: str, ctx: dict) -> tuple[str, list[dict]]:
    """Markdown en ligne -> balisage Pango + liste d'images."""
    stash: list[str] = []
    images: list[dict] = []

    def keep(fragment: str) -> str:
        stash.append(fragment)
        return f"\x00{len(stash) - 1}\x00"

    def add_image(alt: str, src: str, link: str = "", width: int | None = None, height: int | None = None) -> None:
        item = {
            "alt": html_mod.unescape(alt or ""),
            "url": _resolve(src, ctx.get("raw_base", ""), ctx.get("page_url", "")),
            "link": _resolve(link, ctx.get("web_base", ""), ctx.get("page_url", "")) if link else "",
        }
        if width:
            item["width"] = int(width)
        if height:
            item["height"] = int(height)
        images.append(item)

    def dim(tag: str, name: str) -> int | None:
        m = re.search(rf"\b{name}\s*=\s*[\"'](\d+)(?:px)?[\"']", tag, re.I) or re.search(
            rf"\b{name}\s*=\s*(\d+)(?=[\s>/])", tag, re.I
        )
        if not m:
            return None
        value = int(m.group(1))
        return value if 0 < value <= 4000 else None

    # Les retours à la ligne du Markdown sont des espaces (sauf <br>).
    s = str(source or "").replace("\r", "").replace("\n", " ")
    # code en ligne
    s = re.sub(r"`([^`]+)`", lambda m: keep(f"<tt>{_esc(m.group(1))}</tt>"), s)
    # image Markdown dans un lien Markdown : [![alt](img)](lien)
    s = re.sub(
        r"\[!\[([^\]]*)\]\(\s*([^\s)]+)(?:\s+\"[^\"]*\")?\s*\)\]\(\s*([^\s)]+)(?:\s+\"[^\"]*\")?\s*\)",
        lambda m: (add_image(m.group(1), m.group(2), m.group(3)), keep(""))[1],
        s,
    )
    # image Markdown
    s = re.sub(
        r"!\[([^\]]*)\]\(\s*([^\s)]+)(?:\s+\"[^\"]*\")?\s*\)",
        lambda m: (add_image(m.group(1), m.group(2)), keep(""))[1],
        s,
    )
    # image HTML dans un lien HTML : <a href="…"><img src="…"></a>
    def linked_html_img(m: re.Match) -> str:
        tag = m.group(2)
        src = re.search(r"\bsrc\s*=\s*[\"']([^\"']*)[\"']", tag, re.I) or re.search(
            r"\bsrc\s*=\s*([^\s>]+)", tag, re.I
        )
        if not src:
            return ""
        alt = re.search(r"\balt\s*=\s*[\"']([^\"']*)[\"']", tag, re.I)
        add_image(alt.group(1) if alt else "", src.group(1), m.group(1), dim(tag, "width"), dim(tag, "height"))
        return keep("")

    s = re.sub(
        r"<a\b[^>]*\bhref\s*=\s*[\"']([^\"']*)[\"'][^>]*>\s*(<img\b[^>]*>)\s*</a\s*>",
        linked_html_img,
        s,
        flags=re.I,
    )
    # ancres HTML : simples liens
    def anchor_open(m: re.Match) -> str:
        url = _resolve(m.group(1), ctx.get("web_base", ""), ctx.get("page_url", ""))
        return keep(f'<a href="{html_mod.escape(url, quote=True)}">')

    s = re.sub(r"<a\b[^>]*\bhref\s*=\s*[\"']([^\"']*)[\"'][^>]*>", anchor_open, s, flags=re.I)
    s = re.sub(r"</a\s*>", lambda _m: keep("</a>"), s, flags=re.I)
    # image HTML seule
    def html_img(m: re.Match) -> str:
        tag = m.group(0)
        src = re.search(r"\bsrc\s*=\s*[\"']([^\"']*)[\"']", tag, re.I) or re.search(
            r"\bsrc\s*=\s*([^\s>]+)", tag, re.I
        )
        if not src:
            return ""
        alt = re.search(r"\balt\s*=\s*[\"']([^\"']*)[\"']", tag, re.I)
        add_image(alt.group(1) if alt else "", src.group(1), "", dim(tag, "width"), dim(tag, "height"))
        return keep("")

    s = re.sub(r"<img\b[^>]*>", html_img, s, flags=re.I)
    # balises HTML simples
    tag_map = {
        "strong": "b",
        "b": "b",
        "em": "i",
        "i": "i",
        "code": "tt",
        "del": "s",
        "s": "s",
        "strike": "s",
        "sub": "sub",
        "sup": "sup",
        "u": "u",
        "mark": "span",
        "kbd": "tt",
    }
    s = re.sub(
        r"<(\/?)(strong|b|em|i|code|del|s|strike|sub|sup|u|mark|kbd)\b[^>]*>",
        lambda m: keep(f"<{m.group(1)}{tag_map[m.group(2).lower()]}>"),
        s,
        flags=re.I,
    )
    s = re.sub(r"<br\s*/?>", lambda _m: keep("\n"), s, flags=re.I)
    s = re.sub(r"<summary\b[^>]*>", lambda _m: keep("<b>"), s, flags=re.I)
    s = re.sub(r"</summary\s*>", lambda _m: keep("</b>"), s, flags=re.I)
    s = re.sub(
        r"</?(?:p|div|center|details|picture|source|figure|figcaption|span|h[1-6])\b[^>]*>",
        "",
        s,
        flags=re.I,
    )
    # liens Markdown
    s = re.sub(
        r"\[([^\]]+)\]\(\s*([^\s)]+)(?:\s+\"[^\"]*\")?\s*\)",
        lambda m: keep(
            f'<a href="{html_mod.escape(_resolve(m.group(2), ctx.get("web_base", ""), ctx.get("page_url", "")), quote=True)}">'
            f"{_emphasis(_esc(m.group(1)))}</a>"
        ),
        s,
    )
    # liens automatiques <https://…>
    s = re.sub(
        r"<(https?://[^>\s]+)>",
        lambda m: keep(
            f'<a href="{html_mod.escape(m.group(1), quote=True)}">{_esc(m.group(1))}</a>'
        ),
        s,
        flags=re.I,
    )
    # entités HTML
    s = html_mod.unescape(s)
    # emphase Markdown sur le texte échappé
    s = _emphasis(_esc(s))
    # Restauration en boucle : un lien peut contenir du code (lui-même stocké).
    restored = s
    for _round in range(12):
        updated = re.sub(
            r"\x00(\d+)\x00",
            lambda m: stash[int(m.group(1))] if int(m.group(1)) < len(stash) else "",
            restored,
        )
        if updated == restored:
            break
        restored = updated
    # ancres vides (image seule dans un lien) : inutiles pour Pango
    restored = re.sub(r'<a href="[^"]*"></a>', "", restored)
    return restored, images


def _emphasis(text: str) -> str:
    s = text
    s = re.sub(r"\*\*\*([^*\n]+)\*\*\*", r"<b><i>\1</i></b>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"__([^_]+)__", r"<b>\1</b>", s)
    s = re.sub(r"(^|[\s(])\*([^*\n]+)\*", r"\1<i>\2</i>", s)
    s = re.sub(r"(^|[\s(])_([^_\n]+)_(?=[\s).,!?:;]|$)", r"\1<i>\2</i>", s)
    s = re.sub(r"~~([^~]+)~~", r"<s>\1</s>", s)
    return s


# ---------------------------------------------------------------- blocs
def _split_row(line: str) -> list[str]:
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def _is_table_sep(line: str) -> bool:
    return bool(re.match(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", line))


def parse_blocks(source: str) -> list[tuple]:
    """Découpe un Markdown en blocs simples (titres, paragraphes, listes…)."""
    lines = str(source or "").replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ").split("\n")
    blocks: list[tuple] = []
    para: list[str] = []
    para_center = False

    def flush() -> None:
        nonlocal para, para_center
        if not para:
            return
        raw = "\n".join(para)
        centered = para_center or bool(re.search(r"align\s*=\s*[\"']?center", raw, re.I))
        para = []
        para_center = False
        # Une ligne sans texte mais avec image/balise reste utile au rendu.
        if raw.strip():
            blocks.append(("para", raw, centered))

    i = 0
    while i < len(lines):
        line = lines[i]
        if re.match(r"^\s*```", line):
            flush()
            code: list[str] = []
            i += 1
            while i < len(lines) and not re.match(r"^\s*```\s*$", lines[i]):
                code.append(lines[i])
                i += 1
            i += 1
            blocks.append(("code", "\n".join(code)))
            continue
        if not line.strip():
            flush()
            i += 1
            continue
        heading = re.match(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if heading:
            flush()
            blocks.append(("heading", len(heading.group(1)), heading.group(2)))
            i += 1
            continue
        if re.match(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$", line):
            flush()
            blocks.append(("hr",))
            i += 1
            continue
        if para and re.match(r"^\s{0,3}(=+|-+)\s*$", line):
            raw_head = " ".join(para)
            para = []
            para_center = False
            level = 1 if line.strip().startswith("=") else 2
            blocks.append(("heading", level, raw_head))
            i += 1
            continue
        if "|" in line and i + 1 < len(lines) and _is_table_sep(lines[i + 1]):
            flush()
            headers = _split_row(line)
            i += 2
            rows: list[list[str]] = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_split_row(lines[i]))
                i += 1
            blocks.append(("table", headers, rows))
            continue
        if re.match(r"^\s{0,3}>\s?", line):
            flush()
            quoted: list[str] = []
            while i < len(lines) and re.match(r"^\s{0,3}>\s?", lines[i]):
                quoted.append(re.sub(r"^\s{0,3}>\s?", "", lines[i]))
                i += 1
            blocks.append(("quote", parse_blocks("\n".join(quoted))))
            continue
        item = re.match(r"^(\s{0,3})([-*+]|\d+[.)])\s+(.*)$", line)
        if item:
            flush()
            ordered = bool(re.search(r"\d", item.group(2)))
            items: list[str] = []
            while i < len(lines):
                m = re.match(r"^(\s{0,3})([-*+]|\d+[.)])\s+(.*)$", lines[i])
                if m:
                    items.append(m.group(3))
                    i += 1
                    continue
                if lines[i].strip() and re.match(r"^\s{2,}\S", lines[i]) and items:
                    items[-1] += " " + lines[i].strip()
                    i += 1
                    continue
                break
            blocks.append(("list", ordered, items))
            continue
        if re.search(r"align\s*=\s*[\"']?center", line, re.I):
            para_center = True
        cleaned = re.sub(r"</?(?:p|div|center)\b[^>]*>", "", line, flags=re.I)
        cleaned = re.sub(r"</?summary\b[^>]*>", "", cleaned, flags=re.I)
        if cleaned.strip():
            para.append(cleaned)
        i += 1
    flush()
    return blocks


# ---------------------------------------------------------------- images
def _cache_path(url: str) -> Path:
    digest = hashlib.sha1(url.encode("utf-8", "replace")).hexdigest()[:24]
    ext = Path(urllib.parse.urlsplit(url).path).suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"):
        ext = ".img"
    folder = paths.CACHE_HOME / "readme-img"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return folder / (digest + ext)


def _fetch_image(url: str) -> str:
    """Télécharge une image (cache disque). Renvoie un chemin ou une chaîne vide."""
    with _IMAGE_LOCK:
        known = _IMAGE_CACHE.get(url)
    if known is not None:
        return known
    target = _cache_path(url)
    if target.is_file() and target.stat().st_size > 0:
        with _IMAGE_LOCK:
            _IMAGE_CACHE[url] = str(target)
        return str(target)
    result = ""
    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": net.BROWSER_UA,
                "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            ctype = str(response.headers.get("Content-Type") or "").lower()
            data = response.read(MAX_IMAGE_BYTES + 1)
        if data and len(data) <= MAX_IMAGE_BYTES and (ctype.startswith("image/") or not ctype):
            suffix = ".svg" if "svg" in ctype else target.suffix
            final = target.with_suffix(suffix) if suffix != target.suffix else target
            final.write_bytes(data)
            result = str(final)
    except Exception:  # noqa: BLE001
        result = ""
    with _IMAGE_LOCK:
        _IMAGE_CACHE[url] = result
    return result


def _texture_size(path: str) -> tuple[int, int] | None:
    try:
        texture = Gdk.Texture.new_from_filename(path)
        return int(texture.get_width()), int(texture.get_height())
    except Exception:  # noqa: BLE001
        return None


def _image_item(img: dict, ctx: dict) -> tuple[Gtk.Widget, int | None]:
    """Widget d'une image (ou texte de remplacement) + largeur connue."""
    alt = str(img.get("alt") or "image")
    link = str(img.get("link") or "")
    url = str(img.get("url") or "")
    opener = ctx.get("open_uri")

    def wire(widget: Gtk.Widget) -> Gtk.Widget:
        if link and opener is not None:
            try:
                gesture = Gtk.GestureClick(button=1)
                gesture.connect("pressed", lambda *_a, u=link: opener(u))
                widget.add_controller(gesture)
                widget.add_css_class("md-img-link")
                widget.set_tooltip_text(link)
            except Exception:  # noqa: BLE001
                pass
        return widget

    def placeholder(text: str) -> Gtk.Widget:
        label = Gtk.Label(label=text, wrap=True)
        label.add_css_class("md-img-alt")
        label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_max_width_chars(40)
        label.set_valign(Gtk.Align.CENTER)
        return wire(label)

    if not url.startswith(("http://", "https://")) or not ctx.get("fetch_images", True):
        return placeholder(f"🖼 {alt}"), None

    with _IMAGE_LOCK:
        known = _IMAGE_CACHE.get(url)
    if known is None:
        target = _cache_path(url)
        known = str(target) if target.is_file() and target.stat().st_size > 0 else None
        if known is None:
            # Téléchargement en arrière-plan ; la page est reconstruite ensuite
            # avec les dimensions réelles (pas de widget remplacé à chaud).
            def worker(u: str = url) -> None:
                _fetch_image(u)
                callback = ctx.get("on_image_loaded")
                if callback is not None:
                    try:
                        GLib.idle_add(lambda cb=callback: (cb(), False)[1])
                    except Exception:  # noqa: BLE001
                        pass

            threading.Thread(target=worker, daemon=True).start()
            return placeholder(f"🖼 {alt}…"), 190
        with _IMAGE_LOCK:
            _IMAGE_CACHE[url] = known
    if not known:
        return placeholder(f"🖼 {alt} (image non chargée)"), None
    if known.lower().endswith(".svg"):
        # Gtk.Picture dessine mal le texte des textures SVG (texte décalé/coupé
        # avec le rendu cairo). On rasterise le SVG une fois en PNG de même taille.
        png = known[:-4] + ".png"
        try:
            src = Path(known)
            dst = Path(png)
            if not dst.is_file() or dst.stat().st_size == 0 or dst.stat().st_mtime < src.stat().st_mtime:
                Gdk.Texture.new_from_filename(known).save_to_png(png)
            if dst.is_file() and dst.stat().st_size > 0:
                known = png
        except Exception:  # noqa: BLE001
            pass
    size = _texture_size(known)
    if not size:
        return placeholder(f"🖼 {alt} (image non chargée)"), None
    nat_w, nat_h = size
    width, height = nat_w, nat_h
    req_w = img.get("width")
    req_h = img.get("height")
    limit = MAX_IMAGE_WIDTH
    ctx_max = int(ctx.get("image_max_width") or 0)
    if ctx_max > 0:
        limit = min(limit, ctx_max)
    if req_w and req_h:
        width = min(int(req_w), limit)
        height = max(1, round(nat_h * width / nat_w))
        if height > int(req_h):
            height = int(req_h)
            width = max(1, round(nat_w * height / nat_h))
    elif req_w:
        width = min(int(req_w), limit)
        height = max(1, round(nat_h * width / nat_w))
    elif req_h:
        height = int(req_h)
        width = max(1, round(nat_w * height / nat_h))
        if width > limit:
            width = limit
            height = max(1, round(nat_h * width / nat_w))
    elif width > limit:
        height = max(1, round(nat_h * limit / nat_w))
        width = limit
    if (width, height) != (nat_w, nat_h):
        # Réduit l'image à la taille demandée pour que la grille ne soit pas
        # élargie par la taille naturelle (grandes captures, icônes).
        try:
            resized = Path(known).with_name(f"{Path(known).stem}-{width}x{height}.png")
            if not resized.is_file() or resized.stat().st_size == 0:
                import gi as _gi

                _gi.require_version("GdkPixbuf", "2.0")
                from gi.repository import GdkPixbuf  # noqa: PLC0415

                pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(known, width, height, True)
                pix.savev(str(resized), "png", [], [])
            if resized.is_file() and resized.stat().st_size > 0:
                known = str(resized)
        except Exception:  # noqa: BLE001
            pass
    try:
        pic = Gtk.Picture.new_for_filename(known)
        pic.set_content_fit(Gtk.ContentFit.CONTAIN)
        pic.set_can_shrink(True)
        pic.set_size_request(width, height)
        pic.set_halign(Gtk.Align.CENTER)
        pic.set_valign(Gtk.Align.CENTER)
        pic.set_tooltip_text(link or alt or "")
        pic.add_css_class("md-pic")
        return wire(pic), width
    except Exception:  # noqa: BLE001
        return placeholder(f"🖼 {alt} (image non chargée)"), None


def _images_box(images: list[dict], ctx: dict, center: bool) -> Gtk.Widget:
    """Range les images en lignes de largeur raisonnable (badges côte à côte)."""
    items = [_image_item(img, ctx) for img in images]
    rows: list[list[Gtk.Widget]] = []
    row: list[Gtk.Widget] = []
    row_width = 0
    for widget, width in items:
        estimate = width if width else 170
        if row and row_width + 8 + estimate > ROW_MAX_WIDTH:
            rows.append(row)
            row = []
            row_width = 0
        row.append(widget)
        row_width += (8 if row_width else 0) + estimate
    if row:
        rows.append(row)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.add_css_class("md-images")
    box.set_halign(Gtk.Align.CENTER if center else Gtk.Align.START)
    for line in rows:
        holder = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        holder.set_valign(Gtk.Align.START)
        for widget in line:
            holder.append(widget)
        box.append(holder)
    return box


# ---------------------------------------------------------------- rendu
def _make_label(markup: str, ctx: dict, css: tuple[str, ...] = (), center: bool = False) -> Gtk.Widget:
    label = Gtk.Label(label=markup, use_markup=True, xalign=0, wrap=True)
    label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_selectable(True)
    label.set_focusable(False)
    label.set_hexpand(True)
    label.set_halign(Gtk.Align.FILL)
    label.set_justify(Gtk.Justification.CENTER if center else Gtk.Justification.LEFT)
    for name in ("md-body", *css):
        label.add_css_class(name)
    opener = ctx.get("open_uri")

    def on_activate(_label, uri: str) -> bool:
        if opener is not None:
            try:
                opener(str(uri))
            except Exception:  # noqa: BLE001
                pass
        return True

    try:
        label.connect("activate-link", on_activate)
    except Exception:  # noqa: BLE001
        pass
    return label


def _para_widgets(text: str, ctx: dict, center: bool) -> list[Gtk.Widget]:
    markup, images = _inline(text, ctx)
    widgets: list[Gtk.Widget] = []
    if images:
        widgets.append(_images_box(images, ctx, center))
    visible = re.sub(r"<[^>]+>", "", markup).replace("\x00", "").replace("\xa0", " ").strip()
    if visible:
        lbl = _make_label(markup.strip(), ctx, center=center)
        lbl.set_halign(Gtk.Align.FILL)
        widgets.append(lbl)
    return widgets


def _block_widgets(block: tuple, ctx: dict) -> list[Gtk.Widget]:
    kind = block[0]
    if kind == "heading":
        level = int(block[1])
        markup, _images = _inline(block[2], ctx)
        return [_make_label(markup, ctx, css=("md-heading", f"md-h{level}"))]
    if kind == "para":
        return _para_widgets(block[1], ctx, bool(block[2]))
    if kind == "code":
        label = Gtk.Label(label=block[1], xalign=0, wrap=True)
        label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_selectable(True)
        label.set_hexpand(True)
        label.set_halign(Gtk.Align.FILL)
        label.add_css_class("md-code")
        return [label]
    if kind == "hr":
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.add_css_class("md-hr")
        return [sep]
    if kind == "quote":
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.add_css_class("md-quote")
        box.set_hexpand(True)
        box.set_halign(Gtk.Align.FILL)
        for child in block[1]:
            for widget in _block_widgets(child, ctx):
                box.append(widget)
        return [box]
    if kind == "list":
        ordered = bool(block[1])
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.add_css_class("md-list")
        for index, item in enumerate(block[2], start=1):
            markup, images = _inline(item, ctx)
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            bullet = Gtk.Label(label=f"{index}." if ordered else "•", xalign=0)
            bullet.set_valign(Gtk.Align.START)
            bullet.add_css_class("md-bullet")
            row.append(bullet)
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            content.set_hexpand(True)
            if images:
                content.append(_images_box(images, ctx, False))
            if re.sub(r"<[^>]+>", "", markup).strip():
                lbl = _make_label(markup.strip(), ctx)
                lbl.set_hexpand(True)
                lbl.set_halign(Gtk.Align.FILL)
                content.append(lbl)
            row.append(content)
            box.append(row)
        return [box]
    if kind == "table":
        headers, rows = block[1], block[2]
        grid = Gtk.Grid(column_spacing=12, row_spacing=6)
        grid.add_css_class("md-table")
        for col, title in enumerate(headers):
            markup, _images = _inline(title, ctx)
            cell = _make_label(markup, ctx, css=("md-th",))
            cell.set_hexpand(True)
            cell.set_size_request(120, -1)
            grid.attach(cell, col, 0, 1, 1)
        for row_idx, row in enumerate(rows, start=1):
            for col in range(len(headers)):
                raw = row[col] if col < len(row) else ""
                has_img = "![" in raw or "<img" in raw.lower()
                cell_ctx = dict(ctx, image_max_width=500) if has_img else ctx
                markup, images = _inline(raw, cell_ctx)
                if images:
                    holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                    holder.set_hexpand(True)
                    holder.add_css_class("md-td")
                    holder.append(_images_box(images, cell_ctx, False))
                    visible = re.sub(r"<[^>]+>", "", markup).replace("\x00", "").replace("\xa0", " ").strip()
                    if visible:
                        lbl = _make_label(markup.strip(), ctx, css=("md-td",))
                        lbl.set_hexpand(True)
                        holder.append(lbl)
                    grid.attach(holder, col, row_idx, 1, 1)
                else:
                    cell = _make_label(markup, ctx, css=("md-td",))
                    cell.set_hexpand(True)
                    grid.attach(cell, col, row_idx, 1, 1)
        grid.set_hexpand(True)
        grid.set_halign(Gtk.Align.FILL)
        grid.add_css_class("md-table-wrap")
        return [grid]
    return []


def build_readme(
    text: str,
    *,
    raw_base: str = "",
    web_base: str = "",
    page_url: str = "",
    open_uri=None,
    max_blocks: int = 0,
    fetch_images: bool = True,
    on_image_loaded=None,
) -> list[Gtk.Widget]:
    """Construit les widgets GTK d'un README Markdown.

    ``on_image_loaded`` est appelé quand une image vient d'être téléchargée :
    l'appelant reconstruit alors le rendu avec les images en cache.
    """
    ctx = {
        "raw_base": raw_base,
        "web_base": web_base,
        "page_url": page_url,
        "open_uri": open_uri,
        "fetch_images": fetch_images,
        "on_image_loaded": on_image_loaded,
    }
    blocks = parse_blocks(text)
    if max_blocks and max_blocks > 0:
        blocks = blocks[:max_blocks]
    widgets: list[Gtk.Widget] = []
    for block in blocks:
        widgets.extend(_block_widgets(block, ctx))
    return widgets
