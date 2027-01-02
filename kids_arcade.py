"""
Arcade mode game logic for Kids Keyboard.

Pure game state management, testable without GTK or display.
Letter Invaders, Whack-a-Mole, Balloon Pop, Letter Fishing, Frog Hop, Copy the Tune, and Word Rockets live here. Drawing stays in the window.
"""
import json
import random
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, List, Optional


# Gallery order. The window draws one tile per entry.
ARCADE_GAMES = (
    {
        "id": "letter_invaders",
        "title": "Letter Invaders",
        "icon": "🎯",
        "blurb": "Type the falling letters!",
    },
    {
        "id": "whack_a_mole",
        "title": "Whack-a-Mole",
        "icon": "🔨",
        "blurb": "Type the letter on the mole's shirt!",
    },
    {
        "id": "balloon_pop",
        "title": "Balloon Pop",
        "icon": "🎈",
        "blurb": "Pop the letter balloons!",
    },
    {
        "id": "letter_fishing",
        "title": "Letter Fishing",
        "icon": "🎣",
        "blurb": "Catch the fish that starts the picture!",
    },
    {
        "id": "frog_hop",
        "title": "Frog Hop",
        "icon": "🐸",
        "blurb": "Hop across the letter lily pads!",
    },
    {
        "id": "copy_the_tune",
        "title": "Copy the Tune",
        "icon": "🎵",
        "blurb": "Watch the letters, then type them back!",
    },
    {
        "id": "word_rockets",
        "title": "Word Rockets",
        "icon": "🚀",
        "blurb": "Type the falling words to launch a rocket!",
    },
)


@dataclass
class Letter:
    """A falling letter."""
    char: str  # Display character (cased)
    x: float  # Horizontal position (0-1 normalized)
    y: float  # Vertical position (0-1 normalized, 0=top)
    velocity: float  # Fall speed per second
    alpha: float = 1.0  # Fade alpha (1=visible, 0=transparent)
    glow: float = 0.0  # Glow intensity (0-1)
    scale: float = 1.0  # Scale multiplier
    exploding: bool = False
    explosion_timer: float = 0.0  # Seconds remaining in explosion
    glow_timer: float = 0.0  # Seconds remaining in glow animation
    landed: bool = False  # Reached the ground without being typed


@dataclass
class LetterInvadersState:
    """Game state for Letter Invaders."""
    letters: List[Letter] = field(default_factory=list)
    score: int = 0
    spawn_timer: float = 0.0  # Seconds until next spawn
    spawn_interval: float = 2.0  # Seconds between spawns
    radar_angle: float = 0.0  # Radians (-π/2 to π/2, 0 = straight up)
    radar_direction: int = 1  # 1 = sweeping right, -1 = sweeping left
    radar_speed: float = 1.0  # Radians per second
    difficulty: str = "beginner"  # beginner, medium, advanced
    rng: random.Random = field(default_factory=random.Random)
    sound_rng: random.Random = field(default_factory=random.Random)
    # Difficulty tier (index into INVADER_TIERS) and the clean run toward the next one.
    tier: int = 0
    streak: int = 0
    mistakes: int = 0
    celebrate_timer: float = 0.0  # Seconds left on the level-up celebration
    events: list = field(default_factory=list)  # ("spawned"|"hit"|"mistake"|"graduated", value)

    SLOW_FROM: ClassVar[float] = 0.68  # Ease off once a letter is this far down
    GROUND_SPEED: ClassVar[float] = 0.7  # Share of the current speed left at the ground
    fall_speed: float = 0.07  # Fraction of the screen per second, set by the tier
    FADE_SPEED: float = 2.0  # Alpha per second when fading out
    EXPLOSION_DURATION: float = 0.6  # Seconds (big, obvious burst)
    GLOW_DURATION: float = 0.5  # Seconds
    GLOW_MAX_SCALE: float = 1.3  # Peak scale during glow
    RADAR_STATION_Y: float = 0.93  # Station at bottom, just above margin


# Difficulty tiers. Each tier is a spawn rate in letters per second. The
# first two are for 3 and 4 year olds who are still hunting for keys; the
# last ones are for older kids who touch type a little.
INVADER_TIERS = (0.2, 0.33, 0.5, 0.75, 1.0, 1.5)
# Seconds a letter takes to fall to the ground at each tier. Slower tiers
# also fall slower, so a small child has time to find the key.
INVADER_FALL_SECONDS = (14.0, 12.0, 10.0, 8.5, 7.0, 6.0)
# Letters in a row, with no wrong key and no letter reaching the ground,
# that graduate to the next tier. A mistake restarts the run. There is no
# demotion: a mistake never drops a tier, which is gentler for little kids.
TIER_RUN = 10
START_TIER = {"beginner": 0, "medium": 2, "advanced": 3}
CELEBRATE_SECONDS = 2.2
# New letters are named aloud only at calm tiers, so voices never pile up.
ANNOUNCE_MAX_RATE = 0.5
GROUND_Y = 0.93


def clamp_tier(tier: int) -> int:
    return max(0, min(len(INVADER_TIERS) - 1, int(tier)))


def tier_rate(tier: int) -> float:
    """Letters per second at this tier."""
    return INVADER_TIERS[clamp_tier(tier)]


def tier_spawn_interval(tier: int) -> float:
    return 1.0 / tier_rate(tier)


def tier_fall_speed(tier: int) -> float:
    """Fraction of the screen per second, before the ease near the ground."""
    return GROUND_Y / INVADER_FALL_SECONDS[clamp_tier(tier)]


def start_tier(difficulty: str) -> int:
    """The profile difficulty picks where a game starts."""
    return START_TIER.get(difficulty, 0)


def is_top_tier(state) -> bool:
    return state.tier >= len(INVADER_TIERS) - 1


def set_tier(state, tier: int):
    """Move to a tier and take its spawn rate and fall speed."""
    state.tier = clamp_tier(tier)
    state.spawn_interval = tier_spawn_interval(state.tier)
    state.fall_speed = tier_fall_speed(state.tier)
    state.spawn_timer = min(state.spawn_timer, state.spawn_interval)


def record_correct(state) -> bool:
    """One more clean letter. Returns True when that graduates a tier."""
    state.streak = min(TIER_RUN, state.streak + 1)
    if state.streak >= TIER_RUN and not is_top_tier(state):
        set_tier(state, state.tier + 1)
        state.streak = 0
        state.celebrate_timer = CELEBRATE_SECONDS
        state.events.append(("graduated", state.tier))
        return True
    return False


def record_mistake(state, reason: str = "wrong"):
    """A wrong key or a letter on the ground restarts the run. Never demotes."""
    state.streak = 0
    state.mistakes += 1
    state.events.append(("mistake", reason))


def tier_progress(state):
    """(clean letters so far, letters needed) for the progress stars."""
    return state.streak, TIER_RUN


def announce_spawns(state) -> bool:
    """Say each new letter's name only while letters arrive slowly."""
    return tier_rate(state.tier) <= ANNOUNCE_MAX_RATE + 1e-9


def letter_voice_text(char: str) -> str:
    """The phrase the voice pipeline speaks for a letter (Z is "zee")."""
    from kids_logic import letter_speech

    return letter_speech(char)


def drain_events(state) -> list:
    """Hand the window what happened since the last call."""
    events = list(state.events)
    state.events.clear()
    return events


def _live_letters(state):
    return [l for l in state.letters if not l.exploding and not l.landed]


# A hit is always a laser blast. A miss is one of these, including silence.
HIT_SOUNDS = ("laser_blast", "pew_boom")
MISS_SOUNDS = ("ricochet", "laser_pistol", "houston", "silence")


