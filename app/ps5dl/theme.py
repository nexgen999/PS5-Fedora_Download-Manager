"""Thème de l'application : clair / sombre / système, accent, densité, animations, RTL."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from . import i18n  # noqa: E402

# Couleur d'accent : (fond, texte sur le fond).
ACCENTS: dict[str, tuple[str, str]] = {
    "blue": ("#3584e4", "#ffffff"),
    "teal": ("#2190a4", "#ffffff"),
    "green": ("#3a944a", "#ffffff"),
    "yellow": ("#c88800", "#000000"),
    "orange": ("#ed5b00", "#ffffff"),
    "red": ("#e62d42", "#ffffff"),
    "pink": ("#d56199", "#ffffff"),
    "purple": ("#9141ac", "#ffffff"),
}

COMPACT_CSS = """
.compact list > row,
.compact preferencesgroup row {
  min-height: 32px;
}
.compact .navigation-sidebar > row {
  padding-top: 4px;
  padding-bottom: 4px;
}
"""

TERMINAL_CSS = """
.ps5-term-header {
  padding: 8px 10px;
}
.ps5-term-title {
  font-weight: 600;
}
.ps5-terminal-view {
  font-family: "DejaVu Sans Mono", "Liberation Mono", monospace;
  font-size: 0.92em;
}
.ps5-img-toolbar {
  padding: 8px;
}
.ps5-version-pill {
  padding: 3px 10px;
  border-radius: 999px;
  background-color: alpha(currentColor, 0.09);
  font-weight: 600;
}
.ps5-term-input {
  padding: 8px 10px;
}
.ps5-progress-paused progress {
  background-color: @warning_color;
}
.ps5-progress-done progress {
  background-color: @success_color;
}
.ps5-progress-error progress {
  background-color: @error_color;
}
.ps5-progress-running progress {
  background-color: @accent_bg_color;
}
.ps5-ftp-icon {
  min-width: 42px;
  min-height: 42px;
  padding: 6px;
  border-radius: 12px;
  font-size: 20px;
  background-color: alpha(@accent_bg_color, 0.14);
  color: @accent_color;
}
.ps5-ftp-icon.small {
  min-width: 30px;
  min-height: 30px;
  padding: 4px;
  font-size: 16px;
  border-radius: 10px;
}
.ps5-ftp-icon.c-blue { background-color: alpha(#3584e4, 0.18); color: #3584e4; }
.ps5-ftp-icon.c-violet { background-color: alpha(#8b6cf6, 0.20); color: #8b6cf6; }
.ps5-ftp-icon.c-rose { background-color: alpha(#e0567a, 0.20); color: #e0567a; }
.ps5-ftp-icon.c-amber { background-color: alpha(#f0a020, 0.22); color: #c47f07; }
.ps5-ftp-icon.c-green { background-color: alpha(#26a269, 0.18); color: #26a269; }
.ps5-ftp-icon.c-teal { background-color: alpha(#14a3b8, 0.20); color: #14a3b8; }
.ps5-ftp-icon.c-slate { background-color: alpha(#64748b, 0.20); color: #64748b; }
.ps5-ftp-card {
  padding: 14px;
}
.ps5-ftp-chip {
  padding: 1px 8px;
  border-radius: 999px;
  background-color: alpha(currentColor, 0.08);
}
.ps5-ftp-mode {
  padding: 1px 6px;
  border-radius: 6px;
  background-color: alpha(currentColor, 0.07);
  font-family: "DejaVu Sans Mono", monospace;
}
.ps5-ftp-empty-art {
  font-size: 40px;
}
.ps5-git-icon {
  border-radius: 12px;
}
.ps5-git-icon.small {
  border-radius: 9px;
}
.ps5-git-empty-art {
  font-size: 44px;
  color: @accent_color;
}
.ps5-git-tag {
  padding: 1px 8px;
  border-radius: 7px;
  background-color: alpha(@accent_bg_color, 0.16);
  color: @accent_color;
  font-family: "DejaVu Sans Mono", monospace;
  font-weight: 600;
}
.ps5-git-card {
  padding: 16px;
}
.ps5-git-release {
  padding: 14px;
}
.ps5-git-row {
  padding: 8px 10px;
}
.ps5-git-notes {
  padding: 8px 10px;
  border-radius: 9px;
  background-color: alpha(currentColor, 0.05);
}
.ps5-git-readme {
  font-family: "DejaVu Sans Mono", "Liberation Mono", monospace;
  font-size: 0.92em;
  padding: 4px 2px;
}
.md-heading { font-weight: 700; }
.md-h1 { font-size: 1.55em; }
.md-h2 { font-size: 1.3em; }
.md-h3 { font-size: 1.12em; }
.md-h4, .md-h5, .md-h6 { font-size: 1em; }
.md-hr { margin-top: 4px; margin-bottom: 4px; opacity: 0.5; }
.md-code {
  font-family: "DejaVu Sans Mono", "Liberation Mono", monospace;
  font-size: 0.9em;
  padding: 10px 12px;
  border-radius: 8px;
  background-color: alpha(currentColor, 0.07);
}
.md-quote {
  border-left: 3px solid alpha(currentColor, 0.35);
  padding-left: 12px;
  opacity: 0.95;
}
.md-bullet { opacity: 0.75; }
.md-img-alt {
  padding: 4px 10px;
  border-radius: 6px;
  background-color: alpha(currentColor, 0.08);
  font-size: 0.9em;
}
.md-img-link { text-decoration: underline; }
.md-images { margin-top: 2px; margin-bottom: 2px; }
.md-th { font-weight: 700; }
.md-th, .md-td { padding: 7px 10px; }
.md-table-wrap {
  border: 1px solid alpha(currentColor, 0.16);
  border-radius: 8px;
  padding: 4px;
}
.md-preview { opacity: 0.96; }
.ps5-git-asset {
  padding: 6px 8px;
  border-radius: 9px;
  background-color: alpha(currentColor, 0.05);
}
.ps5-git-error {
  color: @error_color;
}
.ps5-git-side {
  padding: 8px 10px;
  border-radius: 8px;
  font-weight: 400;
}
.ps5-git-side.active {
  background-color: alpha(@accent_bg_color, 0.16);
  color: @accent_color;
  font-weight: 600;
}
.ps5-git-side-icon {
  font-size: 15px;
}
.ps5-git-chip {
  padding: 4px 12px;
  border-radius: 999px;
}
.ps5-git-chip.active {
  background-color: alpha(@accent_bg_color, 0.18);
  color: @accent_color;
  font-weight: 600;
}
.ps5-git-provider {
  font-weight: 600;
}
.ps5-git-provider.p-github {
  background-color: alpha(#24292f, 0.12);
}
.ps5-git-provider.p-gitlab {
  background-color: alpha(#e24329, 0.16);
  color: #c2371f;
}
.ps5-git-provider.p-gitea {
  background-color: alpha(#2f9e44, 0.16);
  color: #237a35;
}
.ps5-git-provider.p-forgejo {
  background-color: alpha(#6b46d6, 0.16);
  color: #5a3ac0;
}
.ps5-git-cat {
  background-color: alpha(@accent_bg_color, 0.12);
}
.ps5-git-pin {
  color: @warning_color;
  font-weight: 700;
}
.ps5-git-kept {
  color: @accent_color;
}
.ps5-git-star {
  color: @warning_color;
  font-weight: 700;
}
"""


def build_css(accent: str, compact: bool) -> str:
    parts: list[str] = []
    if accent in ACCENTS:
        background, foreground = ACCENTS[accent]
        parts.append(
            f"@define-color accent_bg_color {background};\n"
            f"@define-color accent_color {background};\n"
            f"@define-color accent_fg_color {foreground};\n"
        )
    parts.append(TERMINAL_CSS)
    if compact:
        parts.append(COMPACT_CSS)
    return "\n".join(parts)


class ThemeSync:
    """Applique la configuration à l'interface (peut être rappelé à chaque changement)."""

    def __init__(self) -> None:
        self._provider = None

    def apply(self, controller) -> None:
        config = controller.config
        scheme_name = str(config.get("theme") or "system")
        schemes = {
            "light": Adw.ColorScheme.FORCE_LIGHT,
            "dark": Adw.ColorScheme.FORCE_DARK,
            "system": Adw.ColorScheme.DEFAULT,
        }
        try:
            Adw.StyleManager.get_default().set_color_scheme(
                schemes.get(scheme_name, Adw.ColorScheme.DEFAULT)
            )
        except Exception:  # noqa: BLE001
            pass
        settings = Gtk.Settings.get_default()
        if settings is not None:
            try:
                settings.set_property("gtk-enable-animations", bool(config.get("animations")))
            except Exception:  # noqa: BLE001
                pass
        display = Gdk.Display.get_default()
        if display is None:
            return
        if self._provider is not None:
            try:
                Gtk.StyleContext.remove_provider_for_display(display, self._provider)
            except Exception:  # noqa: BLE001
                pass
        accent = str(config.get("accent") or "system")
        compact = str(config.get("density") or "comfortable") == "compact"
        css = build_css(accent, compact).encode("utf-8")
        provider = Gtk.CssProvider()
        try:
            provider.load_from_data(css, -1)
        except TypeError:
            provider.load_from_data(css)
        except Exception:  # noqa: BLE001
            return
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self._provider = provider
        Gtk.Widget.set_default_direction(
            Gtk.TextDirection.RTL if i18n.is_rtl() else Gtk.TextDirection.LTR
        )
