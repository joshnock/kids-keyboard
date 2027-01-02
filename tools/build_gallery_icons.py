#!/usr/bin/env python3
"""Build the Letter Invaders and Whack-a-Mole gallery icons.

Both icons use the same 574x292 canvas as the other arcade tiles, plus a
matching @2x file. Whack-a-Mole is composed from the garden sprites.
Letter Invaders is drawn in code from the in-game radar and falling letters.
"""
import math
from pathlib import Path

import cairo

ROOT = Path(__file__).resolve().parent.parent
ICON = (574, 292)
INK = (0x2C / 255, 0x24 / 255, 0x16 / 255)


def _surface(scale):
    width, height = ICON[0] * scale, ICON[1] * scale
    return cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)


def _paint_png(ctx, path, x, y, scale):
    """Paint a 1x PNG. scale is in icon pixels per sprite pixel."""
    image = cairo.ImageSurface.create_from_png(str(path))
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(scale, scale)
    ctx.set_source_surface(image, 0, 0)
    ctx.get_source().set_filter(cairo.FILTER_GOOD)
    ctx.paint()
    ctx.restore()


def _letter(ctx, char, cx, cy, size):
    ctx.save()
    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(size)
    extents = ctx.text_extents(char)
    ctx.move_to(cx - extents.width / 2 - extents.x_bearing, cy - extents.height / 2 - extents.y_bearing)
    ctx.set_source_rgb(*INK)
    ctx.show_text(char)
    ctx.restore()


def draw_whack(scale):
    """A mole in a letter shirt, popping from a garden hole."""
    surface = _surface(scale)
    ctx = cairo.Context(surface)
    art = ROOT / "assets" / "arcade" / "whack-a-mole"
    mole = art / "moles" / "mole_up_shirt_lemon.png"
    hole_back = art / "holes" / "hole_back.png"
    hole_front = art / "holes" / "hole_front.png"
    side = art / "moles" / "mole_peek.png"

    # Grass mound under the holes.
    ctx.set_source_rgb(0.45, 0.74, 0.36)
    ctx.rectangle(0, 214 * scale, ICON[0] * scale, 78 * scale)
    ctx.fill()
    ctx.set_source_rgb(0.36, 0.64, 0.30)
    for blade_x in range(18, 560, 28):
        ctx.move_to(blade_x * scale, 250 * scale)
        ctx.line_to((blade_x + 6) * scale, 214 * scale)
        ctx.line_to((blade_x + 12) * scale, 250 * scale)
        ctx.close_path()
        ctx.fill()

    def hole(cx, cy, sprite_scale):
        ox = cx - 128 * sprite_scale
        oy = cy - 206 * sprite_scale
        _paint_png(ctx, hole_back, ox, oy, sprite_scale)
        return ox, oy

    # Side holes sit lower and smaller. The middle mole wears the letter.
    for cx, cy, sprite_scale in ((118, 214, 0.62 * scale), (456, 214, 0.62 * scale)):
        ox, oy = hole(cx * scale, cy * scale, sprite_scale)
        _paint_png(ctx, side, ox, oy - 18 * scale, sprite_scale)
        _paint_png(ctx, hole_front, ox, oy, sprite_scale)

    sprite_scale = 0.92 * scale
    ox, oy = hole(287 * scale, 228 * scale, sprite_scale)
    _paint_png(ctx, mole, ox, oy - 8 * scale, sprite_scale)
    box = (67, 132, 122, 88)
    _letter(
        ctx,
        "A",
        ox + (box[0] + box[2] / 2) * sprite_scale,
        oy - 8 * scale + (box[1] + box[3] / 2) * sprite_scale,
        62 * scale,
    )
    _paint_png(ctx, hole_front, ox, oy, sprite_scale)
    return surface


def draw_invaders(scale):
    """The radar station and two falling letters, drawn the way the game draws them."""
    surface = _surface(scale)
    ctx = cairo.Context(surface)
    width, height = ICON[0] * scale, ICON[1] * scale

    # Dark playfield so the white letters stay readable on the gallery tile.
    ctx.set_source_rgb(0.08, 0.10, 0.18)
    ctx.rectangle(0, 0, width, height)
    ctx.fill()
    ctx.set_source_rgba(1, 1, 1, 0.55)
    for x, y, radius in ((48, 36, 1.4), (120, 78, 1.1), (210, 28, 1.6), (330, 64, 1.2), (470, 40, 1.5), (530, 96, 1.0)):
        ctx.arc(x * scale, y * scale, radius * scale, 0, math.tau)
        ctx.fill()

    station_x, station_y = width / 2, height - 18 * scale
    angle = -0.55
    reach = height * 0.92
    end_x = station_x + math.sin(angle) * reach
    end_y = station_y - math.cos(angle) * reach
    ctx.set_source_rgba(0.0, 0.8, 0.7, 0.22)
    ctx.move_to(station_x, station_y)
    for step in range(13):
        wedge = angle - math.radians(20) * (step / 12)
        ctx.line_to(station_x + math.sin(wedge) * reach, station_y - math.cos(wedge) * reach)
    ctx.close_path()
    ctx.fill()
    ctx.set_source_rgba(0.0, 0.95, 0.8, 0.95)
    ctx.set_line_width(3.5 * scale)
    ctx.move_to(station_x, station_y)
    ctx.line_to(end_x, end_y)
    ctx.stroke()

    def falling(char, cx, cy):
        ctx.save()
        ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(64 * scale)
        extents = ctx.text_extents(char)
        ctx.set_source_rgb(1, 1, 1)
        ctx.move_to(cx - extents.width / 2 - extents.x_bearing, cy - extents.height / 2 - extents.y_bearing)
        ctx.show_text(char)
        ctx.restore()

    falling("B", 168 * scale, 92 * scale)
    falling("K", 400 * scale, 128 * scale)

    base_w, base_h, dish = 50 * scale, 8 * scale, 20 * scale
    ctx.set_source_rgba(0.3, 0.35, 0.4, 0.95)
    ctx.rectangle(station_x - base_w / 2, station_y - base_h, base_w, base_h)
    ctx.fill()
    ctx.set_source_rgba(0.0, 0.95, 0.8, 0.7)
    ctx.arc(station_x, station_y - base_h, dish, math.pi, 2 * math.pi)
    ctx.fill()
    ctx.set_source_rgba(0.0, 0.95, 0.8, 1)
    ctx.set_line_width(2 * scale)
    ctx.arc(station_x, station_y - base_h, dish, math.pi, 2 * math.pi)
    ctx.stroke()
    ctx.arc(station_x, station_y - base_h, 3 * scale, 0, math.tau)
    ctx.fill()
    return surface


def main():
    jobs = (
        ("letter_invaders", draw_invaders),
        ("whack_a_mole", draw_whack),
    )
    for game_id, draw in jobs:
        folder = ROOT / "assets" / "arcade" / game_id
        folder.mkdir(parents=True, exist_ok=True)
        draw(1).write_to_png(str(folder / "icon.png"))
        draw(2).write_to_png(str(folder / "icon@2x.png"))
        print(folder / "icon.png")


if __name__ == "__main__":
    main()