def create_game(difficulty: str = "beginner", seed: Optional[int] = None) -> LetterInvadersState:
    """Create a new game state."""
    rng = random.Random(seed) if seed is not None else random.Random()
    sound_rng = random.Random(None if seed is None else seed + 104729)
    state = LetterInvadersState(
        difficulty=difficulty,
        rng=rng,
        sound_rng=sound_rng,
    )
    set_tier(state, start_tier(difficulty))
    state.spawn_timer = 0.0  # The first letter arrives right away.
    return state


def random_display_letter(difficulty: str, rng: random.Random) -> str:
    """One letter in the casing for this difficulty."""
    base_char = chr(ord("A") + rng.randint(0, 25))
    if difficulty == "medium":
        return base_char.lower()
    if difficulty == "advanced":
        return base_char if rng.random() < 0.5 else base_char.lower()
    return base_char


def _random_letter(state: LetterInvadersState) -> str:
    """Generate a random letter based on difficulty."""
    return random_display_letter(state.difficulty, state.rng)


def _spawn_letter(state: LetterInvadersState):
    """Spawn a new falling letter."""
    char = _random_letter(state)
    x = state.rng.uniform(0.1, 0.9)  # Keep away from edges
    letter = Letter(
        char=char,
        x=x,
        y=0.0,
        velocity=state.fall_speed,
    )
    state.letters.append(letter)
    state.events.append(("spawned", char))


def update_game(state: LetterInvadersState, dt: float):
    """Update game state by dt seconds."""
    if dt < 0:
        return
    if state.celebrate_timer > 0:
        state.celebrate_timer = max(0.0, state.celebrate_timer - dt)
    # Update radar sweep (oscillates between -π/2 and π/2)
    state.radar_angle += state.radar_speed * dt * state.radar_direction
    
    # Bounce at edges
    if state.radar_angle >= math.pi / 2:
        state.radar_angle = math.pi / 2
        state.radar_direction = -1
    elif state.radar_angle <= -math.pi / 2:
        state.radar_angle = -math.pi / 2
        state.radar_direction = 1
    
    # Spawn new letters
    state.spawn_timer -= dt
    if state.spawn_timer <= 0:
        _spawn_letter(state)
        state.spawn_timer = state.spawn_interval
    
    # Update letters
    letters_to_remove = []
    for letter in state.letters:
        if letter.exploding:
            # Count down explosion
            letter.explosion_timer -= dt
            if letter.explosion_timer <= 0:
                letters_to_remove.append(letter)
            continue
        
        # Update glow
        if letter.glow_timer > 0:
            letter.glow_timer -= dt
            # Ease in/out: scale up to peak at half time, then back down
            progress = 1.0 - (letter.glow_timer / state.GLOW_DURATION)
            if progress < 0.5:
                # First half: scale up
                letter.scale = 1.0 + (progress * 2.0) * (state.GLOW_MAX_SCALE - 1.0)
            else:
                # Second half: scale back down
                letter.scale = state.GLOW_MAX_SCALE - ((progress - 0.5) * 2.0) * (state.GLOW_MAX_SCALE - 1.0)
            letter.glow = max(0.0, letter.glow_timer / state.GLOW_DURATION)
        else:
            letter.glow = 0.0
            letter.scale = 1.0
        
        # Check if reached bottom margin (7% from bottom = y >= 0.93)
        if letter.y >= GROUND_Y:
            # A letter on the ground is a mistake, counted once.
            if not letter.landed:
                letter.landed = True
                record_mistake(state, "landed")
            # Stop falling and fade out gradually
            letter.alpha -= state.FADE_SPEED * dt
            if letter.alpha <= 0:
                letters_to_remove.append(letter)
        else:
            # Speed follows the tier, then eases off near the ground.
            letter.velocity = _descent_speed(state, letter.y)
            letter.y += letter.velocity * dt
    
    # Remove finished letters
    for letter in letters_to_remove:
        state.letters.remove(letter)
    
    # Check for radar hits (sweep passes over letters)
    _check_radar_hits(state)


def _descent_speed(state: LetterInvadersState, y: float) -> float:
    """Current fall speed. Letters ease off a little as they near the ground."""
    speed = state.fall_speed
    span = state.RADAR_STATION_Y - state.SLOW_FROM
    if y <= state.SLOW_FROM or span <= 0:
        return speed
    along = min(1.0, (y - state.SLOW_FROM) / span)
    return speed * (1.0 - along * (1.0 - state.GROUND_SPEED))


def radar_letter_angle(x, y, station_x=0.5, station_y=None):
    """Normalized beam angle from the station to a point.

    0 is straight up, positive is to the right. This is the same angle
    the sweep compares when it decides a letter should glow.
    """
    if station_y is None:
        station_y = LetterInvadersState.RADAR_STATION_Y
    return math.atan2(x - station_x, -(y - station_y))


def radar_beam_pixels(angle, width, playfield_height, station_x=0.5, station_y=None):
    """Pixel origin and end of the radar beam.

    The direction is radar_letter_angle, scaled from normalized coordinates
    into the playfield so a wide screen does not tilt the beam away from
    the letter it glows. The end sits on the playfield edge, which includes
    the top corners when the beam is aimed at them.
    """
    if station_y is None:
        station_y = LetterInvadersState.RADAR_STATION_Y
    sin_a = math.sin(angle)
    cos_a = math.cos(angle)
    times = []
    if cos_a > 1e-8:
        times.append(station_y / cos_a)
    if sin_a > 1e-8:
        times.append((1.0 - station_x) / sin_a)
    elif sin_a < -1e-8:
        times.append((0.0 - station_x) / sin_a)
    travel = min(times) if times else 1.0
    end_x = station_x + travel * sin_a
    end_y = station_y - travel * cos_a
    return (
        station_x * width,
        station_y * playfield_height,
        end_x * width,
        end_y * playfield_height,
    )


def _check_radar_hits(state: LetterInvadersState):
    """Check if radar sweep hits any letters and trigger glow."""
    # Radar sweeps from bottom center station (0.5, RADAR_STATION_Y)
    # Beam fans upward in 180° arc (left horizon to right horizon)
    
    for letter in state.letters:
        if letter.exploding or letter.glow_timer > 0:
            continue
        
        # Calculate angle to letter from station at bottom center
        dy = letter.y - state.RADAR_STATION_Y
        
        # Only hit letters above the station (dy < 0 since y increases downward)
        if dy >= 0:
            continue
        
        letter_angle = radar_letter_angle(letter.x, letter.y)
        
        # Check if radar beam is currently pointing at this letter (within ~10 degrees)
        angle_diff = abs(letter_angle - state.radar_angle)
        
        # Trigger glow if sweep line is within ~10 degrees
        if angle_diff < math.radians(10):
            letter.glow_timer = state.GLOW_DURATION
            letter.glow = 1.0


def hit_sound(state: LetterInvadersState) -> str:
    """A silly 80s laser or explosion for a correct letter."""
    return state.sound_rng.choice(HIT_SOUNDS)


def miss_sound(state: LetterInvadersState) -> str:
    """A ricochet, a pistol, the Houston line, or nothing."""
    return state.sound_rng.choice(MISS_SOUNDS)


