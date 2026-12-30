"""Practice login storage and the typing lesson that uses it.

The student ID and the password each live only in the OS keyring, under
their own schema, scoped by child profile id. Neither is written to
profiles.json, config, logs, or the environment. Practice loads them
from the keyring, then drops them from memory when practice ends.
"""

from __future__ import annotations

SCHEMA_NAME = "kids.typing.PracticePassword"
USERNAME_SCHEMA_NAME = "kids.typing.PracticeUsername"
APPLICATION = "kids-typing"
KIND_PASSWORD = "password"
KIND_USERNAME = "username"
STAGE_FOLLOW = 0
STAGE_HINTS = 1
STAGE_LOGIN = 2
STAGE_MAX = STAGE_LOGIN
SUCCESSES_TO_ADVANCE = 2
FAKE_PASSWORD = "Fake-Pass1!"
FAKE_USERNAME = "000111"

# US keyboard characters that need Shift.
_SHIFT_CHARS = set('ABCDEFGHIJKLMNOPQRSTUVWXYZ~!@#$%^&*()_+{}|:"<>?')

_backend = None


class KeyringUnavailable(Exception):
    """The OS keyring cannot store or read a practice login secret."""


class MemoryKeyring:
    """In-memory stand-in so tests never touch the laptop keyring."""

    def __init__(self):
        self._secrets = {}
        self.available = True
        self.locked = False
        self.lookups = 0
        self.searches = 0
        self.stores = 0

    def _guard(self):
        if not self.available or self.locked:
            raise KeyringUnavailable("The keyring is locked or unavailable.")

    def _key(self, kind, profile_id):
        return (kind, profile_id)

    def has_secret(self, kind, profile_id):
        self._guard()
        self.searches += 1
        return bool(profile_id) and self._key(kind, profile_id) in self._secrets

    def load_secret(self, kind, profile_id):
        self._guard()
        self.lookups += 1
        return self._secrets.get(self._key(kind, profile_id), "")

    def store_secret(self, kind, profile_id, secret):
        self._guard()
        self.stores += 1
        if not profile_id:
            raise KeyringUnavailable("The keyring is locked or unavailable.")
        self._secrets[self._key(kind, profile_id)] = secret

    def clear_secret(self, kind, profile_id):
        self._guard()
        if profile_id:
            self._secrets.pop(self._key(kind, profile_id), None)

    def has_password(self, profile_id):
        return self.has_secret(KIND_PASSWORD, profile_id)

    def load_password(self, profile_id):
        return self.load_secret(KIND_PASSWORD, profile_id)

    def store_password(self, profile_id, password):
        self.store_secret(KIND_PASSWORD, profile_id, password)

    def clear_password(self, profile_id):
        self.clear_secret(KIND_PASSWORD, profile_id)

    def has_username(self, profile_id):
        return self.has_secret(KIND_USERNAME, profile_id)

    def load_username(self, profile_id):
        return self.load_secret(KIND_USERNAME, profile_id)

    def store_username(self, profile_id, username):
        self.store_secret(KIND_USERNAME, profile_id, username)

    def clear_username(self, profile_id):
        self.clear_secret(KIND_USERNAME, profile_id)


