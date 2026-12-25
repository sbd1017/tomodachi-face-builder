# For developers

How to run Face Builder from source, the `tfb` command line it is built on, and how its pieces work. The
[README](../README.md) is for people using the app.

Layout:

- `web/`: the app's pages (photo to character, items, the On the Switch tab), TypeScript and Vite
- `driver/`: `tfb`, the Python tool that drives the Switch, and the desktop wrapper (`driver/desktop/`)
- `config/`: creator options, personalities, palettes, the menu map, mapping tables, the spec schema
- `specs/`: saved characters (`specs/examples/` has a person and a fox)
- `docs/`: the creator's layout as seen on the console, what makes a character recognisable, the sys-botbase
  protocol, menu-map format, save-format research, the picture copier's progress, releasing

## Install (once)

```bash
git clone https://github.com/sbd1017/tomodachi-face-builder.git
cd tomodachi-face-builder
python3 -m venv driver/.venv
driver/.venv/bin/pip install -e 'driver[dev]'
cd web && npm install
npm run fetch-model   # optional: keeps the three MediaPipe models local (otherwise fetched from Google)
```

On Windows (PowerShell), the venv's programs are in `Scripts` rather than `bin` (so `driver\.venv\Scripts\tfb ping`):

```powershell
py -m venv driver\.venv
driver\.venv\Scripts\pip install -e "driver[dev]"
```

Put the Switch's IP in `.env` at the repo root (copy `.env.example`):

```
TFB_HOST=192.168.1.50
```

Then, once: `tfb ping` to check the Switch answers and the game matches, and `tfb icons` (about 10
minutes, with a new Mii open in the creator) if you'll copy Miis that have no file.

## One window: `tfb app`

```bash
cd web && npm run build && cd ..
driver/.venv/bin/tfb app
```

This opens Face Builder in the browser at <http://127.0.0.1:8780> (this Mac only), with everything below plus an
**On the Switch** tab: the Switch's address and whether it answers, a live view of its screen, **Make it on the
Switch** for the character you're working on, and **Copy a Mii someone shared** from a TomodachiShare link, a number,
a `.ltd` file or a search. Each runs the same `tfb` command as the terminal would, and its questions come up as
buttons. **Stop** lets go of every button at once, like Ctrl+C. It still stops and asks before I'm done!, Add Mii
or finishing an item, and nothing is saved on the island.

### As a Mac app

```bash
driver/.venv/bin/pip install -e 'driver[desktop]'
driver/desktop/build.sh
```

This builds `dist/Face Builder.app` (about 230 MB, with Python, the web app and the models inside), the same window
without a browser or a terminal. Your characters, runs, calibration pictures and the Switch's address live in
`~/Library/Application Support/Face Builder`, so a new copy of the app keeps them. The first time it talks to the
Switch, macOS asks whether it may use the local network: say Allow. **Find it for me** looks for the Switch on
your Wi-Fi by itself. The app isn't signed or notarised yet: built on your own Mac it opens as it is, but a copy
downloaded from elsewhere is stopped the first time, and needs System Settings › Privacy & Security › Open Anyway.
`driver/desktop/selftest.py photo.jpg` checks the photo page in the app's own window (WebKit). For Intel Macs,
`ARCH=x86_64 driver/desktop/build.sh` builds a separate copy through Rosetta (setup in `docs/releasing.md`). If
the Switch isn't found, the window's **Setting up sys-botbase** steps show what the Switch needs.

## Web app

```bash
cd web && npm run dev
```

