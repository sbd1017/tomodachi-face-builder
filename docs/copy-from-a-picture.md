# Copying a Mii from a picture alone

Most Miis people see online come with no file. Someone screenshots one on social media, and that
picture is all they have. Exact copies need the file (`tfb shared`). This note is the plan for
getting as close as possible without one, and what has been measured so far.

## What people actually have

| Picture | How often | What it gives |
| --- | --- | --- |
| The **Features** screen ("Features that X uses") | Most TomodachiShare uploads have one | Every part, but no sizes, positions or colours |
| A **portrait** of the finished Mii (island photo, creator screenshot, phone photo of the TV) | Most social media posts | How it looks: colours, rough sizes and positions, paint |
| The uploader's typed numbers | 18 of the 30 most-liked no-file Miis give some: eye shape, skin and hair colour most often, then height, lips and brows | Some sliders and colours exactly |

## Features screen (built)

`tfb shared <number>` reads the Features picture when there's no file (`driver/tfb/icons.py`).

- It finds the panel from its four dashed lines, so crops, stretched uploads and pictures with the
  Mii beside the panel all work.
- It spots the word None by its navy colour, so it works in any language (French uploads say "Aucun").
- It compares each slot with icons pictured from your own console once (`tfb icons`); no game
  pictures ship with the tool.

Measured on 370 uploads whose file is also known: about 97% of parts right (3,675 of 3,790 over every part the
reader reads, 2026-11-10). Per part: eyes 319 of 336, mouths 336 of 344, ears 228 of 230, face shapes 288 of
295, eyebrows 279 of 281, noses 178 of 180, back hair 250 of 259.

- **Back hair** is right 248 of 259 times. A file's back hair carries tie bits in `hairStyle` that `tfb shared`
  sets aside (`& 12`); an evaluation that looked the raw value up counted 44 ponytails as misses that the
  reader had right.
- **Bald heads.** Hair option 0 (bald) is a grey outline with no dark ink. The score that stops a small icon
  winning inside a big one counted it as explaining none of the slot, so all 37 bald Miis were read as 222 (bald
  with one strand). A slot with no dark ink now has nothing to explain: 37 of 37 read bald, nothing else changed.
- **Eye details and extras** are only read when they match their icon well: 0.80 for the eye details (lashes,
  lids, bags, highlights), 0.89 for the extras (face lines, facial hair, moles, make-up, cheeks). Over the 370
  uploads that left 1 and 7 parts wrongly added, against 10 and 13 at 0.75 and 0.88, for one eye detail lost.
- **Not a Features screen.** Some uploaders post the summary screen instead. Its wavy cards can pass for the
  panel's dashed lines, but it's 42% pure white where Features panels are 4% at most, so it's turned down and
  only the uploader's numbers are used.
- **Cropped panels.** 83 of the uploads are cropped so that the dashed lines run off the picture (or stop within
  2.5% of its edge, which crops often leave; that margin added 29 more parts right), and then the
  lines' ends aren't the panel's. Those are placed by the gap between the panel's two columns of lines (402 on
  the normalised panel, within 14 either side on 271 uncropped uploads), at the same scale across as down. That
  took parts right from 94.4% to 96.2% (3,603 of 3,746 over every part the reader reads, nothing worse), face
  shapes from 269 to 283 and wrongly added noses from 8 to 3. A width scale 3% wider than the height (the median
  over all uploads, some of them stretched) did slightly worse than the same scale, which is what a screenshot has.

**Tried on the console** (2026-11-12): bald works. On a bald, painted green head every hair candidate scored 296 and
bald 92, and bald is the file's answer. Glasses don't decide themselves: judged on the eye area at two sizes and three
heights, the search found Peter Griffin's exact option and height (option 1, 3 steps up; 2 steps smaller where his
file has 1), but it beat "no glasses" by only 1.7, and it gave Mario, who has none, a pair that won by 3.5. So the
score can place glasses but can't say whether there are any: the copier only looks for them when told to
(`--glasses`), and keeps the best even if it doesn't beat none. Whole-picture and default-size trials had rejected
Peter's real glasses outright (177 against 156 with none on the eye area): thin frames a few pixels off cost more
than they gain.

- The panel draws the eye icon's iris in the Mii's eye colour; the references have black eyes. Pixels near the
  eye colour (read off the same icon) count as ink, or a light iris all but vanishes and big eyes read as a dot.
  White irises still can't be told from the eye's white.
- Long mouths and ears run past the right of their slot, so those two are read through a wider window.
- Face shapes 0, 1, 2 and 4 (most uploads use one of them) differ by a pixel or two on the panel: most
  face-shape misses are between them. The way on is the jaw in the Mii picture beside the panel, against
  front views of each shape pictured on the console.
- On the panel some eye details are drawn differently from the creator's grid (upper lashes 1 is a closed eye
  with lashes below), and the box lays them out by how many there are. Eye details are still about 96% right.

- `tfb icons --panel` also pictures the 16 face shapes off the Features panel itself (the summary's
  Parts list, about 15 minutes). The reader averages those with the creator's grid icons: face shapes
  right 340 of 367 times instead of 307. For the other parts panel icons were no better, measured the
  same way.
- Glasses that match their icon weakly (below 0.86) are read as None. Read right, glasses scored 0.91 or more; None
  slots the word-colour check missed (grey "None") scored 0.81 at most. That took wrongly added glasses from 14
  to 0 on the 370 uploads, with no glasses lost.
- A slot that looks like None in a phone photo of the TV, but matches glasses strongly, is read as
  those glasses (navy-looking rims).
- Parts read as None are entered as None: a new Mii has eyebrows and a nose that would stay otherwise.
- After entering, it reads the creator's memory back and fixes any press the game dropped, as with
  files; only the reading of the picture can be wrong, not the entering.

## The summary's Parts list (mapped 2026-11-07)

After the after-face screens, the summary ("Does everything look good?") has Y Parts list. It shows
the same "Parts used by ..." panel that uploads picture, rendered the same way.

- Y opens it, B returns to the summary.
- The summary ignores touch. From the cursor's starting place (Name), Up goes to Body type, Left to
  Edit face, then A reopens the creator with everything kept.
