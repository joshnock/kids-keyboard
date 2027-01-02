"""Child profiles with themes and gamification stats.

Profiles are stored in $XDG_DATA_HOME/kids-typing/profiles.json.
Each profile has a name, theme, completed word count, a word tier, and
spaced-practice records in word_stats.
"""

import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

import kids_practice


THEMES = ("simple", "80s", "90s", "pixel")
DEFAULT_THEME = "simple"
DIFFICULTIES = ("beginner", "medium", "advanced")
DEFAULT_DIFFICULTY = "beginner"


class Profile:
    """One child's profile with theme, difficulty, and stats."""
    
    def __init__(
        self,
        name,
        theme=None,
        completed_words=0,
        word_stats=None,
        difficulty=None,
        profile_id=None,
        password_stage=0,
        password_streak=0,
        password_best=0,
        username_stage=0,
        username_streak=0,
        username_best=0,
        word_tier=1,
        practice_count=0,
        word_level=None,
        apprentice_welcomed=False,
    ):
        self.name = name
        self.theme = theme  # None means no theme chosen yet
        self.completed_words = completed_words
        # Spaced practice records, normalized so old shapes still load.
        self.word_stats = kids_practice.normalize_word_stats(word_stats)
        if word_level is None:
            self.word_level = kids_practice.level_for_tier(word_tier)
        else:
            self.word_level = kids_practice.clamp_level(word_level)
        self.word_tier = kids_practice.level_tier(self.word_level)
        try:
            self.practice_count = max(0, int(practice_count))
        except (TypeError, ValueError):
            self.practice_count = 0
        # Difficulty level for toddler mode
        self.difficulty = difficulty if difficulty in DIFFICULTIES else DEFAULT_DIFFICULTY
        self.id = profile_id or uuid.uuid4().hex
        self.password_stage = _clamp_stage(password_stage)
        self.password_streak = _clamp_count(password_streak)
        self.password_best = _clamp_count(password_best)
        self.username_stage = _clamp_stage(username_stage)
        self.username_streak = _clamp_count(username_streak)
        self.username_best = _clamp_count(username_best)
        self.apprentice_welcomed = bool(apprentice_welcomed)
    
    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "theme": self.theme,
            "completed_words": self.completed_words,
            "word_stats": self.word_stats,
            "difficulty": self.difficulty,
            "password_stage": self.password_stage,
            "password_streak": self.password_streak,
            "password_best": self.password_best,
            "username_stage": self.username_stage,
            "username_streak": self.username_streak,
            "username_best": self.username_best,
            "word_tier": self.word_tier,
            "word_level": self.word_level,
            "practice_count": self.practice_count,
            "apprentice_welcomed": self.apprentice_welcomed,
        }
    
    @classmethod
    def from_dict(cls, data):
        # Preserve None theme (no theme chosen yet)
        theme = data.get("theme")
        if theme == "":
            theme = None
        # Missing or invalid difficulty defaults to beginner
        difficulty = data.get("difficulty", DEFAULT_DIFFICULTY)
        if difficulty not in DIFFICULTIES:
            difficulty = DEFAULT_DIFFICULTY
        profile_id = data.get("id")
        if not isinstance(profile_id, str) or not profile_id.strip():
            profile_id = None
        return cls(
            name=data.get("name", ""),
            theme=theme,
            completed_words=data.get("completed_words", 0),
            word_stats=data.get("word_stats", {}),
            difficulty=difficulty,
            profile_id=profile_id,
            password_stage=data.get("password_stage", 0),
            password_streak=data.get("password_streak", 0),
            password_best=data.get("password_best", 0),
            username_stage=data.get("username_stage", 0),
            username_streak=data.get("username_streak", 0),
            username_best=data.get("username_best", 0),
            word_tier=data.get("word_tier", 1),
            word_level=data.get("word_level"),
            practice_count=data.get("practice_count", 0),
            apprentice_welcomed=data.get("apprentice_welcomed", False),
        )


def _clamp_stage(value):
    try:
        stage = int(value)
    except (TypeError, ValueError):
        return 0
    if stage < 0:
        return 0
    if stage > 2:
        return 2
    return stage


def _clamp_count(value):
    try:
        count = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, count)


def profiles_path():
    """Return the path to profiles.json."""
    xdg_data = os.environ.get("XDG_DATA_HOME")
    if xdg_data:
        base = Path(xdg_data)
    else:
        base = Path.home() / ".local" / "share"
    return base / "kids-typing" / "profiles.json"


def _default_profiles():
    """Return default profiles list and active index."""
    return [Profile("My Profile", theme=None)], 0