Open <http://localhost:5173> (while working on the app itself; `tfb app` serves the built copy). Drop a photo; for people the face is found automatically and skin,
hair, eyebrows, eye and lip colours are sampled (click anywhere to resample the selected slot).
Work through Features and Personality & voice, then **Save to specs/** on the Summary tab.

From a front-facing photo the app pre-fills, as a starting point to check by eye:

- **Colours.** Skin is matched to the 14 skin presets with the photo's exposure stretched out; the
  hair colour comes from a hair mask (MediaPipe's selfie segmenter); brows from the dark brow hair
  itself. Over-exposed photos of darker skin still come out too light.
- **Shapes.** Words for the face shape, eyes, nose, brows and mouth (smiles and open mouths are
  recognised), each mapped to an option; beards and stubble from how rough and dark the jaw is.
  Hair style, brow arch and glasses are yours to pick.
- **Sliders.** Every position and size slider, from the face's differences from the average,
  converted with the step sizes measured on the console (`gain` in `config/mapping.yaml` sets how
  strongly they show).

The rules and thresholds are in `config/mapping.yaml` and `config/palette.yaml`, with notes on how
they were fitted (39 public portraits, 2026-11-03).

A photo's colours can't always tell a flash-lit dark face from a pale one, so the photo page has a row of skin tones. The app's
guess is selected, and one tap replaces it.

The app is free and everything above runs in the browser, with no account.

## Driver

| Command | What it does |
| --- | --- |
| `tfb ping` | Checks sys-botbase answers, a screenshot works, and the game's build and language |
| `tfb screenshot out.png` | Saves one screenshot from the Switch |
| `tfb explore` | Keyboard control with a live preview in the browser (**G** reconnects the controller) |
| `tfb plan specs/x.json` | Prints every input it would send; sends nothing |
| `tfb run specs/x.json` | Enters the character (`--step`, `--from hair`, `--only eyes`, `--speed 0.5`) |
| `tfb calibrate status` / `sliders` / `palette` | Measures anything the menu map still lacks, on the console |
| `tfb todo` | Lists every `TODO(calibrate)` still left in the config |
| `tfb paint pic.png` | Paints a picture in the open paint editor (`--preview out.png`, `--colours 6`) |
| `tfb catalogue` | Photographs every option of every part and makes numbered contact sheets |
| `tfb parts mouth teeth` | Searches the options by what they look like (`--sheet out.png` for their pictures) |
| `tfb find "pirate"` | Searches TomodachiShare for Miis other people made |
| `tfb shared 52600` | Rebuilds one from its number, link or `.ltd` file, then checks every stored number against the creator's memory |
| `tfb icons` | Pictures the creator's icons from your console, once, for Miis that have no file |
| `tfb copy-picture pic.png` | Copies a Mii from a picture alone by trying parts on the console, about an hour (`--landmarks lm.json`, `--paint`); needs the parts pictured on your console first |
| `tfb validate specs/x.json` | Checks a spec against the schema |
| `tfb mock [--sim]` | A fake Switch on port 6000; `--sim` adds a simulated Mii creator for `run` and `explore` |

Run them as `driver/.venv/bin/tfb …`, or activate the venv first (`source driver/.venv/bin/activate`).
Add `--dry-run` to any command to log inputs instead of sending them. Ctrl+C always releases every
button and centres the sticks.

Start `tfb run` with the game in the Mii creator and no palette open. It reads the screen before
each move (which category and tab are open, where the cursor is, whether a colour took) and retries
when a press was dropped; if something still looks wrong it asks whether to retry, skip the feature,
carry on or abort. When the face is done it **never presses + (I'm done!) unless you type `done`**.
If the spec has a `profile`, it then fills in the screens after the face and stops at the summary:
**Add Mii needs a typed `add`**, and **B** walks back to the creator with nothing added. Each run is
logged with screenshots in `driver/runs/<time>-<name>/`.

### Characters from game parts

`tfb catalogue` photographs all 831 options on a throwaway Mii (about an hour, carries on if
stopped) and makes numbered contact sheets in `driver/calibration/catalogue/sheets/`, zoomed in on
each part. The numbers are the ones a spec's `option` uses, counting from 0. The pictures are
screenshots of the game, so they're gitignored.

To build a stylised character, search with `tfb parts`, check the sheets by eye, put the parts in a
spec, and `tfb run` it with `--only` for those parts. Recolouring is the useful trick: a chin beard in
a tan colour makes a stubble muzzle, and a wide mushroom bowl cut in red makes a cap. Hair takes
`"flip": true`, back hair takes `"tying": 0-2`, and `hair_sub_colour` gives streaks or ombre tips. Draw whatever the parts can't do as a flat PNG with few colours, and paint it over
them with `tfb paint pic.png --no-cover --colours 1 --smooth 0` (a picture with few colours keeps them
exactly). A few small strokes take about a minute.

The game draws its parts on top of the paint, so paint can't hide or shrink a part, but it can go
behind one: big round cartoon eyes can be painted whites with the dot eye (option 60) as the pupils, and
a mouth part can sit on a painted muzzle. `tfb.geometry` predicts where a part lands on the canvas for
given sliders (`config/part_geometry.yaml`, measured on the console, within about 2 screen px), and
`tfb.flat` draws clean flat shapes without in-between colours. The mouth part is what moves when a Mii
talks, so a painted mouth stays still. Choosing the parts is still a judgement call: nothing here
matches a picture to the sheets by itself.

Paint can also reach past the head, so a helmet or ears can be drawn outside the outline. About 12
canvas rows below the chin sit in front of the neck: that suits an animal's collar, but a scrap of shirt
on a person looks odd. Set the build and height too (`body` in a spec), because the creator only shows
the head, and judge the whole Mii rather than the face beside its reference.
`docs/making-characters.md` has what worked and what didn't across about 40 test characters.

### Face paint

A spec whose `face_paint` has an `image` (a PNG path relative to `specs/`, or a data URL from the web
app's "Face paint picture" card) is painted by touch: the runner opens Face paint › Add face paint and
draws the picture into the 256x256 canvas, one paint pixel per canvas pixel. Transparent pixels stay
unpainted, so a cut-out (a cat's head, ears and all) can reach past the face outline.

- The picture is cut to `colours` colours (1-9, the editor's slots). Colours are reduced in Lab with
  extra weight on colourful pixels, so small vivid parts (eyes, a nose) keep a colour of their own.
- Each colour is set in its slot with the colour picker, in a loop against the slot's swatch: the hue
  bar first, then the square, then small hue nudges at the real saturation. Pure blues and greens are
  the least exact (the worst of 32 test colours was 33 out of 255, on `#0000ff`).
- Strokes are planned in layers: the commonest colour goes down first and runs under later colours,
  which are drawn on top. One touch snakes on through as much of a colour as it can reach, row after
  row; only what no stroke can reach is tapped.
- `pen: 3` (`--pen 3`, Quick paint in the web app) draws in 3x3 blocks with the next pen size up. That
  takes about half the time and looks blockier close up, though not at normal game distance.
- After drawing it compares a screenshot with the picture (twice, moving the pen icon out of the way)
  and redraws whatever didn't take, up to 5 rounds.
- Where a see-through picture would leave the Mii's head showing (a cat's head is shorter than a
  Mii's), the forehead is stretched up to the crown, column by column; the face from eye level down
  and the ears stay put. `cover_head: false` or `--no-cover` turns it off.
- It asks before pressing the paint editor's I'm done! (that applies the paint; it doesn't save the
  Mii), and the creator's own I'm done! still needs `done`.

A 9-colour picture takes about 10 minutes and a 32-colour photo about 25. To try a picture without the rest of a spec, open the
paint editor and run `tfb paint picture.png` (`--preview out.png` shows the reduced picture and the
time estimate without touching the Switch; add `--face` with a screenshot of the empty editor to see
the fit to the head). Set the parts the paint replaces to None first (option 0), or they show through.

For an animal, give the Mii the lowest head and a skin near the fur colour: face shape option 0 (its
crown is lowest and its chin narrowest), with the nearest grid colour as the skin. Any edge of the
head that does show then just looks like fur, and the neck and hands match.

If buttons do nothing (for example after Controllers › Change Grip/Order), add `--reattach` to start
with a fresh virtual controller; if the game then shows "Press L+R", press A to close it.

If the game blocks screenshots (`tfb ping` says so), `run` and `calibrate` still work: checkpoints
ask you to look at the TV instead, and swatch colours can't be sampled.

Before pressing anything, every command that drives the game checks that Living the Dream is
running, and asks before carrying on if the game's build or the Switch's language isn't the one the
map was made on (British English). `tfb ping` reports both. In another language the keyboard may be
laid out differently, so tfb asks you to type names yourself; it does the same for any character its
keyboard map lacks.

## Calibrate

The shipped menu map was measured on the console on 2026-11-03, so there's nothing to calibrate
unless a game update changes something. To check or re-measure, with the game in the Mii creator:

```bash
driver/.venv/bin/tfb calibrate status
driver/.venv/bin/tfb calibrate sliders eyebrows
driver/.venv/bin/tfb calibrate sliders eyelids --option 2 --discover
driver/.venv/bin/tfb calibrate palette hair
```

`sliders` presses Reset, then each adjustment button until it greys out, and writes the range and
default (it Resets again at the end). `--option N` picks an option first, for parts whose buttons are
greyed out on None; `--discover` measures every row of buttons shown. `palette` counts the presets and
checks the 100-colour grid. Format details: `docs/menu-map.md`; layout: `docs/creator-layout.md`.

## Tests

```bash
driver/.venv/bin/python -m pytest tests
cd web && npm test
```

## Rules this repo keeps

- No save-file writing. Button automation only (see `docs/save-format-research.md`).
- No Nintendo assets (no ripped icons or sprites). Calibration screenshots stay local (`driver/calibration/`,
  gitignored); the only game pictures in the repo are screenshots of finished examples in `docs/examples/`.
- Nothing secret in the repository: local settings go in `.env` (gitignored).
