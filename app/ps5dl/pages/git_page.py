"""Page Git : gestionnaire de dépôts GitHub, GitLab, Gitea et Forgejo.

- Barre latérale : Tous / Favoris / Sans catégorie + catégories et
  sous-catégories (création, modification, suppression, sous-catégories).
- Filtre par serveur, recherche, trois vues : tuiles, liste, tableau.
- Chaque dépôt : icône personnalisable + pastille du serveur, catégorie,
  favori, jeton utilisé, menu complet (clic droit ou ⋯) avec sous-menu
  « Déplacer vers », édition, duplication, copie du lien / de la commande
  git clone, actualisation, ouverture sur le serveur, suppression.
- Fenêtre des releases : notes, assets, téléchargement via le gestionnaire
  de téléchargements (avec les en-têtes du jeton) et copie des liens.
- Fenêtres de gestion des catégories et des jetons d'accès (par serveur/hôte,
  test du jeton, stockage local masqué).
"""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

from .. import i18n  # noqa: E402
from ..git import PROVIDERS, GitError  # noqa: E402
from ..markdown_view import build_readme as _build_readme  # noqa: E402
from .common import WidePage, icon_button, open_uri  # noqa: E402
from .downloads import human_size  # noqa: E402

DEFAULT_ICON = "📦"
DEFAULT_CATEGORY_ICON = "🗂️"
REPO_ICONS = ("📦", "🐙", "🦊", "🍵", "🛠️", "🎮", "🎬", "🎵", "⚡", "🧪", "🔧", "🧩", "💾", "📡", "🔐", "🌍")
CATEGORY_ICONS = ("🗂️", "📁", "🎮", "🛠️", "🎨", "🧪", "🤖", "🎵", "🎬", "📚", "🌐", "⚡", "💡", "🔐")
PROVIDER_ORDER = ("github", "gitlab", "gitea", "forgejo")
PROVIDER_CSS = {"github": "p-github", "gitlab": "p-gitlab", "gitea": "p-gitea", "forgejo": "p-forgejo"}
COLOR_CHOICES = (
    ("", ""),
    ("#3584e4", "c-blue"),
    ("#8b6cf6", "c-violet"),
    ("#e0567a", "c-rose"),
    ("#f0a020", "c-amber"),
    ("#26a269", "c-green"),
    ("#14a3b8", "c-teal"),
    ("#64748b", "c-slate"),
)
COLOR_CLASSES = {hex_value: css for hex_value, css in COLOR_CHOICES if hex_value}


# --------------------------------------------------------------------- outils
def _clear(box: Gtk.Widget) -> None:
    child = box.get_first_child()
    while child is not None:
        following = child.get_next_sibling()
        box.remove(child)
        child = following


def _date(stamp) -> str:
    text = str(stamp or "").strip()
    if not text:
        return ""
    return text[:10]


def _pop_and_call(popover, callback) -> None:
    try:
        if popover is not None:
            popover.popdown()
    except Exception:  # noqa: BLE001
        pass
    if callback is not None:
        try:
            callback()
        except Exception as exc:  # noqa: BLE001
            print(f"Git action error: {exc}")


def _provider(provider: str) -> dict:
    return PROVIDERS.get(str(provider or ""), PROVIDERS["github"])


def _flatten(categories: list[dict], exclude: set[str] | None = None, parent: str = "", depth: int = 0, out: list | None = None) -> list[tuple[dict, int]]:
    """Liste à plat (catégorie, profondeur) en suivant l'ordre de l'arbre."""
    if out is None:
        out = []
    skip = exclude or set()
    for entry in categories:
        key = str(entry.get("id") or "")
        if key in skip or str(entry.get("parent") or "") != parent:
            continue
        out.append((entry, depth))
        _flatten(categories, exclude, key, depth + 1, out)
    return out


def _descendants(categories: list[dict], category_id: str) -> set[str]:
    result = {category_id}
    changed = True
    while changed:
        changed = False
        for entry in categories:
            if str(entry.get("parent") or "") in result and str(entry.get("id") or "") not in result:
                result.add(str(entry.get("id") or ""))
                changed = True
    return result


# ------------------------------------------------------------------ dialogues
class RepoDialog(Adw.Window):
    """Ajout / modification complète d'un dépôt Git."""

    def __init__(self, parent, page, repo: dict | None, on_save) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=i18n.T("git.repo.edit" if repo else "git.repo.new"),
            default_width=560,
            default_height=700,
        )
        self.page = page
        self.repo = dict(repo or {})
        self.on_save = on_save
        self.categories = page._categories

        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        cancel_button = Gtk.Button(label=i18n.T("common.cancel"))
        cancel_button.connect("clicked", lambda *_: self.close())
        save_button = Gtk.Button(label=i18n.T("common.save"), css_classes=["suggested-action"])
        save_button.connect("clicked", lambda *_: self._save())
        header.pack_start(cancel_button)
        header.pack_end(save_button)
        toolbar.add_top_bar(header)

        page_box = Adw.PreferencesPage()

        group = Adw.PreferencesGroup(title=i18n.T("git.repo.edit" if repo else "git.repo.new"))
        self.url_row = Adw.EntryRow(title=i18n.T("git.repo.url"))
        self.url_row.set_text(str(self.repo.get("url") or ""))
        self.provider_row = Adw.ComboRow(title=i18n.T("git.repo.provider"))
        labels = [i18n.T("git.repo.provider.auto")] + [PROVIDERS[key]["label"] for key in PROVIDER_ORDER]
        self.provider_row.set_model(Gtk.StringList.new(labels))
        current = str(self.repo.get("provider") or "")
        try:
            self.provider_row.set_selected(PROVIDER_ORDER.index(current) + 1 if current in PROVIDER_ORDER else 0)
        except Exception:  # noqa: BLE001
            pass
        self.host_row = Adw.EntryRow(title=i18n.T("git.repo.host"))
        self.host_row.set_text(str(self.repo.get("host") or "") if repo else "")
        self.name_row = Adw.EntryRow(title=i18n.T("git.repo.name"))
        self.name_row.set_text(str(self.repo.get("name") or "") if repo else "")
        self.desc_row = Adw.EntryRow(title=i18n.T("git.repo.description"))
        self.desc_row.set_text(str(self.repo.get("description") or ""))
        for row in (self.url_row, self.provider_row, self.host_row, self.name_row, self.desc_row):
            group.add(row)
        hint = Gtk.Label(
            label=i18n.T("git.repo.url.sub"),
            xalign=0,
            wrap=True,
            css_classes=["dim-label", "caption"],
            margin_top=4,
            margin_bottom=4,
        )
        hint_holder = Adw.PreferencesRow(activatable=False)
        hint_holder.set_child(hint)
        group.add(hint_holder)
        page_box.add(group)

        look = Adw.PreferencesGroup(title=i18n.T("git.repo.category"))
        self.cat_row = Adw.ComboRow(title=i18n.T("git.repo.category"))
        self._cat_ids = [""] + [str(entry.get("id")) for entry, _depth in _flatten(self.categories)]
        cat_labels = [i18n.T("git.repo.category.none")] + [
            "  " * depth + str(entry.get("name") or "") for entry, depth in _flatten(self.categories)
        ]
        self.cat_row.set_model(Gtk.StringList.new(cat_labels))
        try:
            self.cat_row.set_selected(self._cat_ids.index(str(self.repo.get("category") or ""))
                                      if str(self.repo.get("category") or "") in self._cat_ids else 0)
        except Exception:  # noqa: BLE001
            pass
        self.icon_row = Adw.EntryRow(title=i18n.T("ftp.site.icon"))
        self.icon_row.set_text(str(self.repo.get("icon") or DEFAULT_ICON))
        self.icon_row.set_max_length(8)
        self.color_row = Adw.ComboRow(title=i18n.T("ftp.site.color"))
        color_labels = [i18n.T("ftp.site.color.default")] + [code for code, _css in COLOR_CHOICES[1:]]
        self.color_row.set_model(Gtk.StringList.new(color_labels))
        current_color = str(self.repo.get("color") or "")
        color_index = 0
        for index, (code, _css) in enumerate(COLOR_CHOICES):
            if code == current_color:
                color_index = index
                break
        try:
            self.color_row.set_selected(color_index)
        except Exception:  # noqa: BLE001
            pass
        self.pin_row = Adw.SwitchRow(title=i18n.T("git.repo.pin"))
        self.pin_row.set_active(bool(self.repo.get("pinned")))
        for row in (self.cat_row, self.icon_row, self.color_row, self.pin_row):
            look.add(row)

        icons = Gtk.Box(spacing=4, margin_top=4, margin_bottom=4)
        for emoji in REPO_ICONS:
            button = Gtk.Button(label=emoji, tooltip_text=i18n.T("ftp.site.icon"), css_classes=["flat"])
            button.connect("clicked", lambda _b, value=emoji: self.icon_row.set_text(value))
            icons.append(button)
        icons_holder = Adw.PreferencesRow(activatable=False)
        icons_holder.set_child(icons)
        look.add(icons_holder)
        page_box.add(look)

        toolbar.set_content(page_box)
        self.set_content(toolbar)

    def _save(self) -> None:
        try:
            provider_index = int(self.provider_row.get_selected())
        except Exception:  # noqa: BLE001
            provider_index = 0
        provider = PROVIDER_ORDER[provider_index - 1] if 1 <= provider_index <= len(PROVIDER_ORDER) else ""
        try:
            cat_index = int(self.cat_row.get_selected())
        except Exception:  # noqa: BLE001
            cat_index = 0
        if cat_index < 0 or cat_index >= len(self._cat_ids):
            cat_index = 0
        try:
            color_index = int(self.color_row.get_selected())
        except Exception:  # noqa: BLE001
            color_index = 0
        if color_index < 0 or color_index >= len(COLOR_CHOICES):
            color_index = 0
        data = {
            "url": self.url_row.get_text().strip(),
            "provider": provider,
            "host": self.host_row.get_text().strip(),
            "name": self.name_row.get_text().strip(),
            "description": self.desc_row.get_text().strip(),
            "category": self._cat_ids[cat_index],
            "icon": self.icon_row.get_text().strip() or DEFAULT_ICON,
            "color": COLOR_CHOICES[color_index][0],
            "pinned": bool(self.pin_row.get_active()),
        }
        if self.repo.get("id"):
            data["id"] = str(self.repo["id"])
        if self.on_save(data):
            self.close()


