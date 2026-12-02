"""Lightweight Cairo particle effects (hearts, sparkles, zZz, notes, sweat, alerts)."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any


@dataclass
class Particle:
    kind: str
    x: float
    y: float
    vx: float
    vy: float
    age: float
    ttl: float
    size: float
    color: tuple[float, float, float]


class ParticleSystem:
    def __init__(self) -> None:
        self.items: list[Particle] = []
        self._rng = random.Random()
        self._emit_cooldown: float = 0.0

    def emit_burst(self, kind: str, cx: float, cy: float, count: int = 5) -> None:
        palette = {
            "heart": (0.95, 0.36, 0.56),
            "sparkle": (0.98, 0.82, 0.25),
            "alert": (0.98, 0.62, 0.16),
            "sweat": (0.45, 0.78, 0.98),
            "zzz": (0.68, 0.72, 0.96),
            "note": (0.62, 0.85, 0.96),
            "steam": (0.92, 0.94, 0.98),
        }
        color = palette.get(kind, (1.0, 1.0, 1.0))
        for _ in range(count):
            self.items.append(
                Particle(
                    kind=kind,
                    x=cx + self._rng.uniform(-22, 22),
                    y=cy + self._rng.uniform(-12, 8),
                    vx=self._rng.uniform(-0.35, 0.35),
                    vy=self._rng.uniform(-1.1, -0.55),
                    age=0.0,
                    ttl=self._rng.uniform(0.9, 1.6),
                    size=self._rng.uniform(9.0, 14.0),
                    color=color,
                )
            )
        if len(self.items) > 40:
            self.items = self.items[-40:]

    def maybe_emit_ambient(self, kind: str, cx: float, cy: float, dt: float, interval_s: float = 0.75) -> None:
        self._emit_cooldown -= dt
        if self._emit_cooldown <= 0.0:
            self._emit_cooldown = interval_s
            self.emit_burst(kind, cx, cy, count=1)

    def update(self, dt: float) -> None:
        kept: list[Particle] = []
        for p in self.items:
            p.age += dt
            if p.age < p.ttl:
                p.x += p.vx * (dt * 60.0)
                p.y += p.vy * (dt * 60.0)
                if p.kind in ("zzz", "steam", "note"):
                    p.x += math.sin(p.age * 5.0) * 0.25
                kept.append(p)
        self.items = kept

    def draw(self, ctx: Any) -> None:
        for p in self.items:
            alpha = max(0.0, 1.0 - (p.age / p.ttl))
            r, g, b = p.color
            ctx.save()
            ctx.set_source_rgba(r, g, b, alpha * 0.92)
            if p.kind == "heart":
                self._draw_heart(ctx, p.x, p.y, p.size * 0.5)
            elif p.kind == "sparkle":
                self._draw_sparkle(ctx, p.x, p.y, p.size * 0.55)
            elif p.kind == "zzz":
                ctx.select_font_face("Sans", 0, 1)
                ctx.set_font_size(p.size)
                ctx.move_to(p.x, p.y)
                ctx.show_text("z")
            elif p.kind == "note":
                ctx.select_font_face("Sans", 0, 1)
                ctx.set_font_size(p.size + 1)
                ctx.move_to(p.x, p.y)
                ctx.show_text("♪")
            elif p.kind == "alert":
                ctx.select_font_face("Sans", 0, 1)
                ctx.set_font_size(p.size + 2)
                ctx.move_to(p.x, p.y)
                ctx.show_text("!")
            else:
                ctx.arc(p.x, p.y, p.size * 0.28, 0, math.tau)
                ctx.fill()
            ctx.restore()

    @staticmethod
    def _draw_heart(ctx: Any, x: float, y: float, s: float) -> None:
        ctx.move_to(x, y + s * 0.6)
        ctx.curve_to(x - s * 1.4, y - s * 0.3, x - s * 0.7, y - s * 1.3, x, y - s * 0.45)
        ctx.curve_to(x + s * 0.7, y - s * 1.3, x + s * 1.4, y - s * 0.3, x, y + s * 0.6)
        ctx.fill()

    @staticmethod
    def _draw_sparkle(ctx: Any, x: float, y: float, s: float) -> None:
        ctx.move_to(x, y - s)
        ctx.line_to(x + s * 0.28, y - s * 0.28)
        ctx.line_to(x + s, y)
        ctx.line_to(x + s * 0.28, y + s * 0.28)
        ctx.line_to(x, y + s)
        ctx.line_to(x - s * 0.28, y + s * 0.28)
        ctx.line_to(x - s, y)
        ctx.line_to(x - s * 0.28, y - s * 0.28)
        ctx.close_path()
        ctx.fill()
