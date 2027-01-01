#!/usr/bin/env python3
"""Tests for profile persistence and operations."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import kids_practice
import kids_profiles


class ProfileTests(unittest.TestCase):
    
    def setUp(self):
        """Set up a temporary XDG_DATA_HOME for each test."""
        self.temp_dir = tempfile.mkdtemp()
        self.old_xdg = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = self.temp_dir
    
    def tearDown(self):
        """Restore XDG_DATA_HOME and clean up temp dir."""
        if self.old_xdg:
            os.environ["XDG_DATA_HOME"] = self.old_xdg
        else:
            os.environ.pop("XDG_DATA_HOME", None)
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def test_default_profile_on_first_load(self):
        """First load creates a default profile with theme None."""
        profiles, idx = kids_profiles.load_profiles()
        self.assertEqual(len(profiles), 1)
        self.assertEqual(idx, 0)
        self.assertEqual(profiles[0].name, "My Profile")
        self.assertIsNone(profiles[0].theme)
        self.assertEqual(profiles[0].completed_words, 0)
    
    def test_save_and_load_profiles(self):
        """Save profiles to disk and load them back."""
        profiles = [
            kids_profiles.Profile("Alice", theme="simple", completed_words=5),
            kids_profiles.Profile("Bob", theme="80s", completed_words=10),
        ]
        kids_profiles.save_profiles(profiles, 1)
        
        loaded, idx = kids_profiles.load_profiles()
        self.assertEqual(len(loaded), 2)
        self.assertEqual(idx, 1)
        self.assertEqual(loaded[0].name, "Alice")
        self.assertEqual(loaded[0].theme, "simple")
        self.assertEqual(loaded[0].completed_words, 5)
        self.assertEqual(loaded[1].name, "Bob")
        self.assertEqual(loaded[1].theme, "80s")
        self.assertEqual(loaded[1].completed_words, 10)
    
    def test_atomic_write(self):
        """Atomic write creates file without leaving temp files."""
        profiles = [kids_profiles.Profile("Test", theme="pixel")]
        kids_profiles.save_profiles(profiles, 0)
        
        path = kids_profiles.profiles_path()
        self.assertTrue(path.exists())
        
        # No temp files left
        temp_files = list(path.parent.glob(".profiles-*.tmp"))
        self.assertEqual(len(temp_files), 0)
    
    def test_corrupt_file_returns_default(self):
        """Corrupt JSON returns default profile instead of crashing."""
        path = kids_profiles.profiles_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            f.write("{invalid json")
        
        profiles, idx = kids_profiles.load_profiles()
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0].name, "My Profile")
    
    def test_empty_profiles_list_returns_default(self):
        """Empty profiles list in JSON returns default profile."""
        path = kids_profiles.profiles_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump({"profiles": [], "active_index": 0}, f)
        
        profiles, idx = kids_profiles.load_profiles()
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0].name, "My Profile")
    
    def test_invalid_active_index_clamped(self):
        """Invalid active_index is clamped to valid range."""
        profiles = [
            kids_profiles.Profile("A", theme="simple"),
            kids_profiles.Profile("B", theme="80s"),
        ]
        kids_profiles.save_profiles(profiles, 99)
        
        loaded, idx = kids_profiles.load_profiles()
        self.assertEqual(idx, 0)  # Clamped to 0
        
        kids_profiles.save_profiles(profiles, -1)
        loaded, idx = kids_profiles.load_profiles()
        self.assertEqual(idx, 0)  # Clamped to 0
    
    def test_invalid_document_structure_returns_default(self):
        """Invalid JSON structure returns default profile."""
        path = kids_profiles.profiles_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        
        # Test array instead of object
        with open(path, "w") as f:
            json.dump([], f)
        profiles, idx = kids_profiles.load_profiles()
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0].name, "My Profile")
        
        # Test string active_index
        with open(path, "w") as f:
            json.dump({"profiles": [{"name": "Test"}], "active_index": "0"}, f)
        profiles, idx = kids_profiles.load_profiles()
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0].name, "My Profile")
        
        # Test missing profiles key
        with open(path, "w") as f:
            json.dump({"active_index": 0}, f)
        profiles, idx = kids_profiles.load_profiles()
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0].name, "My Profile")
    
    def test_unwritable_directory_returns_default(self):
        """If data directory cannot be created, returns default profile."""
        # Point to a path that cannot be created (file in the way)
        blocker = Path(self.temp_dir) / "kids-typing"
        blocker.write_text("blocking file")
        
        profiles, idx = kids_profiles.load_profiles()
        # Should return default instead of crashing
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0].name, "My Profile")

    def test_unwritable_save_returns_false(self):
        """Saving into an unwritable data dir logs once and does not raise."""
        import io
        from contextlib import redirect_stderr

        blocker = Path(self.temp_dir) / "kids-typing"
        blocker.write_text("blocking file")
        profiles = [kids_profiles.Profile("Ada", theme="simple", difficulty="medium")]
        notes = io.StringIO()
        with redirect_stderr(notes):
            saved = kids_profiles.save_profiles(profiles, 0)
        self.assertFalse(saved)
        lines = [line for line in notes.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(lines), 1)
        self.assertIn("not writable", lines[0])
    
    def test_needs_theme_picker(self):
        """Profile with theme=None needs theme picker."""
        p1 = kids_profiles.Profile("Test", theme=None)
        p2 = kids_profiles.Profile("Test", theme="simple")
        
        self.assertTrue(kids_profiles.needs_theme_picker(p1))
        self.assertFalse(kids_profiles.needs_theme_picker(p2))
    
    def test_create_profile(self):
        """Create profile adds new profile with unique name."""
        profiles = [kids_profiles.Profile("Alice", theme="simple")]
        
        idx = kids_profiles.create_profile(profiles, "Bob")
        self.assertEqual(len(profiles), 2)
        self.assertEqual(idx, 1)
        self.assertEqual(profiles[1].name, "Bob")
        self.assertIsNone(profiles[1].theme)
        
        # Duplicate name gets number appended
        idx2 = kids_profiles.create_profile(profiles, "Bob")
        self.assertEqual(len(profiles), 3)
        self.assertEqual(profiles[2].name, "Bob 2")
    
    def test_delete_profile(self):
        """Delete profile removes it and adjusts active index."""
        profiles = [
            kids_profiles.Profile("A", theme="simple"),
            kids_profiles.Profile("B", theme="80s"),
            kids_profiles.Profile("C", theme="90s"),
        ]
        
        # Delete middle profile
        new_idx = kids_profiles.delete_profile(profiles, 1, 1)
        self.assertEqual(len(profiles), 2)
        self.assertEqual(profiles[0].name, "A")
        self.assertEqual(profiles[1].name, "C")
        self.assertEqual(new_idx, 0)  # Active moved back
        
        # Cannot delete last profile
        profiles2 = [kids_profiles.Profile("Only", theme="simple")]
        new_idx2 = kids_profiles.delete_profile(profiles2, 0, 0)
        self.assertEqual(len(profiles2), 1)
        self.assertEqual(new_idx2, 0)
    
    def test_rename_profile(self):
        """Rename profile ensures unique name."""
        profiles = [
            kids_profiles.Profile("Alice", theme="simple"),
            kids_profiles.Profile("Bob", theme="80s"),
        ]
        
        kids_profiles.rename_profile(profiles, 0, "Charlie")
        self.assertEqual(profiles[0].name, "Charlie")
        
        # Duplicate name gets number
        kids_profiles.rename_profile(profiles, 0, "Bob")
        self.assertEqual(profiles[0].name, "Bob 2")
    
    def test_word_stats_slot_persists(self):
        """word_stats dictionary is saved and loaded."""
        profiles = [
            kids_profiles.Profile(
                "Test",
                theme="simple",
                word_stats={"cat": {"attempts": 3, "avg_ms": 250.5}}
            )
        ]
        kids_profiles.save_profiles(profiles, 0)
        
        loaded, _ = kids_profiles.load_profiles()
        self.assertEqual(loaded[0].word_stats["cat"]["attempts"], 3)
        self.assertAlmostEqual(loaded[0].word_stats["cat"]["ms_per_letter"], 250.5)
        self.assertEqual(loaded[0].word_level, 1)
        self.assertEqual(loaded[0].word_tier, 1)
    
    def test_default_difficulty_is_beginner(self):
        """New profiles default to beginner difficulty."""
        profile = kids_profiles.Profile("Test")
        self.assertEqual(profile.difficulty, "beginner")
    
    def test_difficulty_persists(self):
        """Difficulty is saved and loaded."""
        profiles = [
            kids_profiles.Profile("Test", difficulty="advanced")
        ]
        kids_profiles.save_profiles(profiles, 0)
        
        loaded, _ = kids_profiles.load_profiles()
        self.assertEqual(loaded[0].difficulty, "advanced")
    
    def test_legacy_profiles_without_difficulty_load(self):
        """Old profiles.json without difficulty field load as beginner."""
        # Create a profile dict without difficulty
        old_data = {
            "profiles": [{
                "name": "Legacy",
                "theme": "simple",
                "completed_words": 5,
                "word_stats": {}
            }],
            "active_index": 0
        }
        
        path = kids_profiles.profiles_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        import json
        with open(path, "w") as f:
            json.dump(old_data, f)
        
        loaded, _ = kids_profiles.load_profiles()
        self.assertEqual(loaded[0].difficulty, "beginner")
    
    def test_invalid_difficulty_falls_back_to_beginner(self):
        """Invalid difficulty values fall back to beginner."""
        profile = kids_profiles.Profile("Test", difficulty="invalid")
        self.assertEqual(profile.difficulty, "beginner")
        
        # Also test from_dict
        data = {"name": "Test", "difficulty": "unknown"}
        profile2 = kids_profiles.Profile.from_dict(data)
        self.assertEqual(profile2.difficulty, "beginner")
    
    def test_set_difficulty(self):
        """set_difficulty updates the profile's difficulty."""
        profiles = [
            kids_profiles.Profile("Test", difficulty="beginner")
        ]
        
        kids_profiles.set_difficulty(profiles, 0, "advanced")
        self.assertEqual(profiles[0].difficulty, "advanced")
        
        # Invalid difficulty falls back to beginner
        kids_profiles.set_difficulty(profiles, 0, "invalid")
        self.assertEqual(profiles[0].difficulty, "beginner")
    
    def test_reset_stats_clears_progress_and_keeps_identity(self):
        """Reset clears stars and login practice, and keeps the rest of the profile."""
        profile = kids_profiles.Profile(
            "Alice",
            theme="80s",
            completed_words=12,
            word_stats={"cat": {"attempts": 3}},
            difficulty="advanced",
            profile_id="keep-this-id",
            password_stage=2,
            password_streak=4,
            password_best=7,
            username_stage=1,
            username_streak=3,
            username_best=5,
            word_level=11,
            practice_count=12,
            apprentice_welcomed=True,
        )
        kids_profiles.reset_stats(profile)
        self.assertEqual(profile.completed_words, 0)
        self.assertEqual(profile.word_stats, {})
        self.assertEqual(profile.word_level, 1)
        self.assertEqual(profile.word_tier, 1)
        self.assertEqual(kids_practice.rank_name(profile.word_level), "Apprentice")
        self.assertEqual(profile.practice_count, 0)
        self.assertFalse(profile.apprentice_welcomed)
        self.assertEqual(profile.password_stage, 0)
        self.assertEqual(profile.password_streak, 0)
        self.assertEqual(profile.password_best, 0)
        self.assertEqual(profile.username_stage, 0)
        self.assertEqual(profile.username_streak, 0)
        self.assertEqual(profile.username_best, 0)
        self.assertEqual(profile.name, "Alice")
        self.assertEqual(profile.id, "keep-this-id")
        self.assertEqual(profile.theme, "80s")
        self.assertEqual(profile.difficulty, "advanced")

    def test_reset_stats_persists_and_leaves_other_profiles(self):
        """A saved reset stays cleared, and the other profile is unchanged."""
        profiles = [
            kids_profiles.Profile(
                "Alice",
                theme="simple",
                completed_words=9,
                word_stats={"sun": {"attempts": 1}},
                difficulty="medium",
                password_stage=2,
                username_best=4,
                word_level=12,
                practice_count=9,
            ),
            kids_profiles.Profile(
                "Bob",
                theme="pixel",
                completed_words=3,
                difficulty="beginner",
                password_best=2,
            ),
        ]
        kids_profiles.reset_stats(profiles[0])
        kids_profiles.save_profiles(profiles, 0)
        loaded, _index = kids_profiles.load_profiles()
        self.assertEqual(loaded[0].completed_words, 0)
        self.assertEqual(loaded[0].word_stats, {})
        self.assertEqual(loaded[0].word_level, 1)
        self.assertEqual(loaded[0].word_tier, 1)
        self.assertEqual(loaded[0].practice_count, 0)
        self.assertEqual(loaded[0].password_stage, 0)
        self.assertEqual(loaded[0].username_best, 0)
        self.assertEqual(loaded[0].name, "Alice")
        self.assertEqual(loaded[0].theme, "simple")
        self.assertEqual(loaded[0].difficulty, "medium")
        self.assertEqual(loaded[1].completed_words, 3)
        self.assertEqual(loaded[1].password_best, 2)
        self.assertEqual(loaded[1].theme, "pixel")

    def test_reset_stats_ignores_missing_profile(self):
        kids_profiles.reset_stats(None)

    def test_difficulty_separate_per_profile(self):
        """Each profile has its own difficulty setting."""
        profiles = [
            kids_profiles.Profile("Alice", difficulty="beginner"),
            kids_profiles.Profile("Bob", difficulty="advanced")
        ]
        kids_profiles.save_profiles(profiles, 0)
        
        loaded, _ = kids_profiles.load_profiles()
        self.assertEqual(loaded[0].difficulty, "beginner")
        self.assertEqual(loaded[1].difficulty, "advanced")

    def test_old_profiles_load_at_level_one(self):
        """Missing level fields and old word_stats shapes load without errors."""
        old_data = {
            "profiles": [
                {
                    "name": "Legacy",
                    "theme": "simple",
                    "completed_words": 5,
                    "word_stats": {
                        "cat": {"attempts": 3, "avg_ms": 250.5},
                        "dog": {"attempts": 2},
                        "sun": "skip-me",
                    },
                },
                {
                    "name": "Broken",
                    "theme": "80s",
                    "word_stats": ["not", "a", "dict"],
                    "word_tier": "high",
                    "word_level": "high",
                    "practice_count": "many",
                },
            ],
            "active_index": 0,
        }
        path = kids_profiles.profiles_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as handle:
            json.dump(old_data, handle)

        loaded, _index = kids_profiles.load_profiles()
        self.assertEqual(loaded[0].word_level, 1)
        self.assertEqual(loaded[0].word_tier, 1)
        self.assertFalse(loaded[0].apprentice_welcomed)
        self.assertFalse(kids_practice.needs_apprentice_induction(loaded[0]))
        self.assertEqual(loaded[0].practice_count, 0)
        self.assertEqual(loaded[0].word_stats["cat"]["attempts"], 3)
        self.assertAlmostEqual(loaded[0].word_stats["cat"]["ms_per_letter"], 250.5)
        self.assertEqual(loaded[0].word_stats["cat"]["box"], 0)
        self.assertEqual(loaded[0].word_stats["dog"]["attempts"], 2)
        self.assertEqual(loaded[0].word_stats["sun"]["attempts"], 0)
        self.assertEqual(loaded[1].word_level, 1)
        self.assertFalse(loaded[1].apprentice_welcomed)
        self.assertTrue(kids_practice.needs_apprentice_induction(loaded[1]))
        self.assertEqual(loaded[1].practice_count, 0)
        self.assertEqual(loaded[1].word_stats, {})

    def test_progress_above_level_one_skips_induction(self):
        profile = kids_profiles.Profile.from_dict(
            {"name": "Later", "theme": "simple", "word_level": 4}
        )
        self.assertFalse(profile.apprentice_welcomed)
        self.assertFalse(kids_practice.needs_apprentice_induction(profile))

    def test_saved_level_and_practice_count_round_trip(self):
        profiles = [
            kids_profiles.Profile(
                "Test",
                theme="simple",
                word_level=8,
                practice_count=4,
                word_stats={"duck": {"attempts": 1, "box": 1, "ms_per_letter": 800}},
                apprentice_welcomed=True,
            )
        ]
        kids_profiles.save_profiles(profiles, 0)
        loaded, _index = kids_profiles.load_profiles()
        self.assertEqual(loaded[0].word_level, 8)
        self.assertEqual(loaded[0].word_tier, 2)
        self.assertEqual(loaded[0].practice_count, 4)
        self.assertEqual(loaded[0].word_stats["duck"]["box"], 1)
        self.assertTrue(loaded[0].apprentice_welcomed)

    def test_old_word_tier_maps_to_the_first_level_of_that_tier(self):
        profile = kids_profiles.Profile.from_dict(
            {"name": "Tiered", "theme": "simple", "word_tier": 2}
        )
        self.assertEqual(profile.word_level, kids_practice.level_for_tier(2))
        self.assertEqual(profile.word_tier, 2)


if __name__ == "__main__":
    # CI calls this file directly. Also run the hint-keyboard renderer
    # checks from here so they execute in that existing job.
    if os.environ.get("KIDS_CI") == "1":
        hint = subprocess.call(
            [sys.executable, str(Path(__file__).with_name("test_hint_keyboard.py"))]
        )
        if hint != 0:
            raise SystemExit(hint)
    password = subprocess.call(
        [sys.executable, str(Path(__file__).with_name("test_kids_password.py"))]
    )
    if password != 0:
        raise SystemExit(password)
    unittest.main()