def type_letter(state: LetterInvadersState, char: str) -> bool:
    """
    Type a letter. Explodes the lowest matching letter.
    Returns True if a letter was hit.
    """
    # Case-insensitive matching
    char_upper = char.upper()
    
    # Find all matching letters still in the air
    live = _live_letters(state)
    matches = [letter for letter in live if letter.char.upper() == char_upper]
    
    if not matches:
        # A wrong key is a mistake, but only when there is a letter to type.
        if live:
            record_mistake(state, "wrong")
        return False
    
    # Find lowest (highest y value)
    target = max(matches, key=lambda l: l.y)
    
    # Explode it
    target.exploding = True
    target.explosion_timer = state.EXPLOSION_DURATION
    
    state.score += 1
    state.events.append(("hit", target.char))
    record_correct(state)
    
    return True


# Whack-a-Mole. Moles pop up, wear a letter, and duck home if nobody types it.
# There is no fail state. Difficulty only changes how fast they appear.
#
# Layout is designed at 1280x800 with the art's 2x4 grid at scale 0.85.
# Every sprite shares a 256x256 (1x) canvas whose hole opening centre is
# WHACK_ANCHOR, so a hole at screen (hx, hy) draws at hx - 128s, hy - 206s.
WHACK_DESIGN_SIZE = (1280, 800)
WHACK_SCALE = 0.85
WHACK_HOLE_PIXELS = (
    (235, 480), (505, 480), (775, 480), (1045, 480),
    (235, 710), (505, 710), (775, 710), (1045, 710),
)
WHACK_LAYOUT = tuple(
    (x / WHACK_DESIGN_SIZE[0], y / WHACK_DESIGN_SIZE[1]) for x, y in WHACK_HOLE_PIXELS
)
WHACK_CANVAS = 256
WHACK_ANCHOR = (128, 206)
# Blank t-shirt boxes (x, y, w, h) at 1x, from the art's measurements.json.
WHACK_LETTER_BOXES = {
    "up": (67, 132, 122, 88),
    "up_blink": (67, 132, 122, 88),
    "bonked": (76, 144, 104, 77),
}
WHACK_LETTER_INK = (0x2C / 255, 0x24 / 255, 0x16 / 255)
WHACK_LETTER_HEIGHT = 0.86  # Font size as a share of the box height
WHACK_LETTER_MAX_WIDTH = 0.92  # W and M shrink to fit this share of the box width
WHACK_SHIRTS = ("white", "pink", "sky", "mint", "lemon", "lilac")
WHACK_BACKGROUNDS = ("bg_garden_day", "bg_veggie_patch", "bg_meadow_evening")
WHACK_PUFF_FRAMES = 5
WHACK_PUFF_OFFSET_Y = 102  # 1x; the puff frame's bottom sits on the front rim
WHACK_PACE = {
    "beginner": {"interval": 2.6, "stay": 3.8, "max_up": 1},
    "medium": {"interval": 1.7, "stay": 2.6, "max_up": 2},
    "advanced": {"interval": 1.15, "stay": 1.8, "max_up": 3},
}
WHACK_RISE = 0.36
WHACK_DUCK = 0.32
WHACK_BONK = 0.7
WHACK_BLINK_EVERY = 2.4
WHACK_BLINK_LENGTH = 0.16


def whack_pace(difficulty: str) -> dict:
    return WHACK_PACE.get(difficulty, WHACK_PACE["beginner"])


def whack_asset_dir(root=None) -> Path:
    if root is not None:
        return Path(root)
    return Path(__file__).resolve().parent / "assets" / "arcade" / "whack-a-mole"


def whack_sprite_path(name: str, root=None, prefer_2x: bool = True):
    """A runtime art file such as "moles/mole_up", or None to draw a placeholder.

    The @2x file is used when it exists; the art asks for it above scale 0.75.
    """
    if not name or ".." in name or name.startswith("/"):
        return None
    base = whack_asset_dir(root)
    folder = name.split("/", 1)[0]
    suffix = ".jpg" if folder == "backgrounds" else ".png"
    names = [f"{name}@2x{suffix}", f"{name}{suffix}"] if prefer_2x else [f"{name}{suffix}"]
    if folder == "backgrounds":
        names = [f"{name}.jpg", f"{name}.png"]
    for candidate in names:
        path = base / candidate
        if path.is_file():
            return path
    return None


def whack_sprite_names() -> List[str]:
    """Every sprite the game can draw, relative to the asset folder."""
    names = ["holes/hole_back", "holes/hole_front", "fx/dirt_puff_strip", "fx/bonk_stars"]
    names += [f"moles/mole_{pose}" for pose in ("up", "up_blink", "peek", "duck", "bonked")]
    names += [f"moles/mole_up_shirt_{shirt}" for shirt in WHACK_SHIRTS if shirt != "white"]
    names += [f"backgrounds/{bg}" for bg in WHACK_BACKGROUNDS]
    return names


def whack_view(width: float, height: float):
    """(scale, offset_x, offset_y) that fits the 1280x800 design into the widget."""
    design_w, design_h = WHACK_DESIGN_SIZE
    fit = min(width / design_w, height / design_h) if width > 0 and height > 0 else 1.0
    return fit, (width - design_w * fit) / 2, (height - design_h * fit) / 2


def whack_hole_origin(hx: float, hy: float, scale: float):
    """Top-left of the sprite canvas for a hole whose opening centre is (hx, hy)."""
    return hx - WHACK_ANCHOR[0] * scale, hy - WHACK_ANCHOR[1] * scale


def whack_letter_box(pose: str):
    """The 1x t-shirt box for a pose, or None when the shirt is below the rim."""
    return WHACK_LETTER_BOXES.get(pose)


def whack_letter_size(char: str, box, scale: float, ink_width_at) -> float:
    """Font size for a shirt letter: 0.86 x box height, shrunk for W and M.

    ink_width_at(size) measures the letter's ink width at a font size.
    """
    _x, _y, box_w, box_h = box
    size = WHACK_LETTER_HEIGHT * box_h * scale
    limit = WHACK_LETTER_MAX_WIDTH * box_w * scale
    width = ink_width_at(size)
    if width > limit > 0:
        size *= limit / width
    return size


def whack_hole_order() -> List[int]:
    """Back row first, so lower holes overlap the ones above them."""
    return sorted(range(len(WHACK_LAYOUT)), key=lambda i: (WHACK_LAYOUT[i][1], WHACK_LAYOUT[i][0]))


@dataclass
class Mole:
    """One mole in a hole."""
    char: str
    hole: int
    phase: str = "rising"  # rising, up, ducking, bonked
    age: float = 0.0
    stay: float = 3.8
    shirt: str = "white"


@dataclass
class WhackState:
    """Game state for Whack-a-Mole."""
    moles: List[Mole] = field(default_factory=list)
    score: int = 0
    difficulty: str = "beginner"
    spawn_timer: float = 0.35
    holes: int = field(default_factory=lambda: len(WHACK_LAYOUT))
    background: str = WHACK_BACKGROUNDS[0]
    rng: random.Random = field(default_factory=random.Random)
    sound_rng: random.Random = field(default_factory=random.Random)


def create_whack(difficulty: str = "beginner", seed: Optional[int] = None) -> WhackState:
    """Create a new Whack-a-Mole game with a random background. Missed moles just go home."""
    rng = random.Random(seed) if seed is not None else random.Random()
    sound_rng = random.Random(None if seed is None else seed + 104729)
    return WhackState(
        difficulty=difficulty,
        rng=rng,
        sound_rng=sound_rng,
        holes=len(WHACK_LAYOUT),
        background=rng.choice(WHACK_BACKGROUNDS),
    )


def _whack_occupied(state: WhackState):
    return {mole.hole for mole in state.moles}


def _whack_visible(state: WhackState):
    return sum(1 for mole in state.moles if mole.phase in ("rising", "up"))


