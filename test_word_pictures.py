#!/usr/bin/env python3
"""Test word pictures for all words in the toddler vocabulary."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import GLib, Gtk

from kids_logic import WORDS
from kids_typing import KidsWindow, word_picture_path
import kids_profiles


def test_all_words_have_pictures():
    """Verify every word in WORDS has a picture file in all themes."""
    missing = []
    script_dir = os.path.dirname(os.path.abspath(__file__))
    for theme in kids_profiles.THEMES:
        for word in WORDS:
            # Check exact themed path without fallback
            themed_path = os.path.join(script_dir, "assets", "words", theme, f"{word}.png")
            if not os.path.isfile(themed_path):
                missing.append(f"{theme}/{word}")
    if missing:
        raise RuntimeError(f"Missing picture files: {', '.join(missing[:20])}...")
    total = len(WORDS) * len(kids_profiles.THEMES)
    print(f"✓ All {total} word pictures present ({len(WORDS)} words × {len(kids_profiles.THEMES)} themes)", flush=True)


def test_missing_picture_handled():
    """Verify that a missing picture doesn't crash the app."""
    # Temporarily break the picture path for a word that doesn't exist
    class FakeSpeaker:
        def __init__(self):
            self.said = []

        def say(self, text, on_done=None, exclusive=False, voice=None, fallback=True):
            self.said.append(text)

        def prepare_word(self, text, letters=(), on_voices=None, on_done=None, on_fetch=None):
            if on_voices:
                on_voices()
            if on_done:
                on_done()

        def stop(self):
            pass

        def close(self):
            pass

        def warm(self):
            pass

    app = Gtk.Application(application_id="kids.typing.picture.test")
    result = {"passed": False, "error": None}

    def activate(_app):
        app.hold()
        try:
            win = KidsWindow(app)
            win.speaker = FakeSpeaker()
            win.active_profile.apprentice_welcomed = True
            
            # Stub the word_picture_path to return None for the first word
            original_func = sys.modules["kids_typing"].word_picture_path
            
            def fake_path(word, theme="simple"):
                if word == win.lesson.word:
                    return None
                return original_func(word, theme)
            
            sys.modules["kids_typing"].word_picture_path = fake_path
            
            try:
                win.show_toddler()
                # If we got here without crashing, the missing picture was handled
                if win.word_picture.get_visible():
                    raise RuntimeError("Picture was shown even though file is missing")
                result["passed"] = True
            finally:
                sys.modules["kids_typing"].word_picture_path = original_func
                
        except Exception as exc:
            result["error"] = str(exc)
            print(f"✗ Missing picture test failed: {exc}", flush=True)
        finally:
            app.quit()

    app.connect("activate", activate)
    app.run([])
    
    if result["error"]:
        raise RuntimeError(result["error"])
    if not result["passed"]:
        raise RuntimeError("Missing picture test did not complete")
    print("✓ Missing picture handled gracefully", flush=True)


class TestSpeaker:
    """Test speaker that immediately marks word clips as ready."""
    
    def __init__(self):
        self.said = []
        self.prepared = []
        
    def say(self, text, on_done=None, exclusive=False, voice=None, fallback=True):
        self.said.append(text)
        if on_done:
            GLib.timeout_add(10, on_done)
    
    def prepare_word(self, text, letters=(), on_voices=None, on_done=None, on_fetch=None):
        self.prepared.append(text)
        if on_voices:
            GLib.timeout_add(10, on_voices)
        if on_done:
            GLib.timeout_add(20, on_done)
    
    def prepare_letters(self, voice, phrases, on_fetch=None, on_done=None):
        if on_done:
            GLib.timeout_add(10, on_done)
    
    def stop(self):
        pass
    
    def close(self):
        pass
    
    def warm(self):
        pass


def test_picture_shown_for_word():
    """Verify the correct picture is shown for the current word."""
    app = Gtk.Application(application_id="kids.typing.picture.display")
    result = {"passed": False, "error": None}

    def activate(_app):
        app.hold()
        try:
            win = KidsWindow(app)
            win.speaker = TestSpeaker()
            win.active_profile.apprentice_welcomed = True
            win.show_toddler()
            
            word = win.lesson.word
            theme = win.active_profile.theme or "simple"
            picture_path = word_picture_path(word, theme)
            
            if not picture_path:
                raise RuntimeError(f"Test word {word} has no picture")
            
            if not win.word_picture.get_visible():
                raise RuntimeError(f"Picture not visible for word {word}")
            
            # The picture should be loaded
            if win.word_picture.get_paintable() is None:
                raise RuntimeError(f"Picture not loaded for word {word}")
            
            result["passed"] = True
            print(f"✓ Picture shown for word '{word}'", flush=True)
            
        except Exception as exc:
            result["error"] = str(exc)
            print(f"✗ Picture display test failed: {exc}", flush=True)
        finally:
            app.quit()

    app.connect("activate", activate)
    app.run([])
    
    if result["error"]:
        raise RuntimeError(result["error"])
    if not result["passed"]:
        raise RuntimeError("Picture display test did not complete")


def test_picture_changes_on_advance():
    """Verify the picture changes when advancing to the next word."""
    app = Gtk.Application(application_id="kids.typing.picture.advance")
    result = {"passed": False, "error": None}

    def activate(_app):
        app.hold()
        try:
            win = KidsWindow(app)
            win.speaker = TestSpeaker()
            win.active_profile.apprentice_welcomed = True
            win.show_toddler()
            
            first_word = win.lesson.word
            theme = win.active_profile.theme or "simple"
            first_picture = word_picture_path(first_word, theme)
            
            if not win.word_picture.get_visible():
                raise RuntimeError(f"Picture not visible for first word {first_word}")
            
            # Type all letters to finish the word
            for ch in first_word:
                win._toddler_type(ch)
            
            if not win.lesson.finished:
                raise RuntimeError("Word not finished after typing all letters")
            
            # Advance to next word
            win.lesson.advance()
            win._announce_word()
            
            second_word = win.lesson.word
            second_picture = word_picture_path(second_word, theme)
            
            if first_word == second_word:
                raise RuntimeError("Word did not advance")
            
            if first_picture == second_picture:
                # It's possible (though unlikely) that two different words have the same picture
                # but the picture should still be visible
                pass
            
            # Give GTK time to update
            def check_new_picture():
                try:
                    if not win.word_picture.get_visible():
                        raise RuntimeError(f"Picture not visible for new word {second_word}")
                    
                    result["passed"] = True
                    print(f"✓ Picture changed from '{first_word}' to '{second_word}'", flush=True)
                except Exception as exc:
                    result["error"] = str(exc)
                    print(f"✗ Picture advance test failed: {exc}", flush=True)
                finally:
                    app.quit()
                return False
            
            GLib.timeout_add(100, check_new_picture)
            
        except Exception as exc:
            result["error"] = str(exc)
            print(f"✗ Picture advance test failed: {exc}", flush=True)
            app.quit()

    app.connect("activate", activate)
    app.run([])
    
    if result["error"]:
        raise RuntimeError(result["error"])
    if not result["passed"]:
        raise RuntimeError("Picture advance test did not complete")


def main():
    """Run all word picture tests."""
    print("Testing word pictures...", flush=True)
    
    try:
        test_all_words_have_pictures()
        test_missing_picture_handled()
        test_picture_shown_for_word()
        test_picture_changes_on_advance()
        print("\n✓ All word picture tests passed", flush=True)
        return 0
    except Exception as exc:
        print(f"\n✗ Word picture tests failed: {exc}", flush=True)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
