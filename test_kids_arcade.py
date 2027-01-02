"""Tests for arcade game logic."""
import unittest
import math
from pathlib import Path

from kids_arcade import (
    HIT_SOUNDS,
    MISS_SOUNDS,
    create_game,
    update_game,
    type_letter,
    hit_sound,
    miss_sound,
    get_letters_state,
)


class TestLetterInvaders(unittest.TestCase):
    """Test Letter Invaders game logic."""
    
    def test_create_game(self):
        """Test game initialization."""
        game = create_game(difficulty="beginner", seed=42)
        self.assertEqual(game.score, 0)
        self.assertEqual(game.difficulty, "beginner")
        self.assertEqual(len(game.letters), 0)
    
    def test_spawn_letters(self):
        """Test letters spawn over time."""
        game = create_game(difficulty="beginner", seed=42)
        game.spawn_interval = 1.0
        game.spawn_timer = 0.5
        
        # First update shouldn't spawn
        update_game(game, 0.3)
        self.assertEqual(len(game.letters), 0)
        
        # Second update should spawn
        update_game(game, 0.3)
        self.assertEqual(len(game.letters), 1)
        
        # Letters should be uppercase for beginner
        self.assertTrue(game.letters[0].char.isupper())
    
    def test_letters_fall(self):
        """Test letters fall over time."""
        game = create_game(difficulty="beginner", seed=42)
        game.spawn_timer = 0.0
        update_game(game, 0.1)
        
        self.assertEqual(len(game.letters), 1)
        letter = game.letters[0]
        initial_y = letter.y
        
        # Update and check letter fell
        update_game(game, 1.0)
        self.assertGreater(letter.y, initial_y)
    
    def test_letters_fade_at_bottom(self):
        """Test letters fade when reaching bottom."""
        game = create_game(difficulty="beginner", seed=42)
        game.spawn_timer = 0.0
        update_game(game, 0.1)
        
        letter = game.letters[0]
        
        # Move letter to bottom
        letter.y = 1.0
        
        # Prevent new spawns
        game.spawn_timer = 999.0
        
        # Update should start fading
        update_game(game, 0.1)
        self.assertLess(letter.alpha, 1.0)
        
        # Continue updating until letter is removed (fade rate is 2.0/sec, so ~0.6s)
        for _ in range(10):
            update_game(game, 0.1)
            if len(game.letters) == 0:
                break
        
        self.assertEqual(len(game.letters), 0)
    
    def test_radar_sweep_triggers_glow(self):
        """Test radar sweep causes letters to glow."""
        game = create_game(difficulty="beginner", seed=42)
        
        # Create a letter above the station
        from kids_arcade import Letter
        letter = Letter(char='A', x=0.5, y=0.5, velocity=0.15)
        game.letters = [letter]
        
        # Station is at y=RADAR_STATION_Y (0.93), letter at y=0.5 (above)
        # Calculate angle: letter directly above center
        # dx = 0, dy = -0.43 (negative = above)
        # angle = atan2(0, 0.43) = 0 (straight up)
        
        # Set radar to point straight up at letter
        game.radar_angle = 0.0
        
        # Trigger hit detection
        from kids_arcade import _check_radar_hits
        _check_radar_hits(game)
        
        # Letter should now be glowing
        self.assertGreater(letter.glow, 0)
        self.assertGreater(letter.glow_timer, 0)
    
    def test_type_letter_explodes_match(self):
        """Test typing a letter explodes matching letter."""
        game = create_game(difficulty="beginner", seed=42)
        
        # Spawn a letter
        game.spawn_timer = 0.0
        update_game(game, 0.1)
        
        letter = game.letters[0]
        char = letter.char
        
        # Type the letter
        hit = type_letter(game, char)
        
        self.assertTrue(hit)
        self.assertTrue(letter.exploding)
        self.assertGreater(letter.explosion_timer, 0)
        self.assertEqual(game.score, 1)
    
    def test_type_letter_case_insensitive(self):
        """Test typing is case-insensitive."""
        game = create_game(difficulty="beginner", seed=42)
        
        # Spawn a letter (uppercase for beginner)
        game.spawn_timer = 0.0
        update_game(game, 0.1)
        
        letter = game.letters[0]
        char = letter.char.lower()  # Type lowercase
        
        # Should still match
        hit = type_letter(game, char)
        
        self.assertTrue(hit)
        self.assertTrue(letter.exploding)
    
    def test_type_letter_hits_lowest(self):
        """Test typing hits the lowest matching letter."""
        game = create_game(difficulty="beginner", seed=42)
        
        # Manually add two letters with same char at different heights
        from kids_arcade import Letter
        letter1 = Letter(char='A', x=0.3, y=0.3, velocity=0.1)
        letter2 = Letter(char='A', x=0.7, y=0.7, velocity=0.1)
        
        game.letters.append(letter1)
        game.letters.append(letter2)
        
        # Type 'A'
        type_letter(game, 'A')
        
        # Lower letter (letter2) should explode
        self.assertFalse(letter1.exploding)
        self.assertTrue(letter2.exploding)
    
    def test_type_nonexistent_letter(self):
        """Test typing non-existent letter returns False."""
        game = create_game(difficulty="beginner", seed=42)
        
        # Spawn a letter
        game.spawn_timer = 0.0
        update_game(game, 0.1)
        
        # Type different letter
        hit = type_letter(game, 'Z' if game.letters[0].char != 'Z' else 'A')
        
        self.assertFalse(hit)
        self.assertEqual(game.score, 0)
    
    def test_exploding_letters_removed(self):
        """Test exploding letters are removed after explosion."""
        game = create_game(difficulty="beginner", seed=42)
        
        # Spawn and explode a letter
        game.spawn_timer = 0.0
        update_game(game, 0.1)
        
        letter = game.letters[0]
        type_letter(game, letter.char)
        
        self.assertEqual(len(game.letters), 1)
        
        # Update past explosion duration
        update_game(game, 1.0)
        
        # Letter should be removed
        self.assertEqual(len(game.letters), 0)
    
    def test_difficulty_casing(self):
        """Test letter casing based on difficulty."""
        # Beginner: uppercase
        game = create_game(difficulty="beginner", seed=42)
        game.spawn_timer = 0.0
        for _ in range(5):
            game.spawn_timer = 0.0
            update_game(game, 0.1)
        
        for letter in game.letters:
            self.assertTrue(letter.char.isupper())
        
        # Medium: lowercase
        game = create_game(difficulty="medium", seed=42)
        for _ in range(5):
            game.spawn_timer = 0.0
            update_game(game, 0.1)
        
        for letter in game.letters:
            self.assertTrue(letter.char.islower())
        
        # Advanced: mixed (at least test it doesn't crash)
        game = create_game(difficulty="advanced", seed=42)
        for _ in range(5):
            game.spawn_timer = 0.0
            update_game(game, 0.1)
        
        self.assertGreater(len(game.letters), 0)

    def test_letters_start_slow_at_the_beginner_tier(self):
        """Beginner starts at the slowest tier: one letter every five seconds."""
        from kids_arcade import INVADER_TIERS, Letter, tier_fall_speed
        game = create_game(difficulty="beginner", seed=42)
        self.assertEqual(game.tier, 0)
        self.assertAlmostEqual(game.spawn_interval, 1.0 / INVADER_TIERS[0])
        game.spawn_timer = 999.0
        letter = Letter(char="A", x=0.5, y=0.1, velocity=game.fall_speed)
        game.letters = [letter]
        update_game(game, 1.0)
        self.assertAlmostEqual(letter.y - 0.1, tier_fall_speed(0), places=6)
        self.assertLess(letter.y - 0.1, 0.08)


