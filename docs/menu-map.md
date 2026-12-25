# Menu map format (`config/menu_map.yaml`, format 2)

The menu map tells `tfb plan` and `tfb run` how the Living the Dream Mii creator is laid out and how
far each control goes. The layout itself is in `docs/creator-layout.md`; this page covers the file.

Every value in the shipped map was measured on the console (2026-11-03). `tfb calibrate status`
lists anything still set to `TODO(calibrate)`; such values turn into "do this by hand" steps in
`tfb plan`, so a half-filled map still works. An old format-1 map (the question-and-answer
walkthrough's) is refused with a message.

## Top level

```yaml
format: 2
meta:
  input_delay: 0.15     # seconds between clicks (tfb run --speed scales it)
  button_hold_ms: 90    # each click holds the button this long (the game drops 50 ms presses)
  settle: 0.5           # wait after opening a screen before reading it
  stick_nudge: 0.2      # seconds: one step with the left stick
  stick_hold: 3.0       # seconds: hold the left stick to reach the edge of the palette
  slider_gap: 0.3       # seconds between adjustment-button presses
  move_gap: 0.25        # seconds between moves in the palette and towards the right-hand column
screen: {...}           # where things are on the 1280x720 screenshot (read by tfb.vision)
bar:
  focus: Y              # cursor to the open category's icon
  open: A
  wraps: true
  order: [face, hair, eyebrows, eyes, nose, mouth, ears, glasses, extras, face_paint]
palette:
  open: A
  select: A             # picks a colour; the palette stays open
  close: B
  grid: {rows: 10, cols: 10}
order: [face_shape, skin, hair, ...]   # spec features in run order
features: {...}
finish:
  path: [PLUS]          # "I'm done!"; tfb run always asks first
```

The game drops presses that arrive less than about 0.2 s apart, and presses made while Reset is
animating. `slider_gap` and `move_gap` keep repeated presses apart; don't lower them.

### `screen`

Pixel positions the vision readers use. Change them only if a game update moves things.

| Key | Meaning |
| --- | --- |
| `bar_slots_y` | Centre y of each bar icon, in `bar.order` |
| `grid.cols_x`, `grid.rows_y` | Centres of the 5 grid columns, and of the first visible row (`untabbed` / `tabbed` screens) |
| `grid.row_pitch`, `grid.visible_rows` | Row spacing and how many rows show at once |
| `grid.scrollbar_x`, `grid.track` | The scrollbar column and its track (top, bottom), used to work out the scroll offset |
| `palette_button` | The palette button in the right-hand column |
| `buttons.cols_x`, `buttons.rows_y` | Centres of the 5x2 adjustment buttons |
| `buttons.shift_per_extra_palette` | How far the buttons move down per extra palette button (glasses have two) |
| `palette_screen.*` | Swatch centres on the palette screen: the 10x10 grid and the preset column(s) |

## A feature

```yaml
eyelids:
  label: Eyelid creases
  bar: eyes                       # bar icon
  tab: {index: 3, count: 7, xs: [550, 628, 706, 786, 864, 943, 1022]}   # L/R tab, of how many, tab centres x
  options: {count: 3, extra: 1}   # option grid; extra = non-option items after them (an Undo item)
  colour: {presets: 8, preset_cols: 1}   # palette presets: how many, in how many columns
  palettes_above: 1               # palette buttons above the adjustment buttons (default: 1 with colour, else 0)
  sliders:
    vertical: {row: 0, max: 36, default: 26}
    rotation: {row: 2, wraps: true}
```

- `options.count`: how many options the grid has. Option numbers in a spec are 0-based, read row by
  row (5 columns). Everything shown to people counts from 1.
- `options.first_is_none: true`: the first option removes the part (None). A spec that picks it
  gets no colour or slider steps for that part, since there are no buttons to reach.
- `options.no_colour: [1, 2, 3]`: options whose palette button is greyed out (facial hair A's grey
  stubble shading). A spec's colour for them is left alone.
- `grid_count`: for a feature with no options of its own on a screen that has a grid (skin shares
  the face-shape screen), so the planner can reach the right-hand column.
- `manual: true`: always a hand step (face paint, hair sub colour).
- `palette_button: 1`: the colour is on the second palette button (glasses lens colour, a feature
  of its own with no options, like skin).
- `colour`: presets sit in the palette's left column(s). `palette_index` 100+ in a spec picks a
  preset (100 = the first); 0-99 picks from the shared 10x10 grid, row by row.
- `sliders`: `row` is the row in the 5x2 button grid (0 vertical, 1 spacing or horizontal,
  2 rotation, 3 size, 4 stretch). A value counts right-button presses from the left limit, so 0 is
  lowest / closest / smallest / flattest. `max` is the number of steps from one limit to the other,
  and `default` is where Reset puts it.
- `wraps: true`: the slider turns all the way round with no limit (mouth, lash and highlight
  rotation). A spec value for it counts presses from the default: positive = right button,
  negative = left.

## How a run is planned

Every move starts from something the screen confirms, not from where the cursor was left:

- **Category:** `Y` (cursor to the open category's icon; the screen check retries if it was
  dropped), then up/down the shortest way round the bar, then `A`. The runner checks the active
  icon.
- **Tab:** `L`/`R` the shortest way round, checked against the orange tab, then `Y` back to the bar.
- **Option:** `DRIGHT` from the bar onto the grid, then a closed loop: read the cursor and the
  scroll offset, press towards the target, read again (up to 4 tries), then `A` and `Y`.
- **Colour:** to the right-hand column (`DRIGHT` past the grid, checked; `DDOWN` for a second
  palette button), `A` opens the palette and the screen check confirms it opened (a greyed-out
  button opens nothing; that colour is then skipped, never carried on with). Then hold the left
  stick left, then up, to park on preset 1, and either the stick right into the grid and the
  D-pad to the row and column, or `DDOWN` to the preset's row (and the stick right for a second
  preset column). `A` picks, `B` closes, and the palette button's colour is checked against
  `palette.yaml`.
