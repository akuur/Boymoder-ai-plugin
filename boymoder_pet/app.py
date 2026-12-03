"""Main GTK4 desktop pet application, multi-actor coordinator, IPC, and context menu."""

from __future__ import annotations

import json
import logging
import math
import os
import signal
import socket
import sys
import threading
import time
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from boymoder_pet import APP_ID
from boymoder_pet.focus import focus_agent_window
from boymoder_pet.menuwin import FloatingContextMenu, apply_menu_css
from boymoder_pet.overlay import (
    TRANSPARENT_CSS,
    MonitorOverlay,
    layer_shell_supported,
)
from boymoder_pet.packs import CharacterPack, discover_packs
from boymoder_pet.paths import ensure_dir, ipc_socket_path, pid_file
from boymoder_pet.pet_actor import PetActor
from boymoder_pet.physics import MonitorRect
from boymoder_pet.settings import (
    DEFAULT_PARTY_MEMBERS,
    Settings,
    load_settings,
    save_settings,
)
from boymoder_pet.settingswin import SettingsWindow
from boymoder_pet.sounds import play_sfx
from boymoder_pet.statefeed import StateFeed, remove_session, write_session_event
from boymoder_pet.stats import StatsTracker
from boymoder_pet.watchers import WatcherManager

logger = logging.getLogger("boymoder_pet")

FRAME_MS = 1000 // 60
DRAG_DEADZONE_PX = 18.0
THROW_SPEED_MIN = 5.0