class CategoryDialog(Adw.Window):
    """Création / modification d'une catégorie ou sous-catégorie."""

    def __init__(self, parent, page, category: dict | None, parent_id: str = "", on_save=None) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=i18n.T("git.category.edit" if category else ("git.category.sub" if parent_id else "git.category.new")),
            default_width=460,
        )
        self.page = page
        self.category = dict(category or {})
        self.on_save = on_save
        categories = page._categories
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        cancel_button = Gtk.Button(label=i18n.T("common.cancel"))
        cancel_button.connect("clicked", lambda *_: self.close())
        save_button = Gtk.Button(label=i18n.T("common.save"), css_classes=["suggested-action"])
        save_button.connect("clicked", lambda *_: self._save())
        header.pack_start(cancel_button)
        header.pack_end(save_button)
        toolbar.add_top_bar(header)

        page_box = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=i18n.T("git.category.new"))
        self.name_row = Adw.EntryRow(title=i18n.T("ftp.site.name"))
        self.name_row.set_text(str(self.category.get("name") or ""))
        self.icon_row = Adw.EntryRow(title=i18n.T("ftp.site.icon"))
        self.icon_row.set_text(str(self.category.get("icon") or DEFAULT_CATEGORY_ICON))
        self.icon_row.set_max_length(8)
        self.color_row = Adw.ComboRow(title=i18n.T("ftp.site.color"))
        color_labels = [i18n.T("ftp.site.color.default")] + [code for code, _css in COLOR_CHOICES[1:]]
        self.color_row.set_model(Gtk.StringList.new(color_labels))
        current_color = str(self.category.get("color") or "")
        color_index = 0
        for index, (code, _css) in enumerate(COLOR_CHOICES):
            if code == current_color:
                color_index = index
                break
        try:
            self.color_row.set_selected(color_index)
        except Exception:  # noqa: BLE001
            pass

        excluded = _descendants(categories, str(self.category.get("id") or "")) if self.category.get("id") else set()
        self._parent_ids = [""] + [str(entry.get("id")) for entry, _depth in _flatten(categories, exclude=excluded)]
        parent_labels = [i18n.T("git.category.root")] + [
            "  " * depth + str(entry.get("name") or "") for entry, depth in _flatten(categories, exclude=excluded)
        ]
        self.parent_row = Adw.ComboRow(title=i18n.T("git.category.parent"))
        self.parent_row.set_model(Gtk.StringList.new(parent_labels))
        wanted_parent = str(self.category.get("parent") or parent_id or "")
        try:
            self.parent_row.set_selected(self._parent_ids.index(wanted_parent) if wanted_parent in self._parent_ids else 0)
        except Exception:  # noqa: BLE001
            pass
        for row in (self.name_row, self.parent_row, self.icon_row, self.color_row):
            group.add(row)
        icons = Gtk.Box(spacing=4, margin_top=4, margin_bottom=4)
        for emoji in CATEGORY_ICONS:
            button = Gtk.Button(label=emoji, tooltip_text=i18n.T("ftp.site.icon"), css_classes=["flat"])
            button.connect("clicked", lambda _b, value=emoji: self.icon_row.set_text(value))
            icons.append(button)
        icons_holder = Adw.PreferencesRow(activatable=False)
        icons_holder.set_child(icons)
        group.add(icons_holder)
        page_box.add(group)
        toolbar.set_content(page_box)
        self.set_content(toolbar)

    def _save(self) -> None:
        try:
            color_index = int(self.color_row.get_selected())
        except Exception:  # noqa: BLE001
            color_index = 0
        if color_index < 0 or color_index >= len(COLOR_CHOICES):
            color_index = 0
        try:
            parent_index = int(self.parent_row.get_selected())
        except Exception:  # noqa: BLE001
            parent_index = 0
        if parent_index < 0 or parent_index >= len(self._parent_ids):
            parent_index = 0
        data = {
            "name": self.name_row.get_text().strip(),
            "icon": self.icon_row.get_text().strip() or DEFAULT_CATEGORY_ICON,
            "color": COLOR_CHOICES[color_index][0],
            "parent": self._parent_ids[parent_index],
        }
        if not data["name"]:
            self.page._toast(i18n.T("git.category.name"))
            return
        if self.category.get("id"):
            data["id"] = str(self.category["id"])
        try:
            self.page.manager.save_category(data)
        except GitError as exc:
            self.page._toast(str(exc))
            return
        self.page._reload()
        self.page._toast(i18n.T("git.category.saved"))
        if self.on_save is not None:
            self.on_save()
        self.close()


