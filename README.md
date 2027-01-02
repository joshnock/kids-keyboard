# Kids Keyboard

<!-- PLACEHOLDER: docs/kids-keyboard-demo.gif has not been captured yet. Record the running app (Infant mode key smash, then a Toddler word) on the Linux/Wayland desktop and save it at that path. -->
![Kids Keyboard demo: a child smashes keys and hears each letter spoken, then types a toddler word letter by letter](docs/kids-keyboard-demo.gif)

**Kids Keyboard turns a keyboard into a talking alphabet for babies and toddlers.** It is a fullscreen Linux typing toy, written in Python with GTK 4, where every key press is answered with a spoken letter or number in a friendly AI-generated voice from the xAI Grok text-to-speech (Voice) API.

- **Infant mode:** smash any key and a big on-screen key shows the letter or number and says it aloud.
- **Toddler mode:** one short word at a time (`cat`, `sun`, `fish`…). The app says the word, shows a friendly picture of it, then waits for each letter in order and speaks it as the child types. Hold Space for a picture-keyboard hint.
- **Arcade:** a gallery of letter games. In **Letter Invaders**, falling letters get faster one level at a time as the child types clean runs. In **Whack-a-Mole**, moles pop up wearing a big letter on their t-shirt. In **Balloon Pop**, letter balloons float up and a typed letter pops its balloon. In **Letter Fishing**, a word picture is shown and the child catches the fish wearing that word's first letter. In **Frog Hop**, the frog crosses letter lily pads. In **Copy the Tune**, the child watches a short letter tune and types it back. In **Word Rockets**, falling Wordsmith words are typed to launch a rocket.
- **Child-proof:** the window is the whole screen, there is no settings button, and desktop shortcuts are inhibited. Parents get in or out with a four-key chord.
- **Login practice:** after a parent saves a student ID, a password, or both in Settings, the child can open Login on the home screen. Practice types the username first, then the password. Early rounds show the characters; later rounds hide them, then use dots like a login.
- **Many voices:** 28 Grok voices, 10 picked at random per launch. Clips are cached on disk, so the API is only called for sounds not heard before.