def _spawn_mole(state: WhackState):
    pace = whack_pace(state.difficulty)
    if _whack_visible(state) >= pace["max_up"]:
        return
    open_holes = [i for i in range(state.holes) if i not in _whack_occupied(state)]
    if not open_holes:
        return
    showing = {
        mole.char.upper()
        for mole in state.moles
        if mole.phase in ("rising", "up")
    }
    char = random_display_letter(state.difficulty, state.rng)
    for _ in range(12):
        if char.upper() not in showing:
            break
        char = random_display_letter(state.difficulty, state.rng)
    state.moles.append(
        Mole(
            char=char,
            hole=state.rng.choice(open_holes),
            stay=pace["stay"],
            shirt=state.rng.choice(WHACK_SHIRTS),
        )
    )


def update_whack(state: WhackState, dt: float):
    """Advance moles. A mole that stays too long ducks back down."""
    if dt < 0:
        return
    pace = whack_pace(state.difficulty)
    state.spawn_timer -= dt
    if state.spawn_timer <= 0:
        _spawn_mole(state)
        state.spawn_timer = pace["interval"]
    gone = []
    for mole in state.moles:
        mole.age += dt
        if mole.phase == "rising" and mole.age >= WHACK_RISE:
            mole.phase = "up"
            mole.age = 0.0
        elif mole.phase == "up" and mole.age >= mole.stay:
            mole.phase = "ducking"
            mole.age = 0.0
        elif mole.phase == "ducking" and mole.age >= WHACK_DUCK:
            gone.append(mole)
        elif mole.phase == "bonked" and mole.age >= WHACK_BONK:
            gone.append(mole)
    for mole in gone:
        state.moles.remove(mole)


def type_whack(state: WhackState, char: str) -> bool:
    """Whack the matching mole. A miss does nothing to the score."""
    wanted = (char or "").upper()
    if not wanted:
        return False
    matches = [
        mole
        for mole in state.moles
        if mole.phase in ("rising", "up") and mole.char.upper() == wanted
    ]
    if not matches:
        return False
    target = max(matches, key=lambda mole: (mole.phase == "up", mole.age))
    target.phase = "bonked"
    target.age = 0.0
    state.score += 1
    return True


def whack_hit_sound(state: WhackState) -> str:
    """The bonk cue. Same arcade hits as a Letter Invaders blast."""
    return state.sound_rng.choice(HIT_SOUNDS)


def whack_miss_sound(state: WhackState) -> str:
    return state.sound_rng.choice(MISS_SOUNDS)


def mole_pop(mole: Mole) -> float:
    """How far the mole is out of the hole, from 0 to 1."""
    if mole.phase == "rising":
        return min(1.0, mole.age / WHACK_RISE) if WHACK_RISE else 1.0
    if mole.phase in ("up", "bonked"):
        return 1.0
    if mole.phase == "ducking":
        return max(0.0, 1.0 - (mole.age / WHACK_DUCK)) if WHACK_DUCK else 0.0
    return 0.0


def mole_pose(mole: Mole) -> str:
    """Which drawn pose shows now: duck, peek, up, up_blink or bonked."""
    if mole.phase == "bonked":
        return "bonked"
    if mole.phase == "up":
        if mole.shirt == "white" and (mole.age % WHACK_BLINK_EVERY) > WHACK_BLINK_EVERY - WHACK_BLINK_LENGTH:
            return "up_blink"
        return "up"
    pop = mole_pop(mole)
    if pop >= 0.5:
        return "peek"
    return "duck"


def mole_sprite_name(pose: str, shirt: str = "white") -> str:
    if pose == "up" and shirt != "white":
        return f"moles/mole_up_shirt_{shirt}"
    return f"moles/mole_{pose}"


def dirt_puff_frame(mole: Mole) -> Optional[int]:
    """Dirt puff frame while a mole pops out or ducks home, else None."""
    if mole.phase == "rising" and WHACK_RISE:
        progress = mole.age / WHACK_RISE
    elif mole.phase == "ducking" and WHACK_DUCK:
        progress = mole.age / WHACK_DUCK
    else:
        return None
    return max(0, min(WHACK_PUFF_FRAMES - 1, int(progress * WHACK_PUFF_FRAMES)))


def get_moles_state(state: WhackState) -> List[dict]:
    """Mole positions for drawing. x and y are hole centers, 0 to 1."""
    moles = []
    for mole in state.moles:
        if not 0 <= mole.hole < len(WHACK_LAYOUT):
            continue
        x, y = WHACK_LAYOUT[mole.hole]
        pose = mole_pose(mole)
        moles.append(
            {
                "char": mole.char,
                "hole": mole.hole,
                "phase": mole.phase,
                "pose": pose,
                "sprite": mole_sprite_name(pose, mole.shirt),
                "shirt": mole.shirt,
                "letter_box": whack_letter_box(pose),
                "puff": dirt_puff_frame(mole),
                "pop": mole_pop(mole),
                "bonk": min(1.0, mole.age / WHACK_BONK) if mole.phase == "bonked" else 0.0,
                "x": x,
                "y": y,
            }
        )
    return moles


def arcade_sprite_path(game_id: str, name: str, root=None, prefer_2x: bool = True):
    """Art file under assets/arcade/<game_id>/, or None so the game draws a placeholder."""
    if not game_id or not name or ".." in game_id or ".." in name:
        return None
    if "/" in game_id or name.startswith("/"):
        return None
    base = Path(root) if root is not None else Path(__file__).resolve().parent / "assets" / "arcade" / game_id
    names = [f"{name}@2x.png", f"{name}.png"] if prefer_2x else [f"{name}.png"]
    for candidate in names:
        path = base / candidate
        if path.is_file():
            return path
    return None


_MEASUREMENTS = {}


def arcade_measurements(game_id: str, root=None):
    """Anchors, letter boxes, and layout from assets/arcade/<game_id>/measurements.json."""
    if not game_id or ".." in game_id or "/" in game_id:
        return None
    base = Path(root) if root is not None else Path(__file__).resolve().parent / "assets" / "arcade" / game_id
    path = base / "measurements.json"
    key = str(path)
    if key in _MEASUREMENTS:
        return _MEASUREMENTS[key]
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    _MEASUREMENTS[key] = data
    return data


BALLOON_COLORS = (
    (0.93, 0.33, 0.38),
    (0.98, 0.62, 0.22),
    (0.35, 0.68, 0.95),
    (0.55, 0.78, 0.38),
    (0.72, 0.48, 0.90),
    (0.98, 0.82, 0.28),
)
BALLOON_PACE = {
    "beginner": {"interval": 2.2, "rise": 12.0, "max_up": 3},
    "medium": {"interval": 1.6, "rise": 9.0, "max_up": 4},
    "advanced": {"interval": 1.2, "rise": 7.0, "max_up": 4},
}
BALLOON_ART = ("pink", "peach", "sky", "mint", "lilac", "lemon")
BALLOON_POP_SECONDS = 0.45
# Matches the drawn balloon at the art scale: the body sits above the letter
# center, and the string reaches below it.
BALLOON_BODY = 0.15
BALLOON_STRING = 0.30
BALLOON_SPAWN_Y = 1.0 + BALLOON_STRING


@dataclass
class Balloon:
    """One letter balloon floating up from the bottom."""
    char: str
    x: float
    y: float
    speed: float
    color: tuple
    sway: float
    phase: float = 0.0
    popping: bool = False
    pop_timer: float = 0.0
    art: str = "pink"