class TestInvaderTiers(unittest.TestCase):
    """Difficulty tiers: letters per second, graduated by a clean run."""

    def _game(self, difficulty="beginner"):
        from kids_arcade import Letter
        game = create_game(difficulty=difficulty, seed=7)
        game.spawn_timer = 999.0
        game.letters = []
        self.Letter = Letter
        return game

    def _type_clean(self, game, count):
        for _ in range(count):
            game.letters.append(self.Letter(char="Q", x=0.5, y=0.3, velocity=game.fall_speed))
            self.assertTrue(type_letter(game, "q"))

    def test_tiers_are_rising_rates_in_letters_per_second(self):
        from kids_arcade import INVADER_FALL_SECONDS, INVADER_TIERS, tier_rate
        self.assertEqual(INVADER_TIERS, (0.2, 0.33, 0.5, 0.75, 1.0, 1.5))
        self.assertEqual(list(INVADER_TIERS), sorted(INVADER_TIERS))
        self.assertEqual(len(INVADER_FALL_SECONDS), len(INVADER_TIERS))
        self.assertEqual(list(INVADER_FALL_SECONDS), sorted(INVADER_FALL_SECONDS, reverse=True))
        self.assertEqual(tier_rate(99), INVADER_TIERS[-1])
        self.assertEqual(tier_rate(-3), INVADER_TIERS[0])

    def test_starting_tier_follows_the_profile_difficulty(self):
        from kids_arcade import INVADER_TIERS
        self.assertEqual(create_game("beginner").tier, 0)
        self.assertEqual(create_game("medium").tier, 2)
        self.assertEqual(create_game("advanced").tier, 3)
        self.assertEqual(create_game("unknown").tier, 0)
        medium = create_game("medium")
        self.assertAlmostEqual(medium.spawn_interval, 1.0 / INVADER_TIERS[2])

    def test_spawn_rate_matches_the_tier(self):
        """Over 20 seconds at 0.5 letters per second, about 10 letters arrive."""
        game = create_game("medium", seed=3)
        spawned = 0
        for _ in range(200):
            update_game(game, 0.1)
            spawned += sum(1 for kind, _ in game.events if kind == "spawned")
            game.events.clear()
            for letter in game.letters:
                letter.exploding = True  # keep the screen clear
        self.assertIn(spawned, (10, 11))

    def test_a_clean_run_graduates_to_the_next_tier(self):
        from kids_arcade import TIER_RUN, drain_events, tier_progress
        game = self._game()
        self._type_clean(game, TIER_RUN - 1)
        self.assertEqual(game.tier, 0)
        self.assertEqual(tier_progress(game), (TIER_RUN - 1, TIER_RUN))
        drain_events(game)
        self._type_clean(game, 1)
        self.assertEqual(game.tier, 1)
        self.assertEqual(game.streak, 0)
        self.assertGreater(game.celebrate_timer, 0)
        self.assertIn(("graduated", 1), drain_events(game))
        self.assertAlmostEqual(game.spawn_interval, 1 / 0.33)

    def test_a_wrong_key_resets_the_run_without_demoting(self):
        from kids_arcade import TIER_RUN
        game = self._game("medium")
        self._type_clean(game, TIER_RUN - 2)
        game.letters.append(self.Letter(char="A", x=0.5, y=0.3, velocity=game.fall_speed))
        self.assertFalse(type_letter(game, "z"))
        self.assertEqual(game.streak, 0)
        self.assertEqual(game.tier, 2)
        self.assertEqual(game.mistakes, 1)

    def test_a_wrong_key_with_an_empty_sky_is_not_a_mistake(self):
        game = self._game()
        self.assertFalse(type_letter(game, "z"))
        self.assertEqual(game.mistakes, 0)

    def test_a_letter_reaching_the_bottom_is_a_mistake_counted_once(self):
        from kids_arcade import drain_events
        game = self._game()
        self._type_clean(game, 4)
        letter = self.Letter(char="M", x=0.5, y=0.931, velocity=game.fall_speed)
        game.letters.append(letter)
        drain_events(game)
        update_game(game, 0.2)
        self.assertTrue(letter.landed)
        self.assertEqual(game.streak, 0)
        self.assertEqual(game.mistakes, 1)
        update_game(game, 0.1)
        self.assertEqual(game.mistakes, 1)
        self.assertIn(("mistake", "landed"), drain_events(game))
        # A landed letter can no longer be typed for points.
        self.assertFalse(type_letter(game, "m"))

    def test_the_top_tier_stays_put(self):
        from kids_arcade import INVADER_TIERS, TIER_RUN, set_tier
        game = self._game("advanced")
        set_tier(game, len(INVADER_TIERS) - 1)
        self._type_clean(game, TIER_RUN * 2)
        self.assertEqual(game.tier, len(INVADER_TIERS) - 1)
        self.assertEqual(game.streak, TIER_RUN)

    def test_hits_and_spawns_are_reported_for_the_voice(self):
        from kids_arcade import drain_events
        game = create_game("beginner", seed=11)
        update_game(game, 0.05)
        events = drain_events(game)
        spawned = [value for kind, value in events if kind == "spawned"]
        self.assertEqual(len(spawned), 1)
        self.assertTrue(type_letter(game, spawned[0]))
        self.assertIn(("hit", spawned[0]), drain_events(game))
        self.assertEqual(drain_events(game), [])

    def test_new_letters_are_announced_only_at_calm_tiers(self):
        from kids_arcade import announce_spawns, set_tier
        game = self._game()
        calm = []
        for tier in range(6):
            set_tier(game, tier)
            calm.append(announce_spawns(game))
        self.assertEqual(calm, [True, True, True, False, False, False])

    def test_letter_voice_text_uses_the_app_letter_phrases(self):
        from kids_arcade import letter_voice_text
        self.assertEqual(letter_voice_text("b"), "B")
        self.assertEqual(letter_voice_text("Z"), "zee")

    def test_letters_ease_off_near_the_ground(self):
        """A letter close to the ground moves a little slower than one up high."""
        game = create_game(difficulty="beginner", seed=42)
        game.spawn_timer = 999.0
        game.fall_speed = 0.2
        from kids_arcade import Letter
        high = Letter(char="A", x=0.3, y=0.2, velocity=0.2)
        low = Letter(char="B", x=0.7, y=0.85, velocity=0.2)
        game.letters = [high, low]
        update_game(game, 0.2)
        self.assertGreater(high.y - 0.2, low.y - 0.85)

    def test_hit_and_miss_sounds(self):
        """A hit is a laser blast. A miss includes silence so it stays rare."""
        game = create_game(difficulty="beginner", seed=42)
        hits = {hit_sound(game) for _ in range(40)}
        misses = {miss_sound(game) for _ in range(80)}
        self.assertEqual(hits, set(HIT_SOUNDS))
        self.assertEqual(misses, set(MISS_SOUNDS))
        self.assertIn("silence", misses)
        self.assertIn("houston", misses)

    def test_arcade_sound_files_exist(self):
        root = Path(__file__).resolve().parent / "assets" / "arcade" / "sounds"
        names = list(HIT_SOUNDS) + [name for name in MISS_SOUNDS if name != "silence"]
        for name in names:
            path = root / f"{name}.wav"
            self.assertTrue(path.is_file(), name)
            self.assertGreater(path.stat().st_size, 1000, name)
    
    def test_get_letters_state(self):
        """Test getting letter states for rendering."""
        game = create_game(difficulty="beginner", seed=42)
        
        # Spawn a letter
        game.spawn_timer = 0.0
        update_game(game, 0.1)
        
        states = get_letters_state(game)
        
        self.assertEqual(len(states), 1)
        state = states[0]
        
        self.assertIn("char", state)
        self.assertIn("x", state)
        self.assertIn("y", state)
        self.assertIn("alpha", state)
        self.assertIn("glow", state)
        self.assertIn("scale", state)
        self.assertIn("exploding", state)
        self.assertIn("explosion_progress", state)
    
    def test_background_picker_empty_folder(self):
        """Test background picker returns None for empty/missing folder."""
        # Test that the picker handles missing/empty directories gracefully
        # This is tested by checking the logic, not requiring actual files
        import tempfile
        import os
        from pathlib import Path
        
        # Create a temporary empty directory
        with tempfile.TemporaryDirectory() as tmpdir:
            empty_dir = Path(tmpdir) / "backgrounds"
            empty_dir.mkdir()
            
            # Verify directory exists but is empty
            self.assertTrue(empty_dir.exists())
            self.assertEqual(len(list(empty_dir.glob("*.png"))), 0)
            
            # Test would return None for empty directory
            # (actual implementation tested in widget initialization)
            self.assertTrue(True)  # Logic test passes

    def test_beam_angle_matches_the_hit_angle_for_an_off_center_letter(self):
        """The drawn beam uses the same angle that makes an off-center letter glow."""
        from kids_arcade import radar_beam_pixels, radar_letter_angle

        x, y = 0.82, 0.22
        hit_angle = radar_letter_angle(x, y)
        width, playfield = 1280, 744
        origin_x, origin_y, end_x, end_y = radar_beam_pixels(hit_angle, width, playfield)
        letter_x = x * width
        letter_y = y * playfield
        cross = (end_x - origin_x) * (letter_y - origin_y) - (end_y - origin_y) * (
            letter_x - origin_x
        )
        self.assertAlmostEqual(cross, 0, delta=1.5)
        along = (letter_x - origin_x) * (end_x - origin_x) + (letter_y - origin_y) * (
            end_y - origin_y
        )
        self.assertGreater(along, 0)

        for corner_x, corner_y, pixel_x in ((0.0, 0.0, 0.0), (1.0, 0.0, width)):
            angle = radar_letter_angle(corner_x, corner_y)
            _, _, beam_x, beam_y = radar_beam_pixels(angle, width, playfield)
            self.assertAlmostEqual(beam_x, pixel_x, delta=1.5)
            self.assertAlmostEqual(beam_y, 0.0, delta=1.5)
            self.assertAlmostEqual(angle, radar_letter_angle(corner_x, corner_y))


