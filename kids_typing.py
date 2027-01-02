#!/usr/bin/env python3
"""Kids Keyboard: infant key smash, and toddler spelling.

The window stays open until Shift, Ctrl, Command, and Return are
pressed in that order and held together for two seconds. A ring in the
corner fills clockwise during those two seconds. Letting go once that
chord is held opens settings instead.

Letter sounds overlap, so a fast run of keys is still heard. The mix keeps
a little headroom and stays only a few frames ahead of the speakers, so a
new letter does not wait behind a long buffer or pile up after a stall.
Startup loads a random ten voices and stays on a Grok Voice loading page
until those letter and number clips are decoded. Toddler words stay out of
that cache. Picking a word chooses one voice and loads that voice's word
and letter sounds into memory before it speaks. The wait is short. If that
voice has no clip, a cached take in another voice plays. If none is cached,
espeak (or macOS say) speaks the word. With no local voice, the word is
shown and play continues in silence.
When the word is finished, its clips are dropped from memory.
Space in toddler mode picks a new voice and says the displayed word again,
without the progress bar. Holding that Space press for a second shows a
quiet laptop keyboard. The next key is solid. The other keys are fainter,
and only letters and numbers are labeled.
"""

import cairo
import math
import os
import random
import sys
import time
import threading
from pathlib import Path

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk

try:
    gi.require_version("Pango", "1.0")
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
except (ValueError, ImportError):
    Pango = None
    PangoCairo = None

import kids_voice
import kids_profiles
import kids_practice
import kids_arcade
import kids_password
from kids_mix import Speaker, pcm_from_media
from kids_ring import paint_hold_ring

from kids_logic import (
    EXIT_STEPS,
    HOLD_MS,
    LETTER_NAMES,
    hold_fraction,
    letter_speech,
    WATERMARK,
    ExitChord,
    ToddlerLesson,
    word_voice_phrases,
    display_letters,
)

ADVANCE_MS = 1600
HINT_MS = 1000
HINT_WIDTH = 720
HINT_HEIGHT = 248
PICTURE_SIZE = 238  # 85% of original 280
# A MacBook-shaped keyboard. Each row is 15 key-units wide.
# A one-character letter or digit is drawn. Every other key is only a shape.
HINT_BOARD = (
    (
        ("`", 1), ("1", 1), ("2", 1), ("3", 1), ("4", 1), ("5", 1),
        ("6", 1), ("7", 1), ("8", 1), ("9", 1), ("0", 1), ("-", 1),
        ("=", 1), ("delete", 2),
    ),
    (
        ("tab", 1.5), ("q", 1), ("w", 1), ("e", 1), ("r", 1), ("t", 1),
        ("y", 1), ("u", 1), ("i", 1), ("o", 1), ("p", 1), ("[", 1),
        ("]", 1), ("\\", 1.5),
    ),
    (
        ("caps", 1.75), ("a", 1), ("s", 1), ("d", 1), ("f", 1), ("g", 1),
        ("h", 1), ("j", 1), ("k", 1), ("l", 1), (";", 1), ("'", 1),
        ("return", 2.25),
    ),
    (
        ("shift", 2.25), ("z", 1), ("x", 1), ("c", 1), ("v", 1), ("b", 1),
        ("n", 1), ("m", 1), (",", 1), (".", 1), ("/", 1), ("shift", 2.75),
    ),
    (
        ("fn", 1), ("ctrl", 1), ("opt", 1), ("cmd", 1.25), ("space", 6.5),
        ("cmd", 1.25), ("opt", 1), ("left", 1), ("right", 1),
    ),
)
SLOGANS = (
    "Just your type of fun.",
    "The keys to the alphabet.",
    "Every letter counts.",
    "Mind your Ps and Qs.",
    "All the write keys.",
    "A capital idea.",
    "Caps off to you.",
    "From A to Z, key by key.",
)

CSS = """
window.kids {
  background-color: #fff6ea;
  color: #2c2416;
}

.home-title {
  font-size: 54px;
  font-weight: 800;
  color: #2c2416;
}
.home-sub {
  font-size: 24px;
  font-weight: 700;
  color: #8a7260;
}

.theme-picker-title {
  font-size: 56px;
  font-weight: 800;
  color: #2c2416;
}
.theme-card {
  border-radius: 28px;
  min-width: 177px;
  min-height: 300px;
  padding: 20px;
  background-color: #ffffff;
  border: 6px solid transparent;
}
.theme-card.selected {
  border-color: #c2410c;
  background-color: #fff4e6;
}
.theme-card-label {
  font-size: 36px;
  font-weight: 800;
  color: #2c2416;
  margin-top: 16px;
}

.profile-list {
  background-color: #ffffff;
  border-radius: 16px;
  padding: 8px;
  min-width: 500px;
  max-width: 700px;
}
.profile-item {
  font-size: 20px;
  font-weight: 700;
  color: #2c2416;
  padding: 6px 12px;
  border-radius: 8px;
  margin-bottom: 4px;
}
.profile-item.active {
  background-color: #e5926a;
  color: #ffffff;
}
.profile-tier {
  font-size: 14px;
  font-weight: 600;
}
.profile-button {
  font-size: 20px;
  font-weight: 700;
  padding: 8px 16px;
  border-radius: 8px;
  margin: 4px;
}

.star-count {
  font-size: 28px;
  font-weight: 800;
  color: #d97706;
  padding: 8px 16px;
  background-color: rgba(255, 255, 255, 0.9);
  border-radius: 999px;
}

.difficulty-strip {
  margin-top: 0;
}
.difficulty-tile {
  background-color: #ffffff;
  border-radius: 18px;
  min-width: 128px;
  min-height: 118px;
  padding: 8px 6px 6px;
  margin: 0;
  border: 3px solid #eadfd2;
}
.difficulty-tile.selected {
  border-width: 4px;
  border-color: #c2410c;
  background-color: #fff4e6;
}
.difficulty-tile.focused {
  border-color: #f97316;
  box-shadow: 0 0 0 3px rgba(249, 115, 22, 0.3);
}
.difficulty-label {
  font-size: 40px;
  font-weight: 800;
  color: #2c2416;
}
.difficulty-caption {
  font-size: 20px;
  font-weight: 700;
  color: #8a7260;
  margin-top: 4px;
}
.difficulty-tile.selected .difficulty-caption {
  color: #2c2416;
}
.difficulty-note {
  font-size: 15px;
  font-weight: 600;
  color: #a08878;
  margin-top: 4px;
  max-width: 140px;
}

button.mode,
button.mode:hover,
button.mode:active,
button.mode:focus {
  background: none;
  background-color: transparent;
  background-image: none;
  border: none;
  box-shadow: none;
  outline: none;
  padding: 0;
}
.mode-key {
  border-radius: 36px;
}
.mode-key.infant-mode { background-color: #e5926a; }
.mode-key.arcade-mode { background-color: #9b87f5; }
.mode-key.password-mode { background-color: #5bb89a; }
.toddler-group {
  background-color: #7eb6ea;
  border-radius: 36px;
}
.mode-face {
  border-radius: 36px 36px 28px 28px;
  margin-bottom: 16px;
  padding: 28px 20px 16px;
}
.mode-key.infant-mode .mode-face { background-color: #ffd8c2; }
.toddler-group .mode-face { background-color: #d7ebff; }
.mode-key.arcade-mode .mode-face { background-color: #e9e3ff; }
.mode-key.password-mode .mode-face {
  background-color: #d8f3ea;
  padding: 18px 16px 12px;
}
.toddler-group button.mode,
.toddler-group button.mode:hover,
.toddler-group button.mode:active,
.toddler-group button.mode:focus {
  background: none;
  background-color: transparent;
  background-image: none;
  border: none;
  box-shadow: none;
  outline: none;
  padding: 0;
}
.password-prompt {
  font-size: 32px;
  font-weight: 800;
  color: #8a7260;
  min-height: 48px;
}
.password-shift {
  font-size: 28px;
  font-weight: 800;
  color: #c2410c;
  min-height: 40px;
}
.letter-key.wrong { background-color: #a33b32; }
.letter-key.wrong .key-face { background-color: #d7263d; }
.letter-key.wrong .toddler-letter { color: #fff6ea; }
.letter-key.blank .toddler-letter { color: transparent; }
.password-slot.letter-key {
  min-width: 72px;
  min-height: 92px;
  border-radius: 22px;
}
.password-slot .key-face {
  min-width: 72px;
  min-height: 74px;
  border-radius: 22px 22px 16px 16px;
  margin-bottom: 10px;
}
.password-slot .toddler-letter { font-size: 36px; }
button.mode label { color: #2c2416; }
button.mode .mode-sub { color: #8a7260; }
.mode-title { font-size: 52px; font-weight: 800; }
.infant-mode .mode-title,
.arcade-mode .mode-title { font-size: 48px; }
.password-mode .mode-title { font-size: 40px; }
.mode-sub { font-size: 22px; font-weight: 700; }
.password-mode .mode-sub { font-size: 19px; }

.arcade-title {
  font-size: 48px;
  font-weight: 800;
  color: #2c2416;
  margin-bottom: 30px;
}
.arcade-game-tile {
  background-color: #9b87f5;
  border-radius: 28px;
  padding: 16px;
  border: 8px solid transparent;
  min-width: 240px;
}
.arcade-game-tile.selected {
  border-color: #ffe14a;
  background-color: #fff6cc;
  box-shadow: 0 0 0 8px #ffb703, 0 0 36px 14px rgba(255, 196, 40, 0.95);
  transform: scale(1.08);
}
.arcade-game-visual {
  background-color: #e9e3ff;
  border-radius: 16px;
  padding: 40px;
}
.arcade-game-icon {
  font-size: 80px;
}
.arcade-game-title {
  font-size: 28px;
  font-weight: 700;
  color: #2c2416;
}
.arcade-game-desc {
  font-size: 16px;
  color: #2c2416;
  opacity: 0.8;
}
.arcade-game-tile.compact {
  min-width: 168px;
  padding: 10px;
  border-width: 6px;
}
.arcade-game-tile.compact .arcade-game-visual {
  padding: 16px;
}
.arcade-game-tile.compact .arcade-game-icon {
  font-size: 48px;
}
.arcade-game-tile.compact .arcade-game-title {
  font-size: 20px;
}
.arcade-game-tile.compact .arcade-game-desc {
  font-size: 13px;
}

button.back,
button.back:hover,
button.back:active {
  background-image: none;
  background-color: rgba(255, 255, 255, 0.86);
  color: #5c4030;
  font-size: 20px;
  font-weight: 800;
  border-radius: 999px;
  padding: 10px 20px;
  box-shadow: none;
}
button.back:hover { background-color: #ffffff; }
button.back label { color: #2c2416; }

.giant-key {
  background-color: #e7d3c4;
  border-radius: 64px;
  min-width: 440px;
  min-height: 390px;
}
.giant-key .key-face {
  background-color: #fffdf8;
  border-radius: 64px 64px 48px 48px;
  margin-bottom: 24px;
  min-height: 320px;
  min-width: 440px;
}
.giant-key.struck { background-color: #c2410c; }
.giant-key.struck .key-face { background-color: #f05a28; }
.infant-letter {
  font-size: 220px;
  font-weight: 800;
  color: #f05a28;
}
.giant-key.struck .infant-letter { color: #fff6ea; }
.infant-name {
  font-size: 56px;
  font-weight: 800;
  color: #2c2416;
  min-height: 72px;
}
.infant-name.idle { color: #8a7260; }
.toddler-prompt {
  font-size: 32px;
  font-weight: 800;
  color: #8a7260;
  min-height: 48px;
}
.praise {
  font-size: 48px;
  font-weight: 800;
  color: #1f8a4c;
  min-height: 48px;
}
.rank-praise {
  font-size: 56px;
  font-weight: 800;
  color: #c2410c;
  min-height: 56px;
}
.letter-key {
  border-radius: 32px;
  min-width: 132px;
  min-height: 156px;
}
.letter-key.current { background-color: #c2410c; }
.letter-key.done { background-color: #146338; }
.letter-key.todo { background-color: #e4d3c4; }
.letter-key.disabled,
.letter-key.current.disabled,
.letter-key.done.disabled,
.letter-key.todo.disabled { background-color: #e7d9cc; }
.key-face {
  border-radius: 32px 32px 24px 24px;
  margin-bottom: 14px;
  min-width: 132px;
  min-height: 126px;
}
.letter-key.current .key-face { background-color: #f05a28; }
.letter-key.done .key-face {
  background-color: #1f8a4c;
  border-radius: 24px 24px 32px 32px;
  margin-top: 14px;
  margin-bottom: 0;
}
.letter-key.done.disabled .key-face {
  border-radius: 32px 32px 24px 24px;
  margin-top: 0;
  margin-bottom: 14px;
}
.letter-key.todo .key-face { background-color: #ffffff; }
.letter-key.disabled .key-face,
.letter-key.current.disabled .key-face,
.letter-key.done.disabled .key-face,
.letter-key.todo.disabled .key-face { background-color: #efe4d8; }
.toddler-letter {
  font-size: 84px;
  font-weight: 800;
  background-color: transparent;
}
.letter-key.current .toddler-letter { color: #fff6ea; font-size: 96px; }
.letter-key.done .toddler-letter { color: #fff6ea; }
.letter-key.todo .toddler-letter { color: #c4b2a4; }
.letter-key.disabled .toddler-letter { color: #b7a394; font-size: 84px; }
.password-slot .toddler-letter,
.password-slot.letter-key.current .toddler-letter,
.password-slot.letter-key.done .toddler-letter,
.password-slot.letter-key.todo .toddler-letter,
.password-slot.letter-key.wrong .toddler-letter { font-size: 36px; }

.settings-title {
  font-size: 40px;
  font-weight: 800;
  color: #2c2416;
}
.settings-label {
  font-size: 22px;
  font-weight: 800;
  color: #8a7260;
}
.settings-note {
  font-size: 18px;
  font-weight: 700;
  color: #2c2416;
}
button.settings-save,
button.settings-save:hover,
button.settings-save:active {
  background-image: none;
  background-color: #1f8a4c;
  font-size: 24px;
  font-weight: 800;
  border-radius: 999px;
  padding: 12px 28px;
  box-shadow: none;
}
button.settings-save label { color: #ffffff; }
button.settings-save:hover { background-color: #3c8460; }
button.settings-save:active { background-color: #24563d; }
button.settings-tab,
button.settings-tab:hover,
button.settings-tab:active {
  background-image: none;
  background-color: #ffffff;
  font-size: 24px;
  font-weight: 800;
  border-radius: 999px;
  padding: 10px 32px;
  color: #2c2416;
}
button.settings-tab.selected,
button.settings-tab.selected:hover,
button.settings-tab.selected:active {
  background-image: none;
  background-color: #e5926a;
  color: #ffffff;
}
button.settings-tab.selected label { color: #ffffff; }

.watermark-wrap {
  background-color: rgba(255, 255, 255, 0.8);
  border-radius: 10px;
  padding: 6px 10px;
}
.watermark-wrap label {
  color: rgba(44, 36, 22, 0.55);
  font-size: 14px;
  font-weight: 700;
}
.watermark-wrap.armed { background-color: #ffedd5; }
.watermark-wrap.armed label {
  color: #c2410c;
  font-size: 16px;
}
.hold-ring { background-color: transparent; }
.watermark-wrap.armed .hold-ring { background-color: #ffedd5; }

window.kids.loading { background-color: #050505; }
.loading-page { background-color: #050505; }
.loading-title {
  font-size: 64px;
  font-weight: 800;
  color: #fff6ea;
}
.grok-mark {
  font-size: 16px;
  font-weight: 700;
  color: #8a8a8a;
}
.grok-loading {
  font-size: 15px;
  font-weight: 600;
  color: #6f6f6f;
}
.voice-note { margin-top: 36px; }
.hint-keyboard,
.hint-keyboard:disabled {
  background-color: transparent;
  background-image: none;
}
"""


def _gdk_keys(*names):
    found = []
    for name in names:
        value = getattr(Gdk, name, None)
        if value is not None:
            found.append(value)
    return tuple(found)


SHIFT_KEYS = _gdk_keys("KEY_Shift_L", "KEY_Shift_R")
CTRL_KEYS = _gdk_keys("KEY_Control_L", "KEY_Control_R")
COMMAND_KEYS = _gdk_keys(
    "KEY_Super_L",
    "KEY_Super_R",
    "KEY_Meta_L",
    "KEY_Meta_R",
    "KEY_Hyper_L",
    "KEY_Hyper_R",
)
RETURN_KEYS = _gdk_keys("KEY_Return", "KEY_KP_Enter", "KEY_ISO_Enter")

_css_loaded = False


def load_css():
    global _css_loaded
    if _css_loaded:
        return
    provider = Gtk.CssProvider()
    provider.load_from_string(CSS)
    display = Gdk.Display.get_default()
    if display is None:
        raise RuntimeError("no display")
    Gtk.StyleContext.add_provider_for_display(
        display,
        provider,
        Gtk.STYLE_PROVIDER_PRIORITY_USER,
    )
    _css_loaded = True


def chord_name(keyval):
    """Map a key to an exit-chord step, or return None."""
    if keyval in SHIFT_KEYS:
        return "shift"
    if keyval in CTRL_KEYS:
        return "ctrl"
    if keyval in COMMAND_KEYS:
        return "command"
    if keyval in RETURN_KEYS:
        return "return"
    return None


def typed_char(keyval):
    """Return a-z or 0-9 for a letter or digit key, ignoring Shift."""
    if Gdk.KEY_a <= keyval <= Gdk.KEY_z:
        return chr(keyval)
    if Gdk.KEY_A <= keyval <= Gdk.KEY_Z:
        return chr(keyval - Gdk.KEY_A + Gdk.KEY_a)
    if Gdk.KEY_0 <= keyval <= Gdk.KEY_9:
        return chr(keyval)
    if Gdk.KEY_KP_0 <= keyval <= Gdk.KEY_KP_9:
        return chr(Gdk.KEY_0 + (keyval - Gdk.KEY_KP_0))
    return None


def password_typed_char(keyval):
    """One password character, keeping case, digits, and symbols."""
    return kids_password.password_char_from_keyval(
        keyval, Gdk.keyval_to_unicode(keyval)
    )


def home_icon_path(name):
    """Return the home-screen illustration, preferring the 2x drawing."""
    folder = os.path.join(APP_DIR, "assets", "home")
    hi = os.path.join(folder, f"{name}@2x.png")
    if os.path.isfile(hi):
        return hi
    path = os.path.join(folder, f"{name}.png")
    if os.path.isfile(path):
        return path
    return None


def word_picture_path(word, theme="simple"):
    """Return the path to the picture for this word in the given theme.
    
    Falls back to simple theme if the themed file is missing.
    Returns None if neither exists.
    """
    if not word:
        return None
    
    # Try requested theme first
    path = os.path.join(APP_DIR, "assets", "words", theme, f"{word}.png")
    if os.path.isfile(path):
        return path
    
    # Fallback to simple theme
    if theme != "simple":
        path = os.path.join(APP_DIR, "assets", "words", "simple", f"{word}.png")
        if os.path.isfile(path):
            return path
    
    return None


def theme_sample_path(theme):
    """Return the path to the sample image for this theme."""
    path = os.path.join(APP_DIR, "assets", "words", theme, "sample.png")
    if os.path.isfile(path):
        return path
    return None


class LoadBar(Gtk.DrawingArea):
    """A short bar that travels while voice clips are prepared."""

    def __init__(self, tone="light"):
        super().__init__()
        self.tone = tone
        self.phase = 0.2
        self.set_size_request(220, 4)
        self.set_halign(Gtk.Align.CENTER)
        self.set_can_target(False)
        self.set_draw_func(self._draw)

    def advance(self):
        self.phase += 0.035
        if self.phase > 1:
            self.phase = 0
        self.queue_draw()

    def _draw(self, _area, ctx, width, height):
        if width <= 0 or height <= 0:
            return
        if self.tone == "warm":
            ctx.set_source_rgba(0.42, 0.33, 0.25, 0.28)
            fill = (0.91, 0.36, 0.02)
        else:
            ctx.set_source_rgb(0.16, 0.16, 0.16)
            fill = (1, 1, 1)
        ctx.rectangle(0, 0, width, height)
        ctx.fill()
        span = max(28, width * 0.34)
        x = (width + span) * self.phase - span
        ctx.rectangle(0, 0, width, height)
        ctx.clip()
        ctx.set_source_rgb(*fill)
        ctx.rectangle(x, 0, span, height)
        ctx.fill()


def _round_rect(ctx, x, y, width, height, radius):
    radius = min(radius, width / 2, height / 2)
    ctx.new_sub_path()
    ctx.arc(x + width - radius, y + radius, radius, -math.pi / 2, 0)
    ctx.arc(x + width - radius, y + height - radius, radius, 0, math.pi / 2)
    ctx.arc(x + radius, y + height - radius, radius, math.pi / 2, math.pi)
    ctx.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def _hint_legend(symbol, label_symbols=False):
    """Letters and digits are labeled. Punctuation stays blank unless asked."""
    if len(symbol) == 1 and symbol.isalnum():
        return symbol.upper()
    if label_symbols and len(symbol) == 1:
        return symbol
    return ""


def hint_keys(width, height):
    """Every key on the hint keyboard. A blank legend is a shape with no symbol."""
    pad_x, pad_y, gap = 10, 8, 4
    rows = len(HINT_BOARD)
    unit = (width - 2 * pad_x) / 15
    key_h = (height - 2 * pad_y - (rows - 1) * gap) / rows
    keys = []
    for row_index, row in enumerate(HINT_BOARD):
        y = pad_y + row_index * (key_h + gap)
        x = pad_x
        for symbol, units in row:
            key_w = units * unit - gap
            keys.append((_hint_legend(symbol), x, y, key_w, key_h))
            x += units * unit
    return keys


def hint_key_boxes(width, height):
    """Places of the letter and number keys. Values are x, y, key width, key height."""
    return {
        legend: (x, y, key_w, key_h)
        for legend, x, y, key_w, key_h in hint_keys(width, height)
        if legend
    }


def paint_hint_keyboard(ctx, width, height, target):
    """A faint laptop keyboard. The next key uses the same coral key as the word."""
    target = (target or "").lower()
    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    for legend, x, y, key_w, key_h in hint_keys(width, height):
        _paint_hint_key(ctx, x, y, key_w, key_h, legend, bool(legend) and legend.lower() == target)


# Unshifted key that produces a shifted password character.
_LOGIN_SHIFT_BASE = {
    "~": "`", "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6",
    "&": "7", "*": "8", "(": "9", ")": "0", "_": "-", "+": "=", "{": "[",
    "}": "]", "|": "\\", ":": ";", '"': "'", "<": ",", ">": ".", "?": "/",
}


def login_hint_place(character):
    """Base key and whether Shift is also needed for one login character."""
    if not character or len(character) != 1:
        return "", False
    if character.isalpha():
        return character.lower(), character.isupper()
    if character in _LOGIN_SHIFT_BASE:
        return _LOGIN_SHIFT_BASE[character], True
    return character, False


def paint_login_hint(ctx, width, height, character):
    """Login hint. Punctuation is labeled, and Shift is lit with a capital or symbol."""
    base, needs_shift = login_hint_place(character)
    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    pad_x, pad_y, gap = 10, 8, 4
    rows = len(HINT_BOARD)
    unit = (width - 2 * pad_x) / 15
    key_h = (height - 2 * pad_y - (rows - 1) * gap) / rows
    for row_index, row in enumerate(HINT_BOARD):
        y = pad_y + row_index * (key_h + gap)
        x = pad_x
        for symbol, units in row:
            key_w = units * unit - gap
            shifted = needs_shift and symbol == "shift"
            matched = bool(base) and len(symbol) == 1 and symbol.lower() == base.lower()
            label = "Shift" if symbol == "shift" and shifted else _hint_legend(symbol, label_symbols=True)
            if matched and character and character != label:
                label = character
            _paint_hint_key(ctx, x, y, key_w, key_h, label, shifted or matched)
            x += units * unit


def _paint_hint_key(ctx, x, y, width, height, letter, target):
    radius = min(8, height / 2)
    lip = min(4, height / 5)
    if target:
        _round_rect(ctx, x, y, width, height, radius)
        ctx.set_source_rgb(0.761, 0.255, 0.047)
        ctx.fill()
        _round_rect(ctx, x, y, width, height - lip, radius)
        ctx.set_source_rgb(0.941, 0.353, 0.157)
        ctx.fill()
        ctx.set_source_rgb(1, 0.965, 0.918)
        ctx.set_font_size(max(12, height * 0.42))
    else:
        _round_rect(ctx, x, y, width, height, radius)
        ctx.set_source_rgba(0.55, 0.45, 0.38, 0.10)
        ctx.fill()
        _round_rect(ctx, x, y, width, height - lip, radius)
        ctx.set_source_rgba(1, 0.965, 0.918, 0.12)
        ctx.fill()
        ctx.set_source_rgba(0.45, 0.36, 0.28, 0.18)
        ctx.set_font_size(max(11, height * 0.34))
    if not letter:
        return
    extents = ctx.text_extents(letter)
    face_h = height - lip
    ctx.move_to(
        x + (width - extents.width) / 2 - extents.x_bearing,
        y + (face_h - extents.height) / 2 - extents.y_bearing,
    )
    ctx.show_text(letter)