class TokenDialog(Adw.Window):
    """Ajout / modification d'un jeton d'accès pour un serveur."""

    def __init__(self, parent, page, token: dict | None, on_save=None) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=i18n.T("git.token.edit" if token else "git.token.new"),
            default_width=480,
        )
        self.page = page
        self.token = dict(token or {})
        self.on_save = on_save
        self._test_token = ""
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        cancel_button = Gtk.Button(label=i18n.T("common.cancel"))
        cancel_button.connect("clicked", lambda *_: self.close())
        save_button = Gtk.Button(label=i18n.T("common.save"), css_classes=["suggested-action"])
        save_button.connect("clicked", lambda *_: self._save())
        header.pack_start(cancel_button)
        header.pack_end(save_button)
        toolbar.add_top_bar(header)

        page_box = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title=i18n.T("git.tokens"))
        self.provider_row = Adw.ComboRow(title=i18n.T("git.token.provider"))
        self.provider_row.set_model(Gtk.StringList.new([PROVIDERS[key]["label"] for key in PROVIDER_ORDER]))
        current = str(self.token.get("provider") or "github")
        try:
            self.provider_row.set_selected(PROVIDER_ORDER.index(current) if current in PROVIDER_ORDER else 0)
        except Exception:  # noqa: BLE001
            pass
        self.host_row = Adw.EntryRow(title=i18n.T("git.token.host"))
        self.host_row.set_text(str(self.token.get("host") or ""))
        self.label_row = Adw.EntryRow(title=i18n.T("git.token.label"))
        self.label_row.set_text(str(self.token.get("label") or ""))
        self.value_row = self._secret_row()
        if token:
            self.value_row.set_text("")
        for row in (self.provider_row, self.host_row, self.label_row, self.value_row):
            group.add(row)
        captions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=4, margin_bottom=4)
        hint = Gtk.Label(label=i18n.T("git.token.host.sub"), xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        captions.append(hint)
        sub = Gtk.Label(label=i18n.T("git.tokens.sub"), xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        captions.append(sub)
        if token:
            captions.append(Gtk.Label(label=i18n.T("git.token.keep"), xalign=0, wrap=True, css_classes=["dim-label", "caption"]))
            if self.token.get("masked"):
                captions.append(
                    Gtk.Label(
                        label=i18n.T("git.token.masked", masked=str(self.token.get("masked"))),
                        xalign=0,
                        wrap=True,
                        css_classes=["dim-label", "caption"],
                    )
                )
        holder = Adw.PreferencesRow(activatable=False)
        holder.set_child(captions)
        group.add(holder)
        page_box.add(group)

        test_group = Adw.PreferencesGroup()
        test_box = Gtk.Box(spacing=8, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        self.test_status = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"], wrap=True, hexpand=True)
        test_button = Gtk.Button(label=i18n.T("git.token.test"), icon_name="network-transmit-receive-symbolic")
        test_button.connect("clicked", lambda *_: self._test())
        test_box.append(self.test_status)
        test_box.append(test_button)
        test_holder = Adw.PreferencesRow(activatable=False)
        test_holder.set_child(test_box)
        test_group.add(test_holder)
        page_box.add(test_group)
        toolbar.set_content(page_box)
        self.set_content(toolbar)

    def _secret_row(self):
        try:
            return Adw.PasswordEntryRow(title=i18n.T("git.token.value"))
        except Exception:  # noqa: BLE001
            row = Adw.EntryRow(title=i18n.T("git.token.value"))
            try:
                row.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            except Exception:  # noqa: BLE001
                pass
            return row

    def _current_provider(self) -> str:
        try:
            index = int(self.provider_row.get_selected())
        except Exception:  # noqa: BLE001
            index = 0
        if index < 0 or index >= len(PROVIDER_ORDER):
            index = 0
        return PROVIDER_ORDER[index]

    def _value_for_test(self) -> str:
        value = self.value_row.get_text().strip()
        if value:
            return value
        if self.token.get("id"):
            try:
                for entry in self.page.manager.tokens(mask=False):
                    if str(entry.get("id")) == str(self.token["id"]):
                        if (
                            str(entry.get("provider") or "") == self._current_provider()
                            and str(entry.get("host") or "") == self.host_row.get_text().strip()
                        ):
                            return str(entry.get("token") or "")
            except GitError:
                return ""
        return ""

    def _test(self) -> None:
        provider = self._current_provider()
        host = self.host_row.get_text().strip()
        value = self._value_for_test()
        self.test_status.set_text(i18n.T("git.token.testing"))

        def worker() -> None:
            try:
                result = self.page.manager.test_token(provider, host, value)
            except GitError as exc:
                GLib.idle_add(self._test_done, False, str(exc))
                return
            GLib.idle_add(self._test_done, True, str(result.get("login") or result.get("host") or ""))

        threading.Thread(target=worker, daemon=True).start()

    def _test_done(self, ok: bool, text: str) -> bool:
        if ok:
            self.test_status.set_text("✓ " + i18n.T("git.token.test.ok", login=text))
            self.test_status.remove_css_class("error")
            self.test_status.add_css_class("success")
        else:
            self.test_status.set_text("✕ " + i18n.T("git.token.test.fail", error=text))
            self.test_status.remove_css_class("success")
            self.test_status.add_css_class("error")
        return False

    def _save(self) -> None:
        data = {
            "provider": self._current_provider(),
            "host": self.host_row.get_text().strip(),
            "label": self.label_row.get_text().strip(),
            "token": self.value_row.get_text().strip(),
        }
        if self.token.get("id"):
            data["id"] = str(self.token["id"])
        try:
            self.page.manager.save_token(data)
        except GitError as exc:
            self.page._toast(str(exc))
            return
        self.page._reload()
        self.page._toast(i18n.T("git.token.saved"))
        if self.on_save is not None:
            self.on_save()
        self.close()


class TokensDialog(Adw.Window):
    """Liste des jetons enregistrés : ajout, test, édition, suppression."""

    def __init__(self, parent, page) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=i18n.T("git.tokens.manage"),
            default_width=560,
            default_height=560,
        )
        self.page = page
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        close_button = Gtk.Button(label=i18n.T("common.close"))
        close_button.connect("clicked", lambda *_: self.close())
        add_button = Gtk.Button(label=i18n.T("git.token.new"), icon_name="list-add-symbolic")
        add_button.add_css_class("suggested-action")
        add_button.connect("clicked", lambda *_: self._edit(None))
        header.pack_start(close_button)
        header.pack_end(add_button)
        toolbar.add_top_bar(header)

        scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=14, margin_bottom=16, margin_start=14, margin_end=14)
        intro = Gtk.Label(label=i18n.T("git.tokens.sub"), xalign=0, wrap=True, css_classes=["dim-label", "caption"])
        box.append(intro)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.append(self.list_box)
        scroller.set_child(box)
        toolbar.set_content(scroller)
        self.set_content(toolbar)
        self._fill()

    def _fill(self) -> None:
        _clear(self.list_box)
        try:
            tokens = self.page.manager.tokens()
        except GitError:
            tokens = []
        if not tokens:
            empty = Gtk.Label(
                label=i18n.T("git.token.empty"),
                wrap=True,
                xalign=0,
                css_classes=["dim-label"],
                margin_top=12,
                margin_bottom=12,
            )
            self.list_box.append(empty)
            return
        for token in tokens:
            row = Gtk.Box(spacing=10, css_classes=["card", "ps5-git-row"], margin_top=2, margin_bottom=2)
            provider = _provider(token.get("provider"))
            chip = Gtk.Label(label=f"{provider['icon']} {provider['label']}", css_classes=["caption", "ps5-ftp-chip", "ps5-git-provider"], valign=Gtk.Align.CENTER)
            row.append(chip)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
            name = Gtk.Label(label=str(token.get("label") or provider["label"]), xalign=0, css_classes=["heading"])
            name.set_ellipsize(Pango.EllipsizeMode.END)
            where = str(token.get("host") or "") or i18n.T("git.token.host.all")
            sub = Gtk.Label(label=f"{token.get('masked') or ''} · {where}", xalign=0, css_classes=["dim-label", "caption"])
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            text.append(name)
            text.append(sub)
            row.append(text)
            row.append(icon_button("network-transmit-receive-symbolic", i18n.T("git.token.test"), lambda t=token: self._test(t), ["flat"]))
            row.append(icon_button("document-edit-symbolic", i18n.T("ftp.site.edit"), lambda t=token: self._edit(t), ["flat"]))
            row.append(icon_button("user-trash-symbolic", i18n.T("git.token.delete"), lambda t=token: self._delete(t), ["flat"]))
            self.list_box.append(row)

    def _edit(self, token: dict | None) -> None:
        full = None
        if token is not None:
            full = dict(token)
        dialog = TokenDialog(self.page.window, self.page, full, on_save=self._fill)
        dialog.present()

    def _test(self, token: dict) -> None:
        self.page._toast(i18n.T("git.token.testing"))
        token_id = str(token.get("id") or "")

        def worker() -> None:
            try:
                raw = next(
                    (entry for entry in self.page.manager.tokens(mask=False) if str(entry.get("id")) == token_id),
                    None,
                )
                if raw is None:
                    raise GitError(i18n.T("git.token.test.fail", error="?"))
                result = self.page.manager.test_token(
                    str(raw.get("provider") or ""), str(raw.get("host") or ""), str(raw.get("token") or "")
                )
            except GitError as exc:
                GLib.idle_add(self.page._toast, i18n.T("git.token.test.fail", error=str(exc)))
                return
            GLib.idle_add(self.page._toast, i18n.T("git.token.test.ok", login=str(result.get("login") or result.get("host") or "")))

        threading.Thread(target=worker, daemon=True).start()

    def _delete(self, token: dict) -> None:
        label = str(token.get("label") or _provider(token.get("provider"))["label"])
        token_id = str(token.get("id") or "")

        def remove() -> None:
            try:
                self.page.manager.delete_token(token_id)
            except GitError as exc:
                self.page._toast(str(exc))
                return
            self.page._reload()
            self._fill()
            self.page._toast(i18n.T("git.token.deleted"))

        self.page.window.confirm(
            i18n.T("git.token.delete.title"),
            i18n.T("git.token.delete.body", label=label),
            i18n.T("git.token.delete"),
            remove,
        )


class RepoReleasesPage(Adw.NavigationPage):
    """Page pleine : releases d'un dépôt et téléchargement des assets.

    S'ouvre comme le journal des versions (bouton retour dans l'en-tête)
    pour garder une lecture confortable sur toute la largeur de la fenêtre.
    """

    def __init__(self, window, page, repo: dict) -> None:
        super().__init__(
            title=i18n.T("git.repo.releases.title", name=str(repo.get("name") or "")),
            tag="git-releases",
        )
        self.window = window
        self.page = page
        self.repo = dict(repo)
        self.repo_id = str(repo.get("id") or "")
        self.header_buttons = [
            ("view-refresh-symbolic", i18n.T("ftp.refresh"), self._refresh),
        ]
        self.scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.column = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            margin_top=14,
            margin_bottom=18,
            margin_start=24,
            margin_end=24,
        )
        self.column.set_hexpand(True)
        self.head = Gtk.Box(spacing=12)
        self.column.append(self.head)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.column.append(self.list_box)
        self.scroller.set_child(self.column)
        self.set_child(self.scroller)
        self._fill()

    # ------------------------------------------------------------------ contenu
    def _fill_head(self) -> None:
        _clear(self.head)
        repo = self.repo
        try:
            self.set_title(str(repo.get("name") or repo.get("path") or ""))
        except Exception:  # noqa: BLE001
            pass
        self.head.append(_repo_icon_widget(self.page, repo))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        name = Gtk.Label(label=str(repo.get("name") or ""), xalign=0, css_classes=["title-3"])
        name.set_ellipsize(Pango.EllipsizeMode.END)
        sub = Gtk.Label(
            label=f"{_provider(repo.get('provider'))['icon']} {_provider(repo.get('provider'))['label']} · {repo.get('path') or ''}",
            xalign=0,
            css_classes=["dim-label", "caption"],
        )
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        text.append(name)
        text.append(sub)
        if repo.get("description"):
            desc = Gtk.Label(label=str(repo.get("description")), xalign=0, wrap=True, css_classes=["dim-label", "caption"])
            text.append(desc)
        self.head.append(text)
        open_button = Gtk.Button(label=i18n.T("git.repo.open"), icon_name="web-browser-symbolic")
        open_button.set_valign(Gtk.Align.CENTER)
        open_button.connect("clicked", lambda *_: open_uri(str(repo.get("url") or "")))
        self.head.append(open_button)

    def _fill(self) -> None:
        _clear(self.list_box)
        self._fill_head()
        if self.repo.get("fetch_error"):
            error = Gtk.Label(
                label=f"⚠ {self.repo['fetch_error']}",
                xalign=0,
                wrap=True,
                css_classes=["ps5-git-error"],
            )
            self.list_box.append(error)
        releases = self.repo.get("releases") or []
        if not releases:
            empty_text = (
                i18n.T("git.release.empty") if self.repo.get("fetched_at") else i18n.T("git.repo.not_fetched")
            )
            self.list_box.append(Gtk.Label(label=empty_text, css_classes=["dim-label"], margin_top=18, margin_bottom=18))
            return
        latest_tag = str(self.repo.get("latest_tag") or (releases[0].get("tag") if releases else ""))
        for release in releases:
            self.list_box.append(self._release_card(release, latest_tag))

    def _release_card(self, release: dict, latest_tag: str) -> Gtk.Widget:
        card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=8,
            css_classes=["card", "ps5-git-release"],
            margin_top=2,
            margin_bottom=2,
        )
        head = Gtk.Box(spacing=10)
        tag = str(release.get("tag") or "")
        tag_label = Gtk.Label(label=tag, css_classes=["caption", "ps5-git-tag"], valign=Gtk.Align.START)
        head.append(tag_label)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title = Gtk.Label(label=str(release.get("name") or tag), xalign=0, wrap=True, css_classes=["heading"])
        title_box.append(title)
        date_text = _date(release.get("published"))
        meta_parts = []
        if date_text:
            meta_parts.append(i18n.T("git.release.published", date=date_text))
        if tag == latest_tag:
            meta_parts.append(i18n.T("git.release.latest"))
        if release.get("prerelease"):
            meta_parts.append(i18n.T("git.release.prerelease"))
        if meta_parts:
            title_box.append(Gtk.Label(label=" · ".join(meta_parts), xalign=0, css_classes=["dim-label", "caption"]))
        head.append(title_box)
        if release.get("html_url"):
            head.append(icon_button("web-browser-symbolic", i18n.T("git.release.open"), lambda url=str(release.get("html_url")): open_uri(url)))
        card.append(head)
        body = str(release.get("body") or "").strip()
        if body:
            notes = Gtk.Label(
                label=body,
                xalign=0,
                wrap=True,
                selectable=True,
                lines=8,
                ellipsize=Pango.EllipsizeMode.END,
                css_classes=["dim-label", "caption", "ps5-git-notes"],
            )
            card.append(notes)
        assets = release.get("assets") or []
        if not assets:
            card.append(Gtk.Label(label=i18n.T("git.release.assets.empty"), xalign=0, css_classes=["dim-label", "caption"]))
            return card
        assets_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for asset in assets:
            assets_box.append(self._asset_row(tag, asset))
        card.append(assets_box)
        return card

    def _asset_row(self, tag: str, asset: dict) -> Gtk.Widget:
        row = Gtk.Box(spacing=8, css_classes=["ps5-git-asset"])
        row.append(Gtk.Image.new_from_icon_name("package-x-generic-symbolic"))
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
        name = Gtk.Label(label=str(asset.get("name") or ""), xalign=0, css_classes=["caption"])
        name.set_ellipsize(Pango.EllipsizeMode.END)
        details = []
        size = int(asset.get("size") or 0)
        if size > 0:
            try:
                details.append(human_size(size))
            except Exception:  # noqa: BLE001
                pass
        if int(asset.get("downloads") or 0) > 0:
            details.append(f"↓ {int(asset.get('downloads') or 0)}")
        main.append(name)
        if details:
            main.append(Gtk.Label(label=" · ".join(details), xalign=0, css_classes=["dim-label", "caption"]))
        row.append(main)
        row.append(
            icon_button(
                "edit-copy-symbolic",
                i18n.T("git.release.copy"),
                lambda url=str(asset.get("url") or ""): self.page._copy(url),
                ["flat"],
            )
        )
        download_button = Gtk.Button(label=i18n.T("git.release.download"), icon_name="document-save-symbolic")
        download_button.set_valign(Gtk.Align.CENTER)
        download_button.connect(
            "clicked",
            lambda _b, t=tag, a=str(asset.get("name") or ""): self._download(t, a),
        )
        row.append(download_button)
        return row

    # ------------------------------------------------------------------ actions
    def _refresh(self) -> None:
        self.page._toast(i18n.T("git.repo.refreshing"))

        def worker() -> None:
            try:
                self.page.manager.refresh_repo(self.repo_id)
            except GitError as exc:
                GLib.idle_add(self._refresh_done, False, str(exc))
                return
            GLib.idle_add(self._refresh_done, True, "")

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_done(self, ok: bool, error: str) -> bool:
        self.page._reload()
        try:
            self.repo = self.page.manager.repo(self.repo_id)
        except GitError:
            pass
        self._fill()
        if ok:
            self.page._toast(i18n.T("git.repo.refreshed", name=str(self.repo.get("name") or "")))
        else:
            self.page._toast(f"{self.repo.get('name') or ''}: {error}")
        return False

    def _download(self, tag: str, asset_name: str) -> None:
        repo_id = self.repo_id

        def worker() -> None:
            try:
                spec = self.page.manager.asset_spec(repo_id, tag, asset_name)
                self.page.controller.downloads.add(
                    spec["url"], name=spec["name"], kind="http", headers=spec.get("headers") or {}
                )
            except GitError as exc:
                GLib.idle_add(self.page._toast, i18n.T("git.release.download_fail", error=str(exc)))
                return
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self.page._toast, i18n.T("git.release.download_fail", error=str(exc)))
                return
            GLib.idle_add(self.page._toast, i18n.T("git.release.downloaded", name=spec["name"]))

        threading.Thread(target=worker, daemon=True).start()


