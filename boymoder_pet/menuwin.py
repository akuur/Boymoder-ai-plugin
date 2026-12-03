"""Layer-shell floating context menu for Wayland compositors (and X11 fallback)."""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from boymoder_pet.overlay import LayerShell, layer_shell_supported, monitor_to_rect
from boymoder_pet.packs import CharacterPack
from boymoder_pet.settings import VALID_SCALE_OPTIONS, Settings

def build_menu_css(opacity: float = 0.86) -> bytes:
    """Build frosted dark glass CSS for the floating context menu."""
    alpha = round(max(0.45, min(1.0, float(opacity))), 2)
    return f"""
window.boymoder-menu-backdrop {{
    background-color: transparent;
    background-image: none;
    box-shadow: none;
    border: none;
}}
.bm-menu-card {{
    background-color: rgba(18, 20, 29, {alpha});
    background-image: linear-gradient(160deg, rgba(255, 255, 255, 0.08), rgba(232, 93, 117, 0.04));
    color: #f3f4f8;
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 14px;
    padding: 6px;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.48);
}}
.bm-menu-item {{
    background: transparent;
    background-image: none;
    border: none;
    border-radius: 9px;
    padding: 7px 10px;
    color: #f3f4f8;
    font-weight: 500;
    box-shadow: none;
    transition: background-color 140ms ease, color 140ms ease;
}}
.bm-menu-item:hover {{
    background-color: rgba(232, 93, 117, 0.24);
}}
.bm-menu-danger:hover {{
    background-color: rgba(239, 68, 68, 0.28);
}}
.bm-menu-sep {{
    background-color: rgba(255, 255, 255, 0.11);
    min-height: 1px;
    margin: 4px 6px;
}}
.bm-menu-back {{
    color: #f4a3b5;
    font-weight: 600;
}}
""".encode("utf-8")


_MENU_CSS_PROVIDER: Gtk.CssProvider | None = None


def apply_menu_css(opacity: float = 0.86) -> None:
    """Install or update the floating context menu CSS provider live."""
    global _MENU_CSS_PROVIDER
    display = Gdk.Display.get_default()
    if display is None:
        return
    if _MENU_CSS_PROVIDER is None:
        _MENU_CSS_PROVIDER = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            display, _MENU_CSS_PROVIDER, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
    _MENU_CSS_PROVIDER.load_from_data(build_menu_css(opacity))


class _MenuBackdropWindow(Gtk.Window):
    """Full-monitor transparent click catcher for secondary monitors while the menu is open."""

    def __init__(
        self,
        monitor: Gdk.Monitor,
        on_dismiss: Callable[[], None],
        application: Gtk.Application | None = None,
    ) -> None:
        super().__init__(application=application)
        self.add_css_class("boymoder-menu-backdrop")
        self.set_decorated(False)
        if layer_shell_supported() and LayerShell is not None:
            LayerShell.init_for_window(self)
            LayerShell.set_namespace(self, "boymoder-pet-menu-backdrop")
            LayerShell.set_layer(self, LayerShell.Layer.OVERLAY)
            LayerShell.set_monitor(self, monitor)
            LayerShell.set_keyboard_mode(self, LayerShell.KeyboardMode.NONE)
            LayerShell.set_exclusive_zone(self, -1)
            for edge in (
                LayerShell.Edge.LEFT,
                LayerShell.Edge.RIGHT,
                LayerShell.Edge.TOP,
                LayerShell.Edge.BOTTOM,
            ):
                LayerShell.set_anchor(self, edge, True)

        catcher = Gtk.Box()
        catcher.set_hexpand(True)
        catcher.set_vexpand(True)
        self.set_child(catcher)

        click = Gtk.GestureClick.new()
        click.set_button(0)
        click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        click.connect("pressed", lambda *_args: on_dismiss())
        self.add_controller(click)


