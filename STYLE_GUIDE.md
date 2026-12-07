# Kids Keyboard: word pictures style guide

One picture per Toddler word, shown beside the huge keycap letters. The app's look is
*fun and clean, one quiet room, one huge piece of type, one accent*. The pictures follow
that: flat, friendly, chunky, one centred subject, and never competing with the coral letter.

## Look

- Flat fills only. No gradients, shadows, textures or 3D.
- Every outline is **ink `#2C2416`, 16 px at 512**, with round caps and round joins.
  Capsules that are built from an ink under-stroke plus a colour stroke (sun rays, arms,
  cup handle, rat tail) still show a 16 px ink outline.
- Small marks inside a picture that are not outlines (a smile, whiskers, a palm crease) use 16 px ink too.
  Only soft non-ink tints (the pale page lines in `book`, highlights) are thinner.
- **No text, letters or numbers** anywhere in a picture.
- Background is transparent. The app paper is `#FFF6EA`, so near-white fills are only used
  *inside* an ink outline (milk carton, egg, eye whites, highlights).

## Canvas and sizing

- Canvas 512 x 512. Safe padding at least **40 px** on every side.
- One centred subject, front view or side view, with a big clear silhouette.
- Subjects are sized to feel similar: most fill roughly 380–450 px on their long side.
  Long, low objects (log, shoe, bed, hat) are made chunky rather than stretched.
- Animals and characters get two dot eyes and a small smile. The moon and sun/star are
  friendly too. Plain objects (cup, door, box…) have no face.

## Palette

App palette (from the Kids Keyboard GTK CSS and menu icon):

| name | hex | use in pictures |
|---|---|---|
| paper | `#FFF6EA` | app background only, never a fill |
| ink | `#2C2416` | every outline, eyes, details |
| secondary | `#8A7260` | reserved (not used) |
| coral | `#F05A28` | current-letter accent: **never used in pictures** |
| lip | `#C2410C` | reserved (not used), too close to coral |
| success green | `#1F8A4C` | reserved (not used) |
| upcoming lip | `#E4D3C4` | pale warm beige for small inner parts (log rings, door panels, map paper) |

Extra cheerful palette shared by the whole set:

| name | hex |
|---|---|
| sunny yellow | `#F9C74F` |
| sky blue | `#79C2EA` |
| leaf green | `#7DBE5A` |
| pink | `#F4A3B5` |
| warm brown | `#A9713F` |
| grey | `#B4B8C0` |
| red | `#D7263D` (a clear red, not coral) |
| white | `#FFFFFF` (only inside an outline) |

Colour is not used to carry meaning except for `red`, which is a big red apple in `#D7263D`.
The house roof in `home` and the jam jar are also red because that is how children know them.

## Figures

- `mom`, `dad`, `kid`, `hand`: round heads, dot eyes, small smile, no realistic features,
  one shared skin colour (sunny yellow) so no figure suggests a particular person.
- All three figures share one body (same head size and outline weight).
  - **mom**: long brown hair falling past the shoulders, pink dress.
  - **dad**: short brown hair, sky-blue shirt, brown trousers.
  - **kid**: hair tuft, green T-shirt, little blue shorts. Drawn at **72% of the adult
    dimensions**, feet on the same baseline, so it reads as a child. The ink outline stays
    16 px (the figure is built smaller, not scaled as a group).
- `hand`: open palm, four fingers and a thumb, drawn as overlapping rounded shapes so only the
  outer contour is outlined.

## Word choices

| word | picture |
|---|---|
| red | big red apple with a leaf |
| nut | acorn |
| pen | chunky retractable pen with clip and click button, tilted |
| top | spinning top with handle and stripes |
| jam | jar with yellow lid and a strawberry on the label (no text) |
| map | folded three-panel map, dotted path and a red X |
| milk | milk carton with a droplet |
| book | open book |
| home | house with red roof |

## Adding a new word