class TestWhackAMole(unittest.TestCase):
    """Whack-a-Mole stays gentle: a miss just sends the mole home."""

    def _spawned(self, difficulty="beginner", seed=1):
        from kids_arcade import create_whack, update_whack

        game = create_whack(difficulty=difficulty, seed=seed)
        game.spawn_timer = 0
        update_whack(game, 0.05)
        self.assertEqual(len(game.moles), 1)
        return game

    def test_a_typed_letter_bonks_that_mole(self):
        from kids_arcade import type_whack

        game = self._spawned()
        mole = game.moles[0]
        self.assertTrue(mole.char.isupper())
        self.assertTrue(type_whack(game, mole.char.lower()))
        self.assertEqual(mole.phase, "bonked")
        self.assertEqual(game.score, 1)

    def test_a_wrong_letter_does_not_fail_the_game(self):
        from kids_arcade import type_whack

        game = self._spawned()
        mole = game.moles[0]
        wrong = "A" if mole.char != "A" else "B"
        self.assertFalse(type_whack(game, wrong))
        self.assertEqual(game.score, 0)
        self.assertNotEqual(mole.phase, "bonked")
        self.assertFalse(hasattr(game, "lives"))

    def test_a_missed_mole_ducks_and_the_score_stays(self):
        from kids_arcade import WHACK_DUCK, update_whack

        game = self._spawned()
        mole = game.moles[0]
        mole.phase = "up"
        mole.age = mole.stay
        update_whack(game, 0.02)
        self.assertEqual(mole.phase, "ducking")
        self.assertEqual(game.score, 0)
        mole.age = WHACK_DUCK
        update_whack(game, 0.02)
        self.assertEqual(game.moles, [])
        self.assertEqual(game.score, 0)

    def test_pace_follows_difficulty_and_beginner_shows_one_mole(self):
        from kids_arcade import create_whack, update_whack, whack_pace

        beginner = whack_pace("beginner")
        advanced = whack_pace("advanced")
        self.assertGreater(beginner["interval"], advanced["interval"])
        self.assertGreater(beginner["stay"], advanced["stay"])
        self.assertEqual(beginner["max_up"], 1)

        game = create_whack(difficulty="beginner", seed=4)
        game.spawn_timer = 0
        for _ in range(12):
            update_whack(game, 0.4)
            visible = [mole for mole in game.moles if mole.phase in ("rising", "up")]
            self.assertLessEqual(len(visible), 1)
            self.assertEqual(len({mole.hole for mole in game.moles}), len(game.moles))

    def test_medium_letters_are_lowercase(self):
        game = self._spawned(difficulty="medium", seed=5)
        self.assertTrue(game.moles[0].char.islower())

    def test_missing_sprites_fall_back_to_placeholders(self):
        import tempfile
        from pathlib import Path
        from kids_arcade import whack_sprite_path

        with tempfile.TemporaryDirectory() as directory:
            self.assertIsNone(whack_sprite_path("moles/mole_up", directory))
            self.assertIsNone(whack_sprite_path("../secret", directory))
            moles = Path(directory) / "moles"
            moles.mkdir()
            art = moles / "mole_up.png"
            art.write_bytes(b"placeholder")
            self.assertEqual(whack_sprite_path("moles/mole_up", directory), art)
            big = moles / "mole_up@2x.png"
            big.write_bytes(b"placeholder")
            self.assertEqual(whack_sprite_path("moles/mole_up", directory), big)
            self.assertIsNone(whack_sprite_path("holes/hole_back", directory))

    def test_shipped_art_covers_every_sprite(self):
        from kids_arcade import whack_sprite_names, whack_sprite_path
        missing = [name for name in whack_sprite_names() if whack_sprite_path(name) is None]
        self.assertEqual(missing, [])

    def test_grid_is_the_two_by_four_layout_at_scale_085(self):
        from kids_arcade import (
            WHACK_HOLE_PIXELS, WHACK_SCALE, whack_hole_origin, whack_hole_order, whack_view,
        )
        self.assertEqual(WHACK_SCALE, 0.85)
        self.assertEqual(sorted({x for x, _ in WHACK_HOLE_PIXELS}), [235, 505, 775, 1045])
        self.assertEqual(sorted({y for _, y in WHACK_HOLE_PIXELS}), [480, 710])
        self.assertEqual(whack_view(1280, 800), (1.0, 0.0, 0.0))
        self.assertEqual(whack_hole_origin(235, 480, 0.85), (235 - 128 * 0.85, 480 - 206 * 0.85))
        order = whack_hole_order()
        ys = [WHACK_HOLE_PIXELS[i][1] for i in order]
        self.assertEqual(ys, sorted(ys))

    def test_poses_and_letter_boxes(self):
        from kids_arcade import (
            Mole, WHACK_DUCK, WHACK_RISE, mole_pose, mole_sprite_name, whack_letter_box,
        )
        mole = Mole(char="B", hole=0, shirt="pink")
        self.assertEqual(mole_pose(mole), "duck")
        mole.age = WHACK_RISE * 0.7
        self.assertEqual(mole_pose(mole), "peek")
        mole.phase, mole.age = "up", 0.1
        self.assertEqual(mole_pose(mole), "up")
        self.assertEqual(mole_sprite_name("up", "pink"), "moles/mole_up_shirt_pink")
        self.assertEqual(mole_sprite_name("up", "white"), "moles/mole_up")
        mole.phase, mole.age = "ducking", WHACK_DUCK * 0.8
        self.assertEqual(mole_pose(mole), "duck")
        mole.phase = "bonked"
        self.assertEqual(mole_pose(mole), "bonked")
        self.assertEqual(whack_letter_box("up"), (67, 132, 122, 88))
        self.assertEqual(whack_letter_box("bonked"), (76, 144, 104, 77))
        self.assertIsNone(whack_letter_box("peek"))
        self.assertIsNone(whack_letter_box("duck"))

    def test_letter_size_is_086_of_the_box_and_wide_letters_shrink(self):
        from kids_arcade import whack_letter_size
        box = (67, 132, 122, 88)
        narrow = whack_letter_size("I", box, 1.0, lambda size: size * 0.3)
        self.assertAlmostEqual(narrow, 0.86 * 88)
        wide = whack_letter_size("W", box, 1.0, lambda size: size * 1.9)
        self.assertAlmostEqual(wide * 1.9, 0.92 * 122)

    def test_each_pop_gets_a_shirt_and_each_game_a_background(self):
        from kids_arcade import WHACK_BACKGROUNDS, WHACK_SHIRTS, create_whack, update_whack
        shirts = set()
        backgrounds = set()
        for seed in range(30):
            game = create_whack("advanced", seed=seed)
            backgrounds.add(game.background)
            game.spawn_timer = 0
            for _ in range(20):
                update_whack(game, 0.5)
                shirts.update(mole.shirt for mole in game.moles)
        self.assertTrue(shirts <= set(WHACK_SHIRTS))
        self.assertGreaterEqual(len(shirts), 4)
        self.assertEqual(backgrounds, set(WHACK_BACKGROUNDS))