class FloatingContextMenu(Gtk.Window):
    """Full-monitor transparent click-outside backdrop hosting a positioned menu card."""

    MENU_WIDTH = 236

    def __init__(
        self,
        monitor: Gdk.Monitor,
        local_x: float,
        local_y: float,
        *,
        settings: Settings,
        packs: dict[str, CharacterPack],
        activities: list[str],
        on_select_character: Callable[[str], None],
        on_toggle_party: Callable[[], None],
        on_activity: Callable[[str], None],
        on_test_state: Callable[[str], None] | None = None,
        on_scale: Callable[[float], None] = lambda _s: None,
        on_wander: Callable[[str], None] = lambda _w: None,
        on_open_settings: Callable[[], None] = lambda: None,
        on_quit: Callable[[], None] = lambda: None,
        on_closed: Callable[[], None] = lambda: None,
        extra_monitors: list[Gdk.Monitor] | None = None,
        application: Gtk.Application | None = None,
    ) -> None:
        super().__init__(application=application)
        apply_menu_css(settings.ui_opacity)
        self.add_css_class("boymoder-menu-backdrop")
        self.set_decorated(False)
        self._on_closed_cb = on_closed
        self._closed = False
        self._was_active = False
        self._on_test_state = on_test_state
        self._extra_backdrops: list[Gtk.Window] = []

        mon_rect = monitor_to_rect(monitor)
        if layer_shell_supported() and LayerShell is not None:
            LayerShell.init_for_window(self)
            LayerShell.set_namespace(self, "boymoder-pet-menu")
            LayerShell.set_layer(self, LayerShell.Layer.OVERLAY)
            LayerShell.set_monitor(self, monitor)
            LayerShell.set_keyboard_mode(self, LayerShell.KeyboardMode.ON_DEMAND)
            LayerShell.set_exclusive_zone(self, -1)
            for edge in (
                LayerShell.Edge.LEFT,
                LayerShell.Edge.RIGHT,
                LayerShell.Edge.TOP,
                LayerShell.Edge.BOTTOM,
            ):
                LayerShell.set_anchor(self, edge, True)
            if extra_monitors:
                for extra_mon in extra_monitors:
                    if extra_mon is not monitor:
                        self._extra_backdrops.append(
                            _MenuBackdropWindow(
                                extra_mon,
                                on_dismiss=self.close_menu,
                                application=application,
                            )
                        )
        else:
            self.set_default_size(mon_rect.width, mon_rect.height)

        self.connect("destroy", self._cleanup_extra_backdrops)

        fixed = Gtk.Fixed()
        fixed.set_hexpand(True)
        fixed.set_vexpand(True)
        self.set_child(fixed)

        # Clicking anywhere outside the menu card (including desktop/background) closes the menu
        win_click = Gtk.GestureClick.new()
        win_click.set_button(0)
        win_click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        win_click.connect("pressed", self._on_backdrop_pressed)
        self.add_controller(win_click)

        self.connect("notify::is-active", self._on_active_changed)

        key_ctrl = Gtk.EventControllerKey.new()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        self._card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self._card.add_css_class("bm-menu-card")
        self._card.set_size_request(self.MENU_WIDTH, -1)

        self._stack = Gtk.Stack()
        self._stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
        self._stack.set_transition_duration(140)
        self._stack.set_vhomogeneous(False)
        self._card.append(self._stack)

        self._build_pages(
            settings=settings,
            packs=packs,
            activities=activities,
            on_select_character=on_select_character,
            on_toggle_party=on_toggle_party,
            on_activity=on_activity,
            on_scale=on_scale,
            on_wander=on_wander,
            on_open_settings=on_open_settings,
            on_quit=on_quit,
        )

        # Estimate initial height so menu opens upward cleanly when Boymoder is on the taskbar
        est_height = 310
        px = max(12, min(mon_rect.width - self.MENU_WIDTH - 12, int(local_x)))
        if local_y + est_height > mon_rect.height - 12:
            py = max(12, int(local_y) - est_height)
        else:
            py = max(12, int(local_y))
        fixed.put(self._card, px, py)

    def present(self) -> None:
        for backdrop in self._extra_backdrops:
            backdrop.present()
        super().present()

    def _cleanup_extra_backdrops(self, *_args) -> None:
        for backdrop in self._extra_backdrops:
            backdrop.destroy()
        self._extra_backdrops.clear()

    def close_menu(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._cleanup_extra_backdrops()
        self.destroy()
        self._on_closed_cb()

    def _close_menu(self) -> None:
        self.close_menu()

    def _on_active_changed(self, _win, _pspec) -> None:
        if self.is_active():
            self._was_active = True
        elif self._was_active:
            self.close_menu()

    def _is_point_inside_card(self, x: float, y: float) -> bool:
        picked = self.pick(x, y, Gtk.PickFlags.DEFAULT)
        if picked is not None and (picked is self._card or picked.is_ancestor(self._card)):
            return True
        coords = self._card.translate_coordinates(self, 0, 0)
        if coords is None:
            return False
        if len(coords) == 3:
            ok, cx, cy = coords
            if not ok:
                return False
        else:
            cx, cy = coords
        w = self._card.get_width()
        h = self._card.get_height()
        return w > 0 and h > 0 and cx <= x <= cx + w and cy <= y <= cy + h

    def _on_backdrop_pressed(self, _g, _n: int, x: float, y: float) -> None:
        if self._is_point_inside_card(x, y):
            return
        self.close_menu()

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self._close_menu()
            return True
        return False

    def _menu_btn(self, label: str, callback: Callable[[], None], *, danger: bool = False, submenu: bool = False) -> Gtk.Button:
        btn = Gtk.Button()
        btn.add_css_class("bm-menu-item")
        if danger:
            btn.add_css_class("bm-menu-danger")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = Gtk.Label(label=label)
        lbl.set_xalign(0)
        lbl.set_hexpand(True)
        row.append(lbl)
        if submenu:
            arrow = Gtk.Label(label="›")
            arrow.set_opacity(0.65)
            row.append(arrow)
        btn.set_child(row)
        btn.connect("clicked", lambda _b: callback())
        return btn

    def _sep(self) -> Gtk.Separator:
        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.add_css_class("bm-menu-sep")
        return sep

    def _make_subpage(self, name: str, title: str) -> Gtk.Box:
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        back = Gtk.Button(label=f"‹  {title}")
        back.add_css_class("bm-menu-item")
        back.add_css_class("bm-menu-back")
        back.set_halign(Gtk.Align.FILL)
        back.connect("clicked", lambda _b: self._stack.set_visible_child_name("main"))
        page.append(back)
        page.append(self._sep())
        self._stack.add_named(page, name)
        return page

    def _run_and_close(self, fn: Callable[..., None], *args) -> None:
        fn(*args)
        self._close_menu()

    def _build_pages(
        self,
        *,
        settings: Settings,
        packs: dict[str, CharacterPack],
        activities: list[str],
        on_select_character: Callable[[str], None],
        on_toggle_party: Callable[[], None],
        on_activity: Callable[[str], None],
        on_scale: Callable[[float], None],
        on_wander: Callable[[str], None],
        on_open_settings: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        main = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        main.append(self._menu_btn("Character", lambda: self._stack.set_visible_child_name("chars"), submenu=True))
        party_lbl = "✓ Party Mode (Glegles)" if settings.party_mode else "Party Mode (Glegles)"
        main.append(self._menu_btn(party_lbl, lambda: self._run_and_close(on_toggle_party)))
        if activities:
            main.append(self._menu_btn("Actions", lambda: self._stack.set_visible_child_name("actions"), submenu=True))
        main.append(self._sep())
        main.append(self._menu_btn("Scale", lambda: self._stack.set_visible_child_name("scale"), submenu=True))
        main.append(self._menu_btn("Movement", lambda: self._stack.set_visible_child_name("wander"), submenu=True))
        main.append(self._sep())
        main.append(self._menu_btn("Settings & Agents…", lambda: self._run_and_close(on_open_settings)))
        main.append(self._menu_btn("Quit Boymoder Pet", lambda: self._run_and_close(on_quit), danger=True))
        self._stack.add_named(main, "main")

        # Subpage: Character
        p_chars = self._make_subpage("chars", "Character")
        ordered_pids = sorted(
            packs.keys(),
            key=lambda pid: (0 if pid == "boymoder" else (1 if packs[pid].role == "main" else 2), pid),
        )
        for pid in ordered_pids:
            mark = "● " if pid == settings.character else "   "
            p_chars.append(
                self._menu_btn(f"{mark}{packs[pid].name}", lambda p=pid: self._run_and_close(on_select_character, p))
            )

        # Subpage: Actions
        if activities:
            p_act = self._make_subpage("actions", "Actions")
            for act in activities:
                p_act.append(
                    self._menu_btn(act.replace("_", " ").title(), lambda a=act: self._run_and_close(on_activity, a))
                )
            p_act.append(self._menu_btn("Take a Nap", lambda: self._run_and_close(on_activity, "nap")))

        # Subpage: Scale
        p_scale = self._make_subpage("scale", "Scale")
        for sc in VALID_SCALE_OPTIONS:
            mark = "● " if abs(settings.scale - sc) < 0.05 else "   "
            p_scale.append(self._menu_btn(f"{mark}{sc:g}x", lambda v=sc: self._run_and_close(on_scale, v)))

        # Subpage: Movement
        p_wander = self._make_subpage("wander", "Movement")
        for wm, title in (("calm", "Calm"), ("active", "Active"), ("stay", "Stay Put")):
            mark = "● " if settings.wander_mode == wm else "   "
            p_wander.append(self._menu_btn(f"{mark}{title}", lambda m=wm: self._run_and_close(on_wander, m)))

        self._stack.set_visible_child_name("main")