class BoymoderApp(Gtk.Application):
    """Drives multi-monitor overlays, Boymoder + Glegle actors, and agent watchers."""

    def __init__(
        self,
        *,
        smoke_test: bool = False,
        debug: bool = False,
        monitor: str = "",
        open_settings: bool = False,
    ) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.smoke_test = smoke_test
        self.debug = debug
        self.preferred_monitor = monitor
        self.open_settings_on_start = open_settings

        self.settings: Settings = load_settings()
        if monitor:
            self.settings.monitor = monitor
        self.packs: dict[str, CharacterPack] = discover_packs()
        self.stats = StatsTracker()
        self.statefeed = StateFeed()
        self.watchers = WatcherManager()

        self._display: Gdk.Display | None = None
        self._overlays: list[MonitorOverlay] = []
        self._actors: dict[str, PetActor] = {}
        self._manual_state: str | None = None
        self._settings_win: SettingsWindow | None = None
        self._active_menu: FloatingContextMenu | None = None

        self._frame_timer_id: int | None = None
        self._poll_timer_id: int | None = None
        self._tick_counter: int = 0
        self._last_frame_ts: float = time.monotonic()
        self._smoke_frames_left: int = 6

        self._drag_actor_id: str | None = None
        self._drag_overlay: MonitorOverlay | None = None
        self._drag_start_gx: float = 0.0
        self._drag_start_gy: float = 0.0
        self._drag_prev_gx: float = 0.0
        self._drag_prev_gy: float = 0.0
        self._grab_offset_x: float = 0.0
        self._grab_offset_y: float = 0.0
        self._drag_vx: float = 0.0
        self._drag_vy: float = 0.0
        self._drag_last_move_ts: float = 0.0
        self._drag_moved: bool = False

        self._ipc_sock: socket.socket | None = None
        self._ipc_stop = threading.Event()

    def do_activate(self) -> None:
        Gtk.Window.set_default_icon_name("boymoder-pet")
        self._display = Gdk.Display.get_default()
        if self._display is not None:
            provider = Gtk.CssProvider()
            provider.load_from_data(TRANSPARENT_CSS)
            Gtk.StyleContext.add_provider_for_display(
                self._display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        self._build_overlays()
        if self._display is not None:
            self._monitors_model = self._display.get_monitors()
            self._monitors_model.connect("items-changed", self._on_monitors_changed)

        self._sync_actors(subagents=[])
        if not self.smoke_test:
            self._start_ipc()
            self._write_pid()

        self._frame_timer_id = GLib.timeout_add(FRAME_MS, self._on_frame_tick)
        self._poll_timer_id = GLib.timeout_add(1000, self._on_poll_tick)

        if self.open_settings_on_start and not self.smoke_test:
            self.open_settings_window()

        self.hold()

    def _build_overlays(self) -> None:
        if self._active_menu is not None:
            self._active_menu.close_menu()
            self._active_menu = None
        for ov in self._overlays:
            ov.destroy()
        self._overlays = []
        if self._display is None:
            return
        use_ls = layer_shell_supported()
        monitors = self._display.get_monitors()
        count = monitors.get_n_items()
        if not use_ls and count > 0:
            count = 1  # X11 / non-layer-shell fallback uses primary monitor window
        for i in range(count):
            mon = monitors.get_item(i)
            ov = MonitorOverlay(mon, use_layer_shell=use_ls)
            self._attach_gestures(ov)
            ov.present()
            self._overlays.append(ov)

    def _on_monitors_changed(self, *_args) -> None:
        self._build_overlays()
        rects = self._monitor_rects()
        for actor in self._actors.values():
            actor.physics.set_monitors(rects, preferred_name=self.settings.monitor)

    def _monitor_rects(self) -> list[MonitorRect]:
        if self._overlays:
            return [ov.rect for ov in self._overlays]
        return [MonitorRect(0, 0, 1920, 1080, "default")]

    def _get_pack(self, pack_id: str) -> CharacterPack:
        if pack_id in self.packs:
            return self.packs[pack_id]
        if "boymoder" in self.packs:
            return self.packs["boymoder"]
        return next(iter(self.packs.values()))

    def _sync_actors(self, subagents: list[dict[str, str]]) -> None:
        rects = self._monitor_rects()
        main_pack = self._get_pack(self.settings.character)
        main = self._actors.get("main")
        if main is None or main.pack.id != main_pack.id:
            self._actors["main"] = PetActor("main", main_pack, rects, self.settings, is_primary=True)
        else:
            main.resize_for_scale(self.settings.scale)

        desired_companions: list[tuple[str, str, str, str]] = []
        # 1) Active subagents when auto_subagents is enabled
        glegle_pool = [p for p in DEFAULT_PARTY_MEMBERS if p in self.packs] or [main_pack.id]
        if self.settings.auto_subagents and subagents:
            for idx, sub in enumerate(subagents[:4]):
                pid = glegle_pool[idx % len(glegle_pool)]
                desired_companions.append(
                    (
                        f"sub:{sub.get('id', idx)}",
                        pid,
                        sub.get("role", "Helper")[:18],
                        sub.get("state", "working"),
                    )
                )
        # 2) Party mode companions
        if self.settings.party_mode:
            existing_packs = {c[1] for c in desired_companions}
            for pid in self.settings.party_members:
                if pid in self.packs and pid != self.settings.character and pid not in existing_packs:
                    desired_companions.append((f"party:{pid}", pid, "", "idle"))

        desired_ids = {"main", *(c[0] for c in desired_companions)}
        for stale_id in [aid for aid in list(self._actors.keys()) if aid not in desired_ids]:
            self._actors.pop(stale_id, None)
            for ov in self._overlays:
                ov.remove_canvas(stale_id)

        for aid, pid, badge, sub_state in desired_companions:
            pack = self._get_pack(pid)
            actor = self._actors.get(aid)
            if actor is None or actor.pack.id != pack.id:
                actor = PetActor(aid, pack, rects, self.settings, is_primary=False, role_badge=badge)
                self._actors[aid] = actor
            else:
                actor.role_badge = badge
                actor.resize_for_scale(self.settings.scale)
            if aid.startswith("sub:"):
                actor.set_agent_state(sub_state, badge, settings=self.settings)

    # --- Gestures & Menu ---

    def _attach_gestures(self, overlay: MonitorOverlay) -> None:
        drag = Gtk.GestureDrag.new()
        drag.set_button(1)
        drag.connect("drag-begin", self._on_drag_begin, overlay)
        drag.connect("drag-update", self._on_drag_update, overlay)
        drag.connect("drag-end", self._on_drag_end, overlay)
        overlay.canvas.add_controller(drag)

        rclick = Gtk.GestureClick.new()
        rclick.set_button(3)
        rclick.connect("pressed", self._on_right_click, overlay)
        overlay.canvas.add_controller(rclick)

    def _find_actor_at(self, overlay: MonitorOverlay, lx: float, ly: float) -> PetActor | None:
        gx = overlay.rect.x + lx
        gy = overlay.rect.y + ly
        # Check companions first if overlapping, then main
        ordered = sorted(self._actors.values(), key=lambda a: 1 if a.is_primary else 0)
        for actor in ordered:
            if actor.hit_test(gx, gy):
                return actor
        return None

    def _on_drag_begin(self, _g, x: float, y: float, overlay: MonitorOverlay) -> None:
        if self._active_menu is not None:
            self._active_menu.close_menu()
            self._active_menu = None
            return
        actor = self._find_actor_at(overlay, x, y)
        if actor is None:
            return
        self._drag_actor_id = actor.actor_id
        self._drag_overlay = overlay
        gx = overlay.rect.x + x
        gy = overlay.rect.y + y
        self._drag_start_gx = self._drag_prev_gx = gx
        self._drag_start_gy = self._drag_prev_gy = gy
        self._grab_offset_x = gx - actor.physics.x
        self._grab_offset_y = gy - actor.physics.y
        self._drag_vx = self._drag_vy = 0.0
        self._drag_last_move_ts = time.monotonic()
        self._drag_moved = False

    def _on_drag_update(self, _g, dx: float, dy: float, overlay: MonitorOverlay) -> None:
        if not self._drag_actor_id or self._drag_overlay is not overlay:
            return
        actor = self._actors.get(self._drag_actor_id)
        if actor is None:
            return
        cur_gx = self._drag_start_gx + dx
        cur_gy = self._drag_start_gy + dy
        if not self._drag_moved:
            if math.hypot(dx, dy) < DRAG_DEADZONE_PX:
                return
            self._drag_moved = True
            self._drag_prev_gx, self._drag_prev_gy = cur_gx, cur_gy
            actor.physics.begin_drag()
        vx = cur_gx - self._drag_prev_gx
        vy = cur_gy - self._drag_prev_gy
        self._drag_prev_gx, self._drag_prev_gy = cur_gx, cur_gy
        self._drag_vx = self._drag_vx * 0.55 + vx * 0.45
        self._drag_vy = self._drag_vy * 0.55 + vy * 0.45
        self._drag_last_move_ts = time.monotonic()
        actor._drag_vx = self._drag_vx
        actor.physics.drag_to(cur_gx - self._grab_offset_x, cur_gy - self._grab_offset_y)

    def _on_drag_end(self, _g, _dx: float, _dy: float, overlay: MonitorOverlay) -> None:
        if not self._drag_actor_id or self._drag_overlay is not overlay:
            return
        actor = self._actors.get(self._drag_actor_id)
        self._drag_actor_id = None
        self._drag_overlay = None
        if actor is None:
            return
        if not self._drag_moved:
            actor.on_petted(self.settings)
            self.stats.inc("headpats")
            play_sfx("pet", volume=self.settings.sound_volume)
            if actor.is_primary and actor.agent_state == "attention" and actor.agent_app:
                focus_agent_window(actor.agent_app, actor.agent_pid)
            return

        if (time.monotonic() - self._drag_last_move_ts) > 0.12:
            self._drag_vx = 0.0
            self._drag_vy = 0.0
        speed = math.hypot(self._drag_vx, self._drag_vy)
        if speed >= THROW_SPEED_MIN:
            actor.physics.end_drag(self._drag_vx, self._drag_vy)
            self.stats.inc("throws")
        else:
            actor.physics.end_drag(0.0, 0.0)

    def _on_right_click(self, _g, _n_press: int, x: float, y: float, overlay: MonitorOverlay) -> None:
        actor = self._find_actor_at(overlay, x, y)
        if actor is None:
            actor = self._actors.get("main")
        if actor is None:
            return
        if self._active_menu is not None:
            self._active_menu.close_menu()
            self._active_menu = None

        main_actor = self._actors.get("main")
        activities = list(main_actor.pack.activities) if main_actor else []

        def on_closed() -> None:
            self._active_menu = None

        menu = FloatingContextMenu(
            overlay.monitor,
            x,
            y,
            settings=self.settings,
            packs=self.packs,
            activities=activities,
            on_select_character=self._select_character,
            on_toggle_party=self._toggle_party,
            on_activity=self._trigger_activity,
            on_test_state=self._trigger_test_state,
            on_scale=self._set_scale,
            on_wander=self._set_wander_mode,
            on_open_settings=self.open_settings_window,
            on_quit=self.quit_app,
            on_closed=on_closed,
            extra_monitors=[ov.monitor for ov in self._overlays if ov.monitor is not overlay.monitor],
            application=self,
        )
        self._active_menu = menu
        menu.present()

    def _select_character(self, pack_id: str) -> None:
        self.settings.character = pack_id
        save_settings(self.settings)
        self._sync_actors([])

    def _toggle_party(self) -> None:
        self.settings.party_mode = not self.settings.party_mode
        save_settings(self.settings)
        self._sync_actors([])

    def _trigger_activity(self, act_name: str) -> None:
        main = self._actors.get("main")
        if main is None:
            return
        if act_name == "nap":
            main.physics.force_nap()
            self.stats.inc("naps")
        else:
            main.physics.force_activity(act_name, duration_frames=420)

    def _trigger_test_state(self, st: str) -> None:
        if st == "auto":
            self._manual_state = None
            remove_session("demo", "demo")
            self._on_poll_tick()
        else:
            self._manual_state = st
            write_session_event("demo", st, detail=f"Preview: {st}", session_id="demo")
            self._on_poll_tick()

    def _set_scale(self, scale: float) -> None:
        self.settings.scale = float(scale)
        save_settings(self.settings)
        for a in self._actors.values():
            a.resize_for_scale(self.settings.scale)

    def _set_wander_mode(self, mode: str) -> None:
        self.settings.wander_mode = mode
        save_settings(self.settings)

    # --- Loop & Watchers ---

    def _on_frame_tick(self) -> bool:
        now = time.monotonic()
        dt = max(0.004, min(0.05, now - self._last_frame_ts))
        self._last_frame_ts = now
        self._tick_counter += 1

        if self.settings.eco_mode and (self._tick_counter % 2 == 1):
            main = self._actors.get("main")
            if main is not None and not main.physics.dragged:
                return True

        self.stats.tick_uptime()

        for actor in self._actors.values():
            stat_inc = actor.update(dt, self.settings)
            if stat_inc:
                self.stats.inc(stat_inc)

        for overlay in self._overlays:
            for actor in self._actors.values():
                cw, ch = actor.canvas_size()
                ox, oy = actor.offsets()
                gx = int(round(actor.physics.x))
                gy = int(round(actor.physics.y))
                overlay.place(
                    actor.actor_id,
                    gx,
                    gy,
                    actor.sprite_px,
                    cw,
                    ch,
                    ox,
                    oy,
                    lambda ctx, w, h, a=actor: a.draw(ctx, w, h, self.settings),
                )
            overlay.commit_input_region()

        if self.smoke_test:
            self._smoke_frames_left -= 1
            if self._smoke_frames_left <= 0:
                diag = {
                    "layer_shell_supported": layer_shell_supported(),
                    "monitors": [m.name or f"mon-{i}" for i, m in enumerate(self._monitor_rects())],
                    "packs_loaded": sorted(self.packs.keys()),
                    "active_actors": sorted(self._actors.keys()),
                }
                print(json.dumps(diag, indent=2))
                self.quit_app()
                return False

        return True

    def _on_poll_tick(self) -> bool:
        watcher_sessions = self.watchers.poll(self.settings)
        snap = self.statefeed.resolve(extra_sessions=watcher_sessions)
        self._sync_actors(snap.subagents)

        main = self._actors.get("main")
        if main is not None:
            sound, stat_inc = main.set_agent_state(
                snap.state,
                snap.detail,
                snap.provider,
                snap.app,
                snap.pid,
                settings=self.settings,
            )
            if stat_inc:
                self.stats.inc(stat_inc)
            if sound:
                play_sfx(sound, volume=self.settings.sound_volume)
        return True

    # --- Settings Window & IPC ---

    def open_settings_window(self) -> None:
        if self._settings_win is not None and self._settings_win.get_visible():
            self._settings_win.present()
            return

        def on_changed(new_settings: Settings) -> None:
            self.settings = new_settings
            apply_menu_css(new_settings.ui_opacity)
            self._sync_actors([])

        def on_reload() -> dict[str, CharacterPack]:
            self.packs = discover_packs()
            self._sync_actors([])
            return self.packs

        def on_test(state_id: str) -> None:
            if state_id == "idle":
                remove_session("demo", "demo")
            else:
                write_session_event("demo", state_id, detail=f"Test: {state_id}", session_id="demo")
            self._on_poll_tick()

        self._settings_win = SettingsWindow(
            self.settings,
            self.packs,
            self.stats,
            on_settings_changed=on_changed,
            on_reload_packs=on_reload,
            on_test_state=on_test,
            application=self,
        )
        self._settings_win.connect("close-request", self._on_settings_closed)
        self._settings_win.present()

    def _on_settings_closed(self, _win) -> bool:
        self._settings_win = None
        return False

    def _start_ipc(self) -> None:
        sock_path = ipc_socket_path()
        ensure_dir(sock_path.parent)
        try:
            if sock_path.exists():
                sock_path.unlink()
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(str(sock_path))
            srv.listen(8)
            srv.settimeout(0.4)
            self._ipc_sock = srv
        except OSError:
            return

        def loop() -> None:
            while not self._ipc_stop.is_set() and self._ipc_sock is not None:
                try:
                    conn, _ = self._ipc_sock.accept()
                except TimeoutError:
                    continue
                except OSError:
                    break
                with conn:
                    try:
                        data = conn.recv(4096).decode("utf-8", errors="ignore").strip()
                        if not data:
                            continue
                        msg = json.loads(data.splitlines()[0])
                        cmd = msg.get("cmd")
                        if cmd == "open_settings":
                            GLib.idle_add(self.open_settings_window)
                        elif cmd == "quit":
                            GLib.idle_add(self.quit_app)
                        elif cmd == "reload":
                            GLib.idle_add(lambda: (setattr(self, "packs", discover_packs()), self._sync_actors([]), False)[-1])
                    except Exception:
                        pass

        t = threading.Thread(target=loop, daemon=True)
        t.start()

    def _write_pid(self) -> None:
        pf = pid_file()
        ensure_dir(pf.parent)
        try:
            pf.write_text(f"{os.getpid()}\n", encoding="utf-8")
        except OSError:
            pass

    def quit_app(self) -> None:
        self._ipc_stop.set()
        if self._frame_timer_id is not None:
            GLib.source_remove(self._frame_timer_id)
            self._frame_timer_id = None
        if self._poll_timer_id is not None:
            GLib.source_remove(self._poll_timer_id)
            self._poll_timer_id = None
        if not self.smoke_test:
            self.stats.flush()
            for p in (ipc_socket_path(), pid_file()):
                try:
                    if p.exists():
                        p.unlink()
                except OSError:
                    pass
        if self._ipc_sock is not None:
            try:
                self._ipc_sock.close()
            except OSError:
                pass
            self._ipc_sock = None
        if self._active_menu is not None:
            self._active_menu.close_menu()
            self._active_menu = None
        for ov in self._overlays:
            ov.destroy()
        self._overlays.clear()
        self.quit()


def run_app(*, smoke_test: bool = False, debug: bool = False, monitor: str = "", open_settings: bool = False) -> int:
    logging.basicConfig(level=logging.DEBUG if debug else logging.WARNING)
    app = BoymoderApp(
        smoke_test=smoke_test,
        debug=debug,
        monitor=monitor,
        open_settings=open_settings,
    )
    signal.signal(signal.SIGINT, lambda *_: GLib.idle_add(app.quit_app))
    signal.signal(signal.SIGTERM, lambda *_: GLib.idle_add(app.quit_app))
    return app.run(None)
