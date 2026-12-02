"""Per-pet actor controller binding a CharacterPack, WanderEngine, particles, and speech bubble."""

from __future__ import annotations

import random
import time
from typing import Any

from boymoder_pet.packs import CharacterPack
from boymoder_pet.particles import ParticleSystem
from boymoder_pet.physics import MonitorRect, Move, WanderEngine
from boymoder_pet.render import BUBBLE_HEADROOM_PX, BUBBLE_SIDE_PAD_PX, canvas_dimensions, render_pet_frame
from boymoder_pet.settings import Settings

STATE_BUBBLE_ACCENT: dict[str, tuple[float, float, float]] = {
    "idle": (0.76, 0.56, 0.92),
    "thinking": (0.42, 0.72, 0.98),
    "working": (0.38, 0.84, 0.68),
    "attention": (0.98, 0.68, 0.22),
    "celebrating": (0.98, 0.82, 0.28),
    "error": (0.96, 0.36, 0.42),
}

ANIM_TO_QUIP: dict[str, str] = {
    "idle": "idle",
    "idle_look": "idle",
    "blush": "blush",
    "sit": "sit",
    "sit_blush": "blush",
    "sleep": "sleep",
    "work": "working",
    "thinking": "thinking",
    "attention": "attention",
    "celebrate": "celebrating",
    "error": "error",
    "drag": "drag",
    "fall": "drag",
    "climb": "climb",
    "ceiling": "ceiling",
    "land_hard": "land_hard",
    "coffee": "coffee",
    "phone": "phone",
    "gaming": "gaming",
    "music": "music",
    "read": "read",
    "chat": "chat",
    "dance": "dance",
    "stretch": "stretch",
}