@dataclass
class BalloonPopState:
    """Balloon Pop stays gentle: a missed balloon just floats away."""
    balloons: List[Balloon] = field(default_factory=list)
    score: int = 0
    spawn_timer: float = 0.2
    difficulty: str = "beginner"
    rng: random.Random = field(default_factory=random.Random)
    sound_rng: random.Random = field(default_factory=random.Random)
    events: list = field(default_factory=list)


def balloon_pace(difficulty: str) -> dict:
    return BALLOON_PACE.get(difficulty, BALLOON_PACE["beginner"])


def create_balloon_pop(difficulty: str = "beginner", seed: Optional[int] = None) -> BalloonPopState:
    rng = random.Random(seed) if seed is not None else random.Random()
    sound_rng = random.Random(None if seed is None else seed + 104729)
    return BalloonPopState(difficulty=difficulty, rng=rng, sound_rng=sound_rng)


def _balloon_live(state: BalloonPopState):
    return [balloon for balloon in state.balloons if not balloon.popping]


def _spawn_balloon(state: BalloonPopState):
    pace = balloon_pace(state.difficulty)
    if len(_balloon_live(state)) >= pace["max_up"]:
        return
    showing = {balloon.char.upper() for balloon in _balloon_live(state)}
    char = random_display_letter(state.difficulty, state.rng)
    for _ in range(12):
        if char.upper() not in showing:
            break
        char = random_display_letter(state.difficulty, state.rng)
    color_index = state.rng.randrange(len(BALLOON_COLORS))
    state.balloons.append(
        Balloon(
            char=char,
            x=state.rng.uniform(0.12, 0.88),
            y=BALLOON_SPAWN_Y,
            speed=1.0 / pace["rise"],
            color=BALLOON_COLORS[color_index],
            sway=state.rng.uniform(0.012, 0.03),
            phase=state.rng.uniform(0.0, math.tau),
            art=BALLOON_ART[color_index],
        )
    )
    state.events.append(("spawned", char))


def update_balloon_pop(state: BalloonPopState, dt: float):
    """Float balloons upward. One that leaves the top is gone, with no penalty."""
    if dt < 0:
        return
    pace = balloon_pace(state.difficulty)
    state.spawn_timer -= dt
    if state.spawn_timer <= 0:
        _spawn_balloon(state)
        state.spawn_timer = pace["interval"]
    kept = []
    for balloon in state.balloons:
        if balloon.popping:
            balloon.pop_timer -= dt
            if balloon.pop_timer > 0:
                kept.append(balloon)
            continue
        balloon.phase += dt * 2.2
        balloon.y -= balloon.speed * dt
        balloon.x += math.sin(balloon.phase) * balloon.sway * dt
        balloon.x = min(0.92, max(0.08, balloon.x))
        if balloon.y > -BALLOON_BODY:
            kept.append(balloon)
    state.balloons = kept


def balloon_visible(balloon: Balloon) -> bool:
    """True once any of the balloon has entered the playfield, until it has left."""
    top = balloon.y - BALLOON_BODY
    bottom = balloon.y + BALLOON_STRING
    return bottom >= 0.0 and top <= 1.0


def type_balloon_pop(state: BalloonPopState, char: str) -> bool:
    """Pop the matching balloon. A wrong letter does nothing."""
    wanted = (char or "").upper()
    if not wanted:
        return False
    matches = [
        balloon
        for balloon in state.balloons
        if not balloon.popping and balloon.char.upper() == wanted and balloon_visible(balloon)
    ]
    if not matches:
        return False
    # The highest balloon is the one about to float away.
    target = min(matches, key=lambda balloon: balloon.y)
    target.popping = True
    target.pop_timer = BALLOON_POP_SECONDS
    state.score += 1
    state.events.append(("popped", target.char))
    return True


def balloon_hit_sound(state: BalloonPopState) -> str:
    return state.sound_rng.choice(HIT_SOUNDS)


def balloon_miss_sound(state: BalloonPopState) -> str:
    return "silence"


def get_balloons_state(state: BalloonPopState) -> List[dict]:
    drawn = []
    for balloon in state.balloons:
        progress = 0.0
        if balloon.popping and BALLOON_POP_SECONDS:
            progress = 1.0 - max(0.0, balloon.pop_timer / BALLOON_POP_SECONDS)
        drawn.append(
            {
                "char": balloon.char,
                "x": balloon.x,
                "y": balloon.y,
                "color": balloon.color,
                "art": balloon.art,
                "phase": balloon.phase,
                "popping": balloon.popping,
                "pop_progress": progress,
            }
        )
    return drawn


FISH_COLORS = (
    (0.98, 0.55, 0.28),
    (0.35, 0.72, 0.92),
    (0.95, 0.78, 0.28),
    (0.62, 0.48, 0.90),
)
FISH_ART = ("peach", "sky", "sunny", "lilac")
FISHING_FALLBACK_WORDS = ("cat", "dog", "sun", "fish", "pig", "hat", "fox", "hen")
FISHING_CATCH_SECONDS = 1.1
FISHING_WIGGLE_SECONDS = 0.45


@dataclass
class Fish:
    """One swimming fish wearing a letter."""
    char: str
    x: float
    y: float
    speed: float
    direction: int
    color: tuple
    bob: float = 0.0
    art: str = "sunny"


@dataclass
class LetterFishingState:
    """Catch the fish whose letter starts the picture word."""
    word: str = ""
    fish: List[Fish] = field(default_factory=list)
    score: int = 0
    difficulty: str = "beginner"
    words: tuple = ()
    rng: random.Random = field(default_factory=random.Random)
    sound_rng: random.Random = field(default_factory=random.Random)
    events: list = field(default_factory=list)
    wiggle: float = 0.0
    catch_timer: float = 0.0
    hold_speech: bool = False
    letters: tuple = ()


def fishing_words(words) -> tuple:
    """Unlocked Wordsmith words, or a small picture-word fallback."""
    cleaned = []
    for word in words or ():
        text = str(word).strip().lower()
        if text and text[0].isalpha() and text not in cleaned:
            cleaned.append(text)
    return tuple(cleaned) if cleaned else FISHING_FALLBACK_WORDS


def fishing_phrase(word: str) -> str:
    """Spoken catch line, such as 'F is for fish!'."""
    text = (word or "").strip().lower()
    if not text:
        return ""
    return f"{text[0].upper()} is for {text}!"


def fishing_picture_label(letters, revealed: bool) -> str:
    """Picture label. The first letter stays hidden until the catch."""
    shown = [str(letter) for letter in letters or () if str(letter)]
    if not shown:
        return ""
    if not revealed:
        shown[0] = "_"
    return " ".join(shown)


def display_letters_for_fishing(word: str, difficulty: str, rng: random.Random) -> list:
    from kids_logic import display_letters

    return display_letters(word, difficulty, rng)


def _fishing_letter(letter: str, difficulty: str, rng: random.Random) -> str:
    shown = display_letters_for_fishing(letter, difficulty, rng)
    return shown[0] if shown else letter.upper()


def create_letter_fishing(
    difficulty: str = "beginner",
    words=None,
    seed: Optional[int] = None,
) -> LetterFishingState:
    rng = random.Random(seed) if seed is not None else random.Random()
    sound_rng = random.Random(None if seed is None else seed + 104729)
    state = LetterFishingState(
        difficulty=difficulty,
        words=fishing_words(words),
        rng=rng,
        sound_rng=sound_rng,
    )
    deal_fishing_round(state)
    return state