- In that creator, + (I'm done!) goes straight back to the summary, and - (I give up) then A drops the
  edits and goes back to the summary too.
- B on the summary steps back through the screens: personality, family, voice, birthday, gender,
  name, body, then the creator (7 presses).
- + on the summary is Add Mii. It shows the personality reveal first ("Okay"). Restarting the game
  from there (HOME, X, Close) discards the Mii: checked, the island still had its 14 residents.
- A lit button covers some of the summary's sample points, so the driver's "never press + on the
  summary" check now accepts half of them (no other screen matches any).

What it's worth for copying: the panel is the reader's own icons, so comparing it with the upload
says nothing the reader doesn't already know about which part is which. Lost presses are better caught
by reading the creator's memory, as `tfb shared` does for files.

## Colours from the picture (built 2026-11-08)

The Features panel shows parts but no colours, and colours matter most for recognising a Mii.
`tfb shared` now takes three of them from the same picture (`driver/tfb/portrait.py`). The uploader's
numbers still win wherever they give a colour.

- **Skin and hair from the Mii beside the panel.** About 6 in 10 uploads show enough of the screen,
  with the finished Mii left of the panel. The dashed lines that place the panel also place the Mii,
  so the face and the top of the head are in known boxes. The game draws lit areas in the palette's
  own colours (within about 4 units), so each pixel votes for the nearest palette colour.
  - Skin presets win near-ties, and black can't win, so a black beard doesn't turn the skin black.
  - Black hair has a grey sheen. Dark hair that is mostly near-black is read as black, not as the
    near-black #2e2526.
- **Eye colour from the panel's eye icon.** The icon's iris is drawn in the Mii's eye colour, so this
  also works on pictures cropped to the panel. Outline pixels lie on the line from black to cream and
  are ignored, and so is the panel's faint background pattern. An eye slot that says None gives no colour.

Measured on 370 uploads whose file is known. "Before" is what was right with the commonest colour.

| Colour | Read on | Right | Before |
| --- | --- | --- | --- |
| Skin | 213 screenshots showing the Mii | 192 (90%) | 24% |
| Hair | 214 screenshots showing the Mii | 156 (73%) | 19% |
| Eyes | 319 panels with eyes | 277 (87%) | 30% |

A screenshot counts as showing the Mii when at least half of each box read (cheeks to chin, and the top and
sides of the head) is in the picture. Until 2026-11-10 any crop that cut a tenth of the area beside the panel
was turned down, which skipped 48 cropped screenshots whose face was in full view (165 read then).

- **Face paint.** Most misses are face paint. Of the hair misses, 33 read the paint drawn over the
  hair (Zayne's grey hair, Reaper's hood), and 17 skin misses read paint too. Paint is what the
  picture shows, so a copy without paint looks closer this way.
- **What's left wrong:**
  - Hats and caps over the hair: Mario's cap is clothing.
  - Neighbouring browns.
  - White irises, which the icon draws like black (19 of 315).
- **Not read:** mouth colour. The icon shows it only for lip-type mouths, and then only 40 of 60 were
  right, against 213 of 286 for the default.
- **Brows:** not read. They match the hair in only 35% of files, so they aren't copied from it.
- **On the console** (`tfb shared <n> --picture` ignores a file to test this): Katara, Claire Redfield,
  Yuji Itadori and PinkPantheress were copied from their pictures alone, about 3 minutes each.
  - All 11 colours read from the pictures were what their files have. Claire's eyes came from her
    uploader's numbers.
  - Every press landed.
  - What still differs is sizes and positions. Reading eye height off the portrait did worse than
    leaving it at the default (within one step 46% against 49%), so it isn't used.

## Ten popular Miis with no file (console, 2026-11-08)

Hugh Morris, Walter White, Leon Kennedy, Marceline, Markiplier, L Lawliet, Jack Black, Sabrina
Carpenter, TOTK Link and Yor Forger were copied from their pages alone (`tfb shared <n> --no-paint`),
1 to 6 minutes each, then discarded.

- The first pass found two bugs, both fixed:
  - **Uploaders' preset numbers.** Only skin's presets are colours of their own. Hair, eyebrow, eye,
    mouth, glasses, makeup and cheek presets are shortcuts to grid colours, so an uploader's "hair
    colour 4" was being checked as if it were skin preset 4. Each part's preset column was then read
    off the console (`config/palette.yaml`, "presets"). It agrees with every preset number typed by
    uploaders whose file is known.
  - **Hair corrections on the wrong tab.** On a fringe-and-back Mii only the Back tab's palette is
    live, but a correction from the read-back went to Sets and stopped on the greyed palette.
    Corrections now carry the tab in use.
- After the fixes, all 10 came out "Entered as read": every press checked against the creator's memory.

## Sizes and positions fitted to the picture (`--fit`, tried 2026-11-10)

A copy with no file takes its sizes and positions from the uploader's typed numbers, when there are any, and
leaves the rest at the defaults. The summary's Parts list (Y) draws the Mii exactly as the upload's Features picture
does: same camera, same scale. So the copy's own face can be compared with the picture's, slider by slider:

- The creator's preview, with Face forwards (right stick) pressed, is the same render 67 pixels to the right and
  holds still, so tries are scored there (one frame each). The Parts list is used once to line the two up, and again
  at the end as a check.
- The score is the mean difference of the blurred face. Each slider is tried one step either way and a step is kept
  only when the face gets 0.4 closer (the Mii's idle movement is about 1). Two passes over 13 to 17 sliders: 15 to
  20 minutes.

Measured against the uploads' files (sliders exactly right, before and after):

| Mii | Face paint over the face | Before | After |
|---|---|---|---|
| Michael Jackson (used while building it) | none | 7 of 17 | 17 of 17 |
| Rebecca with Hoodie | none | 5 of 17 | 9 of 17 |
| Mario (cap, hair colour read wrong) | none | 5 of 17 | 7 of 17 |
| Handsome Squidward | 4% | 12 of 15 | 10 of 15 |
| madoka kaname | 46% | 0 of 3 | 0 of 3 |
| Rafayel v2 (mouth part read wrong) | 50% | 9 of 17 | 9 of 17 |
| Billy Butcher | 11% | 5 of 15 | 4 of 15 |
| Eric Cartman | 20% | 6 of 13 | 2 of 13 |

The fit reads paint as parts: on Cartman it shrank the eyes, brows and mouth to hide them under his drawn face, while
its score got 25% better. So it's skipped when face paint covers more than 5% of the middle of the face
(`tfb.fit.paint_cover`), with the paint measured from the uploader's file even when the copy leaves paint off. Without
paint it helped three of four and cost Squidward two. That's too few to trust, and it takes 15 to 20 minutes, so the
app leaves it off unless ticked. A better score doesn't always mean better sliders, and the second pass seldom adds
anything: a stricter step rule, or a score that weighs the eyes and mouth over the outline, are the next things to try.

## Portraits (prototype, 2026-11-12)

A picture with no panel, only the Mii. The parts are all the game's own, so it's a search over known pieces. A
prototype runs it end to end; it isn't in the app or `tfb` yet. Measured on 214 uploads whose file is known,
using their Features picture lined up exactly, so only the reading is tested ("unpainted" is the 40 with paint on
5% of the face or less):

1. **Line the picture up** with the creator's front view. A face detector's landmarks place it within 2 to 9% of
   the face's width on 10 of 11 pictures (an outline aligner, used when no face is found, errs 9 to 82%). Once a
   first guess is built, matching the picture against our own render of it tightens that to 1 or 2 px, but only
   when the hair is roughly right.
2. **Hair** by its silhouette (fringe-and-back pairs and mirrored pieces included), re-ranked by its inner lines.
   **The face moves with the skull:** the 16 face shapes have 5 skull heights, and the hair, eyes and mouth all move
   up or down with them (+8, +4, 0, -7, -14 px, no change of size; only the chin stays put; measured on the console
   with hair sets, fringe-and-back pairs, eyes and a mouth). The catalogue's hair is on one of them, so each
   candidate is tried at all five. The top pick looks the same as the true hair (overlap
   0.9 or more) for 26% of uploads, 55% of unpainted ones (38% and 16% before the skull heights). Hats hide some.
3. **Face shape** by the jaw, with a nudge towards shapes whose skull height the hair fitted: right first time
   40%, in the top 3 66% (was 20% and 53%).
4. **Eyes, nose, mouth, brows** by matching the catalogue's pieces at a range of sizes and stretches:
   - Eyes are matched colour-blind (the white of the eye and the dark lines, not the iris colour, which uploads
     change) against every option rendered by the console at each of the 7 rotation steps (one step turns an eye
     about 13 degrees and also raises or lowers it). Scored against each option's usual score, so small dots
     stop winning everywhere. First pick 18%, unpainted 42%; was 7%.
   - Noses: first pick 44%, top 10 83%. Mouths: 40% and 71%.
   - Brows: 7% and 50%. Brows are often under hair or a cap, so there's nothing to read.
5. **Facial hair** (beards, moustaches, chin beards) as silhouettes in the lower face. Read alone it suggests
   facial hair too often, so the console builds the suggestion and keeps it only if the copy gets closer.
6. **Check on the console.** The first guess is built, then the next few hair candidates and face shapes, keeping
   a change only when the front view gets closer to the picture. The face parts aren't tried this way: their renders
   add nothing over the catalogue's, and the whole-picture score can't tell them apart.

**First end-to-end run** on 8 unpainted uploads, about 6 minutes each. Exactly right: nose 4 of 8, eyes 2 (and one
next-door option), mouth 2, face shape 1, both moustaches, no false beards on the other five; skin and hair colours
right where the file has a palette colour. The hair was never the exact option, but on most it looks close (one
differs only in a back piece hidden behind the head). Misses worth fixing next: a bald green head read as having
black hair, a red cap read as red hair, a side ponytail not captured, and brows on all 8.

**Sliders fitted on the console** (`--fit`, 2026-11-12, the same 8, about 20 minutes each): the search that fits
files' sizes and positions, scored on the creator's front view against the picture. The score dropped on all 8, but
by eye it helped 3 (smaller, better-placed eyes and noses), was neutral on 2 and made 2 worse: where a part is
wrong, the fit shrinks it towards "less ink" (a bald head's mouth from size 4 to 0, Mario's big eyes smaller). So
sizes may now move at most 2 steps from the offline guess, and a copy that starts far off (score above 170; the two
it spoiled started at 193 and 220, the ones it helped at 150 or less) isn't fitted. Both limits come from 8 Miis
and are untested.

**Glasses** (added 2026-11-12, not yet run on the console): 16 of the 214 wear them. Whether a Mii wears glasses
doesn't separate offline. Template scores and a "bridge across the nose" test both fire on noses, round eyes and
face paint, and eye height varies too much for a fixed band. So the console decides, as for facial hair: the three
best offline picks are built in turn and kept only if the copy gets closer. Five options are monocles (one lens),
which fit any round eye, so each option's score has half its usual score taken off (as for mouths). For the
wearers, the right option is then in the first two for 9 of 16 and the first three for 10 (7 and 9 before).

**Where the paint canvas lands** (measured 2026-11-12 without the console): uploads' own 256 x 256 paint canvases,
matched against their exactly placed pictures. On the 74 that fitted best, the canvas is scaled 1.39 (IQR 0.01) and
centred on the face (x 213.8, IQR 1 px). Like the hair and eyes, it moves up and down with the skull: its top row
sits at 162 + 1.1 x the skull shift (median miss 3 px, 90% within 9). Face shape 14 is no exception: of its four
uploads, the two that fitted well miss by -5 and +1 px; the other two cover little of the face, so their fits say
nothing. Overlaid by eye, the painted features land on the picture's.

**Bald heads.** Bald has no hair silhouette, so the overlap score ranks it last every time (all 18 bald uploads in the
benchmark). 17 of the 18 are painted heads (a cowl, a hood, a helmet) where the paint draws what looks like hair, and
the paint reaches outside the bald skull's outline as often as real hair does, so no offline rule separates them. The
console now tries bald as one more hair candidate and keeps it only if the copy gets closer.

**Paint for painted Miis** (`--paint`, first tried 2026-11-12 on a painted Shrek). After the parts, the copier
builds the same Mii with no eyes, brows, nose or mouth, paints the picture wherever it differs from that (through the
canvas map above), puts the parts back, and then tries each part removed, keeping the removal when the painted
version underneath is closer. Shrek's difference from his picture fell from 84.6 to 28.5; by eye his ear stalks,
lashes, brows, eyes, nose and cheek lines all match. What went wrong on the way:

- Paint over the whole picture took his shirt collar too. Paint now stops at the jaw: below the face's widest row
  only inside the face outline (clothes are never painted under a chin).
- Paint worked out against the full build only covered where the picture differed from our parts, so taking a wrong
  part off left holes in the painted one (the score still said "better"; by eye it was worse). Against the
  blank-faced build the painted features are whole.
- Left: a second chin line where the picture's face shape (8) differs from ours (7) and its jaw gets painted.

Then on two more painted uploads (Jessie, Vanellope): eyes, brows, lips, earrings, blush and hair sweets all carry
over. Their collars still got painted, because the picture's chin sat above every likely face outline's, so paint
also stops below the picture's own chin (up the middle from the shirt, the first face-coloured row). A ponytail
running off the canvas side came out as a black box, so shapes cut by the canvas sides or bottom are left out (not
the top, which runs through the hair: dropping that took Jessie's fringe paint). With both, no collar and no box on
either. Still wrong: Vanellope's skin reads too orange, and a faint sliver under Jessie's chin.

**Second round** (2026-11-13, with Vanellope rated 5/10 at most: wrong skin, wrong hairstyle, missing
hair decorations; Jessie close but with clothing in the paint). Causes and fixes, each checked on the console:

- *Tying styles.* Vanellope's side ponytail is a long back hair in tying style 3 (one side; the mirror button moves
  it to the other side). The catalogue's back pictures are all untied, so no ponytail could ever be matched. Every
  long back (54-110) was photographed tied both sides and one side, both ways round (`tiesweep.py`,
  `catalogue/front/hair_back_tie/`; the captures show a default fringe, which is subtracted). Tied hair in the
  benchmark: right first 4 of 22 (from 0), one loss elsewhere. Her copy now gets her fringe and a side ponytail.
- *Skin.* Read from the middle of the face (cheeks to chin) rather than a box low on the face that her painted
  blush filled; and inside the face only near-exact background is left out (pale default skin is 35 from the
  creator's cream, so her face had been dropped as background and her irises voted). Benchmark, with default skin
  counted as 101: 75% -> 79% right, unpainted 75% -> 90%.
- *Clothes.* `paintregion.py`: above the higher chin (each face's convex outline, cut off from the neck by the chin
  line) anything; below it only the hair's own shades beside the jaw, and under the jaw down to our chin only the
  colours just above the picture's chin. Tried on the way and dropped: face-shape outlines, a scan up from the shirt
  (stopped at the neck), a hair-colour rule (long hair under the jaw is a darker shade), "anything but the shirt"
  (let a picture's floor in).
- *Shapes cut by the canvas edge* are left out with thin lines peeled off first: whole joined shapes took Jessie's
  hair and earrings (through the floor) and Vanellope's right eye and cheek (through a hair outline).
- *Threshold* 70 -> 40: soft blush sits about 40 from the skin.

By eye now: Jessie 8/10 (score 68.0; a slightly flat corner where the paint meets the canvas top), Vanellope 8/10
(72.2; face a little long and narrow, ponytail thinner, ears hidden, a few faint outline strokes). Both still start
from a hairstyle or face shape that isn't the file's, and the paint covers the difference: choosing those better
is the next step.

**Choosing the hair** (2026-11-13). On the 158 benchmark uploads with a fringe and back, the right fringe was first
65 times but then hardly anywhere: the re-ranking's top six (what the console tries) were mostly one fringe with
five backs. Now the six are varied (`hairpick.py`: the best, then the best pair for each next fringe), and the hair
mask also takes in the hair's shaded parts that touch its bright part (Jessie's pink hair has a maroon underside,
which the mask missed, so a thin band of fringe fitted best). Right fringe among the six tried: 55 -> 65 of 158;
counting every shaded pixel instead was worse (first pick 65 -> 61). On the console Jessie's real fringe now wins
its trial, and her copy scores 46.3 (from 68.0): by eye 9/10, a short straight edge at the bottom of her hair and
a light patch under her chin left. Mario lost his closest candidate in the change.

The Switch can drop the virtual controller (after sleeping) and show its "Press L + R" screen; the copier now
recognises that exact screen and attaches a fresh controller, then A, and stops on any other screen.

**Which side a one-side tie goes** (console test 2026-11-13, fringe 81 with back 93 in all four mirror states): an
unmirrored one-side tie puts the ponytail on the picture's right, and the fringe's mirror doesn't move it. Two of
the tie captures (backs 60 and 93, from the capture script's check run, where its mirror count went out of step)
were labelled the wrong way round, so Vanellope's ponytail came out on the wrong side; one-side captures are now told
apart by where the ponytail is. With that, her copy gets her file's exact hair (fringe 81, back 93, both mirrored,
tied one side) and scores 30.8 (from 72.2): by eye 9/10, chin a little long, ears hidden, a faint stroke by the left
ear. Shrek on the same code: 29.1, 9/10 (a second chin line).

Unpainted copies on the same code (2026-11-13): Michael Jackson's hair exact; Peter Griffin and 70440 close (about
6/10); Mario and Gandalf poor (about 3/10): a tied ponytail won the console trial where a cap brim or long hair and a
beard fill the sides, Mario's cap has no hairstyle to match, and Gandalf's beard wasn't found.

**The photo route doesn't need the shift.** It lines a photo up by the eyes and chin, and the hair moves with the
eyes, so hair against the eyes stays where it was measured. Shifting it anyway (tried 2026-11-12 on 163 photos)
changed the hair on 27, and by eye 7 got worse (balding men gained hair, a bob went shaggy) against 1 better, so it
was taken out. What does change is the eye-to-chin length (up to 15 px of 150), which the photo route takes as the
same for every face shape; untested.

**Colours and extras** (2026-11-17, `--parts --extras`). Facial hair has its own colour (default dark), so
Gandalf's grey beard drawn dark lost to none: the console now tries the hair's colour and the beard's own vote
(`portbeard.colour_vote`), and his beard lands in his file's exact grey. The beard goes in before the mouth is
chosen (Mario's open dark mouth matched his black moustache better than his own mouth while the moustache wasn't
there yet). Eye colour (252 of 370 uploads set one, never set before) is voted from the picture's iris inside the
catalogue eye's shape (`porteyecol.py`): with the file's eye option it beats the default on 214 benchmark uploads (66
nearer against 42 further); a console check on the eye box got Mario's blue wrong, so the vote is used as it is.
The extras (lashes, lids, bags, make-up, cheeks, wrinkles) are each tried on the console and kept only if they gain
3% on their own area and don't lose on the whole head (without that rule Gandalf gained lashes and blush he hasn't
got). Every console render is now saved (`copies/<id>/trials/`, with the placed picture) so scores can be tried
offline on real renders.

Seven copies on that code, against their files: nose right 4/7, eyes 2/7, mouth 0/7, brows 0/7, face shape 0/7.
Where the right option was among those tried, the part score chose it 6 times in 17 (eyes 2 of 6, mouths 0 of 5).

**Each candidate at its own sizes** (2026-11-20, `--fitted`). The reason the right part lost: the trials compared
every option at its default sliders, and in the uploads almost every part has moved ones (29 of the 32 eyes, brows,
mouths and noses of 8 test Miis), so the right option at the wrong size lost to a wrong one that filled the same
area (50934's eyes are two sizes up; 74064's mouth three down). `portsliders.py` now reads each candidate's sliders
from the picture: its catalogue picture slid over the picture at every size and stretch the sliders allow (and the
swept eye rotations), the best fit giving size, stretch and rotation, its place giving height and spacing (the
console-measured steps in `config/part_geometry.yaml`). Against the files' own sliders on 120 benchmark uploads with
the right option given (exact / within one step):

| | size | stretch | vertical | spacing | rotation |
|---|---|---|---|---|---|
| eyes | 54% / 66% (default 40%) | 50% / 77% (43%) | 40% / 68% (20%) | 45% / 66% (33%) | 79% / 93% (62%) |
| mouth | 77% / 87% (16%) | 16% / 31% (16%) | 51% / 76% (38%) | | |
| nose | 70% / 80% (25%) | | 42% / 62% (25%) | | |

Two fixes got the eyes there: the skin colour is taken from the cheeks (over the eyes' box blonde hair could be
the commonest colour, and the whole face counted as ink), and a small pull towards each default (most uploads leave
stretch and rotation alone). An overlap measure instead of correlation was worse. Brows fit worse than leaving
their defaults (always the smallest size, often the hairline taken for the brow), so they stay at their defaults.

On the console each part is also pictured once with none (so a score can be tuned on what the part itself draws).
First results: 50934's own eyes (option 14) now win clearly, 72 against 81-98 (they ranked 5th of 6 at default
sizes), with four of five sliders exact; her mouth (10) wins 79 against 85-92 (2nd before). 74064's mouth and nose
are right with their sizes exact. By eye 50934 went from about 2/10 to 6/10. What's left is mostly the shortlist:
the right brow and nose weren't among the six tried. On the benchmark the right brow is in the ranker's first 10 for
59% against 31% in the first 6 (mouths 78 against 69%, noses 88 against 81%), so fitted runs now try 10 brows, mouths
and noses and 8 eyes. Ranking by the slider fit's own score was better only for noses.

Two more things the copier never set: **ears** (231 of 370 uploads show them; a new Mii has none), now tried like
the extras; and **the mouth's colour** (101 uploads; lipstick), read where our fitted mouth draws on the console
(its render against the same build with no mouth), leaving out skin, teeth and outline (`portpartcol.py`): exact on
both copies it was tried on (50934 peach 72, 74064 red 39). Brow colour read that way wasn't right (black, the
commonest brow colour, is left out with the outline), so brows keep theirs.