class RepoDetailPage(Adw.NavigationPage):
    """Page pleine : fiche d'un dépôt (description, git clone, dernière release).

    S'ouvre comme les releases, avec le bouton retour de l'en-tête.
    """

    def __init__(self, window, page, repo: dict) -> None:
        name = str(repo.get("name") or repo.get("path") or "")
        super().__init__(title=name, tag="git-repo")
        self.window = window
        self.page = page
        self.repo = dict(repo)
        self.repo_id = str(repo.get("id") or "")
        self.header_buttons = [
            ("view-refresh-symbolic", i18n.T("ftp.refresh"), self._refresh),
        ]
        self.scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.column = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=16,
            margin_top=16,
            margin_bottom=24,
            margin_start=24,
            margin_end=24,
        )
        self.column.set_hexpand(True)
        self.head = Gtk.Box(spacing=14)
        self.column.append(self.head)
        self.body_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.column.append(self.body_holder)
        self.scroller.set_child(self.column)
        self.set_child(self.scroller)
        self.readme_data: dict | None = None
        self.readme_error = ""
        self.readme_loading = True
        self._preview_scheduled = False
        self._fill()
        self._load_readme()

    # ------------------------------------------------------------------ contenu
    def _section(self, title: str) -> tuple[Gtk.Box, Gtk.Box]:
        card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            css_classes=["card", "ps5-git-card"],
        )
        heading = Gtk.Label(label=title, xalign=0, css_classes=["heading"])
        card.append(heading)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.append(body)
        return card, body

    def _fill_head(self) -> None:
        _clear(self.head)
        repo = self.repo
        try:
            self.set_title(str(repo.get("name") or repo.get("path") or ""))
        except Exception:  # noqa: BLE001
            pass
        self.head.append(_repo_icon_widget(self.page, repo))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True, valign=Gtk.Align.CENTER)
        name = Gtk.Label(label=str(repo.get("name") or ""), xalign=0, css_classes=["title-3"])
        name.set_ellipsize(Pango.EllipsizeMode.END)
        sub = Gtk.Label(
            label=str(repo.get("path") or repo.get("host") or ""),
            xalign=0,
            css_classes=["dim-label", "caption"],
        )
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        text.append(name)
        text.append(sub)
        text.append(self.page._tags_box(repo))
        self.head.append(text)
        if repo.get("url"):
            open_button = Gtk.Button(label=i18n.T("git.repo.open"), icon_name="web-browser-symbolic")
            open_button.set_valign(Gtk.Align.CENTER)
            open_button.connect("clicked", lambda *_: open_uri(str(repo.get("url") or "")))
            self.head.append(open_button)

    def _fill(self) -> None:
        _clear(self.body_holder)
        self._fill_head()
        repo = self.repo

        # Boutons d'action : releases, actualiser, modifier, supprimer.
        actions = Gtk.Box(spacing=8)
        releases_button = Gtk.Button(label=i18n.T("git.repo.releases"), icon_name="tag-symbolic")
        releases_button.add_css_class("suggested-action")
        releases_button.connect("clicked", lambda *_: self._open_releases())
        actions.append(releases_button)
        refresh_button = Gtk.Button(label=i18n.T("ftp.refresh"), icon_name="view-refresh-symbolic")
        refresh_button.connect("clicked", lambda *_: self._refresh())
        actions.append(refresh_button)
        edit_button = Gtk.Button(label=i18n.T("git.repo.edit"), icon_name="document-edit-symbolic")
        edit_button.connect("clicked", lambda *_: self._edit())
        actions.append(edit_button)
        delete_button = Gtk.Button(label=i18n.T("git.repo.delete"), icon_name="user-trash-symbolic")
        delete_button.add_css_class("destructive-action")
        delete_button.connect("clicked", lambda *_: self._delete())
        actions.append(delete_button)
        self.body_holder.append(actions)

        # Description complète.
        desc_text = str(repo.get("description") or "").strip()
        desc_card, desc_body = self._section(i18n.T("git.repo.description"))
        if desc_text:
            desc = Gtk.Label(label=desc_text, xalign=0, wrap=True, selectable=True, css_classes=["ps5-git-notes"])
        else:
            desc = Gtk.Label(label="—", xalign=0, css_classes=["dim-label"])
        desc_body.append(desc)
        self.body_holder.append(desc_card)

        # Commande git clone.
        url = str(repo.get("url") or "")
        clone_card, clone_body = self._section(i18n.T("git.repo.clone"))
        if url:
            clone_row = Gtk.Box(spacing=8)
            command = Gtk.Label(
                label=f"git clone {url}",
                xalign=0,
                hexpand=True,
                selectable=True,
                css_classes=["caption", "ps5-ftp-mode"],
            )
            command.set_ellipsize(Pango.EllipsizeMode.END)
            command.set_tooltip_text(f"git clone {url}")
            clone_row.append(command)
            clone_row.append(
                icon_button(
                    "edit-copy-symbolic",
                    i18n.T("git.repo.copy_clone"),
                    lambda u=url: self.page._copy(f"git clone {u}"),
                    ["flat"],
                )
            )
            clone_body.append(clone_row)
        else:
            clone_body.append(Gtk.Label(label="—", xalign=0, css_classes=["dim-label"]))
        self.body_holder.append(clone_card)

        # Dernière release et ses notes.
        latest_card, latest_body = self._section(i18n.T("git.repo.latest_release"))
        if repo.get("fetch_error"):
            latest_body.append(
                Gtk.Label(
                    label=f"⚠ {repo['fetch_error']}",
                    xalign=0,
                    wrap=True,
                    selectable=True,
                    css_classes=["ps5-git-error"],
                )
            )
        releases = repo.get("releases") or []
        if not releases:
            empty_text = i18n.T("git.release.empty") if repo.get("fetched_at") else i18n.T("git.repo.not_fetched")
            latest_body.append(Gtk.Label(label=empty_text, xalign=0, css_classes=["dim-label"]))
        else:
            release = releases[0]
            tag = str(release.get("tag") or repo.get("latest_tag") or "")
            top = Gtk.Box(spacing=10)
            if tag:
                top.append(Gtk.Label(label=tag, valign=Gtk.Align.START, css_classes=["caption", "ps5-git-tag"]))
            title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
            title = Gtk.Label(label=str(release.get("name") or tag), xalign=0, wrap=True, css_classes=["heading"])
            title_box.append(title)
            meta_parts = []
            date_text = _date(release.get("published"))
            if date_text:
                meta_parts.append(i18n.T("git.release.published", date=date_text))
            if release.get("prerelease"):
                meta_parts.append(i18n.T("git.release.prerelease"))
            count = int(repo.get("release_count") or 0)
            if count:
                meta_parts.append(i18n.T("git.repo.release_count", count=count))
            assets = release.get("assets") or []
            if assets:
                meta_parts.append(i18n.T("git.repo.assets", count=len(assets)))
            if meta_parts:
                title_box.append(Gtk.Label(label=" · ".join(meta_parts), xalign=0, css_classes=["dim-label", "caption"]))
            top.append(title_box)
            if release.get("html_url"):
                top.append(
                    icon_button(
                        "web-browser-symbolic",
                        i18n.T("git.release.open"),
                        lambda u=str(release.get("html_url") or ""): open_uri(u),
                        ["flat"],
                    )
                )
            latest_body.append(top)
            notes_text = str(release.get("body") or "").strip()
            if notes_text:
                notes_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
                notes_box.add_css_class("ps5-git-notes")
                for notes_widget in _build_readme(
                    notes_text,
                    page_url=str(release.get("html_url") or self.repo.get("url") or ""),
                    open_uri=open_uri,
                    max_blocks=8,
                    fetch_images=False,
                ):
                    notes_box.append(notes_widget)
                latest_body.append(notes_box)
            else:
                latest_body.append(Gtk.Label(label="—", xalign=0, css_classes=["dim-label"]))
            more_button = Gtk.Button(label=i18n.T("git.repo.releases"), icon_name="tag-symbolic")
            more_button.set_halign(Gtk.Align.START)
            more_button.connect("clicked", lambda *_: self._open_releases())
            latest_body.append(more_button)
        self.body_holder.append(latest_card)

        # README du dépôt, lu sans navigateur.
        readme_card, readme_body = self._section(i18n.T("git.repo.readme"))
        readme_text = str((self.readme_data or {}).get("text") or "").strip()
        if self.readme_loading:
            readme_body.append(Gtk.Label(label=i18n.T("git.repo.readme.loading"), xalign=0, css_classes=["dim-label"]))
        elif self.readme_error:
            readme_body.append(
                Gtk.Label(
                    label=i18n.T("git.repo.readme.fail", error=self.readme_error),
                    xalign=0,
                    wrap=True,
                    css_classes=["ps5-git-error"],
                )
            )
        elif not readme_text:
            readme_body.append(Gtk.Label(label=i18n.T("git.repo.readme.empty"), xalign=0, css_classes=["dim-label"]))
        else:
            preview_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            preview_box.add_css_class("md-preview")
            for preview_widget in _build_readme(
                readme_text,
                raw_base=str((self.readme_data or {}).get("raw_base") or ""),
                web_base=str((self.readme_data or {}).get("web_base") or ""),
                page_url=str(self.repo.get("url") or ""),
                open_uri=open_uri,
                max_blocks=8,
                fetch_images=True,
                on_image_loaded=self._schedule_preview_refresh,
            ):
                preview_box.append(preview_widget)
            readme_body.append(preview_box)
            read_button = Gtk.Button(label=i18n.T("git.repo.readme.open"))
            read_button.add_css_class("pill")
            read_button.add_css_class("suggested-action")
            read_button.set_halign(Gtk.Align.CENTER)
            read_button.set_size_request(240, -1)
            read_button.connect("clicked", lambda *_: self._open_readme())
            readme_body.append(read_button)
        self.body_holder.append(readme_card)

    # ------------------------------------------------------------------ readme
    def _load_readme(self) -> None:
        self.readme_loading = True
        self.readme_error = ""
        repo_id = self.repo_id

        def worker() -> None:
            try:
                data = self.page.manager.readme(repo_id)
            except GitError as exc:
                GLib.idle_add(self._readme_done, None, str(exc))
                return
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._readme_done, None, str(exc))
                return
            GLib.idle_add(self._readme_done, data, "")

        threading.Thread(target=worker, daemon=True).start()

    def _schedule_preview_refresh(self) -> None:
        if getattr(self, "_preview_scheduled", False):
            return
        self._preview_scheduled = True
        GLib.idle_add(self._refresh_preview)

    def _refresh_preview(self) -> bool:
        self._preview_scheduled = False
        self._fill()
        return False

    def _readme_done(self, data, error: str) -> bool:
        self.readme_loading = False
        self.readme_data = data if isinstance(data, dict) else None
        self.readme_error = str(error or "")
        self._fill()
        return False

    def _open_readme(self) -> None:
        text = str((self.readme_data or {}).get("text") or "").strip()
        if not text:
            return
        self.window.open_page(RepoReadmePage(self.window, self.page, self.repo, self.readme_data or {}))

    # ------------------------------------------------------------------ actions
    def _open_releases(self) -> None:
        self.page._open_releases(self.repo)

    def _refresh(self) -> None:
        self.page._toast(i18n.T("git.repo.refreshing"))

        def worker() -> None:
            try:
                self.page.manager.refresh_repo(self.repo_id)
            except GitError as exc:
                GLib.idle_add(self._refresh_done, False, str(exc))
                return
            GLib.idle_add(self._refresh_done, True, "")

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_done(self, ok: bool, error: str) -> bool:
        self.page._reload()
        try:
            self.repo = self.page.manager.repo(self.repo_id)
        except GitError:
            pass
        self._fill()
        if ok:
            self.page._toast(i18n.T("git.repo.refreshed", name=str(self.repo.get("name") or "")))
        else:
            self.page._toast(f"{self.repo.get('name') or ''}: {error}")
        return False

    def _edit(self) -> None:
        try:
            full = self.page.manager.repo(self.repo_id)
        except GitError as exc:
            self.page._toast(str(exc))
            return

        def save(data: dict) -> bool:
            try:
                self.page.manager.save_repo(data)
            except GitError as exc:
                self.page._toast(str(exc))
                return False
            self.page._reload()
            try:
                self.repo = self.page.manager.repo(self.repo_id)
            except GitError:
                pass
            self._fill()
            self.page._toast(i18n.T("git.repo.saved"))
            return True

        RepoDialog(self.window, self.page, full, save).present()

    def _delete(self) -> None:
        name = str(self.repo.get("name") or self.repo.get("path") or "")
        repo_id = self.repo_id

        def remove() -> None:
            try:
                self.page.manager.delete_repo(repo_id)
            except GitError as exc:
                self.page._toast(str(exc))
                return
            self.page._reload()
            self.page._toast(i18n.T("git.repo.deleted", name=name))
            try:
                self.window.nav.pop()
            except Exception:  # noqa: BLE001
                pass
            try:
                self.window._sync_header()
            except Exception:  # noqa: BLE001
                pass

        self.window.confirm(
            i18n.T("git.repo.delete.title"),
            i18n.T("git.repo.delete.body", name=name),
            i18n.T("git.repo.delete"),
            remove,
        )