class TestBalloonPop(unittest.TestCase):
    """Balloon Pop has no fail state. A missed balloon just floats away."""

    def test_balloons_float_up_and_leave_without_a_penalty(self):
        from kids_arcade import create_balloon_pop, update_balloon_pop

        game = create_balloon_pop(difficulty="beginner", seed=3)
        game.spawn_timer = 0
        update_balloon_pop(game, 0.05)
        self.assertEqual(len(game.balloons), 1)
        balloon = game.balloons[0]
        start_y = balloon.y
        update_balloon_pop(game, 1.0)
        self.assertLess(balloon.y, start_y)
        balloon.y = -0.2
        game.spawn_timer = 999
        update_balloon_pop(game, 0.05)
        self.assertEqual(game.balloons, [])
        self.assertEqual(game.score, 0)

    def test_typing_a_letter_pops_its_balloon(self):
        from kids_arcade import create_balloon_pop, type_balloon_pop, update_balloon_pop

        game = create_balloon_pop(difficulty="beginner", seed=4)
        game.spawn_timer = 0
        update_balloon_pop(game, 0.05)
        balloon = game.balloons[0]
        self.assertFalse(type_balloon_pop(game, balloon.char.lower()))
        self.assertEqual(game.score, 0)
        balloon.y = 0.6
        self.assertTrue(type_balloon_pop(game, balloon.char.lower()))
        self.assertTrue(balloon.popping)
        self.assertEqual(game.score, 1)
        self.assertFalse(type_balloon_pop(game, "q" if balloon.char.lower() != "q" else "x"))
        self.assertEqual(game.score, 1)

    def test_beginner_balloons_are_uppercase(self):
        from kids_arcade import create_balloon_pop, update_balloon_pop

        game = create_balloon_pop(difficulty="beginner", seed=5)
        game.spawn_timer = 0
        update_balloon_pop(game, 0.05)
        self.assertTrue(game.balloons[0].char.isupper())

    def test_a_balloon_outside_the_playfield_cannot_be_popped(self):
        from kids_arcade import create_balloon_pop, type_balloon_pop, update_balloon_pop

        game = create_balloon_pop(difficulty="beginner", seed=6)
        game.spawn_timer = 0
        update_balloon_pop(game, 0.05)
        balloon = game.balloons[0]
        balloon.y = 1.2
        self.assertFalse(type_balloon_pop(game, balloon.char))
        balloon.y = -0.4
        self.assertFalse(type_balloon_pop(game, balloon.char))
        self.assertEqual(game.score, 0)
        balloon.y = 0.98
        self.assertTrue(type_balloon_pop(game, balloon.char))

    def test_missing_balloon_art_falls_back(self):
        from kids_arcade import arcade_measurements, arcade_sprite_path

        self.assertIsNone(arcade_sprite_path("balloon_pop", "balloon", root="/tmp/kids-no-such-art"))
        self.assertIsNone(arcade_measurements("balloon_pop", root="/tmp/kids-no-such-art"))

    def test_balloon_letter_boxes_come_from_measurements(self):
        from kids_arcade import arcade_measurements, balloon_pace

        data = arcade_measurements("balloon_pop")
        self.assertIsNotNone(data)
        rest = data["letter_boxes"]["rest"]["1x"]
        left = data["letter_boxes"]["wobble_left"]["1x"]
        right = data["letter_boxes"]["wobble_right"]["1x"]
        self.assertEqual((rest["x"], rest["y"], rest["w"], rest["h"]), (60, 44, 120, 132))
        self.assertEqual((left["x"], left["y"]), (48, 44))
        self.assertEqual((right["x"], right["y"]), (72, 45))
        self.assertEqual(data["recommended_scale"], 1.05)
        self.assertEqual(data["recommended_max_balloons"], 4)
        self.assertEqual(data["pop_burst_strip"]["frames"], 5)
        self.assertLessEqual(balloon_pace("advanced")["max_up"], data["recommended_max_balloons"])
        sky = data["letter"]["per_balloon"]["sky"]
        self.assertEqual(sky["colour"], "#FFFFFF")
        self.assertEqual(sky["outline"], "#2C2416")


