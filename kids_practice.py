"""Spaced toddler words and the Wordsmith levels that unlock them.

A profile starts on Wordsmith Level 1. Each finished word records how long
it took and how many wrong keys it took. A fast, clean finish moves the
word up a Leitner box. A slow or mistaken finish moves it back. The next
word is weighted toward weaker, lower-box, and due words, with known words
still mixed in. The RNG and the practice count are passed in so tests can
repeat a pick.

Tiers order the word list from easiest to hardest. Each Wordsmith level
adds a small batch of the next words. The next level opens when most of
the current pool is known.
"""

# Boxes run from 0 (new or weak) to MAX_BOX. KNOWN_BOX is the box that
# counts as known when a level checks whether the child is proficient.
MAX_BOX = 3
KNOWN_BOX = 3

# A clean finish at or under this many milliseconds per letter is fast.
FAST_MS_PER_LETTER = 5000

# Share of the current unlocked pool that must be in the known box before
# the next Wordsmith level opens.
LEVEL_UNLOCK_RATIO = 0.80

# How many finished words to wait before a word in each box is due again.
BOX_INTERVALS = (1, 2, 4, 8)

# The existing list is 3-letter words, then 4-letter words. Doubles and
# blends are the harder spellings inside those lengths, so they wait for
# the last tier. Every word here already has a picture in every theme.
TIERS = (
    (
        "Short words",
        (
            "cat",
            "dog",
            "sun",
            "mom",
            "dad",
            "bus",
            "hat",
            "pig",
            "cup",
            "red",
            "bed",
            "box",
            "fox",
            "hen",
            "jam",
            "kid",
            "log",
            "map",
            "nut",
            "pen",
            "rat",
            "top",
            "cow",
        ),
    ),
    (
        "Longer words",
        (
            "duck",
            "milk",
            "bird",
            "cake",
            "hand",
            "home",
        ),
    ),
    (
        "Doubles and blends",
        (
            "bee",
            "egg",
            "ball",
            "fish",
            "frog",
            "book",
            "star",
            "tree",
            "door",
            "moon",
            "shoe",
        ),
    ),
)

TIER_COUNT = len(TIERS)

# Small batches in tier order. A batch stays inside 3 to 5 words. A level
# may take the next tier's first words when a tier does not divide evenly.
LEVELS = (
    ("cat", "dog", "sun"),
    ("mom", "dad", "bus"),
    ("hat", "pig", "cup"),
    ("red", "bed", "box"),
    ("fox", "hen", "jam"),
    ("kid", "log", "map"),
    ("nut", "pen", "rat"),
    ("top", "cow", "duck"),
    ("milk", "bird", "cake"),
    ("hand", "home", "bee"),
    ("egg", "ball", "fish"),
    ("frog", "book", "star"),
    ("tree", "door", "moon", "shoe"),
)

LEVEL_COUNT = len(LEVELS)

# Inclusive level ranges. Craftsman and Master are ready for a longer list.
# This list currently ends at level 13, so the reachable ranks are
# Apprentice and Journeyman.
RANK_RANGES = (
    (1, 10, "Apprentice"),
    (11, 30, "Journeyman"),
    (31, 45, "Craftsman"),
    (46, None, "Master"),
)


def clamp_tier(value):
    """Return a tier number from 1 to TIER_COUNT. Anything else is tier 1."""
    try:
        tier = int(value)
    except (TypeError, ValueError):
        return 1
    if tier < 1 or tier > TIER_COUNT:
        return 1
    return tier


def clamp_level(value):
    """Return a level from 1 to LEVEL_COUNT. Anything else is level 1."""
    try:
        level = int(value)
    except (TypeError, ValueError):
        return 1
    if level < 1 or level > LEVEL_COUNT:
        return 1
    return level


def tier_name(tier):
    return TIERS[clamp_tier(tier) - 1][0]


def tier_words(tier):
    return TIERS[clamp_tier(tier) - 1][1]


def level_words(level):
    """The new words introduced by this Wordsmith level."""
    return LEVELS[clamp_level(level) - 1]


def unlocked_words(level):
    """Words from level 1 through the profile's current Wordsmith level."""
    words = []
    for index in range(clamp_level(level)):
        words.extend(LEVELS[index])
    return tuple(words)


def level_tier(level):
    """The hardest tier that has contributed a word by this level."""
    unlocked = set(unlocked_words(level))
    current = 1
    for index, (_name, words) in enumerate(TIERS, start=1):
        if unlocked.intersection(words):
            current = index
    return current


def level_for_tier(tier):
    """First Wordsmith level that includes a word from this tier."""
    wanted = set(tier_words(tier))
    for level in range(1, LEVEL_COUNT + 1):
        if wanted.intersection(level_words(level)):
            return level
    return 1


def rank_name(level):
    """Rank nickname for a Wordsmith level, from RANK_RANGES."""
    level = clamp_level(level)
    for start, end, name in RANK_RANGES:
        if level >= start and (end is None or level <= end):
            return name
    return RANK_RANGES[0][2]


def level_label(level):
    """Profiles-tab text, such as 'Wordsmith Level 4, Apprentice'."""
    level = clamp_level(level)
    return f"Wordsmith Level {level}, {rank_name(level)}"


def level_unlock_message(level):
    level = clamp_level(level)
    return f"Wordsmith Level {level}! New words unlocked!"


def rank_article(rank):
    """'an' before a vowel sound, otherwise 'a'."""
    if rank[:1].lower() in "aeiou":
        return "an"
    return "a"


def rank_unlock_message(level):
    rank = rank_name(level)
    return f"You're {rank_article(rank)} {rank} Wordsmith!"


def apprentice_induction_message():
    """Welcome shown the first time a profile starts Toddler mode."""
    words = ", ".join(level_words(1))
    return f"Welcome, Apprentice Wordsmith! Let's learn your first words: {words}."