class RepoReadmePage(Adw.NavigationPage):
    """Page pleine : README d'un dépôt, lu depuis le serveur."""

    def __init__(self, window, page, repo: dict, readme: dict) -> None:
        super().__init__(
            title=f"README · {str(repo.get('name') or repo.get('path') or '')}",
            tag="git-readme",
        )
        self.window = window
        self.page = page
        self.repo = dict(repo)
        self.readme = dict(readme)
        self._body_scheduled = False
        self.body_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True)
        self.body_box.add_css_class("md-root")
        self.header_buttons = []
        if repo.get("url"):
            self.header_buttons.append(
                ("web-browser-symbolic", i18n.T("git.repo.open"), lambda u=str(repo.get("url") or ""): open_uri(u))
            )
        self.scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.column = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=14,
            margin_top=16,
            margin_bottom=24,
            margin_start=24,
            margin_end=24,
        )
        self.column.set_hexpand(True)
        head = Gtk.Box(spacing=12)
        head.append(_repo_icon_widget(page, repo, small=True))
        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        name = Gtk.Label(label=str(repo.get("name") or ""), xalign=0, css_classes=["heading"])
        name.set_ellipsize(Pango.EllipsizeMode.END)
        sub = Gtk.Label(label=str(repo.get("path") or ""), xalign=0, css_classes=["dim-label", "caption"])
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        text_box.append(name)
        text_box.append(sub)
        head.append(text_box)
        self.column.append(head)
        readme_card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=10,
            css_classes=["card", "ps5-git-card"],
        )
        heading = Gtk.Label(
            label=str(readme.get("name") or i18n.T("git.repo.readme")),
            xalign=0,
            css_classes=["heading"],
        )
        readme_card.append(heading)
        self._rebuild_body()
        readme_card.append(self.body_box)
        self.column.append(readme_card)
        self.scroller.set_child(self.column)
        self.set_child(self.scroller)

    def _rebuild_body(self) -> None:
        _clear(self.body_box)
        for markdown_widget in _build_readme(
            str(self.readme.get("text") or ""),
            raw_base=str(self.readme.get("raw_base") or ""),
            web_base=str(self.readme.get("web_base") or ""),
            page_url=str(self.repo.get("url") or self.readme.get("url") or ""),
            open_uri=open_uri,
            fetch_images=True,
            on_image_loaded=self._schedule_body_refresh,
        ):
            self.body_box.append(markdown_widget)

    def _schedule_body_refresh(self) -> None:
        if getattr(self, "_body_scheduled", False):
            return
        self._body_scheduled = True
        GLib.idle_add(self._refresh_body)

    def _refresh_body(self) -> bool:
        self._body_scheduled = False
        self._rebuild_body()
        return False


def _repo_icon_widget(page, repo: dict, small: bool = False) -> Gtk.Label:
    """Icône du dépôt (emoji + couleur personnalisés), sans la pastille serveur."""
    icon = Gtk.Label(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    icon.add_css_class("ps5-ftp-icon")
    icon.add_css_class("ps5-git-icon")
    if small:
        icon.add_css_class("small")
    icon.set_text(str(repo.get("icon") or DEFAULT_ICON))
    css = COLOR_CLASSES.get(str(repo.get("color") or ""))
    if css:
        icon.add_css_class(css)
    return icon


class CategoriesDialog(Adw.Window):
    """Gestion complète des catégories et sous-catégories."""

    def __init__(self, parent, page) -> None:
        super().__init__(
            transient_for=parent,
            modal=True,
            title=i18n.T("git.categories.manage"),
            default_width=600,
            default_height=620,
        )
        self.page = page
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        close_button = Gtk.Button(label=i18n.T("common.close"))
        close_button.connect("clicked", lambda *_: self.close())
        add_button = Gtk.Button(label=i18n.T("git.category.new"), icon_name="list-add-symbolic")
        add_button.add_css_class("suggested-action")
        add_button.connect("clicked", lambda *_: self.page._edit_category(None, on_done=self._fill))
        header.pack_start(close_button)
        header.pack_end(add_button)
        toolbar.add_top_bar(header)

        scroller = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=14, margin_bottom=16, margin_start=14, margin_end=14)
        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.append(self.list_box)
        scroller.set_child(outer)
        toolbar.set_content(scroller)
        self.set_content(toolbar)
        self._fill()

    def _fill(self) -> None:
        _clear(self.list_box)
        categories = self.page._categories
        flat = _flatten(categories)
        if not flat:
            self.list_box.append(
                Gtk.Label(
                    label=i18n.T("git.category.empty"),
                    wrap=True,
                    xalign=0,
                    css_classes=["dim-label"],
                    margin_top=12,
                    margin_bottom=12,
                )
            )
            return
        names = {str(entry.get("id") or ""): str(entry.get("name") or "") for entry in categories}
        for category, depth in flat:
            cat_id = str(category.get("id") or "")
            row = Gtk.Box(spacing=10, css_classes=["card", "ps5-git-row"], margin_top=2, margin_bottom=2)
            if depth:
                row.set_margin_start(depth * 18)
            row.append(_category_icon_widget(category, small=True))
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
            name = Gtk.Label(label=str(category.get("name") or ""), xalign=0, css_classes=["heading"])
            name.set_ellipsize(Pango.EllipsizeMode.END)
            parent_id = str(category.get("parent") or "")
            sub_text = f"{i18n.T('git.col.repo')}: {int(category.get('count') or 0)}"
            if parent_id:
                sub_text = f"{names.get(parent_id, '')} · {sub_text}"
            sub = Gtk.Label(label=sub_text, xalign=0, css_classes=["dim-label", "caption"])
            sub.set_ellipsize(Pango.EllipsizeMode.END)
            text.append(name)
            text.append(sub)
            row.append(text)
            row.append(icon_button("list-add-symbolic", i18n.T("git.category.sub"), lambda c=cat_id: self.page._edit_category(None, parent_id=c, on_done=self._fill), ["flat"]))
            row.append(icon_button("document-edit-symbolic", i18n.T("ftp.site.edit"), lambda c=category: self.page._edit_category(c, on_done=self._fill), ["flat"]))
            row.append(icon_button("user-trash-symbolic", i18n.T("git.category.delete"), lambda c=category: self.page._delete_category(c, on_done=self._fill), ["flat"]))
            self.list_box.append(row)


