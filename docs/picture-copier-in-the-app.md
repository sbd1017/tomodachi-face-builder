# Bringing the picture copier into the app (plan, 2026-11-22)

The picture-only copier (`docs/copy-from-a-picture.md`) runs from research scripts in
`driver/calibration/scripts` (gitignored). This is what it takes to make it an app feature: pick a
picture, press a button, and the Mii is built on the Switch with no help. All four items below are built;
the capture job hasn't run on a console yet.

## Where it stands

- An hour to an hour and a half per copy on the console (with paint), each part tried and judged by screenshots.
- By eye, on pictures it was never tuned on: from about 3/10 (painted faces, hats, unusual drawings)
  to 8/10 (a plain cartoon face, 83398). Typical copies are 4-6/10.
- Reliable: skin and hair colour, the hair once the picture is lined up, face shape more often than
  not, noses and mouths about half the time, eyes when the picture's eyes are parts rather than paint.
- Weak: brows and eyes half under hair (since 24 November eyes, lashes, lids and brows are fitted together), painted features, hats and caps
  (parts can't draw them), and pictures whose face landmarks are wrong (huge anime eyes).

## What it needs that the app doesn't have yet

1. **Pictures of the parts, taken on the user's own Switch** (no game pictures ship with the app).
   The app's catalogue job already takes some of them (`tfb catalogue`). The copier also needs:
   - hair photographed from the front on a bald Mii: 245 sets, 83 fringes, 111 backs, and 177 tied
     backs (`fringesweep.py`, `backsweep.py`, `tiesweep.py`), about 10 MB;
   - every eye at each of 7 rotation steps, 532 pictures (`rotsweep.py`), about 14 MB;
   - face shapes, brows, noses, mouths, facial hair and the extras (the catalogue job's pictures).
   As one "Get ready to copy pictures" job on a throwaway Mii, discarded at the end. From scratch it
   took 6 hours 7 minutes for 1,961 pictures (2-3 December); after the eye-rotation, tie and red-eye
   speed-ups, 3 hours 40 minutes (3 December). Both runs carried state from one set into the next, so the
   backs, tied backs and eye builder's pictures didn't match the research pictures the copier was tuned on;
   fixed on 3 December.
2. **Face landmarks**: done (23 November). The app page reads them in the browser with the web app's
   face reader (`web/src/face.ts`, as the research `landmarks.json` was made) and sends them with the
   picture; without them the copy starts where a face usually sits. Since 9 December a Mii picture with no
   face found is read again in a border (`detectMiiFace`), and if that finds none either the card says so
   and offers **Mark the face**: three clicks (the eyes, the chin) sent as `marks` (`copy-picture --marks`),
   which place the picture and are trusted as they are (`docs/copy-from-a-picture.md`, 8-9 December).
3. **The copier as app code**: done (23 November). `driver/tfb/copier/` is generated from the research
   scripts by `tools/sync_copier.py`, which changes only imports and data paths (part pictures through
   `TFB_DATA`, the extras' measured slider steps into `config/extras_geometry.yaml`), so tuning carries on
   in the scripts and a sync ships it. `tools/check_copier.py` compares the two on benchmark pictures
   (same answers). The console loop was split from `portcopy` into `copycore` (the copier, which talks to
   the Switch only through a console object) and a research harness; run against a fake console the old
   and new loops made the same 149 choices. `tfb/copier/console.py` is the app's console: the planner
   and runner as `tfb run --only` uses them, the front view from the right stick, paint through the
   face-paint step.
4. **A job in the app**: done (23 November). `tfb copy-picture picture.png [--landmarks lm.json]
   [--marks marks.json] [--paint]`, and the window's "Copy a Mii from a picture" card. It asks before
   starting, stops on the creator with nothing saved (never + or Add Mii), says the brows are a stand-in,
   and writes what it entered to `specs/picture-<name>.json`. It refuses to start while part pictures are missing
   (`tfb/copier/data.py` lists them), which is what item 1 still has to fill for other consoles.

## Painted faces

Most shared Miis carry face paint (167 of the 214 benchmark uploads have 5% or more), and parts can't
copy paint: painted eyes, brows, wrinkles and hats are where parts-only copies score 3-5/10. The
copier's `--paint` option paints the picture's face region after the parts (`paintregion.py`, no
clothes under the chin); on 13 November that took painted copies of Shrek, Jessie and Vanellope to
about 9/10, at roughly 20 extra minutes (10 with the quick pen). The app job should offer it, on by
default when the picture shows paint.

## Brows

No score tried so far picks the right brow (23 November: by height, rotation, outline or the whole
render), and one plain brow (9) at the picture's brow height looks closer to the file's brow than any
pick did: 111 of 165 benchmark uploads against 31. So the copier puts brow 9 in, moves it to the right
height on the console, and keeps no brows only when that's clearly closer. That suits most faces. For
distinctive brows (thick, tiny, drawn shapes) the job should end by saying the brows are a stand-in and
offering the brow tab, so the user can change them before saving. The aim is still for the app to do
all of it; the notice covers what it can't yet.

## Suggested order

1. The capture job: built 23 November as `tfb copy-setup` and the window's "Picture the parts for it" (shown
   while pictures are missing): the catalogue, the fringes and backs facing forwards, 172 tied backs and 532
   rotated eyes, about 1,730 pictures, carrying on from what's there (`tfb/copier/capture.py`; the score
   baselines are numbers and ship in `config/copier/`). Its file list matches this console's research pictures
   exactly. Still to do: a check on the console that its pictures match the research ones, and its time.
2. ~~A first copy from the app on the console~~: done 23 November. `tfb copy-picture` copied James (74068) in
   53 minutes, its first guess scoring the same as the research script's (105.8), and stopped on the creator: about
   7/10, with his own mouth, nose, eye colour and brow.
3. Speed: most of the hour is trying parts that lose by a lot. A cheaper first pass (fewer hair,
   eye and extra trials when one clearly wins) could halve it.
