"""Character pack discovery, pose animation resolution, and Cairo surface cache."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from boymoder_pet.paths import bundled_packs_dir, user_packs_dir

DEFAULT_ANIM_FALLBACKS: dict[str, list[str]] = {
    "idle": [],
    "idle_look": ["peek", "idle"],
    "walk": ["work", "idle"],
    "run": ["walk", "work", "idle"],
    "work": ["walk", "idle"],
    "thinking": ["read", "work", "idle"],
    "attention": ["alert", "idle"],
    "celebrate": ["happy", "idle"],
    "error": ["alert", "idle"],
    "fall": ["alert", "idle"],
    "drag": ["fall", "alert", "idle"],
    "sit": ["idle"],
    "sleep": ["sit", "idle"],
    "climb": ["work", "fall", "idle"],
    "ceiling": ["sleep", "sit", "idle"],
    "land_soft": ["sit", "idle"],
    "land_hard": ["error", "sit", "idle"],
}


@dataclass
class AnimationDef:
    name: str
    frames: list[str]
    fps: float = 4.0
    loop: bool = True
    bob: float = 0.0


@dataclass
class CharacterPack:
    id: str
    name: str
    role: str
    author: str
    description: str
    root_dir: Path
    poses_dir: Path
    sprite_size: int = 256
    display_size: int = 128
    facing_default: str = "right"
    preview_path: Path | None = None
    quips: dict[str, list[str]] = field(default_factory=dict)
    animations: dict[str, AnimationDef] = field(default_factory=dict)
    activities: list[str] = field(default_factory=list)
    _surface_cache: dict[tuple[str, int], Any] = field(default_factory=dict, repr=False)
    _foot_pad_cache: dict[str, float] = field(default_factory=dict, repr=False)

    def resolve_animation(self, state: str) -> AnimationDef:
        if state in self.animations and self.animations[state].frames:
            return self.animations[state]
        for fb in DEFAULT_ANIM_FALLBACKS.get(state, ["idle"]):
            if fb in self.animations and self.animations[fb].frames:
                return self.animations[fb]
        if "idle" in self.animations and self.animations["idle"].frames:
            return self.animations["idle"]
        # Last resort: any PNG in poses_dir
        pngs = sorted(p.name for p in self.poses_dir.glob("*.png"))
        return AnimationDef(name="idle", frames=pngs[:1], fps=2.0, loop=True)

    def frame_for(self, anim_name: str, elapsed_s: float) -> tuple[str | None, float]:
        """Return `(filename, bob_amplitude)` for `anim_name` at `elapsed_s`."""
        anim = self.resolve_animation(anim_name)
        if not anim.frames:
            return None, 0.0
        idx_float = max(0.0, elapsed_s) * max(0.5, anim.fps)
        if anim.loop:
            idx = int(idx_float) % len(anim.frames)
        else:
            idx = min(len(anim.frames) - 1, int(idx_float))
        return anim.frames[idx], anim.bob

    def get_surface(self, filename: str, facing: int = 1) -> tuple[Any | None, float]:
        """Load and cache a Cairo ImageSurface plus normalized bottom transparent margin (0..0.4)."""
        import cairo

        dir_key = 1 if facing >= 0 else -1
        flip_needed = (dir_key < 0 and self.facing_default == "right") or (
            dir_key > 0 and self.facing_default == "left"
        )
        cache_key = (filename, -1 if flip_needed else 1)
        if cache_key in self._surface_cache:
            return self._surface_cache[cache_key], self._foot_pad_cache.get(filename, 0.0)

        path = self.poses_dir / filename
        if not path.exists():
            return None, 0.0

        try:
            surf = cairo.ImageSurface.create_from_png(str(path))
        except Exception:
            return None, 0.0

        if filename not in self._foot_pad_cache:
            self._foot_pad_cache[filename] = _measure_bottom_pad_ratio(surf)

        if flip_needed:
            w, h = surf.get_width(), surf.get_height()
            flipped = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
            ctx = cairo.Context(flipped)
            ctx.translate(w, 0)
            ctx.scale(-1, 1)
            ctx.set_source_surface(surf, 0, 0)
            ctx.paint()
            surf = flipped

        self._surface_cache[cache_key] = surf
        return surf, self._foot_pad_cache.get(filename, 0.0)


def _measure_bottom_pad_ratio(surf: Any) -> float:
    """Measure transparent rows at the bottom of an ARGB32 ImageSurface (0.0 .. 0.35)."""
    try:
        surf.flush()
        w = surf.get_width()
        h = surf.get_height()
        stride = surf.get_stride()
        data = surf.get_data()
        if w <= 0 or h <= 0 or not data:
            return 0.0
        # Cairo ARGB32 on little-endian stores BGRA bytes; alpha is byte offset 3 per pixel
        empty_rows = 0
        for y in range(h - 1, -1, -1):
            row_start = y * stride
            row = data[row_start : row_start + w * 4]
            # Fast check every 2 pixels in alpha byte
            has_pixel = False
            for i in range(3, len(row), 8):
                if row[i] > 16:
                    has_pixel = True
                    break
            if has_pixel:
                break
            empty_rows += 1
        return min(0.35, empty_rows / float(h))
    except Exception:
        return 0.0


def load_pack(pack_dir: Path) -> CharacterPack | None:
    """Load one character pack from `pack_dir`."""
    manifest = pack_dir / "pack.json"
    poses_dir = pack_dir / "poses"
    if not poses_dir.is_dir():
        poses_dir = pack_dir
    png_files = {p.name for p in poses_dir.glob("*.png")}
    if not png_files:
        return None

    raw: dict[str, Any] = {}
    if manifest.exists():
        try:
            raw = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}

    pack_id = str(raw.get("id") or pack_dir.name).strip()
    name = str(raw.get("name") or pack_id.replace("-", " ").title()).strip()
    role = str(raw.get("role") or ("main" if pack_id == "boymoder" else "companion")).strip()
    author = str(raw.get("author") or "custom").strip()
    description = str(raw.get("description") or "").strip()
    sprite_size = int(raw.get("sprite_size") or 256)
    display_size = int(raw.get("display_size") or 128)
    facing_default = str(raw.get("facing_default") or "right").lower()
    if facing_default not in ("left", "right"):
        facing_default = "right"

    preview_rel = str(raw.get("preview") or "")
    preview_path = (pack_dir / preview_rel) if preview_rel else None
    if not preview_path or not preview_path.exists():
        for cand in ("happy.png", "idle.png", "idle_1.png"):
            if cand in png_files:
                preview_path = poses_dir / cand
                break
        if (not preview_path or not preview_path.exists()) and png_files:
            preview_path = poses_dir / sorted(png_files)[0]

    animations: dict[str, AnimationDef] = {}
    raw_anims = raw.get("animations")
    if isinstance(raw_anims, dict):
        for anim_name, cfg in raw_anims.items():
            if not isinstance(cfg, dict):
                continue
            frames = [f for f in (cfg.get("frames") or []) if isinstance(f, str) and f in png_files]
            if frames:
                animations[anim_name] = AnimationDef(
                    name=anim_name,
                    frames=frames,
                    fps=float(cfg.get("fps") or 4.0),
                    loop=bool(cfg.get("loop", True)),
                    bob=float(cfg.get("bob") or 0.0),
                )

    # Auto-discover standard poses if no manifest or missing entries
    for auto_state in ("idle", "walk", "work", "alert", "happy", "error", "sleep", "sit", "fall"):
        mapped = "attention" if auto_state == "alert" else ("celebrate" if auto_state == "happy" else auto_state)
        if mapped not in animations:
            numbered = sorted(
                [f for f in png_files if f.startswith(f"{auto_state}_") and f.endswith(".png")]
            )
            if numbered:
                animations[mapped] = AnimationDef(name=mapped, frames=numbered, fps=4.0, loop=True)
            elif f"{auto_state}.png" in png_files:
                animations[mapped] = AnimationDef(name=mapped, frames=[f"{auto_state}.png"], fps=2.5, loop=True)

    quips: dict[str, list[str]] = {}
    quips_sources: list[Any] = [raw.get("quips")]
    quips_file = pack_dir / "quips.json"
    if quips_file.exists():
        try:
            quips_sources.append(json.loads(quips_file.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    for src in quips_sources:
        if not isinstance(src, dict):
            continue
        for k, v in src.items():
            if not isinstance(v, list):
                continue
            existing = quips.setdefault(str(k), [])
            seen = set(existing)
            for item in v:
                if isinstance(item, str):
                    s = item.strip()
                    if s and s not in seen:
                        existing.append(s)
                        seen.add(s)
            if not existing:
                quips.pop(str(k), None)

    activities = [
        str(a) for a in (raw.get("activities") or [])
        if isinstance(a, str) and a in animations
    ]

    return CharacterPack(
        id=pack_id,
        name=name,
        role=role,
        author=author,
        description=description,
        root_dir=pack_dir,
        poses_dir=poses_dir,
        sprite_size=sprite_size,
        display_size=display_size,
        facing_default=facing_default,
        preview_path=preview_path,
        quips=quips,
        animations=animations,
        activities=activities,
    )


def discover_packs(extra_dirs: list[Path] | None = None) -> dict[str, CharacterPack]:
    """Discover all character packs; user packs override bundled packs by id."""
    packs: dict[str, CharacterPack] = {}
    search_roots = [bundled_packs_dir(), user_packs_dir()]
    if extra_dirs:
        search_roots.extend(extra_dirs)
    for root in search_roots:
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            if not child.is_dir():
                continue
            pack = load_pack(child)
            if pack is not None:
                packs[pack.id] = pack
    return packs