def paint_app_mark(ctx, size):
    """Coral keycap with a cream K. The same mark as the menu icon."""
    pad = size * 0.08
    lip = size * 0.16
    radius = size * 0.22
    width = size - 2 * pad
    _round_rect(ctx, pad, pad, width, size - 2 * pad, radius)
    ctx.set_source_rgb(0.761, 0.255, 0.047)
    ctx.fill()
    _round_rect(ctx, pad, pad, width, size - 2 * pad - lip, radius)
    ctx.set_source_rgb(0.941, 0.353, 0.157)
    ctx.fill()
    ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(size * 0.52)
    ctx.set_source_rgb(1, 0.965, 0.918)
    text = "K"
    extents = ctx.text_extents(text)
    face_height = size - 2 * pad - lip
    x = (size - extents.width) / 2 - extents.x_bearing
    y = pad + (face_height - extents.height) / 2 - extents.y_bearing
    ctx.move_to(x, y)
    ctx.show_text(text)


class HintKeyboard(Gtk.DrawingArea):
    """Where the next toddler letter sits. Hidden until Space is held."""

    def __init__(self):
        super().__init__()
        self.letter = ""
        self.add_css_class("hint-keyboard")
        self.set_size_request(HINT_WIDTH, HINT_HEIGHT)
        self.set_halign(Gtk.Align.CENTER)
        self.set_visible(False)
        self.set_can_target(False)
        self.set_draw_func(self._draw)

    def set_letter(self, letter):
        self.letter = (letter or "").lower()
        self.queue_draw()

    def _draw(self, _area, ctx, width, height):
        if width <= 0 or height <= 0:
            return
        paint_hint_keyboard(ctx, width, height, self.letter)


class LoginHintKeyboard(HintKeyboard):
    """The next login key. Hidden until Ctrl is held."""

    def __init__(self):
        super().__init__()
        self.character = ""

    def set_character(self, character):
        self.character = character or ""
        self.letter = self.character
        self.queue_draw()

    def _draw(self, _area, ctx, width, height):
        if width <= 0 or height <= 0:
            return
        paint_login_hint(ctx, width, height, self.character)


class AppMark(Gtk.DrawingArea):
    """The Kids Keyboard keycap, drawn so the loading page does not depend on an icon file."""

    def __init__(self, size=168):
        super().__init__()
        self.set_size_request(size, size)
        self.set_halign(Gtk.Align.CENTER)
        self.set_can_target(False)
        self.set_draw_func(self._draw)

    def _draw(self, _area, ctx, width, height):
        size = min(width, height)
        if size <= 0:
            return
        ctx.save()
        ctx.translate((width - size) / 2, (height - size) / 2)
        paint_app_mark(ctx, size)
        ctx.restore()


class HoldRing(Gtk.DrawingArea):
    """Donut that fills clockwise while the exit chord is held."""

    def __init__(self):
        super().__init__()
        self.fraction = 0.0
        self.add_css_class("hold-ring")
        self.set_content_width(72)
        self.set_content_height(72)
        self.set_size_request(72, 72)
        self.set_can_target(False)
        self.set_visible(False)
        self.set_draw_func(self._draw)

    def set_fraction(self, fraction):
        self.fraction = 0.0 if fraction < 0 else 1.0 if fraction > 1 else fraction
        self.queue_draw()

    def _draw(self, _area, ctx, width, height):
        size = min(width, height)
        ctx.save()
        ctx.translate((width - size) / 2, (height - size) / 2)
        paint_hold_ring(ctx, size, self.fraction)
        ctx.restore()


class LetterInvadersWidget(Gtk.DrawingArea):
    """Letter Invaders game with Cairo rendering."""
    
    def __init__(self, difficulty="beginner"):
        super().__init__()
        self.game = kids_arcade.create_game(difficulty=difficulty)
        self.last_update = GLib.get_monotonic_time()
        self.timer_id = None
        # Called with kids_arcade events (spawned, hit, mistake, graduated).
        self.on_events = None
        self.background_image = self._pick_background_image()
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_draw_func(self._draw)
    
    def _pick_background_image(self):
        """Pick a random background image from assets/arcade/backgrounds/ if available."""
        import os
        from pathlib import Path
        
        bg_dir = Path(__file__).parent / "assets" / "arcade" / "backgrounds"
        if not bg_dir.exists():
            return None
        
        pngs = list(bg_dir.glob("*.png"))
        if not pngs:
            return None
        
        import random
        chosen = random.choice(pngs)
        
        # Load as GdkPixbuf
        try:
            from gi.repository import GdkPixbuf
            return GdkPixbuf.Pixbuf.new_from_file(str(chosen))
        except Exception:
            return None
    
    def start(self):
        """Start the game loop."""
        if self.timer_id is None:
            # ~30fps
            self.timer_id = GLib.timeout_add(33, self._on_timer)
    
    def stop(self):
        """Stop the game loop."""
        if self.timer_id is not None:
            GLib.source_remove(self.timer_id)
            self.timer_id = None
    
    def _on_timer(self):
        """Update game state and redraw."""
        now = GLib.get_monotonic_time()
        dt = (now - self.last_update) / 1_000_000.0  # Convert to seconds
        self.last_update = now
        
        kids_arcade.update_game(self.game, dt)
        self.flush_events()
        self.queue_draw()
        return True  # Keep timer running
    
    def type_letter(self, char):
        """Handle a typed letter."""
        hit = kids_arcade.type_letter(self.game, char)
        self.flush_events()
        self.queue_draw()
        return hit

    def flush_events(self):
        """Pass game events to the window: voices, sounds, the level-up cheer."""
        events = kids_arcade.drain_events(self.game)
        if events and self.on_events is not None:
            self.on_events(events)
    
    def _draw(self, _area, ctx, width, height):
        """Draw the game."""
        if width <= 0 or height <= 0:
            return
        
        # Leave bottom margin (7% of height)
        playfield_height = height * 0.93
        
        # Draw background
        if self.background_image:
            # Aspect-fill background image with 25% dark overlay
            img_w = self.background_image.get_width()
            img_h = self.background_image.get_height()
            
            # Calculate scale to fill window
            scale_x = width / img_w
            scale_y = height / img_h
            scale = max(scale_x, scale_y)
            
            # Center the image
            scaled_w = img_w * scale
            scaled_h = img_h * scale
            offset_x = (width - scaled_w) / 2
            offset_y = (height - scaled_h) / 2
            
            ctx.save()
            ctx.translate(offset_x, offset_y)
            ctx.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(ctx, self.background_image, 0, 0)
            ctx.paint()
            ctx.restore()
            
            # Dark overlay for readability
            ctx.set_source_rgba(0, 0, 0, 0.25)
            ctx.paint()
        else:
            # Fallback: dark space background with stars
            ctx.set_source_rgb(0.08, 0.10, 0.18)  # Dark navy #141829
            ctx.paint()
            
            # Draw static stars in playfield area only
            ctx.set_source_rgba(1, 1, 1, 0.6)
            import random
            star_rng = random.Random(42)
            for _ in range(40):
                x = star_rng.uniform(0, width)
                y = star_rng.uniform(0, playfield_height)
                size = star_rng.uniform(0.5, 1.5)
                ctx.arc(x, y, size, 0, 2 * math.pi)
                ctx.fill()
        
        # Clip rendering to playfield area
        ctx.save()
        ctx.rectangle(0, 0, width, playfield_height)
        ctx.clip()
        
        # Same normalized angle as the glow test, long enough to hit the corners.
        angle = self.game.radar_angle  # -π/2 to π/2
        station_x, station_y, end_x, end_y = kids_arcade.radar_beam_pixels(
            angle, width, playfield_height
        )
        
        # Draw trailing wedge (~20 degrees behind beam)
        wedge_angle = math.radians(20) * self.game.radar_direction
        ctx.set_source_rgba(0.0, 0.8, 0.7, 0.2)  # Teal translucent
        ctx.move_to(station_x, station_y)
        
        # Arc from current angle back, out to the playfield edge like the beam.
        for i in range(13):
            t = i / 12.0
            wedge_a = angle - wedge_angle * t
            _, _, far_x, far_y = kids_arcade.radar_beam_pixels(
                wedge_a, width, playfield_height
            )
            wedge_x = far_x
            wedge_y = far_y
            ctx.line_to(wedge_x, wedge_y)
        ctx.close_path()
        ctx.fill()
        
        # Draw bright radar beam
        ctx.set_source_rgba(0.0, 0.95, 0.8, 0.9)  # Bright teal
        ctx.set_line_width(3.5)
        ctx.move_to(station_x, station_y)
        ctx.line_to(end_x, end_y)
        ctx.stroke()
        
        # Draw letters
        for letter_state in kids_arcade.get_letters_state(self.game):
            self._draw_letter(ctx, letter_state, width, playfield_height)
        
        ctx.restore()  # Remove clip
        
        # Draw radar station (outside clip, can extend into bottom margin)
        self._draw_radar_station(ctx, station_x, station_y, width, height)
        
        # Draw score with cairo star
        ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(32)
        score_text = f"{self.game.score}"
        extents = ctx.text_extents(score_text)
        
        # Draw star
        star_x = width - extents.width - 56
        star_y = 36
        self._draw_star(ctx, star_x, star_y, 12, 6)
        
        # Draw score number (white on navy background)
        ctx.set_source_rgb(1.0, 1.0, 1.0)  # White
        ctx.move_to(width - extents.width - 20, 46)
        ctx.show_text(score_text)

        self._draw_tier_hud(ctx, width)
        if self.game.celebrate_timer > 0:
            self._draw_level_up(ctx, width, height)

    def _draw_tier_hud(self, ctx, width):
        """Level name, a ladder of level dots, and one star per clean letter."""
        streak, needed = kids_arcade.tier_progress(self.game)
        tiers = len(kids_arcade.INVADER_TIERS)
        top = kids_arcade.is_top_tier(self.game)
        star_gap = 34
        pill_w = max(needed * star_gap + 40, 360)
        pill_h = 98
        pill_x = (width - pill_w) / 2
        pill_y = 10
        ctx.save()
        ctx.set_source_rgba(0.06, 0.08, 0.20, 0.78)
        _round_rect(ctx, pill_x, pill_y, pill_w, pill_h, 26)
        ctx.fill()
        ctx.set_source_rgba(0.0, 0.95, 0.8, 0.9)
        ctx.set_line_width(3)
        _round_rect(ctx, pill_x, pill_y, pill_w, pill_h, 26)
        ctx.stroke()

        label = "Top Level!" if top else f"Level {self.game.tier + 1}"
        ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(34)
        ext = ctx.text_extents(label)
        dots_w = tiers * 18
        group_w = ext.width + 18 + dots_w
        text_x = (width - group_w) / 2
        ctx.set_source_rgb(1.0, 0.92, 0.35)
        ctx.move_to(text_x - ext.x_bearing, pill_y + 42)
        ctx.show_text(label)
        # Level ladder: one dot per tier, lit up to this one.
        dot_x = text_x + ext.width + 18 + 7
        for index in range(tiers):
            lit = index <= self.game.tier
            if lit:
                ctx.set_source_rgba(1.0, 0.84, 0.0, 1.0)
            else:
                ctx.set_source_rgba(1, 1, 1, 0.28)
            ctx.arc(dot_x + index * 18, pill_y + 30, 6.5 if lit else 5, 0, 2 * math.pi)
            ctx.fill()

        # Progress stars toward the next level.
        row_w = needed * star_gap
        start_x = (width - row_w) / 2 + star_gap / 2
        for index in range(needed):
            cx = start_x + index * star_gap
            cy = pill_y + 72
            if index < streak:
                self._draw_star(ctx, cx, cy, 14, 6.5)
            else:
                ctx.save()
                ctx.set_source_rgba(1, 1, 1, 0.35)
                ctx.set_line_width(2)
                for i in range(10):
                    angle = math.pi / 2 + (i * 2 * math.pi / 10)
                    radius = 12 if i % 2 == 0 else 5.5
                    x = cx + radius * math.cos(angle)
                    y = cy - radius * math.sin(angle)
                    if i == 0:
                        ctx.move_to(x, y)
                    else:
                        ctx.line_to(x, y)
                ctx.close_path()
                ctx.stroke()
                ctx.restore()
        ctx.restore()

    def _draw_level_up(self, ctx, width, height):
        """A short cheer: bouncing LEVEL UP and a ring of stars."""
        total = kids_arcade.CELEBRATE_SECONDS
        t = 1.0 - (self.game.celebrate_timer / total)
        fade = 1.0 if t < 0.7 else max(0.0, (1.0 - t) / 0.3)
        cx = width / 2
        cy = height * 0.42
        ctx.save()
        ctx.set_source_rgba(0.0, 0.0, 0.0, 0.25 * fade)
        ctx.paint()
        for i in range(16):
            angle = i * 2 * math.pi / 16 + t * 1.2
            radius = 80 + t * min(width, height) * 0.42
            sx = cx + radius * math.cos(angle)
            sy = cy + radius * math.sin(angle) * 0.75
            ctx.push_group()
            self._draw_star(ctx, sx, sy, 22, 10)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(fade)
        bounce = 1.0 + 0.18 * math.sin(min(1.0, t * 3.0) * math.pi)
        ctx.translate(cx, cy)
        ctx.scale(bounce, bounce)
        ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(112)
        text = "LEVEL UP!"
        ext = ctx.text_extents(text)
        ctx.move_to(-ext.width / 2 - ext.x_bearing, -ext.height / 2 - ext.y_bearing)
        ctx.text_path(text)
        ctx.set_source_rgba(0.35, 0.10, 0.45, fade)
        ctx.set_line_width(12)
        ctx.stroke_preserve()
        ctx.set_source_rgba(1.0, 0.86, 0.15, fade)
        ctx.fill()
        ctx.restore()
    
    def _draw_star(self, ctx, cx, cy, outer, inner):
        """Draw a 5-pointed star."""
        ctx.save()
        ctx.set_source_rgb(1.0, 0.84, 0.0)  # Gold #ffd700
        
        # Draw star with 5 points
        for i in range(10):
            angle = math.pi / 2 + (i * 2 * math.pi / 10)
            radius = outer if i % 2 == 0 else inner
            x = cx + radius * math.cos(angle)
            y = cy - radius * math.sin(angle)
            
            if i == 0:
                ctx.move_to(x, y)
            else:
                ctx.line_to(x, y)
        
        ctx.close_path()
        ctx.fill()
        ctx.restore()
    
    def _draw_radar_station(self, ctx, cx, cy, width, height):
        """Draw the radar station at bottom center."""
        ctx.save()
        
        # Station base (rectangular platform)
        base_width = 50
        base_height = 8
        ctx.set_source_rgba(0.3, 0.35, 0.4, 0.9)  # Dark gray
        ctx.rectangle(cx - base_width/2, cy - base_height, base_width, base_height)
        ctx.fill()
        
        # Dish/dome (semi-circle on top of base)
        dish_radius = 20
        ctx.set_source_rgba(0.0, 0.95, 0.8, 0.6)  # Teal translucent
        ctx.arc(cx, cy - base_height, dish_radius, math.pi, 2 * math.pi)
        ctx.fill()
        
        # Dish outline
        ctx.set_source_rgba(0.0, 0.95, 0.8, 1.0)  # Bright teal
        ctx.set_line_width(2)
        ctx.arc(cx, cy - base_height, dish_radius, math.pi, 2 * math.pi)
        ctx.stroke()
        
        # Center emitter dot
        ctx.set_source_rgba(0.0, 0.95, 0.8, 1.0)
        ctx.arc(cx, cy - base_height, 3, 0, 2 * math.pi)
        ctx.fill()
        
        ctx.restore()
    
    def _draw_letter(self, ctx, letter_state, width, playfield_height):
        """Draw a single letter."""
        x = letter_state["x"] * width
        y = letter_state["y"] * playfield_height
        
        ctx.save()
        ctx.translate(x, y)
        
        # Apply scale and alpha
        scale = letter_state["scale"]
        alpha = letter_state["alpha"]
        glow = letter_state["glow"]
        
        ctx.scale(scale, scale)
        
        # Draw letter
        ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(48)
        
        char = letter_state["char"]
        extents = ctx.text_extents(char)
        char_x = -extents.width / 2 - extents.x_bearing
        char_y = -extents.height / 2 - extents.y_bearing
        
        # Draw saturated glow halo if active (70px radius, bright yellow core)
        if glow > 0:
            # Radial gradient from very bright yellow to transparent
            gradient = cairo.RadialGradient(0, 0, 0, 0, 0, 70)
            gradient.add_color_stop_rgba(0, 1.0, 1.0, 0.0, glow * 0.95)  # Very bright yellow center
            gradient.add_color_stop_rgba(0.4, 1.0, 0.9, 0.0, glow * 0.7)  # Bright yellow-orange
            gradient.add_color_stop_rgba(0.7, 1.0, 0.7, 0.0, glow * 0.4)  # Orange mid
            gradient.add_color_stop_rgba(1, 1.0, 0.5, 0.0, 0)  # Transparent edge
            ctx.set_source(gradient)
            ctx.arc(0, 0, 70, 0, 2 * math.pi)
            ctx.fill()
        
        # Draw explosion effect
        if letter_state["exploding"]:
            progress = letter_state["explosion_progress"]
            self._draw_explosion(ctx, progress)
        
        # Draw the letter (white on dark background)
        ctx.set_source_rgba(1.0, 1.0, 1.0, alpha)  # White letters
        ctx.move_to(char_x, char_y)
        ctx.show_text(char)
        
        ctx.restore()
    
    def _draw_explosion(self, ctx, progress):
        """Draw big colorful explosion burst with expanding ring."""
        num_particles = 24
        
        # Draw bright expanding ring (stroke, not fill) - no gray disk
        if progress < 0.5:
            flash_alpha = (0.5 - progress) / 0.5
            # Bright yellow/white ring - new path to avoid stray lines
            ctx.new_path()
            ctx.set_source_rgba(1.0, 0.92, 0.3, flash_alpha)  # Bright yellow
            ctx.set_line_width(10 * (1 - progress * 0.5))
            ctx.arc(0, 0, 100 * (1 + progress * 2), 0, 2 * math.pi)
            ctx.stroke()
        
        # Draw colorful particles (larger, travel farther)
        colors = [
            (1.0, 0.3, 0.3),  # Red
            (1.0, 0.6, 0.0),  # Orange
            (1.0, 0.9, 0.0),  # Yellow
            (0.0, 0.9, 0.5),  # Green
            (0.0, 0.7, 1.0),  # Cyan
        ]
        
        for i in range(num_particles):
            angle = (2 * math.pi * i) / num_particles + (progress * 0.5)
            # Travel distance: at progress=0.4, particles should be at 100-160px
            # Base travel is 250px * progress, then scaled by particle variation
            base_distance = 250 * progress
            variation = 0.4 + (i % 7) * 0.1  # 0.4 to 1.0
            radius = base_distance * variation
            x = radius * math.cos(angle)
            y = radius * math.sin(angle)
            
            # Particles fade out
            alpha = 1.0 - progress
            # Larger particles: 6-10px
            size = 10 * (1.0 - progress * 0.4)
            
            # Cycle through colors - each particle on its own path
            color = colors[i % len(colors)]
            ctx.new_path()
            ctx.set_source_rgba(*color, alpha)
            ctx.arc(x, y, size, 0, 2 * math.pi)
            ctx.fill()