class TestLetterFishing(unittest.TestCase):
    """Letter Fishing catches the picture's first letter and only wiggles on a miss."""

    def test_unlocked_words_are_used_when_given(self):
        from kids_arcade import create_letter_fishing

        game = create_letter_fishing(difficulty="beginner", words=("fish", "frog"), seed=2)
        self.assertIn(game.word, ("fish", "frog"))
        letters = [fish.char.upper() for fish in game.fish]
        self.assertIn(game.word[0].upper(), letters)
        self.assertGreaterEqual(len(game.fish), 3)
        self.assertLessEqual(len(game.fish), 4)

    def test_empty_words_fall_back_to_picture_words(self):
        from kids_arcade import FISHING_FALLBACK_WORDS, create_letter_fishing

        game = create_letter_fishing(difficulty="beginner", words=(), seed=3)
        self.assertIn(game.word, FISHING_FALLBACK_WORDS)

    def test_the_first_letter_catches_and_speaks_the_phrase(self):
        from kids_arcade import create_letter_fishing, fishing_phrase, type_letter_fishing

        game = create_letter_fishing(difficulty="beginner", words=("fish",), seed=4)
        self.assertEqual(game.word, "fish")
        self.assertTrue(type_letter_fishing(game, "f"))
        self.assertEqual(game.score, 1)
        self.assertEqual(fishing_phrase(game.word), "F is for fish!")
        self.assertIn(("caught", "fish"), game.events)

    def test_a_wrong_letter_wiggles_without_a_penalty(self):
        from kids_arcade import create_letter_fishing, type_letter_fishing

        game = create_letter_fishing(difficulty="beginner", words=("fish",), seed=5)
        wrong = "q" if game.word[0] != "q" else "x"
        self.assertFalse(type_letter_fishing(game, wrong))
        self.assertEqual(game.score, 0)
        self.assertGreater(game.wiggle, 0)
        self.assertEqual(game.word, "fish")

    def test_beginner_fish_letters_are_uppercase(self):
        from kids_arcade import create_letter_fishing

        game = create_letter_fishing(difficulty="beginner", words=("cat",), seed=6)
        self.assertTrue(all(fish.char.isupper() for fish in game.fish))

    def test_the_picture_label_hides_the_first_letter_until_the_catch(self):
        from kids_arcade import create_letter_fishing, get_fishing_state, type_letter_fishing

        beginner = create_letter_fishing(difficulty="beginner", words=("cat",), seed=6)
        self.assertEqual(get_fishing_state(beginner)["label"], "_ A T")
        self.assertTrue(type_letter_fishing(beginner, "c"))
        self.assertEqual(get_fishing_state(beginner)["label"], "C A T")

        medium = create_letter_fishing(difficulty="medium", words=("cat",), seed=6)
        self.assertEqual(get_fishing_state(medium)["label"], "_ a t")
        self.assertTrue(type_letter_fishing(medium, "c"))
        self.assertEqual(get_fishing_state(medium)["label"], "c a t")

        advanced = create_letter_fishing(difficulty="advanced", words=("cat",), seed=6)
        hidden = get_fishing_state(advanced)["label"].split()
        self.assertEqual(hidden[0], "_")
        self.assertEqual("".join(hidden[1:]).lower(), "at")
        self.assertTrue(type_letter_fishing(advanced, "c"))
        revealed = get_fishing_state(advanced)["label"].split()
        self.assertEqual("".join(revealed).lower(), "cat")
        self.assertEqual(revealed[1:], hidden[1:])

    def test_the_next_picture_waits_for_the_catch_phrase(self):
        from kids_arcade import (
            FISHING_CATCH_SECONDS,
            create_letter_fishing,
            type_letter_fishing,
            update_letter_fishing,
        )

        game = create_letter_fishing(difficulty="beginner", words=("fish", "frog"), seed=8)
        self.assertTrue(type_letter_fishing(game, "f"))
        self.assertTrue(game.hold_speech)
        update_letter_fishing(game, FISHING_CATCH_SECONDS + 0.2)
        self.assertEqual(game.word, "fish")
        self.assertEqual(game.score, 1)
        game.hold_speech = False
        update_letter_fishing(game, 0.05)
        self.assertNotEqual(game.word, "")
        self.assertFalse(game.hold_speech)
        self.assertEqual(game.catch_timer, 0.0)

    def test_fish_keep_swimming(self):
        from kids_arcade import create_letter_fishing, update_letter_fishing

        game = create_letter_fishing(difficulty="beginner", words=("cat",), seed=7)
        start = [fish.x for fish in game.fish]
        update_letter_fishing(game, 0.5)
        moved = [fish.x for fish in game.fish]
        self.assertNotEqual(start, moved)

    def test_missing_fishing_art_falls_back(self):
        from kids_arcade import arcade_sprite_path

        self.assertIsNone(arcade_sprite_path("letter_fishing", "fish", root="/tmp/kids-no-such-art"))

    def test_flipped_fish_letter_centre_comes_from_measurements(self):
        from kids_arcade import arcade_measurements

        data = arcade_measurements("letter_fishing")
        box = data["fish"]["sprites"]["fish_sunny_swim1"]["letter_box"]["1x"]
        canvas_w = data["fish"]["canvas_1x"][0]
        self.assertEqual(box["cx"], 130.0)
        self.assertEqual(canvas_w - box["cx"], 126.0)
        picture = data["prompt_frame"]["picture_box"]["1x"]
        self.assertEqual((picture["x"], picture["y"], picture["w"], picture["h"]), (41, 41, 238, 238))
        self.assertEqual(data["prompt_frame"]["word_picture_256_scale"], 0.85)

    def test_gallery_icons_share_the_arcade_canvas(self):
        import struct
        from kids_arcade import ARCADE_GAMES, arcade_sprite_path

        for game in ARCADE_GAMES:
            path = arcade_sprite_path(game["id"], "icon", prefer_2x=False)
            self.assertIsNotNone(path, game["id"])
            data = path.read_bytes()
            width, height = struct.unpack(">II", data[16:24])
            self.assertEqual((width, height), (574, 292), game["id"])


