#!/usr/bin/env python3
"""Practice-password storage, exact matching, and staged hint hiding."""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import kids_password
import kids_profiles
from kids_password import (
    FAKE_PASSWORD,
    FAKE_USERNAME,
    LoginPractice,
    STAGE_FOLLOW,
    STAGE_HINTS,
    STAGE_LOGIN,
    KeyringUnavailable,
    MemoryKeyring,
    PracticeSession,
    has_password,
    has_username,
    load_password,
    load_username,
    store_username,
    clear_username,
    needs_shift,
    spoken_feedback,
    store_password,
    clear_password,
)


class PasswordStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="kids-password-")
        self.old_xdg = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = self.temp_dir
        self.ring = kids_password.use_memory_backend(MemoryKeyring())
        self.profile = kids_profiles.Profile("Joshua", theme="simple")
        kids_profiles.save_profiles([self.profile], 0)

    def tearDown(self):
        if self.old_xdg:
            os.environ["XDG_DATA_HOME"] = self.old_xdg
        else:
            os.environ.pop("XDG_DATA_HOME", None)
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)
        kids_password.use_memory_backend(MemoryKeyring())

    def test_store_replace_delete_round_trip(self):
        self.assertFalse(has_password(self.profile.id))
        store_password(self.profile.id, FAKE_PASSWORD)
        self.assertTrue(has_password(self.profile.id))
        self.assertEqual(load_password(self.profile.id), FAKE_PASSWORD)
        store_password(self.profile.id, "Other-Fake2!")
        self.assertEqual(load_password(self.profile.id), "Other-Fake2!")
        clear_password(self.profile.id)
        self.assertFalse(has_password(self.profile.id))
        self.assertEqual(load_password(self.profile.id), "")

    def test_existence_check_does_not_load_the_secret(self):
        store_password(self.profile.id, FAKE_PASSWORD)
        self.ring.lookups = 0
        self.ring.searches = 0
        self.assertTrue(has_password(self.profile.id))
        self.assertEqual(self.ring.searches, 1)
        self.assertEqual(self.ring.lookups, 0)

    def test_password_is_not_written_to_profiles_json(self):
        store_password(self.profile.id, FAKE_PASSWORD)
        kids_profiles.record_password_progress(self.profile, 1, 2, 2)
        kids_profiles.save_profiles([self.profile], 0)
        raw = Path(kids_profiles.profiles_path()).read_text(encoding="utf-8")
        self.assertNotIn(FAKE_PASSWORD, raw)
        self.assertNotIn("Fake-Pass", raw)
        data = json.loads(raw)
        dumped = json.dumps(data)
        self.assertNotIn(FAKE_PASSWORD, dumped)
        self.assertEqual(data["profiles"][0]["password_stage"], 1)
        self.assertNotIn("password", data["profiles"][0])

    def test_no_plaintext_fallback_when_keyring_is_locked(self):
        self.ring.locked = True
        with self.assertRaises(KeyringUnavailable) as raised:
            store_password(self.profile.id, FAKE_PASSWORD)
        self.assertNotIn(FAKE_PASSWORD, str(raised.exception))
        self.assertFalse(has_password(self.profile.id))
        data_root = Path(self.temp_dir)
        for path in data_root.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8", errors="ignore")
                self.assertNotIn(FAKE_PASSWORD, text)
        self.assertNotIn("KIDS_PRACTICE_PASSWORD", os.environ)

    def test_unavailable_keyring_does_not_use_environment_or_files(self):
        self.ring.available = False
        os.environ["KIDS_PRACTICE_PASSWORD"] = FAKE_PASSWORD
        try:
            self.assertFalse(has_password(self.profile.id))
            with self.assertRaises(KeyringUnavailable):
                load_password(self.profile.id)
            with self.assertRaises(KeyringUnavailable):
                store_password(self.profile.id, FAKE_PASSWORD)
        finally:
            os.environ.pop("KIDS_PRACTICE_PASSWORD", None)
        raw = Path(kids_profiles.profiles_path()).read_text(encoding="utf-8")
        self.assertNotIn(FAKE_PASSWORD, raw)

    def test_profiles_are_scoped_separately(self):
        other = kids_profiles.Profile("Sibling", theme="simple")
        store_password(self.profile.id, FAKE_PASSWORD)
        self.assertTrue(has_password(self.profile.id))
        self.assertFalse(has_password(other.id))

    def test_source_never_falls_back_to_plaintext_storage(self):
        source = Path(__file__).with_name("kids_password.py").read_text(encoding="utf-8")
        self.assertNotIn("open(", source)
        self.assertNotIn("Path(", source)
        self.assertIn("PracticePassword", source)
        self.assertIn("PracticeUsername", source)
        self.assertNotIn("XAI_API_KEY", source)
        self.assertNotIn("os.environ", source)

    def test_username_is_stored_separately_from_the_password(self):
        store_username(self.profile.id, FAKE_USERNAME)
        store_password(self.profile.id, FAKE_PASSWORD)
        self.assertTrue(has_username(self.profile.id))
        self.assertTrue(has_password(self.profile.id))
        self.assertEqual(load_username(self.profile.id), FAKE_USERNAME)
        self.assertEqual(load_password(self.profile.id), FAKE_PASSWORD)
        clear_username(self.profile.id)
        self.assertFalse(has_username(self.profile.id))
        self.assertTrue(has_password(self.profile.id))
        self.assertEqual(load_password(self.profile.id), FAKE_PASSWORD)

    def test_username_is_not_written_to_profiles_json(self):
        store_username(self.profile.id, FAKE_USERNAME)
        kids_profiles.record_username_progress(self.profile, 1, 2, 2)
        kids_profiles.save_profiles([self.profile], 0)
        raw = Path(kids_profiles.profiles_path()).read_text(encoding="utf-8")
        self.assertNotIn(FAKE_USERNAME, raw)
        data = json.loads(raw)
        self.assertEqual(data["profiles"][0]["username_stage"], 1)
        self.assertNotIn("username", data["profiles"][0])
        self.assertNotIn("password", data["profiles"][0])

    def test_locked_keyring_does_not_store_the_username(self):
        self.ring.locked = True
        with self.assertRaises(KeyringUnavailable) as raised:
            store_username(self.profile.id, FAKE_USERNAME)
        self.assertNotIn(FAKE_USERNAME, str(raised.exception))
        self.assertFalse(has_username(self.profile.id))
        raw = Path(kids_profiles.profiles_path()).read_text(encoding="utf-8")
        self.assertNotIn(FAKE_USERNAME, raw)