class PetActor:
    """One animated desktop pet instance (main Boymoder or a Glegle companion/subagent)."""

    def __init__(
        self,
        actor_id: str,
        pack: CharacterPack,
        monitors: list[MonitorRect],
        settings: Settings,
        *,
        is_primary: bool = True,
        role_badge: str = "",
    ) -> None:
        self.actor_id = actor_id
        self.pack = pack
        self.is_primary = is_primary
        self.role_badge = role_badge
        self._rng = random.Random()

        sprite_px = max(48, int(round(pack.display_size * settings.scale)))
        self.sprite_px = sprite_px
        self.physics = WanderEngine(
            monitors=monitors,
            pet_size=sprite_px,
            mode=settings.wander_mode,
            activities=pack.activities,
        )
        if not is_primary and monitors:
            # Spread companions across the bottom of the monitor
            m = self.physics.active_monitor
            self.physics.x = float(
                self._rng.randint(
                    m.x + 40,
                    max(m.x + 40, m.x + m.width - sprite_px - 40),
                )
            )
            self.physics.y = self.physics.y_max

        self.particles = ParticleSystem()
        self.agent_state: str = "idle"
        self.agent_detail: str = ""
        self.agent_provider: str = ""
        self.agent_app: str = ""
        self.agent_pid: int = 0

        self.anim_name: str = "idle"
        self.anim_elapsed: float = 0.0
        self.bob_phase: float = 0.0
        self.tilt_deg: float = 0.0
        self.squash_y: float = 1.0

        self._bubble_text: str = ""
        self._bubble_until: float = 0.0
        self._quip_bags: dict[str, list[str]] = {}
        self._last_agent_activity: float = time.monotonic()
        self._next_quip_at: float = time.monotonic() + self._rng.uniform(10.0, 22.0)
        self._pet_happy_until: float = 0.0
        self._blush_until: float = 0.0
        self._next_blush_at: float = time.monotonic() + self._rng.uniform(8.0, 18.0)
        self._prev_move_state: Move = self.physics.move_state
        self._sit_uses_laptop: bool = True
        self._drag_vx: float = 0.0
        self._drag_vy: float = 0.0

    def resize_for_scale(self, scale: float) -> None:
        new_px = max(48, int(round(self.pack.display_size * scale)))
        if new_px != self.sprite_px:
            self.sprite_px = new_px
            self.physics.pet_size = new_px
            self.physics.clamp_to_monitor()
            if self.physics.y >= self.physics.y_max - 4:
                self.physics.y = self.physics.y_max

    def canvas_size(self) -> tuple[int, int]:
        return canvas_dimensions(self.sprite_px)

    def offsets(self) -> tuple[int, int]:
        return BUBBLE_SIDE_PAD_PX, BUBBLE_HEADROOM_PX

    def hit_test(self, gx: float, gy: float) -> bool:
        x0, y0 = self.physics.x, self.physics.y
        return x0 <= gx <= x0 + self.sprite_px and y0 <= gy <= y0 + self.sprite_px

    def show_bubble(self, text: str, duration_s: float = 3.5) -> None:
        clean = text.strip()
        if clean:
            self._bubble_text = clean
            self._bubble_until = time.monotonic() + duration_s

    def set_agent_state(
        self,
        state: str,
        detail: str = "",
        provider: str = "",
        app: str = "",
        pid: int = 0,
        *,
        settings: Settings,
    ) -> tuple[str | None, str | None]:
        """Update agent state. Returns `(sound_name, stat_inc)` if a notable transition occurred."""
        prev = self.agent_state
        self.agent_state = state
        self.agent_detail = detail
        self.agent_provider = provider
        self.agent_app = app
        self.agent_pid = pid

        if state != "idle":
            self._last_agent_activity = time.monotonic()
            self.physics.wake_up()

        sound: str | None = None
        stat_inc: str | None = None
        if state != prev:
            self.anim_elapsed = 0.0
            cx = self.canvas_size()[0] / 2.0
            cy = BUBBLE_HEADROOM_PX + 14.0
            if state == "celebrating":
                sound = "celebrate"
                stat_inc = "turns_celebrated"
                self._blush_until = time.monotonic() + 5.0
                if settings.particles:
                    self.particles.emit_burst("sparkle", cx, cy, count=7)
                self.show_bubble(detail or self._pick_quip("celebrating", "Done!"), 4.5)
            elif state == "attention":
                sound = "attention"
                stat_inc = "alerts_seen"
                if settings.particles:
                    self.particles.emit_burst("alert", cx, cy, count=3)
                self.show_bubble(detail or self._pick_quip("attention", "Need approval!"), 5.5)
            elif state == "error":
                sound = "error"
                stat_inc = "errors_seen"
                if settings.particles:
                    self.particles.emit_burst("sweat", cx, cy, count=4)
                self.show_bubble(detail or self._pick_quip("error", "Something errored!"), 5.0)
            elif state in ("working", "thinking") and detail:
                self.show_bubble(detail, 3.2)

        return sound, stat_inc

    def on_petted(self, settings: Settings) -> None:
        now = time.monotonic()
        self._last_agent_activity = now
        self.physics.wake_up()
        self._pet_happy_until = now + 1.8
        self._blush_until = now + 5.5
        self.squash_y = 0.84
        if settings.particles:
            cx = self.canvas_size()[0] / 2.0
            cy = BUBBLE_HEADROOM_PX + 16.0
            self.particles.emit_burst("heart", cx, cy, count=5)
        self.show_bubble(self._pick_quip("pet", "heh~"), 2.8)

    def _pick_quip(self, category: str, fallback: str = "") -> str:
        pool = self.pack.quips.get(category) or []
        if not pool:
            return fallback
        bag = self._quip_bags.get(category)
        if not bag:
            bag = list(pool)
            self._rng.shuffle(bag)
            self._quip_bags[category] = bag
        return bag.pop()

    def update(self, dt: float, settings: Settings) -> str | None:
        """Advance physics, animations, particles, and ambient quips. Returns stat increment if any."""
        now = time.monotonic()
        busy = self.agent_state in ("working", "thinking", "attention", "error")
        self.physics.mode = settings.wander_mode
        self.physics.step(agent_busy=busy)

        if self.physics.move_state != self._prev_move_state:
            self._prev_move_state = self.physics.move_state
            if self.physics.move_state == Move.SIT:
                self._sit_uses_laptop = self._rng.random() < 0.75

        if now >= self._next_blush_at:
            self._next_blush_at = now + self._rng.uniform(10.0, 22.0)
            self._blush_until = max(self._blush_until, now + self._rng.uniform(4.0, 6.0))
            if settings.particles and self.agent_state in ("idle", "working", "thinking"):
                cx = self.canvas_size()[0] / 2.0
                cy = BUBBLE_HEADROOM_PX + 22.0
                self.particles.emit_burst("heart", cx, cy, count=1)
            if settings.quips and settings.bubbles and now >= self._bubble_until and self._rng.random() < 0.55:
                q = self._pick_quip("blush")
                if q:
                    self.show_bubble(q, 3.2)

        stat_inc: str | None = None
        if self.physics.landed_hard:
            self.squash_y = 0.78
            if settings.particles:
                cx = self.canvas_size()[0] / 2.0
                self.particles.emit_burst("sweat", cx, BUBBLE_HEADROOM_PX + 20.0, count=3)
            if settings.quips and settings.bubbles:
                q = self._pick_quip("land_hard")
                if q:
                    self.show_bubble(q, 3.2)
        elif self.physics.move_state == Move.LAND_SOFT:
            self.squash_y = 0.86
        else:
            # Smoothly spring squash back to 1.0
            self.squash_y += (1.0 - self.squash_y) * min(1.0, dt * 14.0)

        # Drag pendulum tilt
        if self.physics.dragged:
            target_tilt = max(-30.0, min(30.0, -self._drag_vx * 2.1))
            self.tilt_deg += (target_tilt - self.tilt_deg) * min(1.0, dt * 16.0)
        else:
            self.tilt_deg += (0.0 - self.tilt_deg) * min(1.0, dt * 12.0)

        # Auto nap when idle for nap_seconds
        if (
            self.is_primary
            and settings.nap_seconds > 0
            and self.agent_state == "idle"
            and not self.physics.dragged
            and self.physics.move_state == Move.SIT
            and (now - self._last_agent_activity) >= settings.nap_seconds
        ):
            self.physics.force_nap()
            self._last_agent_activity = now
            stat_inc = "naps"

        # Resolve effective animation name
        new_anim = self._resolve_anim(now)
        if new_anim != self.anim_name:
            self.anim_name = new_anim
            self.anim_elapsed = 0.0
            if settings.quips and settings.bubbles:
                if new_anim == "drag":
                    q = self._pick_quip("drag")
                    if q:
                        self.show_bubble(q, 2.8)
                elif new_anim in ("coffee", "phone", "gaming", "music", "read", "chat", "dance", "stretch", "sleep"):
                    q = self._pick_quip(new_anim)
                    if q:
                        self.show_bubble(q, 3.4)
                elif new_anim == "sit" and now >= self._bubble_until and self._rng.random() < 0.65:
                    q = self._pick_quip("sit")
                    if q:
                        self.show_bubble(q, 3.2)
                elif new_anim in ("climb", "ceiling") and now >= self._bubble_until and self._rng.random() < 0.45:
                    q = self._pick_quip(new_anim)
                    if q:
                        self.show_bubble(q, 3.0)
                elif new_anim in ("blush", "sit_blush") and now >= self._bubble_until and self._rng.random() < 0.55:
                    q = self._pick_quip("blush")
                    if q:
                        self.show_bubble(q, 3.2)
        else:
            self.anim_elapsed += dt

        if self.physics.move_state in (Move.WALK_GROUND, Move.RUN_GROUND, Move.CLIMB_LEFT, Move.CLIMB_RIGHT) or self.agent_state in ("working", "celebrating"):
            self.bob_phase += dt * 10.5
        else:
            self.bob_phase = 0.0

        # Ambient particles
        if settings.particles:
            cx = self.canvas_size()[0] / 2.0
            cy = BUBBLE_HEADROOM_PX + 12.0
            if self.anim_name == "sleep":
                self.particles.maybe_emit_ambient("zzz", cx + 12.0, cy, dt, 1.1)
            elif self.anim_name == "music":
                self.particles.maybe_emit_ambient("note", cx, cy, dt, 0.9)
            elif self.anim_name in ("coffee", "work"):
                self.particles.maybe_emit_ambient("steam", cx + 20.0, cy + 18.0, dt, 0.85)
            elif self.agent_state == "attention":
                self.particles.maybe_emit_ambient("alert", cx, cy, dt, 1.4)

        self.particles.update(dt)

        # Periodic cute expression-matched quips
        if settings.quips and settings.bubbles and now >= self._next_quip_at:
            self._next_quip_at = now + self._rng.uniform(14.0, 28.0)
            if now >= self._bubble_until:
                cat = ANIM_TO_QUIP.get(self.anim_name, "idle")
                if self.anim_name == "sleep" and self._rng.random() > 0.35:
                    cat = ""
                if cat == "working":
                    if self.agent_detail and self._rng.random() < 0.15:
                        self.show_bubble(self.agent_detail, 3.2)
                    else:
                        q = self._pick_quip("working")
                        if q:
                            self.show_bubble(q, 3.2)
                elif cat:
                    q = self._pick_quip(cat) or self._pick_quip("idle")
                    if q:
                        self.show_bubble(q, 3.2)

        return stat_inc

    def _resolve_anim(self, now: float) -> str:
        if self.physics.dragged:
            return "drag"
        if self.physics.move_state == Move.FALL or self.physics.move_state == Move.THROW or self.physics.move_state == Move.JUMP:
            return "fall"
        if self.physics.move_state in (Move.CLIMB_LEFT, Move.CLIMB_RIGHT):
            return "climb"
        if self.physics.move_state == Move.CEILING:
            return "ceiling"
        if self.physics.move_state == Move.LAND_HARD:
            return "land_hard"
        if self.physics.move_state == Move.LAND_SOFT:
            return "land_soft"
        if now < self._pet_happy_until:
            return "celebrate"
        if self.agent_state == "attention":
            return "attention"
        if self.agent_state == "error":
            return "error"
        if self.agent_state == "celebrating":
            return "celebrate"
        if self.agent_state == "working":
            return "work"
        if self.agent_state == "thinking":
            return "thinking"
        if self.physics.move_state == Move.WALK_GROUND:
            return "walk"
        if self.physics.move_state == Move.RUN_GROUND:
            return "run"
        if self.physics.move_state == Move.SLEEP:
            return "sleep"
        if self.physics.move_state == Move.ACTIVITY and self.physics.activity_name:
            return self.physics.activity_name
        if self.physics.move_state == Move.SIT:
            blushing = now < self._blush_until
            if self.is_primary and self._sit_uses_laptop:
                if blushing and "sit_blush" in self.pack.animations:
                    return "sit_blush"
                return "sit"
            if blushing and "blush" in self.pack.animations:
                return "blush"
            return "idle"
        return "blush" if (now < self._blush_until and "blush" in self.pack.animations) else "idle"

    def draw(self, ctx: Any, width: int, height: int, settings: Settings) -> None:
        now = time.monotonic()
        bubble = ""
        if settings.bubbles and now < self._bubble_until:
            bubble = self._bubble_text
        elif settings.bubbles and self.agent_state == "attention":
            bubble = self.agent_detail or "Needs your approval!"

        accent = STATE_BUBBLE_ACCENT.get(self.agent_state, (0.76, 0.56, 0.92))
        render_pet_frame(
            ctx,
            width,
            height,
            self.sprite_px,
            self.pack,
            self.anim_name,
            self.anim_elapsed,
            self.physics.direction,
            bob_phase=self.bob_phase,
            tilt_deg=self.tilt_deg,
            squash_y=self.squash_y,
            bubble_text=bubble,
            bubble_accent=accent,
            role_badge=self.role_badge,
            particles=self.particles if settings.particles else None,
        )
