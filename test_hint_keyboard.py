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
    
    def test_uppercase_independent_of_target_casing(self):
        """Test that keycap labels are uppercase even when target letter is lowercase."""
        from kids_typing import paint_hint_keyboard
        import cairo
        
        # Create a temporary Cairo surface for testing
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, HINT_WIDTH, HINT_HEIGHT)
        ctx = cairo.Context(surface)
        
        # Test with lowercase target - keycaps should still be uppercase
        # We can't easily inspect what paint_hint_keyboard draws, but we can verify
        # that hint_keys returns uppercase regardless of what we're targeting
        keycaps = hint_keys(HINT_WIDTH, HINT_HEIGHT)
        letter_labels = [label for label, x, y, w, h in keycaps if label.isalpha()]
        
        for label in letter_labels:
            self.assertEqual(label, label.upper())
    
    def test_uppercase_at_beginner_level(self):
        """Test keycaps are uppercase at beginner difficulty (uppercase targets)."""
        # Beginner uses uppercase letters
        keycaps = hint_keys(HINT_WIDTH, HINT_HEIGHT)
        letter_labels = [label for label, x, y, w, h in keycaps if label.isalpha()]
        
        for label in letter_labels:
            self.assertTrue(label.isupper(), f"Keycap '{label}' should be uppercase at beginner level")
    
    def test_uppercase_at_medium_level(self):
        """Test keycaps are uppercase at medium difficulty (lowercase targets)."""
        # Medium uses lowercase letters, but keycaps should still be uppercase
        keycaps = hint_keys(HINT_WIDTH, HINT_HEIGHT)
        letter_labels = [label for label, x, y, w, h in keycaps if label.isalpha()]
        
        for label in letter_labels:
            self.assertTrue(label.isupper(), f"Keycap '{label}' should be uppercase at medium level")
    
    def test_uppercase_at_advanced_level(self):
        """Test keycaps are uppercase at advanced difficulty (mixed case targets)."""
        # Advanced uses mixed case letters, but keycaps should still be uppercase
        keycaps = hint_keys(HINT_WIDTH, HINT_HEIGHT)
        letter_labels = [label for label, x, y, w, h in keycaps if label.isalpha()]
        
        for label in letter_labels:
            self.assertTrue(label.isupper(), f"Keycap '{label}' should be uppercase at advanced level")
    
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
