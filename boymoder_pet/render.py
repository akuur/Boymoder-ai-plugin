"""Cairo rendering for pet sprites, squash/tilt, speech bubbles, and role tags."""

from __future__ import annotations

import math
from typing import Any

from boymoder_pet.packs import CharacterPack
from boymoder_pet.particles import ParticleSystem

BUBBLE_HEADROOM_PX = 76
BUBBLE_SIDE_PAD_PX = 96


def canvas_dimensions(sprite_px: int) -> tuple[int, int]:
    """Return `(canvas_w, canvas_h)` with headroom for bubbles and particles."""
    return sprite_px + BUBBLE_SIDE_PAD_PX * 2, sprite_px + BUBBLE_HEADROOM_PX


def draw_rounded_rect(ctx: Any, x: float, y: float, w: float, h: float, r: float) -> None:
    r = min(r, w / 2.0, h / 2.0)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2.0, 0.0)
    ctx.arc(x + w - r, y + h - r, r, 0.0, math.pi / 2.0)
    ctx.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3.0 * math.pi / 2.0)
    ctx.close_path()


def render_pet_frame(
    ctx: Any,
    canvas_w: int,
    canvas_h: int,
    sprite_px: int,
    pack: CharacterPack,
    anim_name: str,
    anim_elapsed_s: float,
    facing: int,
    *,
    bob_phase: float = 0.0,
    tilt_deg: float = 0.0,
    squash_y: float = 1.0,
    bubble_text: str = "",
    bubble_accent: tuple[float, float, float] = (0.88, 0.34, 0.45),
    role_badge: str = "",
    particles: ParticleSystem | None = None,
) -> None:
    frame_file, bob_amp = pack.frame_for(anim_name, anim_elapsed_s)
    sprite_x = (canvas_w - sprite_px) / 2.0
    sprite_y = canvas_h - sprite_px

    if frame_file:
        surf, foot_pad_ratio = pack.get_surface(frame_file, facing=facing)
    else:
        surf, foot_pad_ratio = None, 0.0

    # Offset vertically by transparent foot padding so feet rest cleanly on the monitor floor
    # (Skip for ceiling crawling so hands stay flush against the top monitor bezel)
    foot_shift = 0.0 if anim_name == "ceiling" else foot_pad_ratio * sprite_px
    bob_y = -abs(math.sin(bob_phase)) * bob_amp if bob_amp > 0 else 0.0

    if surf is not None:
        sw = surf.get_width()
        sh = surf.get_height()
        scale = sprite_px / float(max(1, max(sw, sh)))
        scale_y = max(0.75, min(1.25, squash_y))
        scale_x = 1.0 - 0.85 * (scale_y - 1.0)

        anchor_x = sprite_x + sprite_px / 2.0
        anchor_y = sprite_y + sprite_px

        ctx.save()
        ctx.translate(anchor_x, anchor_y + foot_shift + bob_y)
        if abs(tilt_deg) > 0.2:
            ctx.translate(0, -sprite_px * 0.55)
            ctx.rotate(math.radians(tilt_deg))
            ctx.translate(0, sprite_px * 0.55)
        ctx.scale(scale_x, scale_y)
        ctx.translate(-sprite_px / 2.0, -sprite_px)
        ctx.scale(scale, scale)
        ctx.set_source_surface(surf, 0, 0)
        ctx.paint()
        ctx.restore()

    if particles is not None:
        particles.draw(ctx)

    if role_badge:
        _draw_role_badge(ctx, sprite_x + sprite_px / 2.0, canvas_h - 14.0, role_badge)

    if bubble_text:
        bubble_anchor_y = max(44.0, sprite_y + foot_shift + 10.0)
        _draw_speech_bubble(
            ctx,
            canvas_w,
            sprite_x + sprite_px / 2.0,
            bubble_anchor_y,
            bubble_text,
            bubble_accent,
        )


def _draw_role_badge(ctx: Any, cx: float, bottom_y: float, text: str) -> None:
    ctx.save()
    ctx.select_font_face("Sans", 0, 1)
    ctx.set_font_size(10.5)
    ext = ctx.text_extents(text)
    pad_x = 7.0
    bw = ext.width + pad_x * 2
    bh = 17.0
    bx = cx - bw / 2.0
    by = bottom_y - bh
    draw_rounded_rect(ctx, bx, by, bw, bh, 8.5)
    ctx.set_source_rgba(0.11, 0.12, 0.16, 0.86)
    ctx.fill_preserve()
    ctx.set_source_rgba(1.0, 1.0, 1.0, 0.22)
    ctx.set_line_width(1.0)
    ctx.stroke()
    ctx.set_source_rgba(0.95, 0.96, 0.99, 0.96)
    ctx.move_to(bx + pad_x - ext.x_bearing, by + 12.2)
    ctx.show_text(text)
    ctx.restore()


def _draw_speech_bubble(
    ctx: Any,
    canvas_w: int,
    anchor_x: float,
    anchor_y: float,
    text: str,
    accent: tuple[float, float, float],
) -> None:
    clean = " ".join(text.split())
    if len(clean) > 42:
        clean = clean[:39] + "..."
    ctx.save()
    ctx.select_font_face("Sans", 0, 1)
    ctx.set_font_size(11.5)
    ext = ctx.text_extents(clean)
    pad_x = 11.0
    bw = min(canvas_w - 8.0, max(54.0, ext.width + pad_x * 2))
    bh = 28.0
    bx = max(4.0, min(canvas_w - bw - 4.0, anchor_x - bw / 2.0))
    by = max(4.0, anchor_y - bh - 10.0)

    # Soft shadow
    draw_rounded_rect(ctx, bx, by + 2.0, bw, bh, 11.0)
    ctx.set_source_rgba(0.0, 0.0, 0.0, 0.28)
    ctx.fill()

    # Bubble body
    draw_rounded_rect(ctx, bx, by, bw, bh, 11.0)
    ctx.set_source_rgba(0.10, 0.11, 0.14, 0.94)
    ctx.fill_preserve()
    ar, ag, ab = accent
    ctx.set_source_rgba(ar, ag, ab, 0.88)
    ctx.set_line_width(1.4)
    ctx.stroke()

    # Pointer tail
    tx = max(bx + 12.0, min(bx + bw - 12.0, anchor_x))
    ctx.move_to(tx - 5.5, by + bh - 0.5)
    ctx.line_to(tx, by + bh + 6.5)
    ctx.line_to(tx + 5.5, by + bh - 0.5)
    ctx.close_path()
    ctx.set_source_rgba(0.10, 0.11, 0.14, 0.94)
    ctx.fill()

    # Text
    ctx.set_source_rgba(0.96, 0.97, 0.99, 0.98)
    tx_pos = bx + (bw - ext.width) / 2.0 - ext.x_bearing
    ctx.move_to(tx_pos, by + 18.0)
    ctx.show_text(clean)
    ctx.restore()