def deal_fishing_round(state: LetterFishingState):
    """Show a new picture and three or four fish, one of them the right letter."""
    state.word = state.rng.choice(state.words)
    state.letters = tuple(display_letters_for_fishing(state.word, state.difficulty, state.rng))
    state.catch_timer = 0.0
    state.hold_speech = False
    state.wiggle = 0.0
    target = state.word[0].lower()
    count = 3 if state.difficulty == "beginner" else state.rng.choice((3, 4))
    letters = [target]
    guard = 0
    while len(letters) < count and guard < 40:
        guard += 1
        other = chr(ord("a") + state.rng.randint(0, 25))
        if other not in letters:
            letters.append(other)
    state.rng.shuffle(letters)
    state.fish = []
    lanes = (0.42, 0.58, 0.74, 0.86)
    for index, letter in enumerate(letters):
        direction = 1 if index % 2 == 0 else -1
        color_index = state.rng.randrange(len(FISH_COLORS))
        state.fish.append(
            Fish(
                char=_fishing_letter(letter, state.difficulty, state.rng),
                x=state.rng.uniform(0.12, 0.88),
                y=lanes[index],
                speed=state.rng.uniform(0.08, 0.14),
                direction=direction,
                color=FISH_COLORS[color_index],
                bob=state.rng.uniform(0.0, math.tau),
                art=FISH_ART[color_index],
            )
        )
    state.events.append(("round", state.word))


def update_letter_fishing(state: LetterFishingState, dt: float):
    """Fish keep swimming. A catch pauses briefly, then deals the next picture."""
    if dt < 0:
        return
    if state.wiggle > 0:
        state.wiggle = max(0.0, state.wiggle - dt)
    if state.catch_timer > 0 or state.hold_speech:
        if state.catch_timer > 0:
            state.catch_timer = max(0.0, state.catch_timer - dt)
        if state.catch_timer <= 0 and not state.hold_speech:
            deal_fishing_round(state)
        return
    for fish in state.fish:
        fish.bob += dt * 3.0
        fish.x += fish.speed * fish.direction * dt
        if fish.x > 1.12:
            fish.x = -0.12
        elif fish.x < -0.12:
            fish.x = 1.12


def type_letter_fishing(state: LetterFishingState, char: str) -> bool:
    """The picture's first letter catches the fish. A wrong letter only wiggles."""
    if state.catch_timer > 0 or state.hold_speech or not state.word:
        return False
    wanted = (char or "").upper()
    if not wanted:
        return False
    if wanted == state.word[0].upper():
        state.score += 1
        state.catch_timer = FISHING_CATCH_SECONDS
        state.hold_speech = True
        state.events.append(("caught", state.word))
        return True
    state.wiggle = FISHING_WIGGLE_SECONDS
    state.events.append(("wiggle", char))
    return False


def fishing_hit_sound(state: LetterFishingState) -> str:
    return state.sound_rng.choice(HIT_SOUNDS)


def get_fishing_state(state: LetterFishingState) -> dict:
    drawn = []
    for fish in state.fish:
        drawn.append(
            {
                "char": fish.char,
                "x": fish.x,
                "y": fish.y + math.sin(fish.bob) * 0.012,
                "direction": fish.direction,
                "color": fish.color,
                "art": fish.art,
                "bob": fish.bob,
            }
        )
    catching = state.catch_timer > 0 or state.hold_speech
    return {
        "word": state.word,
        "label": fishing_picture_label(state.letters, catching),
        "score": state.score,
        "fish": drawn,
        "wiggle": state.wiggle,
        "catching": catching,
        "phrase": fishing_phrase(state.word) if catching else "",
    }


FROG_ROWS = 2
FROG_ROW_PADS = (4, 3)
FROG_PAD_STYLES = ("classic", "wide", "flower", "wobble")
FROG_HOP_SECONDS = 0.35
FROG_SPLASH_SECONDS = 0.4
FROG_CELEBRATE_SECONDS = 1.2
FROG_SCREEN = (1280, 800)


@dataclass
class LilyPad:
    """One letter pad in a pond row."""
    char: str
    row: int
    col: int
    cols: int
    style: str = "classic"


@dataclass
class FrogHopState:
    """Hop pad to pad. A wrong letter splashes and the frog stays put."""
    pads: List[LilyPad] = field(default_factory=list)
    frog_row: int = -1
    frog_x: float = 0.5
    frog_y: float = 0.92
    score: int = 0
    ponds: int = 0
    difficulty: str = "beginner"
    rng: random.Random = field(default_factory=random.Random)
    sound_rng: random.Random = field(default_factory=random.Random)
    events: list = field(default_factory=list)
    splash: float = 0.0
    hop_timer: float = 0.0
    hop_from: tuple = (0.5, 0.92)
    hop_to: tuple = (0.5, 0.92)
    celebrate: float = 0.0


def frog_layout():
    """Pad centres and banks from the art measurements, in 1280x800 pixels."""
    data = arcade_measurements("frog_hop") or {}
    layout = data.get("layout") or {}
    screen = layout.get("screen") or list(FROG_SCREEN)
    rows = layout.get("pad_rows")
    if not rows:
        rows = [
            [[172, 588], [484, 588], [796, 588], [1108, 588]],
            [[328, 365], [640, 365], [952, 365]],
        ]
    return {
        "screen": screen,
        "rows": rows,
        "start": layout.get("start_position") or [640, 778],
        "goal": layout.get("goal_position") or [640, 130],
        "stand": layout.get("frog_standing_offset_from_pad_center") or [0, -55],
        "scales": layout.get("scales") or {"pad": 1.25, "frog": 1.3},
    }


def frog_pad_count(difficulty: str, row: int = 0) -> int:
    rows = frog_layout()["rows"]
    if 0 <= row < len(rows):
        return len(rows[row])
    return FROG_ROW_PADS[row] if 0 <= row < len(FROG_ROW_PADS) else 3


def frog_pad_xy(pad: LilyPad) -> tuple:
    """Normalized pad center. Row 0 is nearest the frog's starting bank."""
    layout = frog_layout()
    screen_w, screen_h = layout["screen"]
    rows = layout["rows"]
    if pad.row < len(rows) and pad.col < len(rows[pad.row]):
        x, y = rows[pad.row][pad.col]
        return x / screen_w, y / screen_h
    span = 0.56
    left = 0.5 - span / 2
    x = left + (pad.col + 0.5) * (span / max(pad.cols, 1))
    y = 0.74 - pad.row * 0.16
    return x, y


def frog_foot_xy(pad: LilyPad) -> tuple:
    """Where the frog's feet land, just above the pad letter."""
    layout = frog_layout()
    screen_w, screen_h = layout["screen"]
    x, y = frog_pad_xy(pad)
    stand_x, stand_y = layout["stand"]
    return x + stand_x / screen_w, y + stand_y / screen_h


def frog_bank_xy(row: int) -> tuple:
    layout = frog_layout()
    screen_w, screen_h = layout["screen"]
    if row < 0:
        x, y = layout["start"]
        return x / screen_w, y / screen_h
    x, y = layout["goal"]
    return 0.5, y / screen_h


def create_frog_hop(difficulty: str = "beginner", seed: Optional[int] = None) -> FrogHopState:
    rng = random.Random(seed) if seed is not None else random.Random()
    sound_rng = random.Random(None if seed is None else seed + 104729)
    state = FrogHopState(difficulty=difficulty, rng=rng, sound_rng=sound_rng)
    deal_frog_pond(state)
    return state


