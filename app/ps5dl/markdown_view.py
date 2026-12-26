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
MAX_IMAGE_WIDTH = 760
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

    def add_image(alt: str, src: str, link: str = "") -> None:
        images.append(
            {
                "alt": html_mod.unescape(alt or ""),
                "url": _resolve(src, ctx.get("raw_base", ""), ctx.get("page_url", "")),
                "link": _resolve(link, ctx.get("web_base", ""), ctx.get("page_url", "")) if link else "",
            }
        )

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
        add_image(alt.group(1) if alt else "", src.group(1), m.group(1))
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
        add_image(alt.group(1) if alt else "", src.group(1), "")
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
    restored = re.sub(r"\x00(\d+)\x00", lambda m: stash[int(m.group(1))] if int(m.group(1)) < len(stash) else "", s)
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


def _swap_image(holder: Gtk.Widget, placeholder: Gtk.Widget, path: str, alt: str, link: str, ctx: dict) -> None:
    pic = None
    if path:
        try:
            texture = Gdk.Texture.new_from_filename(path)
            width = int(texture.get_width())
            height = int(texture.get_height())
            if width > MAX_IMAGE_WIDTH:
                height = max(1, round(height * MAX_IMAGE_WIDTH / width))
                width = MAX_IMAGE_WIDTH
            pic = Gtk.Picture.new_for_filename(path)
            pic.set_content_fit(Gtk.ContentFit.CONTAIN)
            pic.set_can_shrink(True)
            pic.set_size_request(width, height)
            pic.set_tooltip_text(alt or "")
            pic.add_css_class("md-pic")
        except Exception:  # noqa: BLE001
            pic = None
    if pic is None:
        try:
            placeholder.set_text(f"🖼 {alt}" + (" (image non chargée)" if not path else ""))
        except Exception:  # noqa: BLE001
            pass
        return
    opener = ctx.get("open_uri")
    if link and opener is not None:
        try:
            gesture = Gtk.GestureClick(button=1)
            gesture.connect("pressed", lambda *_a, u=link: opener(u))
            pic.add_controller(gesture)
        except Exception:  # noqa: BLE001
            pass
    try:
        holder.remove(placeholder)
        holder.append(pic)
    except Exception:  # noqa: BLE001
        pass


def _image_widget(img: dict, ctx: dict) -> Gtk.Widget:
    alt = str(img.get("alt") or "image")
    link = str(img.get("link") or "")
    url = str(img.get("url") or "")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.add_css_class("md-image-slot")
    holder = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    holder.set_halign(Gtk.Align.CENTER)
    placeholder = Gtk.Label(label=f"🖼 {alt}", wrap=True, css_classes=["md-img-alt"])
    placeholder.set_valign(Gtk.Align.CENTER)
    placeholder.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    placeholder.set_max_width_chars(48)
    holder.append(placeholder)
    opener = ctx.get("open_uri")
    if link and opener is not None:
        try:
            gesture = Gtk.GestureClick(button=1)
            gesture.connect("pressed", lambda *_a, u=link: opener(u))
            holder.add_controller(gesture)
            placeholder.add_css_class("md-img-link")
            placeholder.set_tooltip_text(link)
        except Exception:  # noqa: BLE001
            pass
    box.append(holder)
    if url.startswith(("http://", "https://")) and ctx.get("fetch_images", True):
        with _IMAGE_LOCK:
            cached = _IMAGE_CACHE.get(url)
        if cached is None:
            target = _cache_path(url)
            cached = str(target) if target.is_file() and target.stat().st_size > 0 else None
            if cached is None:
                def worker(u: str = url) -> None:
                    path = _fetch_image(u)
                    GLib.idle_add(lambda: (_swap_image(holder, placeholder, path, alt, link, ctx), False)[1])

                threading.Thread(target=worker, daemon=True).start()
            else:
                with _IMAGE_LOCK:
                    _IMAGE_CACHE[url] = cached
        if cached is not None and (not url or cached):
            try:
                GLib.idle_add(lambda: (_swap_image(holder, placeholder, cached, alt, link, ctx), False)[1])
            except Exception:  # noqa: BLE001
                pass
    return box


# ---------------------------------------------------------------- rendu
def _make_label(markup: str, ctx: dict, css: tuple[str, ...] = (), center: bool = False) -> Gtk.Widget:
    label = Gtk.Label(label=markup, use_markup=True, xalign=0, wrap=True)
    label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_selectable(True)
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
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(False)
        flow.set_max_children_per_line(8)
        flow.set_column_spacing(10)
        flow.set_row_spacing(6)
        flow.set_halign(Gtk.Align.CENTER if center else Gtk.Align.START)
        flow.add_css_class("md-images")
        for img in images:
            flow.append(_image_widget(img, ctx))
        widgets.append(flow)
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
        label = Gtk.Label(label=block[1], xalign=0, wrap=False)
        label.set_selectable(True)
        label.add_css_class("md-code")
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        scroller.set_child(label)
        scroller.add_css_class("md-code-wrap")
        return [scroller]
    if kind == "hr":
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.add_css_class("md-hr")
        return [sep]
    if kind == "quote":
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.add_css_class("md-quote")
        for child in block[1]:
            for widget in _block_widgets(child, ctx):
                box.append(widget)
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        line.add_css_class("md-quote-line")
        line.append(box)
        try:
            box.set_hexpand(True)
        except Exception:  # noqa: BLE001
            pass
        return [line]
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
                flow = Gtk.FlowBox()
                flow.set_selection_mode(Gtk.SelectionMode.NONE)
                flow.set_max_children_per_line(8)
                flow.set_column_spacing(10)
                for img in images:
                    flow.append(_image_widget(img, ctx))
                content.append(flow)
            if re.sub(r"<[^>]+>", "", markup).strip():
                lbl = _make_label(markup.strip(), ctx)
                lbl.set_hexpand(True)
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
            grid.attach(cell, col, 0, 1, 1)
        for row_idx, row in enumerate(rows, start=1):
            for col in range(len(headers)):
                raw = row[col] if col < len(row) else ""
                markup, _images = _inline(raw, ctx)
                cell = _make_label(markup, ctx, css=("md-td",))
                cell.set_hexpand(True)
                grid.attach(cell, col, row_idx, 1, 1)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        scroller.set_child(grid)
        scroller.add_css_class("md-table-wrap")
        return [scroller]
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
) -> list[Gtk.Widget]:
    """Construit les widgets GTK d'un README Markdown."""
    ctx = {
        "raw_base": raw_base,
        "web_base": web_base,
        "page_url": page_url,
        "open_uri": open_uri,
        "fetch_images": fetch_images,
    }
    blocks = parse_blocks(text)
    if max_blocks and max_blocks > 0:
        blocks = blocks[:max_blocks]
    widgets: list[Gtk.Widget] = []
    for block in blocks:
        widgets.extend(_block_widgets(block, ctx))
    return widgets