def _category_icon_widget(category: dict, small: bool = False) -> Gtk.Label:
    icon = Gtk.Label(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    icon.add_css_class("ps5-ftp-icon")
    icon.add_css_class("ps5-git-icon")
    if small:
        icon.add_css_class("small")
    icon.set_text(str(category.get("icon") or DEFAULT_CATEGORY_ICON))
    css = COLOR_CLASSES.get(str(category.get("color") or ""))
    if css:
        icon.add_css_class(css)
    return icon


# ----------------------------------------------------------------------- page
class GitPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title=i18n.T("nav.git"), tag="git")
        self.window = window
        self.controller = window.controller
        self.manager = window.controller.git
        self._repos: list[dict] = []
        self._categories: list[dict] = []
        self._tokens: list[dict] = []
        self._category = "all"
        self._provider = "all"
        self._filter = ""
        self._view_mode = "tiles"
        self._active_popover: Gtk.Popover | None = None

        self.search_entry: Gtk.SearchEntry | None = None
        self.provider_holder: Gtk.Box | None = None
        self.sidebar_holder: Gtk.Box | None = None
        self.content_holder: Gtk.Box | None = None
        self.count_label: Gtk.Label | None = None
        self.view_buttons: dict[str, Gtk.ToggleButton] = {}

        self.header_buttons = [
            ("list-add-symbolic", i18n.T("git.repo.new"), lambda: self._edit_repo(None)),
            ("folder-symbolic", i18n.T("git.categories.manage"), self._manage_categories),
            ("channel-secure-symbolic", i18n.T("git.tokens.manage"), self._manage_tokens),
            ("view-refresh-symbolic", i18n.T("git.repo.refresh_all"), self._refresh_all),
        ]

        self.page = WidePage()
        self.holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.page.add(self.holder)
        self.set_child(self.page)
        self._build()
        self.refresh()

    # ------------------------------------------------------------------ outils
    def _toast(self, message: str) -> None:
        self.window.toast(str(message))

    def _copy(self, text: str) -> None:
        value = str(text or "")
        try:
            clipboard = Gdk.Display.get_default().get_clipboard()
            clipboard.set(value)
        except Exception:  # noqa: BLE001
            pass
        self._toast(i18n.T("ftp.site.copied", text=value))

    def _chip(self, text: str, extra: list[str] | None = None) -> Gtk.Label:
        return Gtk.Label(label=text, css_classes=["caption", "ps5-ftp-chip"] + list(extra or []), valign=Gtk.Align.CENTER)

    def _provider_chip(self, provider: str) -> Gtk.Label:
        info = _provider(provider)
        return self._chip(f"{info['icon']} {info['label']}", ["ps5-git-provider", PROVIDER_CSS.get(provider, "p-github")])

    def _category_chip(self, category: dict) -> Gtk.Label:
        icon = str(category.get("icon") or DEFAULT_CATEGORY_ICON)
        chip = Gtk.Label(
            label=f"{icon} {category.get('name') or ''}",
            css_classes=["caption", "ps5-ftp-chip", "ps5-git-cat"],
            valign=Gtk.Align.CENTER,
        )
        chip.set_tooltip_text(str(category.get("name") or ""))
        return chip

    def _category_for(self, repo: dict) -> dict | None:
        key = str(repo.get("category") or "")
        for entry in self._categories:
            if str(entry.get("id") or "") == key:
                return entry
        return None

    def _repo_icon(self, repo: dict, small: bool = False) -> Gtk.Label:
        icon = _repo_icon_widget(self, repo, small=small)
        info = _provider(repo.get("provider"))
        icon.set_tooltip_text(f"{info['label']} · {repo.get('path') or ''}")
        return icon

    # ----------------------------------------------------------- menus popup
    def _fill_popover_box(self, popover: Gtk.Popover, box: Gtk.Box, items: list) -> None:
        _clear(box)
        for item in items:
            if item is None:
                box.append(Gtk.Separator(margin_top=4, margin_bottom=4))
                continue
            icon_name, label, callback = item[0], item[1], item[2]
            extra_css = item[3] if len(item) > 3 else None
            button = Gtk.Button(css_classes=["flat"])
            content = Gtk.Box(spacing=10)
            if icon_name:
                image = Gtk.Image.new_from_icon_name(icon_name)
                image.set_pixel_size(16)
                content.append(image)
            text = Gtk.Label(label=label, xalign=0, hexpand=True)
            content.append(text)
            button.set_child(content)
            if extra_css:
                button.add_css_class(extra_css)
            button.connect("clicked", lambda _b, cb=callback, pop=popover: _pop_and_call(pop, cb))
            box.append(button)

    def _make_popover(self, build_items) -> Gtk.Popover:
        popover = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        popover.set_child(box)

        def _on_show(*_args) -> None:
            self._fill_popover_box(popover, box, list(build_items() or []))

        popover.connect("show", _on_show)
        return popover

    def _menu_button(self, build_items, tooltip: str) -> Gtk.MenuButton:
        popover = self._make_popover(build_items)
        return Gtk.MenuButton(
            icon_name="view-more-symbolic",
            tooltip_text=tooltip,
            popover=popover,
            valign=Gtk.Align.CENTER,
            css_classes=["flat"],
        )

    def _popover_at(self, anchor: Gtk.Widget, build_items) -> None:
        if self._active_popover is not None:
            try:
                self._active_popover.popdown()
            except Exception:  # noqa: BLE001
                pass
            self._active_popover = None
        try:
            popover = self._make_popover(build_items)
            popover.set_parent(anchor)
            popover.connect("closed", lambda pop: self._drop_popover(pop))
            self._active_popover = popover
            popover.popup()
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _drop_popover(popover: Gtk.Popover) -> None:
        try:
            popover.unparent()
        except Exception:  # noqa: BLE001
            pass

    def _right_click(self, widget: Gtk.Widget, build_items) -> None:
        gesture = Gtk.GestureClick(button=3)
        gesture.connect("pressed", lambda *_a: self._popover_at(widget, build_items))
        widget.add_controller(gesture)

    def _double_click(self, widget: Gtk.Widget, callback) -> None:
        gesture = Gtk.GestureClick(button=1)

        def _on_pressed(gesture, n_press, _x, _y) -> None:
            if n_press != 2:
                return
            # Le clic est consommé, et la page s'ouvre une fois la séquence
            # de double-clic terminée : sinon la nouvelle page se refermait.
            try:
                gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            except Exception:  # noqa: BLE001
                pass
            GLib.idle_add(lambda cb=callback: (cb(), False)[1])

        gesture.connect("pressed", _on_pressed)
        widget.add_controller(gesture)

    # ------------------------------------------------------------------ données
    def refresh(self) -> None:
        """Recharge dépôts, catégories et jetons depuis le gestionnaire."""
        self._reload()

    def _reload(self) -> None:
        try:
            self._repos = self.manager.repos()
            self._categories = self.manager.categories()
            self._tokens = self.manager.tokens()
        except GitError:
            self._repos, self._categories, self._tokens = [], [], []
        valid = {"all", "fav", "none"} | {str(entry.get("id") or "") for entry in self._categories}
        if self._category not in valid:
            self._category = "all"
        if self._provider != "all" and self._provider not in PROVIDER_ORDER:
            self._provider = "all"
        self._render()

    # ------------------------------------------------------------------ rendu
    def _build(self) -> None:
        _clear(self.holder)

        top = Gtk.Box(spacing=8, margin_top=4)
        self.search_entry = Gtk.SearchEntry(placeholder_text=i18n.T("git.search"), hexpand=True, valign=Gtk.Align.CENTER)
        self.search_entry.set_text(self._filter)
        self.search_entry.connect("search-changed", self._on_search_changed)
        top.append(self.search_entry)

        switcher = Gtk.Box(css_classes=["linked"], valign=Gtk.Align.CENTER)
        self.view_buttons = {}
        for mode, icon_name, key in (
            ("tiles", "view-grid-symbolic", "ftp.view.tiles"),
            ("list", "view-list-symbolic", "ftp.view.list"),
            ("table", "view-dual-symbolic", "git.view.table"),
        ):
            button = Gtk.ToggleButton(icon_name=icon_name, tooltip_text=i18n.T(key))
            button.set_active(mode == self._view_mode)
            button.connect("toggled", self._on_view_toggled, mode)
            switcher.append(button)
            self.view_buttons[mode] = button
        top.append(switcher)

        new_button = Gtk.Button(label=i18n.T("git.repo.new"), icon_name="list-add-symbolic")
        new_button.add_css_class("suggested-action")
        new_button.set_valign(Gtk.Align.CENTER)
        new_button.connect("clicked", lambda *_: self._edit_repo(None))
        top.append(new_button)
        self.holder.append(top)

        self.provider_holder = Gtk.Box(spacing=6)
        self.holder.append(self.provider_holder)

        # Barre latérale à largeur fixe (comme le volet FTP) : la colonne de
        # contenu prend tout le reste, quelle que soit la vue choisie.
        body = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL, hexpand=True, vexpand=True)
        try:
            body.set_wide_handle(True)
            body.set_position(252)
            body.set_resize_start_child(False)
            body.set_shrink_start_child(False)
            body.set_resize_end_child(True)
        except Exception:  # noqa: BLE001
            pass
        sidebar_scroller = Gtk.ScrolledWindow(width_request=240)
        sidebar_scroller.set_hexpand(False)
        sidebar_scroller.set_margin_end(6)
        sidebar_scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.sidebar_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=2, margin_bottom=4)
        sidebar_scroller.set_child(self.sidebar_holder)
        body.set_start_child(sidebar_scroller)

        right = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            hexpand=True,
            margin_start=18,
            margin_end=6,
            margin_top=4,
            margin_bottom=8,
        )
        self.count_label = Gtk.Label(xalign=0, css_classes=["dim-label", "caption"], margin_bottom=2)
        right.append(self.count_label)
        self.content_holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True)
        right.append(self.content_holder)
        body.set_end_child(right)
        self.holder.append(body)

    def _render(self) -> None:
        if self.sidebar_holder is None or self.content_holder is None:
            return
        self._render_sidebar()
        self._render_providers()
        self._render_content()

    def _side_item(self, key: str, icon: str, text: str, count: int, menu_items=None) -> Gtk.Widget:
        row = Gtk.Box(spacing=4)
        button = Gtk.Button(css_classes=["flat", "ps5-git-side"])
        if key == self._category:
            button.add_css_class("active")
        content = Gtk.Box(spacing=8)
        icon_label = Gtk.Label(label=icon, width_chars=2, css_classes=["ps5-git-side-icon"])
        name = Gtk.Label(label=text, xalign=0, hexpand=True)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        counter = Gtk.Label(label=str(count), css_classes=["dim-label", "caption"])
        content.append(icon_label)
        content.append(name)
        content.append(counter)
        button.set_child(content)
        button.set_tooltip_text(text)
        button.connect("clicked", lambda *_, value=key: self._select_category(value))
        row.append(button)
        button.set_hexpand(True)
        if menu_items is not None:
            anchor = row
            row.append(self._menu_button(lambda a=anchor: menu_items(a), i18n.T("ftp.site.more")))
        return row

    def _select_category(self, key: str) -> None:
        self._category = key
        self._render_sidebar()
        self._render_content()

    def _render_sidebar(self) -> None:
        if self.sidebar_holder is None:
            return
        _clear(self.sidebar_holder)
        repos = self._repos
        pinned = [repo for repo in repos if repo.get("pinned")]
        uncategorized = [repo for repo in repos if not repo.get("category")]
        self.sidebar_holder.append(self._side_item("all", "🗂️", i18n.T("git.filter.all"), len(repos)))
        self.sidebar_holder.append(self._side_item("fav", "★", i18n.T("git.filter.favorites"), len(pinned)))
        self.sidebar_holder.append(self._side_item("none", "📭", i18n.T("git.filter.uncategorized"), len(uncategorized)))
        self.sidebar_holder.append(Gtk.Separator(margin_top=6, margin_bottom=6))

        head = Gtk.Box(spacing=6, margin_top=2)
        caption = Gtk.Label(label=i18n.T("git.filter.categories"), xalign=0, hexpand=True, css_classes=["dim-label", "caption"])
        head.append(caption)
        head.append(icon_button("list-add-symbolic", i18n.T("git.category.new"), lambda: self._edit_category(None), ["flat"]))
        self.sidebar_holder.append(head)

        flat = _flatten(self._categories)
        if not flat:
            hint = Gtk.Label(
                label=i18n.T("git.category.empty"),
                xalign=0,
                wrap=True,
                max_width_chars=26,
                css_classes=["dim-label", "caption"],
                margin_start=6,
                margin_end=6,
            )
            self.sidebar_holder.append(hint)
            return
        for category, depth in flat:
            cat_id = str(category.get("id") or "")
            item = self._side_item(
                cat_id,
                str(category.get("icon") or DEFAULT_CATEGORY_ICON),
                str(category.get("name") or ""),
                int(category.get("count") or 0),
                menu_items=lambda anchor, c=category: self._category_menu_items(c, anchor),
            )
            if depth:
                item.set_margin_start(depth * 14)
            self.sidebar_holder.append(item)

    def _render_providers(self) -> None:
        if self.provider_holder is None:
            return
        _clear(self.provider_holder)
        counts: dict[str, int] = {}
        for repo in self._repos:
            key = str(repo.get("provider") or "github")
            counts[key] = counts.get(key, 0) + 1
        buttons = [("all", f"🗂️ {i18n.T('git.filter.all')} · {len(self._repos)}")]
        for key in PROVIDER_ORDER:
            if counts.get(key):
                info = PROVIDERS[key]
                buttons.append((key, f"{info['icon']} {info['label']} · {counts[key]}"))
        for key, label in buttons:
            button = Gtk.Button(label=label, css_classes=["ps5-git-chip"])
            if key == self._provider:
                button.add_css_class("active")
            button.connect("clicked", lambda _b, value=key: self._select_provider(value))
            self.provider_holder.append(button)

    def _select_provider(self, key: str) -> None:
        self._provider = key
        self._render_providers()
        self._render_content()

    def _on_search_changed(self, entry) -> None:
        self._filter = str(entry.get_text() or "")
        self._render_content()

    def _on_view_toggled(self, button, mode: str) -> None:
        if not button.get_active():
            return
        self._view_mode = mode
        for other_mode, other in self.view_buttons.items():
            if other_mode != mode:
                other.set_active(False)
        self._render_content()

    def _visible_repos(self) -> list[dict]:
        wanted: set[str] | None = None
        if self._category == "fav":
            repos = [repo for repo in self._repos if repo.get("pinned")]
        elif self._category == "none":
            repos = [repo for repo in self._repos if not repo.get("category")]
        elif self._category == "all":
            repos = list(self._repos)
        else:
            wanted = _descendants(self._categories, self._category)
            repos = [repo for repo in self._repos if str(repo.get("category") or "") in wanted]
        if self._provider != "all":
            repos = [repo for repo in repos if str(repo.get("provider") or "github") == self._provider]
        query = self._filter.strip().lower()
        if query:
            result = []
            for repo in repos:
                cat = self._category_for(repo)
                haystack = " ".join(
                    str(value or "")
                    for value in (
                        repo.get("name"),
                        repo.get("path"),
                        repo.get("description"),
                        _provider(repo.get("provider"))["label"],
                        cat.get("name") if cat else "",
                        repo.get("latest_tag"),
                        repo.get("language"),
                    )
                ).lower()
                if query in haystack:
                    result.append(repo)
            repos = result
        return repos

    def _render_content(self) -> None:
        if self.content_holder is None:
            return
        _clear(self.content_holder)
        repos = self._visible_repos()
        if self.count_label is not None:
            self.count_label.set_text(i18n.T("git.count", count=len(repos)))
        if not self._repos:
            self.content_holder.append(self._empty_state())
            return
        if not repos:
            self.content_holder.append(
                Gtk.Label(label=i18n.T("git.filter.empty"), css_classes=["dim-label"], margin_top=24, margin_bottom=24)
            )
            return
        if self._view_mode == "list":
            listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
            for repo in repos:
                listbox.append(self._repo_row(repo))
            self.content_holder.append(listbox)
        elif self._view_mode == "table":
            self.content_holder.append(self._table(repos))
        else:
            flow = Gtk.FlowBox()
            flow.set_selection_mode(Gtk.SelectionMode.NONE)
            flow.set_homogeneous(True)
            flow.set_valign(Gtk.Align.START)
            flow.set_hexpand(True)
            flow.set_column_spacing(14)
            flow.set_row_spacing(14)
            flow.set_margin_top(4)
            try:
                flow.set_min_children_per_line(1)
                flow.set_max_children_per_line(3)
            except Exception:  # noqa: BLE001
                pass
            for repo in repos:
                flow.append(self._repo_card(repo))
            self.content_holder.append(flow)

    def _empty_state(self) -> Gtk.Widget:
        empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, css_classes=["card"], margin_top=8, margin_bottom=8)
        empty.set_halign(Gtk.Align.CENTER)
        empty.set_valign(Gtk.Align.START)
        empty.set_margin_top(24)
        art = Gtk.Label(label="⑂", css_classes=["ps5-ftp-empty-art", "ps5-git-empty-art"])
        title = Gtk.Label(label=i18n.T("git.empty.title"), css_classes=["title-3"])
        sub = Gtk.Label(
            label=i18n.T("git.empty.sub"),
            css_classes=["dim-label"],
            wrap=True,
            justify=Gtk.Justification.CENTER,
            max_width_chars=46,
        )
        add_button = Gtk.Button(label=i18n.T("git.repo.new"), icon_name="list-add-symbolic")
        add_button.add_css_class("suggested-action")
        add_button.set_halign(Gtk.Align.CENTER)
        add_button.connect("clicked", lambda *_: self._edit_repo(None))
        for widget in (art, title, sub, add_button):
            empty.append(widget)
        wrapper = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        wrapper.set_halign(Gtk.Align.CENTER)
        wrapper.set_hexpand(True)
        wrapper.append(empty)
        return wrapper

    # ------------------------------------------------------------- lignes/cartes
    def _tags_box(self, repo: dict) -> Gtk.Widget:
        tags = Gtk.Box(spacing=6)
        tags.append(self._provider_chip(str(repo.get("provider") or "github")))
        category = self._category_for(repo)
        if category is not None:
            tags.append(self._category_chip(category))
        if repo.get("pinned"):
            tags.append(self._chip("★", ["ps5-git-pin"]))
        if repo.get("has_token"):
            tags.append(self._chip("🔑", ["ps5-git-kept"]))
        if repo.get("language"):
            tags.append(self._chip(str(repo.get("language"))))
        return tags

    def _release_summary(self, repo: dict) -> Gtk.Widget:
        box = Gtk.Box(spacing=8)
        tag = str(repo.get("latest_tag") or "")
        if repo.get("fetch_error"):
            error = Gtk.Label(label=f"⚠ {repo['fetch_error']}", xalign=0, css_classes=["dim-label", "caption", "ps5-git-error"])
            error.set_ellipsize(Pango.EllipsizeMode.END)
            error.set_hexpand(True)
            box.append(error)
            return box
        if not repo.get("fetched_at") and not tag:
            label = Gtk.Label(label=i18n.T("git.repo.not_fetched"), xalign=0, css_classes=["dim-label", "caption"])
            box.append(label)
            return box
        if not tag:
            box.append(Gtk.Label(label=i18n.T("git.repo.no_release"), xalign=0, css_classes=["dim-label", "caption"]))
            return box
        box.append(Gtk.Label(label=tag, css_classes=["caption", "ps5-git-tag"]))
        date_text = _date(repo.get("latest_published"))
        if date_text:
            box.append(Gtk.Label(label=date_text, css_classes=["dim-label", "caption"]))
        count = int(repo.get("release_count") or 0)
        if count > 1:
            box.append(Gtk.Label(label=f"· {count} {i18n.T('git.repo.releases').lower()}", css_classes=["dim-label", "caption"]))
        return box

    def _repo_card(self, repo: dict) -> Gtk.Widget:
        card = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            css_classes=["card", "ps5-git-card"],
            width_request=280,
            hexpand=True,
        )
        top = Gtk.Box(spacing=12)
        top.append(self._repo_icon(repo))
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True)
        name = Gtk.Label(label=str(repo.get("name") or ""), xalign=0, css_classes=["heading"])
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_tooltip_text(str(repo.get("name") or ""))
        sub = Gtk.Label(label=str(repo.get("path") or repo.get("host") or ""), xalign=0, css_classes=["dim-label", "caption"])
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        sub.set_tooltip_text(str(repo.get("path") or repo.get("host") or ""))
        text.append(name)
        text.append(sub)
        top.append(text)
        if repo.get("pinned"):
            star = Gtk.Button(label="★", tooltip_text=i18n.T("git.repo.unpin"), css_classes=["flat", "ps5-git-star"], valign=Gtk.Align.START)
            star.connect("clicked", lambda *_, r=repo: self._toggle_pin(r))
            top.append(star)
        anchor = card
        top.append(self._menu_button(lambda a=anchor, r=repo: self._repo_menu_items(r, a), i18n.T("ftp.site.more")))
        card.append(top)
        desc_text = str(repo.get("description") or "").strip()
        desc = Gtk.Label(
            label=desc_text or str(repo.get("path") or ""),
            xalign=0,
            wrap=True,
            lines=2,
            ellipsize=Pango.EllipsizeMode.END,
            max_width_chars=42,
            css_classes=["dim-label", "caption"],
            tooltip_text=desc_text or None,
        )
        card.append(desc)
        card.append(self._tags_box(repo))
        card.append(self._release_summary(repo))
        actions = Gtk.Box(spacing=6)
        releases_button = Gtk.Button(label=i18n.T("git.repo.releases"), icon_name="tag-symbolic")
        releases_button.add_css_class("suggested-action")
        releases_button.set_hexpand(True)
        releases_button.connect("clicked", lambda *_, r=repo: self._open_releases(r))
        actions.append(releases_button)
        actions.append(icon_button("document-edit-symbolic", i18n.T("git.repo.edit"), lambda r=repo: self._edit_repo(r)))
        card.append(actions)
        self._right_click(card, lambda r=repo, a=card: self._repo_menu_items(r, a))
        self._double_click(card, lambda r=repo: self._open_detail(r))
        return card

    def _repo_row(self, repo: dict) -> Gtk.ListBoxRow:
        row = Gtk.ListBoxRow(activatable=False)
        box = Gtk.Box(spacing=14, margin_start=16, margin_end=14, margin_top=12, margin_bottom=12, hexpand=True)
        box.append(self._repo_icon(repo, small=True))

        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True, valign=Gtk.Align.CENTER)
        name = Gtk.Label(label=str(repo.get("name") or ""), xalign=0, css_classes=["heading"])
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_tooltip_text(str(repo.get("name") or ""))
        text.append(name)
        path_text = str(repo.get("path") or repo.get("host") or "")
        path = Gtk.Label(label=path_text, xalign=0, css_classes=["dim-label", "caption"])
        path.set_ellipsize(Pango.EllipsizeMode.END)
        path.set_tooltip_text(path_text)
        text.append(path)
        desc_text = str(repo.get("description") or "").strip()
        if desc_text:
            desc = Gtk.Label(label=desc_text, xalign=0, css_classes=["dim-label", "caption"])
            desc.set_ellipsize(Pango.EllipsizeMode.END)
            desc.set_tooltip_text(desc_text)
            text.append(desc)
        text.append(self._tags_box(repo))
        box.append(text)

        meta = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER, width_request=150)
        meta.set_size_request(150, -1)
        if repo.get("fetch_error"):
            err = Gtk.Label(label=f"⚠ {repo['fetch_error']}", xalign=1, css_classes=["dim-label", "caption", "ps5-git-error"])
            err.set_ellipsize(Pango.EllipsizeMode.END)
            err.set_tooltip_text(str(repo.get("fetch_error") or ""))
            meta.append(err)
        elif repo.get("latest_tag"):
            tag = Gtk.Label(label=str(repo["latest_tag"]), halign=Gtk.Align.END, css_classes=["caption", "ps5-git-tag"])
            meta.append(tag)
            date_text = _date(repo.get("latest_published"))
            if date_text:
                meta.append(Gtk.Label(label=date_text, xalign=1, css_classes=["dim-label", "caption"]))
            releases = repo.get("releases") or []
            asset_count = len(releases[0].get("assets") or []) if releases else 0
            details = [i18n.T("git.repo.releases")]
            if asset_count:
                details.append(i18n.T("git.repo.assets", count=asset_count))
            meta.append(Gtk.Label(label=" · ".join(details), xalign=1, css_classes=["dim-label", "caption"]))
        else:
            meta.append(
                Gtk.Label(
                    label=i18n.T("git.repo.no_release") if repo.get("fetched_at") else i18n.T("git.repo.not_fetched"),
                    xalign=1,
                    css_classes=["dim-label", "caption"],
                )
            )
        box.append(meta)

        actions = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER)
        releases_button = Gtk.Button(label=i18n.T("git.repo.releases"), icon_name="tag-symbolic")
        releases_button.add_css_class("suggested-action")
        releases_button.set_valign(Gtk.Align.CENTER)
        releases_button.connect("clicked", lambda *_, r=repo: self._open_releases(r))
        actions.append(releases_button)
        actions.append(icon_button("document-edit-symbolic", i18n.T("git.repo.edit"), lambda r=repo: self._edit_repo(r)))
        actions.append(self._menu_button(lambda r=repo, a=row: self._repo_menu_items(r, a), i18n.T("ftp.site.more")))
        box.append(actions)

        row.set_child(box)
        self._right_click(row, lambda r=repo, a=row: self._repo_menu_items(r, a))
        self._double_click(row, lambda r=repo: self._open_detail(r))
        return row

    def _table(self, repos: list[dict]) -> Gtk.Widget:
        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        header = Gtk.ListBoxRow(activatable=False)
        head_box = Gtk.Box(spacing=12, margin_start=16, margin_end=14, margin_top=8, margin_bottom=8)
        head_box.set_hexpand(True)

        def _head(text: str, width: int = 0, expand: bool = False) -> Gtk.Label:
            label = Gtk.Label(label=text, xalign=0, css_classes=["dim-label", "caption"], hexpand=expand)
            if width:
                label.set_size_request(width, -1)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            return label

        head_box.append(_head(i18n.T("git.col.repo"), expand=True))
        head_box.append(_head(i18n.T("git.col.server"), 88))
        head_box.append(_head(i18n.T("git.col.category"), 88))
        head_box.append(_head(i18n.T("git.col.release"), 104))
        head_box.append(_head(i18n.T("git.col.assets"), 60))
        head_box.append(_head(i18n.T("git.col.actions"), 110))
        header.set_child(head_box)
        listbox.append(header)

        for repo in repos:
            row = Gtk.ListBoxRow(activatable=False)
            box = Gtk.Box(spacing=12, margin_start=16, margin_end=14, margin_top=10, margin_bottom=10, hexpand=True)
            repo_box = Gtk.Box(spacing=10, hexpand=True)
            repo_box.append(self._repo_icon(repo, small=True))
            repo_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
            name = Gtk.Label(label=str(repo.get("name") or ""), xalign=0, css_classes=["heading"])
            name.set_ellipsize(Pango.EllipsizeMode.END)
            name.set_tooltip_text(str(repo.get("name") or ""))
            path = Gtk.Label(label=str(repo.get("path") or ""), xalign=0, css_classes=["dim-label", "caption"])
            path.set_ellipsize(Pango.EllipsizeMode.END)
            path.set_tooltip_text(str(repo.get("path") or ""))
            repo_text.append(name)
            repo_text.append(path)
            repo_box.append(repo_text)
            box.append(repo_box)

            server = self._provider_chip(str(repo.get("provider") or "github"))
            server.set_size_request(88, -1)
            server.set_halign(Gtk.Align.START)
            box.append(server)

            category = self._category_for(repo)
            if category is not None:
                chip = self._category_chip(category)
                chip.set_size_request(88, -1)
                chip.set_halign(Gtk.Align.START)
                box.append(chip)
            else:
                none = Gtk.Label(label="—", xalign=0, css_classes=["dim-label", "caption"])
                none.set_size_request(88, -1)
                box.append(none)

            release_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            release_box.set_size_request(104, -1)
            if repo.get("fetch_error"):
                err = Gtk.Label(label=f"⚠ {repo['fetch_error']}", xalign=0, css_classes=["dim-label", "caption", "ps5-git-error"])
                err.set_ellipsize(Pango.EllipsizeMode.END)
                err.set_tooltip_text(str(repo.get("fetch_error") or ""))
                release_box.append(err)
            elif repo.get("latest_tag"):
                release_box.append(Gtk.Label(label=str(repo["latest_tag"]), xalign=0, css_classes=["caption", "ps5-git-tag"]))
                if repo.get("latest_published"):
                    release_box.append(Gtk.Label(label=_date(repo.get("latest_published")), xalign=0, css_classes=["dim-label", "caption"]))
            else:
                release_box.append(
                    Gtk.Label(
                        label=i18n.T("git.repo.no_release") if repo.get("fetched_at") else i18n.T("git.repo.not_fetched"),
                        xalign=0,
                        css_classes=["dim-label", "caption"],
                    )
                )
            box.append(release_box)

            releases = repo.get("releases") or []
            asset_count = len(releases[0].get("assets") or []) if releases else 0
            assets = Gtk.Label(
                label=i18n.T("git.repo.assets", count=asset_count) if releases else "—",
                xalign=0,
                css_classes=["dim-label", "caption"],
            )
            assets.set_size_request(60, -1)
            box.append(assets)

            actions = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER)
            actions.set_size_request(110, -1)
            actions.append(icon_button("tag-symbolic", i18n.T("git.repo.releases"), lambda r=repo: self._open_releases(r), ["flat"]))
            actions.append(icon_button("document-edit-symbolic", i18n.T("git.repo.edit"), lambda r=repo: self._edit_repo(r), ["flat"]))
            actions.append(self._menu_button(lambda r=repo, a=row: self._repo_menu_items(r, a), i18n.T("ftp.site.more")))
            box.append(actions)
            row.set_child(box)
            self._right_click(row, lambda r=repo, a=row: self._repo_menu_items(r, a))
            self._double_click(row, lambda r=repo: self._open_detail(r))
            listbox.append(row)

        listbox.set_hexpand(True)
        listbox.set_valign(Gtk.Align.START)
        # Pas de volet défilant interne : la page WidePage défile déjà, et un
        # ScrolledWindow imbriqué écrasait la hauteur des lignes du tableau.
        return listbox

    # ----------------------------------------------------------- menus actions
    def _repo_menu_items(self, repo: dict, anchor: Gtk.Widget) -> list:
        pinned = bool(repo.get("pinned"))
        return [
            ("dialog-information-symbolic", i18n.T("git.repo.detail"), lambda r=repo: self._open_detail(r)),
            ("tag-symbolic", i18n.T("git.repo.releases"), lambda r=repo: self._open_releases(r)),
            ("view-refresh-symbolic", i18n.T("ftp.refresh"), lambda r=repo: self._refresh_repo(r)),
            ("document-edit-symbolic", i18n.T("git.repo.edit"), lambda r=repo: self._edit_repo(r)),
            ("edit-copy-symbolic", i18n.T("git.repo.duplicate"), lambda r=repo: self._duplicate_repo(r)),
            (
                "starred-symbolic" if pinned else "non-starred-symbolic",
                i18n.T("git.repo.unpin" if pinned else "git.repo.pin"),
                lambda r=repo: self._toggle_pin(r),
            ),
            (
                "folder-symbolic",
                i18n.T("git.repo.move") + "  ▸",
                lambda r=repo, a=anchor: self._popover_at(a, lambda: self._move_menu_items(r, a)),
            ),
            ("edit-copy-symbolic", i18n.T("git.repo.copy_url"), lambda r=repo: self._copy(str(r.get("url") or ""))),
            (
                "edit-copy-symbolic",
                i18n.T("git.repo.copy_clone"),
                lambda r=repo: self._copy(f"git clone {r.get('clone_url') or ''}"),
            ),
            ("web-browser-symbolic", i18n.T("git.repo.open"), lambda r=repo: open_uri(str(r.get("url") or ""))),
            None,
            ("user-trash-symbolic", i18n.T("git.repo.delete"), lambda r=repo: self._delete_repo(r), "destructive-action"),
        ]

    def _move_menu_items(self, repo: dict, anchor: Gtk.Widget) -> list:
        current = str(repo.get("category") or "")
        items: list = []
        prefix = "✓ " if current == "" else "     "
        items.append(("", prefix + i18n.T("git.repo.category.none"), lambda r=repo: self._move_repo(r, "")))
        flat = _flatten(self._categories)
        if flat:
            items.append(None)
        for category, depth in flat:
            cat_id = str(category.get("id") or "")
            mark = "✓ " if current == cat_id else "     "
            indent = "  " * depth
            icon = str(category.get("icon") or DEFAULT_CATEGORY_ICON)
            items.append(
                ("", f"{mark}{indent}{icon} {category.get('name') or ''}", lambda r=repo, c=category: self._move_repo(r, str(c.get("id") or "")))
            )
        return items

    def _category_menu_items(self, category: dict, anchor: Gtk.Widget) -> list:
        cat_id = str(category.get("id") or "")
        return [
            ("list-add-symbolic", i18n.T("git.category.sub"), lambda c=cat_id: self._edit_category(None, parent_id=c)),
            ("document-edit-symbolic", i18n.T("git.category.edit"), lambda c=category: self._edit_category(c)),
            None,
            ("user-trash-symbolic", i18n.T("git.category.delete"), lambda c=category: self._delete_category(c), "destructive-action"),
        ]

    # --------------------------------------------------------------- actions
    def _edit_repo(self, repo: dict | None) -> None:
        full = None
        if repo is not None:
            try:
                full = self.manager.repo(str(repo.get("id") or ""))
            except GitError as exc:
                self._toast(str(exc))
                return

        def save(data: dict) -> bool:
            try:
                self.manager.save_repo(data)
            except GitError as exc:
                self._toast(str(exc))
                return False
            self._reload()
            self._toast(i18n.T("git.repo.saved"))
            return True

        dialog = RepoDialog(self.window, self, full, save)
        dialog.present()

    def _duplicate_repo(self, repo: dict) -> None:
        try:
            self.manager.duplicate_repo(str(repo.get("id") or ""))
        except GitError as exc:
            self._toast(str(exc))
            return
        self._reload()
        self._toast(i18n.T("git.repo.duplicated"))

    def _delete_repo(self, repo: dict) -> None:
        name = str(repo.get("name") or repo.get("path") or "")
        repo_id = str(repo.get("id") or "")

        def remove() -> None:
            try:
                self.manager.delete_repo(repo_id)
            except GitError as exc:
                self._toast(str(exc))
                return
            self._reload()
            self._toast(i18n.T("git.repo.deleted", name=name))

        self.window.confirm(
            i18n.T("git.repo.delete.title"),
            i18n.T("git.repo.delete.body", name=name),
            i18n.T("git.repo.delete"),
            remove,
        )

    def _toggle_pin(self, repo: dict) -> None:
        repo_id = str(repo.get("id") or "")
        try:
            current = self.manager.repo(repo_id)
        except GitError as exc:
            self._toast(str(exc))
            return
        pinned = not bool(current.get("pinned"))
        try:
            self.manager.set_pinned(repo_id, pinned)
        except GitError as exc:
            self._toast(str(exc))
            return
        self._reload()
        self._toast(i18n.T("git.repo.pinned.done" if pinned else "git.repo.unpinned.done"))

    def _move_repo(self, repo: dict, category_id: str) -> None:
        try:
            self.manager.move_repo(str(repo.get("id") or ""), category_id)
        except GitError as exc:
            self._toast(str(exc))
            return
        self._reload()
        if not category_id:
            self._toast(i18n.T("git.repo.moved.none"))
        else:
            target = next((entry for entry in self._categories if str(entry.get("id") or "") == category_id), None)
            self._toast(i18n.T("git.repo.moved", category=str((target or {}).get("name") or "")))

    def _refresh_repo(self, repo: dict) -> None:
        repo_id = str(repo.get("id") or "")
        name = str(repo.get("name") or "")
        self._toast(i18n.T("git.repo.refreshing"))

        def worker() -> None:
            try:
                self.manager.refresh_repo(repo_id)
            except GitError as exc:
                GLib.idle_add(self._refresh_repo_done, False, name, str(exc))
                return
            GLib.idle_add(self._refresh_repo_done, True, name, "")

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_repo_done(self, ok: bool, name: str, error: str) -> bool:
        self._reload()
        if ok:
            self._toast(i18n.T("git.repo.refreshed", name=name))
        else:
            self._toast(f"{name}: {error}")
        return False

    def _refresh_all(self) -> None:
        if not self._repos:
            self._toast(i18n.T("git.repo.refresh_all"))
            return
        self._toast(i18n.T("git.repo.refreshing"))

        def worker() -> None:
            result = self.manager.refresh_all()
            GLib.idle_add(self._refresh_all_done, int(result.get("ok") or 0), len(result.get("errors") or []))

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_all_done(self, ok: int, failed: int) -> bool:
        self._reload()
        if failed:
            self._toast(i18n.T("git.repo.refresh_all.errors", ok=ok, count=failed))
        else:
            self._toast(i18n.T("git.repo.refresh_all.done", ok=ok))
        return False

    def _open_detail(self, repo: dict) -> None:
        repo_id = str(repo.get("id") or "")
        try:
            visible = self.window.nav.get_visible_page()
        except Exception:  # noqa: BLE001
            visible = None
        if (
            getattr(visible, "tag", "") == "git-repo"
            and str(getattr(visible, "repo_id", "")) == repo_id
        ):
            return
        try:
            full = self.manager.repo(repo_id)
        except GitError as exc:
            self._toast(str(exc))
            return
        self.window.open_page(RepoDetailPage(self.window, self, full))

    def _open_releases(self, repo: dict) -> None:
        try:
            full = self.manager.repo(str(repo.get("id") or ""))
        except GitError as exc:
            self._toast(str(exc))
            return
        self.window.open_page(RepoReleasesPage(self.window, self, full))

    # ------------------------------------------------------------ catégories
    def _manage_categories(self) -> None:
        dialog = CategoriesDialog(self.window, self)
        dialog.present()

    def _edit_category(self, category: dict | None, parent_id: str = "", on_done=None) -> None:
        dialog = CategoryDialog(self.window, self, category, parent_id=parent_id, on_save=on_done)
        dialog.present()

    def _delete_category(self, category: dict, on_done=None) -> None:
        name = str(category.get("name") or "")
        cat_id = str(category.get("id") or "")

        def remove() -> None:
            try:
                self.manager.delete_category(cat_id)
            except GitError as exc:
                self._toast(str(exc))
                return
            self._reload()
            self._toast(i18n.T("git.category.deleted"))
            if on_done is not None:
                on_done()

        self.window.confirm(
            i18n.T("git.category.delete.title"),
            i18n.T("git.category.delete.body", name=name),
            i18n.T("git.category.delete"),
            remove,
        )

    # ---------------------------------------------------------------- jetons
    def _manage_tokens(self) -> None:
        dialog = TokensDialog(self.window, self)
        dialog.present()