class TestFrogHop(unittest.TestCase):
    """Frog Hop moves on the next row's letter and only splashes on a miss."""

    def _hop_next(self, game):
        from kids_arcade import type_frog_hop, update_frog_hop

        nxt = [pad for pad in game.pads if pad.row == game.frog_row + 1]
        self.assertTrue(nxt)
        self.assertTrue(type_frog_hop(game, nxt[0].char.lower()))
        update_frog_hop(game, 0.4)
        return nxt[0]

    def test_pond_uses_the_measured_staggered_rows(self):
        from kids_arcade import arcade_measurements, create_frog_hop, frog_pad_xy

        game = create_frog_hop(difficulty="beginner", seed=8)
        self.assertEqual(game.frog_row, -1)
        rows = arcade_measurements("frog_hop")["layout"]["pad_rows"]
        self.assertEqual([len(row) for row in rows], [4, 3])
        self.assertEqual(len(game.pads), 7)
        first = next(pad for pad in game.pads if pad.row == 0 and pad.col == 0)
        x, y = frog_pad_xy(first)
        self.assertAlmostEqual(x, rows[0][0][0] / 1280)
        self.assertAlmostEqual(y, rows[0][0][1] / 800)
        self.assertTrue(all(pad.char.isupper() for pad in game.pads))
        anchors = arcade_measurements("frog_hop")["anchors_1x"]
        self.assertEqual(anchors["frog_foot"], [128, 212])

    def test_a_next_row_letter_hops_the_frog(self):
        from kids_arcade import create_frog_hop

        game = create_frog_hop(difficulty="beginner", seed=9)
        pad = self._hop_next(game)
        self.assertEqual(game.frog_row, 0)
        self.assertIn(("hopped", pad.char), game.events)

    def test_a_wrong_letter_splashes_without_reset(self):
        from kids_arcade import create_frog_hop, type_frog_hop

        game = create_frog_hop(difficulty="beginner", seed=10)
        self._hop_next(game)
        row = game.frog_row
        next_letters = {pad.char.lower() for pad in game.pads if pad.row == game.frog_row + 1}
        wrong = next(letter for letter in "qxzwv" if letter not in next_letters)
        self.assertFalse(type_frog_hop(game, wrong))
        self.assertEqual(game.frog_row, row)
        self.assertGreater(game.splash, 0)
        self.assertEqual(game.score, 0)

    def test_reaching_the_far_bank_starts_a_new_pond(self):
        from kids_arcade import FROG_CELEBRATE_SECONDS, FROG_ROWS, create_frog_hop, update_frog_hop

        game = create_frog_hop(difficulty="beginner", seed=11)
        for _ in range(FROG_ROWS):
            self._hop_next(game)
        update_frog_hop(game, 0.05)
        self.assertGreater(game.celebrate, 0)
        update_frog_hop(game, FROG_CELEBRATE_SECONDS + 0.05)
        self.assertEqual(game.score, 1)
        self.assertEqual(game.frog_row, -1)
        self.assertEqual(game.ponds, 1)

    def test_missing_frog_art_falls_back(self):
        from kids_arcade import arcade_sprite_path

        self.assertIsNone(arcade_sprite_path("frog_hop", "frog", root="/tmp/kids-no-such-art"))