def needs_apprentice_induction(profile):
    """True when this profile has not been welcomed and has no Wordsmith progress."""
    if profile is None:
        return False
    if getattr(profile, "apprentice_welcomed", False):
        return False
    if clamp_level(getattr(profile, "word_level", 1)) > 1:
        return False
    stats = getattr(profile, "word_stats", None)
    if stats:
        return False
    return True


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _count(value):
    try:
        count = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, count)


def normalize_entry(raw):
    """Turn one saved word record into the spaced-practice shape.

    Older profiles stored attempts and an average time under other names.
    Those values are kept. A missing box starts at 0.
    """
    if not isinstance(raw, dict):
        raw = {}
    ms = raw.get("ms_per_letter")
    if ms is None:
        ms = raw.get("avg_ms_per_letter", raw.get("avg_ms", 0))
    box = _count(raw.get("box", 0))
    if box > MAX_BOX:
        box = MAX_BOX
    return {
        "box": box,
        "attempts": _count(raw.get("attempts", 0)),
        "mistakes": _count(raw.get("mistakes", 0)),
        "ms_per_letter": max(0.0, _number(ms, 0.0)),
        "due": _count(raw.get("due", 0)),
        "last_seen": max(0.0, _number(raw.get("last_seen", 0), 0.0)),
    }


def normalize_word_stats(raw):
    """Return a clean word_stats dict. Unknown shapes become an empty record."""
    if not isinstance(raw, dict):
        return {}
    cleaned = {}
    for word, entry in raw.items():
        if not isinstance(word, str) or not word:
            continue
        cleaned[word] = normalize_entry(entry)
    return cleaned


def record_completion(stats, word, elapsed_ms, mistakes, practice_count, now):
    """Record one finished word and move its Leitner box.

    elapsed_ms is the time to finish the word. mistakes is the number of
    wrong keys during that word. practice_count is how many words this
    profile has finished, including this one. now is a clock value stored
    as last_seen.
    """
    stats = normalize_word_stats(stats)
    entry = normalize_entry(stats.get(word))
    letters = max(1, len(word or ""))
    elapsed_ms = max(0.0, _number(elapsed_ms, 0.0))
    mistakes = _count(mistakes)
    ms_per_letter = elapsed_ms / letters
    entry["attempts"] += 1
    entry["mistakes"] += mistakes
    if entry["attempts"] == 1:
        entry["ms_per_letter"] = ms_per_letter
    else:
        previous = entry["ms_per_letter"]
        entry["ms_per_letter"] = (
            (previous * (entry["attempts"] - 1)) + ms_per_letter
        ) / entry["attempts"]
    fast_and_clean = mistakes == 0 and ms_per_letter <= FAST_MS_PER_LETTER
    if fast_and_clean:
        entry["box"] = min(MAX_BOX, entry["box"] + 1)
    else:
        entry["box"] = max(0, entry["box"] - 1)
    entry["due"] = _count(practice_count) + BOX_INTERVALS[entry["box"]]
    entry["last_seen"] = max(0.0, _number(now, 0.0))
    stats[word] = entry
    return stats


def word_weight(word, stats, practice_count):
    """How often this word should come up. Higher means sooner."""
    entry = stats.get(word) if isinstance(stats, dict) else None
    if not isinstance(entry, dict) or entry.get("attempts", 0) == 0:
        return 10
    box = _count(entry.get("box", 0))
    if box > MAX_BOX:
        box = MAX_BOX
    weight = 2 + (MAX_BOX - box) * 3
    if _count(practice_count) >= _count(entry.get("due", 0)):
        weight += 6
    elif box >= KNOWN_BOX:
        # Known and not due still appears, just less often.
        weight = 1
    return weight


def pick_word(words, stats, practice_count, rng, avoid=None):
    """Pick the next word. rng is a random.Random, or anything with random()."""
    pool = [word for word in words if word]
    if not pool:
        raise ValueError("need at least one word")
    stats = stats if isinstance(stats, dict) else {}
    if avoid and len(pool) > 1:
        trimmed = [word for word in pool if word != avoid]
        if trimmed:
            pool = trimmed
    weights = [word_weight(word, stats, practice_count) for word in pool]
    total = sum(weights)
    if total <= 0:
        return pool[0]
    pick = rng.random() * total
    running = 0.0
    for word, weight in zip(pool, weights):
        running += weight
        if pick < running:
            return word
    return pool[-1]


def known_count(words, stats):
    stats = stats if isinstance(stats, dict) else {}
    known = 0
    for word in words:
        entry = stats.get(word)
        if isinstance(entry, dict) and _count(entry.get("box", 0)) >= KNOWN_BOX:
            known += 1
    return known


def pool_proficient(level, stats):
    """True when enough of the current unlocked pool is in the known box."""
    words = unlocked_words(level)
    if not words:
        return False
    return (known_count(words, stats) / len(words)) >= LEVEL_UNLOCK_RATIO


def maybe_unlock_level(profile):
    """Open the next Wordsmith level when the current pool is proficient.

    Returns None when nothing opened. Otherwise returns a dict with the new
    level and whether the rank nickname changed. The last level stays put.
    """
    if profile is None:
        return None
    level = clamp_level(getattr(profile, "word_level", 1))
    profile.word_level = level
    profile.word_tier = level_tier(level)
    if level >= LEVEL_COUNT:
        return None
    if not pool_proficient(level, getattr(profile, "word_stats", {})):
        return None
    previous_rank = rank_name(level)
    profile.word_level = level + 1
    profile.word_tier = level_tier(profile.word_level)
    return {
        "level": profile.word_level,
        "rank_changed": rank_name(profile.word_level) != previous_rank,
    }
