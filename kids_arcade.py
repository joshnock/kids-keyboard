"""
Arcade mode game logic for Kids Keyboard.

Pure game state management, testable without GTK or display.
"""
import random
import math
from dataclasses import dataclass, field
from typing import ClassVar, List, Optional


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
    
    # Constants. Fall speed starts very slow and rises only when a letter is typed.
    FALL_SPEED: ClassVar[float] = 0.025  # Fraction of screen per second at the start
    SPEED_PER_HIT: ClassVar[float] = 0.04
    # One second of play undoes a little more than one correct letter adds.
    SLOW_PER_SECOND: ClassVar[float] = 0.05
    MAX_FALL_SPEED: ClassVar[float] = 0.42
    SLOW_FROM: ClassVar[float] = 0.68  # Ease off once a letter is this far down
    GROUND_SPEED: ClassVar[float] = 0.7  # Share of the current speed left at the ground
    fall_speed: float = 0.025
    FADE_SPEED: float = 2.0  # Alpha per second when fading out
    EXPLOSION_DURATION: float = 0.6  # Seconds (big, obvious burst)
    GLOW_DURATION: float = 0.5  # Seconds
    GLOW_MAX_SCALE: float = 1.3  # Peak scale during glow
    RADAR_STATION_Y: float = 0.93  # Station at bottom, just above margin


# A hit is always a laser blast. A miss is one of these, including silence.
HIT_SOUNDS = ("laser_blast", "pew_boom")
MISS_SOUNDS = ("ricochet", "laser_pistol", "houston", "silence")


def create_game(difficulty: str = "beginner", seed: Optional[int] = None) -> LetterInvadersState:
    """Create a new game state."""
    rng = random.Random(seed) if seed is not None else random.Random()
    sound_rng = random.Random(None if seed is None else seed + 104729)
    return LetterInvadersState(
        difficulty=difficulty,
        rng=rng,
        sound_rng=sound_rng,
    )


def _random_letter(state: LetterInvadersState) -> str:
    """Generate a random letter based on difficulty."""
    base_char = chr(ord('A') + state.rng.randint(0, 25))
    
    if state.difficulty == "beginner":
        return base_char  # Uppercase
    elif state.difficulty == "medium":
        return base_char.lower()
    else:  # advanced - mixed case
        return base_char if state.rng.random() < 0.5 else base_char.lower()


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


def _ease_fall_speed(state: LetterInvadersState, dt: float):
    """Bring the pace back toward the slow start, a little faster than hits raise it."""
    if dt <= 0:
        return
    state.fall_speed = max(
        state.FALL_SPEED,
        state.fall_speed - state.SLOW_PER_SECOND * dt,
    )


def update_game(state: LetterInvadersState, dt: float):
    """Update game state by dt seconds."""
    _ease_fall_speed(state, dt)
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
        if letter.y >= 0.93:
            # Stop falling and fade out gradually
            letter.alpha -= state.FADE_SPEED * dt
            if letter.alpha <= 0:
                letters_to_remove.append(letter)
        else:
            # Speed follows correct guesses, then eases off near the ground.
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


def _check_radar_hits(state: LetterInvadersState):
    """Check if radar sweep hits any letters and trigger glow."""
    # Radar sweeps from bottom center station (0.5, RADAR_STATION_Y)
    # Beam fans upward in 180° arc (left horizon to right horizon)
    
    for letter in state.letters:
        if letter.exploding or letter.glow_timer > 0:
            continue
        
        # Calculate angle to letter from station at bottom center
        dx = letter.x - 0.5
        dy = letter.y - state.RADAR_STATION_Y
        
        # Only hit letters above the station (dy < 0 since y increases downward)
        if dy >= 0:
            continue
        
        # Calculate angle (-π/2 = left, 0 = up, π/2 = right)
        # Use -dy since we want upward-pointing angles
        letter_angle = math.atan2(dx, -dy)
        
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
    
    # Find all matching letters (not exploding)
    matches = [
        letter for letter in state.letters
        if not letter.exploding and letter.char.upper() == char_upper
    ]
    
    if not matches:
        return False
    
    # Find lowest (highest y value)
    target = max(matches, key=lambda l: l.y)
    
    # Explode it
    target.exploding = True
    target.explosion_timer = state.EXPLOSION_DURATION
    
    # A correct letter is the only thing that speeds the fall.
    state.score += 1
    state.fall_speed = min(state.MAX_FALL_SPEED, state.fall_speed + state.SPEED_PER_HIT)
    
    return True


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
