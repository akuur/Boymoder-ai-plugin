"""Persistent usage and interaction statistics."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from boymoder_pet.paths import stats_file
from boymoder_pet.settings import atomic_write_json


@dataclass
class PetStats:
    uptime_seconds: float = 0.0
    turns_celebrated: int = 0
    alerts_seen: int = 0
    errors_seen: int = 0
    headpats: int = 0
    throws: int = 0
    naps: int = 0

    def to_dict(self) -> dict[str, float | int]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict) -> "PetStats":
        base = cls()
        if not isinstance(raw, dict):
            return base
        if isinstance(raw.get("uptime_seconds"), (int, float)):
            base.uptime_seconds = max(0.0, float(raw["uptime_seconds"]))
        for key in ("turns_celebrated", "alerts_seen", "errors_seen", "headpats", "throws", "naps"):
            if isinstance(raw.get(key), (int, float)):
                setattr(base, key, max(0, int(raw[key])))
        return base


class StatsTracker:
    """Tracks runtime pet statistics and flushes periodically to disk."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or stats_file()
        self.data = self._load()
        self._last_flush = time.monotonic()
        self._last_tick = self._last_flush

    def _load(self) -> PetStats:
        if not self.path.exists():
            return PetStats()
        try:
            with self.path.open("r", encoding="utf-8") as fh:
                return PetStats.from_dict(json.load(fh))
        except (OSError, ValueError):
            return PetStats()

    def tick_uptime(self) -> None:
        now = time.monotonic()
        dt = max(0.0, min(10.0, now - self._last_tick))
        self._last_tick = now
        self.data.uptime_seconds += dt
        if now - self._last_flush >= 15.0:
            self.flush()

    def inc(self, field_name: str, amount: int = 1) -> None:
        if hasattr(self.data, field_name):
            setattr(self.data, field_name, int(getattr(self.data, field_name)) + amount)

    def reset(self) -> None:
        self.data = PetStats()
        self.flush()

    def flush(self) -> None:
        self._last_flush = time.monotonic()
        try:
            atomic_write_json(self.path, self.data.to_dict())
        except OSError:
            pass