Later the same night, from the first fitted copies:
- **Eyes shortlisted by the fit's score.** On 29 benchmark uploads the right eye was in the ranker's first 8 for
  24% (first 16: 34%); ranked by the slider fit's own score it's 59% (76%). Fitted runs now try the fit's first 8
  and the ranker's first 2: on the 8 test pictures the right eye is among them every time (Jessie's 61 was missed
  before). Noses and mouths merge the ranker's first 6 with the fit's first 4 (nose 24, an outlined circle, was
  the ranker's 31st of 31 for 50934). The best two eyes then get their size, stretch and height a step either
  way on the console (similar eyes were within 2 of each other).
- **Eye colour where our eye draws**, like the mouth's: the file's colour on all four copies where the right
  eye was chosen (Gandalf's blue 66, where the iris vote said grey), unless the iris is very dark (left out
  with the outline, so its grey shading was read: 70440), when the iris vote decides.
- **Gandalf lost his beard** on a slightly different placement: the beard reader's picture area depends on the
  face shape's chin, and with shape 8 the overlap fell from 0.61 to 0.20. Reading with the candidate face
  shapes wasn't enough (his were 8, 7 and 5, all about 0.2), so it now reads with every face shape and keeps the
  clearest: 0.46 with shape 14, his file's own face shape (0, 1, 4, 10 and 15 read 0.42-0.45, the rest about 0.2).
- **Mouths**: the ranker's first 6 with the fit's first 4 put the right mouth among the 10 tried for 82% of 92
  benchmark uploads, against 78% for the ranker's first 10 alone. For brows neither the fit nor a merge beat the
  ranker (first 10: 57%), so they stay as they are.
- **Mouth sizes** get only a light pull to the default (84% of uploads move them; Shrek's 3-up mouth lost to it).
- **Ears** are scored on the ear areas, and may cost the whole head 0.5 (70440's own ears gained 8.6% on the
  ears and lost 0.18 on the whole). Peter Griffin got pointed ears where his file has normal ones.
- **No brows** is tried too (Peter Griffin has none).
- Tried and dropped: the pale-skin fix in the ranker (noses first 6: 77% -> 74%; it stays in the slider fit,
  where it helped), brows painted clear of hair and eyes before fitting (only 16 of 200 uploads have brows
  clearly visible; too few to trust either way), and judging face shape by the jaw's outline on the render
  (ties on half the copies).

By eye, fitted copies so far: 50934 2 -> 6/10, Peter Griffin 6/10 (eyes, nose and mouth all his; glasses and
chin missing), Freddie (70440) 5/10, Shrek 6/10 (lashes missing: extras weren't on), Mario 5/10 (the cap has no
hairstyle), Gandalf 3/10 (no beard on that run).

Morning runs with the extras on as well (2026-11-20): Vanellope (50934) about 7/10 by eye (her eyes and eye
colour, mouth, blush, lashes, and much closer brows; wrong: a chin line she hasn't got, tiny pointed ears), Gandalf
6/10 for the eyes alone (his own, in his blue) but still no beard on that run. Two rules changed from them:
- Over every fitted trial group where the file's option was tried (23, from 8 Miis, before the eye slider steps),
  the part score ranks it first 16 times (70%), against 6 of 17 (35%) at default sliders. A score over just the
  area the parts draw (against the build with the part off) was no better (15 of 23), so the part box stays.
- In fitted runs the lowest score wins outright. Keeping the first candidate unless another beat it by 0.3 kept
  Vanellope's nose 15 (85.99) over her own 24 (85.96).
- Ears: under long hair options 1-3 score exactly like none (the hair covers them) and only the pointed ears (4)
  poke out, so they win whenever the picture shows any ear (Vanellope, Peter Griffin). Not fixed yet: ears
  probably want their own size and height first.
- The extras are still tried at their default sliders, so Gandalf's own wrinkles (7) scored worse than none. Their
  slider steps aren't measured yet (config/part_geometry.yaml has eyes, brows, nose, mouth and glasses only).

Evening of 2026-11-20 into the 21st:
- **Gandalf's beard lands** with every face shape read (overlap 0.61 this placement; kept in grey, 116.7 against
  124.8 with none), and his eyes are his own in his blue: about 5/10 by eye (his wrinkles and big nose missing).
- **Eye candidates in the picture's colour.** The colour read where the first fitted eye draws is now used for
  every eye candidate (Jessie's were all drawn black and her own eyes lost by 1.4; read that way her blue 46 came
  out exactly, even on a wrong eye).
- **Ties between lookalikes** (Jessie's nose 5 against 1, mouth 23 against 27): over the 27 saved fitted groups the
  lowest score, the old 0.3 margin and "within 1-2 of the best, the ranker's earlier" all pick the right option 16-17
  times, so the rule isn't the problem; lookalike options are within the score's noise.
- **Hair shortlist**: trying 9 or 12 hairs (up to 3-4 sets) instead of 6 found the right hair for no more uploads
  (16 of 49 either way): when the ranker misses, it misses far. Hair needs a better ranker, not more trials.
- **The extras' slider steps measured** on the console (`geomx.py`, practice/geom/<part>.json): wrinkles, lower-face
  lines, eye bags, eyelids, both lashes, make-up and ears (cheeks' default blush was too faint to measure). Reset
  puts an extra back at its own option's natural place (wrinkles 7 sit at height 20 on the 0-23 scale, not the
  map's 9), and an extra's slider settings carry over when its option changes. Reading the extras' sliders from the
  picture with those steps was worse than leaving the defaults (wrinkle height off by 9-14 steps; the files mostly
  leave them at 0), so the copier doesn't (`PC_XFIT=1` turns it on).

Night of the 21st, on six uploads the copier was never tuned on (picked at random: Miku, a cat girl, a clown,
Isabelle, Darth Vader, Spider-Man):
- **Placement broke on new pictures.** The face landmarks gave scale 0.2 (the cat girl's frame was all ear) and 0.55,
  and the outline aligner stopped at its limit (1.47), where good placements are about 0.9-1.1; the two copies made
  on those were meaningless. Now a scale outside 0.75-1.45 (landmarks: 0.65-1.6, see below) falls back to the outline's, else to the picture centred at
  scale 1, and the refinement on our render searches wider (span 0.3, shift 80). Isabelle's picture is a small
  full-body shot that needs about 2x, outside that range: not handled.
- Miku's copy (placement within range but the hair pulled the scale) got only her hair and skin colours right.
- **Face shape on the chin**: the file's shape won all 9 saved pairs from the first 8 copies on a chin-only score
  (the whole head: 4 of 9), so fitted runs now judge face shape there and try 5 shapes. On the cat girl (bad
  placement) it didn't hold.
- No nose is tried now too (Miku and the cat girl have none).
- **Isabelle** (placed centred at scale 1; her head and eyes then lined up with our render): about 2/10. No nose,
  skin and hair colour right, but her hair and skin are one colour, so a fringe over her left eye cost almost nothing
  and won (hair 97). **Hair that hides an eye the picture shows is now rejected**: after all the hair trials, a
  candidate whose render leaves an eye box (our first guess's default eyes) with under a tenth of that box's most dark
  ink among the candidates, where the picture's box has some, isn't taken. Of the 12 saved copies' hair trials only
  her two fringes fell under 0.39 of an eye's ink (they left none), so it touches nothing else.
- **Darth Vader**: about 4/10. Hair (none), eyes (62) and the dark skin right; his helmet is paint. He has no mouth or
  nose; the copy gave him both.
- **The clown** (rerun; outline stuck at 1.47, so centred at scale 1): about 2/10. Skin and hair colour right, but her
  eyes ended up under the fringe: the hair was fine when chosen (eyes 68% visible), then a longer face shape and the
  eye sliders moved the eyes up under it, and a hidden eye scored best in the eye box. **Eyes drawn under the hair are
  now not taken** (first guess, candidates and slider steps): against the render with no eyes, a hidden eye changes
  no pixel on the head, the smallest visible eyes on 14 saved copies change 150 or more (50934's eyes 2 were hidden
  too).
- **Reruns with the placement fallback**: the cat girl about 3/10 (skin, hair colour, make-up, blush right; tiny eyes
  pushed apart), Miku about 6/10 (was poor: teal twin tails and fringe, brows, no nose; black eyes for her teal 61),
  the clown still about 2/10 (the eye rule fired, but the eyes it kept sit at spacing +10, peeking out at the sides of
  a too-long fringe). Spider-Man about 5/10 (red skin, no hair, the big white eyes read as his mask; a beard misread
  from the web lines).
- **True placements for the new pictures** (exact copies from the files, no paint, shot in the creator face forwards
  and discarded: `truthmk.sh` / `truthshot.py` in the scripts folder). True scales 0.87 to 1.36 (8 pictures with a
  good match; Isabelle's small full-body shot didn't match), the face centre always near the picture's middle (x 0.45
  to 0.52 of its width). Errors (eyes and chin, catalogue px) after the refinement on our first render:

  | picture | true scale | from the outline | from the centre | from the landmarks |
  | --- | --- | --- | --- | --- |
  | cat girl 46860 | 1.15 | 19 | 37 | 249 |
  | clown 54179 | 1.36 | 129 | 29 | - |
  | Miku 75898 | 0.92 | 27 | 29 | 29 |
  | Vader 71353 | 0.87 | 64 | 16 | - |
  | Spider-Man 47951 | 1.00 | 10 | 11 | - |
  | 70440 | 1.21 | 21 | 19 | 21 |
  | 73942 | 1.00 | 3 | 4 | 3 |
  | 73961 | 1.00 | 10 | 9 | 9 |

  The refinement's loss can't choose between starts (lowest loss picked the cat girl's 0.14 landmarks, 250 px off),
  and refining again on the finished copy helped three and hurt two (the clown 29 -> 60). So the centred start stays
  the fallback.
- **The loss is right when the render is close**: 18 more truths shot (all exact copies, discarded; 22 in
  practice/shared/truth, two whose truth match failed: 51863, 53506). Refining against the exact copy's own render
  from the centred start lands within 0.9-2.4 px on all four checked before the run was stopped (45779, 46860, 46867,
  47951; the cat girl 37 px with our first guess). So placement error comes from our first guess looking unlike the
  picture (mostly the hair), not from the loss. Next: refine again once the hair and face shape are closer, and
  finish this check on the rest (`evalplace.py`, outlines cached in place_cache.json). Silhouette overlap of skin and
  hair (instead of the colour loss) was worse.
- **Finished on all 22** (16 with a good truth match; 51863, 53506, 79129, 83129 and 97266 matched at a nonsense
  ~3.45): refining against the exact render lands within 2.7 px from the centred start on 14 of 16 (68044 and 99398
  went wrong) and within 1.2 px median from the landmarks (13; only the cat girl's 0.15 failed). True scales run 0.71
  to 1.50, so the landmarks' range is now 0.65-1.6 (it was 0.75-1.45, which would have thrown away 83398's 0.71 and
  99398's 1.52); the outline keeps 0.75-1.45.
- **No mouth** (50 of 370 uploads) is not tried: scoring the saved "mouth 0 none" renders, none would have won on the
  cat girl, Isabelle and 73942 (all with mouths) and still lost on Vader. No nose wins where it should (cat girl,
  Isabelle) and hasn't wrongly won.
- **Brows: none wins too often** (5 of 9 runs, 4 of them over the right brow in the shortlist): our brows stay at
  default sliders and a brow in the wrong place costs more than none. Fitting the brows' sliders is still worse than
  the defaults with the hair and eyes painted out (81 uploads: vertical exact 11% against 14% left at default, spacing
  9% against 51%), and the picture's brow ink above the eyes doesn't tell no-brow files apart (18% of files with brows
  show none there: a brow takes the hair's colour and is painted out with it). 95 of 370 files have no brows, so none
  stays.
  Wider shifts in the brow score (to ±48, ±32 px) changed no ranking. So none must now beat the best brow by 3 to win:
  the four wrong wins were by 0.07 to 2.5, and a brow of about the right shape looks closer than none on a face that
  has brows (Peter Griffin, the one no-brow file among them, never had none first anyway).
- Brows by blob shape (Hu moments of the picture's brow with hair and eyes painted out) were worse than chance
  (first 10: 13% against the ranker's 53% on 101 uploads): the picture's brow can't be cut out reliably.

Night of the 22nd, the hair shortlist (offline first, then the console):
- **A fairer yardstick.** Scored by "is the file's option on the shortlist", short backs (options 0-4) look like
  misses, but from the front they barely show. So each hair is now scored by how alike it looks: overlap over union
  of the file's hair and the best shortlisted hair, both from the catalogue's front pictures (1 = the same). On the
  214 benchmark uploads with exact placement (the Features screenshot), with bald added as the console does: a
  look-alike (0.9 or more) on the shortlist for 90, and for 35 of the 47 with under 5% face paint. Painted uploads
  score low by the file because their hair is often painted on, so the unpainted ones are the fair test.
- Trying 9 hairs instead of 6 still adds nothing (96 either way). When the ranker misses, it misses far.
- **Beards and sunglasses spoiled the skin estimate**, so the face became "hair". Skin was the median of a box from
  the cheeks to the chin. With a beard that box is beard, and the real skin then counts as hair colour (four bearded
  men's true hair ranked 50,000th or so). The hair masks now take skin as the commonest colour in a band from just
  under the eyes to the mouth (catalogue y 365-420, x 135-295), leaving out near-black pixels (pupils, black hair,
  ink). A band at eye level picked sunglass lenses (49111); one higher took the eyes and blush. Face shapes keep the
  old box: the band made them worse (right shape in the first three 131 -> 110 of 214).
- **Pale blond hair close to the skin** was read only by its shading. When the colour mask finds under half of
  the head's outline (everything not background or face), the outline is added, less the chin area (a beard isn't
  hair). The outline's own face-finder now uses the same band.
- Together (HAIR_SKIN, HAIR_BAND, HAIR_MASK in porthair.py; the old way: `HAIR_MASK=colour HAIR_SKIN=box`):
  unpainted look-alike on the shortlist 35 -> 41 of 47, the first try a look-alike 30 -> 37, mean 0.904 -> 0.963.
  On all 214: 90 -> 96, first 67 -> 74. Hats are still read as hair (Mario, Luigi, a straw hat): a parts-only copy
  can't draw them.
- **On the copier's own input** (uploaders' pictures, placed as the copier places them) the same shortlist is much
  weaker: the first try a look-alike for 4 of 57. With the true placement (16 truths) the shortlist's best look-alike
  averages 0.85, from the copier's first placement 0.76. Tightening the placement offline against the first hair's
  catalogue picture was unreliable (errors grew from 2 to 69 px on Spider-Man), because that picture's blank face is
  unlike a painted one. On the console render it works (see the 21st).
- **So the hair is now picked a second time** after the placement is tightened on our render: the shortlist is read
  again there, the hair already tried is scored again on its saved render, only new candidates go to the console,
  and a change must win by 0.3; after a change the placement is tightened again (`--no-hair2` turns it off). Offline
  on the 14 saved copies' tightened placements the best look-alike went 0.76 -> 0.82 (52600 0.63 -> 1.00, 48332
  0.37 -> 0.82; the painted cat girl 0.50 -> 0.35).
- **Placement range by picture size.** Scale is picture px per catalogue px, so it depends on the picture's size.
  Mario's picture (48332) is 254 px tall: no landmarks, the outline's 0.62 was thrown out by the range check of the
  21st, and the copy started centred at scale 1, far too big a face for the picture (score 274 against about 130 for
  a fair copy; nothing could be read). Judged as scale x 500 / picture height, the 16 truths run 0.92-1.62.
  Landmarks are now kept from 0.75 to 1.8 on that measure (rejected: the cat girl's 0.20, two at 0.41 and 0.55; kept:
  Miku's 0.80, 24 px off). The outline aligner is no longer used (on five cached truths it gave 0.35-0.72 where they
  are 0.92-1.19). With no usable landmarks the copy starts where a face usually sits for a picture of that size
  (the truths' medians: 1.15, face centre 0.50 across and 0.57 down), then the wide refinement. Refined on saved
  first renders, that start ends about level with "centred at scale 1" on eight normal-size truths (3.9-37 px
  against 3.9-37 px), and doesn't fail on small or large pictures the way scale 1 does.
- **When the fit makes a part worse**, its default sliders are kept. On 52600 face shape 12 won on the chin (the file
  has 8; a jowly double chin) and the fitted sliders then made the file's own mouth (5) score 91.8 against 75.2 at
  its defaults, so mouth 44 won. Of 84 saved part stages only that run's mouth and eyes did this. Now if an option's
  default render beats its fitted one by 0.3, it's rebuilt at its defaults and kept if that repeats.
- **Face shape has been wrong in all 15 fitted runs** (8 of them picked a short-skull shape, 10-15, where the files
  use 0-9 bar two). Mostly because the file's shape wasn't tried: the five come from the outline at the first
  placement, and held it for 6 of 14 saved copies. Read again at the tightened placement (as the hair now is) they
  hold it for 9 and put it first for 4 (2 before); passing the hair's head shift too gave 9 and 1, so it isn't. The
  copier now re-reads them there (`--no-face2` turns it off). Where no skin is found in the face box (Mario's
  moustache, the clown's white face) every shape scored 0 and the order was the numbers backwards; the ranking now
  retries with the skin from the band under the eyes (benchmark first 57 -> 58 of 214, top three unchanged; at the
  tightened placement the file's shape is then in the five for 10 of 14). Where the file's shape was tried (74064, 51863) the chin
  score still chose another, so the console's face-shape score is the next thing to look at.
- **A fit can match the wrong thing**: Gandalf's closed eyes (66, a thin line) were fitted 9 steps up, onto his
  forehead wrinkles, at every face shape; the default sliders scored better and were kept (the safeguard above).
- **Face shape scored on the jaw's skin outline** instead of the chin's colours: 100 x (1 - overlap over union) of the
  picture's skin and our render's, from the eyes down (skin found by colour in each picture separately). On the
  saved face-shape trials where the file's shape was among them (10 runs), it picked the file's shape 8 times, the
  chin's colour score 7 and the whole head 2. Of the three runs that tried five shapes, 2 against 0. The margins are
  small (often under 1), so this is a modest gain. `PC_FACE=chin` brings back the old score.
- **Facial hair pieces are also tried alone.** Mario's moustache (11) won on the 20th. With the new start the read
  added a beard (6), the pair lost to none (252 against 242) and he got neither. When the read has more than one
  piece, each is now tried on its own too.
- **Mario with a start that fits his picture** (scale 0.59, not 1): his own eyes (13) and mouth (4) this time, thick
  brows, but no moustache (above) and a bowl of hair under the cap; about 4/10, the 20th's copy about 5/10.
- **On the console** (22nd, `--parts --fitted --extras`, against each picture's copy from the 20th-21st; scored by
  eye): Peter Griffin 52600 about 5 -> 7/10 (the file's hair 58, face shape 8, mouth 5 and nose 12; eyes 43 for 42,
  glasses off by default). Mario 48332 about 5 -> 5-6 (his own eyes 13 and moustache 11; a bowl of hair for the cap).
  Gandalf 73961 mixed (long framing hair and a moustache now, but amber eyes, where they were blue). Freddie Mercury
  70440 mixed (the short hair now, thick brows; sleepy eyes and an orange lip). Jessie 74064 slightly better (face
  shape 4 right for the first time, longer back hair; eyes still closed). The clown 54179 about 2 -> 3 (her own eyes
  24 now show; an orange beard won by 1 on her white painted face). Miku 75898 about the same, 6/10 (face shape 4
  right now; a nose she hasn't got). Eyes are now the weakest part: closed or sleepy eyes win on several faces.
- **Eyes, checked (22nd, day):** the console's eye score is not the weak step. On 21 saved runs where the file's eye
  was among those tried, it won 13 times; scores on the white-and-ink maps (13) or on edges (12) did no better. The
  shortlist is about as good as its parts allow: on 127 benchmark uploads (exact placement, under 30% paint) the
  file's eye is in the ten tried for 78 (34 of 47 unpainted) with the current mix (the fit's first 8, the ranker's
  first 2); the fit alone 75, the ranker alone 56, rank fusion 72, the overlap ("dice") fit instead of correlation
  45 in the first 8 against 68. The dot, dash and closed eyes (59-70) are 39 of the 127 files' eyes but fill 5.6 of
  the first 8 places; capping them at 2-5 only traded one kind of hit for the other (66-73 of 127). What's left is
  near-ties on the console (Freddie's own eyes 23 scored 104.7, sleepy 67 99.4 after its slider steps) and painted
  eyes (Jessie's file has dots 61 under big painted eyes, so no part matches).
- **Eyes that draw no white aren't tried where the picture shows eye whites.** White pixels in tight boxes round
  both eyes, the picture against each eye trial's render: the good copies' eyes matched the picture (83398 1042 ->
  1008, Mario 1518 -> 1539, Gandalf 445 -> 415); the bad picks drew none (83741 1210 -> 6, Freddie 244 -> 0, Jessie
  482 -> 8). Jessie's and 83741's files have dot eyes (61) under big painted eyes, so their file's eye can't look
  right without paint and a white-eyed part looks closer. With 150-2500 white px in the picture (more means white face
  paint or background: up to 9400 seen; the largest eye draws 1753) on skin that isn't white, the eye shortlist
  keeps only eyes whose own white is at least a fifth of the picture's. On the benchmark it takes the file's eye out
  of the ten tried for about 6 uploads (78 -> 72 of 127), nearly all dots under painted eyes (`PC_EYEWHITE=0` turns
  it off).
- **Four pictures the copier had never seen** (22nd, all of today's changes but the eye-white rule for the first
  three): 83398 (a dark-haired boy) about 8/10, the file's fringe, face shape, eyes and no nose; only thin brows
  for thick and the mouth off. 83741 (purple hair, big painted green eyes over dot eyes) about 3/10: dot eyes, the
  fringe wrong, placement 14 px off. 66316 (red hair) about 5/10: hair, back and face shape right, dot eyes on dark
  make-up. 47093 (teal twin tails; with the eye-white rule) about 4/10: the file's fringe and colours, eyes with
  whites and teal irises (30), but the landmarks put the face at about 0.6 of its true size (scale 0.77 on a wide
  693 x 462 picture, likely thrown by the huge anime eyes); it passed the size check and the refinement can't move
  that far.
- Choosing between the landmarks and the size-aware start by the jaw's skin overlap (offline, before the console):
  it picks the nearer start 10 of 13 times, but it would still trust 47093's wrong landmarks (0.90 against 0.53),
  and its one useful change (83741, 18 -> 8 px) is offset by a loss (66306, 12 -> 22 px). Not used.
- **Face shape and placement are tied together**: a shape with another skull height moves the hair and features
  up to 22 px against a placement tuned with the first guess's shape (Freddie's own shape 11 scored 264 on the whole
  face against 174 for shape 2). Tried on 23 saved face-shape stages, and not used: excluding shapes much worse on
  the whole face (5-20 points) picked the file's shape 5-12 times against the jaw score's 15; the whole face after
  letting each shape's render shift and scale a little, 8. Freddie's jaw pick (13 over his 11 by 0.4) is a near-tie
  within one skull height; his neck shows below the chin in the picture, which a longer jaw matches.
- **Brows can't be read from the picture yet.** Thickness of the darkest mark above each eye (hair and eyes
  painted out): pictures whose files have thick brows measure 6.4 (median), thin brows 0 (nothing found), and no
  brows 7.1 (paint or hair passes for a brow); as a thick-or-thin call it agrees with the file 66 of 104 times,
  less than always saying thick (85). A score over only where brows draw did no better than the box (1-3 of 29
  against 2). Plan in `docs/picture-copier-in-the-app.md`: until brows are reliable, the app should say so and
  offer the brow tab before saving.
- **The eye-white rule on the console** (reruns): 66316 about 5 -> 6/10 (proper eyes 53 with red-orange irises
  instead of dots on dark make-up; her own nose 30 this time), Jessie 74064 4 -> 5 (narrow eyes 37 with blue irises
  in her file's exact colour 46, for closed lines), 83741 3 -> 4 (lashed almond eyes 50 for dots; too small and
  dark), Freddie 70440 his file's own eyes 23 and colour 80, but his moustache lost (below).
- **Placement tightened again after a face shape with another skull height** (`PC_REPLACE=0` turns it off):
  Freddie's face shape 13 moved the hair and features 22 px against a placement tuned on shape 2, the whole-face
  score went 174 -> 262, and his moustache (7, read the same both runs) then lost to none, 271 against 259; on the
  run with the same skull height it won 143 against 159. Rerun with it (the skull height compared with the shape
  the placement was tightened on, not the face-shape list's new first): whole 261 -> 170 after the re-tightening,
  the moustache won (138 against 153), and the copy has his short hair, thick brows, eyes 24 for his 23 in his own
  colour and a toothy open mouth: about 6-7/10, his best (5 before).
- **Extras that never won are skipped** (`PC_EXTRAS_SKIP`, empty to try them all): over 17 runs the lower lines
  were tried 238 times, upper lashes 85, eyelid creases 34 and lower lashes 17, and never kept; about 5.5 of a
  copy's ~60 minutes. Where the time goes in one copy (61 min on the console): eyes 19 min (34 builds), mouths 8,
  brows 7, noses 7, extras 12, hair and face shape 9.
- **Brow heights tried on the console** (`PC_BROWSTEP=0` turns it off): brows go in at their default sliders, and
  on James (74068, about 5/10 otherwise: hair, green eyes in his own colour 44) every brow sat well above his eyes
  where his sit right on them (his file: 3 steps down), so none won by 3.8. The best two brows are now moved up and
  down 2 steps at a time (about 16 px, more than the score's own shift allowance) while their score improves,
  before the no-brow rule.
- **Brow heights on James** (rerun): both of the best two brows went 4 steps down (his file: 3), and brow 7 then beat
  no brows, 78.5 against 81.5; the copy now has brows sitting on his eyes (about 5.5-6/10, was 5), but a curve where
  his angle down to the middle. After the steps of 2, a single step either way is tried too.
- **Brows are a fixed plain brow now** (`PC_BROW`, default 9; empty searches as before). What was checked first:
  - Height isn't what loses the file's brow. On 11 saved runs whose file's brow was tried, every brow's render shifted
    up and down: the file's brow came first in none, at the default height, at the file's own height or at its best
    of -4..4 steps. In the 13 other runs it wasn't in the 10 tried at all.
  - Rotation isn't either. The ranker with each brow's outline also turned -20 to 20 degrees, on 165 benchmark uploads
    with brows: first pick 20 -> 18, top 10 85 -> 75 (files with the brow rotated: 11 -> 9).
  - In files, brows follow the eyes' height (correlation 0.51; brow height = eye height gets within 2 steps 227 times
    of 275, the default 181), but the console's height steps find it anyway.
  - The ranker can't tell the two plain brows apart: where the file has 9, brow 1 ranked above it 26 times of 27.
  - Always one brow beats any pick made so far. As the file's exact brow: 1 is right 34 times of 165 and 9 27, the
    ranker's first 20. By how alike they look (outline overlap with the file's brow 0.5 or more): brow 9 111 of 165,
    brow 1 65, the ranker's first 31. On the 21 console copies with files, overlap 0.51 on average for 9, 0.56 for
    1, and 0.26 for what the copier picked (only 50934 picked better).
  So brows are brow 9 with its height stepped on the console, against no brows (none still needs to win by 3). Two
  brow builds a copy plus the height steps, instead of eleven: about 6 minutes saved. Distinctive brows (Isabelle's 39, thick 36) are lost; the
  app's brow notice covers those.
- **Full-body pictures keep their landmarks.** 45939 (a full-body shot, 229 x 500) had landmarks at 0.70 on the
  size measure, thrown out by the 0.75 bound, and the head-and-shoulders start then read the whole body as a face
  (nothing right). On all six tall pictures with landmarks between 0.4 and 0.75 (48371, 49556, 49562, Isabelle
  51863, 69971, 45939) the landmarks sit on the face. Pictures taller than 1.3 x their width now accept landmarks
  down to 0.4; the bad landmarks seen were on near-square pictures (the cat girl's 0.20).
- **James with brow 9** (rerun): his file's brow, stepped 5 down (his file: 3), scoring 76.4 against brow 7's 78.5
  last run; angled brows sitting on his eyes like the picture's, and his own nose this time: about 6.5/10 (5 two
  runs ago). His brows are thin and black; ours are the default thickness and brown.
- **Freddie with brow 9** (rerun, before the colour rule): his file's brow at its default height (the steps didn't
  move it) for the striped 16 he had, with his nose 17, moustache and eyes 24 again: about 7/10. His brows are black
  in the picture and brown here; with his black hair the colour rule now makes them black.
- **Brow colour** (`PC_BROWCOL=0` turns it off): brows take the hair's colour when that's dark (no channel over
  120), else their default brown. Against the 275 files with brows: within 40 of the file's brow colour 113 times
  (the default alone 64, the hair's colour whatever it is 119 but further off on average, black 95); mean distance
  95 -> 82. 95 of the 275 brows are black (90), 105 the hair's colour.
- **83398 with black brows** (rerun): brow 9 went in black for his black hair and sits visibly where his thick black
  brows are (they were thin, pale and half under the fringe before). But mouth 7 was fitted 5 steps down, onto his
  chin's outline, and won by 0.2: a black line along the chin, so the copy is worse than his 8/10 (he loses his own
  small mouth 3, 100.86 there).
- **66316 (Makima) with brow 9** (rerun): about 5.5/10 against 6. Brow 9 was stepped 3 down (her file: 1) and sits
  dark on her eyes, where the picture's thin brows are under the fringe; her eyes came out red for amber. Over the
  five brow-9 runs the height steps landed 1.4 steps from the file on average; brows simply following the eyes'
  fitted height would have landed 1.2 away, too close to call on five, so the steps stay.
- **Mouths fitted 4 or more steps down are left at the default height.** The fit put mouths at -5, the lowest step,
  144 times in the console logs; 1 of 344 files has a mouth below -3. On the benchmark (true mouth given, 187 uploads)
  21 fits came out at -4 or lower and none of their files was; left at 0, the height is exact 94 times against 88 and
  within a step 153 against 142. (Leaving every mouth at its default height is within a step 154 times but exact
  only 81.)
- **Mouths: the slider fit's own first unless another beats it by 3** (`PC_MOUTHFIT`, 0 for the lowest score as
  before). On 21 console copies with files the fit's first was the file's mouth 10 times and the console's lowest
  score 3; every time the console overrode a right first it was by less than 3 (74064 2.6, 51863 2.5, 74068 2.0,
  83398 0.2, 47093 0.2), and with the rule 8 of 21 would be exact. When the file's mouth was tried the console's
  score still picked it 10 times of 26 (brows: 0 of 11), so the trials stay.
- **83398 with both mouth fixes** (rerun): mouth 7 at its default height scored 115 (100.4 on the chin), the lowest
  was 10 by 0.23 over the fit's first, his own mouth 3, which the rule kept. With his fringe, face shape 4, eyes 24,
  no nose and black brows where his thick black ones are, about 8.5/10, his best; only his light blush is missing.
- **Putting the kept option back between candidates** looked redundant (each candidate sets the part's option,
  colour and sliders after Reset; skipping it would save about 25 builds, 5-6 minutes a copy). On the console, a
  part built A then C against A, B then C gave front views 350 px apart for eyes and 322 for mouths, so it stays
  until a check of the same order pictured twice says whether that's noise (`PC_RESTORE_SKIP=1` skips it).
- **Face shapes: the commonest one the ranking left out takes its fifth place** (`PC_FACECOMMON=0` turns it off).
  On the console runs the file's shape was among the five tried in 10 of 14, and the same five ([14, 15, 1, 0, 4] in
  some order) came up for very different faces: the ranking puts 14 first for 37 of 214 benchmark uploads, and 3 of
  them have it, while 167 use 4, 0, 2 or 1. Trying the ranking's first four and then the commonest of those it left
  out, the file's shape is among the five for 179 uploads against 162, and the jaw score (measured offline on the
  catalogue's bald heads, so only roughly) picks it 96 times against 86; same number of builds. Longer lists (6-10)
  hold it more often but the jaw score then picks it less (75-57), and over all 16 it picks it 11 times.
- **The same check for the other parts** (outline overlap with the file's part, last run of each of 21 console
  copies with files): noses 0.44 for the copier against 0.30 for the best single nose, eyes 0.72 against 0.61, so
  their searches earn their time. Mouths are level: 0.53 against 0.55 for always mouth 10 (exact 3 of 21). They stay
  searched (the mouth's colour and open or closed shape count by eye), but they're the next part to look at.
- **Hair colour on the benchmark** (179 uploads with a hair colour, placed exactly): exact 130; most of the far
  misses are painted faces.
- **The full-body reruns** with landmarks kept: 45939 (Pinkpantheress, full body) from nothing right to about 5/10:
  her file's eyes 53 at its exact sliders, long hair with a fringe, blush; her hair browner than her orange-brown (92
  for 41) and skin a shade off (106 for 107). Isabelle 51863 from about 1/10 (a side fringe over the whole face) to
  about 3/10: a centred fringe in her yellow, eyes and mouth showing; her dog face is paint, so `--paint` is what
  she needs. Her brow 9 was stepped up under the fringe, where it scores the same as no brows.
- New pictures, 22nd-23rd: James 74068 about 5/10 (above); 47200 about 5/10 (eyes with lashes in her file's exact
  blue, her own nose and face shape; a wavy side fringe for long centre-parted hair, tiny brows).
- **With paint** (`--paint`, 83741, the purple-haired girl with big painted green eyes): about 8-9/10 against
  about 4/10 parts-only; green lashed eyes, the fringe's strands and the blush all come from the paint, and the
  eyes and brows parts were then taken off (the painted face looked closer without them). 68 minutes in all.

## Overnight 23-24 November: eyes half a step out, face outlines, hair for painting

- **Eyes half a slider step out.** The eye sliders' vertical step is 8.11 px in the catalogue frame, so a placement
  about 4 px out puts every eye between two steps and the right one loses its lead. The eye search now tries the
  picture moved 0, -4, -2 and 2 px first. On 10 Features pictures (exact parts, before and after): eyes 2 and 5, upper
  lash 1 and 4, highlights 3 and 7, bags 3 and 4, lower lash 7 and 7, brows 2 and 2, lids 4 and 2.
- **Face shape by its filled outline** (face skin with holes filled, neck cut off): the file's shape on 17-18 of 25
  saved runs against 13 of 24. The jaw's score still decides where the outline is broken (over 35).
- **No nose unless one beats none by 2.** Of 50 saved runs, 16 of the 17 whose file has none had a nose winning by
  under 2.
- **Paint:** pieces our parts explain by sitting up to 8 px out are dropped; a drop shadow round the Mii isn't painted
  (Miku's purple rim); pieces beside the jaw that aren't hair aren't either (102748's scarf); the mask round our eyes
  ignores ears put on later (Jessie's earrings).
- **Copies by eye, whole run on the console, /10** (Jessie before the last of these fixes): Jessie 4 -> 8.5, Miku 3 -> 8,
  James 3 -> 7. Uploads never tried before: 73942 7, 102748 5, 71761 5, 45779 3.5, 78187 3.5 (102748 and 78187 ran on
  earlier code). The wrong hairstyle was the biggest fault, on the last three.
- **Raising the price of a lash, lid or bag was tried and dropped.** Leaving one out of the fit costs a true detail
  9,000-51,000, but with the wrong eye shape a false one costs as much (up to 65,000).

## 24 November: hair chosen for painting, black eyes, false beards

- **Paint never shows over hair.** On 11 saved copies, where the paint differed from our build by much, 50-60% of the
  pixels on skin and background took it and 2-20% of those on hair over the forehead. So hair of ours where the
  picture has none can't be put right, and hair we lack can. With `--paint`, the hair round on the tightened placement
  now picks by a score that counts extra hair 1.5 a pixel and missing hair 0.5 (`PC_HAIRPAINT=0` turns it off; bald is
  still judged by the plain score), and tries up to three more hairstyles ranked the same way (`hairpick.paintable`).
  On 25 saved copies' trials: look-alike of the file's hair up on 7, down on 2 (the same for missing 0.4 to 0.6);
  the shortlist's best look-alike on 22 copies 0.739 -> 0.769. Counting missing hair as paintable only over the face
  lost the gains and wasn't used.
- **Solid black eyes were taken for hair.** Where the hair is as dark as the eyes and a strand touches them, a thick
  piece round the eyes joined to no other hair once thinned is now an eye. On 25 saved copies it changes three, and
  frees both eyes on two (71761, 45939; offline both then get their file's eye shape).
- **Eye detail limits.** A lash, lid or bag can't go further than any of the 370 uploads puts it, nor an eye bag
  outside the middle 98 in 100 (and a step). Tighter limits on lids and lashes cost Jessie her own upper lash, so only
  bags have them. Jessie, James and Miku keep exactly the same eyes.
- **A beard must take 4% off the score with none.** Saved runs: real beards 4.3-13%, false ones up to 3.7% (three
  bearded Miis only, so a faint beard could be dropped).
- **On the console** (71761, same picture three times): last night 5/10, the hair fix alone 5.5 (right hair, eyes lost
  to the black-eye bug), with both 8.5: his own fringe, face shape and eyes (62, with its sliders within 2 steps). Still
  wrong: no nose (file 25), the mouth (2 for 3) and a stray mark by the right brow. 45779 with the hair fix alone
  3.5 -> 4.5: his eyes show again; sideburns and black arcs, both fixed since but not yet rerun.

## 24 November, later: alignment with painted hair, noses and mouths on their own pixels, stray marks

- **The picture is lined up with the hair that fits it, not the hair picked for painting.** Painted hair lacks some of
  the picture's, and lining up with it took 45779 from 3 px out to 34. The fitted hair is built for the lining up and
  the painted one put back.
- **Nose and mouth judged on their own pixels** against none (`own_gain`). Noses: the best gain, or none if it's under
  230: 14 of 25 files right, 9 before. Mouths: the fit's first unless another is better by 500 (12 of 25 right); the
  slider steps use it too.
- **The paint isn't kept off the spots of the first guess's nose and mouth,** only off the parts settled on (71761's
  missing nose couldn't be painted).
- **Stray marks:** a lash, lid or bag drawn further from its eye than 98 in 100 uploads put it (and 3 px) is dropped,
  once the fit is finished. As a price inside the search it cost Miku her eyes (486k -> 584k).
- **A piece beside the jaw is dropped only where it's off our Mii** (45779's right scar was joined to the ear and the
  hair behind it, and went with them). Of the saved copies, three change.
- **Strands of the picture's hair are painted up to the eyes,** over the ground kept clear round our brows and lashes
  (45779's middle strand, James's curl). Tried offline on 8 copies; five change, none for the worse.
- **On the console:** 78187 3.5 -> 6.5, 102748 5 -> 9, 45779 3.5 -> 6.5 (before the last two changes).

## Night of 24-25 November: hair that leaves the brows clear, one-pixel eyes, painted faces

- **Eyes settled to the pixel.** After the search, the picture is moved 2 px and then 1 px each way from the best so
  far, and kept where the eyes fit better. On 11 pictures: 50200's brow and 102748's lids and brow become the file's,
  47093 fits 480k -> 440k, no eye shape gets worse (47093 keeps brow 14 for 1 either way; 71761's stretch is a step off).
- **Hair and skin of a like shade** (blonde on tan): a pixel nearer the skin than the hair isn't hair
  (`hair_pixels(..., skin=)`). 83129's eyes were mostly hidden as hair before it.
- **Finer placement** (`finer_place`): scale, turn and position tried again in smaller steps once the eyes are on,
  kept only when at least 9% better and while the fitted hair is still the one on. Offline it was clearly nearer on
  two of the four that pass, about as near on the other two. Not taken on the console yet (83129 3.3%, 54009 nothing).
- **Hair for painting:** hair of ours over the brows and eyes counts three times (paint can't clear it); candidates
  come from three rankings; with a front and back pair, the back gets a round of its own. Where under 20% of the
  hair matches the top colour, the nearest to its commonest shade is used.
- **Faces drawn with paint.** Where the best eyes miss by over 1.4m and the picture's two eyes don't mirror each other
  (`Fit.uneven`, over 600k), no pair of the game's can fit, as theirs always mirror. With `--paint` the face is left
  bare (no eyes, brows, nose or mouth) and painted. The fit alone would also take Mario (1.51m) and Gandalf (2.30m),
  whose big noses and moustaches it counts. Of 28 uploads only 54009's painted wink is taken (885k; the next 418k).
- **Paint up to our own face outline** when the picture's can't be found (54009's mouth was cut off at a row).
- **Cropping:** the app says to crop to the head and shoulders when the face is too small or off centre (71474, a
  full-length photo, couldn't be lined up).
- **Hair read once more where the picture ends up,** after the face shape has moved the head (83129's fringe was read
  only there), and again, with the two best tried before, if the finer placement changes the size by 1.5% or more. The
  finer placement also counts where the hair on has the fringe that fits (James was 3.5% too big and it was refused
  for a different back). With James there was no new hair to try and the finer placement was only 4.4% better, so
  neither was used; with Jessie the finer placement was (9.8% better: brows, lashes and eye shape then right).
- **On the console:** 54009 3.5 -> 9 with the painted face (54 minutes), James 7 -> 7.5 (eyes, lashes, brows and the
  strand right; side hair too long, chin too square: before the line above), 83129 6 -> 6 (brows show; hair still wrong).
  James again in the morning: 7 (mouth and eye height nearer; a lash drawn for the inner end of each brow).
  25 November: Jessie 8.5 -> 9 (eyes, lids, brows and earrings), 78187 6.5 -> 7 (hair outline, spikes and brows; eyes
  too heavy at the inner corners, the top tuft missing).
- **Judging hair by shape more than by colour** (the difference capped where both have hair) changed nothing on 40
  saved copies (look-alike 0.642 -> 0.642-0.644). On most the file's hair isn't among those tried.
- **Tried and dropped:** stepping the eye's size and stretch while the parts laid out round it are fitted again each
  time (James's own eyes are stretched 3 more than the search's). Better from his finished eyes (702k -> 662k), but as a
  step inside the whole search worse (702k -> 723k), and no different for Miku. The search at a smaller picture, where
  the file's eyes do fit best (631k), ends no lower (733k and 745k), so the size can't be picked that way.
- **Tried and dropped:** rebuilding two or three eye parts together (83129 577k -> 570k and the same false lash; 47093
  and 78187 worse).

## 25 November, later: mouths and noses by their colours

- **What was wrong.** Mouths and noses were matched by outline only. 73942's white-toothed smile never made the
  shortlist; 102748's scar passed for a nose sitting between the eyes (rerun 9 -> about 7.5 for it).
- **The mouth's and nose's slider steps** in `config/part_geometry.yaml` were rounded (measured on a 9 px mouth). On
  about 300 saved console renders a size step is 0.1545 and a mouth's stretch step 0.12 of the default, about a fixed
  point (214, 437 for mouths; 214, 389 for noses, in the copier's frame).
- **The lip button** was never pressed: 66 of 320 files have it (21 of mouth 29's 22: just its wavy line). On the console
  the game remembers it for each mouth, through Reset, colours and choosing other mouths, on the same Mii. Every mouth
  was pictured with it pressed (`tfb copy-setup` takes them: "lips", 52 pictures).
- **Upside-down mouths** (turned 16 steps): 23 of 320 files, never tried before.
- **`mouthnose.py`** lays each option's picture over the face at every size, stretch and height, with the lips both ways
  and upside down, and compares colours (capped) with bare skin, inside the face, with a pull towards what 370 shared
  files use. Noses go no higher than 4 steps up. On exactly placed uploads:

  | | File's first | Among the 10 tried |
  | --- | --- | --- |
  | Mouths, before (187) | 74 | 135 |
  | Mouths, now | 99 | 166 |
  | Noses, before (108) | 48 | 92 |
  | Noses, now | 76 | 105 |

  The copy tries its first 5, the ranker's 2 and the slider fit's 3, at its sliders; the settled mouth is also tried with
  its lip button the other way, in the mouth colour chosen. Lips are still pictured in their default orange (a third of
  files colour them).

## Open questions

- Portraits are lit and posed differently: the creator's front view is the closest match, island
  photos less so. Measure how well step 4's comparison picks the right part on rebuilt Miis whose
  file is known, before trusting it.
- Separating paint from parts in a portrait: where paint covers a part, the part can't be seen, and
  the paint layer then has to carry it.

### Hair from the outline alone (tried 2026-11-08, not used)

The first test of reading a part from a portrait with no panel: hair sets, by the outline of the
hair-coloured pixels against the catalogue's front pictures of all 245 sets. A single scale and offset
was fitted, taking the strip to the catalogue frame.

- Of 21 portraits whose hair is a set, with no paint and the hair colour read right, the true set came
  first 7 times and in the top 10 about half the time.
- The Features panel gets hair right about 93% of the time, so this only matters for pictures with no
  panel.
- What it would need:
  - Line up each face, rather than one fixed offset.
  - Handle fringe-and-back combinations, which most uploads use.
  - Check against more known answers than the 45 portraits that use a set.

## 25 November, evening: blush by its colours, and three checks on the console

Scored by eye on finished copies: 73942 7 → 8, 102748 7.5 → 9, 83129 6 → 8.5.

- **Mouths and noses by colour** on the console: in all three the file's mouth and nose (or none), their sliders exact or
  one stretch step out, with nothing tuned on them.
- **The late hair round** found 83129's own fringe and back (24 and 8) once the face shape had moved the head; every
  earlier round had neither.
- **A second eye search starts from the first one's eyes too.** 73942's first search had the file's eyes with its own
  sliders (34); the picture was lined up again and the second search took others from a worse start (548k; from where
  they were, 509k). Not yet met on the console.
- **Face shapes are judged again on the finer placement**, from the pictures already taken. 102748's own (4) lost to 0
  by 10.3 to 11.9 while the picture was 2% too big, and wins by 12.1 to 13.5 afterwards. Not yet met on the console.
- **Blush by its colours** (`cheeks.py`, "blush in black" in copy-setup, 8 pictures). Each option is pictured in black,
  which gives how strongly it covers the skin (20% to 71%), and unrolled off the round head (a cheek moved out gets
  narrower and is cut by the jaw); 36 pictures of one option gave the slider steps. The colour is the one that fits
  best seen through the cover. On 88 uploads with blush the file's option came first 48 times and in the first three
  73; before, the copier kept a blush on 2 of about 40 tries because it only tried each at its default place. The console
  keeps the closest of three if it takes away at least 12% of the difference where it draws. 83129, whose file has
  none, kept none.
- 34 of the 191 files with cheeks use the solid one in white, up at the eyes, as eye whites.
- Make-up and face lines by the same method weren't good enough to use: the file's line came first 13 times of 53 and 13
  of 45, its make-up 26 of 84.

### The hair by its own lines (25 November, night)

45779 scored 7 (6.5 before), with a bowl fringe: its file has fringe 26, which leaves the forehead bare, and paints
strands over it. By its outline 26 was in none of the lists (`hairlines.py` is the answer).

- A hair's strand lines and shine don't depend on its colour or on what's painted round it. Every fringe and one-piece
  hair is ranked by how well its lines match the picture's, at five heights, three widths and three sizes (1 second).
- On 214 uploads the file's own was first for 107. The old lists held it at all for 71 of the 158 with a fringe.
- With a lead of 0.08 the first was right 90 times of 90, and 78 of 78 with the pictures up to 7 px and 5% out of place:
  then, when the copy is painted, it's taken whatever the score says (unless it hides an eye).
- Otherwise its lines count: on 44 saved copies' hair trials, 110 x the lines above 0.4 off the score picked the file's
  fringe or set 21 times of the 22 it was tried, against 15.
- 57 of the 158 files have only a bare hairline (fringe 0 or 1) under a head of painted hair. Nothing reads those yet.
- Not yet met on the console.

### Make-up that was really hair (25 November, late)

The hair read by its lines gave 45779 her own fringe and back hair on the console (26 + 4). Then, in both of her
last two copies, her painted strands over the eyes were read as make-up in her hair colour, which left a grey wash over
her eyes. Each make-up option is now skipped when at least half of the area it would be read from is the picture's
hair: pixels in the hair's colour that join up with the hair. Her three options measure 0.55–0.70 on that test. The
seven saved copies whose files really have make-up all measure 0.41 or less. 68813 (26 November) is an exception: it
measured 0.58–0.74, but her file's make-up 1 is moved 8 steps up into her painted hair, where its default position
would never have matched it. `PC_MAKEUP_HAIR=0` turns the check off.

### Painted hair over a bare hairline (25 November, late)

87 of the 214 uploads paint their hair over a bare hairline (fringe 1, 0 or 40), so no fringe's strand lines fit
them. When the best lines score is under 0.25, the late hair round keeps the chosen back and swaps the fringe for
bare 1, and the paint draws the strands. Offline, 33 of the 37 pictures that low are bare in their files, and the
hair's likeness to the file's went from 0.418 to 0.555 (0.485 to 0.521 on the other four). `PC_BARE=0` turns it off.
Not yet proven on the console; 68813 (fringe 0, lines 0.16) is the first in the queue it applies to.

### Brows fitted to painted strands (26 November)

66316's eye fit drew red brow 33 at vertical −8 and spacing −3, which joined both brows into one U on her nose: brows
take the hair's colour, and her painted red strands between the eyes, with their soft pink edges, looked like brows.
Barring those slider values only moved the brow elsewhere. Instead, for hair that isn't dark, the eye fit now leaves
out strands of the hair's colour that join the hair, widened by 2 px for their edges. Offline, 66316 then gets her own
eyes (23, against 52 on the console) and only a tiny brow, and Jessie's eyes and brow are unchanged. Dark hair is
left alone, because its strands can't be told from lashes and brows. `PC_EYE_STRANDS=0` turns this off.

### A first mouth that is worse than none (26 November)

The mouth rule keeps the fit's first mouth unless another is better on its own pixels by 500. On the console, 45779's
first mouth (4) scored +346 against no mouth at all, so it drew more that the picture doesn't have than it matched,
while her own mouth (16) was the closest at −123. A first mouth scoring worse than no mouth is now dropped for the
closest one. Across the six console copies with these numbers, this changes only 45779's mouth, to her file's.
83741's own mouth (4) was also the closest, but by 103, and 68813's wrong closest won by 109, so the 500 stays.

### Open: a brow hidden by our own fringe (26 November, tried, not kept)

50934's left brow touches her fringe strand, and our render's strand (face shape 4, against her file's 7) reaches
about 30 px lower than hers. The eye fit counts our own hair as hair, so the brow was hidden from the fit and only a
thin brow 9 went in, where her file has a bold 24. Tried offline: round the eyes, our own hair hides a dark patch only
where the picture also has a thick piece there. The brow became a bold 26, but two of her eye sliders moved one step
off her file's, where all five had been exact; Jessie was unchanged. Not kept: it is no clear gain.

### Skin in no palette colour (26 November)

99398 is a green alien face, and the copier gave it white skin 0 where its file has green 25: under 2% of its face
box was near any palette colour, and those pixels (edges, highlights) voted white. When under 5% of the box matches
any colour, the skin is now the palette colour nearest the box's commonest colour, as painted hair already was. Of
the 30 saved copies only two are that thin (the next matches 15%): 99398 goes from white to light green 5, and 71353
from white to dark teal 95 (its file: black 90). `PC_SKIN_NEAREST=0` turns it off. Still wrong on 99398: its green
face is read as green hair (its file has none), and its painted head is unsolved.

### The eyes that won before, judged again (26 November)

On 73942 the first eye round chose her file's eyes (34), and on the console they scored 524k. After the finer
placement, the second round looked for them again from where they were and got lashes at spacing −14. That stack
drew 533k offline but 609k on the console, so 24 (588k) won and stayed. The second round now also enters the stack
that won the first round, unchanged, and the console picks among them all. This costs one more entry, about 3 minutes,
when the stacks differ. Not yet proven on the console: 73942 is queued again. `PC_EYE_LASTSTACK=0` turns it off.

### Face lines off by default (26 November)

Over 10 console copies the face lines (face_features) were kept 5 times, 7 twice and 6 three times, and every one of
those files had none. The 2 files that do have lines (both option 1) were missed anyway. Option 7, the forehead
lines, is in 4 of 370 shared files; on 45939 it stood in for the lower edge of a painted, see-through fringe. Face lines
are now skipped like the other extras that never won (`PC_EXTRAS_SKIP`; set it empty to try them all), which also saves
eight trials a copy.

Also seen on 45939: her blush lost on the console because our skin (106) is redder than hers (107), so any blush fitted
to her skin overshot on ours. Her skin's main colour sits just outside the match distance of both 106 and 107 and cast
no votes; the few that did chose 106. Fitting the blush over our own skin instead turned it into a large olive wash
that recoloured the face, so that was not kept. One case; left open.

### Brows no lower than -5 (26 November)

66316's copy had brow 32 at height -6, sitting on her eyes in place of her thick upper lashes; her own brow is hidden
under her fringe. Only 5 of 275 uploads with a brow put it below -5, so the eye fit now stops there (`PC_BROW_LOW`).
Offline, 66316 then has no brow, which is how her picture looks, and 102748, 45939, 50934 and 74064 keep the brows they
had.

## Make-up in the Mii's own colours skipped (26 November)

Make-up read in the Mii's own hair or skin colour is not tried: it is the hair or the face showing through. Every
false make-up on the console was like this (three copies), and none was ever right. Of the 145 shared files with
make-up, 8 use the hair colour and none the skin colour, so little real make-up is lost. `PC_MAKEUP_OWN=0` turns it off.

## Placement scale kept in range (26 November)

With no face landmarks, the copy starts where a face usually sits and then lines the picture up against its own
build. Each of those steps may change the scale by up to 30%, and on 78188 they added up to a picture zoomed in twice
over. The scale now stays in the range the landmark check already uses (0.75 to 1.8 of a 500 px picture's usual
scale, from 0.4 for full-body pictures); all 16 known true placements sit inside it. `PC_SCALE_BOUNDS=0` turns it off.

## Landmarks taken down to 0.5 on any picture (27 November)

Small faces in pictures that are not quite tall enough to count as full-body lost their landmarks: a pony's picture
(1.24 tall to 1 wide) had landmarks at 0.57, 20 px off, and was started where a head-and-shoulders face sits instead,
466 px off. On the 36 uploads placed by their own Features picture, every landmark placement at 0.41 or more was
within 40 px, and every one under 0.35 was a false face. Of the two between them with no truth, 0.58 was right and
0.43 wrong, so landmarks are now taken from 0.5 on any picture. When they are under the old floor, the scale bounds
follow them (to 90% of their scale). `PC_LM_LOW=0` turns it off.

Tried and dropped the same night, measured on those truths:
- Wider searches for the start with no landmarks (side starts, a full-body start, a grid, more climbs): the best
  overlap near the truth beat the chosen one on 10 of 14, but the wider search helped 5 and made 3 far worse
  (71353 22 -> 96 px, 53506 64 -> 120).
- Skipping the refinement on our own render with no landmarks: it made 78188 worse (11 -> 25-33 px), but it
  improved 47951 (31 -> 11) and 48332 (18 -> 8).
- The research landmarks (`landmarks.json`) lack faces that the app finds: through `detectFace`'s tile retry,
  MediaPipe finds 97266's face whole (right, scale 1.02). The research runs missed it, so its 1/10 copy says
  nothing about the app.

## White hair, a moustache under the bar, and what lashes and brows lack (27 November)

- **White hair read as black.** Palette 0 is white, and the first guess took `colour or 90`, so a white reading
  became black. Every hairstyle was then tried in black against white hair, and bald won (71914, 1/10). Skin and eye
  colour had the same check. 15 of the 370 shared files have white hair.
- **Facial hair on our own face shape.** The reader takes the face shape whose read overlaps the picture most, and
  keeps it only from 0.35. 48371's straight moustache read right on her shape (0.32) while shape 14 read a wrong
  piece at 0.34, so the console never tried one and a curly mouth stood in for it. Below the bar, the read on the
  face shape we built now goes to the console from 0.30 (`PC_BEARD_LOW`). On 24 kept copies that adds hers and one
  false read, which the console turns down by the 4% rule like the others.
- **Upper lashes** were right on 10 of 25 kept copies. The three-lash style (3) never won, and the triangle (5) went
  on faces with none. Re-fitted offline, every option at its best place, the eye fit's own loss agreed with what the
  console built on all 14 tried: on 66306 the triangle scores clearly better than her file's three lashes. So the
  search is not at fault; the loss is. Not fixed.
- **Brows** were right on 8 of 26. Offline, the file's brow loses to the built one on the loss in all 7 tried. Most
  are other things read as brows: closed eyes (68044, brow 29), dark glasses (71914, 34), a hat band (54161, 24).
  Thin brow 1 loses to thick 14 where the brow crosses the fringe (45939): the loss weighs hair pixels lightly, so
  the thick brow's extra ink on the hair costs little. Not fixed.
- The copy logs printed `None` for eye details that were built (83741's lashes 4): the eye stack holds
  (option, sliders) pairs. Fixed in the harness.

## The hair-and-jaw step capped on a landmark start (27 November)

The pony 77496, now taken by its landmarks (0.57, 20 px off), copied at 1 out of 10: the hair-and-jaw placement found
a better hair fit 1.37 times bigger (38 px off), the refinement on our render drifted to 104 px, and every part was
read and built half again too big (eyes on the cheeks, a painted mouth). Its rainbow pony mane fits no Mii hair, so
the overlap is no guide there. On the Features truths, the hair-fit moves that improved a landmark start were 0.85
to 1.14 times its scale, so a landmark start now moves only within 0.8 to 1.25 times (`PC_LM_KEEP=0` turns it off).

## Pale blond hair told from skin by its colour balance (27 November)

97266 stayed bald on its rerun with the right eyes: its pale yellow hair is within 70 (summed RGB distance) of its
pale skin, so the hair mask kept 2k of its 120k hair pixels and every hairstyle lost to bald. A pixel now also counts
as hair when its balance of colours (red minus green, green minus blue) is over 50 from the skin's, even if its
brightness is close. On the 214-upload benchmark the right fringe and back pair went from unranked to first (49072)
and second (74263); no pair ranking fell and the colour reads were unchanged (`HAIR_CHROMA=0` turns it off).

## Noses no bigger than size 2 (27 November)

52703's brown fringe between the eyes was taken for nose 11 at size 4 and 4 up: a huge nose over the eyes. The nose
colour fit gains by area, so a big nose wins wherever the box holds something darker than skin. On 108 exactly placed
uploads its first pick was size 3 or 4 for 15 and right for 2; only 6 of 175 file noses are that big. With the size
capped at 2, the file's nose came first for 78 (was 76), in the top 3 for 89 (90), and its size was within a step for
94 (95): the two real size-4 noses (54009, 68049) now come out at 2. A wrong huge nose spoils a face far more than a
right nose a little small. `MN_NOSE_SMAX=4` restores the old range (work/nosebench.py).

## A close second hair colour tried on the console (27 November)

The hair colour is a vote: each hair pixel goes to its nearest palette colour. Hair is drawn lit and in shade, so a
colour and its own darker shade can split the vote. 55446's red clown wig gave 79 (dark red) 18,969 pixels and the
file's 49 18,783, and 79 won. The colour was never tried on the Switch. When the runner-up gets at least 0.3 of the
winner's pixels, the copier now builds the hair in that colour too and keeps whichever brings the whole head closer.
On the 179 Features truths this happens 15 times: the runner-up is the file's colour in 6 and the winner in 6, and
the colour is right on 136 of 179 without the trial (work/hcbench.py). `PC_HAIRCOL=0` turns it off and
`HAIR_ALT_SHARE` sets the share.

## Mouths no bigger than size 2 (27 November)

The mouth colour fit had the noses' fault: it scores by area, so a dark chin, moustache or line under the lips makes
a big mouth win. On 187 exactly placed uploads its pick was size 4 for 34, and 32 of those were wrong; only 8 file
mouths are that big. With the size capped at 2, the file's mouth came first for 101 (was 99) and in the top 3 for
124 (unchanged). The pick's size was 5 or more steps off for 8 (was 25), and the mean size error fell from 1.34 to
1.02. The console's own slider steps can still go bigger when the render says so. `MN_MOUTH_SMAX=4` restores the old
range (work/mouthbench.py).

## No paint under our own hair (27 November)

Hair draws over the paint, so paint under our hair is lost. Where a little of it shows, it is a blotch. On the 55446
rerun the hair colour trial made the wig bright red, so the paint tried to add the picture's darker shading under it:
15,450 pixels, five minutes of drawing, and a dark square at the crown where it came through. The paint now leaves
out our own hair, found by our hair colour and its shade, off the face (so a fringe's strands stay paintable) and off
the creator's background, in pieces of 1,500 pixels or more. On 36 kept copies' saved inputs it takes out 0-54% of
the pixels to paint, about 10% typically, all of them on hair (checked by eye). Before this, the colour mask
covered 71914's glasses, because white hair can't be found by colour on the cream background. `PC_PAINT_OFFHAIR=0`
turns it off.

## No wide placement search without landmarks (28 November)

With no face landmarks, the first refinement on our render used to search wider (scale ±30%, 80 px). On 50291, a
small full-length Mii, it zoomed to 1.64 and the placement error went from 69 to 142, so the whole copy was built in
the wrong place (about 1/10). On five other no-landmark kept copies, the first two hair renders were replayed
offline against the Features truths (work/refreplay.py). The normal search (±16%, 40 px) was as good or better on
all ten: 52703's second render 53 → 7, 55446's 23 → 16, 78188's 31 → 25 and 30, and 50291's 142 → 52. Keeping the
80 px reach at the normal scales still blew up on 50291 (224). The later refinements correct what is left.
`PC_REFINE_WIDE=1` restores the wide search.

## The same size cap on the console (28 November)

The size caps for the mouth and nose covered only the colour fit's pick. The console's slider steps could still go
to size 4. They took 51457's mouth there, where the file has no mouth and the lower face is painted purple, and
55446's to 3 where the file's is 1. The steps now stop at the same caps (`MN_MOUTH_SMAX`, `MN_NOSE_SMAX`, both 2).

## Noses no higher than 2 (28 November)

With the size capped, 52703's nose still went 4 up, between her eyes, where her fringe dips. Noses that high are rare:
7 of 370 files go 3 or more up. With a limit of 4 the colour fit put 13 of 108 exactly placed noses there and got the option
right for 3. With a limit of 2, the file's nose comes first for 80 (was 78), stays in the top 3 for 89, and its size
is within a step for 93 (was 94). A limit of 3 gave 78. The console's slider steps use the same limit
(`MN_NOSE_TOP`, default 2).

The iris colour reader was also checked. On 52703, 64921 and 69971 the hair mask hides the iris. Without it the file's
colour is found (69971's blue exactly, 64921's pink third, 52703's blue third). But adding those colours to the eye fit
changed none of the 29 kept copies' results: the fit still prefers shapes drawn with a black iris. On painted copies
the paint draws the eye colour anyway.

## Hair the skin's colour no longer hides the eyes (28 November)

The eye fit leaves hair-coloured pixels out, so that a fringe isn't fitted as a brow. Where the hair is the skin's
colour, or a shade of it, the whole face counted as hair: on 4 of 53 kept copies (52703 brown on brown, 64921 purple
on purple, 69971 yellow on yellow, 71353 black on black) 88-99% of the eye area was left out, against 0-66% on the
others. All four got eye 61 with a black iris. Now, where the hair mask covers half the face (`porthair.face_fill`,
grown from the cheeks to the game's dark hairline), the face is taken out of it (`EF_FACEHAIR`, default 0.5).
Replayed offline, 69971 gets her file's eye 60 with its sliders and blue 26 exactly, and 52703 and 64921 get their
files' eye colours (blue 56, pink 28) with 64921's own eye second of the three the console checks. 71353, a painted
helmet, is unchanged. The other 49 kept copies' masks are unchanged.

## A gate on the hair-and-jaw placement: tried, not kept (28 November)

On kept copies the hair-and-jaw step made 5 of 12 known placements worse, mostly when its overlap stayed under
1.0, so a gate on the overlap was tried on all 35 pictures with a known placement (`work/placebench.py`). The step
moved 19 and made 13 better. No gate from 0.7 to 1.2 helped: at 1.0 one more placement is over 30 px off (9 against
8), and higher gates throw away more good moves than bad. The step stays as it is.

## Bald, not bald with a strand (28 November)

The hair chosen for painting is the one that leaves the paint least to undo, so on a painted head the sets that are
bald with a single strand, sprout or curl (222, 223, 224) win: they cover least. Three copies ended with one and all
three were wrong. 47951 and 61971 are bald, and their strand or curl sat on the background above the head; 58052
has hair. Only 2 of 370 files use these sets, against 38 plain bald. When one of them wins the second hair round,
bald is used instead (`PC_NOVELTY_BALD`). Checked on the console: 61971 now comes out bald, as in the file.

## Tied hair picked too often: untying is not the answer (28 November)

Files tie their back hair on 12% of Miis, but across the kept copies the copier tied 13, and 11 of those files are
untied. Score margins against the next hair don't separate the wrong ties from the right one. So nine kept copies
were built on the console with the same hair untied (`work/untie.py`): untied scored worse on all nine (ratios
1.02-1.84), the one right tie (50934, 1.60) included. Untying the same back takes away the side volume, and the
picture does have something there (painted ears read as bunches on 52703 and 64921). The wrong ties need a different
back hair, not the same one untied, so no untie step was added.

## No tied hair on a painted copy (28 November)

The wrong ties are all on painted copies. Of 28 kept painted copies, none of the files ties its hair, and the copier
tied 7 (46860, 64921, 69971, 71914, 77496, 97266, 99398). Cat ears and side tufts read as bunches, and the paint
draws them anyway. Of 8 unpainted copies, the file ties one (50934), and the copier got that one right along with
two wrong. So on a painted copy, tied candidates are left out of the second hair round, the backs round and the late
round, and a tied first-round hair is changed (`PC_PAINT_NOTIE`, default on). On the console, 46860 went from round
bunches to its cat ears painted, with its file's eye colour (about 4/10 to 5/10). The tips of the ears are cut off
flat, because they sit above the paint canvas's top edge and nothing can be painted there.

## Beards and pale chins left unpainted (29 November)

73961 (grey hair, full grey beard) came out with the beard missing apart from a patch on one cheek. Two things in
the paint region (`paintregion.py`) caused it:

- The beard covers the picture's chin, so the picture's face outline ends at row 415, above its mouth, while ours ends
  at 484. Between the two chins only the picture's chin shades were allowed (so a collar is never painted), and the
  beard isn't one of them. Now the hair's own shades are allowed there too (`PC_PAINT_BEARD`). A collar isn't in the
  hair's shades: on 68813 (chin read 74 rows above ours, collar below) nothing was added.
- The step that drops pieces lying off our Mii tells our Mii from the creator's cream background by colour, and pale
  skin is within that distance (73961's 255,217,178 is 48 off, the limit is 60). So our own chin counted as off our
  Mii, and paint joined to anything below it was dropped. Our face's outline now always counts as ours
  (`PC_PAINT_OURFACE`). On the saved inputs of 41 copies this almost only adds paint area (most on 47200's fringe and
  45779's face marks, nothing below a chin onto clothes; at most 250 pixels dropped, where a piece now joins one off
  our Mii). Where our face outline is misread as running to the frame's edges
  (58052, 71914), neither change applies.

Not fixed: 73961's brows came out brown. The picture's grey brows are in the hair's colour, so they're masked out as
hair strands (the 66316 rule) and only the brown wrinkle shading under them is left to read.

## The no-ties rule made Miku bald (30 November)

On 75898 (Miku, tied twin tails) every hair near the picture was tied, and the only untied one left was bald. The
rule above changed her tied first-round hair anyway, to bald, which scored 166.8 against 86.7. Now an untied hair
replaces a tied one only if it isn't bald and scores within 1.25x of the best. Otherwise the tied hair stays. The
earlier changes that helped cost at most 1.22x.

## Brows in the hair's colour (30 November)

After the brows are fitted, their colour is read again along them (`brow_colour`). Brows in the hair's own colour are
masked out as hair strands (the 66316 rule), so that read only sees what's round them. 73961's grey brows (file 50,
hair 40) came out as the brown wrinkles under them (92). Miku's first run (file 35, hair 15) came out black. Now
brows fitted in exactly the hair's colour keep it (`PC_BROW_HAIRCOL`). Across the 70 kept copies, every time the fit
chose the hair's colour, the file's brows are that colour or the one next to it (73961, 75898, 78188, 83741).

### Blush: the closest one that passes (30 November)

Each blush tried is judged against none on the pixels it changes. It is kept only if it is at least 60 closer and
removes at least 12% of what differs there. The copier took the closest blush and then tested only that one, so when
the closest failed the 12% test, no blush was kept at all. 47910's option 1 was 99 closer but only 5% of the
difference; her own option 2 was 97 closer and 60%, and it was dropped. Now the closest of those that pass wins. Over
the 37 logged copies with blush trials, this changed only 47910. `PC_CHEEKS_PASS=0` restores the old rule.

### Brows in the skin's colour are left out (30 November)

On 99369 the brows sat where its black fringe covers them. The brow colour read there found only hair, so it fell back
to the skin's colour: palette 9 on skin 102. A brow in the skin's colour draws nothing visible, but it is drawn over
the paint, and it left a pink band across the black painted on the forehead. When the brow colour is within 40 of the
skin's, the copier now leaves the brows out. Of 58 kept copies, the only other case was 71474, white brows on white
skin, and its file has no brows. `PC_BROW_SKIN=0` turns this off.

### The vote's hair colour is tried when the nearest colour overrides it (30 November)

When fewer than 20% of the hair's pixels match the winning palette colour, the hair is treated as painted. The copier
then takes the palette colour nearest the hair's commonest shade instead. On 68822 that threw away the file's pink:
19 won the vote by 8 to 1 on 12% of the hair, and the nearest colour was 29, which is orange. On 45939, at a similar
share and lead (9 to 1 on 11%), the nearest colour was the right one (41). No threshold separates the two cases, so the
vote's winner is now tried on the console as the runner-up, and the whole-head score decides, as it already does for a
close runner-up. It costs one extra build when it fires. `HAIR_ALT_VOTED=0` turns it off.

### Features inside a shape cut by the canvas edge are painted (1 December)

Paint shapes that run off the canvas sides or bottom are left out, so a ponytail isn't painted as a box. But a
picture that fills the frame (a close-up, a pony, a puppet) is one shape joined by its outlines, so the eyes, cheeks
and mouth were left out with the cut hair. 74225 painted 1,394 of its 34,000 pixels, and 72449's pony eyes and
99398's whole face were lost. Now the cut part is what can be reached from the edge through gentle changes of colour
(shading). What's left of the shape is split at sharp changes of colour. A piece comes back when it stays 20 px clear
of the cut sides and bottom, and under a quarter of its outline touches the cut part. On the inputs of 62 kept copies
it changed 15, all of them pictures that fill the frame, and eyes came back on 8. `PC_CUT_INTERIOR=0` turns it off.

The Switch dropping off the Wi-Fi no longer ends a copy: after it has answered once, a new connection waits up to
three minutes for it, as commands already did (84356 was lost twice, an hour in, on 30 November).

### Painted hair picked as a whole hairstyle (3 December)

The bare-hairline step only swapped a fringe: when the copier's hair was a set (a whole hairstyle in one piece), painted
hair kept it, and the set hid what the paint would draw. Recent painted copies kept sets 134 and 78 over files with
bare hairlines and painted strands. Now a set on a painted picture (lines under 0.25) becomes bare hairline 1 with a
back: the back of the first untied pair among the paintable hairs, else the untied back that fits best (painted copies
never tie). On the 214 uploads, the 13 flagged pictures whose paintable pick is a set went from 0.19 to 0.68 in
likeness to the file's hair, 11 closer and none further; the other two are bald in their files. 9 of the 13 files
have a bare hairline. Bald (set 0) is left alone. Only with **Paint**; `PC_BARE_SET=0` turns it off. Not yet met on the
console: every flagged upload is a known character, and none of the original-character uploads is flagged.

## Where the hair goes wrong, and painted hair caught more often (7 December)

Over the 82 kept console copies (all painted), the copier's hair against the file's: the fringe or one-piece hair
was right on 29 of the 49 with a real fringe, tried but lost on 7, never tried on 13; of the 33 files with a bare
hairline (fringe 0, 1 or 40) or none under painted hair, only 6 got one. Where a truth placement is known, every copy
placed within 5 px got its own fringe (9 of 9); those placed 40 px or more out mostly never tried it.

- **The shortlist isn't the gap on a well-placed picture.** On the 214 benchmark uploads at their own placement the
  copier's shortlist (first round, paintable, by lines, bald) holds the file's real fringe or set for 91% (86% with
  the picture up to 7 px and 5% out). A learned ranking of every fringe (the silhouette, the lines, the re-ranking;
  conditional logit, 5-fold) did no better for real fringes; reading the shortlist over eight nearby placements added
  3 of 127. Neither is used (`work/hair7/analyse.py`, `offbench.py`).
- **A bare hairline is caught below 0.35 of strand lines, not 0.25** (`hairpick.PAINTED_BELOW`). 87 of the 214 files
  paint their hair over a bare hairline and the shortlist held one for 45%. With the copier's swap (bare 1 with the
  back kept; a set becomes `bare_for_set`), likeness to the file's hair went 0.48 -> 0.65 on the 16 pictures from
  0.25 to 0.3 (12 closer, 3 further) and 0.41 -> 0.57 on the 19 from 0.3 to 0.35 (13 closer, 3 further); from 0.35 to
  0.4 it was even (`barethr2.py`). On the frames 86 console copies really used the new band holds 16, 8 of them bare
  files: the console's own picks 0.59 -> swapped 0.64 (bare files 0.62 -> 0.77, real fringes 0.57 -> 0.51; 6 closer,
  6 further), counting hair masks only; the paint draws the picture's fringe where ours isn't, so a wrong fringe costs
  more than a bare hairline. 71761's own fringe 26 (0.285) is among the losses: no second signal (the lines' lead, the
  silhouette, a wider placement search) told her and the other real fringes from the bare ones. Only with **Paint**.
- **Checked and left alone:** eye make-up (a stricter gain bar drops as many right as wrong: wins of 0.87-0.97 of
  none for both), the eye details and ears (added where the file has none about as often as missed), and eye colour
  (17 of its 47 misses are black against the file's default).
- **Four fresh clown originals on the console with the 0.35 line** (55448, 60626, 61024, 62493; 42-75 min each, all
  back on Add a Mii). The two the landmarks placed got their own fringe and back exactly and look like the picture
  (8/10 each; 60626's painted eyes left the face bare for the paint, as meant). The two without landmarks are weaker:
  61024 got set 78 for a long fringe (likeness 0.44; 5/10), and 62493, a close-up cropped above the eyebrows, came out
  at the usual head size under a picture's head far larger, so the paint landed in the wrong places (2/10). 62493 is
  the batch's only swap (lines 0.32 on its console frame, 0.45 at its own placement): set 222 -> bare 1, and its hair
  went 0.03 -> 0.58 of the file's, so the line helped and placement sank it. Split by placement, the console band's
  16 run: placed by landmarks 0.53 -> 0.53 (3 closer, 6 further), not placed by them 0.74 -> 0.88 (3 closer, none
  further). The line stays at 0.35; the next gain is placement on pictures the landmarks miss.

## Placement: a second look for the face, and refinements checked (8-9 December)

After the 7 December batch the weak copies were the ones the landmarks missed, so the start and the refinements on
our render were measured against the Features truths (`work/place8/`).

- **The face reader's second look** (`face.ts detectMiiFace`, Mii pictures only). Of 104 shared Mii pictures the
  reader found no face on 27; most fill the picture or run off its edges. Bordered in the corner's colour (half the
  long side, a quarter, then all of it; each at the usual confidence and then 0.3; the first face found wins), Chrome
  finds 11 of them on the GPU and 9 on the CPU. Which tries succeed differs between the two and jumps about from one
  setting to the next (62493: found at 0.5 and at 0.1 but not at 0.3 on the GPU), so all six are tried; two runs gave
  the same answers. Each find is the face, as far as a truth or the eye can tell (75747, a cat-like face, is doubtful).
  Against the truth the copy's start (after the hair-and-jaw fit) went 15 -> 7 px off on 61024 and 64921 and 18 -> 15
  on 55446, but 11 -> 16 on 78188 and 16 -> 24 on 62493; what helps most is what a landmark start does next
  (below). Greying the picture found more, but false faces too (48332 226 px off), so it isn't used. The app's 11
  are in `landmarks.json` now (the 9 December backup is the one before). `work/mpweb.py` tries the same, but Python's
  reader differs from the browser's: its tiles find a false face on 78188 that Chrome doesn't, so the browser's
  landmarks were used.
- **Refinements on our render are checked for a landmark start** (`copycore.refined`). Replayed on the first three hair
  renders of 37 saved copies with a truth, the refinement was a coin toss where the landmarks started the copy
  (median 8.3 -> 10.0 px, 11 of 81 renders more than 25 px out), and it undid what the second look gained: 61024 went
  7 -> 28 px, 62493 24 -> 50 (on 7 December its refinements drew the close-up's head at the usual size under a far
  bigger one). Kept only where the hair and jaw (`portplace2` overlap) fit no more than 0.05 worse, 1 of 81 is that
  far out and the median is 8.4; it gives up 47200's 8 -> 3, 45939's 12 -> 2-8 and 55446's 15 -> 6. 0.02 and 0.08
  were about as good. The same check guards the later refinements after a hair change, which weren't replayed. With
  no landmarks the refinement helps (median 52 -> 40 px) and is left alone.
- **The face marked by hand** (the app's **Mark the face**, `copy-picture --marks`, `copycore` `marks=`). Where no
  reading finds a face, the note offers three clicks: each eye's middle, then the bottom of the chin where it meets
  the neck. They place the picture by the catalogue's own points for them (`portface.MARK_REF`) and are trusted: no
  hair-and-jaw move, no refinement on our render. Clicked on each picture's own pupils and chin (MediaPipe's iris
  points, within 3 px of the dark pupil, and 152), each up to 5 px out, on the 26 copies with a truth whose landmarks
  are right (`work/place8/markbench2.py`, 20 draws), the marks are a median 12 px off and over 25 on 16%: Miis whose
  eyes sit high or low (325 to 382 in the catalogue here, 7.4 px a step of the eyes' height), which three clicks
  can't tell from a smaller or bigger face. On two draws of all 28 the hair-and-jaw fit after them was no better
  (median 12-13, 5-8 over 25) and the checked refinement worse (14-19 of 84 renders over 25), so the marks stay
  trusted; fitting the scale from the eyes' spacing or the eyes-to-chin height alone was no better either. The
  copier without them ends a median 26 px off. (A first check on 9 December kept every Mii's eyes within 10 px of
  the usual height and said 4 px; that was wrong.)
- **On the console, 9-10 December** (the same five clown originals as 7 December, one after another, 67-83 min each,
  each back on Add a Mii with nothing saved): **62493** (Tricky) 2/10 -> about 5/10, the face where it should be and
  the paint on it, long hair with a fringe close (not her swept one, a paler colour); its landmarks were Python's
  padded reading, 5.5 px off at the start where the app's are 16. **61024** (Juniper, the app's landmarks) 5/10 ->
  about 7/10: the hair right this time (pair 60, 51, flipped) in the right colour where 7 December's was a helmet;
  her brows were left out by the low-brows check (the copier had them 5 steps below the eyes, the file 2 above).
  **55448** and **60626** came out byte for byte as on 7 December (8/10 each): nothing changed where the copy was
  already right. **54179** (Tickles), marked by hand although she has no landmarks only because the reader misses
  her: worse than unmarked. The marks were 10.7 px off with the scale 12% small (her eyes, at the usual height,
  are drawn low in her face), and trusted they stayed there, where on 7 December the hair-and-jaw fit and
  refinements took her to 2-10 px; her hair came out a helmet (set 78) where it was exact (pair 21, 8). On her the
  copier read the hair and jaw well by itself; over the 7 unmarked copies with a truth it ends a median 26 px off, so
  the marks still help on the whole, most where a mask or helmet hides the face.
- **Still placed badly:** the 9 copies whose face no reading finds are masks, helmets and drawn-on eyes (Spider-Man,
  Vader, a full-length pony, a game screen). On them the hair-and-jaw fit scores a wrong place higher than the true
  one (47951: 1.02 against 0.76), so a wider search finds more wrong answers. Only marking the face helps them.

## The app reads faces on the GPU, the research on the CPU (25 December)

55448's picture copied twice, 10 and 11 December, came out with 56 different numbers: the same fringe, back hair,
mouth and nose (all four the file's own), but other eyes, brows and face shape, and a worse likeness the second time.
The picture was the same to the byte and the copier unchanged. The first run had been given the saved research
landmarks (`landmarks.json`, nearly all read on the CPU); the second had the app page's own, read on the GPU
(`face.ts`, `delegate: "GPU"`). Measured on all 104 shared pictures (`work/place8/lm25dec/`, not in the repository):

- **Each reading repeats exactly**, and Chromium and the app's window (WebKit) agree to 0.12 px on this Mac. The GPU
  and the CPU differ by a median of 3.3 px a point, and the GPU finds a face on 86 pictures, the CPU on 82.
- **The app's reading isn't the worse one.** On the 28 with a known placement and landmarks from either, the copy's
  start (after the hair-and-jaw fit) is a median 8.4 px off from the GPU's and 10.2 from the CPU's; the GPU's is over
  2 px closer on 10, the CPU's on 4. So the app keeps the GPU. Averaging the two readings was no better.
- **Why so small a shift matters:** the hair-and-jaw fit moves the start only where it gains 0.08. On 55448 it gained
  0.09 from the CPU's landmarks and 0.07 from the GPU's, so starts 2.7 px apart became 14.4 px apart, and everything
  after is read from there. The new part pictures of 11 December aren't needed to explain that.
- **A gradual move instead of the cut-off** (the share of the move growing with the gain, all of it from 0.16) keeps
  the accuracy (GPU 7.6 -> 7.7 px, CPU 9.1 -> 8.8, 25 pictures) and leaves the two readings a median 2.7 px apart
  rather than 4.1. Small, and not tried on the console, so not in 1.0: one for 1.1.
- Benchmarks of what the app does should use the app's own points (`lm25dec/chromium-gpu1.json`), not
  `landmarks.json`.
