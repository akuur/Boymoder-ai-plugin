"""Persistent user settings with atomic writes and schema sanitization."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

from boymoder_pet.paths import ensure_dir, settings_file

VALID_WANDER_MODES = ("calm", "active", "stay")
VALID_SCALE_OPTIONS = (0.75, 1.0, 1.25, 1.5, 2.0)
DEFAULT_PARTY_MEMBERS = ["glegle-boba", "glegle-monster", "glegle-frog", "glegle-coffee"]


@dataclass
class Settings:
    character: str = "boymoder"
    party_mode: bool = False
    party_members: list[str] = field(default_factory=lambda: ["glegle-boba", "glegle-monster"])
    auto_subagents: bool = True
    scale: float = 1.0
    wander_mode: str = "calm"
    bubbles: bool = True
    quips: bool = True
    particles: bool = True
    sound_volume: float = 0.5
    nap_seconds: int = 240
    monitor: str = ""
    eco_mode: bool = False
    watch_antigravity: bool = True
    watch_codex: bool = True
    watch_opencode: bool = True
    ui_opacity: float = 0.86
    auto_start_with_agents: bool = False
    start_on_login: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Settings":
        base = cls()
        if not isinstance(raw, dict):
            return base
        if isinstance(raw.get("character"), str) and raw["character"].strip():
            base.character = raw["character"].strip()
        if isinstance(raw.get("party_mode"), bool):
            base.party_mode = raw["party_mode"]
        if isinstance(raw.get("party_members"), list):
            base.party_members = [
                str(x).strip() for x in raw["party_members"] if isinstance(x, str) and x.strip()
            ][:4]
        if isinstance(raw.get("auto_subagents"), bool):
            base.auto_subagents = raw["auto_subagents"]
        if isinstance(raw.get("scale"), (int, float)):
            base.scale = max(0.5, min(2.5, float(raw["scale"])))
        if raw.get("wander_mode") in VALID_WANDER_MODES:
            base.wander_mode = str(raw["wander_mode"])
        for key in (
            "bubbles",
            "quips",
            "particles",
            "eco_mode",
            "watch_antigravity",
            "watch_codex",
            "watch_opencode",
            "auto_start_with_agents",
            "start_on_login",
        ):
            if isinstance(raw.get(key), bool):
                setattr(base, key, raw[key])
        if isinstance(raw.get("sound_volume"), (int, float)):
            base.sound_volume = round(max(0.0, min(1.0, float(raw["sound_volume"]))), 2)
        if isinstance(raw.get("ui_opacity"), (int, float)):
            base.ui_opacity = round(max(0.45, min(1.0, float(raw["ui_opacity"]))), 2)
        if isinstance(raw.get("nap_seconds"), (int, float)):
            base.nap_seconds = max(0, min(3600, int(raw["nap_seconds"])))
        if isinstance(raw.get("monitor"), str):
            base.monitor = raw["monitor"].strip()
        return base


def atomic_write_json(path: Path, data: Any) -> None:
    """Atomically write JSON to `path` via a temp file + os.replace."""
    ensure_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=False)
            fh.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_settings(path: Path | None = None) -> Settings:
    target = path or settings_file()
    if not target.exists():
        return Settings()
    try:
        with target.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        return Settings.from_dict(raw)
    except (OSError, ValueError):
        return Settings()


def save_settings(settings: Settings, path: Path | None = None) -> None:
    target = path or settings_file()
    atomic_write_json(target, copy.deepcopy(settings.to_dict()))