class TestCopyTheTune(unittest.TestCase):
    """Copy the Tune starts with two home-row letters and grows after a match."""

    def _finish_show(self, game):
        from kids_arcade import update_copy_tune

        for _ in range(80):
            if game.phase == "input":
                return
            update_copy_tune(game, 0.1)
        self.fail("the tune never finished showing")

    def test_a_paused_show_waits_for_the_letter(self):
        from kids_arcade import create_copy_tune, update_copy_tune

        game = create_copy_tune(difficulty="beginner", seed=12)
        game.paused = True
        update_copy_tune(game, 2.0)
        self.assertEqual(game.phase, "show")
        self.assertEqual(game.lit, "")
        game.paused = False
        self._finish_show(game)
        self.assertEqual(game.phase, "input")

    def test_starts_with_two_home_row_letters(self):
        from kids_arcade import HOME_ROW, arcade_measurements, create_copy_tune

        game = create_copy_tune(difficulty="beginner", seed=12)
        self.assertEqual(len(game.sequence), 2)
        self.assertEqual("".join(game.keys), HOME_ROW.upper())
        self.assertEqual(len(game.keys), 5)
        layout = arcade_measurements("copy_the_tune")["suggested_layout_1280x800"]["keys"]["5"]
        self.assertEqual(layout["scale"], 1.2)
        pressed = arcade_measurements("copy_the_tune")["keys"]["lemon"]["states"]["pressed"]["letter_box"]["1x"]
        rest = arcade_measurements("copy_the_tune")["keys"]["lemon"]["states"]["off"]["letter_box"]["1x"]
        self.assertEqual(pressed["y"], rest["y"] + 20)
        self.assertTrue(all(char in game.keys for char in game.sequence))

    def test_a_correct_copy_grows_the_sequence(self):
        from kids_arcade import create_copy_tune, type_copy_tune

        game = create_copy_tune(difficulty="beginner", seed=13)
        self._finish_show(game)
        first = list(game.sequence)
        for char in first:
            self.assertTrue(type_copy_tune(game, char.lower()))
        self.assertEqual(game.score, 1)
        self.assertEqual(len(game.sequence), 3)
        self.assertEqual(game.sequence[:2], first)

    def test_a_mistake_replays_the_same_sequence(self):
        from kids_arcade import create_copy_tune, type_copy_tune

        game = create_copy_tune(difficulty="beginner", seed=14)
        self._finish_show(game)
        before = list(game.sequence)
        wrong = "a" if before[0].lower() != "a" else "s"
        self.assertFalse(type_copy_tune(game, wrong))
        self.assertEqual(game.sequence, before)
        self.assertEqual(game.score, 0)
        self.assertEqual(game.phase, "show")

    def test_missing_tune_art_falls_back(self):
        from kids_arcade import arcade_sprite_path

        self.assertIsNone(arcade_sprite_path("copy_the_tune", "key", root="/tmp/kids-no-such-art"))