class PracticeProgressTests(unittest.TestCase):
    def test_exact_case_digits_and_symbols(self):
        session = PracticeSession(FAKE_PASSWORD, stage=STAGE_FOLLOW)
        for character in FAKE_PASSWORD:
            wrong = character.swapcase() if character.isalpha() else "x"
            if wrong == character:
                wrong = "x"
            miss = session.type_char(wrong)
            self.assertFalse(miss["ok"])
            hit = session.type_char(character)
            self.assertTrue(hit["ok"])
        self.assertTrue(session.finished)
        self.assertTrue(session.failed_round)
        session.drop()
        self.assertFalse(session.password_loaded)

    def test_lowercase_does_not_match_uppercase(self):
        session = PracticeSession("Ab3!", stage=STAGE_FOLLOW)
        self.assertFalse(session.type_char("a")["ok"])
        self.assertTrue(session.type_char("A")["ok"])
        self.assertFalse(session.type_char("B")["ok"])
        self.assertTrue(session.type_char("b")["ok"])
        session.drop()

    def test_follow_stage_shows_every_character(self):
        session = PracticeSession(FAKE_PASSWORD, stage=STAGE_FOLLOW)
        glyphs = [glyph for glyph, _state in session.slots()]
        self.assertEqual("".join(glyphs), FAKE_PASSWORD)
        session.drop()

    def test_hints_stage_hides_later_characters(self):
        session = PracticeSession(FAKE_PASSWORD, stage=STAGE_HINTS)
        glyphs = [glyph for glyph, _state in session.slots()]
        self.assertEqual(glyphs[0], FAKE_PASSWORD[0])
        self.assertTrue(all(glyph == "" for glyph in glyphs[1:]))
        session.type_char(FAKE_PASSWORD[0])
        glyphs = [glyph for glyph, _state in session.slots()]
        self.assertEqual(glyphs[0], FAKE_PASSWORD[0])
        self.assertEqual(glyphs[1], FAKE_PASSWORD[1])
        self.assertTrue(all(glyph == "" for glyph in glyphs[2:]))
        session.drop()

    def test_login_stage_uses_dots_and_backspace(self):
        session = PracticeSession("Ab", stage=STAGE_LOGIN)
        glyphs = [glyph for glyph, _state in session.slots()]
        self.assertEqual(glyphs, ["•", "•"])
        session.type_char("A")
        session.type_char("x")
        self.assertTrue(session.backspace())
        self.assertTrue(session.type_char("b")["ok"])
        self.assertTrue(session.finished)
        self.assertFalse(session.failed_round)
        session.drop()

    def test_progression_hides_more_after_successes(self):
        session = PracticeSession("Aa", stage=STAGE_FOLLOW)
        for _ in range(kids_password.SUCCESSES_TO_ADVANCE):
            session.restart_round()
            session.type_char("A")
            result = session.type_char("a")
            self.assertTrue(result["ok"])
        self.assertEqual(session.stage, STAGE_HINTS)
        for _ in range(kids_password.SUCCESSES_TO_ADVANCE):
            session.restart_round()
            session.type_char("A")
            session.type_char("a")
        self.assertEqual(session.stage, STAGE_LOGIN)
        progress = session.progress()
        self.assertEqual(set(progress), {"password_stage", "password_streak", "password_best"})
        self.assertNotIn("Aa", json.dumps(progress))
        session.drop()

    def test_shift_is_needed_for_capitals_and_symbols(self):
        self.assertTrue(needs_shift("A"))
        self.assertTrue(needs_shift("!"))
        self.assertFalse(needs_shift("a"))
        self.assertFalse(needs_shift("1"))
        session = PracticeSession("A!", stage=STAGE_FOLLOW)
        self.assertTrue(session.shift_needed())
        session.type_char("A")
        self.assertTrue(session.shift_needed())
        session.drop()

    def test_voice_feedback_is_a_single_character_name(self):
        self.assertEqual(spoken_feedback("A"), "A")
        self.assertEqual(spoken_feedback("z"), "zee")
        self.assertEqual(spoken_feedback("3"), "3")
        self.assertIsNone(spoken_feedback("!"))
        self.assertIsNone(spoken_feedback(FAKE_PASSWORD))
        self.assertIsNone(spoken_feedback(FAKE_PASSWORD[:2]))

    def test_drop_clears_secret_from_the_session(self):
        session = PracticeSession(FAKE_PASSWORD)
        session.drop()
        self.assertIsNone(session._password)
        self.assertEqual(session.slots(), [])

    def test_login_practice_asks_for_username_then_password(self):
        practice = LoginPractice(
            username=FAKE_USERNAME,
            password=FAKE_PASSWORD,
            username_stage=STAGE_FOLLOW,
            password_stage=STAGE_LOGIN,
        )
        self.assertEqual(practice.prompt(), "Type your student ID")
        self.assertEqual("".join(glyph for glyph, _state in practice.slots()), FAKE_USERNAME)
        for character in FAKE_USERNAME:
            result = practice.type_char(character)
        self.assertEqual(practice.step, "password")
        self.assertFalse(practice.finished)
        self.assertEqual(practice.prompt(), "Type your password")
        self.assertEqual([glyph for glyph, _state in practice.slots()], ["•"] * len(FAKE_PASSWORD))
        practice.drop()
        self.assertFalse(practice.password_loaded)

    def test_failed_username_then_correct_password_is_a_failed_login(self):
        practice = LoginPractice(username="12", password="Aa")
        practice.type_char("9")
        practice.type_char("1")
        result = practice.type_char("2")
        self.assertEqual(practice.step, "password")
        self.assertFalse(practice.finished)
        self.assertFalse(result["done"])
        practice.type_char("A")
        result = practice.type_char("a")
        self.assertTrue(practice.finished)
        self.assertTrue(practice.failed_round)
        self.assertFalse(result["ok"])
        practice.restart_round()
        self.assertFalse(practice.failed_round)
        practice.drop()

    def test_username_and_password_progress_stay_separate(self):
        practice = LoginPractice(
            username="12",
            password="Aa",
            username_stage=STAGE_FOLLOW,
            password_stage=STAGE_LOGIN,
        )
        practice.type_char("1")
        practice.type_char("2")
        self.assertEqual(practice.username_session.stage, STAGE_FOLLOW)
        self.assertEqual(practice.password_session.stage, STAGE_LOGIN)
        progress = practice.progress()
        self.assertEqual(progress["username_stage"], STAGE_FOLLOW)
        self.assertEqual(progress["password_stage"], STAGE_LOGIN)
        self.assertNotIn(FAKE_USERNAME, json.dumps(progress))
        practice.drop()

    def test_one_saved_secret_practices_only_that_secret(self):
        username_only = LoginPractice(username=FAKE_USERNAME)
        self.assertEqual(username_only.prompt(), "Type your student ID")
        for character in FAKE_USERNAME:
            result = username_only.type_char(character)
        self.assertTrue(result["done"])
        self.assertTrue(username_only.finished)
        username_only.drop()
        password_only = LoginPractice(password=FAKE_PASSWORD)
        self.assertEqual(password_only.prompt(), "Type your password")
        password_only.drop()


class LeakGuardTests(unittest.TestCase):
    def test_exception_text_omits_the_password(self):
        ring = MemoryKeyring()
        ring.locked = True
        kids_password.use_memory_backend(ring)
        try:
            store_password("abc", FAKE_PASSWORD)
        except KeyringUnavailable as exc:
            self.assertNotIn(FAKE_PASSWORD, str(exc))
            self.assertNotIn(FAKE_PASSWORD, repr(exc))
        else:
            self.fail("locked keyring stored a password")

    def test_stderr_from_failed_store_omits_the_password(self):
        ring = MemoryKeyring()
        ring.available = False
        kids_password.use_memory_backend(ring)
        captured = io.StringIO()
        with mock.patch("sys.stderr", captured):
            try:
                store_password("abc", FAKE_PASSWORD)
            except KeyringUnavailable:
                pass
        self.assertNotIn(FAKE_PASSWORD, captured.getvalue())


if __name__ == "__main__":
    unittest.main()
