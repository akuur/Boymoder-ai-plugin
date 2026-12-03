"""Boymoder Pet Options window — sidebar layout, frosted glass, live animated previews."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from boymoder_pet import APP_ID, APP_NAME, __version__
from boymoder_pet.autostart import (
    AutostartStatus,
    inspect_autostart,
    set_auto_start_with_agents,
    set_start_on_login,
)
from boymoder_pet.connectors import connect_provider, disconnect_provider, inspect_all
from boymoder_pet.menuwin import apply_menu_css
from boymoder_pet.packs import CharacterPack, discover_packs
from boymoder_pet.paths import ensure_dir, user_packs_dir
from boymoder_pet.settings import (
    DEFAULT_PARTY_MEMBERS,
    VALID_SCALE_OPTIONS,
    Settings,
    load_settings,
    save_settings,
)
from boymoder_pet.stats import PetStats, StatsTracker
from boymoder_pet.updater import UpdateInfo, check_for_updates_async

_SETTINGS_CSS_PROVIDER: Gtk.CssProvider | None = None

NAV_PAGES: tuple[tuple[str, str, str, str], ...] = (
    ("characters", "Characters", "Roster & party", "♥"),
    ("agents", "Agents", "Connections", "◉"),
    ("behavior", "Behavior", "Motion & FX", "✦"),
    ("stats", "Stats", "Live metrics", "◔"),
)

PAGE_SUBTITLES = {
    "characters": "Choose who lives on your desktop, and who tags along.",
    "agents": "Boymoder reacts to thinking, edits, approvals, and wins.",
    "behavior": "Tune size, movement, personality, and what gets watched.",
    "stats": "Everything you two have been through, updated live.",
}


def build_settings_css(opacity: float = 0.86) -> bytes:
    """Frosted glass CSS for the Options window (GTK4 parser safe)."""
    a = round(max(0.45, min(1.0, float(opacity))), 2)
    panel = round(min(0.96, 0.18 + a * 0.22), 2)
    raised = round(min(0.97, 0.24 + a * 0.26), 2)
    bubble = round(min(0.98, 0.40 + a * 0.32), 2)
    return f"""
@keyframes bm-breathe {{
    0% {{ opacity: 1; }}
    50% {{ opacity: 0.35; }}
    100% {{ opacity: 1; }}
}}
@keyframes bm-bob {{
    0% {{ transform: translateY(0px); }}
    50% {{ transform: translateY(-5px); }}
    100% {{ transform: translateY(0px); }}
}}

window.boymoder-settings {{
    background-color: rgba(12, 13, 21, {a});
    background-image:
        radial-gradient(circle at 0% 0%, rgba(255, 107, 139, 0.16), transparent 52%),
        radial-gradient(circle at 100% 100%, rgba(139, 124, 255, 0.14), transparent 55%);
    color: #eef0f6;
    font-family: "Inter", "Inter Variable", sans-serif;
    border-radius: 24px;
    border: 1px solid rgba(255, 255, 255, 0.13);
}}
window.boymoder-settings.csd {{
    border-radius: 24px;
}}
window.boymoder-settings headerbar {{
    background-color: transparent;
    background-image: none;
    border: none;
    border-top-left-radius: 24px;
    border-top-right-radius: 24px;
    box-shadow: none;
    min-height: 44px;
    color: #f3f4f8;
}}
window.boymoder-settings scrolledwindow,
window.boymoder-settings viewport,
window.boymoder-settings stack {{
    background-color: transparent;
    background-image: none;
}}