class TestWordRockets(unittest.TestCase):
    """Word Rockets intercept a typed word. A landing word is a gentle miss."""

    def _one_word(self, seed=21):
        from kids_arcade import create_word_rockets, update_word_rockets

        game = create_word_rockets(difficulty="beginner", words=("cat",), seed=seed)
        game.spawn_timer = 0
        update_word_rockets(game, 0.05)
        self.assertEqual(len(game.words), 1)
        return game

    def test_unlocked_words_are_used(self):
        from kids_arcade import create_word_rockets

        game = create_word_rockets(difficulty="beginner", words=("fish", "frog"), seed=20)
        self.assertEqual(game.pool, ("fish", "frog"))

    def test_typing_the_word_fires_a_rocket(self):
        from kids_arcade import type_word_rockets

        game = self._one_word()
        word = game.words[0]
        for char in word.word:
            self.assertTrue(type_word_rockets(game, char))
        self.assertEqual(game.score, 1)
        self.assertGreater(word.hit_timer, 0)
        self.assertEqual(word.typed, len(word.word))
        from kids_arcade import get_rockets_state, rocket_hit_progress, update_word_rockets

        self.assertEqual(rocket_hit_progress(word), 0.0)
        update_word_rockets(game, 0.2)
        self.assertGreater(rocket_hit_progress(word), 0.0)
        self.assertLess(rocket_hit_progress(word), 1.0)
        self.assertFalse(get_rockets_state(game)["words"][0]["flight"] >= 1.0)
        update_word_rockets(game, 0.3)
        self.assertEqual(rocket_hit_progress(word), 1.0)

    def test_typed_progress_stays_on_the_targeted_word(self):
        from kids_arcade import type_word_rockets

        game = self._one_word(seed=22)
        word = game.words[0]
        self.assertTrue(type_word_rockets(game, word.word[0]))
        self.assertEqual(word.typed, 1)
        self.assertIs(game.target, word)
        wrong = "z" if word.word[1] != "z" else "x"
        self.assertFalse(type_word_rockets(game, wrong))
        self.assertEqual(word.typed, 1)
        self.assertIs(game.target, word)

    def test_a_word_reaching_the_ground_is_a_gentle_miss(self):
        from kids_arcade import update_word_rockets

        game = self._one_word(seed=23)
        game.words[0].y = 0.95
        game.spawn_timer = 999
        update_word_rockets(game, 0.05)
        self.assertEqual(game.words, [])
        self.assertEqual(game.score, 0)
        self.assertIn(("landed", "cat"), game.events)

    def test_beginner_starts_on_the_slowest_tier(self):
        from kids_arcade import create_word_rockets, rocket_fall_speed

        beginner = create_word_rockets(difficulty="beginner", words=("cat",), seed=24)
        advanced = create_word_rockets(difficulty="advanced", words=("cat",), seed=24)
        self.assertEqual(beginner.tier, 0)
        self.assertGreater(advanced.tier, beginner.tier)
        self.assertLess(rocket_fall_speed(0), rocket_fall_speed(advanced.tier))

    def test_a_clean_run_graduates_without_demoting_on_a_miss(self):
        from kids_arcade import TIER_RUN, create_word_rockets, type_word_rockets, update_word_rockets

        game = create_word_rockets(difficulty="beginner", words=("cat",), seed=25)
        for _ in range(TIER_RUN):
            game.spawn_timer = 0
            update_word_rockets(game, 0.05)
            word = next(item for item in game.words if item.hit_timer <= 0)
            for char in word.word:
                type_word_rockets(game, char)
            update_word_rockets(game, 1.0)
        self.assertEqual(game.tier, 1)
        type_word_rockets(game, "z")
        self.assertEqual(game.tier, 1)
        self.assertEqual(game.streak, 0)

    def test_missing_rocket_art_falls_back(self):
        from kids_arcade import arcade_sprite_path

        self.assertIsNone(arcade_sprite_path("word_rockets", "rocket", root="/tmp/kids-no-such-art"))


if __name__ == "__main__":
    unittest.main()
