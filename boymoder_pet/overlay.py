"""GTK4 + Gtk4LayerShell multi-monitor click-through overlay with X11 fallback."""

from __future__ import annotations

import os
from typing import Callable

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

try:
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

    _HAS_LAYER_SHELL = True
except (ValueError, ImportError):
    LayerShell = None
    _HAS_LAYER_SHELL = False

from boymoder_pet.physics import MonitorRect

TRANSPARENT_CSS = b"""
window.boymoder-overlay {
    background-color: transparent;
    background-image: none;
    box-shadow: none;
    border: none;
}
"""


def layer_shell_supported() -> bool:
    return bool(_HAS_LAYER_SHELL and LayerShell is not None and LayerShell.is_supported())


def make_gdk_rect(x: int, y: int, width: int, height: int) -> Gdk.Rectangle:
    """Create a Gdk.Rectangle with explicit field assignment (PyGObject ignores constructor kwargs)."""
    rect = Gdk.Rectangle()
    rect.x = int(x)
    rect.y = int(y)
    rect.width = max(1, int(width))
    rect.height = max(1, int(height))
    return rect


def monitor_to_rect(monitor: Gdk.Monitor) -> MonitorRect:
    g = monitor.get_geometry()
    connector = ""
    try:
        connector = monitor.get_connector() or ""
    except Exception:
        connector = ""
    return MonitorRect(g.x, g.y, g.width, g.height, connector)


def _rects_intersect(ax: int, ay: int, aw: int, ah: int, b: MonitorRect) -> bool:
    return ax < b.x + b.width and ax + aw > b.x and ay < b.y + b.height and ay + ah > b.y


class PetCanvas(Gtk.DrawingArea):
    """Transparent Gtk.DrawingArea for one pet + its speech bubble/particles."""

    def __init__(self, width: int, height: int) -> None:
        super().__init__()
        self.active = False
        self._painter: Callable[[cairo.Context, int, int], None] | None = None
        self.set_size(width, height)
        self.set_draw_func(self._on_draw)

    def set_size(self, width: int, height: int) -> None:
        if (width, height) != (self.get_content_width(), self.get_content_height()):
            self.set_content_width(width)
            self.set_content_height(height)

    def set_painter(self, painter: Callable[[cairo.Context, int, int], None] | None) -> None:
        self._painter = painter

    def _on_draw(self, _area: Gtk.DrawingArea, ctx: cairo.Context, width: int, height: int) -> None:
        ctx.set_operator(cairo.OPERATOR_SOURCE)
        ctx.set_source_rgba(0, 0, 0, 0)
        ctx.paint()
        ctx.set_operator(cairo.OPERATOR_OVER)
        if self.active and self._painter is not None:
            self._painter(ctx, width, height)


class MonitorOverlay(Gtk.Window):
    """Full-monitor transparent overlay with per-pet input-region click-through."""

    def __init__(self, monitor: Gdk.Monitor, use_layer_shell: bool) -> None:
        super().__init__()
        self.monitor = monitor
        self.rect = monitor_to_rect(monitor)
        self.use_layer_shell = use_layer_shell
        self.add_css_class("boymoder-overlay")
        self.set_decorated(False)
        self.set_can_focus(False)

        if self.use_layer_shell and LayerShell is not None:
            LayerShell.init_for_window(self)
            LayerShell.set_namespace(self, "boymoder-pet")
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
        else:
            self.set_default_size(self.rect.width, self.rect.height)

        self.canvas = Gtk.Fixed()
        self.set_child(self.canvas)

        self._widgets: dict[str, PetCanvas] = {}
        self._positions: dict[str, tuple[int, int]] = {}
        self._input_rects: dict[str, tuple[int, int, int, int]] = {}
        self._last_region_rects: list[tuple[int, int, int, int]] = []
        self.connect("realize", lambda _w: self._apply_input_region())

    def set_menu_open(self, is_open: bool) -> None:
        if self.use_layer_shell and LayerShell is not None:
            mode = LayerShell.KeyboardMode.ON_DEMAND if is_open else LayerShell.KeyboardMode.NONE
            LayerShell.set_keyboard_mode(self, mode)

    def ensure_canvas(self, actor_id: str, width: int, height: int) -> PetCanvas:
        widget = self._widgets.get(actor_id)
        if widget is None:
            widget = PetCanvas(width, height)
            self._widgets[actor_id] = widget
            self.canvas.put(widget, 0, 0)
        else:
            widget.set_size(width, height)
        return widget

    def remove_canvas(self, actor_id: str) -> None:
        self._input_rects.pop(actor_id, None)
        self._positions.pop(actor_id, None)
        widget = self._widgets.pop(actor_id, None)
        if widget is not None:
            self.canvas.remove(widget)

    def place(
        self,
        actor_id: str,
        sprite_gx: int,
        sprite_gy: int,
        sprite_px: int,
        canvas_w: int,
        canvas_h: int,
        offset_x: int,
        offset_y: int,
        painter: Callable[[cairo.Context, int, int], None],
    ) -> bool:
        canvas_gx = sprite_gx - offset_x
        canvas_gy = sprite_gy - offset_y
        if not _rects_intersect(canvas_gx, canvas_gy, canvas_w, canvas_h, self.rect):
            self.park(actor_id)
            return False

        widget = self.ensure_canvas(actor_id, canvas_w, canvas_h)
        widget.set_painter(painter)
        local_cx = canvas_gx - self.rect.x
        local_cy = canvas_gy - self.rect.y
        if self._positions.get(actor_id) != (local_cx, local_cy):
            self.canvas.move(widget, local_cx, local_cy)
            self._positions[actor_id] = (local_cx, local_cy)
        widget.active = True
        widget.queue_draw()

        # Input region covers only the clickable sprite box (clamped to monitor)
        sx = max(0, sprite_gx - self.rect.x)
        sy = max(0, sprite_gy - self.rect.y)
        sw = min(self.rect.width - sx, sprite_px)
        sh = min(self.rect.height - sy, sprite_px)
        if sw > 0 and sh > 0:
            self._input_rects[actor_id] = (sx, sy, sw, sh)
        else:
            self._input_rects.pop(actor_id, None)
        return True

    def park(self, actor_id: str) -> None:
        self._input_rects.pop(actor_id, None)
        widget = self._widgets.get(actor_id)
        if widget is not None and widget.active:
            widget.active = False
            widget.queue_draw()

    def commit_input_region(self) -> None:
        rects = sorted(self._input_rects.values())
        if rects != self._last_region_rects:
            self._last_region_rects = rects
            self._apply_input_region()

    def _apply_input_region(self) -> None:
        surface = self.get_surface()
        if surface is None:
            return
        region = cairo.Region()
        for x, y, w, h in self._last_region_rects:
            region.union(cairo.RectangleInt(x, y, w, h))
        try:
            surface.set_input_region(region)
        except Exception:
            pass