/* Header */
.hd-brand {{ font-weight: 800; font-size: 13px; color: #ffffff; }}
.hd-ver {{ color: #8f97ab; font-size: 12px; font-weight: 500; }}
.hd-page {{ color: #c6cbd8; font-size: 12px; font-weight: 600; }}
.hd-deprecated {{
    background: none;
    border: none;
    box-shadow: none;
    padding: 1px 7px;
    min-height: 0;
    border-radius: 7px;
    color: #fbbf24;
    font-size: 11px;
    font-weight: 700;
    transition: background-color 160ms ease, color 160ms ease;
}}
.hd-deprecated:hover {{ background-color: rgba(251, 191, 36, 0.14); color: #fde68a; }}

/* Update bubble attached to the top bar */
.upd-bubble {{
    background-color: rgba(26, 24, 36, {bubble});
    background-image: linear-gradient(120deg, rgba(251, 191, 36, 0.12), rgba(255, 107, 139, 0.07));
    border: 1px solid rgba(251, 191, 36, 0.28);
    border-top: none;
    border-radius: 0px 0px 16px 16px;
    padding: 10px 14px 12px 14px;
    box-shadow: 0 14px 30px rgba(0, 0, 0, 0.34);
}}
.upd-title {{ font-size: 12px; font-weight: 700; color: #fde68a; }}
.upd-code {{
    background-color: rgba(6, 7, 12, 0.72);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 10px;
    padding: 8px 11px;
    color: #e5e9f2;
    font-family: monospace;
    font-size: 11px;
}}

/* Sidebar */
.sb {{
    background-color: rgba(255, 255, 255, 0.035);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 22px;
    padding: 12px;
}}
.sb-profile {{
    background-color: rgba(20, 21, 33, {raised});
    background-image: linear-gradient(160deg, rgba(255, 107, 139, 0.20), rgba(139, 124, 255, 0.12));
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 18px;
    padding: 14px 12px 12px 12px;
}}
.sb-sprite {{ animation: bm-bob 2.8s ease-in-out infinite; }}
.sb-name {{ font-size: 15px; font-weight: 800; color: #ffffff; }}
.sb-role {{ font-size: 11px; color: #c3c8d6; }}
.live-dot {{ color: #4ade80; font-size: 9px; animation: bm-breathe 2.4s ease-in-out infinite; }}
.live-text {{ color: #9be7b4; font-size: 11px; font-weight: 600; }}
.sb-caption {{
    color: #6f778b;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1px;
    margin: 6px 8px 2px 8px;
}}
.nav {{
    background: none;
    border: none;
    box-shadow: none;
    border-radius: 14px;
    padding: 8px 10px;
    color: #c6cbd8;
    transition: background-color 180ms ease, color 180ms ease, box-shadow 180ms ease;
}}
.nav:hover {{ background-color: rgba(255, 255, 255, 0.06); color: #ffffff; }}
.nav:checked {{
    background-image: linear-gradient(90deg, rgba(255, 107, 139, 0.24), rgba(139, 124, 255, 0.10));
    box-shadow: inset 0 0 0 1px rgba(255, 107, 139, 0.32);
    color: #ffffff;
}}
.nav-icon {{
    min-width: 30px;
    min-height: 30px;
    border-radius: 10px;
    background-color: rgba(255, 255, 255, 0.07);
    color: #d5d9e4;
    font-size: 14px;
    transition: background-color 180ms ease, color 180ms ease;
}}
.nav:checked .nav-icon {{
    background-image: linear-gradient(135deg, #ff6b8b, #8b7cff);
    color: #ffffff;
}}
.nav-title {{ font-size: 13px; font-weight: 700; }}
.nav-sub {{ font-size: 11px; color: #8a92a6; }}
.sb-foot {{ color: #6f778b; font-size: 10px; }}

/* Quick tiles (pinned at top) */
.qt {{
    background-color: rgba(24, 25, 38, {raised});
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 18px;
    padding: 13px 15px;
    transition: border-color 200ms ease, background-color 200ms ease;
}}
.qt:hover {{ border-color: rgba(255, 255, 255, 0.18); }}
.qt-accent {{
    background-image: linear-gradient(140deg, rgba(255, 107, 139, 0.14), rgba(139, 124, 255, 0.06));
}}
.qt-title {{ font-size: 13px; font-weight: 800; color: #ffffff; }}
.qt-sub {{ font-size: 11px; color: #949cb0; }}
.qt-inline {{ font-size: 12px; color: #c6cbd8; font-weight: 600; }}
.qt-pct {{
    font-size: 18px;
    font-weight: 800;
    color: #ffb1c1;
    min-width: 46px;
}}

/* Page */
.pg-title {{ font-size: 24px; font-weight: 800; color: #ffffff; letter-spacing: -0.3px; }}
.pg-sub {{ font-size: 12px; color: #949cb0; }}
.cap {{
    color: #7c849a;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 1px;
    margin: 0px 4px;
}}
.muted {{ color: #949cb0; font-size: 12px; }}

/* Grouped list */
.grp {{
    background-color: rgba(22, 23, 35, {panel});
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 18px;
}}
.row {{ padding: 12px 16px; transition: background-color 160ms ease; }}
.row:hover {{ background-color: rgba(255, 255, 255, 0.03); }}
.row-sep {{ background-color: rgba(255, 255, 255, 0.06); min-height: 1px; margin: 0px 16px; }}
.row-title {{ font-size: 13px; font-weight: 700; color: #f3f4f8; }}
.row-sub {{ font-size: 11px; color: #8f97ab; }}
.row-pct {{ font-size: 13px; font-weight: 800; color: #ffb1c1; min-width: 38px; }}
.row-glyph {{
    min-width: 32px;
    min-height: 32px;
    border-radius: 10px;
    background-color: rgba(255, 255, 255, 0.06);
    color: #e6e9f1;
    font-size: 14px;
}}

/* Avatars for agents */
.av {{ min-width: 38px; min-height: 38px; border-radius: 12px; color: #ffffff; font-weight: 800; font-size: 15px; }}
.av-antigravity {{ background-image: linear-gradient(135deg, #5b8cff, #a26bff); }}
.av-opencode {{ background-image: linear-gradient(135deg, #3f4a5c, #6b7a90); }}
.av-codex {{ background-image: linear-gradient(135deg, #10a37f, #4fd1a5); }}
.av-claude {{ background-image: linear-gradient(135deg, #d97757, #f2a65a); }}
.av-cursor {{ background-image: linear-gradient(135deg, #2b2f3a, #596173); }}
.av-default {{ background-image: linear-gradient(135deg, #ff6b8b, #8b7cff); }}

.st {{ font-size: 11px; font-weight: 700; }}
.st-ok {{ color: #4ade80; }}
.st-warn {{ color: #fbbf24; }}
.st-off {{ color: #8a92a6; }}

/* Roster tiles */
.tile {{
    background-color: rgba(22, 23, 35, {panel});
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 16px;
    padding: 10px;
    box-shadow: none;
    color: #eef0f6;
    transition: background-color 200ms ease, border-color 200ms ease, box-shadow 200ms ease;
}}
.tile:hover {{
    background-color: rgba(32, 33, 50, {raised});
    border-color: rgba(255, 255, 255, 0.18);
    box-shadow: 0 10px 24px rgba(0, 0, 0, 0.28);
}}
.tile.is-active {{
    background-image: linear-gradient(160deg, rgba(255, 107, 139, 0.20), rgba(139, 124, 255, 0.08));
    border-color: rgba(255, 107, 139, 0.70);
    box-shadow: 0 0 0 1px rgba(255, 107, 139, 0.30), 0 10px 26px rgba(255, 107, 139, 0.14);
}}
.tile-stage {{
    background-color: rgba(0, 0, 0, 0.22);
    border-radius: 14px;
    padding: 8px;
}}
.tile-name {{ font-size: 13px; font-weight: 800; color: #ffffff; }}
.tile-desc {{ font-size: 11px; color: #8f97ab; }}
.badge-active {{
    background-image: linear-gradient(135deg, #ff6b8b, #8b7cff);
    color: #ffffff;
    border-radius: 999px;
    padding: 1px 8px;
    font-size: 10px;
    font-weight: 800;
}}
.badge-soft {{
    background-color: rgba(255, 255, 255, 0.08);
    color: #c6cbd8;
    border-radius: 999px;
    padding: 1px 8px;
    font-size: 10px;
    font-weight: 700;
}}

/* Party chips */
.chip {{
    background-color: rgba(255, 255, 255, 0.05);
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 999px;
    padding: 4px 12px 4px 5px;
    color: #c6cbd8;
    font-weight: 700;
    font-size: 12px;
    box-shadow: none;
    transition: background-color 180ms ease, border-color 180ms ease, color 180ms ease;
}}
.chip:hover {{ background-color: rgba(255, 255, 255, 0.10); color: #ffffff; }}
.chip:checked {{
    background-image: linear-gradient(135deg, rgba(255, 107, 139, 0.34), rgba(139, 124, 255, 0.22));
    border-color: rgba(255, 107, 139, 0.60);
    color: #ffffff;
}}
.chip-av {{ background-color: rgba(0, 0, 0, 0.25); border-radius: 999px; }}

/* Segmented control */
.seg {{
    background-color: rgba(0, 0, 0, 0.26);
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 12px;
    padding: 3px;
}}
.seg button {{
    background: none;
    border: none;
    box-shadow: none;
    border-radius: 9px;
    padding: 5px 12px;
    min-height: 0;
    color: #a9b0c2;
    font-weight: 700;
    font-size: 12px;
    transition: background-color 180ms ease, color 180ms ease;
}}
.seg button:hover {{ color: #ffffff; background-color: rgba(255, 255, 255, 0.06); }}
.seg button:checked {{
    background-image: linear-gradient(135deg, #ff6b8b, #9b7bff);
    color: #ffffff;
}}

/* Buttons */
.btn {{
    background-color: rgba(255, 255, 255, 0.07);
    background-image: none;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 11px;
    padding: 6px 14px;
    color: #eef0f6;
    font-weight: 700;
    font-size: 12px;
    box-shadow: none;
    transition: background-color 160ms ease, border-color 160ms ease;
}}
.btn:hover {{ background-color: rgba(255, 255, 255, 0.14); border-color: rgba(255, 255, 255, 0.24); }}
.btn-primary {{
    background-image: linear-gradient(135deg, #ff6b8b, #9b7bff);
    border: none;
    border-radius: 11px;
    padding: 6px 15px;
    color: #ffffff;
    font-weight: 800;
    font-size: 12px;
    box-shadow: 0 6px 16px rgba(255, 107, 139, 0.22);
    transition: box-shadow 180ms ease, opacity 180ms ease;
}}
.btn-primary:hover {{ box-shadow: 0 8px 22px rgba(255, 107, 139, 0.38); }}
.btn-primary:active {{ opacity: 0.85; }}
.btn-ghost-danger {{
    background: none;
    border: 1px solid rgba(248, 113, 113, 0.30);
    border-radius: 11px;
    padding: 6px 14px;
    color: #fca5a5;
    font-weight: 700;
    font-size: 12px;
    box-shadow: none;
    transition: background-color 160ms ease;
}}
.btn-ghost-danger:hover {{ background-color: rgba(248, 113, 113, 0.14); }}
.btn-x {{
    background: none;
    border: none;
    box-shadow: none;
    border-radius: 999px;
    padding: 0px 7px;
    min-height: 0;
    color: #c6cbd8;
    font-weight: 800;
    transition: background-color 150ms ease;
}}
.btn-x:hover {{ background-color: rgba(255, 255, 255, 0.12); color: #ffffff; }}

/* Switches & slider */
window.boymoder-settings switch {{
    background-color: rgba(255, 255, 255, 0.12);
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 999px;
    transition: background-color 200ms ease, border-color 200ms ease;
}}
window.boymoder-settings switch:checked {{
    background-image: linear-gradient(90deg, #ff6b8b, #9b7bff);
    border-color: rgba(255, 140, 165, 0.8);
}}
window.boymoder-settings switch slider {{
    background-color: #ffffff;
    border-radius: 999px;
    margin: 2px;
    min-width: 18px;
    min-height: 18px;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
}}
window.boymoder-settings scale trough {{
    background-color: rgba(255, 255, 255, 0.12);
    border-radius: 999px;
    min-height: 6px;
    min-width: 6px;
}}
window.boymoder-settings scale highlight {{
    background-image: linear-gradient(90deg, #ff6b8b, #9b7bff);
    border-radius: 999px;
    min-height: 6px;
    min-width: 6px;
}}
window.boymoder-settings scale slider {{
    background-color: #ffffff;
    border: none;
    border-radius: 999px;
    margin: -6px;
    min-width: 18px;
    min-height: 18px;
    box-shadow: 0 0 0 3px rgba(255, 107, 139, 0.45), 0 2px 8px rgba(0, 0, 0, 0.4);
    transition: box-shadow 160ms ease;
}}
window.boymoder-settings scale slider:hover {{
    box-shadow: 0 0 0 5px rgba(255, 107, 139, 0.35), 0 2px 8px rgba(0, 0, 0, 0.4);
}}
window.boymoder-settings scrollbar,
window.boymoder-settings scrollbar trough {{
    background-color: transparent;
    border: none;
    min-width: 8px;
    min-height: 8px;
}}
window.boymoder-settings scrollbar slider {{
    background-color: rgba(255, 255, 255, 0.16);
    border: none;
    border-radius: 999px;
    margin: 2px;
    min-width: 6px;
    min-height: 24px;
    transition: background-color 160ms ease;
}}
window.boymoder-settings scrollbar slider:hover {{
    background-color: rgba(255, 107, 139, 0.48);
}}

/* Stats */
.stat-hero {{
    background-image: linear-gradient(135deg, rgba(255, 107, 139, 0.30), rgba(139, 124, 255, 0.22));
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 20px;
    padding: 18px 20px;
}}
.stat-hero-val {{ font-size: 38px; font-weight: 800; color: #ffffff; letter-spacing: -0.5px; }}
.stat-hero-lbl {{ font-size: 12px; color: #f1d6e0; font-weight: 600; }}
.stat {{
    background-color: rgba(22, 23, 35, {panel});
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 18px;
    padding: 14px 16px;
    transition: background-color 260ms ease, border-color 260ms ease;
}}
.stat-glyph {{
    min-width: 28px;
    min-height: 28px;
    border-radius: 9px;
    background-color: rgba(255, 107, 139, 0.16);
    color: #ffb1c1;
    font-size: 13px;
    font-weight: 800;
}}
.stat-val {{ font-size: 26px; font-weight: 800; color: #ffffff; transition: color 260ms ease; }}
.stat-lbl {{ font-size: 11px; color: #8f97ab; font-weight: 600; }}
.stat-pulse {{ background-color: rgba(255, 107, 139, 0.16); border-color: rgba(255, 107, 139, 0.6); }}
.stat-pulse .stat-val {{ color: #ffb1c1; }}
""".encode("utf-8")


def apply_settings_css(opacity: float = 0.86) -> None:
    """Install or live-update the Options CSS provider."""
    global _SETTINGS_CSS_PROVIDER
    display = Gdk.Display.get_default()
    if display is None:
        return
    if _SETTINGS_CSS_PROVIDER is None:
        _SETTINGS_CSS_PROVIDER = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            display, _SETTINGS_CSS_PROVIDER, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
    _SETTINGS_CSS_PROVIDER.load_from_data(build_settings_css(opacity))


def _label(text: str, *classes: str, xalign: float = 0.0, wrap: bool = False) -> Gtk.Label:
    lbl = Gtk.Label(label=text)
    lbl.set_xalign(xalign)
    if wrap:
        lbl.set_wrap(True)
        lbl.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    for c in classes:
        lbl.add_css_class(c)
    return lbl


def _glyph(text: str, css: str) -> Gtk.Label:
    g = Gtk.Label(label=text)
    g.add_css_class(css)
    g.set_halign(Gtk.Align.CENTER)
    g.set_valign(Gtk.Align.CENTER)
    return g


def _picture(size: int) -> Gtk.Picture:
    pic = Gtk.Picture()
    pic.set_size_request(size, size)
    pic.set_can_shrink(True)
    if hasattr(pic, "set_content_fit"):
        pic.set_content_fit(Gtk.ContentFit.CONTAIN)
    return pic


class SettingsWindow(Gtk.Window):
    """Options window: sidebar navigation, pinned quick tiles, and four pages."""

    def __init__(
        self,
        settings: Settings,
        packs: dict[str, CharacterPack],
        stats: StatsTracker,
        *,
        on_settings_changed: Callable[[Settings], None] | None = None,
        on_reload_packs: Callable[[], dict[str, CharacterPack]] | None = None,
        on_test_state: Callable[[str], None] | None = None,
        application: Gtk.Application | None = None,
    ) -> None:
        super().__init__(application=application)
        self.settings = settings
        self.packs = packs
        self.stats = stats
        self._on_settings_changed = on_settings_changed
        self._on_reload_packs = on_reload_packs
        self._on_test_state = on_test_state

        self._closed = False
        self._opacity_save_timer_id: int | None = None
        self._sound_save_timer_id: int | None = None
        self._stats_timer_id: int | None = None
        self._anim_timer_id: int | None = None
        self._copy_reset_timer_id: int | None = None
        self._scroll_timers: set[int] = set()

        self._textures: dict[Path, Gdk.Texture] = {}
        self._preview_widgets: list[tuple[Gtk.Picture, list[Path]]] = []
        self._profile_frames: list[Path] = []
        self._preview_step = 0
        self._roster_tiles: dict[str, tuple[Gtk.Button, Gtk.Label]] = {}

        self._stat_labels: dict[str, Gtk.Label] = {}
        self._stat_cards: dict[str, Gtk.Box] = {}
        self._stat_prev: dict[str, str] = {}
        self._update_info: UpdateInfo | None = None

        Gtk.Window.set_default_icon_name("boymoder-pet")
        apply_settings_css(self.settings.ui_opacity)
        self.add_css_class("boymoder-settings")
        self.set_icon_name("boymoder-pet")
        self.set_title(f"{APP_NAME} — Options")
        self.set_default_size(920, 680)

        self._build_header()

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._update_revealer = Gtk.Revealer()
        self._update_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._update_revealer.set_transition_duration(280)
        self._update_revealer.set_child(self._build_update_bubble())
        outer.append(self._update_revealer)

        self._entrance_revealer = Gtk.Revealer()
        self._entrance_revealer.set_transition_type(Gtk.RevealerTransitionType.CROSSFADE)
        self._entrance_revealer.set_transition_duration(260)
        self._entrance_revealer.set_vexpand(True)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        body.set_margin_top(8)
        body.set_margin_bottom(14)
        body.set_margin_start(14)
        body.set_margin_end(14)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.SLIDE_UP_DOWN)
        self._stack.set_transition_duration(260)
        self._stack.set_vexpand(True)
        self._stack.set_hexpand(True)

        body.append(self._build_sidebar())

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        content.set_hexpand(True)
        content.append(self._build_quick_tiles())

        self._pages: dict[str, Gtk.Box] = {}
        for page_id, _title, _sub, _glyph_txt in NAV_PAGES:
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
            page.set_margin_top(4)
            page.set_margin_bottom(8)
            page.set_margin_start(4)
            page.set_margin_end(4)
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_vexpand(True)
            scroll.set_child(page)
            self._attach_smooth_scroll(scroll)
            self._stack.add_named(scroll, page_id)
            self._pages[page_id] = page
        content.append(self._stack)
        body.append(content)

        self._entrance_revealer.set_child(body)
        outer.append(self._entrance_revealer)
        self.set_child(outer)

        self._build_characters_tab()
        self._build_agents_tab()
        self._build_behavior_tab()
        self._build_stats_tab()
        self._refresh_profile()

        self.connect("close-request", self._on_window_closing)
        GLib.idle_add(self._trigger_entrance)
        self._anim_timer_id = GLib.timeout_add(420, self._tick_preview_anims)
        self._stats_timer_id = GLib.timeout_add(1000, self._refresh_stats_live)
        check_for_updates_async(lambda info: GLib.idle_add(self._on_update_checked, info))

    # ------------------------------------------------------------------ header

    def _build_header(self) -> None:
        header = Gtk.HeaderBar()
        brand = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
        brand.set_margin_start(6)
        brand.append(_label(APP_NAME, "hd-brand"))
        brand.append(_label(f"v{__version__}", "hd-ver"))

        self._deprecated_btn = Gtk.Button(label="deprecated")
        self._deprecated_btn.add_css_class("hd-deprecated")
        self._deprecated_btn.set_tooltip_text("A newer version is available — show update command")
        self._deprecated_btn.set_valign(Gtk.Align.CENTER)
        self._deprecated_btn.set_visible(False)
        self._deprecated_btn.connect("clicked", self._on_toggle_update_bubble)
        brand.append(self._deprecated_btn)
        header.pack_start(brand)

        self._header_page_lbl = _label("Characters", "hd-page", xalign=0.5)
        header.set_title_widget(self._header_page_lbl)
        self.set_titlebar(header)

    def _build_update_bubble(self) -> Gtk.Box:
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        wrap.add_css_class("upd-bubble")
        wrap.set_margin_start(14)
        wrap.set_margin_end(14)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._update_title_lbl = _label("Update available", "upd-title")
        self._update_title_lbl.set_hexpand(True)
        top.append(self._update_title_lbl)
        close_btn = Gtk.Button(label="×")
        close_btn.add_css_class("btn-x")
        close_btn.set_tooltip_text("Hide")
        close_btn.connect("clicked", lambda _b: self._update_revealer.set_reveal_child(False))
        top.append(close_btn)
        wrap.append(top)

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._update_script_lbl = _label("", "upd-code", wrap=True)
        self._update_script_lbl.set_selectable(True)
        self._update_script_lbl.set_hexpand(True)
        row.append(self._update_script_lbl)
        self._copy_update_btn = Gtk.Button(label="Copy")
        self._copy_update_btn.add_css_class("btn-primary")
        self._copy_update_btn.set_valign(Gtk.Align.CENTER)
        self._copy_update_btn.connect("clicked", self._on_copy_update_script)
        row.append(self._copy_update_btn)
        wrap.append(row)
        return wrap

    def _on_update_checked(self, info: UpdateInfo) -> bool:
        if self._closed:
            return False
        self._update_info = info
        if info.update_available:
            self._update_title_lbl.set_text(
                f"Update available: v{info.current_version} → v{info.latest_version}"
            )
            self._update_script_lbl.set_text(info.update_script)
            self._deprecated_btn.set_visible(True)
            self._update_revealer.set_reveal_child(True)
        else:
            self._deprecated_btn.set_visible(False)
            self._update_revealer.set_reveal_child(False)
        return False

    def _on_toggle_update_bubble(self, _btn: Gtk.Button) -> None:
        self._update_revealer.set_reveal_child(not self._update_revealer.get_reveal_child())

    def _on_copy_update_script(self, _btn: Gtk.Button) -> None:
        text = self._update_script_lbl.get_text()
        display = Gdk.Display.get_default()
        if display is not None and text:
            display.get_clipboard().set(text)
        self._copy_update_btn.set_label("Copied ✓")
        if self._copy_reset_timer_id is not None:
            GLib.source_remove(self._copy_reset_timer_id)
        self._copy_reset_timer_id = GLib.timeout_add(2000, self._reset_copy_btn_label)

    def _reset_copy_btn_label(self) -> bool:
        self._copy_reset_timer_id = None
        if not self._closed:
            self._copy_update_btn.set_label("Copy")
        return False

    # ----------------------------------------------------------------- sidebar

    def _build_sidebar(self) -> Gtk.Box:
        sb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        sb.add_css_class("sb")
        sb.set_size_request(232, -1)

        profile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        profile.add_css_class("sb-profile")
        self._profile_pic = _picture(112)
        self._profile_pic.add_css_class("sb-sprite")
        self._profile_pic.set_halign(Gtk.Align.CENTER)
        profile.append(self._profile_pic)
        self._profile_name = _label("", "sb-name", xalign=0.5)
        self._profile_name.set_margin_top(6)
        profile.append(self._profile_name)
        self._profile_role = _label("", "sb-role", xalign=0.5, wrap=True)
        self._profile_role.set_justify(Gtk.Justification.CENTER)
        self._profile_role.set_max_width_chars(26)
        profile.append(self._profile_role)

        live = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        live.set_halign(Gtk.Align.CENTER)
        live.set_margin_top(4)
        live.append(_label("●", "live-dot"))
        live.append(
            _label("Live on desktop" if self._on_settings_changed else "Pet not running", "live-text")
        )
        profile.append(live)
        sb.append(profile)

        sb.append(_label("NAVIGATE", "sb-caption"))

        first: Gtk.ToggleButton | None = None
        for page_id, title, sub, glyph_txt in NAV_PAGES:
            btn = Gtk.ToggleButton()
            btn.add_css_class("nav")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=11)
            row.append(_glyph(glyph_txt, "nav-icon"))
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            col.set_valign(Gtk.Align.CENTER)
            col.append(_label(title, "nav-title"))
            col.append(_label(sub, "nav-sub"))
            row.append(col)
            btn.set_child(row)
            if first is None:
                first = btn
                btn.set_active(True)
            else:
                btn.set_group(first)
            btn.connect("toggled", self._on_nav_toggled, page_id, title)
            sb.append(btn)

        spacer = Gtk.Box()
        spacer.set_vexpand(True)
        sb.append(spacer)
        foot = _label(f"Clean-room MIT · v{__version__}", "sb-foot", xalign=0.5)
        foot.set_margin_bottom(2)
        sb.append(foot)
        return sb

    def _on_nav_toggled(self, btn: Gtk.ToggleButton, page_id: str, title: str) -> None:
        if btn.get_active():
            self._stack.set_visible_child_name(page_id)
            self._header_page_lbl.set_text(title)

    def _refresh_profile(self) -> None:
        pack = self.packs.get(self.settings.character)
        if pack is None and self.packs:
            pack = next(iter(self.packs.values()))
        if pack is None:
            return
        self._profile_frames = self._pack_preview_frames(pack)
        if self._profile_frames:
            tex = self._texture_for(self._profile_frames[0])
            if tex is not None:
                self._profile_pic.set_paintable(tex)
        self._profile_name.set_text(pack.name)
        self._profile_role.set_text("Main companion")

    # ------------------------------------------------------------- quick tiles

    def _build_quick_tiles(self) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.set_homogeneous(True)

        status: AutostartStatus = inspect_autostart()
        agents_on = bool(self.settings.auto_start_with_agents or status.agents_enabled)

        # Auto-start tile
        t1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        t1.add_css_class("qt")
        t1.add_css_class("qt-accent")
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        txt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        txt.set_hexpand(True)
        txt.append(_label("Auto-start with AI agents", "qt-title"))
        txt.append(_label("Opens with OpenCode, Codex, Antigravity, Claude & Cursor", "qt-sub", wrap=True))
        head.append(txt)
        self._autostart_switch = Gtk.Switch()
        self._autostart_switch.set_active(agents_on)
        self._autostart_switch.set_valign(Gtk.Align.START)
        self._autostart_switch.connect("notify::active", self._on_autostart_agents_toggled)
        head.append(self._autostart_switch)
        t1.append(head)

        foot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._autostart_pill = _label("●  Active" if agents_on else "●  Off", "st")
        self._autostart_pill.add_css_class("st-ok" if agents_on else "st-off")
        foot.append(self._autostart_pill)
        short_detail = ""
        if status.agents_enabled and status.agents_backend != "none":
            short_detail = status.agents_backend
        self._autostart_detail_lbl = _label(short_detail, "qt-sub")
        self._autostart_detail_lbl.set_hexpand(True)
        self._autostart_detail_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        foot.append(self._autostart_detail_lbl)
        foot.append(_label("On login", "qt-inline"))
        login_sw = Gtk.Switch()
        login_sw.set_active(bool(self.settings.start_on_login or status.login_enabled))
        login_sw.set_valign(Gtk.Align.CENTER)
        login_sw.connect("notify::active", self._on_start_login_toggled)
        foot.append(login_sw)
        t1.append(foot)
        row.append(t1)

        # Frosted glass tile
        t2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        t2.add_css_class("qt")
        head2 = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        txt2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        txt2.set_hexpand(True)
        txt2.append(_label("Frosted glass", "qt-title"))
        txt2.append(_label("How see-through this window and the quick menu are", "qt-sub", wrap=True))
        head2.append(txt2)
        self._opacity_badge = _label(f"{int(round(self.settings.ui_opacity * 100))}%", "qt-pct", xalign=1.0)
        self._opacity_badge.set_valign(Gtk.Align.START)
        head2.append(self._opacity_badge)
        t2.append(head2)

        slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.45, 1.00, 0.01)
        slider.set_value(self.settings.ui_opacity)
        slider.set_draw_value(False)
        slider.set_hexpand(True)
        slider.set_margin_top(4)
        slider.connect("value-changed", self._on_opacity_changed)
        t2.append(slider)
        row.append(t2)
        row.set_vexpand(False)
        row.set_valign(Gtk.Align.START)
        return row

    def _on_autostart_agents_toggled(self, sw: Gtk.Switch, _pspec) -> None:
        enabled = sw.get_active()
        prev = self.settings.auto_start_with_agents
        self.settings.auto_start_with_agents = enabled
        self._emit_save()
        ok, msg = set_auto_start_with_agents(enabled)
        if not ok:
            self.settings.auto_start_with_agents = prev
            self._emit_save()
        on = self.settings.auto_start_with_agents
        self._autostart_detail_lbl.set_text(msg)
        self._autostart_pill.set_text("●  Active" if on else "●  Off")
        self._autostart_pill.remove_css_class("st-ok")
        self._autostart_pill.remove_css_class("st-off")
        self._autostart_pill.add_css_class("st-ok" if on else "st-off")

    def _on_start_login_toggled(self, sw: Gtk.Switch, _pspec) -> None:
        enabled = sw.get_active()
        _ok, msg = set_start_on_login(enabled)
        self.settings.start_on_login = enabled
        self._autostart_detail_lbl.set_text(msg)
        self._emit_save()

    def _on_opacity_changed(self, scale: Gtk.Scale) -> None:
        val = round(max(0.45, min(1.0, scale.get_value())), 2)
        self.settings.ui_opacity = val
        self._opacity_badge.set_text(f"{int(round(val * 100))}%")
        apply_settings_css(val)
        apply_menu_css(val)
        if self._opacity_save_timer_id is not None:
            GLib.source_remove(self._opacity_save_timer_id)
        self._opacity_save_timer_id = GLib.timeout_add(180, self._flush_opacity_save)

    def _flush_opacity_save(self) -> bool:
        self._opacity_save_timer_id = None
        if not self._closed:
            self._emit_save()
        return False

    # ----------------------------------------------------------- shared bits

    def _trigger_entrance(self) -> bool:
        if not self._closed:
            self._entrance_revealer.set_reveal_child(True)
        return False

    def _attach_smooth_scroll(self, scroll: Gtk.ScrolledWindow) -> None:
        """Ease mouse-wheel scroll ticks at 60 fps instead of jumping line-by-line."""
        ctrl = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        state: dict[str, float | int | None] = {"target": None, "tid": None}

        def tick() -> bool:
            tid = state["tid"]
            if self._closed:
                state["tid"] = None
                return False
            vadj = scroll.get_vadjustment()
            lower = vadj.get_lower()
            upper = max(lower, vadj.get_upper() - vadj.get_page_size())
            target = state["target"]
            if target is None:
                state["tid"] = None
                return False
            target = max(lower, min(upper, float(target)))
            state["target"] = target
            cur = vadj.get_value()
            diff = target - cur
            if abs(diff) < 0.75:
                vadj.set_value(target)
                if isinstance(tid, int):
                    self._scroll_timers.discard(tid)
                state["tid"] = None
                state["target"] = None
                return False
            vadj.set_value(cur + diff * 0.24)
            return True

        def on_scroll(_ctrl: Gtk.EventControllerScroll, _dx: float, dy: float) -> bool:
            if dy == 0.0:
                return False
            # Leave continuous high-res touchpad gestures to GTK's native kinetic scrolling
            unit_fn = getattr(ctrl, "get_unit", None)
            if callable(unit_fn):
                unit = unit_fn()
                wheel_unit = getattr(Gdk.ScrollUnit, "WHEEL", None)
                if wheel_unit is not None and unit != wheel_unit:
                    return False
            vadj = scroll.get_vadjustment()
            lower = vadj.get_lower()
            upper = max(lower, vadj.get_upper() - vadj.get_page_size())
            base = float(state["target"]) if state["target"] is not None else vadj.get_value()
            state["target"] = max(lower, min(upper, base + dy * 88.0))
            if state["tid"] is None:
                tid = GLib.timeout_add(16, tick)
                state["tid"] = tid
                self._scroll_timers.add(tid)
            return True

        ctrl.connect("scroll", on_scroll)
        scroll.add_controller(ctrl)

    def _on_window_closing(self, _win) -> bool:
        self._closed = True
        pending_save = (self._opacity_save_timer_id is not None) or (self._sound_save_timer_id is not None)
        for attr in ("_opacity_save_timer_id", "_sound_save_timer_id", "_stats_timer_id", "_anim_timer_id", "_copy_reset_timer_id"):
            tid = getattr(self, attr)
            if tid is not None:
                GLib.source_remove(tid)
                setattr(self, attr, None)
        for tid in list(self._scroll_timers):
            GLib.source_remove(tid)
        self._scroll_timers.clear()
        if pending_save:
            self._emit_save()
        return False

    def _emit_save(self) -> None:
        save_settings(self.settings)
        if self._on_settings_changed:
            self._on_settings_changed(self.settings)

    @staticmethod
    def _clear_box(box: Gtk.Box) -> None:
        while (child := box.get_first_child()) is not None:
            box.remove(child)

    def _page_header(self, page_id: str, title: str, actions: list[Gtk.Widget] | None = None) -> Gtk.Box:
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        col.set_hexpand(True)
        col.append(_label(title, "pg-title"))
        col.append(_label(PAGE_SUBTITLES[page_id], "pg-sub", wrap=True))
        hdr.append(col)
        for w in actions or []:
            w.set_valign(Gtk.Align.CENTER)
            hdr.append(w)
        return hdr

    def _group(self, caption: str, rows: list[Gtk.Widget]) -> Gtk.Box:
        wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        wrap.append(_label(caption.upper(), "cap"))
        grp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        grp.add_css_class("grp")
        for i, r in enumerate(rows):
            if i:
                sep = Gtk.Box()
                sep.add_css_class("row-sep")
                grp.append(sep)
            grp.append(r)
        wrap.append(grp)
        return wrap

    def _row(self, title: str, subtitle: str, trailing: Gtk.Widget, glyph_txt: str = "") -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.add_css_class("row")
        if glyph_txt:
            row.append(_glyph(glyph_txt, "row-glyph"))
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        col.set_hexpand(True)
        col.set_valign(Gtk.Align.CENTER)
        col.append(_label(title, "row-title"))
        if subtitle:
            col.append(_label(subtitle, "row-sub", wrap=True))
        row.append(col)
        trailing.set_valign(Gtk.Align.CENTER)
        row.append(trailing)
        return row

    def _switch_row(self, attr: str, title: str, subtitle: str, glyph_txt: str) -> Gtk.Box:
        sw = Gtk.Switch()
        sw.set_active(bool(getattr(self.settings, attr)))
        sw.connect("notify::active", self._on_bool_toggled, attr)
        return self._row(title, subtitle, sw, glyph_txt)

    def _on_bool_toggled(self, sw: Gtk.Switch, _pspec, attr: str) -> None:
        setattr(self.settings, attr, sw.get_active())
        self._emit_save()

    # ------------------------------------------------------- sprite previews

    def _pack_preview_frames(self, pack: CharacterPack) -> list[Path]:
        frames: list[Path] = []
        for anim_name in ("idle", "work", "celebrate", "sit"):
            anim = pack.animations.get(anim_name)
            if anim and anim.frames:
                p = pack.poses_dir / anim.frames[0]
                if p.exists() and p not in frames:
                    frames.append(p)
        if not frames and pack.preview_path and pack.preview_path.exists():
            frames.append(pack.preview_path)
        return frames

    def _texture_for(self, path: Path) -> Gdk.Texture | None:
        tex = self._textures.get(path)
        if tex is None:
            try:
                tex = Gdk.Texture.new_from_filename(str(path))
            except Exception:
                return None
            self._textures[path] = tex
        return tex

    def _tick_preview_anims(self) -> bool:
        if self._closed:
            return False
        self._preview_step += 1
        targets = list(self._preview_widgets)
        if self._profile_frames:
            targets.append((self._profile_pic, self._profile_frames))
        for pic, frames in targets:
            if len(frames) > 1:
                tex = self._texture_for(frames[self._preview_step % len(frames)])
                if tex is not None:
                    pic.set_paintable(tex)
        return True

    # ------------------------------------------------------- characters page

    def _build_characters_tab(self) -> None:
        page = self._pages["characters"]
        self._clear_box(page)
        self._preview_widgets.clear()
        self._roster_tiles.clear()

        open_btn = Gtk.Button(label="Open packs")
        open_btn.add_css_class("btn")
        open_btn.connect("clicked", self._on_open_packs_folder)
        reload_btn = Gtk.Button(label="Reload")
        reload_btn.add_css_class("btn")
        reload_btn.connect("clicked", self._on_reload_clicked)
        page.append(self._page_header("characters", "Characters", [open_btn, reload_btn]))

        roster_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        roster_wrap.append(_label("MAIN PET", "cap"))
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_max_children_per_line(3)
        flow.set_min_children_per_line(2)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)

        ordered_ids = sorted(
            self.packs.keys(),
            key=lambda pid: (0 if pid == "boymoder" else (1 if self.packs[pid].role == "main" else 2), pid),
        )
        for pack_id in ordered_ids:
            pack = self.packs[pack_id]
            active = pack.id == self.settings.character
            tile = Gtk.Button()
            tile.add_css_class("tile")
            if active:
                tile.add_css_class("is-active")
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)

            stage = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            stage.add_css_class("tile-stage")
            frames = self._pack_preview_frames(pack)
            pic = _picture(74)
            pic.set_halign(Gtk.Align.CENTER)
            if frames and (tex := self._texture_for(frames[0])) is not None:
                pic.set_paintable(tex)
            stage.append(pic)
            col.append(stage)
            self._preview_widgets.append((pic, frames))

            name_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            name = _label(pack.name, "tile-name")
            name.set_hexpand(True)
            name.set_ellipsize(Pango.EllipsizeMode.END)
            name_row.append(name)
            badge = _label("ACTIVE", "badge-active")
            badge.set_valign(Gtk.Align.CENTER)
            badge.set_visible(active)
            name_row.append(badge)
            col.append(name_row)

            desc = _label(pack.description or pack.role, "tile-desc", wrap=True)
            desc.set_lines(2)
            desc.set_ellipsize(Pango.EllipsizeMode.END)
            desc.set_max_width_chars(17)
            col.append(desc)

            tile.set_child(col)
            tile.set_tooltip_text(f"Use {pack.name} as main pet")
            tile.connect("clicked", self._on_select_main_character, pack.id)
            flow.append(tile)
            self._roster_tiles[pack.id] = (tile, badge)
        roster_wrap.append(flow)
        page.append(roster_wrap)

        # Party mode
        party_sw = Gtk.Switch()
        party_sw.set_active(self.settings.party_mode)
        party_sw.connect("notify::active", self._on_party_toggled)
        party_row = self._row(
            "Party Mode",
            "Let underpaid caffeinated Glegles wander alongside your main pet.",
            party_sw,
            "☕",
        )

        self._party_revealer = Gtk.Revealer()
        self._party_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._party_revealer.set_transition_duration(240)
        self._party_revealer.set_reveal_child(self.settings.party_mode)
        chips = Gtk.FlowBox()
        chips.set_selection_mode(Gtk.SelectionMode.NONE)
        chips.set_max_children_per_line(4)
        chips.set_column_spacing(8)
        chips.set_row_spacing(8)
        chips.set_margin_start(16)
        chips.set_margin_end(16)
        chips.set_margin_bottom(14)
        for pid in DEFAULT_PARTY_MEMBERS:
            if pid not in self.packs:
                continue
            p = self.packs[pid]
            chip = Gtk.ToggleButton()
            chip.add_css_class("chip")
            inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=7)
            av = _picture(24)
            av.add_css_class("chip-av")
            if p.preview_path and (tex := self._texture_for(p.preview_path)) is not None:
                av.set_paintable(tex)
            inner.append(av)
            inner.append(_label(p.name.replace("Glegle ", "").strip("()") or p.name))
            chip.set_child(inner)
            chip.set_tooltip_text(p.name)
            chip.set_active(pid in self.settings.party_members)
            chip.connect("toggled", self._on_party_member_toggled, pid)
            chips.append(chip)
        self._party_revealer.set_child(chips)

        party_grp = self._group("Companions", [party_row])
        party_grp.get_last_child().append(self._party_revealer)
        page.append(party_grp)

    def _on_select_main_character(self, _btn: Gtk.Button, pack_id: str) -> None:
        if pack_id == self.settings.character:
            return
        self.settings.character = pack_id
        self._emit_save()
        for pid, (tile, badge) in self._roster_tiles.items():
            active = pid == pack_id
            if active:
                tile.add_css_class("is-active")
            else:
                tile.remove_css_class("is-active")
            badge.set_visible(active)
        self._refresh_profile()

    def _on_party_toggled(self, sw: Gtk.Switch, _pspec) -> None:
        self.settings.party_mode = sw.get_active()
        self._party_revealer.set_reveal_child(self.settings.party_mode)
        self._emit_save()

    def _on_party_member_toggled(self, chk: Gtk.ToggleButton, pack_id: str) -> None:
        members = list(self.settings.party_members)
        if chk.get_active():
            if pack_id not in members:
                members.append(pack_id)
        else:
            members = [m for m in members if m != pack_id]
        self.settings.party_members = members[:4]
        self._emit_save()

    def _on_open_packs_folder(self, _btn: Gtk.Button) -> None:
        folder = ensure_dir(user_packs_dir())
        subprocess.Popen(["xdg-open", str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _on_reload_clicked(self, _btn: Gtk.Button) -> None:
        self.packs = self._on_reload_packs() if self._on_reload_packs else discover_packs()
        self._build_characters_tab()
        self._refresh_profile()

    # ----------------------------------------------------------- agents page

    def _build_agents_tab(self) -> None:
        page = self._pages["agents"]
        self._clear_box(page)
        page.append(self._page_header("agents", "Agents"))

        rows: list[Gtk.Widget] = []
        for st in inspect_all(self.settings):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=13)
            row.add_css_class("row")
            av = _glyph((st.name[:1] or "?").upper(), "av")
            av.add_css_class(f"av-{st.id}" if st.id in ("antigravity", "opencode", "codex", "claude", "cursor") else "av-default")
            row.append(av)

            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            col.set_hexpand(True)
            col.set_valign(Gtk.Align.CENTER)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=9)
            top.append(_label(st.name, "row-title"))
            if st.connected:
                state_txt, state_css = "●  Connected", "st-ok"
            elif st.detected:
                state_txt, state_css = "●  Detected", "st-warn"
            else:
                state_txt, state_css = "○  Not found", "st-off"
            state = _label(state_txt, "st")
            state.add_css_class(state_css)
            top.append(state)
            col.append(top)
            col.append(_label(f"{st.mode} — {st.detail}", "row-sub", wrap=True))
            row.append(col)

            if st.can_toggle:
                btn = Gtk.Button(label="Disconnect" if st.connected else "Connect")
                btn.add_css_class("btn" if st.connected else "btn-primary")
                btn.set_valign(Gtk.Align.CENTER)
                btn.connect("clicked", self._on_toggle_provider, st.id, st.connected)
                row.append(btn)
            rows.append(row)
        page.append(self._group("Coding agents", rows))

    def _on_toggle_provider(self, _btn: Gtk.Button, provider_id: str, currently_connected: bool) -> None:
        if currently_connected:
            disconnect_provider(provider_id)
        else:
            connect_provider(provider_id)
        self._build_agents_tab()

    # --------------------------------------------------------- behavior page

    def _segmented(self, options: list[tuple[object, str]], current: object, on_pick: Callable[[object], None]) -> Gtk.Box:
        seg = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        seg.add_css_class("seg")
        first: Gtk.ToggleButton | None = None
        for value, label in options:
            b = Gtk.ToggleButton(label=label)
            if first is None:
                first = b
            else:
                b.set_group(first)
            if value == current:
                b.set_active(True)
            b.connect("toggled", lambda btn, v=value: btn.get_active() and on_pick(v))
            seg.append(b)
        return seg

    def _build_behavior_tab(self) -> None:
        page = self._pages["behavior"]
        self._clear_box(page)
        page.append(self._page_header("behavior", "Behavior"))

        current_scale = min(VALID_SCALE_OPTIONS, key=lambda s: abs(s - self.settings.scale))
        scale_seg = self._segmented(
            [(sc, f"{sc:g}×") for sc in VALID_SCALE_OPTIONS], current_scale, self._pick_scale
        )
        wander_seg = self._segmented(
            [("calm", "Calm"), ("active", "Active"), ("stay", "Stay put")],
            self.settings.wander_mode,
            self._pick_wander,
        )
        page.append(
            self._group(
                "Size & movement",
                [
                    self._row("Pet scale", "How big your pets appear on screen.", scale_seg, "⤢"),
                    self._row("Wandering", "How often they roam, climb, and explore.", wander_seg, "➶"),
                ],
            )
        )
        page.append(
            self._group(
                "Personality & visuals",
                [
                    self._switch_row("bubbles", "Speech bubbles", "Task status and quips above your pets.", "❝"),
                    self._switch_row("quips", "Ambient quips", "Expression-matched lines while relaxing or working.", "♪"),
                    self._switch_row("particles", "Particles & FX", "Hearts, sparkles, coffee steam, and sleepy zZz.", "✧"),
                    self._sound_volume_row(),
                    self._switch_row("eco_mode", "Eco framerate", "Walk at 30 Hz instead of 60 Hz to save power.", "◐"),
                ],
            )
        )
        page.append(
            self._group(
                "Live agent watchers",
                [
                    self._switch_row("auto_subagents", "Auto-spawn Glegle helpers", "Glegles appear when agents spin up subagents.", "⚇"),
                    self._switch_row("watch_antigravity", "Watch Google Antigravity", "Read-only detection of runs and subagents.", "A"),
                    self._switch_row("watch_codex", "Watch Codex CLI", "Detect running Codex sessions automatically.", "C"),
                    self._switch_row("watch_opencode", "Watch OpenCode", "Detect running OpenCode sessions automatically.", "O"),
                ],
            )
        )

    def _sound_volume_row(self) -> Gtk.Box:
        trail = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.0, 1.0, 0.05)
        slider.set_size_request(156, -1)
        slider.set_draw_value(False)
        slider.set_value(self.settings.sound_volume)
        slider.set_valign(Gtk.Align.CENTER)
        pct = int(round(self.settings.sound_volume * 100))
        self._sound_vol_badge = _label("Off" if pct <= 0 else f"{pct}%", "row-pct", xalign=1.0)
        self._sound_vol_badge.set_valign(Gtk.Align.CENTER)
        slider.connect("value-changed", self._on_sound_volume_changed)
        trail.append(slider)
        trail.append(self._sound_vol_badge)
        return self._row("Sound effects", "Volume for celebrations, headpats, and alerts.", trail, "♫")

    def _on_sound_volume_changed(self, scale: Gtk.Scale) -> None:
        val = round(max(0.0, min(1.0, scale.get_value())), 2)
        self.settings.sound_volume = val
        pct = int(round(val * 100))
        self._sound_vol_badge.set_text("Off" if pct <= 0 else f"{pct}%")
        if self._sound_save_timer_id is not None:
            GLib.source_remove(self._sound_save_timer_id)
        self._sound_save_timer_id = GLib.timeout_add(180, self._flush_sound_save)

    def _flush_sound_save(self) -> bool:
        self._sound_save_timer_id = None
        if not self._closed:
            self._emit_save()
        return False

    def _pick_scale(self, scale: object) -> None:
        self.settings.scale = float(scale)  # type: ignore[arg-type]
        self._emit_save()

    def _pick_wander(self, mode: object) -> None:
        self.settings.wander_mode = str(mode)
        self._emit_save()

    # ------------------------------------------------------------ stats page

    @staticmethod
    def _format_stats_values(d: PetStats) -> dict[str, str]:
        hrs = int(d.uptime_seconds // 3600)
        mins = int((d.uptime_seconds % 3600) // 60)
        uptime = f"{hrs}h {mins}m" if hrs else f"{mins}m {int(d.uptime_seconds % 60)}s"
        return {
            "uptime": uptime,
            "turns_celebrated": str(d.turns_celebrated),
            "alerts_seen": str(d.alerts_seen),
            "errors_seen": str(d.errors_seen),
            "headpats": str(d.headpats),
            "throws": str(d.throws),
            "naps": str(d.naps),
        }

    def _build_stats_tab(self) -> None:
        page = self._pages["stats"]
        self._clear_box(page)
        self._stat_labels.clear()
        self._stat_cards.clear()
        values = self._format_stats_values(self.stats.data)
        self._stat_prev = dict(values)

        reset_btn = Gtk.Button(label="Reset stats")
        reset_btn.add_css_class("btn-ghost-danger")
        reset_btn.connect("clicked", self._on_reset_stats)
        page.append(self._page_header("stats", "Stats", [reset_btn]))

        hero = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        hero.add_css_class("stat-hero")
        hcol = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        hcol.set_hexpand(True)
        hval = _label(values["uptime"], "stat-hero-val")
        hcol.append(hval)
        hcol.append(_label("Uptime together", "stat-hero-lbl"))
        hero.append(hcol)
        live = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        live.set_valign(Gtk.Align.START)
        live.append(_label("●", "live-dot"))
        live.append(_label("Live", "live-text"))
        hero.append(live)
        page.append(hero)
        self._stat_labels["uptime"] = hval
        self._stat_cards["uptime"] = hero

        grid = Gtk.FlowBox()
        grid.set_selection_mode(Gtk.SelectionMode.NONE)
        grid.set_homogeneous(True)
        grid.set_max_children_per_line(3)
        grid.set_min_children_per_line(2)
        grid.set_column_spacing(12)
        grid.set_row_spacing(12)
        for key, label, glyph_txt in (
            ("turns_celebrated", "Turns celebrated", "✓"),
            ("alerts_seen", "Alerts seen", "!"),
            ("errors_seen", "Errors witnessed", "✕"),
            ("headpats", "Headpats given", "♥"),
            ("throws", "Times thrown", "↗"),
            ("naps", "Cozy naps", "z"),
        ):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.add_css_class("stat")
            g = _glyph(glyph_txt, "stat-glyph")
            g.set_halign(Gtk.Align.START)
            card.append(g)
            v = _label(values[key], "stat-val")
            card.append(v)
            card.append(_label(label, "stat-lbl"))
            grid.append(card)
            self._stat_labels[key] = v
            self._stat_cards[key] = card
        page.append(grid)

    def _clear_stat_pulse(self, card: Gtk.Box) -> bool:
        if not self._closed:
            card.remove_css_class("stat-pulse")
        return False

    def _refresh_stats_live(self) -> bool:
        if self._closed:
            return False
        if self._on_settings_changed is None:
            self.stats.data = self.stats._load()
        values = self._format_stats_values(self.stats.data)
        for key, text in values.items():
            lbl = self._stat_labels.get(key)
            if lbl is None or self._stat_prev.get(key) == text:
                continue
            lbl.set_text(text)
            card = self._stat_cards.get(key)
            if card is not None and key != "uptime":
                card.add_css_class("stat-pulse")
                GLib.timeout_add(420, self._clear_stat_pulse, card)
        self._stat_prev = values
        return True

    def _on_reset_stats(self, _btn: Gtk.Button) -> None:
        self.stats.reset()
        self._build_stats_tab()


def run_standalone_settings() -> int:
    """Launch SettingsWindow standalone when the background pet daemon isn't running."""
    app = Gtk.Application(application_id=f"{APP_ID}.Settings", flags=Gio.ApplicationFlags.FLAGS_NONE)

    def on_activate(gtk_app: Gtk.Application) -> None:
        win = SettingsWindow(load_settings(), discover_packs(), StatsTracker(), application=gtk_app)
        win.present()

    app.connect("activate", on_activate)
    return app.run(None)