class WhackAMoleWidget(Gtk.DrawingArea):
    """Whack-a-Mole with the garden art. Cairo placeholders stand in for missing files."""

    def __init__(self, difficulty="beginner"):
        super().__init__()
        self.game = kids_arcade.create_whack(difficulty=difficulty)
        self.last_update = GLib.get_monotonic_time()
        self.timer_id = None
        self.sprites = self._load_sprites()
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_draw_func(self._draw)

    def _load_sprites(self):
        """Load art from assets/arcade/whack-a-mole when those files exist."""
        sprites = {}
        try:
            from gi.repository import GdkPixbuf
        except Exception:
            return sprites
        for name in kids_arcade.whack_sprite_names():
            path = kids_arcade.whack_sprite_path(name)
            if path is None:
                continue
            try:
                sprites[name] = GdkPixbuf.Pixbuf.new_from_file(str(path))
            except Exception:
                continue
        return sprites

    def start(self):
        if self.timer_id is None:
            self.timer_id = GLib.timeout_add(33, self._on_timer)

    def stop(self):
        if self.timer_id is not None:
            GLib.source_remove(self.timer_id)
            self.timer_id = None

    def _on_timer(self):
        now = GLib.get_monotonic_time()
        dt = (now - self.last_update) / 1_000_000.0
        self.last_update = now
        kids_arcade.update_whack(self.game, dt)
        self.queue_draw()
        return True

    def type_letter(self, char):
        return kids_arcade.type_whack(self.game, char)

    def _paint_canvas(self, ctx, name, ox, oy, scale, alpha=1.0, src=None):
        """Paint a sprite whose 1x canvas is 256 px wide at (ox, oy) and scale."""
        pixbuf = self.sprites.get(name)
        if pixbuf is None:
            return False
        if src is None:
            factor = pixbuf.get_width() / kids_arcade.WHACK_CANVAS
        else:
            factor = src
        ctx.save()
        ctx.translate(ox, oy)
        ctx.scale(scale / factor, scale / factor)
        Gdk.cairo_set_source_pixbuf(ctx, pixbuf, 0, 0)
        ctx.get_source().set_filter(cairo.FILTER_GOOD)
        if alpha >= 1.0:
            ctx.paint()
        else:
            ctx.paint_with_alpha(max(0.0, alpha))
        ctx.restore()
        return True

    def _draw_background(self, ctx, width, height):
        pixbuf = self.sprites.get(f"backgrounds/{self.game.background}")
        if pixbuf is None:
            for name in kids_arcade.WHACK_BACKGROUNDS:
                pixbuf = self.sprites.get(f"backgrounds/{name}")
                if pixbuf is not None:
                    break
        if pixbuf is not None:
            img_w = pixbuf.get_width()
            img_h = pixbuf.get_height()
            cover = max(width / img_w, height / img_h)
            ctx.save()
            ctx.translate((width - img_w * cover) / 2, (height - img_h * cover) / 2)
            ctx.scale(cover, cover)
            Gdk.cairo_set_source_pixbuf(ctx, pixbuf, 0, 0)
            ctx.get_source().set_filter(cairo.FILTER_GOOD)
            ctx.paint()
            ctx.restore()
            return
        # Placeholder: sky over a lawn.
        sky = cairo.LinearGradient(0, 0, 0, height)
        sky.add_color_stop_rgb(0, 0.62, 0.84, 0.98)
        sky.add_color_stop_rgb(0.36, 0.86, 0.95, 1.0)
        sky.add_color_stop_rgb(0.37, 0.56, 0.82, 0.42)
        sky.add_color_stop_rgb(1, 0.42, 0.70, 0.32)
        ctx.set_source(sky)
        ctx.paint()

    def _draw(self, _area, ctx, width, height):
        if width <= 0 or height <= 0:
            return
        self._draw_background(ctx, width, height)
        fit, off_x, off_y = kids_arcade.whack_view(width, height)
        scale = kids_arcade.WHACK_SCALE * fit
        moles = {mole["hole"]: mole for mole in kids_arcade.get_moles_state(self.game)}
        origins = {}
        for index in kids_arcade.whack_hole_order():
            dx, dy = kids_arcade.WHACK_HOLE_PIXELS[index]
            hx = off_x + dx * fit
            hy = off_y + dy * fit
            ox, oy = kids_arcade.whack_hole_origin(hx, hy, scale)
            origins[index] = (ox, oy, hx, hy)
            mole = moles.get(index)
            if not self._paint_canvas(ctx, "holes/hole_back", ox, oy, scale):
                self._draw_placeholder_hole(ctx, hx, hy, scale)
            if mole is not None:
                if self._paint_canvas(ctx, mole["sprite"], ox, oy, scale):
                    box = mole["letter_box"]
                    if box is not None:
                        self._draw_shirt_letter(ctx, mole["char"], box, ox, oy, scale)
                else:
                    self._draw_placeholder_mole(ctx, mole, hx, hy, scale)
            self._paint_canvas(ctx, "holes/hole_front", ox, oy, scale)
        # Effects go over every hole.
        for index, mole in moles.items():
            ox, oy, hx, hy = origins[index]
            if mole["puff"] is not None:
                self._draw_puff(ctx, mole["puff"], ox, oy, scale)
            if mole["phase"] == "bonked":
                self._draw_bonk(ctx, mole["bonk"], ox, oy, scale, hx, hy)
        self._draw_score(ctx, width)

    def _draw_shirt_letter(self, ctx, char, box, ox, oy, scale):
        """The letter on the blank shirt: Nunito Black, ink #2C2416, centred by its ink."""
        box_x, box_y, box_w, box_h = box
        cx = ox + (box_x + box_w / 2) * scale
        cy = oy + (box_y + box_h / 2) * scale
        ctx.save()
        ctx.set_source_rgb(*kids_arcade.WHACK_LETTER_INK)
        if PangoCairo is not None:
            layout = PangoCairo.create_layout(ctx)
            layout.set_text(char, -1)

            def ink_width(size):
                desc = Pango.FontDescription.from_string("Nunito Black")
                desc.set_absolute_size(size * Pango.SCALE)
                layout.set_font_description(desc)
                return layout.get_pixel_extents()[0].width

            ink_width(kids_arcade.whack_letter_size(char, box, scale, ink_width))
            ink, _logical = layout.get_pixel_extents()
            ctx.move_to(cx - ink.x - ink.width / 2, cy - ink.y - ink.height / 2)
            PangoCairo.show_layout(ctx, layout)
        else:
            ctx.select_font_face("Nunito", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)

            def ink_width(size):
                ctx.set_font_size(size)
                return ctx.text_extents(char).width

            ink_width(kids_arcade.whack_letter_size(char, box, scale, ink_width))
            ext = ctx.text_extents(char)
            ctx.move_to(cx - ext.x_bearing - ext.width / 2, cy - ext.y_bearing - ext.height / 2)
            ctx.show_text(char)
        ctx.restore()

    def _draw_puff(self, ctx, frame, ox, oy, scale):
        pixbuf = self.sprites.get("fx/dirt_puff_strip")
        if pixbuf is None:
            return
        frames = kids_arcade.WHACK_PUFF_FRAMES
        factor = pixbuf.get_width() / (kids_arcade.WHACK_CANVAS * frames)
        frame_w = kids_arcade.WHACK_CANVAS * scale
        frame_h = (pixbuf.get_height() / factor) * scale
        top = oy + kids_arcade.WHACK_PUFF_OFFSET_Y * scale
        ctx.save()
        ctx.rectangle(ox, top, frame_w, frame_h)
        ctx.clip()
        ctx.translate(ox - frame * frame_w, top)
        ctx.scale(scale / factor, scale / factor)
        Gdk.cairo_set_source_pixbuf(ctx, pixbuf, 0, 0)
        ctx.get_source().set_filter(cairo.FILTER_GOOD)
        ctx.paint()
        ctx.restore()

    def _draw_bonk(self, ctx, progress, ox, oy, scale, hx, hy):
        """Stars burst about 20 px above the head, growing and fading."""
        size = 0.6 + 0.25 * progress
        canvas = kids_arcade.WHACK_CANVAS
        star_cx = ox + 128 * scale
        star_cy = oy + 20 * scale
        star_ox = star_cx - canvas * size * scale / 2
        star_oy = star_cy - canvas * size * scale / 2
        if self._paint_canvas(ctx, "fx/bonk_stars", star_ox, star_oy, size * scale, alpha=1.0 - 0.6 * progress):
            return
        ctx.save()
        ctx.translate(star_cx, star_cy + 30 * scale)
        ctx.set_source_rgba(1.0, 0.85, 0.2, 1.0 - progress * 0.5)
        spikes = 10
        outer = (40 + progress * 30) * scale
        inner = outer * 0.45
        for i in range(spikes * 2):
            radius = outer if i % 2 == 0 else inner
            angle = -math.pi / 2 + i * math.pi / spikes
            x = radius * math.cos(angle)
            y = radius * math.sin(angle)
            if i == 0:
                ctx.move_to(x, y)
            else:
                ctx.line_to(x, y)
        ctx.close_path()
        ctx.fill()
        ctx.restore()

    def _draw_placeholder_hole(self, ctx, hx, hy, scale):
        ctx.save()
        ctx.translate(hx, hy)
        ctx.scale(100 * scale, 24 * scale)
        ctx.set_source_rgba(0.55, 0.38, 0.2, 1.0)
        ctx.arc(0, 0, 1.25, 0, 2 * math.pi)
        ctx.fill()
        ctx.set_source_rgba(0.12, 0.08, 0.06, 1.0)
        ctx.arc(0, 0, 1, 0, 2 * math.pi)
        ctx.fill()
        ctx.restore()

    def _draw_placeholder_mole(self, ctx, mole, hx, hy, scale):
        pop = mole["pop"]
        if pop <= 0 and mole["phase"] != "bonked":
            return
        body = 150 * scale
        tucked = (1.0 - pop) * body * 0.9
        ctx.save()
        # Nothing shows below the hole's rim.
        ctx.rectangle(hx - body, hy - body * 2.0, body * 2, body * 2.0)
        ctx.clip()
        ctx.translate(hx, hy - body * 0.15 + tucked)
        if mole["phase"] == "bonked":
            squash = 1.0 - 0.35 * min(1.0, mole["bonk"] * 2)
            ctx.scale(1.12, squash)
        ctx.set_source_rgb(0.55, 0.36, 0.2)
        ctx.arc(0, -body * 0.62, body * 0.34, 0, 2 * math.pi)
        ctx.fill()
        ctx.set_source_rgb(1, 1, 1)
        _round_rect(ctx, -body * 0.36, -body * 0.42, body * 0.72, body * 0.62, body * 0.12)
        ctx.fill()
        ctx.set_source_rgb(1, 1, 1)
        ctx.arc(-body * 0.12, -body * 0.70, body * 0.07, 0, 2 * math.pi)
        ctx.arc(body * 0.12, -body * 0.70, body * 0.07, 0, 2 * math.pi)
        ctx.fill()
        ctx.set_source_rgb(0.15, 0.1, 0.08)
        ctx.arc(-body * 0.12, -body * 0.69, body * 0.03, 0, 2 * math.pi)
        ctx.arc(body * 0.12, -body * 0.69, body * 0.03, 0, 2 * math.pi)
        ctx.fill()
        if mole["pose"] in ("up", "up_blink", "bonked"):
            ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
            ctx.set_font_size(body * 0.42)
            ctx.set_source_rgb(*kids_arcade.WHACK_LETTER_INK)
            extents = ctx.text_extents(mole["char"])
            ctx.move_to(
                -extents.width / 2 - extents.x_bearing,
                -body * 0.11 - extents.y_bearing - extents.height / 2,
            )
            ctx.show_text(mole["char"])
        ctx.restore()

    def _draw_score(self, ctx, width):
        """Score in a white pill so it reads on the bright garden."""
        ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(34)
        score_text = f"{self.game.score}"
        extents = ctx.text_extents(score_text)
        pill_w = extents.width + 84
        pill_x = width - pill_w - 18
        ctx.set_source_rgba(1, 1, 1, 0.88)
        _round_rect(ctx, pill_x, 14, pill_w, 52, 26)
        ctx.fill()
        self._draw_star(ctx, pill_x + 32, 40, 15, 7)
        ctx.set_source_rgb(*kids_arcade.WHACK_LETTER_INK)
        ctx.move_to(pill_x + 56 - extents.x_bearing, 40 - extents.y_bearing - extents.height / 2)
        ctx.show_text(score_text)

    def _draw_star(self, ctx, cx, cy, outer, inner):
        ctx.save()
        ctx.set_source_rgb(1.0, 0.76, 0.0)
        for i in range(10):
            angle = math.pi / 2 + (i * 2 * math.pi / 10)
            radius = outer if i % 2 == 0 else inner
            x = cx + radius * math.cos(angle)
            y = cy - radius * math.sin(angle)
            if i == 0:
                ctx.move_to(x, y)
            else:
                ctx.line_to(x, y)
        ctx.close_path()
        ctx.fill()
        ctx.restore()


def _load_arcade_sprites(game_id, names):
    """Load assets/arcade/<game_id>/ sprites. Missing files stay out, and drawing falls back."""
    sprites = {}
    try:
        from gi.repository import GdkPixbuf
    except Exception:
        return sprites
    for name in names:
        path = kids_arcade.arcade_sprite_path(game_id, name)
        if path is None:
            continue
        try:
            sprites[name] = GdkPixbuf.Pixbuf.new_from_file(str(path))
        except Exception:
            continue
    return sprites


def _load_arcade_folder(game_id):
    """Load every runtime PNG in the game folder, preferring the @2x file."""
    folder = Path(APP_DIR) / "assets" / "arcade" / game_id
    if not folder.is_dir():
        return {}
    names = set()
    for path in folder.rglob("*.png"):
        rel = path.relative_to(folder).as_posix()
        if rel.endswith("@2x.png"):
            names.add(rel[: -len("@2x.png")])
        elif rel.endswith(".png"):
            names.add(rel[: -len(".png")])
    return _load_arcade_sprites(game_id, sorted(names))


_ARCADE_NUNITO = None


def _arcade_has_nunito():
    global _ARCADE_NUNITO
    if _ARCADE_NUNITO is None:
        _ARCADE_NUNITO = False
        if PangoCairo is not None:
            try:
                names = [family.get_name().lower() for family in Pango.FontMap.get_default().list_families()]
                _ARCADE_NUNITO = "nunito" in names
            except Exception:
                _ARCADE_NUNITO = False
    return _ARCADE_NUNITO


def _arcade_icon(path, width, height):
    """Paint a gallery icon into a fixed box so every tile stays the same size."""
    from gi.repository import GdkPixbuf

    pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(path))
    area = Gtk.DrawingArea()
    area.set_size_request(width, height)
    area.set_content_width(width)
    area.set_content_height(height)

    def draw(_area, ctx, alloc_w, alloc_h):
        if alloc_w <= 0 or alloc_h <= 0 or pixbuf.get_width() <= 0:
            return
        scale = min(alloc_w / pixbuf.get_width(), alloc_h / pixbuf.get_height())
        draw_w = pixbuf.get_width() * scale
        draw_h = pixbuf.get_height() * scale
        ctx.save()
        ctx.translate((alloc_w - draw_w) / 2, (alloc_h - draw_h) / 2)
        ctx.scale(scale, scale)
        Gdk.cairo_set_source_pixbuf(ctx, pixbuf, 0, 0)
        ctx.get_source().set_filter(cairo.FILTER_GOOD)
        ctx.paint()
        ctx.restore()

    area.set_draw_func(draw)
    return area


def _select_arcade_font(ctx):
    if _arcade_has_nunito():
        ctx.select_font_face("Nunito", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    else:
        ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)


def _hex_rgb(value, fallback):
    text = (value or "").lstrip("#")
    if len(text) != 6:
        return fallback
    return tuple(int(text[index : index + 2], 16) / 255 for index in (0, 2, 4))


def _draw_arcade_text(ctx, text, cx, cy, size, max_w, max_h, fill, outline=None, outline_ratio=0.05):
    """Draw a letter or word centred on its ink, shrinking it to stay inside the box."""
    if not text:
        return
    ctx.save()
    ink = _hex_rgb(fill, kids_arcade.WHACK_LETTER_INK)
    stroke = _hex_rgb(outline, kids_arcade.WHACK_LETTER_INK) if outline else None
    if PangoCairo is not None and _arcade_has_nunito():
        layout = PangoCairo.create_layout(ctx)
        layout.set_text(text, -1)
        desc = Pango.FontDescription.from_string("Nunito Black")

        def extents(font_size):
            desc.set_absolute_size(font_size * Pango.SCALE)
            layout.set_font_description(desc)
            return layout.get_pixel_extents()[0]

        ink_box = extents(size)
        pad = 2 * outline_ratio * size if stroke else 0
        factor = min(1.0, max_w / max(ink_box.width + pad, 1), max_h / max(ink_box.height + pad, 1))
        if factor < 1.0:
            size *= factor
            ink_box = extents(size)
        ctx.move_to(cx - ink_box.x - ink_box.width / 2, cy - ink_box.y - ink_box.height / 2)
        if stroke:
            PangoCairo.layout_path(ctx, layout)
            ctx.set_source_rgb(*stroke)
            ctx.set_line_width(2 * outline_ratio * size)
            ctx.set_line_join(cairo.LINE_JOIN_ROUND)
            ctx.stroke_preserve()
            ctx.set_source_rgb(*ink)
            ctx.fill()
        else:
            ctx.set_source_rgb(*ink)
            PangoCairo.show_layout(ctx, layout)
    else:
        _select_arcade_font(ctx)
        ctx.set_font_size(size)
        ext = ctx.text_extents(text)
        pad = 2 * outline_ratio * size if stroke else 0
        factor = min(1.0, max_w / max(ext.width + pad, 1), max_h / max(ext.height + pad, 1))
        if factor < 1.0:
            size *= factor
            ctx.set_font_size(size)
            ext = ctx.text_extents(text)
        ctx.move_to(cx - ext.x_bearing - ext.width / 2, cy - ext.y_bearing - ext.height / 2)
        if stroke:
            ctx.text_path(text)
            ctx.set_source_rgb(*stroke)
            ctx.set_line_width(2 * outline_ratio * size)
            ctx.set_line_join(cairo.LINE_JOIN_ROUND)
            ctx.stroke_preserve()
            ctx.set_source_rgb(*ink)
            ctx.fill()
        else:
            ctx.set_source_rgb(*ink)
            ctx.show_text(text)
    ctx.restore()


def _paint_anchored(ctx, pixbuf, canvas, anchor, kx, ky, scale, flip=False):
    """Draw a sprite so its 1x anchor lands on (kx, ky)."""
    if pixbuf is None or not canvas or scale <= 0:
        return False
    factor = pixbuf.get_width() / max(canvas[0], 1)
    ctx.save()
    ctx.translate(kx, ky)
    ctx.scale(scale, scale)
    if flip:
        ctx.scale(-1, 1)
    ctx.translate(-anchor[0], -anchor[1])
    ctx.scale(1 / max(factor, 0.001), 1 / max(factor, 0.001))
    Gdk.cairo_set_source_pixbuf(ctx, pixbuf, 0, 0)
    source = ctx.get_source()
    if source is not None:
        source.set_filter(cairo.FILTER_GOOD)
    ctx.paint()
    ctx.restore()
    return True


def _paint_strip_frame(ctx, pixbuf, frame, frames, cx, cy, frame_size, scale):
    """Draw one frame of a horizontal strip, centred on (cx, cy)."""
    if pixbuf is None or frames <= 0 or scale <= 0:
        return False
    frame_w, frame_h = frame_size
    factor = pixbuf.get_height() / max(frame_h, 1)
    src_w = frame_w * factor
    src_h = frame_h * factor
    index = max(0, min(frames - 1, int(frame)))
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(scale, scale)
    ctx.rectangle(-frame_w / 2, -frame_h / 2, frame_w, frame_h)
    ctx.clip()
    ctx.scale(1 / max(factor, 0.001), 1 / max(factor, 0.001))
    Gdk.cairo_set_source_pixbuf(
        ctx,
        pixbuf,
        -index * src_w - src_w / 2,
        -src_h / 2,
    )
    source = ctx.get_source()
    if source is not None:
        source.set_filter(cairo.FILTER_GOOD)
    ctx.paint()
    ctx.restore()
    return True


def _paint_rotated(ctx, pixbuf, canvas, anchor, kx, ky, scale, angle):
    """Draw a sprite rotated around its anchor. Angle 0 points up."""
    if pixbuf is None or not canvas or scale <= 0:
        return False
    factor = pixbuf.get_width() / max(canvas[0], 1)
    ctx.save()
    ctx.translate(kx, ky)
    ctx.rotate(angle)
    ctx.scale(scale, scale)
    ctx.translate(-anchor[0], -anchor[1])
    ctx.scale(1 / max(factor, 0.001), 1 / max(factor, 0.001))
    Gdk.cairo_set_source_pixbuf(ctx, pixbuf, 0, 0)
    source = ctx.get_source()
    if source is not None:
        source.set_filter(cairo.FILTER_GOOD)
    ctx.paint()
    ctx.restore()
    return True


def _paint_stretched(ctx, pixbuf, canvas, x, y, width, height):
    """Draw a sprite stretched to a 1x rectangle, used for the capsule middle."""
    if pixbuf is None or not canvas:
        return False
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(width / max(canvas[0], 1), height / max(canvas[1], 1))
    factor = pixbuf.get_width() / max(canvas[0], 1)
    ctx.scale(1 / max(factor, 0.001), 1 / max(factor, 0.001))
    Gdk.cairo_set_source_pixbuf(ctx, pixbuf, 0, 0)
    ctx.paint()
    ctx.restore()
    return True


def _paint_sprite(ctx, pixbuf, cx, cy, size):
    if pixbuf is None:
        return False
    scale = size / max(pixbuf.get_width(), pixbuf.get_height(), 1)
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(scale, scale)
    Gdk.cairo_set_source_pixbuf(
        ctx, pixbuf, -pixbuf.get_width() / 2, -pixbuf.get_height() / 2
    )
    ctx.paint()
    ctx.restore()
    return True


def _paint_sprite_cover(ctx, pixbuf, width, height):
    """Scale a background so it covers the playfield, cropping the overflow."""
    if pixbuf is None:
        return False
    img_w = max(pixbuf.get_width(), 1)
    img_h = max(pixbuf.get_height(), 1)
    cover = max(width / img_w, height / img_h)
    ctx.save()
    ctx.translate((width - img_w * cover) / 2, (height - img_h * cover) / 2)
    ctx.scale(cover, cover)
    Gdk.cairo_set_source_pixbuf(ctx, pixbuf, 0, 0)
    ctx.paint()
    ctx.restore()
    return True


