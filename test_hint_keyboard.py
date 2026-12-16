#!/usr/bin/env python3
"""Tests for hint keyboard uppercase keycaps."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kids_typing import hint_keys, HINT_WIDTH, HINT_HEIGHT


class HintKeyboardTests(unittest.TestCase):
    def test_all_letter_keycaps_uppercase(self):
        """Test that all letter keycaps are uppercase regardless of difficulty."""
        # Get all keycap labels from the hint keyboard
        keycaps = hint_keys(HINT_WIDTH, HINT_HEIGHT)
        
        letter_labels = [label for label, x, y, w, h in keycaps if label.isalpha()]
        
        # All letter labels should be uppercase
        self.assertTrue(len(letter_labels) > 0, "Should have letter keys")
        for label in letter_labels:
            self.assertEqual(label, label.upper(), f"Letter keycap '{label}' should be uppercase")
            self.assertEqual(len(label), 1, f"Letter keycap should be single character, got '{label}'")
    
    def test_digit_keycaps_present(self):
        """Test that digit keycaps are also labeled."""
        keycaps = hint_keys(HINT_WIDTH, HINT_HEIGHT)
        
        digit_labels = [label for label, x, y, w, h in keycaps if label.isdigit()]
        
        # Should have digit keys 0-9
        self.assertEqual(len(digit_labels), 10, "Should have 10 digit keys")
        digit_set = set(digit_labels)
        for d in "0123456789":
            self.assertIn(d, digit_set, f"Digit '{d}' should be labeled")
    
    def _render(self, target):
        import cairo
        from kids_typing import paint_hint_keyboard

        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, HINT_WIDTH, HINT_HEIGHT)
        ctx = cairo.Context(surface)
        paint_hint_keyboard(ctx, HINT_WIDTH, HINT_HEIGHT, target)
        return surface

    def _red_at_key(self, surface, legend):
        from kids_typing import hint_key_boxes

        x, y, key_w, key_h = hint_key_boxes(HINT_WIDTH, HINT_HEIGHT)[legend]
        stride = surface.get_stride()
        data = surface.get_data()
        offset = int(y + key_h * 0.35) * stride + int(x + key_w / 2) * 4
        blue, green, red, _alpha = data[offset:offset + 4]
        return red

    def test_lowercase_target_highlights_the_uppercase_key(self):
        """paint_hint_keyboard lights the matching key even when the target is lowercase."""
        surface = self._render("b")
        lit = self._red_at_key(surface, "B")
        dim = self._red_at_key(surface, "Q")
        self.assertGreater(lit, 180)
        self.assertLess(dim, 80)

    def test_difficulty_changes_which_key_is_highlighted(self):
        """Beginner and medium produce different letters, and each lights its own key."""
        import random
        from kids_logic import display_letters

        beginner = display_letters("cat", "beginner", random.Random(1))
        medium = display_letters("dog", "medium", random.Random(1))
        advanced = display_letters("sun", "advanced", random.Random(1))
        self.assertEqual(beginner, ["C", "A", "T"])
        self.assertEqual(medium, ["d", "o", "g"])
        self.assertNotEqual(beginner, medium)
        self.assertTrue(all(letter.isalpha() for letter in advanced))

        beginner_paint = self._render(beginner[0])
        medium_paint = self._render(medium[0])
        self.assertGreater(self._red_at_key(beginner_paint, "C"), 180)
        self.assertLess(self._red_at_key(beginner_paint, "D"), 80)
        self.assertGreater(self._red_at_key(medium_paint, "D"), 180)
        self.assertLess(self._red_at_key(medium_paint, "C"), 80)
        self.assertNotEqual(bytes(beginner_paint.get_data()), bytes(medium_paint.get_data()))
        # A lowercase medium target still highlights the uppercase keycap.
        same = self._render("d")
        self.assertGreater(self._red_at_key(same, "D"), 180)

    def test_qwerty_layout(self):
        """Test that the QWERTY row letters are present and uppercase."""
        keycaps = hint_keys(HINT_WIDTH, HINT_HEIGHT)
        letter_labels = {label for label, x, y, w, h in keycaps if label.isalpha()}
        
        # Check QWERTY row
        for letter in "QWERTYUIOP":
            self.assertIn(letter, letter_labels, f"QWERTY row should include '{letter}'")
        
        # Check home row
        for letter in "ASDFGHJKL":
            self.assertIn(letter, letter_labels, f"Home row should include '{letter}'")
        
        # Check bottom row
        for letter in "ZXCVBNM":
            self.assertIn(letter, letter_labels, f"Bottom row should include '{letter}'")


if __name__ == "__main__":
    unittest.main()
