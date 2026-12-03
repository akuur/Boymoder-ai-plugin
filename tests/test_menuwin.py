import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from boymoder_pet.menuwin import FloatingContextMenu
from boymoder_pet.packs import discover_packs
from boymoder_pet.settings import Settings


class _FakeCard:
    def __init__(self, coords, width: int = 222, height: int = 230) -> None:
        self._coords = coords
        self._width = width
        self._height = height

    def translate_coordinates(self, _dest, _x: float, _y: float):
        return self._coords

    def get_width(self) -> int:
        return self._width

    def get_height(self) -> int:
        return self._height

    def is_ancestor(self, _other) -> bool:
        return False


class _FakeMenuHarness:
    """Minimal harness exposing FloatingContextMenu's hit-test and close methods."""

    def __init__(self, coords, picked=None) -> None:
        self._card = _FakeCard(coords)
        self._picked = picked
        self._closed = False
        self._extra_backdrops = [MagicMock(), MagicMock()]
        self.closed_calls = 0
        self.destroyed = False

    def pick(self, _x: float, _y: float, _flags):
        return self._picked

    def destroy(self) -> None:
        self.destroyed = True

    def _on_closed_cb(self) -> None:
        self.closed_calls += 1

    _cleanup_extra_backdrops = FloatingContextMenu._cleanup_extra_backdrops
    close_menu = FloatingContextMenu.close_menu
    _close_menu = FloatingContextMenu._close_menu
    _is_point_inside_card = FloatingContextMenu._is_point_inside_card
    _on_backdrop_pressed = FloatingContextMenu._on_backdrop_pressed


class TestFloatingContextMenu(unittest.TestCase):
    def test_2tuple_translate_coordinates_inside_and_outside(self):
        # GTK4 PyGObject returns a 2-tuple (cx, cy) rather than (ok, cx, cy)
        harness = _FakeMenuHarness(coords=(200.0, 150.0))
        self.assertTrue(harness._is_point_inside_card(250.0, 200.0))
        self.assertFalse(harness._is_point_inside_card(10.0, 10.0))

        # Inside click keeps menu open
        harness._on_backdrop_pressed(None, 1, 250.0, 200.0)
        self.assertFalse(harness._closed)

        # Outside click closes menu without raising ValueError and cleans backdrops once
        harness._on_backdrop_pressed(None, 1, 10.0, 10.0)
        self.assertTrue(harness._closed)
        self.assertTrue(harness.destroyed)
        self.assertEqual(harness.closed_calls, 1)

        # Repeated close_menu is idempotent
        harness.close_menu()
        self.assertEqual(harness.closed_calls, 1)

    def test_none_and_3tuple_fallbacks_and_picked_descendant(self):
        # None coordinates -> outside
        h_none = _FakeMenuHarness(coords=None)
        h_none._on_backdrop_pressed(None, 1, 50.0, 50.0)
        self.assertTrue(h_none._closed)

        # 3-tuple (False, ...) -> outside
        h_false = _FakeMenuHarness(coords=(False, 200.0, 150.0))
        h_false._on_backdrop_pressed(None, 1, 220.0, 180.0)
        self.assertTrue(h_false._closed)

        # Picked child whose is_ancestor(card) is True -> stays open even if coords fail
        child = SimpleNamespace(is_ancestor=lambda target: target is h_picked._card)
        h_picked = _FakeMenuHarness(coords=None, picked=child)
        h_picked._on_backdrop_pressed(None, 1, 220.0, 180.0)
        self.assertFalse(h_picked._closed)

    def test_close_menu_destroys_all_extra_backdrops(self):
        harness = _FakeMenuHarness(coords=(200.0, 150.0))
        b1, b2 = harness._extra_backdrops
        harness.close_menu()
        b1.destroy.assert_called_once()
        b2.destroy.assert_called_once()
        self.assertEqual(harness._extra_backdrops, [])

    def test_live_gtk4_menu_dismiss_on_outside_click_and_subpages(self):
        disp = Gdk.Display.get_default()
        if disp is None:
            self.skipTest("No GDK display available")
        mons = disp.get_monitors()
        if mons.get_n_items() == 0:
            self.skipTest("No monitors available")

        app = Gtk.Application(application_id="dev.boymoder.testmenu")
        results: dict[str, object] = {}

        def on_activate(a):
            mon = mons.get_item(0)
            extra = [mons.get_item(i) for i in range(1, mons.get_n_items())]
            packs = discover_packs()
            s = Settings()
            closed_count = 0

            def on_closed():
                nonlocal closed_count
                closed_count += 1

            menu = FloatingContextMenu(
                mon,
                200,
                200,
                settings=s,
                packs=packs,
                activities=[],
                on_select_character=lambda _p: None,
                on_toggle_party=lambda: None,
                on_activity=lambda _act: None,
                on_closed=on_closed,
                extra_monitors=extra,
                application=a,
            )
            menu.present()

            def step1_check_inside():
                results["active_after_present"] = menu.is_active()
                results["extra_count"] = len(menu._extra_backdrops)
                # Click inside the card bounds should NOT close menu
                coords = menu._card.translate_coordinates(menu, 0, 0)
                cx, cy = coords if len(coords) == 2 else (coords[1], coords[2])
                menu._on_backdrop_pressed(None, 1, cx + 20, cy + 20)
                results["closed_after_inside_click"] = menu._closed
                # Click outside the card should close menu and extra backdrops
                menu._on_backdrop_pressed(None, 1, 5, 5)
                results["closed_after_outside_click"] = menu._closed
                results["closed_cb_count"] = closed_count
                results["remaining_backdrops"] = len(menu._extra_backdrops)
                a.quit()
                return False

            GLib.timeout_add(300, step1_check_inside)

        app.connect("activate", on_activate)
        app.run(None)

        self.assertFalse(results["closed_after_inside_click"])
        self.assertTrue(results["closed_after_outside_click"])
        self.assertEqual(results["closed_cb_count"], 1)
        self.assertEqual(results["remaining_backdrops"], 0)


if __name__ == "__main__":
    unittest.main()