class MiniArcadeWidget(Gtk.DrawingArea):
    """Shared loop for the newer arcade games. Each game draws its own placeholders."""

    SPRITES = {
        "balloon_pop": ("balloon", "burst", "background"),
        "letter_fishing": ("fish", "background", "splash"),
        "frog_hop": ("frog", "pad", "background", "splash"),
        "copy_the_tune": ("key", "key_lit", "background"),
        "word_rockets": ("rocket", "word", "background", "burst"),
    }

    def __init__(self, game_id):
        super().__init__()
        self.game_id = game_id
        self.game = None
        self.last_update = GLib.get_monotonic_time()
        self.timer_id = None
        self.on_events = None
        self.theme = "simple"
        self.picture = None
        self.picture_word = None
        self.sprites = _load_arcade_folder(game_id) or _load_arcade_sprites(
            game_id, self.SPRITES.get(game_id, ())
        )
        self.measurements = kids_arcade.arcade_measurements(game_id)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_draw_func(self._draw)

    def start(self):
        if self.timer_id is None:
            self.last_update = GLib.get_monotonic_time()
            self.timer_id = GLib.timeout_add(33, self._on_timer)

    def stop(self):
        if self.timer_id is not None:
            GLib.source_remove(self.timer_id)
            self.timer_id = None

    def _on_timer(self):
        now = GLib.get_monotonic_time()
        dt = (now - self.last_update) / 1_000_000.0
        self.last_update = now
        if self.game is not None:
            if self.game_id == "balloon_pop":
                kids_arcade.update_balloon_pop(self.game, dt)
            elif self.game_id == "letter_fishing":
                kids_arcade.update_letter_fishing(self.game, dt)
            elif self.game_id == "frog_hop":
                kids_arcade.update_frog_hop(self.game, dt)
            elif self.game_id == "copy_the_tune":
                kids_arcade.update_copy_tune(self.game, dt)
            elif self.game_id == "word_rockets":
                kids_arcade.update_word_rockets(self.game, dt)
            self.flush_events()
        self.queue_draw()
        return True

    def type_letter(self, char):
        if self.game is None:
            return False
        hit = False
        if self.game_id == "balloon_pop":
            hit = kids_arcade.type_balloon_pop(self.game, char)
        elif self.game_id == "letter_fishing":
            hit = kids_arcade.type_letter_fishing(self.game, char)
        elif self.game_id == "frog_hop":
            hit = kids_arcade.type_frog_hop(self.game, char)
        elif self.game_id == "copy_the_tune":
            hit = kids_arcade.type_copy_tune(self.game, char)
        elif self.game_id == "word_rockets":
            hit = kids_arcade.type_word_rockets(self.game, char)
        self.flush_events()
        self.queue_draw()
        return hit

    def flush_events(self):
        if self.game is None:
            return
        events = kids_arcade.drain_events(self.game)
        if events and self.on_events is not None:
            self.on_events(events)

    def _draw(self, _area, ctx, width, height):
        if self.game_id == "balloon_pop":
            self._draw_balloons(ctx, width, height)
        elif self.game_id == "letter_fishing":
            self._draw_fishing(ctx, width, height)
        elif self.game_id == "frog_hop":
            self._draw_frog(ctx, width, height)
        elif self.game_id == "copy_the_tune":
            self._draw_tune(ctx, width, height)
        elif self.game_id == "word_rockets":
            self._draw_rockets(ctx, width, height)

    def _draw_balloons(self, ctx, width, height):
        background = self.sprites.get("backgrounds/bg_sky_day") or self.sprites.get("background")
        if background is not None:
            _paint_sprite_cover(ctx, background, width, height)
        else:
            ctx.set_source_rgb(0.55, 0.82, 0.98)
            ctx.rectangle(0, 0, width, height)
            ctx.fill()
            ctx.set_source_rgb(0.72, 0.90, 0.62)
            ctx.rectangle(0, height * 0.88, width, height * 0.12)
            ctx.fill()
        if self.game is None:
            return
        meas = self.measurements or {}
        fit = min(width / 1280, height / 800)
        scale = float(meas.get("recommended_scale", 1.05)) * fit
        canvas = meas.get("canvas_1x") or [240, 340]
        anchor = (meas.get("anchor_1x") or {}).get("knot_centre") or [120, 226]
        rest_box = ((meas.get("letter_boxes") or {}).get("rest") or {}).get("1x") or {
            "cx": 120,
            "cy": 110,
            "w": 120,
            "h": 132,
        }
        letter_size = float(
            (((meas.get("letter") or {}).get("alphabet") or {}).get("pink") or {})
            .get("A", {})
            .get("font_size_at_scale_1", 114)
        )
        frames = ("rest", "wobble_left", "rest", "wobble_right")
        pops = []
        for balloon in kids_arcade.get_balloons_state(self.game):
            x = balloon["x"] * width
            y = balloon["y"] * height
            size = min(width, height) * 0.16
            if balloon["popping"]:
                pops.append((balloon, x, y, size))
                continue
            frame = frames[int((balloon.get("phase", 0.0) / 2.2) / 0.35) % 4]
            art = balloon.get("art") or "pink"
            suffix = "" if frame == "rest" else f"_{frame}"
            sprite = self.sprites.get(f"balloons/balloon_{art}{suffix}")
            box = ((meas.get("letter_boxes") or {}).get(frame) or {}).get("1x") or rest_box
            knot_y = y - (rest_box["cy"] - anchor[1]) * scale
            if sprite is not None and _paint_anchored(ctx, sprite, canvas, anchor, x, knot_y, scale):
                style = ((meas.get("letter") or {}).get("per_balloon") or {}).get(art) or {}
                _draw_arcade_text(
                    ctx,
                    balloon["char"],
                    x + (box["cx"] - anchor[0]) * scale,
                    knot_y + (box["cy"] - anchor[1]) * scale,
                    letter_size * scale,
                    box["w"] * scale * (1.0 if style.get("outline") else 0.92),
                    box["h"] * scale,
                    style.get("colour") or "#2C2416",
                    style.get("outline"),
                )
                continue
            red, green, blue = balloon["color"]
            ctx.set_source_rgb(red, green, blue)
            ctx.arc(x, y, size * 0.42, 0, math.tau)
            ctx.fill()
            ctx.set_source_rgba(1, 1, 1, 0.35)
            ctx.arc(x - size * 0.12, y - size * 0.14, size * 0.1, 0, math.tau)
            ctx.fill()
            ctx.set_source_rgb(0.35, 0.28, 0.22)
            ctx.set_line_width(2)
            ctx.move_to(x, y + size * 0.42)
            ctx.line_to(x, y + size * 0.72)
            ctx.stroke()
            _draw_arcade_text(
                ctx, balloon["char"], x, y, size * 0.42, size * 0.7, size * 0.7, "#2C2416"
            )
        strip = meas.get("pop_burst_strip") or {}
        burst = self.sprites.get("fx/pop_burst_strip") or self.sprites.get("burst")
        for balloon, x, y, size in pops:
            frame_count = int(strip.get("frames") or 5)
            frame = min(frame_count - 1, int(balloon["pop_progress"] * frame_count))
            frame_size = strip.get("frame_1x") or [320, 320]
            if not _paint_strip_frame(ctx, burst, frame, frame_count, x, y, frame_size, scale):
                ctx.set_source_rgba(1, 0.85, 0.25, max(0.0, 1.0 - balloon["pop_progress"]))
                for index in range(8):
                    angle = index * math.pi / 4
                    reach = size * (0.25 + balloon["pop_progress"] * 0.7)
                    ctx.arc(
                        x + math.cos(angle) * reach,
                        y + math.sin(angle) * reach,
                        size * 0.08,
                        0,
                        math.tau,
                    )
                    ctx.fill()
        label = f"Balloons {self.game.score}"
        ctx.set_source_rgb(*kids_arcade.WHACK_LETTER_INK)
        _select_arcade_font(ctx)
        ctx.set_font_size(28)
        extents = ctx.text_extents(label)
        ctx.move_to(width - extents.width - 20, 46)
        ctx.show_text(label)

    def _fishing_picture(self, word):
        if word == self.picture_word:
            return self.picture
        self.picture_word = word
        self.picture = None
        path = word_picture_path(word, self.theme or "simple")
        if not path:
            return None
        try:
            from gi.repository import GdkPixbuf
            self.picture = GdkPixbuf.Pixbuf.new_from_file(path)
        except Exception:
            self.picture = None
        return self.picture

    def _draw_fishing(self, ctx, width, height):
        background = self.sprites.get("backgrounds/bg_sunny_pond") or self.sprites.get("background")
        if background is not None:
            _paint_sprite_cover(ctx, background, width, height)
        else:
            ctx.set_source_rgb(0.22, 0.48, 0.68)
            ctx.rectangle(0, 0, width, height * 0.28)
            ctx.fill()
            ctx.set_source_rgb(0.18, 0.48, 0.72)
            ctx.rectangle(0, height * 0.28, width, height * 0.72)
            ctx.fill()
        if self.game is None:
            return
        view = kids_arcade.get_fishing_state(self.game)
        meas = self.measurements or {}
        fit = min(width / 1280, height / 800)
        fish_meas = meas.get("fish") or {}
        canvas = fish_meas.get("canvas_1x") or [256, 192]
        anchor = (fish_meas.get("anchor_1x") or {}).get("body_centre") or [140, 96]
        fish_scale = 0.85 * fit
        sprites = fish_meas.get("sprites") or {}
        sample = next(iter(sprites.values()), {})
        letter_box = (sample.get("letter_box") or {}).get("1x") or {
            "cx": 130.0,
            "cy": 96.0,
            "w": 84,
            "h": 82,
        }
        letter_size = float((sample.get("letter_box") or {}).get("recommended_font_px_1x") or 69)
        letter_fill = (sample.get("letter_box") or {}).get("letter_color") or "#2C2416"
        wiggle = 0.0
        if view["wiggle"] > 0:
            wiggle = math.sin(view["wiggle"] * 28) * 10
        for fish in view["fish"]:
            x = fish["x"] * width + wiggle
            y = fish["y"] * height
            size = min(width, height) * 0.16
            facing_left = fish["direction"] < 0
            frame = "swim2" if int(fish.get("bob", 0) / 0.32) % 2 else "swim1"
            if view["catching"] and fish["char"].upper() == (view["word"] or " ")[0].upper():
                frame = "caught"
            art = fish.get("art") or "sunny"
            sprite = self.sprites.get(f"fish/fish_{art}_{frame}") or self.sprites.get("fish")
            painted = sprite is not None and _paint_anchored(
                ctx, sprite, canvas, anchor, x, y, fish_scale, flip=facing_left
            )
            if not painted:
                red, green, blue = fish["color"]
                ctx.set_source_rgb(red, green, blue)
                ctx.save()
                ctx.translate(x, y)
                if facing_left:
                    ctx.scale(-1, 1)
                ctx.scale(size * 0.55, size * 0.32)
                ctx.arc(0, 0, 1, 0, math.tau)
                ctx.fill()
                ctx.restore()
                ctx.set_source_rgb(red, green, blue)
                tail = -1 if fish["direction"] > 0 else 1
                ctx.move_to(x + tail * size * 0.42, y)
                ctx.line_to(x + tail * size * 0.68, y - size * 0.16)
                ctx.line_to(x + tail * size * 0.68, y + size * 0.16)
                ctx.close_path()
                ctx.fill()
            letter_cx = letter_box["cx"]
            if facing_left:
                letter_cx = canvas[0] - letter_cx
            _draw_arcade_text(
                ctx,
                fish["char"],
                x + (letter_cx - anchor[0]) * fish_scale,
                y + (letter_box["cy"] - anchor[1]) * fish_scale,
                letter_size * fish_scale,
                letter_box["w"] * fish_scale * 0.92,
                letter_box["h"] * fish_scale,
                letter_fill,
            )
            if frame == "caught":
                splash = self.sprites.get("fx/catch_splash")
                if splash is not None:
                    _paint_anchored(ctx, splash, [256, 192], [128, 96], x, y, fish_scale)
        self._draw_fishing_prompt(ctx, view, width, height, fit)
        if view["catching"] and view["phrase"]:
            frame = meas.get("prompt_frame") or {}
            strip = (frame.get("label_strip_box") or {})
            _draw_arcade_text(
                ctx,
                view["phrase"],
                width / 2,
                height * 0.34,
                40 * fit,
                width * 0.7,
                48 * fit,
                "#2C2416",
            )
        label = f"Fish {view['score']}"
        ctx.set_source_rgb(*kids_arcade.WHACK_LETTER_INK)
        _select_arcade_font(ctx)
        ctx.set_font_size(28)
        extents = ctx.text_extents(label)
        ctx.move_to(width - extents.width - 20, 46)
        ctx.show_text(label)

    def _draw_fishing_prompt(self, ctx, view, width, height, fit):
        meas = (self.measurements or {}).get("prompt_frame") or {}
        frame = self.sprites.get("ui/prompt_frame")
        canvas = meas.get("canvas_1x") or [320, 376]
        box = (meas.get("picture_box") or {}).get("1x") or {"x": 41, "y": 41, "w": 238, "h": 238, "cx": 160, "cy": 160}
        scale = 0.68 * fit
        ox, oy = 28 * fit, 22 * fit
        if frame is not None:
            _paint_anchored(ctx, frame, canvas, [0, 0], ox, oy, scale)
        picture = self._fishing_picture(view["word"])
        pic_cx = ox + box["cx"] * scale
        pic_cy = oy + box["cy"] * scale
        if picture is not None:
            pic_scale = float(meas.get("word_picture_256_scale") or 0.85)
            if picture.get_width() >= 512:
                pic_scale = float(meas.get("word_picture_512_scale_1x") or 0.42)
            draw = pic_scale * scale
            ctx.save()
            ctx.translate(pic_cx, pic_cy)
            ctx.scale(draw, draw)
            Gdk.cairo_set_source_pixbuf(
                ctx, picture, -picture.get_width() / 2, -picture.get_height() / 2
            )
            ctx.paint()
            ctx.restore()
        elif frame is None:
            pic_size = min(width, height) * 0.22
            ctx.set_source_rgb(0.12, 0.1, 0.08)
            _select_arcade_font(ctx)
            ctx.set_font_size(36)
            label = view.get("label") or ""
            extents = ctx.text_extents(label)
            ctx.move_to(width / 2 - extents.width / 2, height * 0.16)
            ctx.show_text(label)
        strip = (meas.get("label_strip_box") or {}).get("1x")
        if strip and view.get("label"):
            font = float((meas.get("label_strip_box") or {}).get("recommended_font_px_1x") or 35)
            _draw_arcade_text(
                ctx,
                view["label"],
                ox + strip["cx"] * scale,
                oy + strip["cy"] * scale,
                font * scale,
                strip["w"] * scale * 0.92,
                strip["h"] * scale,
                (meas.get("label_strip_box") or {}).get("letter_color") or "#2C2416",
            )

    def _draw_frog(self, ctx, width, height):
        background = self.sprites.get("backgrounds/bg_pond_sunny") or self.sprites.get("background")
        if background is not None:
            _paint_sprite_cover(ctx, background, width, height)
        else:
            ctx.set_source_rgb(0.22, 0.52, 0.70)
            ctx.rectangle(0, 0, width, height)
            ctx.fill()
            ctx.set_source_rgb(0.45, 0.72, 0.38)
            ctx.rectangle(0, 0, width, height * 0.18)
            ctx.fill()
            ctx.rectangle(0, height * 0.86, width, height * 0.14)
            ctx.fill()
        if self.game is None:
            return
        view = kids_arcade.get_frog_state(self.game)
        meas = self.measurements or {}
        fit = min(width / 1280, height / 800)
        layout = meas.get("layout") or {}
        scales = layout.get("scales") or {}
        pad_scale = float(scales.get("pad", 1.25)) * fit
        frog_scale = float(scales.get("frog", 1.3)) * fit
        anchors = meas.get("anchors_1x") or {}
        canvases = meas.get("canvases") or {}
        pad_canvas = canvases.get("pad_1x") or [256, 180]
        pad_anchor = anchors.get("pad_center") or [128, 96]
        frog_canvas = canvases.get("frog_1x") or [256, 256]
        foot = anchors.get("frog_foot") or [128, 212]
        stand = layout.get("frog_standing_offset_from_pad_center") or [0, -55]
        goal = self.sprites.get("goal/goal_flag")
        if goal is not None:
            gx, gy = layout.get("goal_position") or [1145, 130]
            _paint_anchored(
                ctx,
                goal,
                canvases.get("goal_1x") or [256, 192],
                anchors.get("goal_ground") or [128, 168],
                gx * fit,
                gy * fit,
                float(scales.get("goal", 0.75)) * fit,
            )
        pads_meas = meas.get("pads") or {}
        ordered = sorted(view["pads"], key=lambda pad: -pad["row"])
        for pad in ordered:
            x = pad["x"] * width
            y = pad["y"] * height
            size = min(width, height) * 0.13
            style = pad.get("style") or "classic"
            sprite = self.sprites.get(f"pads/pad_{style}") or self.sprites.get("pad")
            painted = sprite is not None and _paint_anchored(
                ctx, sprite, pad_canvas, pad_anchor, x, y, pad_scale
            )
            if not painted:
                ctx.set_source_rgb(0.28, 0.62, 0.32)
                ctx.save()
                ctx.translate(x, y)
                ctx.scale(size * 0.55, size * 0.32)
                ctx.arc(0, 0, 1, 0, math.tau)
                ctx.fill()
                ctx.restore()
            if pad["next"]:
                rx = pad_canvas[0] * pad_scale * 0.46
                ry = pad_canvas[1] * pad_scale * 0.40
                ctx.set_source_rgb(0.98, 0.86, 0.28)
                ctx.save()
                ctx.translate(x, y)
                ctx.scale(rx, ry)
                ctx.set_line_width(4 / max(rx, ry))
                ctx.arc(0, 0, 1, 0, math.tau)
                ctx.stroke()
                ctx.restore()
            info = pads_meas.get(style) or pads_meas.get("classic") or {}
            box = (info.get("letter_box") or {}).get("1x") or {
                "cx": 128,
                "cy": 96,
                "w": 114,
                "h": 70,
            }
            font = float(info.get("recommended_font_px_1x") or 60)
            _draw_arcade_text(
                ctx,
                pad["char"],
                x + (box["cx"] - pad_anchor[0]) * pad_scale,
                y + (box["cy"] - pad_anchor[1]) * pad_scale,
                font * pad_scale,
                box["w"] * pad_scale * 0.92,
                box["h"] * pad_scale,
                info.get("recommended_letter_color") or "#2C2416",
            )
        fx = view["frog_x"] * width
        fy = view["frog_y"] * height
        frog_size = min(width, height) * 0.16
        if view["splash"] > 0:
            splash = self.sprites.get("fx/splash_strip") or self.sprites.get("splash")
            frames = int(canvases.get("fx_frames") or 5)
            frame = min(frames - 1, int((1.0 - view["splash"] / kids_arcade.FROG_SPLASH_SECONDS) * frames))
            if not _paint_strip_frame(
                ctx,
                splash,
                frame,
                frames,
                fx,
                fy,
                canvases.get("fx_frame_1x") or [256, 180],
                float(scales.get("splash", 0.65)) * fit,
            ):
                ctx.set_source_rgba(0.75, 0.9, 1.0, min(1.0, view["splash"] * 2))
                ctx.arc(fx, fy + frog_size * 0.35, frog_size * 0.45, 0, math.tau)
                ctx.stroke()
        pose = "hop" if self.game.hop_timer > 0 else "idle"
        frog = self.sprites.get(f"frog/frog_{pose}") or self.sprites.get("frog")
        if not (frog is not None and _paint_anchored(ctx, frog, frog_canvas, foot, fx, fy, frog_scale)):
            ctx.set_source_rgb(0.35, 0.72, 0.28)
            ctx.arc(fx, fy, frog_size * 0.42, 0, math.tau)
            ctx.fill()
            ctx.set_source_rgb(0.95, 0.95, 0.85)
            ctx.arc(fx - frog_size * 0.14, fy - frog_size * 0.16, frog_size * 0.1, 0, math.tau)
            ctx.fill()
            ctx.arc(fx + frog_size * 0.14, fy - frog_size * 0.16, frog_size * 0.1, 0, math.tau)
            ctx.fill()
            ctx.set_source_rgb(0.1, 0.1, 0.08)
            ctx.arc(fx - frog_size * 0.14, fy - frog_size * 0.16, frog_size * 0.045, 0, math.tau)
            ctx.fill()
            ctx.arc(fx + frog_size * 0.14, fy - frog_size * 0.16, frog_size * 0.045, 0, math.tau)
            ctx.fill()
        if view["celebrate"]:
            _draw_arcade_text(ctx, "You made it!", width / 2, height * 0.42, 42, width * 0.6, 52, "#2C2416")
        label = f"Ponds {view['score']}"
        ctx.set_source_rgb(*kids_arcade.WHACK_LETTER_INK)
        _select_arcade_font(ctx)
        ctx.set_font_size(28)
        extents = ctx.text_extents(label)
        ctx.move_to(24, 46)
        ctx.show_text(label)

    def _draw_tune(self, ctx, width, height):
        background = self.sprites.get("backgrounds/bg_stage") or self.sprites.get("background")
        if background is not None:
            _paint_sprite_cover(ctx, background, width, height)
        else:
            ctx.set_source_rgb(0.16, 0.14, 0.28)
            ctx.rectangle(0, 0, width, height)
            ctx.fill()
        if self.game is None:
            return
        view = kids_arcade.get_tune_state(self.game)
        meas = self.measurements or {}
        fit = min(width / 1280, height / 800)
        layout = (meas.get("suggested_layout_1280x800") or {})
        keys = view["keys"]
        count = max(1, len(keys))
        key_layout = (layout.get("keys") or {}).get(str(count)) or {
            "scale": 1.2 if count == 5 else (1.35 if count == 4 else 1.0),
            "gap": 34,
            "bottom": 700,
            "centre_x": 640,
        }
        scale = float(key_layout["scale"]) * fit
        canvas = meas.get("key_canvas_1x") or [256, 268]
        anchor = (meas.get("key_anchor_1x") or {}).get("bottom_centre") or [128, 224]
        body = meas.get("key_body_1x") or {"w": 168}
        gap = float(key_layout.get("gap", 34)) * fit
        key_w = float(body.get("w", 168)) * scale
        total = count * key_w + (count - 1) * gap
        left = float(key_layout.get("centre_x", 640)) * fit - total / 2
        bottom = float(key_layout.get("bottom", 700)) * fit
        colours = kids_arcade.TUNE_KEY_COLOURS
        key_meas = meas.get("keys") or {}
        for index, char in enumerate(keys):
            cx = left + index * (key_w + gap) + key_w / 2
            lit = bool(view["lit"] and view["lit"].upper() == char.upper())
            pressed = lit and view.get("pressed")
            if pressed and lit:
                state = "pressed_lit"
            elif pressed:
                state = "pressed"
            elif lit:
                state = "lit"
            else:
                state = "off"
            colour = colours[index % len(colours)]
            sprite = self.sprites.get(f"keys/key_{colour}_{state}")
            painted = sprite is not None and _paint_anchored(
                ctx, sprite, canvas, anchor, cx, bottom, scale
            )
            if not painted:
                key_h = key_w * 1.15
                top = bottom - key_h
                ctx.set_source_rgb(1.0, 0.84, 0.28) if lit else ctx.set_source_rgb(0.42, 0.36, 0.72)
                ctx.rectangle(cx - key_w / 2, top, key_w, key_h)
                ctx.fill()
            states = (key_meas.get(colour) or {}).get("states") or {}
            box = ((states.get(state) or states.get("off") or {}).get("letter_box") or {}).get("1x") or {
                "cx": 128,
                "cy": 144 if pressed else 124,
                "w": 148,
                "h": 104,
            }
            font = 0.84 * box["h"] * scale
            _draw_arcade_text(
                ctx,
                char,
                cx + (box["cx"] - anchor[0]) * scale,
                bottom + (box["cy"] - anchor[1]) * scale,
                font,
                box["w"] * scale * 0.90,
                box["h"] * scale,
                "#2C2416",
            )
        pip = layout.get("pip") or {"feet_x": 640, "feet_y": 444, "scale": 0.98}
        mood = view.get("mood") or "idle"
        bird = self.sprites.get(f"bird/bird_{mood}") or self.sprites.get("bird/bird_idle")
        if bird is not None:
            _paint_anchored(
                ctx,
                bird,
                meas.get("bird_canvas_1x") or [440, 420],
                (meas.get("bird_anchor_1x") or {}).get("feet_centre") or [220, 392],
                float(pip["feet_x"]) * fit,
                float(pip["feet_y"]) * fit,
                float(pip.get("scale", 0.98)) * fit,
            )
        prompt = "Watch" if view["phase"] == "show" else "Your turn"
        _draw_arcade_text(ctx, prompt, width / 2, height * 0.08, 32, width * 0.4, 40, "#2C2416")
        label = f"Tune {view['length']}"
        ctx.set_source_rgb(*kids_arcade.WHACK_LETTER_INK)
        _select_arcade_font(ctx)
        ctx.set_font_size(28)
        extents = ctx.text_extents(label)
        ctx.move_to(width - extents.width - 20, 46)
        ctx.show_text(label)

    def _draw_rockets(self, ctx, width, height):
        background = self.sprites.get("backgrounds/bg_dusk_town") or self.sprites.get("background")
        if background is not None:
            _paint_sprite_cover(ctx, background, width, height)
        else:
            ctx.set_source_rgb(0.10, 0.14, 0.28)
            ctx.rectangle(0, 0, width, height)
            ctx.fill()
            ctx.set_source_rgb(0.28, 0.46, 0.30)
            ctx.rectangle(0, height * 0.90, width, height * 0.10)
            ctx.fill()
        if self.game is None:
            return
        view = kids_arcade.get_rockets_state(self.game)
        meas = self.measurements or {}
        fit = min(width / 1280, height / 800)
        capsule_scale = 0.88 * fit
        sprites = meas.get("sprites") or {}
        nine = meas.get("nine_slice") or {}
        font_size = 49 * capsule_scale
        target = next((item for item in view["words"] if item.get("targeted")), None)
        aim_x = (target["x"] * width) if target else width / 2
        aim_y = (target["y"] * height) if target else height * 0.3
        launch_x = 640 * fit
        launch_y = 756 * fit
        pivot_x = 640 * fit
        pivot_y = 718 * fit
        angle = math.atan2(aim_x - pivot_x, -(aim_y - pivot_y))
        turret = self.sprites.get("launcher/launcher_turret")
        turret_info = sprites.get("launcher_turret") or {}
        if turret is not None:
            _paint_rotated(
                ctx,
                turret,
                turret_info.get("size_1x") or [128, 128],
                turret_info.get("pivot_1x") or [64, 86],
                pivot_x,
                pivot_y,
                0.88 * fit,
                angle,
            )
        base = self.sprites.get("launcher/launcher_base")
        base_info = sprites.get("launcher_base") or {}
        if base is not None:
            _paint_anchored(
                ctx,
                base,
                base_info.get("size_1x") or [200, 120],
                base_info.get("anchor_1x") or [100, 98],
                launch_x,
                launch_y,
                0.88 * fit,
            )
        elif not _paint_sprite(ctx, self.sprites.get("rocket"), width / 2, height * 0.93, 56):
            ctx.set_source_rgb(0.90, 0.32, 0.28)
            ctx.move_to(width / 2, height * 0.88)
            ctx.line_to(width / 2 - 16, height * 0.96)
            ctx.line_to(width / 2 + 16, height * 0.96)
            ctx.close_path()
            ctx.fill()
        bursts = []
        for item in view["words"]:
            x = item["x"] * width
            y = item["y"] * height
            word = "".join(item["letters"])
            if not item["hit"] or item.get("flight", 1) < 1:
                self._draw_rocket_word(ctx, item, x, y, capsule_scale, font_size, meas)
            if item["hit"]:
                flight = item.get("flight", 1.0)
                if flight < 1.0:
                    rocket_x = pivot_x + (x - pivot_x) * flight
                    rocket_y = pivot_y + (y - pivot_y) * flight
                    rocket_angle = math.atan2(x - pivot_x, -(y - pivot_y))
                    rocket = self.sprites.get("rocket/rocket") or self.sprites.get("rocket")
                    rocket_info = sprites.get("rocket") or {}
                    if not _paint_rotated(
                        ctx,
                        rocket,
                        rocket_info.get("size_1x") or [128, 160],
                        rocket_info.get("anchor_1x") or [64, 80],
                        rocket_x,
                        rocket_y,
                        0.78 * fit,
                        rocket_angle,
                    ):
                        ctx.set_source_rgb(0.95, 0.35, 0.28)
                        ctx.move_to(rocket_x, rocket_y - 16)
                        ctx.line_to(rocket_x - 10, rocket_y + 14)
                        ctx.line_to(rocket_x + 10, rocket_y + 14)
                        ctx.close_path()
                        ctx.fill()
                else:
                    bursts.append(item)
        burst_info = sprites.get("confetti_burst_strip") or {}
        burst = self.sprites.get("fx/confetti_burst_strip") or self.sprites.get("burst")
        frames = int(burst_info.get("frames") or 6)
        for item in bursts:
            x = item["x"] * width
            y = item["y"] * height
            elapsed = kids_arcade.ROCKET_HIT_SECONDS - item.get("hit_timer", 0)
            flight_time = kids_arcade.ROCKET_HIT_SECONDS * kids_arcade.ROCKET_FLIGHT
            burst_progress = 0.0
            if kids_arcade.ROCKET_HIT_SECONDS > flight_time:
                burst_progress = max(0.0, (elapsed - flight_time) / (kids_arcade.ROCKET_HIT_SECONDS - flight_time))
            frame = min(frames - 1, int(burst_progress * frames))
            if not _paint_strip_frame(
                ctx,
                burst,
                frame,
                frames,
                x,
                y,
                burst_info.get("frame_size_1x") or [256, 256],
                fit,
            ):
                ctx.set_source_rgba(1, 0.85, 0.3, 0.9)
                ctx.arc(x, y, 22, 0, math.tau)
                ctx.fill()
        label = f"Rockets {view['score']}   Level {view['tier'] + 1}"
        ctx.set_source_rgb(1, 1, 1)
        _select_arcade_font(ctx)
        ctx.set_font_size(28)
        extents = ctx.text_extents(label)
        ctx.move_to(width - extents.width - 20, 46)
        ctx.show_text(label)

    def _draw_rocket_word(self, ctx, item, x, y, scale, font_size, meas):
        word = "".join(item["letters"])
        capsules = meas.get("capsules") or {}
        nine = meas.get("nine_slice") or {}
        if len(word) <= 3:
            info = capsules.get("short") or {}
            name = "capsules/capsule_short"
        elif len(word) <= 5:
            info = capsules.get("medium") or {}
            name = "capsules/capsule_medium"
        else:
            info = None
            name = None
        sprite = self.sprites.get(name) if name else None
        if sprite is not None and info:
            box = info.get("word_box_1x") or {"cx": 130, "cy": 146, "w": 172, "h": 60}
            anchor = info.get("anchor_1x") or [box["cx"], box["cy"]]
            _paint_anchored(ctx, sprite, info.get("canvas_1x") or [260, 200], anchor, x, y, scale)
            box_cx = x + (box["cx"] - anchor[0]) * scale
            box_cy = y + (box["cy"] - anchor[1]) * scale
            box_w = box["w"] * scale
            box_h = box["h"] * scale
        else:
            left = self.sprites.get("capsules/slice_left")
            mid = self.sprites.get("capsules/slice_mid")
            right = self.sprites.get("capsules/slice_right")
            chute = self.sprites.get("capsules/parachute_top")
            _select_arcade_font(ctx)
            ctx.set_font_size(font_size)
            text_w = ctx.text_extents(word).width
            pad = float(nine.get("horizontal_padding_each_side_1x") or 32)
            total_w = max(160, text_w / max(scale, 0.01) + pad * 2)
            body_h = float((nine.get("slice_mid") or {}).get("size_1x", [32, 104])[1])
            box_y = float(nine.get("word_box_y_1x") or 21)
            box_h = float(nine.get("word_box_h_1x") or 62)
            top = y - (box_y + box_h / 2) * scale
            left_w = float((nine.get("slice_left") or {}).get("size_1x", [48, 104])[0])
            if left is not None and mid is not None and right is not None:
                _paint_stretched(ctx, left, [left_w, body_h], x - total_w * scale / 2, top, left_w * scale, body_h * scale)
                mid_w = total_w - left_w * 2
                _paint_stretched(
                    ctx,
                    mid,
                    (nine.get("slice_mid") or {}).get("size_1x") or [32, 104],
                    x - total_w * scale / 2 + left_w * scale,
                    top,
                    mid_w * scale,
                    body_h * scale,
                )
                _paint_stretched(
                    ctx,
                    right,
                    [left_w, body_h],
                    x + total_w * scale / 2 - left_w * scale,
                    top,
                    left_w * scale,
                    body_h * scale,
                )
                if chute is not None:
                    chute_size = (nine.get("parachute_top") or {}).get("size_1x") or [180, 104]
                    _paint_anchored(
                        ctx,
                        chute,
                        chute_size,
                        (nine.get("parachute_top") or {}).get("attach_anchor_1x") or [90, 104],
                        x,
                        top + 10 * scale,
                        scale,
                    )
            else:
                ctx.set_source_rgba(0.08, 0.10, 0.18, 0.72)
                ctx.rectangle(x - text_w / 2 - 10, y - 28, text_w + 20, 42)
                ctx.fill()
            box_cx, box_cy = x, y
            box_w = (total_w - pad * 2) * scale
            box_h = box_h * scale
        typed = item["typed"]
        letters = item["letters"]
        shown = "".join(letters)
        if typed <= 0 or typed >= len(letters):
            _draw_arcade_text(ctx, shown, box_cx, box_cy, font_size, box_w * 0.96, box_h, "#2C2416")
            return
        _select_arcade_font(ctx)
        size = font_size
        ctx.set_font_size(size)
        full = ctx.text_extents(shown)
        if full.width > box_w * 0.96 and full.width > 0:
            size *= (box_w * 0.96) / full.width
            ctx.set_font_size(size)
            full = ctx.text_extents(shown)
        left = box_cx - full.width / 2 - full.x_bearing
        baseline = box_cy - full.y_bearing - full.height / 2
        prefix = "".join(letters[:typed])
        tail = "".join(letters[typed:])
        ctx.set_source_rgb(*kids_arcade.WHACK_LETTER_INK)
        ctx.move_to(left, baseline)
        ctx.show_text(prefix)
        ctx.set_source_rgb(0.62, 0.54, 0.40)
        ctx.show_text(tail)


class KidsWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Kids Keyboard")
        load_css()
        self.add_css_class("kids")
        self.add_css_class("loading")
        self.set_decorated(False)
        self.set_default_size(1280, 800)

        # Load profiles
        self.profiles, self.active_profile_index = kids_profiles.load_profiles()
        self.active_profile = kids_profiles.get_active_profile(
            self.profiles, self.active_profile_index
        )

        self.mode = "loading"
        self.lesson = None
        self.practice = None
        self.practice_available = False
        self.chord = ExitChord()
        self.speaker = Speaker(on_letters_ready=self._letters_ready)
        self.down_names = {}
        self.allow_close = False
        self.is_window_active = False
        self.suppressed_keys = set()
        self.exit_timer = 0
        self.ring_timer = 0
        self._ring_started = 0
        self.advance_timer = 0
        self.hearing_word = False
        self.waiting_voice = False
        self.preparing_word = False
        self._word_loading = False
        self._space_replay = False
        self._word_pulse = 0
        self._word_serial = 0
        self._hint_timer = 0
        self._hint_pending = False
        self._login_hint_timer = 0
        self._login_hint_pending = False
        self._auto_spoken = -1
        self._landed_voice = None
        self.ignored_down = set()
        self.shortcuts_inhibited = False
        self.inhibit_supported = False
        self._inhibit_checked = False
        self.idle_cookie = 0

        self.selected_theme_index = 0
        self.theme_cards = []
        self.profile_rows = []
        self.celebration_timer = 0
        self._pending_unlock = None
        self._induction_pending = False
        self.selected_mode = 1  # 0=infant, 1=toddler, 2=arcade
        try:
            self.selected_difficulty = kids_profiles.DIFFICULTIES.index(
                self.active_profile.difficulty
            )
        except (ValueError, AttributeError):
            self.selected_difficulty = 0
        self.home_focus = "mode"  # "mode" or "difficulty"
        self.difficulty_tiles = []
        self.display_letters = []  # Cased letters for current word
        self.display_rng = random.Random()
        self.practice_rng = random.Random()
        self._word_mistakes = 0
        self._word_started_at = None

        self.stack = Gtk.Stack()
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self.stack.add_named(self._loading_page(), "loading")
        self.stack.add_named(self._theme_picker_page(), "theme_picker")
        self.stack.add_named(self._home_page(), "home")
        self.stack.add_named(self._infant_page(), "infant")
        self.stack.add_named(self._toddler_page(), "toddler")
        self.stack.add_named(self._arcade_page(), "arcade")
        self.stack.add_named(self._letter_invaders_page(), "letter_invaders")
        self.stack.add_named(self._whack_page(), "whack_a_mole")
        self.stack.add_named(self._mini_arcade_page("balloon_pop"), "balloon_pop")
        self.stack.add_named(self._mini_arcade_page("letter_fishing"), "letter_fishing")
        self.stack.add_named(self._mini_arcade_page("frog_hop"), "frog_hop")
        self.stack.add_named(self._mini_arcade_page("copy_the_tune"), "copy_the_tune")
        self.stack.add_named(self._mini_arcade_page("word_rockets"), "word_rockets")
        self.stack.add_named(self._password_page(), "password")
        self.stack.add_named(self._settings_page(), "settings")
        self.stack.set_visible_child_name("loading")

        self.back = Gtk.Button(label="Modes")
        self.back.add_css_class("back")
        self.back.set_halign(Gtk.Align.START)
        self.back.set_valign(Gtk.Align.START)
        self.back.set_margin_start(16)
        self.back.set_margin_top(14)
        self.back.set_visible(False)
        self.back.connect("clicked", lambda *_args: self._on_back_clicked())

        self.watermark = Gtk.Label(label=WATERMARK)
        self.watermark.set_justify(Gtk.Justification.RIGHT)
        self.watermark.set_xalign(1)
        self.watermark.set_can_target(False)
        self.hold_ring = HoldRing()
        self.hold_ring.set_valign(Gtk.Align.CENTER)
        self.mark_box = Gtk.Box(spacing=10)
        self.mark_box.add_css_class("watermark-wrap")
        self.mark_box.set_halign(Gtk.Align.END)
        self.mark_box.set_valign(Gtk.Align.END)
        self.mark_box.set_margin_end(16)
        self.mark_box.set_margin_bottom(16)
        self.mark_box.set_can_target(False)
        self.mark_box.append(self.hold_ring)
        self.mark_box.append(self.watermark)

        overlay = Gtk.Overlay()
        overlay.set_child(self.stack)
        overlay.add_overlay(self.back)
        overlay.add_overlay(self.mark_box)
        self.set_child(overlay)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.on_key_pressed)
        keys.connect("key-released", self.on_key_released)
        self.add_controller(keys)

        self.connect("map", self._on_map)
        self.connect("unmap", self._on_unmap)
        self.connect("notify::is-active", self._on_active)
        self.connect("close-request", self.on_close_request)
        self._start_arcade_sounds()
        self._refresh_practice_offer()

    def _centered(self, spacing):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
        box.set_halign(Gtk.Align.CENTER)
        box.set_valign(Gtk.Align.CENTER)
        box.set_hexpand(True)
        box.set_vexpand(True)
        return box

    def _home_picture(self, path, width, height):
        picture = Gtk.Picture()
        if path:
            picture.set_filename(path)
        picture.set_can_shrink(True)
        picture.set_can_target(False)
        picture.set_size_request(width, height)
        picture.set_halign(Gtk.Align.CENTER)
        picture.set_valign(Gtk.Align.CENTER)
        picture.set_vexpand(True)
        if hasattr(Gtk, "ContentFit"):
            picture.set_content_fit(Gtk.ContentFit.CONTAIN)
        return picture

    def _mode_button(
        self,
        title,
        subtitle,
        css_class,
        handler,
        picture_path=None,
        picture_size=(160, 160),
        horizontal=False,
        wrap_subtitle=False,
    ):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.add_css_class("mode-key")
        box.add_css_class(css_class)
        face = Gtk.Box(
            orientation=(
                Gtk.Orientation.HORIZONTAL if horizontal else Gtk.Orientation.VERTICAL
            ),
            spacing=12 if horizontal else 6,
        )
        face.add_css_class("mode-face")
        face.set_hexpand(True)
        face.set_vexpand(True)
        face.set_halign(Gtk.Align.FILL)
        face.set_valign(Gtk.Align.FILL)
        heading = Gtk.Label(label=title)
        heading.add_css_class("mode-title")
        heading.set_halign(Gtk.Align.CENTER if not horizontal else Gtk.Align.START)
        heading.set_xalign(0.5 if not horizontal else 0)
        detail = Gtk.Label(label=subtitle)
        detail.add_css_class("mode-sub")
        detail.set_halign(Gtk.Align.CENTER if not horizontal else Gtk.Align.START)
        detail.set_xalign(0.5 if not horizontal else 0)
        if wrap_subtitle:
            detail.set_wrap(True)
            detail.set_justify(Gtk.Justification.LEFT)
            detail.set_max_width_chars(14)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        text.set_valign(Gtk.Align.CENTER)
        text.set_hexpand(horizontal)
        text.append(heading)
        text.append(detail)
        if picture_path:
            picture = self._home_picture(picture_path, *picture_size)
            if horizontal:
                picture.set_vexpand(False)
                face.append(picture)
                face.append(text)
            else:
                face.append(text)
                face.append(picture)
        else:
            face.append(text)
        box.append(face)
        button = Gtk.Button()
        button.set_child(box)
        button.add_css_class("mode")
        button.add_css_class(css_class)
        button.set_hexpand(False)
        button.set_vexpand(True)
        button.connect("clicked", handler)
        return button

    def _loading_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        page.add_css_class("loading-page")
        page.set_hexpand(True)
        page.set_vexpand(True)
        center = self._centered(12)
        name = Gtk.Label(label="Kids Keyboard")
        name.add_css_class("loading-title")
        voice = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        voice.add_css_class("voice-note")
        voice.set_halign(Gtk.Align.CENTER)
        mark = Gtk.Label(label="Grok Voice")
        mark.add_css_class("grok-mark")
        message = Gtk.Label(label="Loading Grok generated voice files.")
        message.add_css_class("grok-loading")
        message.set_justify(Gtk.Justification.CENTER)
        self.loading_bar = LoadBar()
        self.loading_bar.set_size_request(160, 3)
        voice.append(mark)
        voice.append(message)
        voice.append(self.loading_bar)
        center.append(AppMark(200))
        center.append(name)
        center.append(voice)
        self._loading_pulse = GLib.timeout_add(40, self._pulse_loading)
        page.append(center)
        self.loading_mark = mark
        self.loading_message = message
        return page

    def _pulse_loading(self):
        if self.mode != "loading":
            self._loading_pulse = 0
            return False
        self.loading_bar.advance()
        return True

    def _stop_loading_pulse(self):
        if self._loading_pulse:
            GLib.source_remove(self._loading_pulse)
            self._loading_pulse = 0

    def _letters_ready(self):
        """Leave the loading page once the letter and number clips are in memory."""
        self._stop_loading_pulse()
        if self.mode == "loading":
            # Check if theme picker is needed
            if kids_profiles.needs_theme_picker(self.active_profile):
                self.show_theme_picker()
            else:
                self.show_home()

    def _theme_picker_page(self):
        """Theme picker with 4 big cards showing sample.png for each theme."""
        page = self._centered(32)
        title = Gtk.Label(label="Pick your theme!")
        title.add_css_class("theme-picker-title")
        
        cards_box = Gtk.Box(spacing=16)
        cards_box.set_halign(Gtk.Align.CENTER)
        
        self.theme_cards = []
        for index, theme in enumerate(kids_profiles.THEMES):
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            card.add_css_class("theme-card")
            
            # Picture
            picture = Gtk.Picture()
            sample_path = theme_sample_path(theme)
            if sample_path:
                picture.set_filename(sample_path)
                picture.set_size_request(170, 170)
                picture.set_can_shrink(True)
            
            # Label
            label = Gtk.Label(label=theme)
            label.add_css_class("theme-card-label")
            
            card.append(picture)
            card.append(label)
            
            # Add click handler
            gesture = Gtk.GestureClick()
            gesture.connect("released", lambda g, n, x, y, i=index: self._select_theme_card(i))
            card.add_controller(gesture)
            
            cards_box.append(card)
            self.theme_cards.append(card)
        
        page.append(title)
        page.append(cards_box)
        self._update_theme_selection()
        return page

    def _select_theme_card(self, index):
        """Select a theme card by clicking."""
        self.selected_theme_index = index
        self._update_theme_selection()
    
    def _update_theme_selection(self):
        """Update visual selection of theme cards."""
        for index, card in enumerate(self.theme_cards):
            if index == self.selected_theme_index:
                card.add_css_class("selected")
            else:
                card.remove_css_class("selected")

    def show_theme_picker(self):
        """Show theme picker screen."""
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self.mode = "theme_picker"
        self.selected_theme_index = 0
        self._update_theme_selection()
        self.back.set_visible(False)
        self.stack.set_visible_child_name("theme_picker")

    def _pick_theme(self):
        """Save selected theme and continue."""
        theme = kids_profiles.THEMES[self.selected_theme_index]
        self.active_profile.theme = theme
        kids_profiles.save_profiles(self.profiles, self.active_profile_index)
        self.show_home()

    def _show_word_loading(self, serial):
        """Dim the word and show its bar while missing clips are fetched."""
        if serial != self._word_serial or self.mode != "toddler":
            return
        self._word_loading = True
        self._render_toddler()
        self._start_word_bar()

    def _hide_word_loading(self):
        """Clear the bar once this word's clips are ready."""
        if not self._word_loading:
            return
        self._word_loading = False
        self._stop_word_bar()
        if self.mode == "toddler" and self.lesson is not None:
            self._render_toddler()

    def _start_word_bar(self):
        self.word_bar.set_visible(True)
        if not self._word_pulse:
            self._word_pulse = GLib.timeout_add(40, self._pulse_word_bar)

    def _pulse_word_bar(self):
        if not self._word_loading or self.mode != "toddler":
            self._word_pulse = 0
            return False
        self.word_bar.advance()
        return True

    def _stop_word_bar(self):
        if self._word_pulse:
            GLib.source_remove(self._word_pulse)
            self._word_pulse = 0
        if getattr(self, "word_bar", None) is not None:
            self.word_bar.set_visible(False)

    def _clear_loading_chrome(self):
        self.remove_css_class("loading")

    def _home_page(self):
        # Match the 1280x800 mockup: header at y 28, cards from y 152 to 760.
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        page.set_hexpand(True)
        page.set_vexpand(True)
        page.set_halign(Gtk.Align.FILL)
        page.set_valign(Gtk.Align.FILL)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=22)
        header.add_css_class("home-header")
        header.set_halign(Gtk.Align.CENTER)
        header.set_valign(Gtk.Align.CENTER)
        header.set_margin_top(28)
        header.set_size_request(-1, 96)
        header.append(AppMark(88))
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        titles.set_valign(Gtk.Align.CENTER)
        title = Gtk.Label(label="Kids Keyboard")
        title.add_css_class("home-title")
        title.set_halign(Gtk.Align.START)
        title.set_xalign(0)
        subtitle = Gtk.Label(label=random.choice(SLOGANS))
        subtitle.add_css_class("home-sub")
        subtitle.set_halign(Gtk.Align.START)
        subtitle.set_xalign(0)
        titles.append(title)
        titles.append(subtitle)
        header.append(titles)

        buttons = Gtk.Box(spacing=24)
        buttons.add_css_class("home-modes")
        self.home_mode_buttons = buttons
        buttons.set_halign(Gtk.Align.CENTER)
        buttons.set_margin_start(48)
        buttons.set_margin_end(48)
        buttons.set_margin_top(28)
        buttons.set_margin_bottom(40)
        buttons.set_vexpand(True)

        self.infant_button_box = self._mode_button(
            "Infant",
            "Hear the letters",
            "infant-mode",
            lambda *_args: self.show_infant(),
            picture_path=home_icon_path("icon_infant"),
            picture_size=(168, 162),
        )
        self.infant_button_box.set_size_request(272, 608)
        self.infant_button_box.set_hexpand(False)
        buttons.append(self.infant_button_box)

        # Toddler is a container: the mode button and the difficulty tiles are siblings.
        toddler_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        toddler_group.add_css_class("toddler-group")
        toddler_group.set_size_request(552, 608)
        self.toddler_group = toddler_group
        face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        face.add_css_class("mode-face")
        face.set_hexpand(True)
        face.set_vexpand(True)
        toddler_group.set_hexpand(False)
        toddler_group.set_halign(Gtk.Align.CENTER)

        toddler_face = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        toddler_face.set_vexpand(True)
        toddler_title = Gtk.Label(label="Toddler")
        toddler_title.add_css_class("mode-title")
        toddler_sub = Gtk.Label(label="Spell a word")
        toddler_sub.add_css_class("mode-sub")
        toddler_face.append(toddler_title)
        toddler_face.append(toddler_sub)
        toddler_face.append(
            self._home_picture(word_picture_path("cat", "simple"), 220, 220)
        )
        self.toddler_button_box = Gtk.Button()
        self.toddler_button_box.set_child(toddler_face)
        self.toddler_button_box.add_css_class("mode")
        self.toddler_button_box.set_vexpand(True)
        self.toddler_button_box.connect("clicked", lambda *_args: self.show_toddler())
        face.append(self.toddler_button_box)

        difficulty_strip = Gtk.Box(spacing=18)
        difficulty_strip.add_css_class("difficulty-strip")
        difficulty_strip.set_halign(Gtk.Align.CENTER)
        difficulty_strip.set_margin_bottom(12)

        self.difficulty_tiles = []
        difficulty_examples = [("CAT", "Beginner", "Matches your keyboard"),
                               ("cat", "Medium", "Lowercase letters"),
                               ("CaT", "Advanced", "Mixed case")]

        for idx, (example, caption, note) in enumerate(difficulty_examples):
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            tile.add_css_class("difficulty-tile")
            tile.set_size_request(156, 150)
            tile.set_halign(Gtk.Align.CENTER)
            tile.set_valign(Gtk.Align.CENTER)

            label = Gtk.Label(label=example)
            label.add_css_class("difficulty-label")

            caption_label = Gtk.Label(label=caption)
            caption_label.add_css_class("difficulty-caption")

            note_label = Gtk.Label(label=note)
            note_label.add_css_class("difficulty-note")
            note_label.set_wrap(True)
            note_label.set_justify(Gtk.Justification.CENTER)
            note_label.set_max_width_chars(12)
            note_label.set_wrap_mode(Gtk.WrapMode.WORD)

            tile.append(label)
            tile.append(caption_label)
            tile.append(note_label)

            gesture = Gtk.GestureClick()
            gesture.connect("released", lambda g, n, x, y, i=idx: self._select_difficulty(i))
            tile.add_controller(gesture)

            difficulty_strip.append(tile)
            self.difficulty_tiles.append(tile)

        face.append(difficulty_strip)
        toddler_group.append(face)
        buttons.append(toddler_group)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        right.set_size_request(312, 608)
        right.set_hexpand(False)
        right.set_vexpand(True)
        self.home_right_column = right

        self.arcade_button_box = self._mode_button(
            "Arcade",
            "Letter games",
            "arcade-mode",
            lambda *_args: self.show_arcade(),
            picture_path=home_icon_path("icon_arcade"),
            picture_size=(220, 112),
        )
        self.arcade_button_box.set_size_request(312, 376)
        self.arcade_button_box.set_vexpand(True)
        right.append(self.arcade_button_box)

        self.password_button_box = self._mode_button(
            "Login",
            "Student ID and\npassword",
            "password-mode",
            lambda *_args: self.show_password_practice(),
            picture_path=home_icon_path("icon_login"),
            picture_size=(113, 84),
            horizontal=True,
            wrap_subtitle=True,
        )
        self.password_button_box.set_size_request(312, 212)
        self.password_button_box.set_vexpand(False)
        self.password_button_box.set_visible(False)
        right.append(self.password_button_box)
        buttons.append(right)

        page.append(header)
        page.append(buttons)

        self._update_home_selection()
        return page
    
    def _select_difficulty(self, index):
        """Select a difficulty level by clicking."""
        self.selected_difficulty = index
        self.selected_mode = 1  # Toddler
        self.home_focus = "difficulty"
        self._update_home_selection()
    
    def _update_home_selection(self):
        """Update visual selection on home screen."""
        # Update difficulty tiles - selected always shows, focused adds emphasis
        for i, tile in enumerate(self.difficulty_tiles):
            # Selected state (always visible for current difficulty)
            if i == self.selected_difficulty:
                tile.add_css_class("selected")
            else:
                tile.remove_css_class("selected")
            
            # Focus state (additional highlight when navigating in strip)
            if i == self.selected_difficulty and self.home_focus == "difficulty":
                tile.add_css_class("focused")
            else:
                tile.remove_css_class("focused")
        
        # Store selected difficulty in profile when changed
        if hasattr(self, 'active_profile'):
            difficulty = kids_profiles.DIFFICULTIES[self.selected_difficulty]
            if self.active_profile.difficulty != difficulty:
                kids_profiles.set_difficulty(self.profiles, self.active_profile_index, difficulty)
                kids_profiles.save_profiles(self.profiles, self.active_profile_index)

    def _infant_page(self):
        self.infant_page_box = self._centered(6)
        self.infant_page_box.set_margin_bottom(70)
        self.giant_key = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.giant_key.add_css_class("giant-key")
        self.giant_key.set_halign(Gtk.Align.CENTER)
        face = Gtk.Box()
        face.add_css_class("key-face")
        face.set_hexpand(True)
        face.set_vexpand(True)
        face.set_halign(Gtk.Align.FILL)
        face.set_valign(Gtk.Align.FILL)
        self.letter = Gtk.Label(label="")
        self.letter.add_css_class("infant-letter")
        self.letter.set_hexpand(True)
        self.letter.set_halign(Gtk.Align.FILL)
        self.letter.set_valign(Gtk.Align.CENTER)
        self.letter.set_xalign(0.5)
        face.append(self.letter)
        self.giant_key.append(face)
        self.letter_name = Gtk.Label(label="Press any key")
        self.letter_name.add_css_class("infant-name")
        self.letter_name.add_css_class("idle")
        self.infant_page_box.append(self.giant_key)
        self.infant_page_box.append(self.letter_name)
        return self.infant_page_box

    def _toddler_page(self):
        self.toddler_page_box = self._centered(6)
        self.toddler_page_box.set_margin_bottom(70)
        
        # Star count at top
        self.star_count = Gtk.Label(label="⭐ 0")
        self.star_count.add_css_class("star-count")
        self.star_count.set_halign(Gtk.Align.END)
        self.star_count.set_margin_end(16)
        self.star_count.set_margin_top(16)
        
        self.prompt = Gtk.Label(label="Your turn")
        self.prompt.add_css_class("toddler-prompt")
        self.word_picture = Gtk.Picture()
        # Scale picture to fit window height with proper margins
        self.word_picture.set_size_request(120, 120)
        self.word_picture.set_can_shrink(True)
        self.word_picture.set_halign(Gtk.Align.CENTER)
        self.word_picture.set_valign(Gtk.Align.CENTER)
        self.word_picture.set_can_target(False)
        self.word_picture.set_visible(False)
        self.letter_row = Gtk.Box(spacing=18)
        self.letter_row.set_halign(Gtk.Align.CENTER)
        self.letter_row.set_valign(Gtk.Align.CENTER)
        self.word_bar = LoadBar(tone="warm")
        self.word_bar.set_size_request(280, 10)
        self.word_bar.set_visible(False)
        self.hint_key = HintKeyboard()
        
        # Celebration overlay
        self.celebration = Gtk.Label(label="")
        self.celebration.add_css_class("praise")
        self.celebration.set_visible(False)
        self.celebration.set_wrap(True)
        self.celebration.set_justify(Gtk.Justification.CENTER)
        self.rank_celebration = Gtk.Label(label="")
        self.rank_celebration.add_css_class("rank-praise")
        self.rank_celebration.set_visible(False)
        self.rank_celebration.set_wrap(True)
        self.rank_celebration.set_justify(Gtk.Justification.CENTER)
        
        self.toddler_page_box.append(self.star_count)
        self.toddler_page_box.append(self.prompt)
        self.toddler_page_box.append(self.word_picture)
        self.toddler_page_box.append(self.letter_row)
        self.toddler_page_box.append(self.word_bar)
        self.toddler_page_box.append(self.rank_celebration)
        self.toddler_page_box.append(self.hint_key)
        self.toddler_page_box.append(self.celebration)
        return self.toddler_page_box
    
    def _arcade_page(self):
        """Arcade gallery. One shared highlight, and a click starts that game."""
        page = self._centered(6)
        page.set_margin_bottom(70)

        title = Gtk.Label(label="Arcade Games")
        title.add_css_class("arcade-title")
        page.append(title)

        self.arcade_tiles = []
        self.arcade_selected = 0
        gallery = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        gallery.set_halign(Gtk.Align.CENTER)
        row = None
        for index, game in enumerate(kids_arcade.ARCADE_GAMES):
            if index % 4 == 0:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
                row.set_halign(Gtk.Align.CENTER)
                gallery.append(row)
            tile = self._arcade_tile(index, game)
            self.arcade_tiles.append(tile)
            row.append(tile)
        self.letter_invaders_tile = self.arcade_tiles[0] if self.arcade_tiles else None
        self.arcade_games_box = gallery
        page.append(gallery)
        self._update_arcade_selection()
        return page

    def _arcade_tile(self, index, game):
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        tile.add_css_class("arcade-game-tile")
        compact = len(kids_arcade.ARCADE_GAMES) > 4
        if compact:
            tile.add_css_class("compact")
        tile.set_size_request(248 if compact else 280, 214 if compact else 260)
        tile.set_hexpand(False)
        tile.set_vexpand(False)

        visual = Gtk.Box()
        visual.add_css_class("arcade-game-visual")
        visual.set_vexpand(True)
        icon_w, icon_h = (196, 100) if compact else (220, 112)
        icon_path = kids_arcade.arcade_sprite_path(game["id"], "icon")
        if icon_path is not None:
            icon = _arcade_icon(icon_path, icon_w, icon_h)
        else:
            icon = Gtk.Label(label=game["icon"])
            icon.add_css_class("arcade-game-icon")
            icon.set_size_request(icon_w, icon_h)
        visual.append(icon)
        visual.set_size_request(icon_w, icon_h)

        title = Gtk.Label(label=game["title"])
        title.add_css_class("arcade-game-title")
        desc = Gtk.Label(label=game["blurb"])
        desc.add_css_class("arcade-game-desc")
        desc.set_wrap(True)
        desc.set_max_width_chars(22)
        desc.set_justify(Gtk.Justification.CENTER)
        desc.set_size_request(-1, 36 if compact else 44)
        tile.append(visual)
        tile.append(title)
        tile.append(desc)

        click = Gtk.GestureClick()
        click.connect("released", lambda *_args, i=index: self._activate_arcade_tile(i))
        tile.add_controller(click)
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_args, i=index: self._hover_arcade_tile(i))
        tile.add_controller(motion)
        return tile

    def _hover_arcade_tile(self, index):
        """Hover and the arrow keys share one selection."""
        if index < 0 or index >= len(self.arcade_tiles):
            return
        self.arcade_selected = index
        self._update_arcade_selection()

    def _activate_arcade_tile(self, index):
        """One click starts that game. No second confirmation."""
        self._hover_arcade_tile(index)
        self._launch_selected_arcade()

    def _move_arcade_selection(self, step):
        count = len(self.arcade_tiles)
        if count == 0:
            return
        self.arcade_selected = (self.arcade_selected + step) % count
        self._update_arcade_selection()

    def _update_arcade_selection(self):
        for index, tile in enumerate(self.arcade_tiles):
            if index == self.arcade_selected:
                tile.add_css_class("selected")
            else:
                tile.remove_css_class("selected")

    def _launch_selected_arcade(self):
        games = kids_arcade.ARCADE_GAMES
        if not games:
            return
        game_id = games[self.arcade_selected % len(games)]["id"]
        if game_id == "whack_a_mole":
            self.show_whack_a_mole()
        elif game_id == "balloon_pop":
            self.show_balloon_pop()
        elif game_id == "letter_fishing":
            self.show_letter_fishing()
        elif game_id == "frog_hop":
            self.show_frog_hop()
        elif game_id == "copy_the_tune":
            self.show_copy_the_tune()
        elif game_id == "word_rockets":
            self.show_word_rockets()
        else:
            self.show_letter_invaders()

    def _letter_invaders_page(self):
        """Letter Invaders game page."""
        self.letter_invaders_widget = LetterInvadersWidget(difficulty="beginner")
        return self.letter_invaders_widget

    def _whack_page(self):
        """Whack-a-Mole game page."""
        self.whack_widget = WhackAMoleWidget(difficulty="beginner")
        return self.whack_widget

    def _mini_arcade_page(self, game_id):
        widget = MiniArcadeWidget(game_id)
        setattr(self, f"{game_id}_widget", widget)
        return widget

    def _stop_arcade_games(self):
        for name in (
            "letter_invaders_widget",
            "whack_widget",
            "balloon_pop_widget",
            "letter_fishing_widget",
            "frog_hop_widget",
            "copy_the_tune_widget",
            "word_rockets_widget",
        ):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.stop()

    def _settings_column(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        page.add_css_class("settings-page")
        page.set_halign(Gtk.Align.CENTER)
        page.set_margin_top(8)
        page.set_margin_bottom(64)
        page.set_margin_start(24)
        page.set_margin_end(24)
        return page

    def _settings_scroll(self, page):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        scroll.set_child(page)
        return scroll

    def _settings_page(self):
        # Two parent tabs. Each one scrolls, so a short screen can still reach
        # every profile action and every secret field.
        shell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        shell.set_margin_top(52)
        tabs = Gtk.Box(spacing=12)
        tabs.set_halign(Gtk.Align.CENTER)
        self.profiles_tab_button = Gtk.Button(label="Profiles")
        self.profiles_tab_button.add_css_class("settings-tab")
        self.profiles_tab_button.connect("clicked", lambda *_: self.show_settings_tab("profiles"))
        self.settings_tab_button = Gtk.Button(label="Settings")
        self.settings_tab_button.add_css_class("settings-tab")
        self.settings_tab_button.connect("clicked", lambda *_: self.show_settings_tab("settings"))
        tabs.append(self.profiles_tab_button)
        tabs.append(self.settings_tab_button)

        profiles = self._settings_column()
        profiles_label = Gtk.Label(label="Profiles")
        profiles_label.add_css_class("settings-label")
        self.profiles_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.profiles_list.add_css_class("profile-list")
        profiles_list_scroll = Gtk.ScrolledWindow()
        profiles_list_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        profiles_list_scroll.set_max_content_height(360)
        profiles_list_scroll.set_propagate_natural_height(True)
        profiles_list_scroll.set_child(self.profiles_list)
        profiles_buttons = Gtk.Box(spacing=8)
        profiles_buttons.set_halign(Gtk.Align.CENTER)
        create_btn = Gtk.Button(label="Create Profile")
        create_btn.add_css_class("profile-button")
        create_btn.connect("clicked", self._create_profile_dialog)
        theme_btn = Gtk.Button(label="Change Theme")
        theme_btn.add_css_class("profile-button")
        theme_btn.connect("clicked", lambda *_: self.show_theme_picker())
        profiles_buttons.append(create_btn)
        profiles_buttons.append(theme_btn)
        profiles.append(profiles_label)
        profiles.append(profiles_list_scroll)
        profiles.append(profiles_buttons)

        secrets = self._settings_column()
        secrets.set_size_request(640, -1)
        secrets.set_hexpand(False)
        label = Gtk.Label(label="xAI API key")
        label.add_css_class("settings-label")
        self.key_entry = Gtk.PasswordEntry()
        self.key_entry.set_show_peek_icon(True)
        self.key_entry.set_size_request(640, -1)
        self.key_entry.set_hexpand(False)
        self.key_entry.set_halign(Gtk.Align.CENTER)
        self.key_note = Gtk.Label(label="")
        self.key_note.add_css_class("settings-note")
        self.key_note.set_wrap(True)
        self.key_note.set_width_chars(42)
        self.key_note.set_max_width_chars(42)
        self.key_note.set_size_request(640, -1)
        self.key_note.set_hexpand(False)
        self.key_note.set_halign(Gtk.Align.CENTER)
        self.key_note.set_justify(Gtk.Justification.CENTER)
        self.key_note.set_visible(False)
        save = Gtk.Button(label="Save key")
        save.add_css_class("settings-save")
        save.set_halign(Gtk.Align.CENTER)
        save.connect("clicked", self._save_key)

        username_label = Gtk.Label(label="Practice username")
        username_label.add_css_class("settings-label")
        username_label.set_margin_top(8)
        self.username_entry = Gtk.PasswordEntry()
        self.username_entry.set_show_peek_icon(True)
        self.username_entry.set_size_request(640, -1)
        self.username_entry.set_hexpand(False)
        self.username_entry.set_halign(Gtk.Align.CENTER)
        self.username_note = Gtk.Label(label="")
        self.username_note.add_css_class("settings-note")
        self.username_note.set_wrap(True)
        self.username_note.set_width_chars(48)
        self.username_note.set_max_width_chars(48)
        self.username_note.set_size_request(640, -1)
        self.username_note.set_hexpand(False)
        self.username_note.set_halign(Gtk.Align.CENTER)
        self.username_note.set_justify(Gtk.Justification.CENTER)
        username_buttons = Gtk.Box(spacing=8)
        username_buttons.set_halign(Gtk.Align.CENTER)
        save_username = Gtk.Button(label="Save username")
        save_username.add_css_class("settings-save")
        save_username.connect("clicked", self._save_practice_username)
        delete_username = Gtk.Button(label="Delete username")
        delete_username.add_css_class("profile-button")
        delete_username.connect("clicked", self._delete_practice_username)
        username_buttons.append(save_username)
        username_buttons.append(delete_username)

        password_label = Gtk.Label(label="Practice password")
        password_label.add_css_class("settings-label")
        password_label.set_margin_top(8)
        self.password_entry = Gtk.PasswordEntry()
        self.password_entry.set_show_peek_icon(True)
        self.password_entry.set_size_request(640, -1)
        self.password_entry.set_hexpand(False)
        self.password_entry.set_halign(Gtk.Align.CENTER)
        self.password_note = Gtk.Label(label="")
        self.password_note.add_css_class("settings-note")
        self.password_note.set_wrap(True)
        self.password_note.set_width_chars(48)
        self.password_note.set_max_width_chars(48)
        self.password_note.set_size_request(640, -1)
        self.password_note.set_hexpand(False)
        self.password_note.set_halign(Gtk.Align.CENTER)
        self.password_note.set_justify(Gtk.Justification.CENTER)
        password_buttons = Gtk.Box(spacing=8)
        password_buttons.set_halign(Gtk.Align.CENTER)
        save_password = Gtk.Button(label="Save password")
        save_password.add_css_class("settings-save")
        save_password.connect("clicked", self._save_practice_password)
        self.delete_password = Gtk.Button(label="Delete password")
        self.delete_password.add_css_class("profile-button")
        self.delete_password.connect("clicked", self._delete_practice_password)
        password_buttons.append(save_password)
        password_buttons.append(self.delete_password)
        secrets.append(label)
        secrets.append(self.key_entry)
        secrets.append(self.key_note)
        secrets.append(save)
        secrets.append(username_label)
        secrets.append(self.username_entry)
        secrets.append(self.username_note)
        secrets.append(username_buttons)
        secrets.append(password_label)
        secrets.append(self.password_entry)
        secrets.append(self.password_note)
        secrets.append(password_buttons)

        self.profiles_scroll = self._settings_scroll(profiles)
        # Keep the Settings column near 640 px. A long note otherwise stretches
        # the fields across the whole window.
        secrets_clamp = Gtk.ScrolledWindow()
        secrets_clamp.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.NEVER)
        secrets_clamp.set_max_content_width(640)
        secrets_clamp.set_propagate_natural_width(True)
        secrets_clamp.set_halign(Gtk.Align.CENTER)
        secrets_clamp.set_child(secrets)
        self.settings_scroll = self._settings_scroll(secrets_clamp)
        self.settings_tabs = Gtk.Stack()
        self.settings_tabs.set_hexpand(True)
        self.settings_tabs.set_vexpand(True)
        self.settings_tabs.set_transition_type(Gtk.StackTransitionType.NONE)
        self.settings_tabs.add_named(self.profiles_scroll, "profiles")
        self.settings_tabs.add_named(self.settings_scroll, "settings")
        shell.append(tabs)
        shell.append(self.settings_tabs)
        self.show_settings_tab("profiles")
        return shell

    def _password_page(self):
        page = self._centered(10)
        page.set_margin_bottom(70)
        self.password_prompt = Gtk.Label(label="Type the keys")
        self.password_prompt.add_css_class("password-prompt")
        self.password_shift = Gtk.Label(label="")
        self.password_shift.add_css_class("password-shift")
        self.password_row = Gtk.Box(spacing=14)
        self.password_row.set_halign(Gtk.Align.CENTER)
        self.password_row.set_valign(Gtk.Align.CENTER)
        self.login_hint = LoginHintKeyboard()
        page.append(self.password_prompt)
        page.append(self.password_shift)
        page.append(self.password_row)
        page.append(self.login_hint)
        return page

    def show_home(self):
        self._cancel_advance()
        self._stop_listening()
        self._end_practice()
        self._clear_loading_chrome()
        self._stop_arcade_games()
        self.mode = "home"
        self.back.set_label("Modes")
        self.back.set_visible(False)
        self._refresh_practice_offer()
        
        # Load profile's difficulty
        try:
            self.selected_difficulty = kids_profiles.DIFFICULTIES.index(self.active_profile.difficulty)
        except (ValueError, AttributeError):
            self.selected_difficulty = 0
        
        self.selected_mode = 1  # Default to toddler
        self.home_focus = "mode"
        self._update_home_selection()
        
        self.stack.set_visible_child_name("home")

    def _home_mode_count(self):
        return 4 if self.practice_available else 3

    def _refresh_practice_offer(self):
        """Show Login practice when this profile has a saved username or password.

        The existence check does not load either secret.
        """
        profile_id = getattr(self.active_profile, "id", "")
        self.practice_available = kids_password.has_login(profile_id)
        if hasattr(self, "password_button_box"):
            self.password_button_box.set_visible(self.practice_available)
        if hasattr(self, "arcade_button_box"):
            # With Login hidden, Arcade fills the right column.
            self.arcade_button_box.set_size_request(
                312, 376 if self.practice_available else 608
            )
        if self.selected_mode >= self._home_mode_count():
            self.selected_mode = 1

    def show_password_practice(self):
        """Load the saved login secrets and start with the username when it exists."""
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self._stop_arcade_games()
        profile_id = getattr(self.active_profile, "id", "")
        username = ""
        password = ""
        try:
            if kids_password.has_username(profile_id):
                username = kids_password.load_username(profile_id)
            if kids_password.has_password(profile_id):
                password = kids_password.load_password(profile_id)
        except kids_password.KeyringUnavailable:
            self.show_home()
            return
        if not username and not password:
            self._refresh_practice_offer()
            self.show_home()
            return
        self.practice = kids_password.LoginPractice(
            username=username,
            password=password,
            username_stage=getattr(self.active_profile, "username_stage", 0),
            username_streak=getattr(self.active_profile, "username_streak", 0),
            password_stage=getattr(self.active_profile, "password_stage", 0),
            password_streak=getattr(self.active_profile, "password_streak", 0),
        )
        username = None
        password = None
        self.mode = "password"
        self.back.set_label("Modes")
        self.back.set_visible(True)
        self._cancel_login_hint()
        self._render_password()
        self.stack.set_visible_child_name("password")

    def _end_practice(self):
        """Drop the password from memory and persist only non-secret progress."""
        session = self.practice
        self.practice = None
        self._cancel_login_hint()
        if session is None:
            self._clear_password_row()
            return
        progress = session.progress()
        session.drop()
        if "username_stage" in progress:
            kids_profiles.record_username_progress(
                self.active_profile,
                progress["username_stage"],
                progress["username_streak"],
                progress["username_best"],
            )
        if "password_stage" in progress:
            kids_profiles.record_password_progress(
                self.active_profile,
                progress["password_stage"],
                progress["password_streak"],
                progress["password_best"],
            )
        kids_profiles.save_profiles(self.profiles, self.active_profile_index)
        self._clear_password_row()

    def _clear_password_row(self):
        row = getattr(self, "password_row", None)
        if row is None:
            return
        while (child := row.get_first_child()) is not None:
            row.remove(child)
        if hasattr(self, "password_shift"):
            self.password_shift.set_text("")

    def _render_password(self):
        session = self.practice
        self._clear_password_row()
        if session is None:
            return
        for glyph, state in session.slots():
            shown = glyph if glyph else " "
            cap = self._letter_key(shown, state if glyph or state in ("current", "wrong") else "todo")
            cap.add_css_class("password-slot")
            if not glyph:
                cap.add_css_class("blank")
            self.password_row.append(cap)
        if session.finished and not session.failed_round:
            self.password_prompt.set_text("Yes!")
            self.password_prompt.remove_css_class("password-prompt")
            self.password_prompt.add_css_class("praise")
            self.password_shift.set_text("")
        elif session.finished:
            self.password_prompt.set_text("Try again")
            self.password_prompt.remove_css_class("praise")
            self.password_prompt.add_css_class("password-prompt")
            self.password_shift.set_text("")
        else:
            prompt = session.prompt() if hasattr(session, "prompt") else "Type the keys"
            self.password_prompt.set_text(prompt)
            self.password_prompt.remove_css_class("praise")
            self.password_prompt.add_css_class("password-prompt")
            if session.shift_needed():
                self.password_shift.set_text("Hold Shift")
            else:
                self.password_shift.set_text("")

    def _password_type(self, character):
        session = self.practice
        if session is None or session.finished:
            return
        result = session.type_char(character)
        self._render_password()
        self._refresh_login_hint()
        if result is None:
            return
        if result.get("ok") and result.get("speech"):
            self.speaker.say(result["speech"])
        elif result.get("ok") and result.get("done"):
            self.speaker.say("Yes")
        if result.get("done"):
            self._schedule_practice_advance()

    def _password_backspace(self):
        session = self.practice
        if session is None:
            return
        if session.backspace():
            self._render_password()
            self._refresh_login_hint()

    def _password_submit(self):
        session = self.practice
        if session is None or session.stage != kids_password.STAGE_LOGIN:
            return
        result = session.submit_login()
        if result is None:
            return
        self._render_password()
        if result.get("ok"):
            self.speaker.say("Yes")
        if result.get("done"):
            self._schedule_practice_advance()

    def _schedule_practice_advance(self):
        self._cancel_advance()
        self.advance_timer = GLib.timeout_add(ADVANCE_MS, self._advance_practice)

    def _advance_practice(self):
        self.advance_timer = 0
        session = self.practice
        if self.mode != "password" or session is None:
            return False
        session.restart_round()
        self._render_password()
        return False

    def show_infant(self):
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self.mode = "infant"
        self.back.set_label("Modes")
        self.back.set_visible(True)
        self.letter.set_text("")
        self.giant_key.remove_css_class("struck")
        self.letter_name.set_text("Press any key")
        self.letter_name.add_css_class("idle")
        
        self.stack.set_visible_child_name("infant")

    def show_toddler(self):
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self.mode = "toddler"
        first = self._pick_practice_word(None)
        self.lesson = ToddlerLesson(
            [first],
            lambda words: None,
            next_word=self._pick_practice_word,
        )
        self.back.set_label("Modes")
        self.back.set_visible(True)
        self._update_star_count()
        
        self.stack.set_visible_child_name("toddler")
        if kids_practice.needs_apprentice_induction(self.active_profile):
            self._start_apprentice_induction()
        else:
            self._announce_word()
    
    def show_arcade(self):
        """Show arcade game list."""
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self._stop_arcade_games()
        self.mode = "arcade_list"
        self._tune_serial = getattr(self, "_tune_serial", 0) + 1
        speaker = getattr(self, "speaker", None)
        if speaker is not None:
            speaker.stop()
        self.back.set_label("Modes")
        self.back.set_visible(True)
        self.stack.set_visible_child_name("arcade")
    
    def _start_arcade_sounds(self):
        """Decode the arcade cues off the UI thread, before the first key."""
        if getattr(self, "_arcade_sounds_started", False):
            return
        self._arcade_sounds_started = True
        self._arcade_clips = {}

        def load():
            clips = {}
            names = list(kids_arcade.HIT_SOUNDS) + [
                name for name in kids_arcade.MISS_SOUNDS if name != "silence"
            ]
            for name in names:
                path = os.path.join(APP_DIR, "assets", "arcade", "sounds", f"{name}.wav")
                clips[name] = pcm_from_media(path) if os.path.isfile(path) else b""
            self._arcade_clips = clips

        threading.Thread(target=load, name="arcade-sounds", daemon=True).start()

    def _play_arcade_sound(self, name):
        """Play one already-decoded Letter Invaders cue. Silence does nothing."""
        if not name or name == "silence":
            return
        mix = getattr(getattr(self, "speaker", None), "mix", None)
        if mix is None or not hasattr(mix, "play"):
            return
        pcm = getattr(self, "_arcade_clips", {}).get(name) or b""
        if pcm:
            mix.play(pcm)

    def show_letter_invaders(self):
        """Start Letter Invaders game."""
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self._stop_arcade_games()
        self.mode = "letter_invaders"
        self.back.set_label("Arcade")
        self.back.set_visible(True)
        
        # The profile difficulty picks the letter casing and the starting tier.
        difficulty = self.active_profile.difficulty
        if difficulty not in kids_profiles.DIFFICULTIES:
            difficulty = "beginner"
        self._warm_letter_voices()
        
        # Reset and start game
        self.letter_invaders_widget.game = kids_arcade.create_game(difficulty=difficulty)
        self.letter_invaders_widget.on_events = self._on_invader_events
        self.letter_invaders_widget.last_update = GLib.get_monotonic_time()
        self.letter_invaders_widget.start()
        
        self.stack.set_visible_child_name("letter_invaders")

    def _warm_letter_voices(self):
        """Make sure the A-Z Grok voice clips are fetched and decoded.

        Both calls start background threads once and return at once, so the
        game never waits. Without a key, or during an API outage, nothing is
        downloaded and letters use cached clips or espeak instead.
        """
        speaker = getattr(self, "speaker", None)
        for name in ("preload", "prefetch"):
            method = getattr(speaker, name, None)
            if method is not None:
                try:
                    method()
                except Exception as exc:
                    print(f"kids-typing: letter voices not warmed: {exc}", file=sys.stderr)

    def _say_arcade_letter(self, char, on_done=None, voice=None):
        """Speak a letter through the Grok voice pipeline (cache, fallback, backoff)."""
        speaker = getattr(self, "speaker", None)
        if speaker is None or not char:
            if on_done is not None:
                on_done()
            return
        speaker.say(kids_arcade.letter_voice_text(char), on_done=on_done, voice=voice)

    def _on_invader_events(self, events):
        """Letter Invaders events: name new letters at calm tiers, the hit letter, and level ups."""
        if self.mode != "letter_invaders":
            return
        game = self.letter_invaders_widget.game
        for kind, value in events:
            if kind == "spawned" and kids_arcade.announce_spawns(game):
                self._say_arcade_letter(value)
            elif kind == "hit":
                self._say_arcade_letter(value)
            elif kind == "graduated":
                self._play_arcade_sound("pew_boom")

    def show_whack_a_mole(self):
        """Start Whack-a-Mole."""
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self._stop_arcade_games()
        self.mode = "whack_a_mole"
        self.back.set_label("Arcade")
        self.back.set_visible(True)
        difficulty = self.active_profile.difficulty
        if difficulty not in kids_profiles.DIFFICULTIES:
            difficulty = "beginner"
        self.whack_widget.game = kids_arcade.create_whack(difficulty=difficulty)
        self.whack_widget.last_update = GLib.get_monotonic_time()
        self.whack_widget.start()
        self.stack.set_visible_child_name("whack_a_mole")

    def _on_back_clicked(self):
        """The Arcade button returns to the gallery. Other screens go home."""
        if self.mode in (
            "letter_invaders",
            "whack_a_mole",
            "balloon_pop",
            "letter_fishing",
            "frog_hop",
            "copy_the_tune",
            "word_rockets",
        ):
            self.show_arcade()
            return
        self.show_home()

    def show_balloon_pop(self):
        """Start Balloon Pop."""
        self._start_mini_arcade(
            "balloon_pop",
            kids_arcade.create_balloon_pop(difficulty=self._arcade_difficulty()),
        )

    def _arcade_difficulty(self):
        difficulty = self.active_profile.difficulty
        if difficulty not in kids_profiles.DIFFICULTIES:
            return "beginner"
        return difficulty

    def _start_mini_arcade(self, game_id, game):
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self._stop_arcade_games()
        self.mode = game_id
        self.back.set_label("Arcade")
        self.back.set_visible(True)
        self._warm_letter_voices()
        widget = getattr(self, f"{game_id}_widget")
        widget.game = game
        widget.on_events = self._on_mini_arcade_events
        widget.start()
        self.stack.set_visible_child_name(game_id)

    def show_letter_fishing(self):
        """Start Letter Fishing with this profile's unlocked Wordsmith words."""
        words = kids_practice.unlocked_words(self.active_profile.word_level)
        self._start_mini_arcade(
            "letter_fishing",
            kids_arcade.create_letter_fishing(
                difficulty=self._arcade_difficulty(),
                words=words,
            ),
        )
        self.letter_fishing_widget.theme = self.active_profile.theme or "simple"
        self.letter_fishing_widget.picture_word = None

    def _release_fishing_catch(self, serial):
        """Deal the next picture only after the catch phrase has finished."""
        if serial != getattr(self, "_fishing_serial", 0) or self.mode != "letter_fishing":
            return False
        game = self.letter_fishing_widget.game
        if game is not None:
            game.hold_speech = False
        return False

    def _speak_fishing_catch(self, word):
        """Stop the target word, then speak the catch before the next round."""
        game = self.letter_fishing_widget.game
        if game is not None:
            game.hold_speech = True
        self._fishing_serial = getattr(self, "_fishing_serial", 0) + 1
        serial = self._fishing_serial
        speaker = getattr(self, "speaker", None)
        phrase = kids_arcade.fishing_phrase(word)
        if speaker is None or not phrase:
            self._release_fishing_catch(serial)
            return
        speaker.stop()
        speaker.say(phrase, on_done=lambda: self._release_fishing_catch(serial))
        GLib.timeout_add(3000, lambda: self._release_fishing_catch(serial))

    def show_frog_hop(self):
        """Start Frog Hop."""
        self._start_mini_arcade(
            "frog_hop",
            kids_arcade.create_frog_hop(difficulty=self._arcade_difficulty()),
        )

    def show_copy_the_tune(self):
        """Start Copy the Tune."""
        self._tune_serial = getattr(self, "_tune_serial", 0) + 1
        game = kids_arcade.create_copy_tune(difficulty=self._arcade_difficulty())
        game.paused = True
        speaker = getattr(self, "speaker", None)
        if speaker is not None:
            speaker.stop()
        self._start_mini_arcade("copy_the_tune", game)

    def _release_tune(self, serial):
        """Let the tune continue once this round's speech is ready or finished."""
        if serial != getattr(self, "_tune_serial", 0) or self.mode != "copy_the_tune":
            return False
        game = self.copy_the_tune_widget.game
        if game is not None:
            game.paused = False
        return False

    def _prepare_tune_round(self):
        """Load this round's letter clips before the sequence starts."""
        game = self.copy_the_tune_widget.game
        if game is None:
            return
        game.paused = True
        self._tune_serial = getattr(self, "_tune_serial", 0) + 1
        serial = self._tune_serial
        speaker = getattr(self, "speaker", None)
        phrases = [kids_arcade.letter_voice_text(char) for char in game.sequence]
        warmer = getattr(speaker, "prepare_letters", None) if speaker is not None else None
        if warmer is None or not phrases:
            self._release_tune(serial)
            return
        voice = ""
        picker = getattr(speaker, "random_voice", None)
        if picker is not None:
            try:
                voice = picker(phrases[0]) or ""
            except Exception:
                voice = ""
        warmer(voice, phrases, on_done=lambda: self._release_tune(serial))
        GLib.timeout_add(4000, lambda: self._abandon_tune_speech(serial))

    def _abandon_tune_speech(self, serial):
        """Stop a clip that never finished, then let the tune continue."""
        if serial != getattr(self, "_tune_serial", 0) or self.mode != "copy_the_tune":
            return False
        speaker = getattr(self, "speaker", None)
        if speaker is not None:
            speaker.stop()
        return self._release_tune(serial)

    def _speak_tune_letter(self, char):
        """Speak one lit letter, and hold the next flash until that clip ends."""
        game = self.copy_the_tune_widget.game
        if game is None:
            return
        game.paused = True
        self._tune_serial = getattr(self, "_tune_serial", 0) + 1
        serial = self._tune_serial
        speaker = getattr(self, "speaker", None)
        voice = getattr(speaker, "word_voice", None) if speaker is not None else None
        self._say_arcade_letter(char, on_done=lambda: self._release_tune(serial), voice=voice)
        GLib.timeout_add(2500, lambda: self._abandon_tune_speech(serial))

    def show_word_rockets(self):
        """Start Word Rockets with this profile's unlocked Wordsmith words."""
        words = kids_practice.unlocked_words(self.active_profile.word_level)
        self._start_mini_arcade(
            "word_rockets",
            kids_arcade.create_word_rockets(
                difficulty=self._arcade_difficulty(),
                words=words,
            ),
        )

    def _on_mini_arcade_events(self, events):
        if self.mode == "balloon_pop":
            for kind, value in events:
                if kind == "popped":
                    self._say_arcade_letter(value)
                    self._play_arcade_sound(kids_arcade.balloon_hit_sound(self.balloon_pop_widget.game))
            return
        if self.mode == "letter_fishing":
            for kind, value in events:
                if kind == "round":
                    speaker = getattr(self, "speaker", None)
                    if speaker is not None and value:
                        speaker.say(value)
                elif kind == "caught":
                    self._speak_fishing_catch(value)
                    self._play_arcade_sound(
                        kids_arcade.fishing_hit_sound(self.letter_fishing_widget.game)
                    )
            return
        if self.mode == "frog_hop":
            for kind, value in events:
                if kind == "hopped":
                    self._say_arcade_letter(value)
                    self._play_arcade_sound(kids_arcade.frog_hit_sound(self.frog_hop_widget.game))
                elif kind == "bank":
                    self._play_arcade_sound("pew_boom")
            return
        if self.mode == "copy_the_tune":
            for kind, value in events:
                if kind == "show":
                    self._prepare_tune_round()
                elif kind == "lit":
                    self._speak_tune_letter(value)
                    self._play_arcade_sound(kids_arcade.tune_hit_sound(self.copy_the_tune_widget.game))
                elif kind == "grew":
                    self._play_arcade_sound("pew_boom")
            return
        if self.mode == "word_rockets":
            for kind, value in events:
                if kind == "typed":
                    self._say_arcade_letter(value)
                elif kind == "hit":
                    self._play_arcade_sound(kids_arcade.rocket_hit_sound(self.word_rockets_widget.game))
                elif kind == "graduated":
                    self._play_arcade_sound("pew_boom")
            return

    def _update_star_count(self):
        """Update the star count display."""
        if hasattr(self, "star_count"):
            count = self.active_profile.completed_words
            self.star_count.set_text(f"⭐ {count}")

    def show_settings(self):
        self._cancel_advance()
        self._stop_listening()
        self._clear_loading_chrome()
        self.mode = "settings"
        self.back.set_label("Home")
        self.back.set_visible(True)
        self._end_practice()
        self._load_settings_form()
        self._load_password_form()
        self._populate_profiles_list()
        self.stack.set_visible_child_name("settings")
        self.show_settings_tab("profiles")

    def show_settings_tab(self, name):
        """Switch the parent between Profiles and the key and login fields."""
        if not hasattr(self, "settings_tabs"):
            return
        self.settings_tabs.set_visible_child_name(name)
        for button, tab in (
            (self.profiles_tab_button, "profiles"),
            (self.settings_tab_button, "settings"),
        ):
            if tab == name:
                button.add_css_class("selected")
            else:
                button.remove_css_class("selected")
        scroll = self.settings_scroll if name == "settings" else self.profiles_scroll
        adjustment = scroll.get_vadjustment()
        if adjustment is not None:
            adjustment.set_value(adjustment.get_lower())
        if name == "settings":
            self.key_entry.grab_focus()

    def _populate_profiles_list(self):
        """Populate the profiles list in settings."""
        # Clear existing
        while (child := self.profiles_list.get_first_child()) is not None:
            self.profiles_list.remove(child)
        
        for index, profile in enumerate(self.profiles):
            row = Gtk.Box(spacing=12)
            row.add_css_class("profile-item")
            if index == self.active_profile_index:
                row.add_css_class("active")
            
            # Profile name and the Wordsmith level
            name_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            name_box.set_hexpand(True)
            name_label = Gtk.Label(label=profile.name)
            name_label.set_xalign(0)
            level = kids_practice.clamp_level(getattr(profile, "word_level", 1))
            tier_label = Gtk.Label(label=kids_practice.level_label(level))
            tier_label.set_xalign(0)
            tier_label.add_css_class("profile-tier")
            name_box.append(name_label)
            name_box.append(tier_label)
            
            # Buttons box
            buttons = Gtk.Box(spacing=4)
            
            # Switch button
            if index != self.active_profile_index:
                switch_btn = Gtk.Button(label="Switch")
                switch_btn.connect("clicked", lambda *_, i=index: self._switch_profile(i))
                buttons.append(switch_btn)
            
            # Rename button
            rename_btn = Gtk.Button(label="Rename")
            rename_btn.connect("clicked", lambda *_, i=index: self._rename_profile_dialog(i))
            buttons.append(rename_btn)

            reset_btn = Gtk.Button(label="Reset stats")
            reset_btn.connect("clicked", lambda *_, i=index: self._reset_stats_dialog(i))
            buttons.append(reset_btn)
            
            # Delete button (not for last profile)
            if len(self.profiles) > 1:
                delete_btn = Gtk.Button(label="Delete")
                delete_btn.connect("clicked", lambda *_, i=index: self._delete_profile(i))
                buttons.append(delete_btn)
            
            row.append(name_box)
            row.append(buttons)
            self.profiles_list.append(row)

    def _switch_profile(self, index):
        """Switch to a different profile."""
        self.active_profile_index = index
        self.active_profile = kids_profiles.get_active_profile(self.profiles, index)
        kids_profiles.save_profiles(self.profiles, self.active_profile_index)
        self._populate_profiles_list()
        self._load_password_form()
        self._refresh_practice_offer()
        
        # Show theme picker if the switched profile has no theme
        if kids_profiles.needs_theme_picker(self.active_profile):
            self.show_theme_picker()

    def _create_profile_dialog(self, *_args):
        """Create a new profile with a simple name dialog."""
        dialog = Gtk.Window()
        dialog.set_transient_for(self)
        dialog.set_modal(True)
        dialog.set_title("Create Profile")
        dialog.set_default_size(400, 150)
        
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(16)
        box.set_margin_bottom(16)
        box.set_margin_start(16)
        box.set_margin_end(16)
        
        label = Gtk.Label(label="Profile name:")
        entry = Gtk.Entry()
        entry.set_text("New Profile")
        
        buttons = Gtk.Box(spacing=8)
        buttons.set_halign(Gtk.Align.CENTER)
        
        create_btn = Gtk.Button(label="Create")
        cancel_btn = Gtk.Button(label="Cancel")
        
        def do_create(*_):
            name = entry.get_text().strip()
            if name:
                self._create_profile(name)
            dialog.close()
        
        create_btn.connect("clicked", do_create)
        cancel_btn.connect("clicked", lambda *_: dialog.close())
        entry.connect("activate", do_create)
        
        buttons.append(cancel_btn)
        buttons.append(create_btn)
        
        box.append(label)
        box.append(entry)
        box.append(buttons)
        dialog.set_child(box)
        dialog.present()

    def _create_profile(self, name):
        """Create a profile and refresh password state for the new active profile."""
        new_index = kids_profiles.create_profile(self.profiles, name)
        self.active_profile_index = new_index
        self.active_profile = kids_profiles.get_active_profile(self.profiles, new_index)
        kids_profiles.save_profiles(self.profiles, self.active_profile_index)
        self._populate_profiles_list()
        self._load_password_form()
        self._refresh_practice_offer()

    def _reset_stats_dialog(self, index):
        """Ask before clearing one profile's stars and login practice progress."""
        if index < 0 or index >= len(self.profiles):
            return
        profile = self.profiles[index]
        dialog = Gtk.Window()
        dialog.set_transient_for(self)
        dialog.set_modal(True)
        dialog.set_title("Reset stats")
        dialog.set_default_size(460, 180)
        self.reset_stats_dialog = dialog

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(16)
        box.set_margin_bottom(16)
        box.set_margin_start(16)
        box.set_margin_end(16)

        label = Gtk.Label(
            label=(
                f"Reset stats for {profile.name}? Stars, word practice, and "
                "login practice go back to the start, including Wordsmith Level 1. "
                "The name, theme, difficulty, student ID, and password stay."
            )
        )
        label.set_wrap(True)
        label.set_justify(Gtk.Justification.CENTER)
        label.set_max_width_chars(42)

        buttons = Gtk.Box(spacing=8)
        buttons.set_halign(Gtk.Align.CENTER)
        cancel_btn = Gtk.Button(label="Cancel")
        reset_btn = Gtk.Button(label="Reset stats")
        self.reset_stats_cancel = cancel_btn
        self.reset_stats_confirm = reset_btn

        def do_reset(*_):
            kids_profiles.reset_stats(self.profiles[index])
            kids_profiles.save_profiles(self.profiles, self.active_profile_index)
            if index == self.active_profile_index:
                self.active_profile = self.profiles[index]
                self._update_star_count()
            self._populate_profiles_list()
            dialog.close()

        cancel_btn.connect("clicked", lambda *_: dialog.close())
        reset_btn.connect("clicked", do_reset)
        buttons.append(cancel_btn)
        buttons.append(reset_btn)
        box.append(label)
        box.append(buttons)
        dialog.set_child(box)
        dialog.set_default_widget(cancel_btn)
        dialog.present()
        cancel_btn.grab_focus()

    def _rename_profile_dialog(self, index):
        """Rename a profile."""
        dialog = Gtk.Window()
        dialog.set_transient_for(self)
        dialog.set_modal(True)
        dialog.set_title("Rename Profile")
        dialog.set_default_size(400, 150)
        
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(16)
        box.set_margin_bottom(16)
        box.set_margin_start(16)
        box.set_margin_end(16)
        
        label = Gtk.Label(label="New name:")
        entry = Gtk.Entry()
        entry.set_text(self.profiles[index].name)
        
        buttons = Gtk.Box(spacing=8)
        buttons.set_halign(Gtk.Align.CENTER)
        
        rename_btn = Gtk.Button(label="Rename")
        cancel_btn = Gtk.Button(label="Cancel")
        
        def do_rename(*_):
            name = entry.get_text().strip()
            if name:
                kids_profiles.rename_profile(self.profiles, index, name)
                kids_profiles.save_profiles(self.profiles, self.active_profile_index)
                self._populate_profiles_list()
            dialog.close()
        
        rename_btn.connect("clicked", do_rename)
        cancel_btn.connect("clicked", lambda *_: dialog.close())
        entry.connect("activate", do_rename)
        
        buttons.append(cancel_btn)
        buttons.append(rename_btn)
        
        box.append(label)
        box.append(entry)
        box.append(buttons)
        dialog.set_child(box)
        dialog.present()

    def _delete_profile(self, index):
        """Delete a profile (cannot delete last one)."""
        if len(self.profiles) <= 1:
            return
        doomed = self.profiles[index]
        doomed_id = getattr(doomed, "id", "")
        try:
            kids_password.clear_login(doomed_id)
        except kids_password.KeyringUnavailable:
            self.password_note.set_text(
                "Could not delete the practice login. The keyring is locked or unavailable."
            )
            self.password_note.set_visible(True)
            return
        self.active_profile_index = kids_profiles.delete_profile(
            self.profiles, self.active_profile_index, index
        )
        self.active_profile = kids_profiles.get_active_profile(self.profiles, self.active_profile_index)
        kids_profiles.save_profiles(self.profiles, self.active_profile_index)
        self._populate_profiles_list()
        self._load_password_form()
        self._refresh_practice_offer()

    def _load_settings_form(self):
        text, message = kids_voice.settings_form(
            kids_voice.environment_api_key(),
            kids_voice.read_stored_api_key(),
            kids_voice.bashrc_api_key(),
        )
        self.key_entry.set_text(text)
        self.key_note.set_text(message)
        self.key_note.set_visible(bool(message))

    def _save_key(self, *_args):
        key = self.key_entry.get_text().strip()
        try:
            kids_voice.write_stored_api_key(key)
        except Exception as exc:
            self.key_note.set_text(f"Could not save the key. {exc}")
            self.key_note.set_visible(True)
            return
        self.speaker.library.api_key = (
            key or kids_voice.environment_api_key() or kids_voice.bashrc_api_key()
        )
        self.speaker.library.billing = False
        if hasattr(self.speaker.library, "_said_billing"):
            self.speaker.library._said_billing = False
        if key:
            self.key_note.set_text("Key saved in the keyring on this computer.")
        else:
            self.key_note.set_text("Saved key removed.")
        self.key_note.set_visible(True)

    def _load_password_form(self):
        """Parent forms never fill in a saved username or password."""
        self._load_username_form()
        if hasattr(self, "password_entry"):
            self.password_entry.set_text("")
        profile_id = getattr(self.active_profile, "id", "")
        try:
            saved = kids_password.backend().has_password(profile_id)
        except kids_password.KeyringUnavailable:
            self.password_note.set_text(
                "The keyring is locked or unavailable. The password was not saved anywhere else."
            )
            self.password_note.set_visible(True)
            return
        if saved:
            self.password_note.set_text(
                "A practice password is saved for this profile. Type a new one to replace it."
            )
        else:
            self.password_note.set_text(
                "Set a practice password for this profile. It is stored only in the keyring."
            )
        self.password_note.set_visible(True)

    def _load_username_form(self):
        """Parent form never fills in the saved student ID."""
        if hasattr(self, "username_entry"):
            self.username_entry.set_text("")
        if not hasattr(self, "username_note"):
            return
        profile_id = getattr(self.active_profile, "id", "")
        try:
            saved = kids_password.backend().has_username(profile_id)
        except kids_password.KeyringUnavailable:
            self.username_note.set_text(
                "The keyring is locked or unavailable. The username was not saved anywhere else."
            )
            self.username_note.set_visible(True)
            return
        if saved:
            self.username_note.set_text(
                "A practice username is saved for this profile. Type a new one to replace it."
            )
        else:
            self.username_note.set_text(
                "Set a practice username for this profile. It is stored only in the keyring."
            )
        self.username_note.set_visible(True)

    def _save_practice_username(self, *_args):
        username = self.username_entry.get_text()
        if username == "":
            self.username_note.set_text("Type a username to save, or use Delete username.")
            self.username_note.set_visible(True)
            return
        profile_id = getattr(self.active_profile, "id", "")
        try:
            replacing = kids_password.backend().has_username(profile_id)
            kids_password.store_username(profile_id, username)
        except (kids_password.KeyringUnavailable, ValueError):
            self.username_note.set_text(
                "Could not save the username. The keyring is locked or unavailable."
            )
            self.username_note.set_visible(True)
            self.username_entry.set_text("")
            return
        self.username_entry.set_text("")
        username = None
        # A new or replaced student ID starts over, even if the password is further along.
        kids_profiles.clear_username_progress(self.active_profile)
        if not kids_profiles.save_profiles(self.profiles, self.active_profile_index):
            if not replacing:
                try:
                    kids_password.clear_username(profile_id)
                except kids_password.KeyringUnavailable:
                    pass
                self.username_note.set_text(
                    "Could not save the profile. The practice username was not kept."
                )
            else:
                self.username_note.set_text(
                    "The username was stored, but the profile could not be saved."
                )
            self.username_note.set_visible(True)
            self._refresh_practice_offer()
            return
        self.username_note.set_text("Practice username saved in the keyring on this computer.")
        self.username_note.set_visible(True)
        self._refresh_practice_offer()

    def _delete_practice_username(self, *_args):
        profile_id = getattr(self.active_profile, "id", "")
        try:
            kids_password.clear_username(profile_id)
        except kids_password.KeyringUnavailable:
            self.username_note.set_text(
                "Could not delete the username. The keyring is locked or unavailable."
            )
            self.username_note.set_visible(True)
            return
        kids_profiles.clear_username_progress(self.active_profile)
        kids_profiles.save_profiles(self.profiles, self.active_profile_index)
        self.username_entry.set_text("")
        self.username_note.set_text("Practice username deleted.")
        self.username_note.set_visible(True)
        self._refresh_practice_offer()

    def _save_practice_password(self, *_args):
        password = self.password_entry.get_text()
        if password == "":
            self.password_note.set_text("Type a password to save, or use Delete password.")
            self.password_note.set_visible(True)
            return
        profile_id = getattr(self.active_profile, "id", "")
        try:
            replacing = kids_password.backend().has_password(profile_id)
            kids_password.store_password(profile_id, password)
        except (kids_password.KeyringUnavailable, ValueError):
            self.password_note.set_text(
                "Could not save the password. The keyring is locked or unavailable."
            )
            self.password_note.set_visible(True)
            self.password_entry.set_text("")
            return
        self.password_entry.set_text("")
        password = None
        if replacing:
            kids_profiles.clear_password_progress(self.active_profile)
        # Persist the profile id even on the first save. A fresh install has
        # not written profiles.json yet, and a new id after restart would
        # orphan the keyring entry.
        if not kids_profiles.save_profiles(self.profiles, self.active_profile_index):
            if not replacing:
                try:
                    kids_password.clear_password(profile_id)
                except kids_password.KeyringUnavailable:
                    pass
                self.password_note.set_text(
                    "Could not save the profile. The practice password was not kept."
                )
            else:
                self.password_note.set_text(
                    "The password was stored, but the profile could not be saved."
                )
            self.password_note.set_visible(True)
            self._refresh_practice_offer()
            return
        self.password_note.set_text("Practice password saved in the keyring on this computer.")
        self.password_note.set_visible(True)
        self._refresh_practice_offer()

    def _delete_practice_password(self, *_args):
        profile_id = getattr(self.active_profile, "id", "")
        try:
            kids_password.clear_password(profile_id)
        except kids_password.KeyringUnavailable:
            self.password_note.set_text(
                "Could not delete the password. The keyring is locked or unavailable."
            )
            self.password_note.set_visible(True)
            return
        kids_profiles.clear_password_progress(self.active_profile)
        kids_profiles.save_profiles(self.profiles, self.active_profile_index)
        self.password_entry.set_text("")
        self.password_note.set_text("Practice password deleted.")
        self.password_note.set_visible(True)
        self._refresh_practice_offer()

    def _stop_listening(self):
        self._cancel_hint()
        self._drop_current_word()
        self._space_replay = False
        self.hearing_word = False
        if self._induction_pending and hasattr(self, "rank_celebration"):
            self.rank_celebration.set_visible(False)
        self._induction_pending = False
        self.waiting_voice = False
        self.preparing_word = False
        self._word_loading = False
        self._stop_word_bar()
        self.ignored_down.clear()
        self._word_serial += 1
        self.speaker.stop()

    def _drop_current_word(self):
        """Release the current word's decoded clips. The files stay on disk."""
        lesson = self.lesson
        voice = self._landed_voice or getattr(self.speaker, "word_voice", "")
        drop = getattr(self.speaker, "drop_phrases", None)
        if lesson is None or not voice or drop is None:
            return
        drop(voice, word_voice_phrases(lesson.word))

    def _announce_word(self):
        self._word_mistakes = 0
        self._word_started_at = None
        if self.mode not in ("toddler", "loading") or self.lesson is None or self.lesson.finished:
            return
        self._drop_keys()
        self._space_replay = False
        self.ignored_down.clear()
        self.waiting_voice = True
        self.preparing_word = True
        self.hearing_word = False
        self._landed_voice = None
        self._word_serial += 1
        serial = self._word_serial
        
        # Generate display letters for this word
        difficulty = self.active_profile.difficulty if hasattr(self, 'active_profile') else 'beginner'
        self.display_letters = display_letters(self.lesson.word, difficulty, self.display_rng)
        
        if self.mode == "toddler":
            self._render_toddler()
        self.speaker.prepare_word(
            self.lesson.word,
            letters=word_voice_phrases(self.lesson.word),
            on_fetch=lambda: self._show_word_loading(serial),
            on_voices=lambda: self._voices_ready(serial),
            on_done=lambda: self._voices_settled(serial),
        )

    def _voices_ready(self, serial):
        """Say the word once its clips, and its letter clips, are ready."""
        if serial != self._word_serial or self.mode not in ("toddler", "loading"):
            return
        if self.lesson is None or self.lesson.finished or self.hearing_word:
            return
        if self._auto_spoken == serial:
            return
        voice = getattr(self.speaker, "word_voice", None) or None
        if not self._word_audio_ready(voice):
            self._show_word_loading(serial)
            return
        self._hide_word_loading()
        self._speak_word(voice)

    def _voices_settled(self, serial):
        """The word's clips have finished loading."""
        if serial != self._word_serial:
            return
        self.preparing_word = False

    def _speak_random_word(self):
        """Space picks one new voice and says the word. The loading bar stays off."""
        if self.mode != "toddler" or self.lesson is None or self.lesson.finished:
            return
        if self.hearing_word:
            return
        word = self.lesson.word
        picker = getattr(self.speaker, "random_voice", None)
        voice = picker(word) if picker is not None else None
        self._drop_current_word()
        self._word_serial += 1
        serial = self._word_serial
        self._auto_spoken = -1
        self._space_replay = True
        self.waiting_voice = True
        self.preparing_word = True
        self.hearing_word = False
        self._landed_voice = None
        self._render_toddler()
        warmer = getattr(self.speaker, "prepare_letters", None)
        if warmer is None or not voice:
            self.preparing_word = False
            self._speak_word(voice)
            return
        warmer(
            voice,
            word_voice_phrases(word),
            on_done=lambda: self._reroll_ready(serial, voice),
        )

    def _reroll_ready(self, serial, voice):
        """Speak the voice Space picked, after its word and letters are loaded."""
        if serial != self._word_serial or self.mode not in ("toddler", "loading"):
            return
        if self.lesson is None or self.lesson.finished or self.hearing_word:
            return
        voice = getattr(self.speaker, "word_voice", None) or voice
        if not self._word_audio_ready(voice):
            return
        self.preparing_word = False
        self._speak_word(voice)

    def _word_audio_ready(self, voice):
        """Fake speakers have no clip cache. A fallback may speak without one."""
        ready = getattr(self.speaker, "phrases_ready", None)
        if ready is None:
            return True
        if not voice or self.lesson is None:
            return False
        if ready(voice, word_voice_phrases(self.lesson.word)):
            return True
        return bool(getattr(self.speaker, "word_fallback", False))

    def _speak_word(self, voice):
        """Play the current word in one voice. Typed letters use that voice."""
        if self.mode != "toddler" or self.lesson is None or self.lesson.finished:
            return
        if self.hearing_word:
            return
        voice = voice or None
        if not self._word_audio_ready(voice):
            self.waiting_voice = True
            if not self._space_replay:
                self._show_word_loading(self._word_serial)
            return
        self._space_replay = False
        self._landed_voice = voice
        self._auto_spoken = self._word_serial
        self.waiting_voice = False
        self.hearing_word = True
        self._render_toddler()
        self.speaker.say(
            self.lesson.word,
            on_done=self._word_heard,
            exclusive=True,
            voice=voice,
            fallback=bool(getattr(self.speaker, "word_fallback", False)),
        )

    def _word_heard(self):
        self.hearing_word = False
        if self.mode == "toddler" and self.lesson is not None:
            # Space replays the same word. Keep the first start time and the
            # mistakes already counted for this attempt.
            if self._word_started_at is None:
                self._word_started_at = time.monotonic()
            self._render_toddler()

    def _pick_practice_word(self, finished):
        """Choose the next toddler word from the tiers this profile has unlocked."""
        profile = self.active_profile
        pool = kids_practice.unlocked_words(getattr(profile, "word_level", 1))
        return kids_practice.pick_word(
            pool,
            getattr(profile, "word_stats", {}),
            getattr(profile, "practice_count", 0),
            self.practice_rng,
            avoid=finished,
        )

    def _render_toddler(self):
        while (child := self.letter_row.get_first_child()) is not None:
            self.letter_row.remove(child)
        word = self.lesson.word
        # Use active profile's theme (default to 'simple' if theme is None)
        theme = self.active_profile.theme or "simple"
        picture_path = word_picture_path(word, theme)
        if picture_path:
            self.word_picture.set_filename(picture_path)
            self.word_picture.set_visible(True)
        else:
            self.word_picture.set_paintable(None)
            self.word_picture.set_visible(False)
        
        # Use display_letters if available, otherwise uppercase
        letters_to_show = self.display_letters if self.display_letters else [ch.upper() for ch in word]
        
        for index, display_ch in enumerate(letters_to_show):
            if self._word_loading:
                state = "disabled"
            elif self.lesson.finished or index < self.lesson.pos:
                state = "done"
            elif index == self.lesson.pos:
                state = "current"
            else:
                state = "todo"
            self.letter_row.append(self._letter_key(display_ch, state))
        self._refresh_hint()
        if getattr(self, "word_bar", None) is not None:
            self.word_bar.set_visible(self._word_loading)
        if self.lesson.finished:
            self.prompt.set_text("Yes!")
            self.prompt.remove_css_class("toddler-prompt")
            self.prompt.add_css_class("praise")
        elif self._induction_pending or self.hearing_word or self.waiting_voice:
            self.prompt.set_text("Listen")
            self.prompt.remove_css_class("praise")
            self.prompt.add_css_class("toddler-prompt")
        else:
            self.prompt.set_text("Your turn")
            self.prompt.remove_css_class("praise")
            self.prompt.add_css_class("toddler-prompt")

    def _letter_key(self, character, state):
        cap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        cap.add_css_class("letter-key")
        cap.add_css_class(state)
        face = Gtk.Box()
        face.add_css_class("key-face")
        face.set_hexpand(True)
        face.set_vexpand(True)
        face.set_halign(Gtk.Align.FILL)
        face.set_valign(Gtk.Align.FILL)
        label = Gtk.Label(label=character)
        label.add_css_class("toddler-letter")
        label.set_hexpand(True)
        label.set_halign(Gtk.Align.FILL)
        label.set_valign(Gtk.Align.CENTER)
        label.set_xalign(0.5)
        face.append(label)
        cap.append(face)
        return cap

    def _infant_type(self, ch):
        self.letter.set_text(ch.upper() if ch.isalpha() else ch)
        self.letter_name.set_text(LETTER_NAMES[ch])
        self.letter_name.remove_css_class("idle")
        self.giant_key.add_css_class("struck")
        self.speaker.say(letter_speech(ch))

    def _toddler_type(self, ch):
        if self.lesson is None:
            return
        result = self.lesson.type_char(ch)
        if result is None:
            if not self.lesson.finished and not self._word_loading:
                self._word_mistakes += 1
            return
        self._render_toddler()
        if result["done"]:
            word = self.lesson.word
            started = self._word_started_at
            elapsed_ms = 0.0 if started is None else (time.monotonic() - started) * 1000.0
            self.active_profile.completed_words += 1
            self.active_profile.practice_count += 1
            self.active_profile.word_stats = kids_practice.record_completion(
                self.active_profile.word_stats,
                word,
                elapsed_ms,
                self._word_mistakes,
                self.active_profile.practice_count,
                time.time(),
            )
            unlocked = kids_practice.maybe_unlock_level(self.active_profile)
            kids_profiles.save_profiles(self.profiles, self.active_profile_index)
            self._update_star_count()

            if unlocked:
                self._pending_unlock = unlocked
            elif self.active_profile.completed_words % 10 == 0:
                self._show_celebration()

            self._cancel_advance()
            # The unlock line waits until the finished word has been spoken.
            if not unlocked:
                self.advance_timer = GLib.timeout_add(ADVANCE_MS, self._advance_word)

        spoken = result["speech"]
        voice = self._landed_voice
        fallback = bool(getattr(self.speaker, "word_fallback", False))
        if result["done"] and getattr(self, "_pending_unlock", None):
            self.speaker.say(
                spoken,
                on_done=self._completion_spoken,
                voice=voice,
                fallback=fallback,
            )
        else:
            self.speaker.say(spoken, voice=voice, fallback=fallback)

    def _show_celebration(self):
        """Show brief celebration for milestone."""
        if not hasattr(self, "celebration"):
            return
        
        self.celebration.set_text("🎉 Amazing! 🎉")
        self.celebration.set_visible(True)
        
        # Hide after 2 seconds
        if self.celebration_timer:
            GLib.source_remove(self.celebration_timer)
        self.celebration_timer = GLib.timeout_add(2000, self._hide_celebration)

    def _start_apprentice_induction(self):
        """Welcome a new Apprentice before the first word is spoken."""
        message = kids_practice.apprentice_induction_message()
        self._induction_pending = True
        self.active_profile.apprentice_welcomed = True
        kids_profiles.save_profiles(self.profiles, self.active_profile_index)
        self._render_toddler()
        if hasattr(self, "rank_celebration"):
            self.rank_celebration.set_text(message)
            self.rank_celebration.set_visible(True)
        if self.celebration_timer:
            GLib.source_remove(self.celebration_timer)
            self.celebration_timer = 0
        # The banner stays until the welcome has been spoken.
        self.speaker.say(message, on_done=self._induction_spoken)

    def _induction_spoken(self):
        """Start the first word only after the welcome has finished."""
        if not self._induction_pending or self.mode != "toddler":
            return
        self._induction_pending = False
        if hasattr(self, "rank_celebration"):
            self.rank_celebration.set_visible(False)
        self._announce_word()

    def _completion_spoken(self):
        """Start the unlock line after the finished word has been spoken."""
        unlock = getattr(self, "_pending_unlock", None)
        self._pending_unlock = None
        if not unlock or self.mode != "toddler":
            return
        self._show_level_unlock(unlock)

    def _show_level_unlock(self, unlock):
        """Tell the child the new Wordsmith level, and say it."""
        if not hasattr(self, "celebration"):
            self._unlock_spoken()
            return
        level = unlock["level"]
        message = kids_practice.level_unlock_message(level)
        self.celebration.set_text(message)
        self.celebration.set_visible(True)
        rank_changed = bool(unlock.get("rank_changed"))
        if rank_changed and hasattr(self, "rank_celebration"):
            self.rank_celebration.set_text(kids_practice.rank_unlock_message(level))
            self.rank_celebration.set_visible(True)
        if self.celebration_timer:
            GLib.source_remove(self.celebration_timer)
        hold_ms = 4000 if rank_changed else 2000
        self.celebration_timer = GLib.timeout_add(hold_ms, self._hide_celebration)

        def after_level():
            if rank_changed:
                self.speaker.say(
                    kids_practice.rank_unlock_message(level),
                    on_done=self._unlock_spoken,
                )
            else:
                self._unlock_spoken()

        self.speaker.say(message, on_done=after_level)

    def _unlock_spoken(self):
        """Move on only after the unlock line has finished or failed silently."""
        if self.mode != "toddler" or self.lesson is None or not self.lesson.finished:
            return
        self._cancel_advance()
        self.advance_timer = GLib.timeout_add(ADVANCE_MS, self._advance_word)

    def _hide_celebration(self):
        """Hide celebration message."""
        self.celebration_timer = 0
        if hasattr(self, "celebration"):
            self.celebration.set_visible(False)
        if hasattr(self, "rank_celebration"):
            self.rank_celebration.set_visible(False)
        return False

    def _advance_word(self):
        self.advance_timer = 0
        if self.mode != "toddler" or self.lesson is None:
            return False
        self._drop_current_word()
        self.display_letters = []  # Clear for next word
        self.lesson.advance()
        self._announce_word()
        return False

    def _cancel_advance(self):
        if self.advance_timer:
            GLib.source_remove(self.advance_timer)
            self.advance_timer = 0

    def on_key_pressed(self, _controller, keyval, keycode, _state):
        token = keycode or keyval
        if not self.is_window_active:
            # Track keys pressed while inactive so we can suppress their repeats
            self.suppressed_keys.add(token)
            return True
        # Ignore keys that were pressed while inactive until they're released
        if token in self.suppressed_keys:
            return True
        
        if self.mode == "settings" and keyval == Gdk.KEY_Escape:
            self.show_home()
            return True
        if self.mode == "password" and keyval == Gdk.KEY_Escape:
            self.show_home()
            return True
        if self.hearing_word or self._induction_pending or token in self.ignored_down:
            self.ignored_down.add(token)
            return True
        if token in self.down_names:
            return True
        name = chord_name(keyval)
        # Space is not a chord key. Keep it in down_names so a hold can show the hint.
        self.down_names[token] = "space" if keyval == Gdk.KEY_space else name

        # Parent chord runs before home, theme, and arcade selection so Return
        # can finish the chord instead of starting the highlighted choice.
        if name is not None:
            others = any(
                held == name and held_token != token
                for held_token, held in self.down_names.items()
            )
            chord_result = None
            if not others:
                chord_result = self.chord.press(name)
                if chord_result == "arm":
                    self.speaker.stop()
                    self._arm_exit()
                elif chord_result == "reset":
                    self._disarm_exit()
                    if self.mode == "password" and name == "return":
                        self._password_submit()
            if self.mode == "password" and (
                name == "command" or chord_result == "arm" or self.chord.armed
            ):
                # Shift and Ctrl are also how a child types a capital and asks
                # for the hint. The chord is only unmistakable once Command is down.
                self._cancel_login_hint()
            if self.mode == "password" and name == "ctrl" and not self.chord.armed:
                self._press_login_ctrl()
                return True
            if chord_result in ("advance", "arm") or self.chord.armed:
                return True
            if name != "return" or self.mode not in ("home", "theme_picker", "arcade_list"):
                return True
        
        # Home screen navigation
        if self.mode == "home":
            if keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
                if self.home_focus == "mode":
                    count = self._home_mode_count()
                    if keyval == Gdk.KEY_Left:
                        self.selected_mode = (self.selected_mode - 1) % count
                    else:
                        self.selected_mode = (self.selected_mode + 1) % count
                    self._update_home_selection()
                elif self.home_focus == "difficulty":
                    # Navigate difficulty tiles
                    if keyval == Gdk.KEY_Left:
                        self.selected_difficulty = (self.selected_difficulty - 1) % len(kids_profiles.DIFFICULTIES)
                    else:
                        self.selected_difficulty = (self.selected_difficulty + 1) % len(kids_profiles.DIFFICULTIES)
                    self._update_home_selection()
                return True
            elif keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
                if self.selected_mode == 1:  # Toddler mode
                    # Toggle between mode button and difficulty strip
                    self.home_focus = "difficulty" if self.home_focus == "mode" else "mode"
                    self._update_home_selection()
                elif self.practice_available and self.home_focus == "mode":
                    # Arcade sits above Login on the right.
                    if keyval == Gdk.KEY_Down and self.selected_mode == 2:
                        self.selected_mode = 3
                        self._update_home_selection()
                    elif keyval == Gdk.KEY_Up and self.selected_mode == 3:
                        self.selected_mode = 2
                        self._update_home_selection()
                return True
            elif keyval == Gdk.KEY_space or keyval in RETURN_KEYS:
                # Activate selected mode
                if self.selected_mode == 0:
                    self.show_infant()
                elif self.selected_mode == 1:
                    self.show_toddler()
                elif self.selected_mode == 2:
                    self.show_arcade()
                elif self.practice_available:
                    self.show_password_practice()
                return True
            return True
        
        # Theme picker navigation
        if self.mode == "theme_picker":
            if keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
                if keyval == Gdk.KEY_Left:
                    self.selected_theme_index = (self.selected_theme_index - 1) % len(kids_profiles.THEMES)
                else:
                    self.selected_theme_index = (self.selected_theme_index + 1) % len(kids_profiles.THEMES)
                self._update_theme_selection()
                return True
            elif keyval == Gdk.KEY_space or keyval in RETURN_KEYS:
                self._pick_theme()
                return True
            # Any letter or number moves selection
            ch = typed_char(keyval)
            if ch is not None:
                self.selected_theme_index = (self.selected_theme_index + 1) % len(kids_profiles.THEMES)
                self._update_theme_selection()
                return True
            return True
        
        # Arcade gallery: arrows move the one highlight, Enter or Space starts it.
        if self.mode == "arcade_list":
            if keyval in (Gdk.KEY_Left, Gdk.KEY_Up):
                self._move_arcade_selection(-1)
                return True
            if keyval in (Gdk.KEY_Right, Gdk.KEY_Down):
                self._move_arcade_selection(1)
                return True
            if keyval == Gdk.KEY_space or keyval in RETURN_KEYS:
                self._launch_selected_arcade()
                return True

        if self.mode in (
            "letter_invaders",
            "whack_a_mole",
            "balloon_pop",
            "letter_fishing",
            "frog_hop",
            "copy_the_tune",
            "word_rockets",
        ):
            if keyval == Gdk.KEY_Escape:
                self.show_arcade()
                return True
        
        if (
            keyval == Gdk.KEY_Escape
            and self.mode not in ("home", "loading")
            and not self._word_loading
        ):
            self.show_home()
            return True
        if keyval == Gdk.KEY_space and self.mode != "settings":
            if self.mode == "toddler" and not self._word_loading:
                self._speak_random_word()
                self._arm_space_hint()
            elif self.mode == "password":
                self._password_type(" ")
            return True
        if self.mode == "settings":
            return False
        if self.mode == "password":
            if keyval == Gdk.KEY_BackSpace:
                self._password_backspace()
                return True
            if keyval in RETURN_KEYS:
                self._password_submit()
                return True
            typed = password_typed_char(keyval)
            if typed is not None:
                self._password_type(typed)
            return True
        ch = typed_char(keyval)
        if ch is not None and self.mode == "infant":
            self._infant_type(ch)
        elif ch is not None and self.mode == "toddler" and not self.waiting_voice:
            self._toddler_type(ch)
        elif ch is not None and self.mode == "letter_invaders":
            game = self.letter_invaders_widget.game
            if self.letter_invaders_widget.type_letter(ch):
                self._play_arcade_sound(kids_arcade.hit_sound(game))
            else:
                self._play_arcade_sound(kids_arcade.miss_sound(game))
        elif ch is not None and self.mode == "whack_a_mole":
            game = self.whack_widget.game
            if self.whack_widget.type_letter(ch):
                self._play_arcade_sound(kids_arcade.whack_hit_sound(game))
            else:
                self._play_arcade_sound(kids_arcade.whack_miss_sound(game))
        elif ch is not None and self.mode == "balloon_pop":
            self.balloon_pop_widget.type_letter(ch)
        elif ch is not None and self.mode == "letter_fishing":
            self.letter_fishing_widget.type_letter(ch)
        elif ch is not None and self.mode == "frog_hop":
            self.frog_hop_widget.type_letter(ch)
        elif ch is not None and self.mode == "copy_the_tune":
            self.copy_the_tune_widget.type_letter(ch)
        elif ch is not None and self.mode == "word_rockets":
            self.word_rockets_widget.type_letter(ch)
        
        return True

    def on_key_released(self, _controller, _keyval, keycode, _state):
        token = keycode or _keyval
        # Always clear suppressed keys on release
        self.suppressed_keys.discard(token)
        # Clean up bookkeeping even when inactive to avoid stale state
        if self.hearing_word or token in self.ignored_down:
            self.ignored_down.discard(token)
            name = self.down_names.pop(token, None)
            if name == "space":
                self._cancel_hint()
            return True
        if not self.is_window_active:
            # Still need to remove from down_names to track state
            self.down_names.pop(token, None)
            return True
        name = self.down_names.pop(token, None)
        if not name:
            return True
        if any(held == name for held in self.down_names.values()):
            return True
        was_armed = self.chord.armed
        if self.chord.release(name) == "cancel":
            self._disarm_exit()
            if was_armed and self.mode != "settings":
                self.show_settings()
        if name == "space":
            self._cancel_hint()
        if name == "ctrl" and "ctrl" not in self.down_names.values():
            self._cancel_login_hint()
        return True

    def _arm_exit(self):
        if self.exit_timer:
            GLib.source_remove(self.exit_timer)
        if self.ring_timer:
            GLib.source_remove(self.ring_timer)
        self.watermark.set_text(
            "Release for settings. Keep holding to exit\n" + WATERMARK
        )
        self.mark_box.add_css_class("armed")
        self._ring_started = GLib.get_monotonic_time()
        self.hold_ring.set_fraction(0)
        self.hold_ring.set_visible(True)
        self.ring_timer = GLib.timeout_add(32, self._tick_ring)
        self.exit_timer = GLib.timeout_add(HOLD_MS, self._exit_now)

    def _tick_ring(self):
        if not self.exit_timer:
            return False
        elapsed_ms = (GLib.get_monotonic_time() - self._ring_started) / 1000.0
        self.hold_ring.set_fraction(hold_fraction(elapsed_ms))
        return True

    def _disarm_exit(self):
        if self.exit_timer:
            GLib.source_remove(self.exit_timer)
            self.exit_timer = 0
        if self.ring_timer:
            GLib.source_remove(self.ring_timer)
            self.ring_timer = 0
        self.hold_ring.set_fraction(0)
        self.hold_ring.set_visible(False)
        if self.watermark.get_text() != WATERMARK:
            self.watermark.set_text(WATERMARK)
        self.mark_box.remove_css_class("armed")

    def _exit_now(self):
        self.exit_timer = 0
        held = {name for name in self.down_names.values() if name}
        if not self.chord.armed or not set(EXIT_STEPS).issubset(held):
            self.chord.reset()
            self._disarm_exit()
            return False
        self.allow_close = True
        self.speaker.close()
        self.close()
        return False

    def _hint_letter(self):
        lesson = self.lesson
        if (
            self.mode != "toddler"
            or lesson is None
            or lesson.finished
            or lesson.pos < 0
            or lesson.pos >= len(lesson.word)
        ):
            return ""
        letter = lesson.word[lesson.pos]
        boxes = {key.lower() for key in hint_key_boxes(HINT_WIDTH, HINT_HEIGHT)}
        if letter.lower() not in boxes:
            return ""
        return letter

    def _arm_space_hint(self):
        """The word was just requested. A one-second hold shows the next key."""
        self._cancel_hint()
        self._hint_pending = True
        self._hint_timer = GLib.timeout_add(HINT_MS, self._show_hint)

    def _show_hint(self):
        self._hint_timer = 0
        if not self._hint_pending or "space" not in self.down_names.values():
            self._hint_pending = False
            return False
        letter = self._hint_letter()
        if not letter:
            return False
        self.hint_key.set_letter(letter)
        self.hint_key.set_visible(True)
        return False

    def _refresh_hint(self):
        hint = getattr(self, "hint_key", None)
        if hint is None or not hint.get_visible():
            return
        letter = self._hint_letter()
        if not letter:
            hint.set_visible(False)
            return
        hint.set_letter(letter)

    def _cancel_hint(self):
        if self._hint_timer:
            GLib.source_remove(self._hint_timer)
            self._hint_timer = 0
        self._hint_pending = False
        hint = getattr(self, "hint_key", None)
        if hint is not None:
            hint.set_visible(False)

    def _login_next_character(self):
        session = self.practice
        if self.mode != "password" or session is None or session.finished:
            return ""
        expected = session.expected() if hasattr(session, "expected") else None
        if not expected or len(expected) != 1:
            return ""
        return expected

    def _press_login_ctrl(self):
        """Ctrl names the next character. Holding it shows the key, like Space does for a word."""
        character = self._login_next_character()
        speech = kids_password.spoken_feedback(character)
        if speech:
            self.speaker.say(speech)
        self._cancel_login_hint()
        self._login_hint_pending = True
        self._login_hint_timer = GLib.timeout_add(HINT_MS, self._show_login_hint)

    def _show_login_hint(self):
        self._login_hint_timer = 0
        if (
            not self._login_hint_pending
            or self.chord.armed
            or "ctrl" not in self.down_names.values()
        ):
            self._login_hint_pending = False
            return False
        character = self._login_next_character()
        if not character:
            return False
        self.login_hint.set_character(character)
        self.login_hint.set_visible(True)
        return False

    def _refresh_login_hint(self):
        hint = getattr(self, "login_hint", None)
        if hint is None or not hint.get_visible():
            return
        character = self._login_next_character()
        if not character:
            hint.set_visible(False)
            return
        hint.set_character(character)

    def _cancel_login_hint(self):
        if self._login_hint_timer:
            GLib.source_remove(self._login_hint_timer)
            self._login_hint_timer = 0
        self._login_hint_pending = False
        hint = getattr(self, "login_hint", None)
        if hint is not None:
            hint.set_visible(False)

    def _drop_keys(self):
        self._cancel_hint()
        self._cancel_login_hint()
        self.down_names.clear()
        # Keep suppressed_keys - they clear on release
        self.chord.reset()
        self._disarm_exit()

    def on_close_request(self, _window):
        if not self.allow_close:
            return True
        self.speaker.close()
        self._cancel_advance()
        if self.exit_timer:
            GLib.source_remove(self.exit_timer)
            self.exit_timer = 0
        if self.ring_timer:
            GLib.source_remove(self.ring_timer)
            self.ring_timer = 0
        self._restore_shortcuts()
        app = self.get_application()
        if self.idle_cookie and app is not None:
            app.uninhibit(self.idle_cookie)
            self.idle_cookie = 0
        return False

    def _on_map(self, *_args):
        self.is_window_active = False
        self.fullscreen()
        self._inhibit_shortcuts()
        self._inhibit_idle()
        self.speaker.warm()
        print("kids-typing: ready", file=sys.stderr, flush=True)

    def _on_unmap(self, *_args):
        self._restore_shortcuts()
        self.speaker.close()

    def _on_active(self, window, _pspec):
        if window.is_active():
            self.is_window_active = True
            self._inhibit_shortcuts()
            self._drop_keys()
        else:
            self.is_window_active = False
            self._drop_keys()

    def _inhibit_shortcuts(self):
        surface = self.get_surface()
        if surface is None or self.shortcuts_inhibited:
            return
        if not self._inhibit_checked:
            self._inhibit_checked = True
            supported = True
            if hasattr(surface, "get_capabilities"):
                caps = surface.get_capabilities()
                supported = bool(caps & Gdk.ToplevelCapabilities.INHIBIT_SHORTCUTS)
            self.inhibit_supported = supported
            print(
                f"kids-typing: shortcut inhibit supported={supported}",
                file=sys.stderr,
                flush=True,
            )
        try:
            surface.inhibit_system_shortcuts(None)
            self.shortcuts_inhibited = True
            print("kids-typing: system shortcuts inhibited", file=sys.stderr, flush=True)
        except Exception as exc:
            self.shortcuts_inhibited = False
            print(
                f"kids-typing: could not inhibit system shortcuts: {exc}",
                file=sys.stderr,
                flush=True,
            )

    def _restore_shortcuts(self):
        if not self.shortcuts_inhibited:
            return
        surface = self.get_surface()
        self.shortcuts_inhibited = False
        if surface is None:
            return
        try:
            surface.restore_system_shortcuts()
        except Exception as exc:
            print(f"kids-typing: could not restore shortcuts: {exc}", file=sys.stderr)

    def _inhibit_idle(self):
        if self.idle_cookie:
            return
        app = self.get_application()
        if app is None:
            return
        self.idle_cookie = app.inhibit(
            self,
            Gtk.ApplicationInhibitFlags.IDLE,
            "A child is learning to type",
        )
        print(
            f"kids-typing: idle inhibit cookie={self.idle_cookie}",
            file=sys.stderr,
            flush=True,
        )


def on_activate(app):
    win = app.get_active_window()
    if win is None:
        win = KidsWindow(app)
    win.present()


def main():
    GLib.set_prgname("kids-typing")
    GLib.set_application_name("Kids Keyboard")
    app = Gtk.Application(application_id="kids.typing")
    app.connect("activate", on_activate)
    raise SystemExit(app.run(sys.argv))


if __name__ == "__main__":
    main()
