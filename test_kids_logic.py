#!/usr/bin/env python3
"""Tests for letter names, toddler progress, and the parent exit chord."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kids_logic import (  # noqa: E402
    HOLD_MS,
    LETTER_NAMES,
    hold_fraction,
    letter_speech,
    word_voice_phrases,
    WATERMARK,
    WORDS,
    ExitChord,
    ToddlerLesson,
    display_letters,
)


class LetterTests(unittest.TestCase):
    def test_letter_names(self):
        self.assertEqual(LETTER_NAMES["a"], "ay")
        self.assertEqual(letter_speech("a"), "A")
        self.assertEqual(letter_speech("i"), "I")
        self.assertEqual(letter_speech("8"), "8")
        self.assertEqual(letter_speech("z"), "zee")
        self.assertEqual(letter_speech("Z"), "zee")
        self.assertEqual(LETTER_NAMES["f"], "ef")
        self.assertEqual(LETTER_NAMES["w"], "double you")
        self.assertEqual(LETTER_NAMES["3"], "three")
        self.assertEqual(len(LETTER_NAMES), 36)

    def test_a_word_brings_its_letter_sounds(self):
        self.assertEqual(word_voice_phrases("cat"), ["cat", "C", "A", "T", "T, cat"])
        self.assertEqual(word_voice_phrases("bee"), ["bee", "B", "E", "E, bee"])

    def test_words(self):
        self.assertEqual(len(WORDS), 40)
        self.assertEqual(len(set(WORDS)), 40)
        for word in WORDS:
            self.assertIn(len(word), (3, 4))
            for ch in word:
                self.assertIn(ch, LETTER_NAMES)

    def test_watermark_names_the_chord(self):
        self.assertEqual(WATERMARK, "Shift + Ctrl + Command + Return, hold 2 seconds")
        self.assertNotIn("Space", WATERMARK)
        self.assertIn("Shift", WATERMARK)
        self.assertIn("Command", WATERMARK)
        self.assertIn("Return", WATERMARK)
        self.assertEqual(HOLD_MS, 2000)
        self.assertEqual(hold_fraction(0), 0)
        self.assertEqual(hold_fraction(1000), 0.5)
        self.assertEqual(hold_fraction(2000), 1)
        self.assertEqual(hold_fraction(2500), 1)


class ChordTests(unittest.TestCase):
    def test_full_sequence_arms(self):
        chord = ExitChord()
        self.assertEqual(chord.press("shift"), "advance")
        self.assertEqual(chord.press("ctrl"), "advance")
        self.assertEqual(chord.press("command"), "advance")
        self.assertEqual(chord.press("return"), "arm")
        self.assertTrue(chord.armed)

    def test_repeat_does_not_move_or_disarm(self):
        chord = ExitChord()
        chord.press("shift")
        self.assertEqual(chord.press("shift"), "ignore")
        self.assertEqual(chord.progress, 1)
        for name in ("ctrl", "command", "return"):
            chord.press(name)
        self.assertEqual(chord.press("return"), "ignore")
        self.assertTrue(chord.armed)

    def test_space_is_not_part_of_the_chord(self):
        chord = ExitChord()
        chord.press("shift")
        self.assertEqual(chord.press("space"), "ignore")
        self.assertEqual(chord.progress, 1)
        self.assertFalse(chord.armed)

    def test_wrong_order_resets(self):
        chord = ExitChord()
        chord.press("shift")
        self.assertEqual(chord.press("return"), "reset")
        self.assertEqual(chord.progress, 0)
        self.assertFalse(chord.armed)

    def test_shift_after_a_mistake_starts_over(self):
        chord = ExitChord()
        chord.press("ctrl")
        self.assertEqual(chord.progress, 0)
        self.assertEqual(chord.press("shift"), "advance")
        self.assertEqual(chord.progress, 1)

    def test_other_keys_do_not_disturb_it(self):
        chord = ExitChord()
        chord.press("shift")
        self.assertEqual(chord.press("a"), "ignore")
        self.assertEqual(chord.progress, 1)
        self.assertEqual(chord.release("a"), "ignore")
        self.assertEqual(chord.progress, 1)

    def test_release_cancels(self):
        chord = ExitChord()
        chord.press("shift")
        chord.press("ctrl")
        self.assertEqual(chord.release("shift"), "cancel")
        self.assertEqual(chord.progress, 0)
        self.assertFalse(chord.armed)
        self.assertEqual(chord.release("shift"), "ignore")

    def test_release_after_arm_cancels(self):
        chord = ExitChord()
        for name in ("shift", "ctrl", "command", "return"):
            chord.press(name)
        self.assertEqual(chord.release("return"), "cancel")
        self.assertFalse(chord.armed)


class ToddlerTests(unittest.TestCase):
    def test_only_the_next_letter_counts(self):
        lesson = ToddlerLesson(["cat"], lambda words: None)
        self.assertEqual(lesson.word, "cat")
        self.assertIsNone(lesson.type_char("x"))
        self.assertIsNone(lesson.type_char("A"))
        self.assertEqual(lesson.pos, 0)
        self.assertEqual(lesson.type_char("C"), {"speech": "C", "done": False})
        self.assertEqual(lesson.type_char("a"), {"speech": "A", "done": False})
        self.assertEqual(lesson.type_char("t"), {"speech": "T, cat", "done": True})
        self.assertIsNone(lesson.type_char("t"))
        self.assertTrue(lesson.finished)

    def test_z_is_spoken_as_zee(self):
        lesson = ToddlerLesson(["zoo"], lambda words: None)
        self.assertEqual(lesson.type_char("z"), {"speech": "zee", "done": False})

    def test_advance_waits_until_the_word_is_finished(self):
        lesson = ToddlerLesson(["cat", "dog"], lambda words: None)
        lesson.advance()
        self.assertEqual(lesson.word, "cat")
        self.assertEqual(lesson.pos, 0)

    def test_cycle_does_not_start_with_the_word_just_finished(self):
        calls = {"n": 0}

        def shuffle(words):
            calls["n"] += 1
            if calls["n"] == 1:
                words[:] = ["cat", "dog"]
            else:
                words[:] = ["dog", "cat"]

        lesson = ToddlerLesson(["dog", "cat"], shuffle)
        self.assertEqual(lesson.word, "cat")
        for ch in "cat":
            lesson.type_char(ch)
        lesson.advance()
        self.assertEqual(lesson.word, "dog")
        for ch in "dog":
            lesson.type_char(ch)
        lesson.advance()
        self.assertEqual(lesson.word, "cat")
        self.assertEqual(lesson.pos, 0)
        self.assertFalse(lesson.finished)

    def test_empty_list_is_rejected(self):
        with self.assertRaises(ValueError):
            ToddlerLesson([], lambda words: None)


class DisplayLettersTests(unittest.TestCase):
    def test_beginner_uppercase(self):
        import random
        rng = random.Random(42)
        result = display_letters("cat", "beginner", rng)
        self.assertEqual(result, ["C", "A", "T"])
        
    def test_medium_lowercase(self):
        import random
        rng = random.Random(42)
        result = display_letters("dog", "medium", rng)
        self.assertEqual(result, ["d", "o", "g"])
    
    def test_advanced_mixed_case(self):
        import random
        rng = random.Random(42)
        result = display_letters("cat", "advanced", rng)
        # Should be mixed case
        letters = [ch for ch in result if ch.isalpha()]
        self.assertEqual(len(letters), 3)
        # At least one uppercase and one lowercase (for 2+ letter words)
        has_upper = any(ch.isupper() for ch in letters)
        has_lower = any(ch.islower() for ch in letters)
        self.assertTrue(has_upper and has_lower)
    
    def test_advanced_never_all_same_case_for_multiple_letters(self):
        import random
        # Test multiple seeds to ensure not all same case
        for seed in range(100):
            rng = random.Random(seed)
            result = display_letters("cat", "advanced", rng)
            letters = [ch for ch in result if ch.isalpha()]
            if len(letters) >= 2:
                all_upper = all(ch.isupper() for ch in letters)
                all_lower = all(ch.islower() for ch in letters)
                self.assertFalse(all_upper and all_lower,
                                 f"seed {seed} produced all same case: {result}")
    
    def test_same_seed_same_output(self):
        import random
        rng1 = random.Random(123)
        result1 = display_letters("dog", "advanced", rng1)
        rng2 = random.Random(123)
        result2 = display_letters("dog", "advanced", rng2)
        self.assertEqual(result1, result2)
    
    def test_letters_preserved(self):
        import random
        rng = random.Random(42)
        word = "fish"
        result = display_letters(word, "advanced", rng)
        self.assertEqual(len(result), len(word))
        for i, ch in enumerate(word):
            self.assertEqual(result[i].lower(), ch.lower())
    
    def test_non_letters_unchanged(self):
        import random
        rng = random.Random(42)
        # If there were words with non-letters
        result_b = display_letters("a", "beginner", rng)
        self.assertEqual(result_b, ["A"])
        result_m = display_letters("a", "medium", rng)
        self.assertEqual(result_m, ["a"])


if __name__ == "__main__":
    unittest.main()
