"""Shimeji-style multi-monitor physics and wandering state machine."""

from __future__ import annotations

import enum
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class MonitorRect:
    x: int
    y: int
    width: int
    height: int
    name: str = ""

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px < self.x + self.width and self.y <= py < self.y + self.height


class Move(enum.Enum):
    SIT = "sit"
    WALK_GROUND = "walk_ground"
    RUN_GROUND = "run_ground"
    CLIMB_LEFT = "climb_left"
    CLIMB_RIGHT = "climb_right"
    CEILING = "ceiling"
    JUMP = "jump"
    FALL = "fall"
    THROW = "throw"
    LAND_SOFT = "land_soft"
    LAND_HARD = "land_hard"
    ACTIVITY = "activity"
    SLEEP = "sleep"


CALM_WEIGHTS = {
    "sit": 110,
    "walk": 75,
    "run": 16,
    "climb": 10,
    "jump": 8,
    "activity": 55,
}
ACTIVE_WEIGHTS = {
    "sit": 40,
    "walk": 130,
    "run": 45,
    "climb": 24,
    "jump": 22,
    "activity": 45,
}


class WanderEngine:
    """Drives position, gravity, throwing, wall/ceiling climbing, and idle activities."""

    WALK_SPEED = (0.7, 1.45)
    RUN_SPEED = (2.4, 3.4)
    CLIMB_SPEED = 0.85
    CEILING_SPEED = 0.75
    FALL_INIT = 1.6
    FALL_ACCEL = 0.42
    FALL_MAX = 14.0
    THROW_GRAVITY = 0.44
    THROW_DRAG = 0.985
    WALL_BOUNCE = 0.45
    JUMP_VY = (-6.5, -10.5)
    JUMP_VX = (2.2, 5.2)
    JUMP_GRAVITY = 0.22

    def __init__(
        self,
        monitors: list[MonitorRect],
        pet_size: int,
        mode: str = "calm",
        activities: list[str] | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.monitors = monitors or [MonitorRect(0, 0, 1920, 1080, "default")]
        self.pet_size = max(32, int(pet_size))
        self.mode = mode if mode in ("calm", "active", "stay") else "calm"
        self.activities = list(activities or [])
        self._rng = rng or random.Random()

        self.active_monitor = self.monitors[0]
        self.x: float = float(self.active_monitor.x + self.active_monitor.width // 2 - self.pet_size // 2)
        self.y: float = float(self.y_max)
        self.direction: int = self._rng.choice((-1, 1))
        self.move_state: Move = Move.SIT
        self.activity_name: str = ""
        self.dragged: bool = False

        self._timer: int = self._rng.randint(60, 180)
        self._speed: float = 1.0
        self._vx: float = 0.0
        self._vy: float = 0.0
        self._fall_start_y: float = self.y
        self.landed_hard: bool = False
        self.napping_started: bool = False

    @property
    def x_min(self) -> float:
        return float(self.active_monitor.x)

    @property
    def x_max(self) -> float:
        return float(self.active_monitor.x + max(0, self.active_monitor.width - self.pet_size))

    @property
    def y_min(self) -> float:
        return float(self.active_monitor.y)

    @property
    def y_max(self) -> float:
        return float(self.active_monitor.y + max(0, self.active_monitor.height - self.pet_size))

    def set_monitors(self, monitors: list[MonitorRect], preferred_name: str = "") -> None:
        if not monitors:
            return
        self.monitors = monitors
        if preferred_name:
            for m in monitors:
                if m.name == preferred_name:
                    self.active_monitor = m
                    self.clamp_to_monitor()
                    return
        self.set_active_monitor_at(self.x + self.pet_size / 2, self.y + self.pet_size / 2)
        self.clamp_to_monitor()

    def set_active_monitor_at(self, center_x: float, center_y: float) -> bool:
        for m in self.monitors:
            if m.contains(center_x, center_y):
                changed = m != self.active_monitor
                self.active_monitor = m
                return changed
        return False

    def clamp_to_monitor(self) -> None:
        self.x = max(self.x_min, min(self.x, self.x_max))
        self.y = max(self.y_min, min(self.y, self.y_max))

    def begin_drag(self) -> None:
        self.dragged = True
        self.move_state = Move.FALL
        self.activity_name = ""
        self._vx = 0.0
        self._vy = 0.0

    def drag_to(self, x: float, y: float) -> None:
        self.set_active_monitor_at(x + self.pet_size / 2, y + self.pet_size / 2)
        self.x = max(self.x_min - self.pet_size * 0.25, min(x, self.x_max + self.pet_size * 0.25))
        self.y = max(self.y_min, min(y, self.y_max))

    def end_drag(self, vx: float, vy: float) -> None:
        self.dragged = False
        self.clamp_to_monitor()
        speed = (vx * vx + vy * vy) ** 0.5
        if self.y >= self.y_max - 2 and speed < 5.0:
            self.y = self.y_max
            self.move_state = Move.SIT
            self._timer = 90
            return
        if speed >= 5.0:
            self.move_state = Move.THROW
            self._vx = max(-18.0, min(18.0, vx))
            self._vy = max(-18.0, min(14.0, vy))
            if abs(self._vx) > 0.2:
                self.direction = 1 if self._vx > 0 else -1
            self._fall_start_y = self.y
        else:
            self._start_fall()

    def force_activity(self, name: str, duration_frames: int = 360) -> None:
        self.y = self.y_max
        self.move_state = Move.ACTIVITY
        self.activity_name = name
        self._timer = duration_frames

    def force_nap(self) -> None:
        self.y = self.y_max
        self.move_state = Move.SLEEP
        self.activity_name = ""
        self._timer = self._rng.randint(3600, 7200)
        self.napping_started = True

    def wake_up(self) -> None:
        if self.move_state in (Move.SLEEP, Move.ACTIVITY):
            self.move_state = Move.SIT
            self.activity_name = ""
            self._timer = 90

    def step(self, agent_busy: bool = False) -> None:
        """Advance physics by one 60 Hz frame."""
        self.landed_hard = False
        self.napping_started = False
        if self.dragged:
            return

        if agent_busy and self.move_state in (
            Move.SLEEP,
            Move.ACTIVITY,
            Move.WALK_GROUND,
            Move.RUN_GROUND,
        ):
            self.wake_up()

        if self.move_state == Move.SIT:
            self._timer -= 1
            if self._timer <= 0:
                if agent_busy or self.mode == "stay":
                    self._timer = 120
                else:
                    self._pick_next()
        elif self.move_state == Move.ACTIVITY:
            self._timer -= 1
            if self._timer <= 0:
                self.activity_name = ""
                self._start_sit()
        elif self.move_state == Move.SLEEP:
            self._timer -= 1
            if self._timer <= 0:
                self._start_sit()
        elif self.move_state in (Move.WALK_GROUND, Move.RUN_GROUND):
            self.y = self.y_max
            self.x += self._speed * self.direction
            self._timer -= 1
            if self.x <= self.x_min:
                self.x = self.x_min
                self.direction = 1
                self._timer = min(self._timer, 20)
            elif self.x >= self.x_max:
                self.x = self.x_max
                self.direction = -1
                self._timer = min(self._timer, 20)
            if self._timer <= 0:
                self._start_sit()
        elif self.move_state == Move.CLIMB_LEFT:
            self.x = self.x_min
            self.direction = -1
            self.y -= self.CLIMB_SPEED
            if self.y <= self.y_min:
                self.y = self.y_min
                self.move_state = Move.CEILING
                self.direction = 1
                self._timer = self._rng.randint(150, 320)
            elif self._rng.random() < 0.004:
                self._start_fall()
        elif self.move_state == Move.CLIMB_RIGHT:
            self.x = self.x_max
            self.direction = 1
            self.y -= self.CLIMB_SPEED
            if self.y <= self.y_min:
                self.y = self.y_min
                self.move_state = Move.CEILING
                self.direction = -1
                self._timer = self._rng.randint(150, 320)
            elif self._rng.random() < 0.004:
                self._start_fall()
        elif self.move_state == Move.CEILING:
            self.y = self.y_min
            self.x += self.CEILING_SPEED * self.direction
            self._timer -= 1
            if self.x <= self.x_min:
                self.x = self.x_min
                self.direction = 1
            elif self.x >= self.x_max:
                self.x = self.x_max
                self.direction = -1
            if self._timer <= 0:
                self._start_fall()
        elif self.move_state == Move.JUMP:
            self._vy += self.JUMP_GRAVITY
            self.x += self._vx
            self.y += self._vy
            if self.x <= self.x_min:
                self.x = self.x_min
                self._vx = abs(self._vx) * 0.4
                self.direction = 1
            elif self.x >= self.x_max:
                self.x = self.x_max
                self._vx = -abs(self._vx) * 0.4
                self.direction = -1
            if self.y <= self.y_min:
                self.y = self.y_min
                self._vy = max(1.0, abs(self._vy) * 0.3)
            if self.y >= self.y_max:
                self.y = self.y_max
                self._start_land(hard=False)
        elif self.move_state == Move.FALL:
            self._vy = min(self._vy + self.FALL_ACCEL, self.FALL_MAX)
            self.y += self._vy
            if self.y >= self.y_max:
                self.y = self.y_max
                dist = self.y_max - self._fall_start_y
                self._start_land(hard=dist > self.active_monitor.height * 0.35)
        elif self.move_state == Move.THROW:
            self._vy = min(self._vy + self.THROW_GRAVITY, self.FALL_MAX)
            self._vx *= self.THROW_DRAG
            self.x += self._vx
            self.y += self._vy
            if self.x <= self.x_min:
                self.x = self.x_min
                self._vx = abs(self._vx) * self.WALL_BOUNCE
                if self._vy < 0:
                    self._vy *= 0.55
                self.direction = 1
            elif self.x >= self.x_max:
                self.x = self.x_max
                self._vx = -abs(self._vx) * self.WALL_BOUNCE
                if self._vy < 0:
                    self._vy *= 0.55
                self.direction = -1
            if self.y <= self.y_min:
                self.y = self.y_min
                self._vy = max(1.2, abs(self._vy) * 0.35)
            if self.y >= self.y_max:
                self.y = self.y_max
                dist = self.y_max - self._fall_start_y
                impact_vy = self._vy
                self._vx = 0.0
                self._vy = 0.0
                self._start_land(hard=dist > self.active_monitor.height * 0.35 or impact_vy > 11.0)
        elif self.move_state in (Move.LAND_SOFT, Move.LAND_HARD):
            self._timer -= 1
            if self._timer <= 0:
                self._start_sit()

    def _start_sit(self) -> None:
        self.move_state = Move.SIT
        if self.mode == "active":
            self._timer = self._rng.randint(60, 170)
        else:
            self._timer = self._rng.randint(140, 360)

    def _start_fall(self) -> None:
        self.move_state = Move.FALL
        self._vy = self.FALL_INIT
        self._fall_start_y = self.y

    def _start_land(self, hard: bool) -> None:
        self.move_state = Move.LAND_HARD if hard else Move.LAND_SOFT
        self.landed_hard = hard
        self._timer = 38 if hard else 18

    def _pick_next(self) -> None:
        weights = dict(ACTIVE_WEIGHTS if self.mode == "active" else CALM_WEIGHTS)
        if not self.activities:
            weights.pop("activity", None)
        choices = list(weights.keys())
        probs = [weights[k] for k in choices]
        picked = self._rng.choices(choices, weights=probs, k=1)[0]

        if picked == "sit":
            self._start_sit()
        elif picked == "walk":
            self.move_state = Move.WALK_GROUND
            self.direction = self._rng.choice((-1, 1))
            self._speed = self._rng.uniform(*self.WALK_SPEED)
            self._timer = self._rng.randint(120, 300)
        elif picked == "run":
            self.move_state = Move.RUN_GROUND
            self.direction = self._rng.choice((-1, 1))
            self._speed = self._rng.uniform(*self.RUN_SPEED)
            self._timer = self._rng.randint(80, 170)
        elif picked == "climb":
            if abs(self.x - self.x_min) <= abs(self.x_max - self.x):
                self.x = self.x_min
                self.move_state = Move.CLIMB_LEFT
            else:
                self.x = self.x_max
                self.move_state = Move.CLIMB_RIGHT
        elif picked == "jump":
            self.move_state = Move.JUMP
            self.direction = self._rng.choice((-1, 1))
            self._vx = self._rng.uniform(*self.JUMP_VX) * self.direction
            self._vy = self._rng.uniform(*self.JUMP_VY)
            self._fall_start_y = self.y
        elif picked == "activity" and self.activities:
            self.move_state = Move.ACTIVITY
            self.activity_name = self._rng.choice(self.activities)
            self._timer = self._rng.randint(240, 480)
        else:
            self._start_sit()