class SecretKeyring:
    """Login keyring via libsecret. Failures never fall back to a file."""

    def _schema(self, kind=KIND_PASSWORD):
        import gi

        gi.require_version("Secret", "1")
        from gi.repository import Secret

        name = USERNAME_SCHEMA_NAME if kind == KIND_USERNAME else SCHEMA_NAME
        return Secret.Schema.new(
            name,
            Secret.SchemaFlags.NONE,
            {
                "application": Secret.SchemaAttributeType.STRING,
                "profile": Secret.SchemaAttributeType.STRING,
            },
        )

    def _attributes(self, profile_id):
        return {"application": APPLICATION, "profile": profile_id}

    def _secret(self):
        import gi

        gi.require_version("Secret", "1")
        from gi.repository import Secret

        return Secret

    def has_secret(self, kind, profile_id):
        """True when a secret exists. Does not load the secret."""
        if not profile_id:
            return False
        try:
            Secret = self._secret()
            items = Secret.password_search_sync(
                self._schema(kind),
                self._attributes(profile_id),
                Secret.SearchFlags.NONE,
                None,
            )
        except Exception:
            raise KeyringUnavailable("The keyring is locked or unavailable.") from None
        return bool(items)

    def load_secret(self, kind, profile_id):
        if not profile_id:
            return ""
        try:
            Secret = self._secret()
            value = Secret.password_lookup_sync(
                self._schema(kind),
                self._attributes(profile_id),
                None,
            )
        except Exception:
            raise KeyringUnavailable("The keyring is locked or unavailable.") from None
        return value or ""

    def store_secret(self, kind, profile_id, secret):
        if not profile_id or secret is None or secret == "":
            raise KeyringUnavailable("The keyring did not store the secret.")
        label = (
            "Kids Keyboard practice username"
            if kind == KIND_USERNAME
            else "Kids Keyboard practice password"
        )
        try:
            Secret = self._secret()
            saved = Secret.password_store_sync(
                self._schema(kind),
                self._attributes(profile_id),
                Secret.COLLECTION_DEFAULT,
                label,
                secret,
                None,
            )
        except Exception:
            raise KeyringUnavailable("The keyring is locked or unavailable.") from None
        if not saved:
            raise KeyringUnavailable("The keyring did not store the secret.")

    def clear_secret(self, kind, profile_id):
        if not profile_id:
            return
        try:
            Secret = self._secret()
            Secret.password_clear_sync(
                self._schema(kind),
                self._attributes(profile_id),
                None,
            )
        except Exception:
            raise KeyringUnavailable("The keyring is locked or unavailable.") from None

    def has_password(self, profile_id):
        return self.has_secret(KIND_PASSWORD, profile_id)

    def load_password(self, profile_id):
        return self.load_secret(KIND_PASSWORD, profile_id)

    def store_password(self, profile_id, password):
        self.store_secret(KIND_PASSWORD, profile_id, password)

    def clear_password(self, profile_id):
        self.clear_secret(KIND_PASSWORD, profile_id)

    def has_username(self, profile_id):
        return self.has_secret(KIND_USERNAME, profile_id)

    def load_username(self, profile_id):
        return self.load_secret(KIND_USERNAME, profile_id)

    def store_username(self, profile_id, username):
        self.store_secret(KIND_USERNAME, profile_id, username)

    def clear_username(self, profile_id):
        self.clear_secret(KIND_USERNAME, profile_id)


def use_memory_backend(backend=None):
    """Install an in-memory keyring. Tests must call this before any lookup."""
    global _backend
    _backend = backend if backend is not None else MemoryKeyring()
    return _backend


def use_os_backend():
    global _backend
    _backend = SecretKeyring()
    return _backend


def backend():
    global _backend
    if _backend is None:
        _backend = SecretKeyring()
    return _backend


def has_password(profile_id):
    """Existence check that does not load the secret when the keyring allows it."""
    try:
        return bool(backend().has_password(profile_id))
    except KeyringUnavailable:
        return False


def has_username(profile_id):
    """Existence check that does not load the student ID."""
    try:
        return bool(backend().has_username(profile_id))
    except KeyringUnavailable:
        return False


def has_login(profile_id):
    """True when this profile has a saved username, password, or both."""
    return has_username(profile_id) or has_password(profile_id)


def load_password(profile_id):
    return backend().load_password(profile_id)


def load_username(profile_id):
    return backend().load_username(profile_id)


def store_password(profile_id, password):
    if password is None or password == "":
        raise ValueError("empty password")
    backend().store_password(profile_id, password)


def store_username(profile_id, username):
    if username is None or username == "":
        raise ValueError("empty username")
    backend().store_username(profile_id, username)


def clear_password(profile_id):
    backend().clear_password(profile_id)


def clear_username(profile_id):
    backend().clear_username(profile_id)


def clear_login(profile_id):
    """Remove both login secrets for a profile."""
    clear_username(profile_id)
    clear_password(profile_id)


def needs_shift(character):
    return bool(character) and character in _SHIFT_CHARS


def spoken_feedback(character):
    """Single-character letter or digit name, or None for symbols.

    Never returns the password or a multi-character substring of it.
    """
    if not character or len(character) != 1:
        return None
    if character.isalpha():
        if character.lower() == "z":
            return "zee"
        return character.upper()
    if character.isdigit():
        return character
    return None