1. Add a function in `tools/pictures.py` decorated with `@picture("<word>")` that returns SVG
   shapes built with the helpers in `tools/draw.py` (`circle`, `ellipse`, `rect`, `path`,
   `line`, `dot`, `smile`, `face`). Use colours from `tools/palette.py` only.
2. Add the word to `WORDS` in `tools/build.py`.
3. Keep the subject inside x/y 48–464 (40 px padding including the stroke), centred, one
   subject, 16 px ink outline, no text. `tools/build.py` fails if any side is under 40 px.
4. Where shapes overlap and should share one outer outline (hand, sun rays, arms), draw the
   ink version first with stroke width `fill + 32`, then the colour on top.
5. Run the build, look at `contact_sheet.png`, and check the padding column.

## Render

```bash
cd /workspace/kids-keyboard-art
python3 tools/build.py            # simple set + all four themes, contact sheets, every check
python3 tools/build.py --check    # checks only
python3 tools/themes.py --dump fox   # print a 48x48 pixel sprite as text (for hand fixes)
```

Needs Python 3 with `cairosvg`, `Pillow` and `numpy`. About 15 s.
The build exits 1 if any check fails. Per theme it confirms every PNG is 512 or 256 square,
RGBA, with transparent corners, at least 40 px padding on every side, coral (#F05A28 within
RGB distance 60) under 2 % of opaque pixels, and reports the share of fully opaque pixels that
are not exact palette colours (anti-aliasing shows up there as a few percent). For pixel it
also audits every pixel against the 16-colour palette, alpha 0/255 only, and that the 512 and
256 are exact nearest-neighbour 10x and 5x copies of the 48x48 native sprite.

## Themes

Four themes share the same 40 words. They differ in more than colour: simple and pixel come from
the simple geometry, but **80s and 90s are drawn from scratch** with their own character style.
No simple shapes or body builders are reused there. Each word must still be instantly
recognisable to a 2–4 year old, and the four versions of one word should look like four
different artists drew it.

```
themes/<theme>/words/<word>.png        512x512 RGBA, transparent
themes/<theme>/words@256/<word>.png    256x256 RGBA
themes/<theme>/contact_sheet.png       all 40 on #FFF6EA, labelled
themes/<theme>/sample.png              the theme's cat, byte-identical to words/cat.png
themes/picker_preview.png              the four samples side by side on #FFF6EA, labelled
themes/80s/svg/, themes/90s/svg/       generated SVG sources
themes/pixel/words@native/<word>.png   48x48 native sprites
```

| theme  | drawn by                         | notes                                            |
|--------|----------------------------------|--------------------------------------------------|
| simple | `tools/pictures.py`              | the house style; source of the top-level set     |
| 80s    | `tools/theme_80s.py` (40 funcs)  | from scratch; finishing helpers in `retro.py`    |
| 90s    | `tools/theme_90s.py` (40 funcs)  | from scratch; finishing helpers in `retro.py`    |
| pixel  | `tools/themes.py` + `pixel_fixes.py` | voted from simple, then hand-cleaned         |

`tools/retro.py` now holds only shared finishing helpers: die-cut `grow`, `autofit`, the 80s
sunset badge, gloss streaks, glints, Memphis bits, the 90s burst and splat backings, and backing
colour choice. It has no subject drawings.

`themes/simple/` and the top-level `words/`, `words@256/`, `svg/` and `contact_sheet.png` are
the same simple set. The top level stays as the legacy path. Edit pictures in code; never edit
theme PNGs by hand.