def deal_frog_pond(state: FrogHopState):
    """Lay out a new pond. The frog waits on the near bank."""
    state.pads = []
    for row in range(FROG_ROWS):
        cols = frog_pad_count(state.difficulty, row)
        letters = []
        guard = 0
        while len(letters) < cols and guard < 40:
            guard += 1
            letter = random_display_letter(state.difficulty, state.rng)
            if letter.upper() not in {item.upper() for item in letters}:
                letters.append(letter)
        for col, letter in enumerate(letters):
            state.pads.append(
                LilyPad(
                    char=letter,
                    row=row,
                    col=col,
                    cols=cols,
                    style=FROG_PAD_STYLES[(row + col) % len(FROG_PAD_STYLES)],
                )
            )
    state.frog_row = -1
    state.frog_x, state.frog_y = frog_bank_xy(-1)
    state.hop_timer = 0.0
    state.splash = 0.0
    state.celebrate = 0.0
    state.hop_from = frog_bank_xy(-1)
    state.hop_to = frog_bank_xy(-1)
    state.events.append(("pond", state.ponds))


def _frog_next_pads(state: FrogHopState):
    nxt = state.frog_row + 1
    return [pad for pad in state.pads if pad.row == nxt]


def update_frog_hop(state: FrogHopState, dt: float):
    if dt < 0:
        return
    if state.splash > 0:
        state.splash = max(0.0, state.splash - dt)
    if state.hop_timer > 0:
        state.hop_timer = max(0.0, state.hop_timer - dt)
    if state.celebrate > 0:
        state.celebrate -= dt
        if state.celebrate <= 0:
            state.ponds += 1
            state.score += 1
            deal_frog_pond(state)
        return
    if (
        state.hop_timer <= 0
        and state.frog_row >= FROG_ROWS - 1
        and state.frog_y > 0.2
    ):
        state.hop_from = (state.frog_x, state.frog_y)
        state.hop_to = frog_bank_xy(FROG_ROWS)
        state.frog_x, state.frog_y = state.hop_to
        state.hop_timer = FROG_HOP_SECONDS
        state.celebrate = FROG_CELEBRATE_SECONDS
        state.events.append(("bank", state.ponds))


def type_frog_hop(state: FrogHopState, char: str) -> bool:
    """Hop to the matching pad on the next row. A wrong letter only splashes."""
    if state.celebrate > 0 or state.hop_timer > 0:
        return False
    wanted = (char or "").upper()
    if not wanted:
        return False
    if state.frog_row >= FROG_ROWS - 1:
        return False
    match = None
    for pad in _frog_next_pads(state):
        if pad.char.upper() == wanted:
            match = pad
            break
    if match is None:
        state.splash = FROG_SPLASH_SECONDS
        state.events.append(("splash", char))
        return False
    state.hop_from = (state.frog_x, state.frog_y)
    state.hop_to = frog_foot_xy(match)
    state.frog_row = match.row
    state.frog_x, state.frog_y = state.hop_to
    state.hop_timer = FROG_HOP_SECONDS
    state.events.append(("hopped", match.char))
    return True


def frog_hit_sound(state: FrogHopState) -> str:
    return state.sound_rng.choice(HIT_SOUNDS)


def get_frog_state(state: FrogHopState) -> dict:
    pads = []
    for pad in state.pads:
        x, y = frog_pad_xy(pad)
        pads.append(
            {
                "char": pad.char,
                "row": pad.row,
                "x": x,
                "y": y,
                "style": pad.style,
                "next": pad.row == state.frog_row + 1,
            }
        )
    progress = 1.0
    if state.hop_timer > 0 and FROG_HOP_SECONDS:
        progress = 1.0 - state.hop_timer / FROG_HOP_SECONDS
    fx = state.hop_from[0] + (state.hop_to[0] - state.hop_from[0]) * progress
    fy = state.hop_from[1] + (state.hop_to[1] - state.hop_from[1]) * progress
    # A small arc so the hop reads as a jump.
    if 0.0 < progress < 1.0:
        fy -= math.sin(progress * math.pi) * 0.06
    return {
        "pads": pads,
        "frog_x": fx,
        "frog_y": fy,
        "score": state.score,
        "splash": state.splash,
        "celebrate": state.celebrate > 0,
        "next_row": state.frog_row + 1,
    }


HOME_ROW = "asdfg"
TUNE_KEY_COLOURS = ("lemon", "cornflower", "leaf", "peach", "pink")
TUNE_START_LENGTH = 2
TUNE_FLASH = {"beginner": 0.85, "medium": 0.7, "advanced": 0.55}
TUNE_GAP = 0.28


@dataclass
class CopyTuneState:
    """Simon-style home-row letters. A mistake replays the same sequence."""
    keys: List[str] = field(default_factory=list)
    sequence: List[str] = field(default_factory=list)
    difficulty: str = "beginner"
    phase: str = "show"
    show_index: int = 0
    input_index: int = 0
    timer: float = 0.4
    lit: str = ""
    pressed: bool = False
    mood: str = "idle"
    score: int = 0
    paused: bool = False
    rng: random.Random = field(default_factory=random.Random)
    sound_rng: random.Random = field(default_factory=random.Random)
    events: list = field(default_factory=list)


def tune_flash(difficulty: str) -> float:
    return TUNE_FLASH.get(difficulty, TUNE_FLASH["beginner"])


def _tune_key(letter: str, difficulty: str, rng: random.Random) -> str:
    from kids_logic import display_letters

    shown = display_letters(letter, difficulty, rng)
    return shown[0] if shown else letter.upper()


def create_copy_tune(difficulty: str = "beginner", seed: Optional[int] = None) -> CopyTuneState:
    rng = random.Random(seed) if seed is not None else random.Random()
    sound_rng = random.Random(None if seed is None else seed + 104729)
    state = CopyTuneState(
        difficulty=difficulty,
        keys=[_tune_key(letter, difficulty, rng) for letter in HOME_ROW],
        rng=rng,
        sound_rng=sound_rng,
    )
    for _ in range(TUNE_START_LENGTH):
        state.sequence.append(state.rng.choice(state.keys))
    _start_tune_show(state)
    return state


def _start_tune_show(state: CopyTuneState):
    state.phase = "show"
    state.show_index = 0
    state.input_index = 0
    state.timer = 0.35
    state.lit = ""
    state.pressed = False
    state.events.append(("show", len(state.sequence)))


def update_copy_tune(state: CopyTuneState, dt: float):
    """Light each letter in turn, then wait for the child to type it back."""
    if state.paused:
        return
    if dt < 0 or state.phase != "show":
        if state.lit and state.phase != "show":
            state.timer -= dt
            if state.timer <= 0:
                state.lit = ""
                state.pressed = False
        return
    state.timer -= dt
    if state.timer > 0:
        return
    if state.lit:
        state.lit = ""
        state.pressed = False
        state.show_index += 1
        state.timer = TUNE_GAP
        if state.show_index >= len(state.sequence):
            state.phase = "input"
            state.events.append(("listen", len(state.sequence)))
        return
    if state.show_index >= len(state.sequence):
        state.phase = "input"
        return
    char = state.sequence[state.show_index]
    state.lit = char
    state.pressed = False
    state.mood = "play_1" if state.show_index % 2 == 0 else "play_2"
    state.timer = tune_flash(state.difficulty)
    state.events.append(("lit", char))