def load_profiles():
    """Load profiles from disk. Returns (profiles, active_index).
    
    If the file is missing, corrupt, or has invalid structure, returns a default profile.
    """
    try:
        path = profiles_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        
        if not path.exists():
            return _default_profiles()
    
        with open(path, "r") as f:
            data = json.load(f)
        
        # Validate document structure
        if not isinstance(data, dict):
            return _default_profiles()
        if "profiles" not in data or not isinstance(data["profiles"], list):
            return _default_profiles()
        if "active_index" not in data or not isinstance(data["active_index"], int):
            return _default_profiles()
        
        raw_profiles = data["profiles"]
        profiles = [Profile.from_dict(p) for p in raw_profiles]
        if not profiles:
            return _default_profiles()
        
        active_index = data["active_index"]
        # Clamp active_index to valid range
        active_index = max(0, min(active_index, len(profiles) - 1))
        missing_ids = any(
            not isinstance(item, dict) or not str(item.get("id") or "").strip()
            for item in raw_profiles
        )
        if missing_ids:
            save_profiles(profiles, active_index)
        return profiles, active_index
    except (OSError, json.JSONDecodeError, KeyError, ValueError, TypeError):
        return _default_profiles()


def save_profiles(profiles, active_index):
    """Save profiles to disk with atomic write.
    
    Uses tempfile + rename to avoid corruption if write is interrupted.
    """
    if not profiles:
        profiles = [Profile("My Profile", theme=None)]
    if active_index < 0 or active_index >= len(profiles):
        active_index = 0
    
    path = profiles_path()
    data = {
        "profiles": [p.to_dict() for p in profiles],
        "active_index": active_index,
    }

    # Atomic write: write to temp file, then rename.
    # An unwritable data dir must not raise into startup or a key handler.
    temp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(
            dir=path.parent,
            prefix=".profiles-",
            suffix=".tmp",
            text=True,
        )
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, path)
        return True
    except OSError:
        if temp_path:
            try:
                os.unlink(temp_path)
            except OSError:
                pass
        print(
            "kids-typing: could not save profiles; the data folder is not writable",
            file=sys.stderr,
        )
        return False


def get_active_profile(profiles, active_index):
    """Return the active profile, or the first profile if index is invalid."""
    if not profiles:
        return Profile("My Profile", theme=None)
    if active_index < 0 or active_index >= len(profiles):
        return profiles[0]
    return profiles[active_index]


def needs_theme_picker(profile):
    """Return True if profile has no theme set (theme is None)."""
    return profile.theme is None


def create_profile(profiles, name):
    """Create a new profile with given name and no theme."""
    # Ensure unique name
    existing_names = {p.name.lower() for p in profiles}
    if name.lower() in existing_names:
        # Append number
        base = name
        i = 2
        while f"{base} {i}".lower() in existing_names:
            i += 1
        name = f"{base} {i}"
    
    new_profile = Profile(name, theme=None)
    profiles.append(new_profile)
    return len(profiles) - 1  # Return new profile's index


def delete_profile(profiles, active_index, index_to_delete):
    """Delete profile at index. Returns new active_index.
    
    Cannot delete the last profile. If deleting the active profile,
    active_index moves to the previous profile (or stays at 0).
    """
    if len(profiles) <= 1:
        # Cannot delete last profile
        return active_index
    if index_to_delete < 0 or index_to_delete >= len(profiles):
        return active_index
    
    del profiles[index_to_delete]
    
    # Adjust active_index
    if active_index >= len(profiles):
        return len(profiles) - 1
    if index_to_delete < active_index:
        return active_index - 1
    if index_to_delete == active_index and active_index > 0:
        return active_index - 1
    return active_index


def rename_profile(profiles, index, new_name):
    """Rename profile at index. Ensures unique name."""
    if index < 0 or index >= len(profiles):
        return
    
    # Ensure unique
    existing_names = {p.name.lower() for i, p in enumerate(profiles) if i != index}
    if new_name.lower() in existing_names:
        base = new_name
        i = 2
        while f"{base} {i}".lower() in existing_names:
            i += 1
        new_name = f"{base} {i}"
    
    profiles[index].name = new_name


def set_difficulty(profiles, active_index, difficulty):
    """Set difficulty level for active profile."""
    if difficulty not in DIFFICULTIES:
        difficulty = DEFAULT_DIFFICULTY
    if 0 <= active_index < len(profiles):
        profiles[active_index].difficulty = difficulty


def record_password_progress(profile, stage, streak, best):
    """Save non-secret practice progress on a profile."""
    if profile is None:
        return
    profile.password_stage = _clamp_stage(stage)
    profile.password_streak = _clamp_count(streak)
    profile.password_best = max(_clamp_count(best), profile.password_streak)


def clear_password_progress(profile):
    if profile is None:
        return
    profile.password_stage = 0
    profile.password_streak = 0
    profile.password_best = 0


def record_username_progress(profile, stage, streak, best):
    """Save non-secret username practice progress on a profile."""
    if profile is None:
        return
    profile.username_stage = _clamp_stage(stage)
    profile.username_streak = _clamp_count(streak)
    profile.username_best = max(_clamp_count(best), profile.username_streak)


def clear_username_progress(profile):
    if profile is None:
        return
    profile.username_stage = 0
    profile.username_streak = 0
    profile.username_best = 0


def reset_stats(profile):
    """Clear practice stats. Name, id, theme, difficulty, and keyring secrets stay."""
    if profile is None:
        return
    profile.completed_words = 0
    profile.word_stats = {}
    profile.word_level = 1
    profile.word_tier = 1
    profile.practice_count = 0
    profile.apprentice_welcomed = False
    clear_password_progress(profile)
    clear_username_progress(profile)
