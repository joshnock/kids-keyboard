#!/usr/bin/env python3
"""Open the window, exercise both modes, and prove only the chord closes it.

This takes over the screen for a few seconds, then quits on its own.
"""

import json
import os
import subprocess
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk

from kids_typing import KidsWindow, WATERMARK, word_picture_path
from kids_logic import WORDS
import kids_profiles
import kids_practice
import kids_password

# Window tests must never read or write this laptop's real keyring.
kids_password.use_memory_backend()


class FakeSpeaker:
    def __init__(self):
        self.said = []
        self.voices = []
        self.prepared = []
        self.letters = []
        self.warmed = []
        self.pending = None
        self.exclusive = False

    def say(self, text, on_done=None, exclusive=False, voice=None, fallback=True):
        self.said.append(text)
        self.voices.append(voice)
        self.pending = on_done
        self.exclusive = exclusive

    def prepare_word(self, text, letters=(), on_voices=None, on_done=None, on_fetch=None):
        self.prepared.append(text)
        self.letters = list(letters)
        if on_voices is not None:
            on_voices()
        if on_done is not None:
            on_done()

    def prepare_letters(self, voice, phrases, on_fetch=None, on_done=None):
        self.warmed.append((voice, list(phrases)))
        if on_done is not None:
            on_done()

    def stop(self):
        self.pending = None

    def close(self):
        self.stop()

    def warm(self):
        return None

    def finish(self):
        done = self.pending
        self.pending = None
        if done is not None:
            done()


def shoot(win, name):
    """Save the widget tree. grim hangs on this compositor, so render here."""
    path = f"/tmp/kids-typing-{name}.png"
    width = win.get_width()
    height = win.get_height()
    paintable = Gtk.WidgetPaintable.new(win)
    snap = Gtk.Snapshot()
    paintable.snapshot(snap, width, height)
    node = snap.to_node()
    if node is None or width <= 0 or height <= 0:
        raise RuntimeError(f"empty snapshot {width}x{height}")
    texture = win.get_native().get_renderer().render_texture(node, None)
    if not texture.save_to_png(path):
        raise RuntimeError(f"could not save {path}")
    print(f"SHOT {path} {texture.get_width()}x{texture.get_height()}", flush=True)


def active_window():
    try:
        raw = subprocess.check_output(["hyprctl", "activewindow", "-j"], text=True)
        return json.loads(raw)
    except (subprocess.CalledProcessError, json.JSONDecodeError, FileNotFoundError):
        return {}


def press(win, keyval, keycode):
    win.on_key_pressed(None, keyval, keycode, 0)


def release(win, keyval, keycode):
    win.on_key_released(None, keyval, keycode, 0)


def tap(win, keyval, keycode):
    press(win, keyval, keycode)
    release(win, keyval, keycode)


def finish_induction(win):
    """Finish the Apprentice welcome so the first word can start."""
    if getattr(win, "_induction_pending", False):
        win.speaker.finish()
        win.speaker.said.clear()
        if hasattr(win.speaker, "voices"):
            win.speaker.voices.clear()


def pump(seconds):
    """Run the GLib main loop so timers fire. time.sleep would freeze them."""
    import time

    context = GLib.MainContext.default()
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        context.iteration(False)


def letter_key(ch, upper=False):
    if upper:
        return Gdk.KEY_A + (ord(ch) - ord("a"))
    return Gdk.unicode_to_keyval(ord(ch))