class PracticeSession:
    """One practice run. The password stays in this object until drop()."""

    def __init__(self, password, stage=STAGE_FOLLOW, streak=0):
        if not password:
            raise ValueError("practice needs a password")
        self._password = password
        self.stage = stage if stage in (STAGE_FOLLOW, STAGE_HINTS, STAGE_LOGIN) else STAGE_FOLLOW
        self.streak = max(0, int(streak or 0))
        self.successes_at_stage = 0
        self.pos = 0
        self.typed = []
        self.finished = False
        self.failed_round = False
        self.last_wrong = False
        self.best_streak = self.streak

    @property
    def password_loaded(self):
        return self._password is not None

    def drop(self):
        """Forget the secret. Call when practice ends."""
        self._password = None
        self.typed = []
        self.pos = 0
        self.finished = False
        self.failed_round = False
        self.last_wrong = False

    def expected(self):
        if not self._password or self.finished:
            return None
        if self.stage == STAGE_LOGIN:
            if self.pos < len(self._password):
                return self._password[self.pos]
            return None
        if self.pos < len(self._password):
            return self._password[self.pos]
        return None

    def shift_needed(self):
        return needs_shift(self.expected())

    def slots(self):
        """What the child sees: list of (glyph, state).

        follow: every character is visible.
        hints: only the next character is visible; the rest are blanks.
        login: dots, like a real password field.
        """
        if not self._password:
            return []
        length = len(self._password)
        slots = []
        for index in range(length):
            if self.stage == STAGE_LOGIN:
                filled = index < len(self.typed)
                if self.finished and not self.failed_round:
                    state = "done"
                elif index == len(self.typed) and not self.finished:
                    state = "wrong" if self.last_wrong else "current"
                elif filled:
                    state = "done"
                else:
                    state = "todo"
                slots.append(("•", state))
                continue
            typed_here = index < self.pos
            current = index == self.pos and not self.finished
            if self.stage == STAGE_FOLLOW:
                glyph = self._password[index]
            elif typed_here or current or self.finished:
                glyph = self._password[index]
            else:
                glyph = ""
            if self.finished or typed_here:
                state = "done"
            elif current:
                state = "wrong" if self.last_wrong else "current"
            else:
                state = "todo"
            slots.append((glyph, state))
        return slots

    def type_char(self, character):
        """Accept one typed character. Matching is exact, including case."""
        self.last_wrong = False
        if not self._password or self.finished or not character or len(character) != 1:
            return None
        if self.stage == STAGE_LOGIN:
            if len(self.typed) >= len(self._password):
                return None
            self.typed.append(character)
            self.pos = len(self.typed)
            expected = self._password[self.pos - 1]
            prefix_ok = "".join(self.typed) == self._password[: self.pos]
            self.failed_round = not prefix_ok
            if character != expected:
                self.last_wrong = True
                return {"ok": False, "done": False, "speech": None}
            speech = spoken_feedback(character)
            if self.pos == len(self._password):
                return self._finish_round(speech)
            return {"ok": True, "done": False, "speech": speech}

        expected = self._password[self.pos]
        if character != expected:
            self.failed_round = True
            self.last_wrong = True
            self.streak = 0
            return {"ok": False, "done": False, "speech": None}
        self.pos += 1
        speech = spoken_feedback(character)
        if self.pos < len(self._password):
            return {"ok": True, "done": False, "speech": speech}
        return self._finish_round(speech)

    def backspace(self):
        """Login stage only. Removes the last typed character."""
        if self.stage != STAGE_LOGIN or not self._password or self.finished:
            return False
        if not self.typed:
            return False
        self.typed.pop()
        self.pos = len(self.typed)
        self.last_wrong = False
        self.failed_round = "".join(self.typed) != self._password[: self.pos]
        return True

    def submit_login(self):
        """Return key on the login stage. Completes only an exact match."""
        if self.stage != STAGE_LOGIN or not self._password or self.finished:
            return None
        typed = "".join(self.typed)
        if typed == self._password:
            return self._finish_round(None)
        self.failed_round = True
        self.last_wrong = True
        self.streak = 0
        return {"ok": False, "done": False, "speech": None}

    def restart_round(self):
        self.pos = 0
        self.typed = []
        self.finished = False
        self.failed_round = False
        self.last_wrong = False

    def _finish_round(self, speech):
        matched = True
        if self.stage == STAGE_LOGIN:
            matched = "".join(self.typed) == self._password
        self.finished = True
        if not matched:
            self.streak = 0
            self.successes_at_stage = 0
            return {"ok": False, "done": True, "speech": None, "advanced": False}
        if self.failed_round:
            # The child finished, but a miss means this round does not advance.
            self.streak = 0
            self.successes_at_stage = 0
            return {"ok": True, "done": True, "speech": speech, "advanced": False}
        self.streak += 1
        if self.streak > self.best_streak:
            self.best_streak = self.streak
        self.successes_at_stage += 1
        advanced = False
        if self.successes_at_stage >= SUCCESSES_TO_ADVANCE and self.stage < STAGE_MAX:
            self.stage += 1
            self.successes_at_stage = 0
            advanced = True
        return {"ok": True, "done": True, "speech": speech, "advanced": advanced}

    def progress(self, prefix="password"):
        """Non-secret progress safe to store on the profile."""
        return {
            f"{prefix}_stage": self.stage,
            f"{prefix}_streak": self.streak,
            f"{prefix}_best": self.best_streak,
        }