Rules for every theme:
- one clear subject with a big silhouette;
- no text or letters, including no "Z"s, no X-shaped laces and no letter-like marks (the map's treasure cross is the only cross);
- at least 40 px padding at 512;
- transparent outside the art (backings are badges, never full backgrounds);
- 'red' reads as red;
- figures friendly and non-specific;
- coral #F05A28 under 2 % of any picture (the build fails above that).

### simple

The house style described above:
- flat chunky shapes;
- a 16 px ink #2C2416 outline;
- the app palette plus the extra palette.

Round 2 fixed mom's eye band in `pictures.py`: the bangs fill now ends on the fringe curve
(`…L342 158 L336 158 C286 110 226 146 176 158 Z`) instead of running flat behind the eyes. The
top-level set was rebuilt to match.

### 80s: "sticker-sheet toy commercial" (character bible)

- **Feel:** a sticker sheet from a 1986 toy commercial. Tall, glossy, chrome-ish, built from
  geometric primitives: polygons, capsules, stars, zig-zags and lightning bolts. Corners are
  hard and the edges straight. Animals are angular: the cat has a hexagon head, triangle ears and
  lightning-bolt whiskers; the fox is a stack of triangles; the duck and the bird are faceted.
- **Faces:** capsule eyes (a white capsule and a navy capsule pupil, with a four-point star
  glint) and a toothy open grin (a dark D mouth, a white upper-teeth band and a pink tongue).
  Some cool characters (the sun, the star) wear shutter shades. Half-lidded eyes were tried and
  dropped because they read as grumpy to small kids.
- **Figures:** mom, dad and kid wear sweatbands, big hair (mom), a flat-top and shutter shades
  (dad), or a cap (kid). They have blocky bodies and capsule limbs, and stay friendly and
  non-specific.
- **Fills:** two-stop linear gradients, light top-left to dark bottom-right.
  - Codes: Y #FFF27A→#FFA21F, A #FFC14D→#FF9A1F, C #7DF9FF→#2D6BFF, P #FF8AD8→#B23BF0,
    G #A6FFB0→#12B5A0, R #FF4D6D→#C4002F (the apple for 'red'), B #CD9A74→#74412B,
    D #9A6A4F→#4F2A1A, L #FFFFFF→#C9BEFF, S #E6E0FF→#8F84DE.
  - K is chrome: #FFFFFF / #C8CEF0, then a hard stop at 0.48–0.52 into #6E6FB0 / #B8BEE8.
  - The biggest gradient shape gets a hard white gloss streak and a dot, clipped inside it.
- **Outline:** navy #1B1446, about 14 px.
- **Finishing (in order):**
  1. The subject gets a navy grow (20) and a white die-cut grow (15).
  2. It sits on a badge: a striped sunset disc (#FFE45C → #FF5FA8 → #8A3FE8) over a navy
     perspective floor #2A0E61 with a cyan #22D3EE grid and a pink horizon line.
  3. The whole sticker gets an outer navy (13) and white (9) die-cut border.
  4. One or two star glints, then up to three small Memphis bits (triangle, dot or cyan
     zig-zag) placed in free space.
- **Do:** stay angular; put the gloss on the main shape; keep the subject big over the badge.
- **Don't:** rubbery curves, wobbly lines, soft blurs, a background beyond the badge, or letters.

### 90s: "Saturday-morning rubber-hose cartoon" (character bible)

- **Feel:** a cartoon title card. Squat, bouncy squash-and-stretch blobs with oversized heads,
  drawn from seeded lumpy blobs and ellipses, with no straight edges.
  - Critters are full-body with big heads, noodle limbs and white rubber-hose gloves and shoes.
  - Objects get character too: the hat is a propeller beanie; the apple for 'red' is a cartoon
    apple with a face; the tree has an S-bend noodle trunk and a face in its canopy; the moon
    wears a nightcap; the cake drips; the house leans.
- **Faces:** huge eyes (a white, a big pupil looking the same way, a shine dot), big open
  mouths with a tongue, and pink cheeks.
- **Pose:** mid-action or tilted: each picture is rotated -6 / +5 / -4 / +6 degrees (cycling
  by word order) about its base.
- **Palette:**
  - Fills: yellow #FFD21F, blue #2E8BEF, lime #8BDB2E, bubblegum #FF85C8, brown #A0612F,
    grey, red #E8172F, white, cream, orange #FF9F1C, mouth #5A1030.
  - Cel shades: darker versions of the same hue.
  - Backings: lime #B6F03C, teal #19C9B4, purple #9B5CFF and yellow #FFD21F, each with a
    darker shadow.
- **Ink:** #1E1A2E, heavy and wobbly with variable width: a 16 px outline plus an ink silhouette
  underlay offset (7,8) and (-3,2), so lines swell toward the bottom-right.
- **Cel shadow:** every big fill gets a flat darker copy, with the base shifted up-left by
  16 px and clipped. That leaves one hard shadow band. No gradients.
- **Backing:** an 18-point zig-zag burst or an organic paint-splat with three droplets, both
  with a shadow and 12 px ink.
  - The two kinds alternate by word order. Spiky or hollow subjects (sun, star, moon) always get
    the splat.
  - The backing colour is picked for the most contrast with the subject.
- **Do:** round everything, push the eyes big, tilt, overlap the backing.
- **Don't:** straight-edged polygons, gradients, gloss streaks, sunsets or grids (those are 80s).

80s against 90s at a glance: geometric, glossy and framed by a die-cut sunset badge, against
round, rubbery, inky and slapped onto a splat.

### pixel

- **Look:** pixel-native sprites: chunky 48x48 cells with a 1 px outline and a one-step shade.
- **Grid:** 48x48 for every word, with the subject inside cells 3–44.
  - Upscaled by nearest neighbour only: 10x to 480 centred in 512 (16 px offset), and 5x to
    240 centred in 256 (8 px offset).
  - Natives are in `themes/pixel/words@native/`.
- **Palette (16, fixed):**
  - ink #2A1E2C;
  - colour pairs (base / shade): yellow #FFCF3F / #E09A1F, sky #5EB8F0 / #3780C8, leaf
    #6CC24A / #3E8E33, pink #F59AB8 / #D0668E, brown #A0623A / #6E3F24, red #CC1A3A / #8C1028;
  - grey #A9AEBB, white #FFFFFF, and beige #E8D5C0 (which doubles as white's shade).
  - Alpha is only 0 or 255.
- **Pixel rules:**
  - a 1 px 4-connected ink outline around the silhouette;
  - interior lines thinned to 1 px, while solid ink areas stay solid;
  - eyes are 1x2 or 2x2 blocks;
  - no anti-aliasing, no lone stray pixels, and corner stair-steps trimmed;
  - shade is the one-step darker colour along the bottom and right inner rim.
- **How it's made:**
  1. The simple drawing is rendered with 9 px lines and voted into 48x48 cells.
  2. It's cleaned automatically by `themes.pixel_clean`.
  3. It's hand-cleaned per word in `tools/pixel_fixes.py`.
  - Ops:
    - `("paint", colour, cells)`;
    - `("unink", colour, box)`;
    - `("art", (x0, y0), rows)` stamps a grid of palette letters. In it, `.` leaves a cell
      alone and `_` clears it; the `mirrored()` helper builds symmetric rows from half-rows.
  - Use `python3 tools/themes.py --dump <word>` to see a grid as text.
- **Hand-fixed so far:** mom, dad, bee, fox, box, star, and in round 2:
  - **jam:** the label strawberry is redrawn as a tapered berry with a rounder bottom, a
    full-width green leafy cap, three yellow seeds and a right-side shade.
  - **nut:** the acorn cap is redrawn as even, mirror-symmetric stair-steps with a diagonal
    cross-hatch hint and a darker rim row.
  - **cat:** the old broken whiskers are cleared, the face outline is patched, and there are
    three clean ink whiskers per side made of consistent 1–2 px runs.
  - Every other pixel picture is byte-identical to round 1.
- **Do:** fix faces by hand; every face needs two clear eyes and a smile at 48 px.
- **Don't:** dithering, gradients, half-alpha, off-palette colours, or scaling by anything but
  whole numbers with nearest neighbour.