- **Slider:** to the button row, then the left button `max + 2` times (it greys out at the
  limit, so extra presses are harmless), then the right button `value` times. For a wrapping
  slider: Reset first, then count from the default.
- **Finish:** `finish.path` only after you type `done`.

Anything the planner can't do (manual features, `TODO(calibrate)` values, the screens after the
face) becomes a hand step with the exact thing to set.

## Measuring (`tfb calibrate`)

| Command | What it does |
| --- | --- |
| `tfb calibrate status` | Lists what's still `TODO(calibrate)` and the command that measures it |
| `tfb calibrate sliders FEATURE [--option N] [--discover]` | Presses Reset, then each adjustment button until it greys out; writes `max` and `default` (or `wraps: true` if a button never greys out within 40 presses). `--discover` measures every row of buttons on screen, not just the listed ones. `--option N` (1-based) picks an option first, for parts whose buttons are greyed out on "None". Resets at the end. |
| `tfb calibrate palette FEATURE [--option N]` | Opens the palette, counts the presets and checks the 100-colour grid against `palette.yaml` |

`--no-write` on either prints the result without editing the file. Edits are small text
replacements, so the comments in the file survive.

## Palettes (`config/palette.yaml`)

```yaml
palettes:
  grid:                   # the shared 10x10 grid: palette_index 0-99, row by row
    calibrated: true
    entries:
      - {index: 0, hex: "#ffffff", row: 0, col: 0}
  skin:
    extends: grid         # skin can use the grid too
    entries:
      - {index: 100, hex: "#fcd8be", preset: 0, row: 0, col: 0}   # 14 presets, 2 columns
aliases:
  hair: grid              # slots whose presets are all grid colours
```

The colours were sampled from console screenshots (JPEG, so within a few units). Only skin has
presets that aren't in the grid; every other part's presets are shortcuts to grid colours, so their
slots alias to `grid` and a spec uses the grid index.