class LoginPractice:
    """Username first, then password, like a real login.

    Each saved secret keeps its own stage and streak. A missing secret is
    skipped, so practice can be username-only or password-only.
    """

    def __init__(
        self,
        username="",
        password="",
        username_stage=STAGE_FOLLOW,
        username_streak=0,
        password_stage=STAGE_FOLLOW,
        password_streak=0,
    ):
        if not username and not password:
            raise ValueError("practice needs a username or a password")
        self.username_session = (
            PracticeSession(username, stage=username_stage, streak=username_streak)
            if username
            else None
        )
        self.password_session = (
            PracticeSession(password, stage=password_stage, streak=password_streak)
            if password
            else None
        )
        self.step = "username" if self.username_session else "password"
        self.username_clean = True
        self.password_clean = True

    @property
    def current(self):
        if self.step == "username":
            return self.username_session
        return self.password_session

    @property
    def password_loaded(self):
        loaded = False
        if self.username_session is not None and self.username_session.password_loaded:
            loaded = True
        if self.password_session is not None and self.password_session.password_loaded:
            loaded = True
        return loaded

    @property
    def stage(self):
        return self.current.stage

    @property
    def pos(self):
        return self.current.pos

    @property
    def finished(self):
        return self.current.finished and not self._more_after_current()

    @property
    def failed_round(self):
        # A finished login fails if either field had a miss, even when the
        # password itself was typed cleanly after a wrong student ID.
        if self.finished:
            return not (self.username_clean and self.password_clean)
        return self.current.failed_round

    def _more_after_current(self):
        return self.step == "username" and self.password_session is not None

    def prompt(self):
        if self.step == "username":
            return "Type your student ID"
        return "Type your password"

    def expected(self):
        return self.current.expected()

    def slots(self):
        return self.current.slots()

    def shift_needed(self):
        return self.current.shift_needed()

    def drop(self):
        if self.username_session is not None:
            self.username_session.drop()
        if self.password_session is not None:
            self.password_session.drop()
        self.step = "username" if self.username_session else "password"

    def type_char(self, character):
        result = self.current.type_char(character)
        return self._after_field(result)

    def backspace(self):
        return self.current.backspace()

    def submit_login(self):
        result = self.current.submit_login()
        return self._after_field(result)

    def restart_round(self):
        if self.username_session is not None:
            self.username_session.restart_round()
        if self.password_session is not None:
            self.password_session.restart_round()
        self.step = "username" if self.username_session else "password"
        self.username_clean = True
        self.password_clean = True

    def _after_field(self, result):
        if result is None or not result.get("done"):
            return result
        clean = bool(result.get("ok")) and not self.current.failed_round
        if self.step == "username":
            self.username_clean = clean
            if self.password_session is not None:
                self.step = "password"
                self.password_session.restart_round()
                moved = dict(result)
                moved["done"] = False
                moved["next"] = "password"
                return moved
        else:
            self.password_clean = clean
        finished = dict(result)
        finished["done"] = True
        finished["ok"] = self.username_clean and self.password_clean
        return finished

    def progress(self):
        """Non-secret progress for whichever secrets this run practiced."""
        saved = {}
        if self.username_session is not None:
            saved.update(self.username_session.progress("username"))
        if self.password_session is not None:
            saved.update(self.password_session.progress("password"))
        return saved


def password_char_from_keyval(keyval, unicode_value):
    """Turn a GDK unicode value into one password character, keeping case."""
    if not unicode_value:
        return None
    if unicode_value < 32 or unicode_value == 127:
        return None
    try:
        character = chr(unicode_value)
    except ValueError:
        return None
    if not character.isprintable():
        return None
    return character