def type_copy_tune(state: CopyTuneState, char: str) -> bool:
    """Accept the next letter. A mistake replays the sequence."""
    if state.phase != "input":
        return False
    wanted = (char or "").upper()
    if not wanted:
        return False
    expected = state.sequence[state.input_index]
    state.lit = char.upper() if expected.isupper() else char.lower()
    # Light the key that was typed when it is one of the home-row keys.
    for key in state.keys:
        if key.upper() == wanted:
            state.lit = key
            break
    state.timer = 0.25
    state.pressed = True
    if wanted != expected.upper():
        state.mood = "oops"
        state.events.append(("replay", expected))
        _start_tune_show(state)
        return False
    state.input_index += 1
    state.mood = "play_1" if state.input_index % 2 else "play_2"
    state.events.append(("typed", expected))
    if state.input_index >= len(state.sequence):
        state.score += 1
        state.mood = "cheer"
        state.sequence.append(state.rng.choice(state.keys))
        state.events.append(("grew", len(state.sequence)))
        _start_tune_show(state)
        return True
    return True


def tune_hit_sound(state: CopyTuneState) -> str:
    return state.sound_rng.choice(HIT_SOUNDS)


def get_tune_state(state: CopyTuneState) -> dict:
    return {
        "keys": list(state.keys),
        "lit": state.lit,
        "pressed": state.pressed,
        "mood": state.mood,
        "phase": state.phase,
        "score": state.score,
        "length": len(state.sequence),
        "typed": state.input_index,
    }


ROCKET_FALL_SECONDS = (18.0, 16.0, 14.0, 12.0, 10.0, 8.5)
ROCKET_SPAWN = (0.12, 0.16, 0.22, 0.30, 0.40, 0.52)
ROCKET_WORDS = ("cat", "dog", "sun", "fish", "pig", "hat")
ROCKET_HIT_SECONDS = 0.55
ROCKET_FLIGHT = 0.7


@dataclass
class FallingWord:
    """One Wordsmith word drifting down toward the ground."""
    word: str
    letters: List[str]
    x: float
    y: float
    speed: float
    typed: int = 0
    hit_timer: float = 0.0


@dataclass
class WordRocketsState:
    """Type a falling word to fire a rocket. A word that lands is a gentle miss."""
    words: List[FallingWord] = field(default_factory=list)
    pool: tuple = ROCKET_WORDS
    score: int = 0
    tier: int = 0
    streak: int = 0
    spawn_timer: float = 0.2
    difficulty: str = "beginner"
    target: Optional[FallingWord] = None
    rng: random.Random = field(default_factory=random.Random)
    sound_rng: random.Random = field(default_factory=random.Random)
    events: list = field(default_factory=list)


def rocket_words(words) -> tuple:
    cleaned = []
    for word in words or ():
        text = str(word).strip().lower()
        if text and text.isalpha() and text not in cleaned:
            cleaned.append(text)
    return tuple(cleaned) if cleaned else ROCKET_WORDS


def rocket_fall_speed(tier: int) -> float:
    index = max(0, min(len(ROCKET_FALL_SECONDS) - 1, int(tier)))
    return 1.0 / ROCKET_FALL_SECONDS[index]


def rocket_spawn_interval(tier: int) -> float:
    index = max(0, min(len(ROCKET_SPAWN) - 1, int(tier)))
    return 1.0 / ROCKET_SPAWN[index]


def create_word_rockets(difficulty: str = "beginner", words=None, seed: Optional[int] = None) -> WordRocketsState:
    rng = random.Random(seed) if seed is not None else random.Random()
    sound_rng = random.Random(None if seed is None else seed + 104729)
    state = WordRocketsState(
        pool=rocket_words(words),
        difficulty=difficulty,
        rng=rng,
        sound_rng=sound_rng,
        tier=start_tier(difficulty),
    )
    state.spawn_timer = 0.0
    return state


def _spawn_rocket_word(state: WordRocketsState):
    from kids_logic import display_letters

    live = [item for item in state.words if item.hit_timer <= 0]
    if len(live) >= 4:
        return
    word = state.rng.choice(state.pool)
    state.words.append(
        FallingWord(
            word=word,
            letters=display_letters(word, state.difficulty, state.rng),
            x=state.rng.uniform(0.16, 0.84),
            y=0.08,
            speed=rocket_fall_speed(state.tier),
        )
    )
    state.events.append(("spawned", word))


def update_word_rockets(state: WordRocketsState, dt: float):
    if dt < 0:
        return
    state.spawn_timer -= dt
    if state.spawn_timer <= 0:
        _spawn_rocket_word(state)
        state.spawn_timer = rocket_spawn_interval(state.tier)
    kept = []
    for item in state.words:
        if item.hit_timer > 0:
            item.hit_timer -= dt
            if item.hit_timer > 0:
                kept.append(item)
            continue
        item.y += item.speed * dt
        if item.y >= 0.92:
            if state.target is item:
                state.target = None
            state.streak = 0
            state.events.append(("landed", item.word))
            continue
        kept.append(item)
    state.words = kept


def _rocket_target(state: WordRocketsState, letter: str):
    if state.target is not None and state.target in state.words and state.target.hit_timer <= 0:
        return state.target
    matches = [
        item
        for item in state.words
        if item.hit_timer <= 0 and item.typed == 0 and item.word[0].upper() == letter
    ]
    if not matches:
        return None
    return max(matches, key=lambda item: item.y)


def type_word_rockets(state: WordRocketsState, char: str) -> bool:
    """Advance the targeted word. A finished word launches a rocket."""
    letter = (char or "").upper()
    if not letter:
        return False
    target = _rocket_target(state, letter)
    if target is None:
        state.streak = 0
        state.events.append(("miss", char))
        return False
    expected = target.word[target.typed].upper()
    if letter != expected:
        state.streak = 0
        state.events.append(("miss", char))
        return False
    target.typed += 1
    state.target = target
    state.events.append(("typed", target.letters[target.typed - 1]))
    if target.typed >= len(target.word):
        target.hit_timer = ROCKET_HIT_SECONDS
        state.target = None
        state.score += 1
        state.streak = min(TIER_RUN, state.streak + 1)
        state.events.append(("hit", target.word))
        if state.streak >= TIER_RUN and state.tier < len(ROCKET_FALL_SECONDS) - 1:
            state.tier += 1
            state.streak = 0
            state.events.append(("graduated", state.tier))
        return True
    return True


def rocket_hit_progress(item: FallingWord) -> float:
    """0 at launch, 1 when the rocket reaches the word."""
    if item.hit_timer <= 0 or ROCKET_HIT_SECONDS <= 0:
        return 0.0
    elapsed = ROCKET_HIT_SECONDS - item.hit_timer
    flight = ROCKET_HIT_SECONDS * ROCKET_FLIGHT
    if flight <= 0:
        return 1.0
    return max(0.0, min(1.0, elapsed / flight))


def rocket_hit_sound(state: WordRocketsState) -> str:
    return state.sound_rng.choice(HIT_SOUNDS)


def get_rockets_state(state: WordRocketsState) -> dict:
    drawn = []
    for item in state.words:
        drawn.append(
            {
                "word": item.word,
                "letters": list(item.letters),
                "typed": item.typed,
                "x": item.x,
                "y": item.y,
                "hit": item.hit_timer > 0,
                "hit_timer": item.hit_timer,
                "flight": rocket_hit_progress(item),
                "targeted": state.target is item,
            }
        )
    return {
        "words": drawn,
        "score": state.score,
        "tier": state.tier,
        "streak": state.streak,
    }


def get_letters_state(state: LetterInvadersState) -> List[dict]:
    """Get current letter states for rendering."""
    return [
        {
            "char": letter.char,
            "x": letter.x,
            "y": letter.y,
            "alpha": letter.alpha,
            "glow": letter.glow,
            "scale": letter.scale,
            "exploding": letter.exploding,
            "explosion_progress": 1.0 - (letter.explosion_timer / state.EXPLOSION_DURATION)
                                 if letter.exploding else 0.0,
        }
        for letter in state.letters
    ]