Voice needs an xAI API key for new Grok clips. See [Add your Grok API key](#add-your-grok-api-key). Without one, Infant mode uses the espeak-ng robot voice. A toddler word still starts: a cached Grok clip plays when one exists, and otherwise espeak-ng, espeak, or macOS say speaks it.

The application id is `kids.typing`, so the saved key and the voice cache keep their places. On Omarchy it is installed as **Kids Keyboard** and shows up in the menu.

## Add your Grok API key

The app calls `https://api.x.ai/v1/tts` with an xAI API key. Provide it any one of these ways.

1. **Get a key.** Sign in at [console.x.ai](https://console.x.ai), make sure your team has credits or billing, and create an API key under **API Keys**. Copy it when shown.
2. **Give it to the app** (pick one):
   - **Settings screen (recommended).** Hold Shift, Ctrl, Command, Return in order, then release within two seconds to open settings. Space types normally in the settings fields. Paste the key into the hidden field and save. It is stored in your login keyring (schema `kids.typing.XaiApiKey`). Saving an empty field removes it.
   - **Environment variable.** Start the app with `XAI_API_KEY` set:
     ```bash
     export XAI_API_KEY="your-key-here"
     python3 kids_typing.py
     ```
   - **`~/.bashrc`.** Add a line `XAI_API_KEY=your-key-here` (`export` is optional). It is read directly, which helps when the app is launched from a menu rather than a shell.
3. **Precedence.** At run time the app uses the keyring key first, then `XAI_API_KEY`, then `~/.bashrc`. Settings pre-fills from the environment, then `.bashrc`, then the keyring.

> **Warning:** the key is a secret that spends your money. Never commit it to git, paste it into issues, or put it in a file inside this repository. If it leaks, revoke it in the xAI console and create a new one.

Already-cached clips play without a key. See [The voice key](#the-voice-key) for billing-limit behavior.

## A session

```mermaid
flowchart TD
  open[Open Kids Keyboard] --> load[Decode saved letter and number voices]
  load --> home[Home: Infant or Toddler]
  home --> infant[Smash a key and hear it]
  home --> word[A word appears]
  word --> ready[Wait until that voice is in memory]
  ready --> listen[The app says the word]
  listen --> turn[Type the coral letter]
  turn --> more{More letters?}
  more -->|Yes| turn
  more -->|No| next[Yes, then the next word]
```

### Opening

The first screen is black. A coral keycap and the words **Kids Keyboard** are the large part. Under them, smaller gray type says **Grok Voice** and “Loading Grok generated voice files.” A white bar moves while saved letter and number clips are decoded into memory.

Keys do not skip this page. The parent chord still works, and a finished load does not cover settings if a parent already opened them.

Each launch also picks one slogan for the home screen:

- Just your type of fun.
- The keys to the alphabet.
- Every letter counts.
- Mind your Ps and Qs.
- All the write keys.
- A capital idea.
- Caps off to you.
- From A to Z, key by key.

### Infant mode

One big key. Any letter or number the child hits is shown on that key, and the app says it.

The name under the key is the teaching word: “ay”, “bee”, “zee”, “zero”. The voice says the letter itself. **A** is the letter A, not the word “ay”. **Z** is sent to the voice as “zee”, because the voice would otherwise say “zed”. Numbers are spoken as the digits `0` through `9`.

If a Grok clip for that letter is missing, infant mode falls back to espeak-ng, the robot voice. Fast key smashes overlap, so a run of letters is still heard instead of each one cutting off the last.

**Modes** in the corner returns home.

### Toddler mode

The lesson is one word at a time, drawn from forty short words. A new profile starts on Wordsmith Level 1, Apprentice. The first Toddler visit welcomes them: **Welcome, Apprentice Wordsmith! Let's learn your first words: cat, dog, sun.** The first word waits until that welcome has been spoken. Words the child finds hard come back more often, and a known word still shows up now and then. Each level adds a few new words, easiest first. When most of the current words are known, the next level unlocks and the app says **Wordsmith Level 4! New words unlocked!** A new rank gets a bigger line, such as **You're a Journeyman Wordsmith!** Letter case still follows Beginner, Medium, and Advanced.

`cat` `dog` `sun` `mom` `dad` `bus` `hat` `pig` `cup` `red` `bed` `box` `fox` `hen` `jam` `kid` `log` `map` `nut` `pen` `rat` `top` `cow` `bee` `egg` `ball` `duck` `fish` `frog` `milk` `book` `star` `tree` `bird` `cake` `door` `hand` `home` `moon` `shoe`

Each word appears with a **friendly picture** beside the letters: a cat beside `cat`, a sun beside `sun`. The pictures are kid-themed 280×280 pixel icons with cheerful colors and chunky outlines. They stay visible during the whole word (Listen, Your turn, and Yes!) and change with each new word.

The app picks **one voice for that word** and asks it for:

- the word itself
- each letter in it (Z as “zee”)
- the finished line, such as `T, cat`

While those clips are still loading, the letters look dim and a warm bar sits under the word. Typing, Space, and Escape do nothing. The parent chord still works. The wait is only a few seconds. If the voice API fails, a cached clip of the word in another voice plays. If no voice has it cached, espeak-ng, espeak, or macOS say speaks it, and if none of those is installed the word is shown in silence.

When the clips are ready, the app says the word. The prompt says **Listen**, and keys pressed during that announcement are ignored, including a key that is still held when the announcement ends.

Then the prompt says **Your turn**.

- The next letter is a coral key.
- Letters already typed are green.
- Letters still to come are white.
- Only the next letter counts. A wrong key is ignored.
- Each correct letter is spoken in the **same voice** that said the word. Those letter sounds may overlap.

The last letter plays the finished line (`T, cat`, with a comma, so it does not sound like “a cat”). The prompt says **Yes!** About a second and a half later the next word appears, and the clips for the finished word are dropped from memory. The files on disk stay.

**Modes** returns home and drops that word’s decoded clips too.

#### Space

A press of Space, when it is the child’s turn, picks a new voice and says the word on the screen again. Typed letters after that use the new voice. The loading bar does **not** appear for a replay. The app still waits until the new voice is in memory before it speaks, and typing stays locked until that replay finishes.

Letting go of Space does not say the word a second time.

Space does none of this while a word is already being spoken, or while the first-load bar is already on screen.

#### The hint

Hold Space for one second. A quiet laptop keyboard appears under the word.

- Letters and numbers are labeled.
- Shift, Return, the space bar, punctuation, and the other keys are blank shapes, so the picture still reads as a whole keyboard.
- The key the child should press next is the same solid coral key as the letter in the word.
- Every other key is faint.

Releasing Space hides the hint. If the child types the correct letter while Space is still held, the coral key moves to the next letter. When the word is finished, the hint goes away.

### Arcade mode

The home screen shows Infant, Toddler, and Arcade. Toddler holds the difficulty tiles. **Login** appears under Arcade after a parent saves a student ID or a password. **Arcade** opens a gallery of game tiles.

- **One highlight.** Exactly one tile is lit with a thick gold border, a glow, and a small grow. Hovering with the mouse and the arrow keys move that same highlight, so two tiles are never lit at once.
- **Starting a game.** One click on a tile starts it. Enter or Space starts the lit tile.
- **Leaving a game.** Escape or the **Arcade** button goes back to the gallery.

The profile difficulty (Beginner, Medium, Advanced) sets the letter case in both games: capitals, lowercase, or a mix. You type either case.

#### Letter Invaders

Letters fall from the top of a starry sky toward a radar station. Typing a letter blasts the lowest matching one. A radar beam sweeps the sky and makes letters glow as it passes over them.

The game has six **levels**. Each level is a pace, measured in letters per second:

| Level | Letters per second | One new letter every | Seconds to fall |
| --- | --- | --- | --- |
| 1 | 0.2 | 5 s | 14 |
| 2 | 0.33 | 3 s | 12 |
| 3 | 0.5 | 2 s | 10 |
| 4 | 0.75 | 1.3 s | 8.5 |
| 5 | 1.0 | 1 s | 7 |
| 6 | 1.5 | 0.67 s | 6 |

- **Starting level.** It comes from the profile difficulty: Beginner starts on level 1, Medium on level 3, and Advanced on level 4.
- **Going up a level.** Type **10 letters in a row with no mistakes**. A row of ten stars at the top of the screen fills in as the child types. When it's full, **LEVEL UP!** appears with a ring of stars and a pew-boom sound, and the next level starts.
- **Mistakes.** A wrong key is a mistake, but only while there is a letter in the sky to type. A letter that reaches the ground is also a mistake. A mistake empties the stars and the run starts over.
- **No going down.** A mistake never drops a level. Small children get frustrated when the game gets easier because of them, so the game only ever goes up. On level 6 the stars keep filling, but there is no level 7.

**Voice.** The letters are spoken in the same Grok voices as Infant mode, through the same cache.

- When a letter is blasted, its name is spoken ("B!").
- On levels 1 to 3 (half a letter per second or slower), each new letter is also named as it appears. That helps a three-year-old find it. On faster levels this stays quiet, so voices don't pile up.
- A to Z clips are fetched and decoded in the background. That starts at launch and again when the game opens, and play never waits for it.
- Without a key, or while the API is out of credits, play continues. A Grok clip of that letter in any other voice plays if one is cached. If none is, espeak-ng, espeak, or macOS say speaks it. If none of those are installed, the letter is silent. After an API failure, downloads pause for 8 minutes, exactly as in Toddler mode.

#### Whack-a-Mole

Eight holes sit in a sunny garden, two rows of four. Moles pop up wearing t-shirts, and each shirt has a big letter on it. Type the letter to bonk that mole: stars burst over its head and it drops back into its hole.

- **No fail state.** A mole nobody types just ducks home. A wrong key does nothing.
- **Pace.** It follows the profile difficulty. On Beginner, one mole is up at a time, a new one comes every 2.6 s, and each stays about 4 s. On Medium, up to two moles are up and each stays 2.6 s. On Advanced, up to three are up and each stays 1.8 s.
- **Variety.** Every pop gets a random shirt colour, and every game gets a random garden background: day, veggie patch, or evening meadow.
- **Art.** The art lives in `assets/arcade/whack-a-mole/` (moles, holes, dirt puffs, bonk stars, backgrounds). If a file is missing, the game draws a simple Cairo placeholder instead.

#### Balloon Pop

Letter balloons float up from the bottom. Type a letter to pop its balloon with a burst and a sound. A balloon can be popped once it has come on screen, and not after it has left. There is no fail state: a balloon that floats off the top just leaves. A wrong key does nothing.

- **Pace.** Beginner keeps a few slow balloons on screen. Medium and Advanced send more balloons, a little faster.
- **Art.** Files in `assets/arcade/balloon_pop/` are used when present. Missing files fall back to drawn balloons.

#### Letter Fishing

A word picture from the profile's theme is shown. Three or four fish swim by, each wearing a letter. Type the picture word's first letter to catch the right fish. The game says the catch, such as "F is for fish!" The next picture waits until that phrase has finished. A wrong letter makes the fish wiggle. There is no penalty.

- **Words.** The picture comes from the profile's unlocked Wordsmith words when any are unlocked.
- **Art.** Files in `assets/arcade/letter_fishing/` are used when present. Missing files fall back to a drawn pond, picture, and fish.

#### Frog Hop

A frog waits on the near bank. Rows of lily pads lie ahead, and each row has two or three pads with letters. Type a letter on the next row to hop there. A wrong letter makes a small splash and the frog stays put. Reaching the far bank celebrates and starts a new pond.

- **Art.** Files in `assets/arcade/frog_hop/` are used when present. Missing files fall back to a drawn pond, pads, and frog.

#### Copy the Tune

Big home-row letter keys light up and play a short sequence, starting at two letters. Each letter is spoken in order, and the next flash waits until that letter has been said. Type the sequence back. Each success adds one more letter. A mistake replays the same sequence.

- **Art.** Files in `assets/arcade/copy_the_tune/` are used when present. Missing files fall back to drawn keys.

#### Word Rockets

Words from the profile's unlocked Wordsmith words fall slowly. Type a word to fire a rocket that intercepts it. The letters already typed stay marked on that word. A word that reaches the ground is a gentle miss, and the game keeps going. Clean runs raise the level, and later levels fall a little faster, the same way Letter Invaders steps up.

- **Art.** Files in `assets/arcade/word_rockets/` are used when present. Missing files fall back to drawn words and a rocket.

## Parents

There is no settings button. The way out is the same chord that opens settings.

Hold these keys in order, and do not let go of a key once it is down:

1. Shift
2. Ctrl
3. Command (the Super key)
4. Return

When the fourth key goes down, a ring in the corner starts filling clockwise.

- Let go, and settings opens.
- Keep holding all four for two seconds, and the app quits.

The corner line reads `Shift + Ctrl + Command + Return, hold 2 seconds`. While the ring is filling it also says to release for settings or keep holding to exit. Space is not part of the chord. In Settings it types into the text fields, including the practice password.

Escape, or **Home**, leaves settings. On the black loading page, Escape does not leave. The chord still does.

### The voice key

Toddler speech and the Grok letter clips come from the xAI text-to-speech API. One key is enough.

Settings asks for that key and stores it in the login keyring, under the schema `kids.typing.XaiApiKey`. The field is hidden as a password. Saving an empty field clears the saved key.

When settings opens, it fills the box from the first place it finds a key:

1. `XAI_API_KEY` in the process environment
2. an `XAI_API_KEY=` line in `~/.bashrc` (it does not need to be exported)
3. the key already in the keyring

The running app looks in the other order: keyring, then the environment, then `~/.bashrc`. A key typed into settings is what the app uses after you save it. Playing clips that are already on disk does not need the key.

The key is billed on the xAI team that created it. A spending limit, a rejected key, a rate limit, or a network failure pauses new downloads for about 8 minutes and says so once. Saving a key in Settings clears that pause immediately. A toddler word whose voice is not cached plays a saved clip in another voice from this session, or any cached voice. If nothing is cached, espeak-ng (or espeak, or macOS say) speaks it. The loading bar does not stay up: after a few seconds the word is shown either way.

### Practice login

Settings has two tabs. **Profiles** holds the profile list and its actions. **Settings** holds the xAI API key, **Practice username**, and **Practice password**. Each tab scrolls when the window is short. The username is the student ID. Both fields are masked. **Save username** stores the student ID in the login keyring (schema `kids.typing.PracticeUsername`, scoped by profile). **Save password** stores the password under its own entry (schema `kids.typing.PracticePassword`). **Delete username** and **Delete password** remove only that secret. Neither secret is written to `profiles.json` or shown again in Settings. If the keyring is locked or missing, Settings says so and does not keep either secret in a file, environment variable, or config. A password saved before username practice still works.

The home screen shows **Login** only for a profile that already has a saved username, a saved password, or both. Practice loads those secrets from the keyring, then forgets them when the child leaves. If both are saved, the child types the student ID and then the password. If only one is saved, practice asks for that one. The screen says **Type your student ID** or **Type your password**. Matching is exact, including capital letters, digits, and symbols. Pressing Ctrl says the next character when that character is a letter or digit. Holding Ctrl shows a keyboard hint with the next key highlighted, and with Shift highlighted too when the character needs it. Releasing Ctrl hides the hint. Ctrl itself is not typed. The parent chord still works and does not open the hint. Each secret has its own stage: the first rounds show the characters, then fewer characters stay visible, then the screen uses dots. The last stage accepts Backspace. Replacing the username resets only the username stage. Replacing the password resets only the password stage. Progress saved on the profile is only those stages and streaks. Deleting a profile removes both secrets.

## How the sound works

Speech is requested from `https://api.x.ai/v1/tts` and saved as mp3 under:

`~/.local/share/kids-typing/voices/<voice>/<phrase>-<hash>.mp3`

Those files are a cache on the machine that generated them. They are not part of this repository.

There are 28 Grok voices. Each launch picks 10 at random and decodes their saved letter and number clips before the home screen appears. Set `KIDS_TYPING_VOICE` to one voice id, such as `eve`, to use only that voice. The default voice, when a single name is needed, is `eve`.

Toddler words are not part of that startup set. A word is fetched for the one voice chosen for it, when the child reaches that word.

Playback does not start a new player per key. ffmpeg turns a clip into mono 48 kHz PCM, and one PipeWire stream (`pw-cat`) plays a mix. A second letter does not quiet the first. The mix stays only a few dozen milliseconds ahead of the speakers, so a fast smash is heard quickly and does not burst out later as a pile of delayed audio.

The screen does not sleep while the window is open, and keyboard shortcuts are inhibited so a child’s typing is not also a desktop shortcut.

## Run it

On Omarchy, install the pieces the app shells out to and imports:

```bash
sudo pacman -S python python-gobject python-cairo gtk4 ffmpeg espeak-ng pipewire libsecret
```

From this directory:

```bash
python3 kids_typing.py
```

This computer already has a menu launcher. `~/.local/bin/kids-typing` runs the app, and `~/.local/share/applications/kids-typing.desktop` names it Kids Keyboard. The icon is `kids-typing`.

From a fresh clone, `packaging/kids-typing` launches `kids_typing.py` in the repository root. The desktop entry in `packaging/kids-typing.desktop` calls a `kids-typing` command on `PATH`. Point that command at `python3 /path/to/kids_typing.py`. Install the icon with:

```bash
install -Dm644 icons/hicolor/scalable/apps/kids-typing.svg \
  ~/.local/share/icons/hicolor/scalable/apps/kids-typing.svg
gtk4-update-icon-cache -f ~/.local/share/icons/hicolor
```

## The code

| File | What it does |
| --- | --- |
| `kids_typing.py` | The window: modes, the loading page, toddler keys, the hint keyboard, and key handling |
| `kids_logic.py` | The word list, what text a letter should speak, and the parent chord |
| `kids_practice.py` | Wordsmith levels, rank nicknames, and the spaced practice that picks the next word |
| `kids_voice.py` | The voice roster, the xAI download, the mp3 cache, and the keyring |
| `kids_mix.py` | Decode, mix, and the one playback stream. Also the rule that a toddler word is not spoken until every required clip is in memory |
| `kids_ring.py` | The donut that fills while the exit chord is held |
| `kids_arcade.py` | Arcade game logic without GTK: the gallery list and the arcade games through Word Rockets |
| `kids_profiles.py` | Profiles, themes, the saved difficulty, and each profile's Wordsmith level |
| `kids_password.py` | Keyring storage and the username and password practice lesson |
| `test_kids_*.py` | Tests for those pieces |

Tests that do not take over the screen:

```bash
python3 test_kids_logic.py
python3 test_kids_mix.py
python3 test_kids_voice.py
python3 test_kids_ring.py
python3 test_kids_profiles.py
python3 test_kids_password.py
python3 test_hint_keyboard.py
python3 test_arcade_voice.py
python3 -m unittest test_kids_arcade
python3 test_kids_window.py --toddler
python3 test_kids_window.py --settings
python3 test_kids_window.py --password
python3 test_kids_window.py --focus
python3 test_kids_window.py --arcade
python3 test_kids_window.py --arcade-gallery
python3 test_kids_window.py --whack
python3 test_kids_window.py --balloon
python3 test_kids_window.py --fishing
python3 test_kids_window.py --frog
python3 test_kids_window.py --tune
python3 test_kids_window.py --rockets
KIDS_SHOT_DIR=/tmp/shots python3 test_kids_window.py --arcade-screenshots
```

`python3 test_kids_window.py` with no flag presents the real window, exercises both modes, and closes itself. `--loading` checks the startup page. The snapshot it takes depends on the GTK renderer and can come back empty on this compositor, so it is a poor pass/fail gate. `--focus` is a regression test that verifies keys from unfocused windows are ignored.

**CI:** GitHub Actions runs the safe test suite on every push and pull request. Tests stub the network; CI never calls the xAI API.

## Profiles and Themes

Each child can have their own profile with a preferred theme and practice stats. Profiles are stored locally in `$XDG_DATA_HOME/kids-typing/profiles.json`.

### Theme Picker

On first launch, or when a profile has no theme chosen, the app shows a theme picker with four styles:

- **simple**: clean, friendly icons (the original style)
- **80s**: retro neon aesthetic with outrun vibes
- **90s**: bold, colorful 90s cartoon style
- **pixel**: 8-bit pixel art

The picker is toddler-safe: arrow keys or any letter moves the highlight, Space or Return picks, clicks work, and there is no way out to the desktop. Parents can change a profile's theme later in Settings.

### Profile Management

Behind the parent chord (Shift + Ctrl + Command + Return), the **Profiles** tab has:

- Switch between profiles
- Create new profiles with custom names
- Rename existing profiles
- Delete profiles (the last profile cannot be deleted)
- Each profile shows its Wordsmith level and rank, such as Wordsmith Level 1, Apprentice.
- Reset stats for one profile, after a confirmation. This clears stars, word practice, the Wordsmith level, the Apprentice welcome, and login practice progress. The name, theme, difficulty, student ID, and password stay.
- Change the active profile's theme

### Gamification

Toddler mode tracks each completed word and shows a small star count in the corner. Every 10 words, a brief celebration appears (🎉 Amazing! 🎉). Unlocking a Wordsmith level shows **Wordsmith Level N! New words unlocked!** A new rank shows **You're a Journeyman Wordsmith!** or **You're an Apprentice Wordsmith!** Mistakes and slow typing are not shown as a score. They only bring that word back sooner.

## Later

**A progress report, kept on this computer.** The app can expand stats into a parent-facing report showing which letters stick, word completion times, and practice history. That report does not need an account in the cloud.

## License

A license has not been chosen yet. Until one is added, this code is not offered for reuse.