def main():
    GLib.set_prgname("kids-typing-test")
    app = Gtk.Application(application_id="kids.typing.test")
    failed = {"v": True}

    def activate(_app):
        win = KidsWindow(app)
        win.speaker = FakeSpeaker()
        win._letters_ready()
        win.set_title("Kids Typing Test")
        win.present()

        def note_close(*_args):
            if win.allow_close:
                failed["v"] = False
                print("CHECKS_OK", flush=True)
            return False

        win.connect("close-request", note_close)

        def bail(message):
            print(message, flush=True)
            traceback.print_exc()
            win.allow_close = True
            app.quit()

        def watchdog():
            print("WATCHDOG_QUIT", flush=True)
            win.allow_close = True
            app.quit()
            return False

        GLib.timeout_add(12000, watchdog)

        def later(delay, fn):
            def wrapper():
                try:
                    fn()
                except Exception:
                    bail("CHECKS_FAILED")
                return False

            GLib.timeout_add(delay, wrapper)

        def phase_home():
            info = active_window()
            print(
                f"WINDOW class={info.get('class')} title={info.get('title')}",
                flush=True,
            )
            surface = win.get_surface()
            caps = surface.get_capabilities() if surface is not None else None
            print(f"CAPS {caps} supported={win.inhibit_supported}", flush=True)
            if not win.shortcuts_inhibited:
                raise RuntimeError("shortcuts were not inhibited")
            if not win.inhibit_supported:
                raise RuntimeError("compositor does not support shortcut inhibit")
            if win.on_close_request(win) is not True:
                raise RuntimeError("close was allowed before the chord")
            if WATERMARK not in win.watermark.get_text():
                raise RuntimeError(win.watermark.get_text())
            if win.back.get_visible():
                raise RuntimeError("Modes button is visible on the home screen")
            shoot(win, "home")
            later(150, phase_infant_logic)

        def phase_infant_logic():
            win.show_infant()
            win.speaker.said.clear()
            press(win, Gdk.KEY_b, 56)
            press(win, Gdk.KEY_b, 56)
            if win.letter.get_text() != "B" or win.letter_name.get_text() != "bee":
                raise RuntimeError(
                    f"infant showed {win.letter.get_text()} / {win.letter_name.get_text()}"
                )
            if win.speaker.said != ["B"]:
                raise RuntimeError(f"speech {win.speaker.said}")
            release(win, Gdk.KEY_b, 56)
            press(win, Gdk.KEY_Shift_L, 50)
            press(win, Gdk.KEY_Left, 113)
            if win.speaker.said != ["B"] or win.chord.progress != 1:
                raise RuntimeError("shift or arrow was treated as a letter")
            release(win, Gdk.KEY_Left, 113)
            release(win, Gdk.KEY_Shift_L, 50)
            tap(win, Gdk.KEY_Escape, 9)
            if win.mode != "home" or win.allow_close:
                raise RuntimeError("escape closed the app or stayed in infant mode")
            win.show_infant()
            tap(win, Gdk.KEY_a, 38)
            later(150, phase_infant_shot)

        def phase_infant_shot():
            shoot(win, "infant")
            phase_toddler_logic()

        def phase_toddler_logic():
            win.show_toddler()
            finish_induction(win)
            word = win.lesson.word
            if win.speaker.said != [word] or not win.hearing_word:
                raise RuntimeError(
                    f"word was not announced: {win.speaker.said} lock={win.hearing_word}"
                )
            if win.prompt.get_text() != "Listen":
                raise RuntimeError(win.prompt.get_text())
            tap(win, letter_key(word[0], upper=True), 300)
            if win.lesson.pos != 0 or len(win.speaker.said) != 1:
                raise RuntimeError("a key was accepted while the word was spoken")
            win.speaker.finish()
            if win.hearing_word or win.prompt.get_text() != "Your turn":
                raise RuntimeError("typing did not unlock after the word")
            wrong = "z" if word[0] != "z" else "q"
            before = len(win.speaker.said)
            tap(win, letter_key(wrong), 220)
            if win.lesson.pos != 0 or len(win.speaker.said) != before:
                raise RuntimeError("a wrong toddler key was accepted")
            for index, ch in enumerate(word):
                tap(win, letter_key(ch, upper=(index == 0)), 300 + ord(ch))
            if not win.lesson.finished:
                raise RuntimeError("word did not finish")
            if not win.speaker.said[-1].endswith(word):
                raise RuntimeError(win.speaker.said[-1])
            if win.prompt.get_text() != "Yes!":
                raise RuntimeError(win.prompt.get_text())
            later(150, phase_toddler_shot)

        def phase_toddler_shot():
            shoot(win, "toddler")
            phase_back_home()

        def phase_back_home():
            win.back.emit("clicked")
            if win.mode != "home":
                raise RuntimeError("Modes did not return home")
            later(100, phase_cancel_hold)

        def phase_cancel_hold():
            sequence = (
                (Gdk.KEY_Shift_L, 50),
                (Gdk.KEY_Control_L, 37),
                (Gdk.KEY_Super_L, 133),
                (Gdk.KEY_Return, 36),
            )
            win._drop_keys()
            press(win, Gdk.KEY_Control_L, 37)
            if win.chord.armed or win.chord.progress != 0:
                raise RuntimeError("chord armed out of order")
            release(win, Gdk.KEY_Control_L, 37)
            for keyval, keycode in sequence:
                press(win, keyval, keycode)
            if not win.chord.armed or "Keep holding" not in win.watermark.get_text():
                raise RuntimeError("chord did not arm")
            if "Command" not in win.watermark.get_text() or "Space" in win.watermark.get_text():
                raise RuntimeError("watermark lost the exit command")
            release(win, Gdk.KEY_Return, 36)
            if win.chord.armed or win.allow_close:
                raise RuntimeError("letting go did not cancel the exit")
            if win.mode != "settings":
                raise RuntimeError("releasing the chord did not open settings")
            if win.watermark.get_text() != WATERMARK:
                raise RuntimeError(win.watermark.get_text())
            for keyval, keycode in sequence:
                release(win, keyval, keycode)
            for keyval, keycode in sequence:
                press(win, keyval, keycode)
            if not win.chord.armed:
                raise RuntimeError("second chord did not arm")
            later(2300, phase_exit)

        def phase_exit():
            if not win.allow_close:
                raise RuntimeError("holding the chord for two seconds did not quit")
            failed["v"] = False
            print("CHECKS_OK", flush=True)
            app.quit()

        def wait_for_focus(tries=0):
            if win.is_active():
                later(0, phase_home)
                return False
            if tries == 8:
                subprocess.run(
                    [
                        "hyprctl",
                        "dispatch",
                        'hl.dsp.focus({ window = "class:kids\\\\.typing\\\\.test" })',
                    ],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            if tries > 25:
                raise RuntimeError("window never took keyboard focus")
            GLib.timeout_add(100, lambda: wait_for_focus(tries + 1))
            return False

        GLib.timeout_add(200, wait_for_focus)

    app.connect("activate", activate)
    app.run(None)
    if failed["v"]:
        print("CHECKS_FAILED", flush=True)
        raise SystemExit(1)


def main_logic():
    """Check word speech and the key lock without taking over the screen."""
    from kids_typing import Speaker

    app = Gtk.Application(application_id="kids.typing.logic")
    failed = {"v": None}

    def activate(_app):
        # No window is open, so hold the app until the checks finish.
        app.hold()

        def bail(message):
            failed["v"] = message
            print(message, flush=True)
            app.quit()

        speaker = Speaker()
        state = {"heard": False}

        def heard():
            state["heard"] = True

        speaker.say("cat", on_done=heard)

        def after_speech():
            if not state["heard"]:
                return True
            speaker.close()
            win = KidsWindow(app)
            win.fullscreen = lambda: None
            win._inhibit_shortcuts = lambda: None
            win._inhibit_idle = lambda: None
            win.is_window_active = True
            win.speaker = FakeSpeaker()
            win.speaker.warm = lambda: None
            try:
                win.show_toddler()
                finish_induction(win)
                word = win.lesson.word
                if win.speaker.said != [word] or not win.hearing_word:
                    raise RuntimeError(f"announce {win.speaker.said} lock={win.hearing_word}")
                if win.prompt.get_text() != "Listen":
                    raise RuntimeError(win.prompt.get_text())
                press(win, letter_key(word[0], upper=True), 300)
                press(win, Gdk.KEY_Escape, 9)
                press(win, Gdk.KEY_Shift_L, 50)
                if win.lesson.pos != 0 or win.mode != "toddler" or win.chord.progress != 0:
                    raise RuntimeError("keys were accepted while the word was spoken")
                release(win, letter_key(word[0], upper=True), 300)
                win.speaker.finish()
                if win.hearing_word or win.prompt.get_text() != "Your turn":
                    raise RuntimeError("word speech did not unlock typing")
                press(win, letter_key(word[0], upper=True), 300)
                if win.lesson.pos != 1:
                    raise RuntimeError("the letter did not count after the word")
                release(win, letter_key(word[0], upper=True), 300)
                # A key held across the end of the word must not type on its own.
                win.show_home()
                win.show_toddler()
                finish_induction(win)
                word = win.lesson.word
                press(win, letter_key(word[0]), 310)
                win.speaker.finish()
                if win.lesson.pos != 0:
                    raise RuntimeError("a key held during the word typed afterward")
                release(win, letter_key(word[0]), 310)
                press(win, letter_key(word[0]), 310)
                if win.lesson.pos != 1:
                    raise RuntimeError("the same key did not count after release")
            except Exception as exc:
                bail(str(exc))
                return False
            failed["v"] = ""
            print("LOGIC_OK", flush=True)
            app.quit()
            return False

        def timeout():
            if failed["v"] is None:
                bail("timed out waiting for speech")
            return False

        GLib.timeout_add(100, after_speech)
        GLib.timeout_add(5000, timeout)

    app.connect("activate", activate)
    app.run(["kids-typing-logic"])
    if failed["v"] is None:
        print("CHECKS_FAILED", flush=True)
        raise SystemExit(1)
    if failed["v"]:
        raise SystemExit(1)


def main_settings():
    """Open settings with the parent chord, without taking over the screen."""
    import kids_voice
    import shutil
    import tempfile

    # Keep profile writes off this laptop's real kids-typing data.
    temp_dir = tempfile.mkdtemp(prefix="kids-typing-settings-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    os.environ["XAI_API_KEY"] = "env-key-for-test"
    kids_voice.read_stored_api_key = lambda schema_name="kids.typing.XaiApiKey": "saved-other"
    saved = {}

    def fake_write(key, schema_name="kids.typing.XaiApiKey"):
        saved["key"] = key

    kids_voice.write_stored_api_key = fake_write
    app = Gtk.Application(application_id="kids.typing.settings")
    failed = {"v": None}

    def activate(_app):
        app.hold()
        try:
            win = KidsWindow(app)
            win.fullscreen = lambda: None
            win._inhibit_shortcuts = lambda: None
            win._inhibit_idle = lambda: None
            win.is_active = lambda: True
            win.is_window_active = True
            win.speaker.warm = lambda: None
            sequence = (
                (Gdk.KEY_Shift_L, 50),
                (Gdk.KEY_Control_L, 37),
                (Gdk.KEY_Super_L, 133),
                (Gdk.KEY_Return, 36),
            )
            for keyval, keycode in sequence:
                press(win, keyval, keycode)
            if not win.chord.armed or "Release for settings" not in win.watermark.get_text():
                raise RuntimeError(win.watermark.get_text())
            if not win.hold_ring.get_visible() or win.hold_ring.fraction != 0:
                raise RuntimeError(
                    f"ring visible={win.hold_ring.get_visible()} fraction={win.hold_ring.fraction}"
                )
            win._ring_started = GLib.get_monotonic_time() - 1000 * 1000
            if not win._tick_ring():
                raise RuntimeError("ring tick stopped")
            if not 0.45 < win.hold_ring.fraction < 0.6:
                raise RuntimeError(f"ring fraction {win.hold_ring.fraction}")
            release(win, Gdk.KEY_Return, 36)
            if win.hold_ring.get_visible():
                raise RuntimeError("hold ring stayed visible after release")
            if win.mode != "settings" or win.allow_close:
                raise RuntimeError(f"mode {win.mode} close {win.allow_close}")
            win.set_default_size(1280, 800)
            win.present()
            pump(0.3)
            for name in ("Sibling", "Cousin", "Neighbor"):
                kids_profiles.create_profile(win.profiles, name)
            kids_profiles.save_profiles(win.profiles, win.active_profile_index)
            win.show_settings()
            pump(0.3)
            if win.settings_tabs.get_visible_child_name() != "profiles":
                raise RuntimeError("settings did not open on the Profiles tab")
            win.show_settings_tab("settings")
            pump(0.2)
            if win.settings_tabs.get_visible_child_name() != "settings":
                raise RuntimeError("the Settings tab did not open")
            page = win.stack.get_child_by_name("settings")
            if win.get_height() > 800 or page.get_height() > 800:
                raise RuntimeError(
                    f"settings is {win.get_width()}x{win.get_height()} "
                    f"page {page.get_width()}x{page.get_height()}"
                )
            if win.get_width() > 1280:
                raise RuntimeError(f"settings width {win.get_width()} exceeds 1280")
            win.show_settings_tab("profiles")
            pump(0.2)
            if win.profiles_list.get_height() > 800:
                raise RuntimeError("the Profiles tab grew past 800 px")
            win.show_settings_tab("settings")
            for _attempt in range(20):
                pump(0.1)
                ok, bounds = win.key_entry.compute_bounds(win)
                if ok and bounds.size.width >= 600:
                    break
            for field in (win.key_entry, win.username_entry, win.password_entry):
                ok, bounds = field.compute_bounds(win)
                if not ok or bounds.size.width < 600 or bounds.size.width > 680:
                    raise RuntimeError(f"settings field width {bounds.size.width if ok else 'missing'}")
                center = bounds.origin.x + bounds.size.width / 2
                if abs(center - win.get_width() / 2) > 40:
                    raise RuntimeError(f"settings field was not centered at {center:.0f}")
            for control in (
                win.username_entry,
                win.password_entry,
                win.delete_password,
            ):
                control.grab_focus()
                pump(0.2)
                ok, bounds = control.compute_bounds(win)
                if not ok:
                    raise RuntimeError("settings control has no bounds")
                top = bounds.origin.y
                bottom = top + bounds.size.height
                if top < 0 or bottom > win.get_height() + 1:
                    raise RuntimeError(
                        f"settings control stayed off screen at {top:.0f}-{bottom:.0f}"
                    )
            win.username_entry.grab_focus()
            if win.on_key_pressed(None, Gdk.KEY_a, 38, 0) is not False:
                raise RuntimeError("a letter was stolen from the username field")
            win.on_key_released(None, Gdk.KEY_a, 38, 0)
            win.password_entry.grab_focus()
            if win.on_key_pressed(None, Gdk.KEY_b, 56, 0) is not False:
                raise RuntimeError("a letter was stolen from the password field")
            win.on_key_released(None, Gdk.KEY_b, 56, 0)
            if win.key_entry.get_text() != "env-key-for-test":
                raise RuntimeError(win.key_entry.get_text())
            note = win.key_note.get_text()
            if "environment variables" not in note or "override" not in note:
                raise RuntimeError(note)
            if "already saved" not in note:
                raise RuntimeError(note)
            if win.on_key_pressed(None, Gdk.KEY_x, 53, 0) is not False:
                raise RuntimeError("a letter was stolen from the key field")
            win.on_key_released(None, Gdk.KEY_x, 53, 0)
            if win.on_key_pressed(None, Gdk.KEY_space, 65, 0) is not False:
                raise RuntimeError("Space was stolen from the settings fields")
            win.on_key_released(None, Gdk.KEY_space, 65, 0)
            for keyval, keycode in sequence:
                release(win, keyval, keycode)
            win.show_home()
            for keyval, keycode in sequence:
                press(win, keyval, keycode)
            if not win.chord.armed or win.mode != "home":
                raise RuntimeError("the chord did not arm on the home screen")
            release(win, Gdk.KEY_Return, 36)
            if win.mode != "settings":
                raise RuntimeError("releasing the home chord did not open settings")
            for keyval, keycode in sequence:
                release(win, keyval, keycode)
            win.key_entry.set_text("override-key")
            win._save_key()
            if saved.get("key") != "override-key":
                raise RuntimeError(repr(saved))
            if win.speaker.library.api_key != "override-key":
                raise RuntimeError(win.speaker.library.api_key)
            if "keyring" not in win.key_note.get_text():
                raise RuntimeError(win.key_note.get_text())
            press(win, Gdk.KEY_Escape, 9)
            if win.mode != "home" or win.back.get_visible():
                raise RuntimeError("escape did not leave settings")
        except Exception as exc:
            failed["v"] = str(exc)
            print(exc, flush=True)
        else:
            failed["v"] = ""
            print("SETTINGS_OK", flush=True)
        app.quit()

    app.connect("activate", activate)
    try:
        app.run(["kids-typing-settings"])
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
    os.environ.pop("XAI_API_KEY", None)
    if failed["v"] is None:
        print("CHECKS_FAILED", flush=True)
        raise SystemExit(1)
    if failed["v"]:
        raise SystemExit(1)


def main_loading():
    """Check the Grok Voice loading page in a normal window, not fullscreen."""
    app = Gtk.Application(application_id="kids.typing.loading")
    failed = {"v": None}

    def activate(_app):
        app.hold()
        win = KidsWindow(app)
        win.is_window_active = True
        try:
            if win.mode != "loading" or win.stack.get_visible_child_name() != "loading":
                raise RuntimeError(f"opened on {win.mode}")
            if win.loading_mark.get_text() != "Grok Voice":
                raise RuntimeError(win.loading_mark.get_text())
            if win.loading_message.get_text() != "Loading Grok generated voice files.":
                raise RuntimeError(win.loading_message.get_text())
            if not win.has_css_class("loading") or win.loading_bar is None:
                raise RuntimeError("loading chrome is missing")
            press(win, Gdk.KEY_a, 38)
            press(win, Gdk.KEY_Escape, 9)
            if win.mode != "loading":
                raise RuntimeError("a key left the loading page early")
            win.fullscreen = lambda: None
            win._inhibit_shortcuts = lambda: None
            win._inhibit_idle = lambda: None
            win.speaker.warm = lambda: None
            win.present()

            def finish(tries=0):
                try:
                    if win.get_width() < 100:
                        if tries > 30:
                            raise RuntimeError("loading window did not map")
                        GLib.timeout_add(50, lambda: finish(tries + 1))
                        return False
                    try:
                        shoot(win, "loading")
                    except RuntimeError as exc:
                        if "empty snapshot" not in str(exc) or tries > 30:
                            raise
                        GLib.timeout_add(50, lambda: finish(tries + 1))
                        return False
                    win.show_settings()
                    win._letters_ready()
                    if win.mode != "settings":
                        raise RuntimeError("loading finished over the settings page")
                    win.mode = "loading"
                    win.stack.set_visible_child_name("loading")
                    win.add_css_class("loading")
                    win._letters_ready()
                    # First run shows theme picker, pick a theme to get to home
                    if win.mode == "theme_picker":
                        tap(win, Gdk.KEY_space, 65)
                    if win.mode != "home" or win.stack.get_visible_child_name() != "home":
                        raise RuntimeError("letters ready did not open home")
                    if win.has_css_class("loading") or win._loading_pulse:
                        raise RuntimeError("loading chrome stayed up")
                    if win.back.get_visible():
                        raise RuntimeError("Modes button is visible on the home screen")
                except Exception as exc:
                    failed["v"] = str(exc)
                    print(exc, flush=True)
                else:
                    failed["v"] = ""
                    print("LOADING_OK", flush=True)
                app.quit()
                return False

            GLib.timeout_add(50, finish)
            return
        except Exception as exc:
            failed["v"] = str(exc)
            print(exc, flush=True)
        app.quit()

    app.connect("activate", activate)
    app.run(["kids-typing-loading"])
    if failed["v"] is None:
        print("CHECKS_FAILED", flush=True)
        raise SystemExit(1)
    if failed["v"]:
        raise SystemExit(1)


class HoldSpeaker(FakeSpeaker):
    """Leaves the word's clips loading until the test says they are ready."""

    def __init__(self):
        super().__init__()
        self.on_voices = None
        self.on_done = None
        self.on_fetch = None
        self.on_letters_done = None
        self.on_letters_fetch = None
        self.picks = 0
        self.word_voice = ""

    def prepare_word(self, text, letters=(), on_voices=None, on_done=None, on_fetch=None):
        self.prepared.append(text)
        self.letters = list(letters)
        self.word_voice = "eve"
        self.on_voices = on_voices
        self.on_done = on_done
        self.on_fetch = on_fetch

    def prepare_letters(self, voice, phrases, on_fetch=None, on_done=None):
        self.warmed.append((voice, list(phrases)))
        self.word_voice = voice
        self.on_letters_fetch = on_fetch
        self.on_letters_done = on_done

    def random_voice(self, text, choose=None):
        self.picks += 1
        return "ara" if self.picks == 1 else "leo"


def _letters_disabled(win):
    child = win.letter_row.get_first_child()
    if child is None:
        return False
    while child is not None:
        if not child.has_css_class("disabled"):
            return False
        child = child.get_next_sibling()
    return True


def _check_hint_paint(hint, letter):
    """The next key is coral. The laptop keyboard around it stays faint."""
    import cairo

    from kids_typing import HINT_HEIGHT, HINT_WIDTH, hint_key_boxes, hint_keys

    width, height = HINT_WIDTH, HINT_HEIGHT
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    ctx = cairo.Context(surface)
    hint.set_letter(letter)
    hint._draw(None, ctx, width, height)
    boxes = hint_key_boxes(width, height)
    keys = hint_keys(width, height)
    labeled = {legend for legend, *_rest in keys if legend}
    if any(legend.isalpha() and legend != legend.upper() for legend in labeled):
        raise RuntimeError("a letter key was not uppercase")
    folded = {legend.lower() for legend in labeled}
    if set("abcdefghijklmnopqrstuvwxyz0123456789") - folded:
        raise RuntimeError("the hint is missing a letter or number")
    if any(legend in labeled for legend in "-[];',./`"):
        raise RuntimeError("a punctuation key was labeled")
    blanks = [key for key in keys if not key[0]]
    if len(blanks) < 15:
        raise RuntimeError("the hint is missing the blank laptop keys")

    def sample(x, y):
        px = int(x)
        py = int(y)
        stride = surface.get_stride()
        data = surface.get_data()
        index = py * stride + px * 4
        blue, green, red, alpha = data[index : index + 4]
        return red, green, blue, alpha

    def sample_box(box):
        x, y, _w, _h = box
        return sample(x + 8, y + 14)

    target = sample_box(boxes[letter.upper()])
    other = "Q" if letter.upper() != "Q" else "M"
    ghost = sample_box(boxes[other])
    number = sample_box(boxes["5"])
    if target[0] < 180 or target[1] > 140 or target[3] < 200:
        raise RuntimeError(f"target key {letter} painted {target}")
    if ghost[3] < 40 or ghost[3] > 70 or (ghost[0] > 180 and ghost[1] < 120):
        raise RuntimeError(f"ghost key {other} painted {ghost}")
    if number[3] > 70:
        raise RuntimeError(f"number key painted {number}")
    _legend, x, y, key_w, key_h = max(blanks, key=lambda key: key[3])
    edge = sample(x + 8, y + 14)
    middle = sample(x + key_w / 2, y + key_h / 2)
    if abs(edge[3] - middle[3]) > 12 or edge[3] > 70:
        raise RuntimeError(f"the space bar drew a symbol {edge} {middle}")


def _orange_pixels(surface):
    count = 0
    stride = surface.get_stride()
    data = surface.get_data()
    for y in range(surface.get_height()):
        row = y * stride
        for x in range(surface.get_width()):
            offset = row + x * 4
            blue, green, red, _alpha = data[offset : offset + 4]
            if red > 180 and green < 140 and blue < 40:
                count += 1
    return count


def test_word_pictures():
    """Verify every word has a picture file and can be loaded."""
    missing = []
    for word in WORDS:
        path = word_picture_path(word)
        if path is None:
            missing.append(word)
        elif not os.path.isfile(path):
            missing.append(f"{word} (path exists but file missing: {path})")
    if missing:
        raise RuntimeError(f"Missing picture files: {', '.join(missing)}")
    print(f"All {len(WORDS)} word pictures are present", flush=True)


def main_toddler():
    """Check word loading and Space without taking over the screen."""
    from kids_logic import letter_speech, word_voice_phrases

    app = Gtk.Application(application_id="kids.typing.toddler")
    failed = {"v": None}

    def activate(_app):
        app.hold()
        win = KidsWindow(app)
        win.fullscreen = lambda: None
        win._inhibit_shortcuts = lambda: None
        win._inhibit_idle = lambda: None
        win.is_active = lambda: True
        win.is_window_active = True
        win.speaker = HoldSpeaker()
        win.speaker.warm = lambda: None
        try:
            # Earlier CI steps share this data directory and may have saved
            # word progress. Reset so this check starts as a new Apprentice.
            kids_profiles.reset_stats(win.active_profile)
            kids_profiles.save_profiles(win.profiles, win.active_profile_index)
            win.show_toddler()
            welcome = kids_practice.apprentice_induction_message()
            if not win._induction_pending or not win.rank_celebration.get_visible():
                raise RuntimeError("a new profile did not get the Apprentice welcome")
            if win.rank_celebration.get_text() != welcome:
                raise RuntimeError(win.rank_celebration.get_text())
            if win.speaker.said != [welcome]:
                raise RuntimeError(f"induction speech {win.speaker.said}")
            if win.speaker.prepared:
                raise RuntimeError("the first word started before the welcome finished")
            if not win.active_profile.apprentice_welcomed:
                raise RuntimeError("the welcome flag was not saved")
            loaded, _index = kids_profiles.load_profiles()
            if not loaded[win.active_profile_index].apprentice_welcomed:
                raise RuntimeError("the welcome flag was not written to disk")
            press(win, Gdk.KEY_c, 54)
            if win.lesson.pos != 0:
                raise RuntimeError("a key counted during the Apprentice welcome")
            release(win, Gdk.KEY_c, 54)
            win.speaker.finish()
            if win._induction_pending or win.rank_celebration.get_visible():
                raise RuntimeError("the welcome banner stayed up after its speech")
            word = win.lesson.word
            if win.speaker.prepared != [word]:
                raise RuntimeError("the first word did not start after the welcome")
            win.show_home()
            win.speaker.said.clear()
            win.speaker.voices.clear()
            win.speaker.prepared.clear()
            win.show_toddler()
            if win._induction_pending or win.rank_celebration.get_visible():
                raise RuntimeError("the Apprentice welcome showed a second time")
            finish_induction(win)
            win.speaker.said.clear()
            word = win.lesson.word
            phrases = word_voice_phrases(word)
            speaker = win.speaker
            page = win.stack.get_child_by_name("toddler")
            if speaker.prepared != [word] or speaker.said:
                raise RuntimeError(f"prepared {speaker.prepared} said {speaker.said}")
            if speaker.letters != phrases:
                raise RuntimeError(f"word phrases {speaker.letters}")
            if not win.waiting_voice or win.hearing_word:
                raise RuntimeError("the word was spoken before its clips were ready")
            if win.mode != "toddler" or win.stack.get_visible_child_name() != "toddler":
                raise RuntimeError("cached word left the toddler page")
            if hasattr(win, "randomizer"):
                raise RuntimeError("voice bubbles are still on the window")
            if win.prompt.get_parent() is not page or win.letter_row.get_parent() is not page:
                raise RuntimeError("the word page is missing its letters")
            if win.word_bar.get_parent() is not page or win.word_bar.get_visible():
                raise RuntimeError("the progress bar was showing before a download")
            press(win, letter_key(word[0]), 300)
            release(win, letter_key(word[0]), 300)
            if win.lesson.pos != 0 or speaker.said:
                raise RuntimeError("a letter was accepted while clips were loading")
            speaker.on_fetch()
            if win.mode != "toddler" or win.stack.get_visible_child_name() != "toddler":
                raise RuntimeError("word loading left the toddler page")
            if not win.word_bar.get_visible() or win.has_css_class("loading"):
                raise RuntimeError("the word bar did not replace the loading page")
            if not _letters_disabled(win):
                raise RuntimeError("letters stayed active while clips loaded")
            import cairo

            surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 280, 10)
            ctx = cairo.Context(surface)
            ctx.set_source_rgb(1, 0.953, 0.875)
            ctx.paint()
            win.word_bar.phase = 0.45
            win.word_bar._draw(None, ctx, 280, 10)
            if _orange_pixels(surface) < 200:
                raise RuntimeError("the progress bar did not paint under the word")
            press(win, letter_key(word[0]), 300)
            release(win, letter_key(word[0]), 300)
            press(win, Gdk.KEY_space, 65)
            release(win, Gdk.KEY_space, 65)
            press(win, Gdk.KEY_Escape, 9)
            release(win, Gdk.KEY_Escape, 9)
            if speaker.said or speaker.picks or win.lesson.pos != 0 or win.mode != "toddler":
                raise RuntimeError("loading accepted a key")
            speaker.on_voices()
            if win.word_bar.get_visible() or _letters_disabled(win):
                raise RuntimeError("the word stayed dim after its clips were ready")
            if speaker.said != [word] or speaker.voices != ["eve"] or not speaker.exclusive:
                raise RuntimeError(f"announced {speaker.said} {speaker.voices}")
            if not win.hearing_word or win.prompt.get_text() != "Listen":
                raise RuntimeError("the word did not lock typing")
            press(win, letter_key(word[0]), 300)
            release(win, letter_key(word[0]), 300)
            if speaker.said != [word] or win.lesson.pos != 0:
                raise RuntimeError("keys were accepted while the word was spoken")
            speaker.finish()
            if win.hearing_word or win.prompt.get_text() != "Your turn":
                raise RuntimeError("typing did not unlock after the word")
            speaker.on_voices()
            if speaker.said != [word]:
                raise RuntimeError("the word was announced twice")
            speaker.on_done()
            if win.preparing_word:
                raise RuntimeError("the word was still preparing")
            press(win, Gdk.KEY_space, 65)
            release(win, Gdk.KEY_space, 65)
            if speaker.said != [word] or speaker.warmed != [("ara", phrases)]:
                raise RuntimeError(f"space spoke early {speaker.said} {speaker.warmed}")
            speaker.on_voices()
            if speaker.said != [word]:
                raise RuntimeError("the old voice spoke after space")
            if win.word_bar.get_visible() or _letters_disabled(win):
                raise RuntimeError("space replay showed the loading bar")
            if speaker.on_letters_fetch is not None:
                speaker.on_letters_fetch()
            if win.mode != "toddler" or win.word_bar.get_visible() or _letters_disabled(win):
                raise RuntimeError("space replay showed the loading bar")
            speaker.on_letters_done()
            if win.word_bar.get_visible() or _letters_disabled(win):
                raise RuntimeError("the reroll left the loading bar up")
            if speaker.voices != ["eve", "ara"] or win.mode != "toddler":
                raise RuntimeError(f"reroll voice {speaker.voices} mode {win.mode}")
            speaker.finish()
            press(win, Gdk.KEY_space, 65)
            release(win, Gdk.KEY_space, 65)
            if speaker.warmed[-1][0] != "leo" or len(speaker.said) != 2:
                raise RuntimeError(f"second space {speaker.said} {speaker.warmed}")
            speaker.on_letters_done()
            if speaker.voices != ["eve", "ara", "leo"]:
                raise RuntimeError(f"second space voice {speaker.voices}")
            speaker.finish()
            for keyval, keycode in (
                (Gdk.KEY_Shift_L, 50),
                (Gdk.KEY_Control_L, 37),
                (Gdk.KEY_Super_L, 133),
            ):
                press(win, keyval, keycode)
            press(win, Gdk.KEY_space, 65)
            if win.chord.progress != 3 or win.chord.armed:
                raise RuntimeError(f"space changed the chord {win.chord.progress}")
            if speaker.picks != 3 or speaker.warmed[-1][0] != "leo":
                raise RuntimeError(f"space did not repeat the word {speaker.picks} {speaker.warmed}")
            release(win, Gdk.KEY_space, 65)
            speaker.on_letters_done()
            speaker.finish()
            for keyval, keycode in (
                (Gdk.KEY_Super_L, 133),
                (Gdk.KEY_Control_L, 37),
                (Gdk.KEY_Shift_L, 50),
            ):
                release(win, keyval, keycode)
            if win.mode != "toddler":
                raise RuntimeError("releasing an unfinished chord left toddler mode")
            started = win._word_started_at
            wrong = "z" if word[0] != "z" else "q"
            press(win, letter_key(wrong), 220)
            release(win, letter_key(wrong), 220)
            if win._word_mistakes != 1 or started is None or win.lesson.pos != 0:
                raise RuntimeError("a wrong key was not counted for this word")
            press(win, Gdk.KEY_space, 65)
            release(win, Gdk.KEY_space, 65)
            speaker.on_letters_done()
            speaker.finish()
            if win._word_mistakes != 1 or win._word_started_at != started:
                raise RuntimeError("replaying the word reset the attempt")
            press(win, letter_key(word[0]), 300)
            if win.lesson.pos != 1:
                raise RuntimeError("the letter did not count after space")
            if speaker.voices[-1] != "leo" or speaker.said[-1] != letter_speech(word[0]):
                raise RuntimeError(f"letter voice {speaker.said} {speaker.voices}")
            _check_hint_paint(win.hint_key, word[win.lesson.pos])
            press(win, Gdk.KEY_space, 65)
            if win.hint_key.get_visible():
                raise RuntimeError("the hint showed before a second")
            if speaker.picks != 5 or len(speaker.warmed) != 5:
                raise RuntimeError(
                    f"space did not say the word {speaker.picks} {len(speaker.warmed)}"
                )
            if speaker.said[-1] != letter_speech(word[0]):
                raise RuntimeError("space said the word before its voice was ready")
            voices_before = list(speaker.voices)
            said_before = list(speaker.said)
            warmed_before = len(speaker.warmed)

            def peek():
                failed["early"] = win.hint_key.get_visible()
                return False

            def after_hold():
                try:
                    if failed.get("early"):
                        raise RuntimeError("the hint showed too soon")
                    if not win.hint_key.get_visible():
                        raise RuntimeError("holding space did not show the hint")
                    if win.hint_key.letter != word[win.lesson.pos]:
                        raise RuntimeError(f"hint letter {win.hint_key.letter}")
                    release(win, Gdk.KEY_space, 65)
                    if win.hint_key.get_visible():
                        raise RuntimeError("the hint stayed after space")
                    if (
                        speaker.voices != voices_before
                        or speaker.said != said_before
                        or len(speaker.warmed) != warmed_before
                        or speaker.picks != 5
                    ):
                        raise RuntimeError("releasing space said the word again")
                except Exception as exc:
                    failed["v"] = str(exc)
                    print(exc, flush=True)
                else:
                    failed["v"] = ""
                    print("TODDLER_OK", flush=True)
                app.quit()
                return False

            GLib.timeout_add(250, peek)
            GLib.timeout_add(1100, after_hold)
            return
        except Exception as exc:
            failed["v"] = str(exc)
            print(exc, flush=True)
        app.quit()

    app.connect("activate", activate)
    app.run(["kids-typing-toddler"])
    if failed["v"] is None:
        print("CHECKS_FAILED", flush=True)
        raise SystemExit(1)
    if failed["v"]:
        raise SystemExit(1)


def main_focus():
    """Regression test: keys from other windows should not be processed."""
    GLib.set_prgname("kids-typing-focus-test")
    app = Gtk.Application(application_id="kids.typing.focus.test")
    failed = {"v": None}

    def activate(_app):
        app.hold()
        try:
            win = KidsWindow(app)
            win.fullscreen = lambda: None
            win._inhibit_shortcuts = lambda: None
            win._inhibit_idle = lambda: None
            win.is_active = lambda: True
            win.speaker = FakeSpeaker()
            win.speaker.warm = lambda: None
            win._letters_ready()
            win.set_title("Kids Typing Focus Test")
            
            # Simulate keys being pressed while window is inactive
            win.is_window_active = False
            win.show_infant()
            
            # Try to press a key while inactive
            press(win, Gdk.KEY_a, 38)
            if win.speaker.said:
                raise RuntimeError(f"Inactive window processed key: {win.speaker.said}")
            if win.letter.get_text() != "":
                raise RuntimeError(f"Inactive window showed letter: {win.letter.get_text()}")
            
            # Simulate window becoming active with keys already held
            win.is_window_active = True
            win._on_active(win, None)
            
            # The key should still be ignored because it was already down
            if win.speaker.said:
                raise RuntimeError(f"Window processed key held from before active: {win.speaker.said}")
            
            # Test that key repeats are also ignored (simulating auto-repeat)
            press(win, Gdk.KEY_a, 38)
            if win.speaker.said:
                raise RuntimeError(f"Window processed repeat of held key: {win.speaker.said}")
            
            # Release the key that was held before activation
            release(win, Gdk.KEY_a, 38)
            
            # Now press a new key while active - this should work
            press(win, Gdk.KEY_b, 56)
            if "B" not in win.speaker.said:
                raise RuntimeError(f"Active window did not process new key: {win.speaker.said}")
            if win.letter.get_text() != "B":
                raise RuntimeError(f"Active window did not show B: {win.letter.get_text()}")
            release(win, Gdk.KEY_b, 56)
            
            # Test toddler mode
            win.show_toddler()
            finish_induction(win)
            # Finish the word announcement to unlock typing
            win.speaker.finish()
            win.speaker.said.clear()
            
            # Simulate going inactive
            win.is_window_active = False
            
            # Try to type while inactive
            ch = win.lesson.word[0] if win.lesson else 'a'
            press(win, letter_key(ch), 38)
            if win.speaker.said:
                raise RuntimeError(f"Inactive toddler processed key: {win.speaker.said}")
            release(win, letter_key(ch), 38)
            
            # Become active again
            win.is_window_active = True
            win._on_active(win, None)
            
            # Type the correct letter
            ch = win.lesson.word[0] if win.lesson else 'a'
            press(win, letter_key(ch), 38)
            if not win.speaker.said:
                raise RuntimeError("Active toddler did not process key")
            release(win, letter_key(ch), 38)
            
            # Test that the exit chord still works when active
            win.speaker.said.clear()
            press(win, Gdk.KEY_Shift_L, 50)
            press(win, Gdk.KEY_Control_L, 37)
            press(win, Gdk.KEY_Super_L, 133)
            press(win, Gdk.KEY_Return, 36)
            
            if not win.chord.armed:
                raise RuntimeError("Exit chord did not arm while active")
            
            # Clean up
            release(win, Gdk.KEY_Return, 36)
            release(win, Gdk.KEY_Super_L, 133)
            release(win, Gdk.KEY_Control_L, 37)
            release(win, Gdk.KEY_Shift_L, 50)
            
            failed["v"] = ""
            print("FOCUS_OK", flush=True)
        except Exception as exc:
            failed["v"] = str(exc)
            print(f"FOCUS_FAILED: {exc}", flush=True)
            traceback.print_exc()
        app.quit()
    
    app.connect("activate", activate)
    app.run(["kids-typing-focus"])
    if failed["v"] is None or failed["v"]:
        raise SystemExit(1)


def main_profiles():
    """Test profiles: picker on first run, theme persistence, create/rename/switch, stars."""
    import tempfile
    import shutil
    
    # Use temporary XDG_DATA_HOME
    temp_dir = tempfile.mkdtemp(prefix="kids-typing-test-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    
    try:
        GLib.set_prgname("kids-typing-profiles-test")
        app = Gtk.Application(application_id="kids.typing.profiles.test")
        failed = {"v": None}
        
        def activate(_app):
            try:
                # Test 1: First run shows theme picker
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                
                # Simulate letters ready - should go to picker, not home
                win._letters_ready()
                
                if win.mode != "theme_picker":
                    raise RuntimeError(f"First run should show theme picker, got {win.mode}")
                
                # Test window size - must fit 1280x800 screen
                win_width = win.get_width()
                win_height = win.get_height()
                if win_width > 1280 or win_height > 800:
                    raise RuntimeError(
                        f"Window {win_width}x{win_height} exceeds 1280x800 screen on theme picker"
                    )
                
                if win.selected_theme_index != 0:
                    raise RuntimeError(f"Initial selection should be 0, got {win.selected_theme_index}")
                
                # Test 2: Navigate picker with arrow keys
                press(win, Gdk.KEY_Right, 114)
                if win.selected_theme_index != 1:
                    raise RuntimeError(f"Right arrow should move to 1, got {win.selected_theme_index}")
                release(win, Gdk.KEY_Right, 114)
                
                # Test 3: Navigate with letter key
                tap(win, letter_key("a"), 38)
                if win.selected_theme_index != 2:
                    raise RuntimeError(f"Letter should move to 2, got {win.selected_theme_index}")
                
                # Test 4: Pick theme with Space
                tap(win, Gdk.KEY_space, 65)
                if win.mode != "home":
                    raise RuntimeError(f"Should go to home after picking, got {win.mode}")
                
                # Reload profiles to verify persistence
                profiles, active_idx = kids_profiles.load_profiles()
                profile = kids_profiles.get_active_profile(profiles, active_idx)
                if profile.theme != "90s":
                    raise RuntimeError(f"Theme should persist as 90s, got {profile.theme}")
                
                # Test 5: Settings profile management
                win.show_settings()
                if win.mode != "settings":
                    raise RuntimeError(f"Should be in settings, got {win.mode}")
                
                # Test window size on settings screen
                win_width = win.get_width()
                win_height = win.get_height()
                if win_width > 1280 or win_height > 800:
                    raise RuntimeError(
                        f"Window {win_width}x{win_height} exceeds 1280x800 screen on settings"
                    )
                
                initial_count = len(win.profiles)
                
                # Create new profile
                new_idx = kids_profiles.create_profile(win.profiles, "Test Child")
                win.active_profile_index = new_idx
                win.active_profile = kids_profiles.get_active_profile(win.profiles, new_idx)
                kids_profiles.save_profiles(win.profiles, win.active_profile_index)
                
                if len(win.profiles) != initial_count + 1:
                    raise RuntimeError(f"Should have {initial_count + 1} profiles, got {len(win.profiles)}")
                
                # Rename profile
                kids_profiles.rename_profile(win.profiles, new_idx, "Renamed Child")
                if win.profiles[new_idx].name != "Renamed Child":
                    raise RuntimeError(f"Profile should be renamed, got {win.profiles[new_idx].name}")
                
                # Switch profile
                win._switch_profile(0)
                if win.active_profile_index != 0:
                    raise RuntimeError(f"Should switch to profile 0, got {win.active_profile_index}")
                
                # Delete the new profile
                win._delete_profile(new_idx)
                if len(win.profiles) != initial_count:
                    raise RuntimeError(f"Should be back to {initial_count} profiles, got {len(win.profiles)}")

                # Reset stats asks first, with Cancel focused, then clears progress.
                profile = win.active_profile
                profile.completed_words = 8
                profile.word_stats = {"cat": {"attempts": 2}}
                profile.word_level = 8
                profile.word_tier = 2
                profile.practice_count = 8
                profile.password_stage = 2
                profile.password_streak = 3
                profile.password_best = 4
                profile.username_stage = 1
                profile.username_streak = 2
                profile.username_best = 5
                kept = (profile.name, profile.id, profile.theme, profile.difficulty)
                kids_profiles.save_profiles(win.profiles, win.active_profile_index)
                win.show_settings()
                win._reset_stats_dialog(win.active_profile_index)
                pump(0.2)
                focus = win.reset_stats_dialog.get_focus()
                if focus is not win.reset_stats_cancel:
                    raise RuntimeError("reset confirmation did not focus Cancel")
                win.reset_stats_cancel.emit("clicked")
                pump(0.1)
                if win.active_profile.completed_words != 8:
                    raise RuntimeError("Cancel cleared the stars")
                win._reset_stats_dialog(win.active_profile_index)
                pump(0.2)
                win.reset_stats_confirm.emit("clicked")
                pump(0.1)
                profile = win.active_profile
                if (
                    profile.completed_words
                    or profile.word_stats
                    or profile.word_level != 1
                    or profile.word_tier != 1
                    or profile.practice_count
                    or profile.password_stage
                    or profile.password_streak
                    or profile.password_best
                    or profile.username_stage
                    or profile.username_streak
                    or profile.username_best
                    or profile.apprentice_welcomed
                ):
                    raise RuntimeError("Reset stats left practice progress behind")
                if (profile.name, profile.id, profile.theme, profile.difficulty) != kept:
                    raise RuntimeError("Reset stats changed the profile identity")
                
                # Test 6: Stars incrementing
                win.show_toddler()
                if not win._induction_pending or not win.rank_celebration.get_visible():
                    raise RuntimeError("reset profile did not get the Apprentice welcome")
                if win.speaker.said[-1] != kids_practice.apprentice_induction_message():
                    raise RuntimeError(f"induction speech {win.speaker.said}")
                if win.speaker.prepared:
                    raise RuntimeError("the first word started before the welcome finished")
                win.speaker.finish()
                if win._induction_pending or win.rank_celebration.get_visible():
                    raise RuntimeError("welcome stayed up after its speech")
                win.speaker.finish()  # Finish word announcement
                
                initial_stars = win.active_profile.completed_words
                
                # Complete a word
                word = win.lesson.word
                for ch in word:
                    tap(win, letter_key(ch), 300 + ord(ch))
                
                if win.active_profile.completed_words != initial_stars + 1:
                    raise RuntimeError(
                        f"Stars should increment to {initial_stars + 1}, got {win.active_profile.completed_words}"
                    )
                
                # Verify star count updates
                expected_text = f"⭐ {win.active_profile.completed_words}"
                if win.star_count.get_text() != expected_text:
                    raise RuntimeError(f"Star count should show '{expected_text}', got '{win.star_count.get_text()}'")
                
                # Test 7: Celebration at milestone
                # Set to 9 completed, then complete one more
                win.active_profile.completed_words = 9
                kids_profiles.save_profiles(win.profiles, win.active_profile_index)
                win._update_star_count()
                
                win._advance_word()
                win.speaker.finish()
                word = win.lesson.word
                for ch in word:
                    tap(win, letter_key(ch), 300 + ord(ch))
                
                if win.active_profile.completed_words != 10:
                    raise RuntimeError(f"Should have 10 stars, got {win.active_profile.completed_words}")
                
                # Celebration should be visible
                if not win.celebration.get_visible():
                    raise RuntimeError("Celebration should be visible at milestone")

                # Unlock waits for the finished word, then for the level line.
                pool = kids_practice.unlocked_words(1)
                target = pool[-1]
                stats = {
                    word: kids_practice.normalize_entry(
                        {"attempts": 3, "box": kids_practice.KNOWN_BOX, "due": 99}
                    )
                    for word in pool[:-1]
                }
                stats[target] = kids_practice.normalize_entry(
                    {"attempts": 2, "box": kids_practice.KNOWN_BOX - 1, "due": 0}
                )
                win.active_profile.word_stats = stats
                win.active_profile.word_level = 1
                win.active_profile.word_tier = 1
                win.celebration.set_visible(False)
                win._cancel_advance()
                win.lesson = win.lesson.__class__(
                    [target],
                    lambda items: None,
                    next_word=win._pick_practice_word,
                )
                win._announce_word()
                win.speaker.finish()
                for ch in target:
                    tap(win, letter_key(ch), 300 + ord(ch))
                if win.active_profile.word_level != 2:
                    raise RuntimeError(
                        f"level stayed {win.active_profile.word_level}"
                    )
                if win.celebration.get_visible():
                    raise RuntimeError("unlock banner appeared before the word finished speaking")
                if win.lesson.word != target or not win.lesson.finished:
                    raise RuntimeError("unlock advanced before the word finished speaking")
                win.speaker.finish()
                if win.celebration.get_text() != "Wordsmith Level 2! New words unlocked!":
                    raise RuntimeError(win.celebration.get_text())
                if not win.celebration.get_visible():
                    raise RuntimeError("unlock banner stayed hidden")
                if "Wordsmith Level 2! New words unlocked!" not in win.speaker.said:
                    raise RuntimeError(f"unlock was not spoken: {win.speaker.said}")
                if win.lesson.word != target:
                    raise RuntimeError("unlock advanced before the level line finished")
                # finish() is the same callback silent playback uses.
                win.speaker.finish()
                pump(1.8)
                if win.lesson.word == target:
                    raise RuntimeError("unlock did not advance after the level line")
                loaded, _index = kids_profiles.load_profiles()
                if loaded[win.active_profile_index].word_level != 2:
                    raise RuntimeError("unlocked level was not saved")
                
                failed["v"] = ""
                print("PROFILES_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"PROFILES_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()
        
        app.connect("activate", activate)
        app.run(["kids-typing-profiles"])
        
        if failed["v"] is None or failed["v"]:
            raise SystemExit(1)
    
    finally:
        # Clean up temp directory
        try:
            shutil.rmtree(temp_dir)
        except:
            pass


def main_difficulty():
    """Test difficulty selection and letter casing."""
    import tempfile
    import shutil
    
    # Use temporary XDG_DATA_HOME
    temp_dir = tempfile.mkdtemp(prefix="kids-typing-difficulty-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    
    try:
        GLib.set_prgname("kids-typing-difficulty-test")
        app = Gtk.Application(application_id="kids.typing.difficulty.test")
        failed = {"v": None}
        
        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                
                # Pick a theme first
                tap(win, Gdk.KEY_space, 65)
                if win.mode != "home":
                    raise RuntimeError(f"Should be on home after theme picker, got {win.mode}")
                
                # Test window size on home (modes) screen - must fit 1280x800
                win_width = win.get_width()
                win_height = win.get_height()
                if win_width > 1280 or win_height > 800:
                    raise RuntimeError(
                        f"Window {win_width}x{win_height} exceeds 1280x800 screen on modes screen"
                    )
                
                # Home cards follow the 1280x800 mockup when Login is hidden.
                win.fullscreen = lambda: None
                win.set_default_size(1280, 800)
                win.present()
                for _attempt in range(20):
                    pump(0.1)
                    ok, bounds = win.infant_button_box.compute_bounds(win)
                    if ok and bounds.size.width >= 250:
                        break
                def _box(widget):
                    ok, bounds = widget.compute_bounds(win)
                    if not ok:
                        raise RuntimeError("home card has no bounds")
                    return bounds
                infant = _box(win.infant_button_box)
                toddler = _box(win.toddler_group)
                arcade = _box(win.arcade_button_box)
                if not (250 <= infant.size.width <= 290):
                    raise RuntimeError(f"Infant card width {infant.size.width}")
                if not (520 <= toddler.size.width <= 580):
                    raise RuntimeError(f"Toddler card width {toddler.size.width}")
                if win.password_button_box.get_visible():
                    raise RuntimeError("Login showed before a student ID or password was saved")
                if arcade.size.height < 560:
                    raise RuntimeError(f"Arcade did not fill the right column, height {arcade.size.height}")
                tile = _box(win.difficulty_tiles[0])
                if not (140 <= tile.size.width <= 170 and 135 <= tile.size.height <= 165):
                    raise RuntimeError(
                        f"difficulty tile {tile.size.width}x{tile.size.height}"
                    )
                tile_parent = win.difficulty_tiles[0].get_parent()
                if (
                    tile_parent is None
                    or tile_parent.get_parent() is not win.toddler_button_box.get_parent()
                ):
                    raise RuntimeError("Toddler button and difficulty strip are not siblings")

                # Check difficulty tiles are present
                if len(win.difficulty_tiles) != 3:
                    raise RuntimeError(f"Should have 3 difficulty tiles, got {len(win.difficulty_tiles)}")
                
                # Check that notes are present
                for i, tile in enumerate(win.difficulty_tiles):
                    # Count labels in the tile (example, caption, note)
                    children_count = 0
                    child = tile.get_first_child()
                    while child:
                        if isinstance(child, Gtk.Label):
                            children_count += 1
                        child = child.get_next_sibling()
                    
                    if children_count != 3:
                        raise RuntimeError(f"Tile {i} should have 3 labels (example, caption, note), got {children_count}")
                
                # Test keyboard navigation - should start with beginner selected
                if win.selected_difficulty != 0:
                    raise RuntimeError(f"Should start with beginner (0), got {win.selected_difficulty}")
                
                # Check that beginner tile has selected CSS class at startup
                beginner_tile = win.difficulty_tiles[0]
                if not beginner_tile.has_css_class("selected"):
                    raise RuntimeError("Beginner tile should have 'selected' class at startup")
                
                # Navigate to toddler mode and difficulty strip
                press(win, Gdk.KEY_Down, 116)
                release(win, Gdk.KEY_Down, 116)
                if win.home_focus != "difficulty":
                    raise RuntimeError(f"Down should move to difficulty, got {win.home_focus}")
                
                # Navigate difficulty tiles
                press(win, Gdk.KEY_Right, 114)
                release(win, Gdk.KEY_Right, 114)
                if win.selected_difficulty != 1:
                    raise RuntimeError(f"Right should move to medium (1), got {win.selected_difficulty}")
                
                # Check that medium tile has selected class after navigation
                medium_tile = win.difficulty_tiles[1]
                if not medium_tile.has_css_class("selected"):
                    raise RuntimeError("Medium tile should have 'selected' class after navigation")
                if beginner_tile.has_css_class("selected"):
                    raise RuntimeError("Beginner tile should not have 'selected' class after navigating away")
                
                press(win, Gdk.KEY_Right, 114)
                release(win, Gdk.KEY_Right, 114)
                if win.selected_difficulty != 2:
                    raise RuntimeError(f"Right should move to advanced (2), got {win.selected_difficulty}")
                
                # Check that advanced tile has selected class
                advanced_tile = win.difficulty_tiles[2]
                if not advanced_tile.has_css_class("selected"):
                    raise RuntimeError("Advanced tile should have 'selected' class after navigation")
                
                # Test each difficulty level produces correct casing
                for difficulty_idx, (expected_case, description) in enumerate([
                    ("upper", "beginner"),
                    ("lower", "medium"),
                    ("mixed", "advanced")
                ]):
                    # Select difficulty
                    win.selected_difficulty = difficulty_idx
                    win._update_home_selection()
                    
                    # Start toddler mode
                    press(win, Gdk.KEY_Return, 36)
                    release(win, Gdk.KEY_Return, 36)
                    
                    if win.mode != "toddler":
                        raise RuntimeError(f"Should be in toddler mode for {description}")
                    
                    # Test window size on toddler screen - must fit 1280x800 (check at both resolutions)
                    win_width = win.get_width()
                    win_height = win.get_height()
                    
                    # Only check window dimensions at 1280x800
                    if difficulty_idx == 0:
                        if win_width > 1280 or win_height > 800:
                            raise RuntimeError(
                                f"Window {win_width}x{win_height} exceeds 1280x800 screen on toddler screen"
                            )
                    
                    # Check that tile row and progress bar fit with margin at both resolutions
                    # Their bottom edges must be at or below 93% of window height (7% margin)
                    max_bottom = win_height * 0.93
                    
                    # Use compute_bounds to get widget position relative to window
                    success, bounds = win.letter_row.compute_bounds(win)
                    if success:
                        letter_row_bottom = bounds.get_y() + bounds.get_height()
                        if letter_row_bottom > max_bottom:
                            raise RuntimeError(
                                f"Letter row bottom {letter_row_bottom:.1f} exceeds {max_bottom:.1f} "
                                f"(93% of {win_height})"
                            )
                    
                    success, bounds = win.word_bar.compute_bounds(win)
                    if success:
                        word_bar_bottom = bounds.get_y() + bounds.get_height()
                        if word_bar_bottom > max_bottom:
                            raise RuntimeError(
                                f"Progress bar bottom {word_bar_bottom:.1f} exceeds {max_bottom:.1f} "
                                f"(93% of {win_height})"
                            )
                    
                    win.speaker.finish()  # Finish word announcement
                    
                    # Check letter casing
                    word = win.lesson.word
                    display_letters = win.display_letters
                    
                    if len(display_letters) != len(word):
                        raise RuntimeError(f"{description}: display_letters length mismatch")
                    
                    # Check casing based on difficulty
                    if expected_case == "upper":
                        for i, ch in enumerate(display_letters):
                            if ch.isalpha() and not ch.isupper():
                                raise RuntimeError(f"{description}: expected uppercase, got {display_letters}")
                    elif expected_case == "lower":
                        for i, ch in enumerate(display_letters):
                            if ch.isalpha() and not ch.islower():
                                raise RuntimeError(f"{description}: expected lowercase, got {display_letters}")
                    elif expected_case == "mixed":
                        # Should have at least one upper and one lower for multi-letter words
                        letters = [ch for ch in display_letters if ch.isalpha()]
                        if len(letters) >= 2:
                            has_upper = any(ch.isupper() for ch in letters)
                            has_lower = any(ch.islower() for ch in letters)
                            if not (has_upper and has_lower):
                                raise RuntimeError(f"{description}: expected mixed case, got {display_letters}")
                    
                    # Return to home
                    win.show_home()
                
                failed["v"] = ""
                print("DIFFICULTY_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"DIFFICULTY_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()
        
        app.connect("activate", activate)
        app.run(["kids-typing-difficulty"])
        
        if failed["v"] is None or failed["v"]:
            raise SystemExit(1)
    
    finally:
        # Clean up temp directory
        try:
            shutil.rmtree(temp_dir)
        except:
            pass


def main_arcade():
    """Test arcade mode with Letter Invaders."""
    import tempfile
    import shutil
    
    # Use temporary XDG_DATA_HOME
    temp_dir = tempfile.mkdtemp(prefix="kids-typing-arcade-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    
    try:
        GLib.set_prgname("kids-typing-arcade-test")
        app = Gtk.Application(application_id="kids.typing.arcade.test")
        failed = {"v": None}
        
        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                
                # Pick a theme first (spawns on first run)
                if win.mode == "theme_picker":
                    tap(win, Gdk.KEY_space, 65)
                
                if win.mode != "home":
                    raise RuntimeError(f"Should be on home after theme picker, got {win.mode}")
                
                # Test window size on Modes screen - must fit 1280x800 and 1024x600
                win_width = win.get_width()
                win_height = win.get_height()
                if win_width > 1280:
                    raise RuntimeError(f"Window width {win_width} exceeds 1280 on Modes screen")
                if win_height > 800:
                    raise RuntimeError(f"Window height {win_height} exceeds 800 on Modes screen")
                
                # Navigate to arcade mode (mode 2)
                win.selected_mode = 2
                win._update_home_selection()
                
                # Activate arcade mode (should show game list)
                press(win, Gdk.KEY_Return, 36)
                release(win, Gdk.KEY_Return, 36)
                
                if win.mode != "arcade_list":
                    raise RuntimeError(f"Should be in arcade_list mode, got {win.mode}")
                
                # Test window size - must fit 1280x800 screen
                win_width = win.get_width()
                win_height = win.get_height()
                if win_width > 1280 or win_height > 800:
                    raise RuntimeError(
                        f"Window {win_width}x{win_height} exceeds 1280x800 screen on arcade list"
                    )
                
                # Press Enter to start Letter Invaders
                pump(0.05)
                press(win, Gdk.KEY_Return, 36)
                release(win, Gdk.KEY_Return, 36)
                pump(0.25)
                
                if win.mode != "letter_invaders":
                    raise RuntimeError(f"Should be in letter_invaders mode, got {win.mode}")
                
                # Test window size on game screen - must still fit 1280x800
                win_width = win.get_width()
                win_height = win.get_height()
                if win_width > 1280:
                    raise RuntimeError(f"Window width {win_width} exceeds 1280 on game screen")
                if win_height > 800:
                    raise RuntimeError(f"Window height {win_height} exceeds 800 on game screen")
                
                # Basic check that game is running (has a widget)
                if not hasattr(win, "letter_invaders_widget"):
                    raise RuntimeError("No letter_invaders_widget found")
                
                game = win.letter_invaders_widget.game
                if not game.letters:
                    raise RuntimeError("game loop did not spawn a letter")
                spawned = game.letters[0].char
                before = game.score
                tap(win, letter_key(spawned), 38)
                if game.score != before + 1:
                    raise RuntimeError("typing the spawned letter did not score")
                import kids_arcade
                spoken = kids_arcade.letter_voice_text(spawned)
                if win.speaker.said.count(spoken) < 2:
                    raise RuntimeError(
                        f"Letter Invaders should name {spoken} when it appears and when it pops, "
                        f"said {win.speaker.said}"
                    )
                if game.tier != 0 or game.streak != 1:
                    raise RuntimeError(f"Beginner should start at tier 0 with a run of 1, got {game.tier}/{game.streak}")
                
                # Test Escape returns to arcade list
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                pump(0.05)
                
                if win.mode != "arcade_list":
                    raise RuntimeError(f"Escape should return to arcade_list, got {win.mode}")
                
                if win.letter_invaders_widget.game is None:
                    raise RuntimeError("Game not initialized")
                
                failed["v"] = ""
                print("ARCADE_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"ARCADE_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()
        
        app.connect("activate", activate)
        app.run(["kids-typing-arcade"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _open_arcade_list(win):
    if win.mode == "theme_picker":
        tap(win, Gdk.KEY_space, 65)
    if win.mode != "home":
        raise RuntimeError(f"Should be on home, got {win.mode}")
    win.selected_mode = 2
    win._update_home_selection()
    press(win, Gdk.KEY_Return, 36)
    release(win, Gdk.KEY_Return, 36)
    if win.mode != "arcade_list":
        raise RuntimeError(f"Should be in arcade_list mode, got {win.mode}")


def _selected_tiles(win):
    return [index for index, tile in enumerate(win.arcade_tiles) if tile.has_css_class("selected")]


def _save_gallery_shot(win, name):
    """Keep gallery screenshots outside the repository."""
    import shutil

    shoot(win, name)
    src = f"/tmp/kids-typing-{name}.png"
    folder = os.environ.get("KIDS_SHOT_DIR", "/tmp/kids-keyboard-shots")
    os.makedirs(folder, exist_ok=True)
    dst = os.path.join(folder, f"{name}.png")
    shutil.copy2(src, dst)
    print(f"GALLERY_SHOT {dst}", flush=True)


def main_arcade_gallery():
    """Click starts a game, and hover and arrows share one highlight."""
    import shutil
    import tempfile
    import kids_arcade

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-arcade-gallery-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        GLib.set_prgname("kids-typing-arcade-gallery")
        app = Gtk.Application(application_id="kids.typing.arcade.gallery")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                _open_arcade_list(win)
                if len(win.arcade_tiles) != 7:
                    raise RuntimeError(f"Expected 7 games, got {len(win.arcade_tiles)}")
                for game in kids_arcade.ARCADE_GAMES:
                    if kids_arcade.arcade_sprite_path(game["id"], "icon") is None:
                        raise RuntimeError(f"{game['id']} is missing its gallery icon")
                if _selected_tiles(win) != [0]:
                    raise RuntimeError(f"Letter Invaders should start selected, got {_selected_tiles(win)}")

                press(win, Gdk.KEY_Right, 114)
                release(win, Gdk.KEY_Right, 114)
                if _selected_tiles(win) != [1]:
                    raise RuntimeError(f"Right should select Whack-a-Mole only, got {_selected_tiles(win)}")
                press(win, Gdk.KEY_Left, 113)
                release(win, Gdk.KEY_Left, 113)
                if _selected_tiles(win) != [0]:
                    raise RuntimeError(f"Left should select Letter Invaders only, got {_selected_tiles(win)}")

                win.present()
                win.set_default_size(1280, 800)
                pump(0.2)
                sizes = {(tile.get_width(), tile.get_height()) for tile in win.arcade_tiles}
                if len(sizes) != 1 or 0 in next(iter(sizes)):
                    raise RuntimeError(f"Arcade tiles should share one size, got {sizes}")
                _save_gallery_shot(win, "arcade-gallery-invaders")

                win._hover_arcade_tile(1)
                if _selected_tiles(win) != [1]:
                    raise RuntimeError("Hover should move the same selection")
                pump(0.1)
                _save_gallery_shot(win, "arcade-gallery-whack")

                press(win, Gdk.KEY_space, 65)
                release(win, Gdk.KEY_space, 65)
                if win.mode != "whack_a_mole":
                    raise RuntimeError(f"Space should start the hovered game, got {win.mode}")
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                if win.mode != "arcade_list":
                    raise RuntimeError("Escape should return to the gallery")

                win._activate_arcade_tile(0)
                if win.mode != "letter_invaders":
                    raise RuntimeError(f"Clicking Letter Invaders should start it, got {win.mode}")
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                win._activate_arcade_tile(1)
                if win.mode != "whack_a_mole":
                    raise RuntimeError(f"Clicking Whack-a-Mole should start it, got {win.mode}")

                failed["v"] = ""
                print("ARCADE_GALLERY_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"ARCADE_GALLERY_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-arcade-gallery"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_difficulty_persist():
    """A saved Medium difficulty must survive building the window."""
    import json
    import shutil
    import tempfile

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-difficulty-persist-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        profile_path = os.path.join(temp_dir, "kids-typing", "profiles.json")
        os.makedirs(os.path.dirname(profile_path), exist_ok=True)
        with open(profile_path, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "profiles": [
                        {
                            "name": "Ada",
                            "theme": "simple",
                            "completed_words": 4,
                            "word_stats": {},
                            "difficulty": "medium",
                        }
                    ],
                    "active_index": 0,
                },
                handle,
            )
        GLib.set_prgname("kids-typing-difficulty-persist")
        app = Gtk.Application(application_id="kids.typing.difficulty.persist")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                if win.selected_difficulty != 1:
                    raise RuntimeError(
                        f"Medium should stay selected, got {win.selected_difficulty}"
                    )
                if win.active_profile.difficulty != "medium":
                    raise RuntimeError(
                        f"Profile difficulty changed to {win.active_profile.difficulty}"
                    )
                with open(profile_path, encoding="utf-8") as handle:
                    saved = json.load(handle)
                if saved["profiles"][0]["difficulty"] != "medium":
                    raise RuntimeError(
                        "Building the window re-saved the profile as "
                        + saved["profiles"][0]["difficulty"]
                    )
                failed["v"] = ""
                print("DIFFICULTY_PERSIST_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"DIFFICULTY_PERSIST_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-difficulty-persist"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_balloon():
    """Balloon Pop: a typed letter pops, a missed balloon leaves, Escape returns."""
    import shutil
    import tempfile
    import kids_arcade

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-balloon-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        GLib.set_prgname("kids-typing-balloon")
        app = Gtk.Application(application_id="kids.typing.balloon")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                _open_arcade_list(win)
                win._activate_arcade_tile(2)
                if win.mode != "balloon_pop":
                    raise RuntimeError(f"Should be in balloon_pop, got {win.mode}")
                widget = win.balloon_pop_widget
                game = widget.game
                game.spawn_timer = 0
                balloon = None
                for _ in range(30):
                    pump(0.1)
                    live = [
                        item
                        for item in game.balloons
                        if not item.popping and kids_arcade.balloon_visible(item)
                    ]
                    if live:
                        balloon = live[0]
                        break
                if balloon is None:
                    raise RuntimeError("the game loop did not release a balloon")
                tap(win, letter_key(balloon.char.lower()), 38)
                if not balloon.popping or game.score != 1:
                    raise RuntimeError("typing the balloon letter did not pop it")
                if kids_arcade.letter_voice_text(balloon.char) not in win.speaker.said:
                    raise RuntimeError(f"popped letter was not spoken: {win.speaker.said}")
                wrong = "q" if balloon.char.lower() != "q" else "x"
                tap(win, letter_key(wrong), 24)
                if win.mode != "balloon_pop" or game.score != 1:
                    raise RuntimeError("a wrong key should change nothing")
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                if win.mode != "arcade_list" or widget.timer_id is not None:
                    raise RuntimeError("Escape should stop the game and return to the gallery")
                failed["v"] = ""
                print("BALLOON_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"BALLOON_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-balloon"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_fishing():
    """Letter Fishing: the picture's first letter catches, a wrong letter wiggles."""
    import shutil
    import tempfile
    import kids_arcade

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-fishing-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        GLib.set_prgname("kids-typing-fishing")
        app = Gtk.Application(application_id="kids.typing.fishing")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                _open_arcade_list(win)
                win._activate_arcade_tile(3)
                if win.mode != "letter_fishing":
                    raise RuntimeError(f"Should be in letter_fishing, got {win.mode}")
                game = win.letter_fishing_widget.game
                if not game.word or not game.fish:
                    raise RuntimeError("fishing did not deal a picture and fish")
                label = kids_arcade.get_fishing_state(game)["label"]
                if not label.startswith("_ "):
                    raise RuntimeError(f"the picture label should hide the first letter, got {label!r}")
                pump(0.2)
                if game.word not in win.speaker.said:
                    raise RuntimeError(f"the picture word was not spoken: {win.speaker.said}")
                picture = word_picture_path(game.word, win.active_profile.theme or "simple")
                if picture is None:
                    raise RuntimeError(f"no picture for {game.word}")
                wrong = "q" if game.word[0] != "q" else "x"
                tap(win, letter_key(wrong), 24)
                if game.score != 0 or game.wiggle <= 0 or win.mode != "letter_fishing":
                    raise RuntimeError("a wrong letter should wiggle and keep the round")
                tap(win, letter_key(game.word[0]), 38)
                if game.score != 1:
                    raise RuntimeError("the picture's first letter did not catch the fish")
                revealed = kids_arcade.get_fishing_state(game)["label"]
                if revealed.startswith("_") or revealed.replace(" ", "").lower() != game.word:
                    raise RuntimeError(f"the catch should reveal the word, got {revealed!r}")
                phrase = kids_arcade.fishing_phrase(game.word)
                if phrase not in win.speaker.said:
                    raise RuntimeError(f"catch phrase was not spoken: {win.speaker.said}")
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                if win.mode != "arcade_list" or win.letter_fishing_widget.timer_id is not None:
                    raise RuntimeError("Escape should stop fishing and return to the gallery")
                failed["v"] = ""
                print("FISHING_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"FISHING_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-fishing"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_frog():
    """Frog Hop: a next-row letter hops, a wrong letter splashes, Escape returns."""
    import shutil
    import tempfile
    import kids_arcade

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-frog-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        GLib.set_prgname("kids-typing-frog")
        app = Gtk.Application(application_id="kids.typing.frog")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                _open_arcade_list(win)
                win._activate_arcade_tile(4)
                if win.mode != "frog_hop":
                    raise RuntimeError(f"Should be in frog_hop, got {win.mode}")
                game = win.frog_hop_widget.game
                nxt = [pad for pad in game.pads if pad.row == 0]
                if len(nxt) < 2:
                    raise RuntimeError("the first row should have lily pads")
                taken = {pad.char.lower() for pad in nxt}
                wrong = next(letter for letter in "qxzwv" if letter not in taken)
                tap(win, letter_key(wrong), 24)
                if game.frog_row != -1 or game.splash <= 0:
                    raise RuntimeError("a wrong letter should splash and leave the frog")
                tap(win, letter_key(nxt[0].char.lower()), 38)
                if game.frog_row != 0:
                    raise RuntimeError("the next-row letter did not hop the frog")
                if kids_arcade.letter_voice_text(nxt[0].char) not in win.speaker.said:
                    raise RuntimeError(f"hopped letter was not spoken: {win.speaker.said}")
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                if win.mode != "arcade_list" or win.frog_hop_widget.timer_id is not None:
                    raise RuntimeError("Escape should stop Frog Hop and return to the gallery")
                failed["v"] = ""
                print("FROG_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"FROG_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-frog"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_tune():
    """Copy the Tune: watch the sequence, type it back, and grow by one."""
    import shutil
    import tempfile

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-tune-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        GLib.set_prgname("kids-typing-tune")
        app = Gtk.Application(application_id="kids.typing.tune")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                _open_arcade_list(win)
                win._activate_arcade_tile(5)
                if win.mode != "copy_the_tune":
                    raise RuntimeError(f"Should be in copy_the_tune, got {win.mode}")
                game = win.copy_the_tune_widget.game
                if len(game.sequence) != 2:
                    raise RuntimeError("the tune should start with two letters")
                for _ in range(80):
                    if game.phase == "input":
                        break
                    if win.speaker.pending is not None:
                        win.speaker.finish()
                    pump(0.1)
                if game.phase != "input":
                    raise RuntimeError("the tune never handed the turn to the child")
                sequence = list(game.sequence)
                for char in sequence:
                    tap(win, letter_key(char.lower()), 38)
                if game.score != 1 or len(game.sequence) != 3:
                    raise RuntimeError("a correct copy should grow the tune")
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                if win.mode != "arcade_list" or win.copy_the_tune_widget.timer_id is not None:
                    raise RuntimeError("Escape should stop the tune and return to the gallery")
                failed["v"] = ""
                print("TUNE_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"TUNE_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-tune"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_rockets():
    """Word Rockets: type a falling word, and Escape returns to the gallery."""
    import shutil
    import tempfile

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-rockets-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        GLib.set_prgname("kids-typing-rockets")
        app = Gtk.Application(application_id="kids.typing.rockets")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                _open_arcade_list(win)
                win._activate_arcade_tile(6)
                if win.mode != "word_rockets":
                    raise RuntimeError(f"Should be in word_rockets, got {win.mode}")
                game = win.word_rockets_widget.game
                game.spawn_timer = 0
                pump(0.3)
                live = [item for item in game.words if item.hit_timer <= 0]
                if not live:
                    raise RuntimeError("the game loop did not release a word")
                word = live[0]
                for char in word.word:
                    tap(win, letter_key(char), 38)
                if game.score != 1 or word.typed != len(word.word):
                    raise RuntimeError("typing the falling word did not fire a rocket")
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                if win.mode != "arcade_list" or win.word_rockets_widget.timer_id is not None:
                    raise RuntimeError("Escape should stop Word Rockets and return to the gallery")
                failed["v"] = ""
                print("ROCKETS_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"ROCKETS_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-rockets"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_whack():
    """Whack-a-Mole: art loads, a typed letter bonks, a missed mole goes home."""
    import shutil
    import tempfile
    import kids_arcade

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-whack-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        GLib.set_prgname("kids-typing-whack")
        app = Gtk.Application(application_id="kids.typing.whack")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                _open_arcade_list(win)
                win._activate_arcade_tile(1)
                if win.mode != "whack_a_mole":
                    raise RuntimeError(f"Should be in whack_a_mole, got {win.mode}")
                widget = win.whack_widget
                missing = [n for n in kids_arcade.whack_sprite_names() if n not in widget.sprites]
                if missing:
                    raise RuntimeError(f"Whack-a-Mole art did not load: {missing}")
                game = widget.game
                game.spawn_timer = 0
                pump(0.6)
                live = [m for m in game.moles if m.phase in ("rising", "up")]
                if not live:
                    raise RuntimeError("the game loop did not pop a mole")
                mole = live[0]
                tap(win, letter_key(mole.char.lower()), 38)
                if mole.phase != "bonked" or game.score != 1:
                    raise RuntimeError("typing the mole's letter did not bonk it")
                wrong = "q" if mole.char.lower() != "q" else "x"
                tap(win, letter_key(wrong), 24)
                if win.mode != "whack_a_mole" or game.score != 1:
                    raise RuntimeError("a wrong key should change nothing")
                win.present()
                win.set_default_size(1280, 800)
                pump(0.3)
                shoot(win, "whack-check")
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                if win.mode != "arcade_list" or widget.timer_id is not None:
                    raise RuntimeError("Escape should stop the game and return to the gallery")
                failed["v"] = ""
                print("WHACK_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"WHACK_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-whack"])
        if failed["v"] is None:
            print("CHECKS_FAILED", flush=True)
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_arcade_screenshots():
    """Capture 1280x800 shots of the gallery, Whack-a-Mole and Letter Invaders tiers.

    Shots go to KIDS_SHOT_DIR (default /tmp/kids-keyboard-shots), never the repo.
    """
    import shutil
    import tempfile
    import kids_arcade
    from kids_arcade import Letter, Mole

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-arcade-shots-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    try:
        GLib.set_prgname("kids-typing-arcade-shots")
        app = Gtk.Application(application_id="kids.typing.arcade.shots")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                win.set_default_size(1280, 800)
                win.present()
                pump(0.3)
                _open_arcade_list(win)
                pump(0.3)
                _save_gallery_shot(win, "01-gallery-letter-invaders-selected")
                press(win, Gdk.KEY_Right, 114)
                release(win, Gdk.KEY_Right, 114)
                pump(0.3)
                _save_gallery_shot(win, "02-gallery-whack-selected-by-arrow")

                # Whack-a-Mole with every pose on screen.
                win._activate_arcade_tile(1)
                widget = win.whack_widget
                widget.stop()
                game = widget.game
                game.background = "bg_garden_day"
                game.moles = [
                    Mole(char="B", hole=0, phase="up", age=0.4, shirt="pink"),
                    Mole(char="W", hole=2, phase="up", age=0.4, shirt="sky"),
                    Mole(char="M", hole=5, phase="up", age=0.4, shirt="lemon"),
                    Mole(char="K", hole=7, phase="rising", age=kids_arcade.WHACK_RISE * 0.6, shirt="mint"),
                    Mole(char="A", hole=4, phase="bonked", age=0.15, shirt="lilac"),
                ]
                widget.queue_draw()
                pump(0.3)
                _save_gallery_shot(win, "03-whack-a-mole")

                # Letter Invaders at the first tier, part way to the next level.
                press(win, Gdk.KEY_Escape, 9)
                release(win, Gdk.KEY_Escape, 9)
                win._activate_arcade_tile(0)
                li = win.letter_invaders_widget
                li.stop()
                g = li.game
                g.letters = [
                    Letter(char="C", x=0.25, y=0.30, velocity=g.fall_speed),
                    Letter(char="T", x=0.62, y=0.52, velocity=g.fall_speed),
                    Letter(char="P", x=0.80, y=0.18, velocity=g.fall_speed),
                ]
                g.streak = 6
                g.radar_angle = kids_arcade.radar_letter_angle(0.62, 0.52)
                li.queue_draw()
                pump(0.3)
                _save_gallery_shot(win, "04-letter-invaders-level1-progress")

                # One more clean run graduates: the celebration.
                for _ in range(kids_arcade.TIER_RUN - g.streak):
                    g.letters.append(Letter(char="Q", x=0.5, y=0.4, velocity=g.fall_speed))
                    tap(win, letter_key("q"), 24)
                if g.tier != 1:
                    raise RuntimeError(f"Should have graduated to tier index 1, got {g.tier}")
                g.letters = [l for l in g.letters if not l.exploding]
                g.celebrate_timer = kids_arcade.CELEBRATE_SECONDS * 0.6
                li.queue_draw()
                pump(0.3)
                _save_gallery_shot(win, "05-letter-invaders-level-up")

                # A higher tier with progress.
                kids_arcade.set_tier(g, 4)
                g.celebrate_timer = 0
                g.streak = 3
                g.letters = [
                    Letter(char="h", x=0.2, y=0.6, velocity=g.fall_speed),
                    Letter(char="R", x=0.45, y=0.25, velocity=g.fall_speed),
                    Letter(char="e", x=0.7, y=0.42, velocity=g.fall_speed),
                    Letter(char="L", x=0.88, y=0.7, velocity=g.fall_speed),
                ]
                li.queue_draw()
                pump(0.3)
                _save_gallery_shot(win, "06-letter-invaders-level5")
                failed["v"] = ""
                print("ARCADE_SHOTS_OK", flush=True)
            except Exception as exc:
                failed["v"] = str(exc)
                print(f"ARCADE_SHOTS_FAILED: {exc}", flush=True)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-arcade-shots"])
        if failed["v"]:
            raise SystemExit(1)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def main_hint_keyboard():
    """Capture hint keyboard screenshot."""
    import tempfile
    import shutil
    
    temp_dir = tempfile.mkdtemp(prefix="kids-typing-hint-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    
    try:
        GLib.set_prgname("kids-typing-hint")
        app = Gtk.Application(application_id="kids.typing.hint")
        failed = {"v": None}
        
        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                win.present()
                
                def later(delay, fn):
                    def wrapper():
                        try:
                            fn()
                        except Exception as e:
                            print(f"Error in phase: {e}", flush=True)
                            traceback.print_exc()
                            failed["v"] = e
                            app.quit()
                        return False
                    GLib.timeout_add(delay, wrapper)
                
                # Pick theme if needed
                if win.mode == "theme_picker":
                    tap(win, Gdk.KEY_space, 65)
                
                def phase_start_toddler():
                    # Navigate to toddler mode
                    win.selected_mode = 1
                    win._update_home_selection()
                    press(win, Gdk.KEY_Return, 36)
                    release(win, Gdk.KEY_Return, 36)
                    later(300, phase_wait_word)
                
                def phase_wait_word():
                    # Wait for word to be ready
                    win.speaker.finish()
                    later(100, phase_show_hint)
                
                def phase_show_hint():
                    # Press and hold space to show hint
                    press(win, Gdk.KEY_space, 65)
                    later(1200, phase_capture)
                
                def phase_capture():
                    # Capture screenshot
                    shoot(win, "hint-keyboard")
                    src = "/tmp/kids-typing-hint-keyboard.png"
                    dst = "/opt/cursor/artifacts/hint-keyboard.png"
                    if os.path.exists(src):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.copy2(src, dst)
                        print(f"Captured {dst}", flush=True)
                    
                    # Release space
                    release(win, Gdk.KEY_space, 65)
                    app.quit()
                
                later(100, phase_start_toddler)
                
            except Exception as exc:
                failed["v"] = exc
                traceback.print_exc()
                app.quit()
        
        app.connect("activate", activate)
        app.run([])
        
        if failed["v"] is not None:
            raise failed["v"]
    
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _password_keyval(character):
    return Gdk.unicode_to_keyval(ord(character))


def main_password():
    """Parent sets a fake password; the child practices it. Mocked keyring only."""
    import tempfile
    import shutil

    temp_dir = tempfile.mkdtemp(prefix="kids-typing-password-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    kids_password.use_memory_backend()
    fake = kids_password.FAKE_PASSWORD
    try:
        GLib.set_prgname("kids-typing-password-test")
        app = Gtk.Application(application_id="kids.typing.password.test")
        failed = {"v": None}

        def activate(_app):
            try:
                win = KidsWindow(app)
                win.speaker = FakeSpeaker()
                win.fullscreen = lambda: None
                win._inhibit_shortcuts = lambda: None
                win._inhibit_idle = lambda: None
                win.is_active = lambda: True
                win.is_window_active = True
                win._letters_ready()
                # Save before a theme is picked, while profiles.json may still be missing.
                if win.mode != "theme_picker":
                    raise RuntimeError(f"expected theme picker, got {win.mode}")
                if kids_profiles.profiles_path().exists():
                    raise RuntimeError("profiles were written before the first password save")
                win.show_settings()
                if win.password_entry.get_text() != "":
                    raise RuntimeError("settings filled in a password")
                real_save = kids_profiles.save_profiles
                kids_profiles.save_profiles = lambda *_args, **_kwargs: False
                win.password_entry.set_text(fake)
                win._save_practice_password()
                kids_profiles.save_profiles = real_save
                if "saved in the keyring" in win.password_note.get_text():
                    raise RuntimeError("a failed profile save was reported as saved")
                if fake in win.password_note.get_text():
                    raise RuntimeError("settings note leaked the password")
                if kids_password.has_password(win.active_profile.id):
                    raise RuntimeError("a failed profile save left the password in the keyring")
                win.password_entry.set_text(fake)
                win._save_practice_password()
                if fake in win.password_note.get_text():
                    raise RuntimeError("settings note leaked the password")
                raw = ""
                profile_path = kids_profiles.profiles_path()
                if profile_path.exists():
                    raw = profile_path.read_text(encoding="utf-8")
                if fake in raw:
                    raise RuntimeError("profiles.json stored the password")
                if win.active_profile.id not in raw:
                    raise RuntimeError("first password save did not persist the profile id")
                reloaded, _index = kids_profiles.load_profiles()
                if reloaded[0].id != win.active_profile.id:
                    raise RuntimeError("restart assigned a new profile id")
                if not kids_password.has_password(reloaded[0].id):
                    raise RuntimeError("saved password was orphaned after reload")
                win.show_theme_picker()
                tap(win, Gdk.KEY_space, 65)
                if win.mode != "home":
                    raise RuntimeError(f"expected home, got {win.mode}")
                if not win.password_button_box.get_visible():
                    raise RuntimeError("practice was not offered after save")
                win.selected_mode = 2
                win.home_focus = "mode"
                win._update_home_selection()
                press(win, Gdk.KEY_Down, 116)
                release(win, Gdk.KEY_Down, 116)
                if win.selected_mode != 3:
                    raise RuntimeError(
                        f"Down from Arcade should select Login, got {win.selected_mode}"
                    )
                press(win, Gdk.KEY_Up, 111)
                release(win, Gdk.KEY_Up, 111)
                if win.selected_mode != 2:
                    raise RuntimeError(
                        f"Up from Login should select Arcade, got {win.selected_mode}"
                    )
                win.show_password_practice()
                if win.mode != "password" or win.practice is None:
                    raise RuntimeError("practice did not start")
                glyphs = [glyph for glyph, _state in win.practice.slots()]
                if "".join(glyphs) != fake:
                    raise RuntimeError("follow stage hid characters")
                if not win.practice.shift_needed():
                    raise RuntimeError("first fake character should need Shift")
                tap(win, _password_keyval(fake[0].lower()), 0)
                if win.practice.pos != 0:
                    raise RuntimeError("lowercase matched an uppercase password letter")
                tap(win, Gdk.KEY_space, 65)
                if win.practice.pos != 0 or not win.practice.failed_round:
                    raise RuntimeError("Space was not typed in password practice")
                win.practice.restart_round()
                win._render_password()
                for character in fake:
                    tap(win, _password_keyval(character), 0)
                if not win.practice.finished or win.practice.failed_round:
                    raise RuntimeError("exact password was not accepted")
                win.show_home()
                if win.practice is not None:
                    raise RuntimeError("practice session stayed in memory")
                if kids_password.backend().lookups < 1:
                    raise RuntimeError("practice never loaded the keyring secret")
                win.active_profile.password_stage = kids_password.STAGE_LOGIN
                win.active_profile.password_streak = 2
                win.active_profile.password_best = 2
                kids_profiles.save_profiles(win.profiles, win.active_profile_index)
                win.show_settings()
                win.password_entry.set_text("Other-Pass2!")
                win._save_practice_password()
                if win.active_profile.password_stage != kids_password.STAGE_FOLLOW:
                    raise RuntimeError("replacing a password kept the old practice stage")
                if win.active_profile.password_streak or win.active_profile.password_best:
                    raise RuntimeError("replacing a password kept the old practice streak")
                win.show_password_practice()
                glyphs = [glyph for glyph, _state in win.practice.slots()]
                if "".join(glyphs) != "Other-Pass2!":
                    raise RuntimeError("replacement did not restart at the follow stage")
                win.show_home()
                win.show_settings()
                win._create_profile("Sibling")
                if win.password_button_box.get_visible():
                    raise RuntimeError("new profile still offered the previous password")
                if "saved for this profile" in win.password_note.get_text():
                    raise RuntimeError("new profile still showed the previous password note")
                win._switch_profile(0)
                if not win.password_button_box.get_visible():
                    raise RuntimeError("original profile lost its practice password")
                win.show_settings()
                if win.username_entry.get_text() != "":
                    raise RuntimeError("settings filled in a username")
                win.active_profile.password_stage = kids_password.STAGE_LOGIN
                win.active_profile.username_stage = kids_password.STAGE_LOGIN
                kids_profiles.save_profiles(win.profiles, win.active_profile_index)
                win.username_entry.set_text(kids_password.FAKE_USERNAME)
                win._save_practice_username()
                if kids_password.FAKE_USERNAME in win.username_note.get_text():
                    raise RuntimeError("settings note leaked the username")
                raw = kids_profiles.profiles_path().read_text(encoding="utf-8")
                if kids_password.FAKE_USERNAME in raw:
                    raise RuntimeError("profiles.json stored the username")
                if win.active_profile.username_stage != kids_password.STAGE_FOLLOW:
                    raise RuntimeError("a new username did not start at the follow stage")
                if win.active_profile.password_stage != kids_password.STAGE_LOGIN:
                    raise RuntimeError("saving a username reset the password stage")
                win.show_password_practice()
                if win.practice.prompt() != "Type your student ID":
                    raise RuntimeError(win.practice.prompt())
                glyphs = [glyph for glyph, _state in win.practice.slots()]
                if "".join(glyphs) != kids_password.FAKE_USERNAME:
                    raise RuntimeError("username follow stage hid characters")
                press(win, Gdk.KEY_Control_L, 37)
                if win.practice.pos != 0 or win.practice.failed_round:
                    raise RuntimeError("Ctrl counted as a typed character")
                if not win.speaker.said or win.speaker.said[-1] != kids_password.FAKE_USERNAME[0]:
                    raise RuntimeError(f"Ctrl said {win.speaker.said[-1:]}")
                if kids_password.FAKE_USERNAME in "".join(win.speaker.said):
                    raise RuntimeError("Ctrl speech included the username")
                tap(win, _password_keyval(kids_password.FAKE_USERNAME[0]), 0)
                if win.practice.pos != 1:
                    raise RuntimeError("a letter typed while Ctrl was held did not register")
                win.practice.restart_round()
                win._render_password()
                release(win, Gdk.KEY_Control_L, 37)
                press(win, Gdk.KEY_Control_L, 37)
                pump(1.2)
                if not win.login_hint.get_visible() or win.login_hint.character != kids_password.FAKE_USERNAME[0]:
                    raise RuntimeError("holding Ctrl did not show the next login key")
                for character in kids_password.FAKE_USERNAME[:3]:
                    tap(win, _password_keyval(character), 0)
                if win.practice.pos != 3 or win.login_hint.character != "1":
                    raise RuntimeError("the Ctrl hint did not follow the next character")
                release(win, Gdk.KEY_Control_L, 37)
                if win.login_hint.get_visible():
                    raise RuntimeError("releasing Ctrl left the login hint up")
                win.practice.restart_round()
                win._render_password()
                press(win, Gdk.KEY_Control_L, 37)
                pump(1.2)
                if not win.login_hint.get_visible():
                    raise RuntimeError("holding Ctrl did not show the login hint")
                press(win, Gdk.KEY_Shift_L, 50)
                if not win.login_hint.get_visible():
                    raise RuntimeError("Shift while Ctrl was held hid the login hint")
                release(win, Gdk.KEY_Shift_L, 50)
                release(win, Gdk.KEY_Control_L, 37)
                press(win, Gdk.KEY_Shift_L, 50)
                press(win, Gdk.KEY_Control_L, 37)
                if not win.speaker.said or win.speaker.said[-1] != kids_password.FAKE_USERNAME[0]:
                    raise RuntimeError("Ctrl after Shift did not say the next character")
                pump(1.2)
                if not win.login_hint.get_visible():
                    raise RuntimeError("Ctrl after Shift did not show the login hint")
                press(win, Gdk.KEY_Super_L, 133)
                if win.login_hint.get_visible():
                    raise RuntimeError("Command did not hide the login hint")
                press(win, Gdk.KEY_Return, 36)
                if not win.chord.armed:
                    raise RuntimeError("the parent chord did not arm during login practice")
                release(win, Gdk.KEY_Return, 36)
                if win.mode != "settings":
                    raise RuntimeError("releasing the login chord did not open settings")
                for keyval, keycode in (
                    (Gdk.KEY_Return, 36),
                    (Gdk.KEY_Super_L, 133),
                    (Gdk.KEY_Control_L, 37),
                    (Gdk.KEY_Shift_L, 50),
                ):
                    release(win, keyval, keycode)
                win.show_password_practice()
                if win.mode != "password":
                    raise RuntimeError("login practice did not restart after settings")
                for character in kids_password.FAKE_USERNAME:
                    tap(win, _password_keyval(character), 0)
                if win.practice.step != "password" or win.practice.prompt() != "Type your password":
                    raise RuntimeError("practice did not continue to the password")
                press(win, Gdk.KEY_Control_L, 37)
                pump(1.2)
                if win.login_hint.character != "O":
                    raise RuntimeError(f"capital hint was {win.login_hint.character}")
                from kids_typing import HINT_HEIGHT, HINT_WIDTH, paint_login_hint
                import cairo
                surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, HINT_WIDTH, HINT_HEIGHT)
                paint_login_hint(cairo.Context(surface), HINT_WIDTH, HINT_HEIGHT, "O")
                release(win, Gdk.KEY_Control_L, 37)
                win.practice.restart_round()
                win._render_password()
                tap(win, _password_keyval("9"), 0)
                for character in kids_password.FAKE_USERNAME:
                    tap(win, _password_keyval(character), 0)
                for character in "Other-Pass2!":
                    tap(win, _password_keyval(character), 0)
                if not win.practice.finished or not win.practice.failed_round:
                    raise RuntimeError("a missed username still counted as a clean login")
                if win.password_prompt.get_text() != "Try again":
                    raise RuntimeError(win.password_prompt.get_text())
                win.show_home()
                win.show_settings()
                win.username_entry.set_text("000222")
                win._save_practice_username()
                if win.active_profile.username_stage != kids_password.STAGE_FOLLOW:
                    raise RuntimeError("replacing a username kept the old username stage")
                if win.active_profile.password_stage != kids_password.STAGE_LOGIN:
                    raise RuntimeError("replacing a username reset the password stage")
                win._delete_practice_username()
                win.show_home()
                if not win.password_button_box.get_visible():
                    raise RuntimeError("deleting the username hid password practice")
                win._delete_practice_password()
                win.show_home()
                if win.password_button_box.get_visible():
                    raise RuntimeError("practice stayed offered after delete")
                failed["v"] = ""
            except Exception as exc:
                failed["v"] = str(exc)
                traceback.print_exc()
            app.quit()

        app.connect("activate", activate)
        app.run(["kids-typing-password"])
        if failed["v"] is None:
            raise SystemExit(1)
        if failed["v"]:
            raise SystemExit(1)
        print("PASSWORD_OK", flush=True)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _capture_password_shot(stage, shot_name, app_id):
    """Open one practice screen and snapshot it. One snapshot per window."""
    import shutil

    fake = kids_password.FAKE_PASSWORD
    shot_dir = os.environ.get("KIDS_SHOT_DIR", "/tmp/kids-password-shots")
    os.makedirs(shot_dir, exist_ok=True)
    GLib.set_prgname("kids-typing-password-shots")
    app = Gtk.Application(application_id=app_id)
    failed = {"v": None}

    def activate(_app):
        try:
            win = KidsWindow(app)
            win.speaker = FakeSpeaker()
            win.fullscreen = lambda: None
            win._inhibit_shortcuts = lambda: None
            win._inhibit_idle = lambda: None
            win.is_active = lambda: True
            win.is_window_active = True
            win._letters_ready()
            win.set_default_size(1280, 800)
            win.present()
            pump(0.4)
            if win.mode == "theme_picker":
                tap(win, Gdk.KEY_space, 65)
                pump(0.2)
            kids_password.store_username(win.active_profile.id, kids_password.FAKE_USERNAME)
            kids_password.store_password(win.active_profile.id, fake)
            win.active_profile.username_stage = kids_password.STAGE_FOLLOW
            win.active_profile.password_stage = stage
            win.show_password_practice()
            if shot_name == "password-login":
                for character in kids_password.FAKE_USERNAME:
                    tap(win, _password_keyval(character), 0)
                tap(win, _password_keyval(fake[0]), 0)
            pump(0.4)
            # Snapshot the practice page in a fresh window. After the main
            # stack changes pages, WidgetPaintable on KidsWindow comes back empty.
            page = win.stack.get_child_by_name("password")
            win.stack.remove(page)
            shot = Gtk.ApplicationWindow(application=_app, title="Kids Keyboard practice")
            shot.add_css_class("kids")
            shot.set_default_size(1280, 800)
            shot.set_size_request(1280, 800)
            page.set_hexpand(True)
            page.set_vexpand(True)
            page.set_halign(Gtk.Align.FILL)
            page.set_valign(Gtk.Align.FILL)
            shot.set_child(page)
            shot.present()
            pump(0.4)
            shoot(shot, shot_name)
            shutil.copy2(
                f"/tmp/kids-typing-{shot_name}.png",
                os.path.join(shot_dir, f"{shot_name}.png"),
            )
            shot.close()
        except Exception as exc:
            failed["v"] = str(exc)
            traceback.print_exc()
        app.quit()

    app.connect("activate", activate)
    app.run([app_id])
    if failed["v"]:
        raise RuntimeError(failed["v"])


def main_password_screenshots():
    """Capture practice screens with an obviously fake password."""
    import tempfile
    import shutil

    os.environ.setdefault("GSK_RENDERER", "cairo")
    temp_dir = tempfile.mkdtemp(prefix="kids-typing-password-shots-")
    os.environ["XDG_DATA_HOME"] = temp_dir
    kids_password.use_memory_backend()
    try:
        _capture_password_shot(
            kids_password.STAGE_FOLLOW,
            "password-follow",
            "kids.typing.password.shots.follow",
        )
        _capture_password_shot(
            kids_password.STAGE_LOGIN,
            "password-login",
            "kids.typing.password.shots.login",
        )
        print("PASSWORD_SHOTS_OK", flush=True)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    if "--logic" in sys.argv:
        main_logic()
    elif "--settings" in sys.argv:
        main_settings()
        # CI's settings step also covers parent password setup and practice.
        subprocess.check_call([sys.executable, __file__, "--password"])
    elif "--loading" in sys.argv:
        main_loading()
    elif "--toddler" in sys.argv:
        main_toddler()
    elif "--focus" in sys.argv:
        main_focus()
    elif "--profiles" in sys.argv:
        main_profiles()
    elif "--difficulty" in sys.argv:
        main_difficulty()
    elif "--arcade" in sys.argv:
        main_arcade()
        # CI's arcade window step also runs the gallery, saved-difficulty and
        # Whack-a-Mole checks. They need their own processes because GTK can
        # run one app.
        if os.environ.get("KIDS_CI") == "1":
            for flag in (
                "--arcade-gallery",
                "--difficulty-persist",
                "--whack",
                "--balloon",
                "--fishing",
                "--frog",
                "--tune",
                "--rockets",
            ):
                subprocess.check_call([sys.executable, __file__, flag])
    elif "--arcade-gallery" in sys.argv:
        main_arcade_gallery()
    elif "--difficulty-persist" in sys.argv:
        main_difficulty_persist()
    elif "--whack" in sys.argv:
        main_whack()
    elif "--balloon" in sys.argv:
        main_balloon()
    elif "--fishing" in sys.argv:
        main_fishing()
    elif "--frog" in sys.argv:
        main_frog()
    elif "--tune" in sys.argv:
        main_tune()
    elif "--rockets" in sys.argv:
        main_rockets()
    elif "--arcade-screenshots" in sys.argv:
        main_arcade_screenshots()
    elif "--hint-keyboard" in sys.argv:
        main_hint_keyboard()
    elif "--password" in sys.argv:
        main_password()
    elif "--password-screenshots" in sys.argv:
        main_password_screenshots()
    else:
        main()
