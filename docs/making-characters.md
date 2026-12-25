# What makes a character recognisable

Lessons from building about 40 test characters on the console on 2026-11-04. Each was put
through a blind test, shown with no name and no reference and named from the picture alone, so these are
one test's answers, not a survey. Looking by eye found problems this test missed, so it can fail a
character but can't pass one.

## What works

- **Odd skin colours and big silhouettes.** Nothing else explains the results as well. Yellow, green,
  blue or black heads with one striking shape are named at once.
- **Paint past the head.** Ears, helmets and cowls drawn outside the outline changed the most. The
  canvas is 256x256 and the head fills about x 40-216, y 16-243, so there's 40 px each side.
- **Flat shapes in 2 to 5 colours.** A flat face takes 1 to 6 minutes. Many one-pixel taps are the slow part:
  thin lines, as in a web pattern, took longest.
- **Paint behind parts.** Eye whites with a dot eye as the pupil, a muzzle under a mouth part.
- **Recolouring parts.** A wide bowl cut in red is a cap. Cat-ear hair with a black sub colour has
  black ear tips. A boxy flat-top in skin colour makes a square head.

## What doesn't

- **Ordinary-looking people from stock parts.** Without a costume or a striking shape they read as a
  generic person. Hair and facial hair do most of what can be done.
- **Scraps of clothes painted under a person's chin.** They look odd, even though they raise the guesses,
  because the tie gets read and not the face. A collar on an animal is fine.
- **Creases and wrinkles in paint.** They make a face look old and strange rather than like someone.
- **Text labels alone.** Pick parts from the pictures. Labels get the idea across but not the look.
- **Judging with the reference beside it.** You already know who it should be.

## Ordinary people from photos

Ten public-domain NASA portraits, two Miis each: the web app's automatic suggestions, and parts picked
by eye. "Automatic" here means the app's own measurements. They don't choose a hair style, so both
versions of a person used the same one, picked by eye. Each Mii was then matched blind, on its own, to a
line-up of the ten photos.

| Version | Best guess right | Right photo in top three |
|---|---|---|
| App's measurements | 8 of 10 | 10 of 10 |
| Picked by eye | 9 of 10 | 10 of 10 |

Chance would be 1 of 10. One picture between the two versions isn't evidence that either is better.
This test measures something weaker than likeness: the reasons given were nearly all hair and
skin, and the hair style was chosen by hand in both versions. It shows a Mii can be told apart from
nine other people, not that it looks like the person.

Both of the app's misses were people with brown hair and lighter skin who came out with near-black
hair and dark skin, and were matched to the same woman with black hair. The by-eye miss was a man with
short grey hair, where the nearest hair part came to a point.

What the app's measurements got wrong, and what changed:

- **Eyes.** Option 21, which has lashes, went on 8 of 10, men included, and option 32 gave one person
  huge ringed eyes. The rules now pick from plain eyes; lashes are left to you.
- **Facial hair.** None on anyone, including a man with a clear moustache. The app now also measures how
  much colour a patch loses, because hair is greyer than skin and shadow isn't. Tuned on 55 portraits,
  then tested on faces it hadn't seen, labelled by eye first: the first 43 found 7 of 13 with facial hair and
  gave none to anyone else. After loosening one rule, 39 new faces found 10 of 13, with 2 of 26 clean-shaven
  people given some, and 31 of 39 right on the kind (moustache, goatee, beard). So it misses about a
  quarter, mostly thin or grey ones.
- **Glasses.** Never suggested. A frame is a thin line across skin, so the app looks for jumps in
  lightness across the places a frame goes. Tuned on 137 portraits; on 29 new faces it found 9 of 11 with
  none wrongly added. Very small or thin frames are what it misses.
- **Hair style.** Never chosen. The app now compares the photo's hair outline with measurements of all 245
  sets, taken from the catalogue pictures, and offers the five closest, with a hairline in the wrong place
  counting against a set. Wide curly sets fit any big hair's outline, and an outline can't see texture, so
  sleek long hair kept coming out as a mop. So it also reads the texture: strands that line up are smooth,
  strands that don't are curls. Measured on 39 new portraits, labelled first: 6 of 7 curly heads read as
  curly and 1 of 28 smooth ones did. The thresholds were set by eye on the earlier portraits, then eased
  after looking at those same 39, so that figure flatters it slightly. Clearly curly hair now picks only from curly sets,
  smooth hair never gets one, and in-between readings leave it to the outline. You can still say which it is.
- **Hair down the sides.** Men with short sides kept getting a rounded bob, because the sliver of false hair beside the face
  hardly changes an area score. Hair a set draws beside the face, where the photo has none, now counts against it. 78 of 249
  people changed, nothing but hair. By eye most men look tidier and nearer, and nobody who was on the bob with short sides stays on it.
  On the Switch Michael McCaul, Angus King, Andy Kim and Raúl Grijalva are clearly better and Mike Thompson has lost the bob. Bernie Sanders got a
  swept wave, no better. Jacky Rosen now gets a fringe and back with side lumps, passable, and tied-back hair (Kayla Barron) is still wrong.
  A few got worse on the catalogue pictures, such as Elijah Cummings, who lost a thin balding set, and Yvonne Cagle, who lost
  curls. The bob now goes to women, like Shelley Moore Capito, whose hair really does reach down.
- **Fringes on open foreheads.** On the Switch, short fringes on a long back drew a band across foreheads that had none, and
  the outline can't see the difference, since a band and a real hairline sit at the same height. Two sweeps on 12 women (six fringes, then four) showed a long
  centre-parted fringe looks clearest, a short one is bandlike or jagged, and the side sweeps cover half the face. So unless the photo's
  hairline is really low (only 3 of 27 people measured), long hair now pairs only with long fringes, and side sweeps are out. 20 of 249 people
  changed, nothing but hair, and a few moved to a full set instead. Built on the Switch, nine of them: Tulsi Gabbard, Sara Jacobs and Elise
  Stefanik have open foreheads now, Katie Britt's side parting is closer, Marsha Blackburn's and Joni Ernst's are fine. Cori Bush's hair is too short and
  Rashida Tlaib's plain, no worse than before. Long hair is still mostly the same few shapes.
- **Long hair from separate pieces.** The sets have few long smooth shapes without a heavy fringe. A sweep of
  the 83 fringes and 111 backs facing forwards (the Mii turns away on the back hair tab, and the right stick
  brings it round) means a fringe and back can be matched as a pair. It's only used for long hair that isn't
  clearly curly, and when it beats the best set. On short hair the sets looked more natural by eye. Eight pairs
  built on the Switch all entered correctly and matched the app's preview.
- **Hair colour.** Brown hair in a dim photo came out near black, because the middle of hair is in shadow.
  It now comes from the lit part, near-colourless dark hair becomes true black, and other colours get
  some strength back. Pale hair with little colour is grey or white, so it loses its colour rather than
  turning cream or olive. Shine on dark hair is pale and colourless too, and so is grey
  mixed through dark hair, and these numbers can't separate them. So if the lit part looks grey but the typical part
  of the hair is dark, it goes halfway between them: dark hair stays dark, and a grey mix comes out charcoal or dark
  brown rather than black. Set by eye. Very dark salt-and-pepper hair can still come out black.
- **Skin colour.** Darker skin came out far too light, because the camera's exposure sets how bright a face
  is and the game's presets are much more colourful than any photo of skin. The app now ignores shine, leans
  on the lit side only as far as the two sides differ, and compares the skin with the eye whites. Fitted on 55
  portraits, then tested on 82 others against my reading of each: 80% within one preset row (72% before), and
  darker skin too light by 0.6 of a row on average (1.9 before). Lighter skin went from 0.3 too light to 0.3
  too dark. Matching on lightness alone was worse on both sets, so colour still counts. Some are still
  well out, so expect to change the skin by hand on some photos. The presets are also orange, with a big jump
  between two of them, so five grid colours now count as well: tan, peach and two browns. On those labels lightness
  was no better (off by 9.2 against 9.1), but built on the Switch they look closer by eye. Mid-brown faces still came
  out vivid orange, because the usual colour formula (Delta E 2000) forgives strong colours. Skin now uses plain
  distance. On the same 137 portraits lightness is unchanged (off by 9.3), and the colour's strength is closer to the
  photo's (35 against 41, with photos at 31). Built on the Switch, four of nine looked clearly better and one
  slightly, two no better, and two worse. The palette has nothing between brown and tan, so someone in that gap can
  go too far either way: 6 of the light-skinned portraits now get a dark brown (4 before), and a pale, flushed man and a
  medium brown man can sample almost the same colour. A first attempt to fix that counted lightness three times over: big
  misses fell from 22 to 16 on the labels, but on the Switch the pale people tried all came out the same tan, because a miss of
  14 didn't count as big. Measuring misses over 10 showed it had got worse (44 to 54). A steeper lightness map with the
  colour's strength at nine tenths now gives: pale people too dark 12 to 7, darker people too light 23 to 16, average miss 9.5
  to 9.1, misses over 10 still 45 (44 before), half the labels held back. Built on the Switch, Angus King and Don Bacon are pale
  again and Mae Jemison is right. Cory Booker is peach, Sheila Cherfilus-McCormick orange and Jamaal Bowman far too pale. The
  colours can't settle these: Sanford Bishop and Angus King both measure about lightness 66 with the same colour, and the
  eye-white correction lifted Bowman from lightness 44 to 60, probably because glasses dim his eye whites. Other cues (the
  darker patches, the edges of the face, the lips) gained little on the labels: within one row 52% to 62% at best, in a simple
  fit. That needs a person's choice, not a better rule, so the photo page now has a row of skin tones, lightest first,
  with the app's guess selected. A tap replaces it, and later automatic sampling leaves that choice alone.
- **Lipstick.** The line mouths ignore colour, so a photo's lipstick never showed. Lips clearly redder than the
  cheeks now get a part with coloured lips. Set by eye on 176 portraits, then tested on 54 new ones labelled first:
  it found 14 of 29 clear cases, and none of the 16 people without lipstick, 15 of them men, got it. Of 9 unclear
  cases it fired on 2. It's strict on purpose, because lips on the wrong person look worse than missing lipstick.
  Dark or plum lipstick on darker skin mostly isn't found.
- **Eyes and brows at an angle.** Every Mii scowled slightly, because the app used a guessed default of 4 for
  eye rotation and 6 for brow rotation where the game's real defaults are 3 and 5. Confirmed on the Switch:
  the scowl went. This one was a plain bug, not a matter of taste.
- **Facial hair and brows that vanish.** Dark facial hair on dark skin now stays darker than the Mii's skin, pale
  facial hair goes grey rather than skin-coloured, and thin brows under much darker hair lean towards the hair.
  Under grey or white hair, a moustache loses the skin colour showing through it, which had turned it olive.
- **Age lines: tried, not used.** Measuring creases on the forehead, by the eyes and beside the mouth mostly
  read shadows, smiles, beards and glasses frames, not age. The game's line parts are there to pick by hand.
- **Ears.** Now small plain ones by default, since a bald head looks wrong with none.
- **Eyes and noses.** Nearly everyone got the same eyes and nose. A sweep of the eye and nose parts on the Switch gave four
  eyes and three noses that stay natural, chosen by how open the eyes are, how they tilt, how wide the nose is and whether
  there's lipstick. Of 249 portraits, 183 still get the commonest eyes (22) and 183 the commonest nose (5). A soft eye looked
  better on most people by eye. The widest nose (1.5 times as wide as the usual one) read as a ring at full size and the
  widest-open eyes stared, so those two parts now start two size steps smaller, chosen by stepping them down on the Switch.
- **Lighting.** Shapes held up when a photo was rotated, shrunk, dimmed, tinted or lit from one side, but colours didn't: of
  40 people, dimming kept the skin pick on none and side light on 5. The app now evens out exposure and colour cast from the
  eye whites, part of the way, before sampling. Dim photos now keep the skin pick on 18 of 40 and the hair colour on 19 (9
  before), side-lit on 21 and 25 (5 and 16), and a warm tint still moves the skin (4 of 40). Dim photos moved skin lightness by 9
  instead of 24. It costs a little: rotated photos keep the skin on 21 of 40 (30 before) and small ones on 29 (36), because the
  eye whites are a noisy thing to measure. On the 137 labelled portraits lightness error went from 10.6 to 9.5 and the
  bias from -3.4 to -0.1, but darker skin reading too light rose from 12 to 16 people, and light skin reading too dark fell from
  8 to 4. Nobody can fix some of these from here: the palette has only one vivid orange between brown (lightness 40) and tan
  (68), so someone like Cory Booker goes one way or the other. A white balance you set by hand replaces the automatic one.
- **Everyday photos.** The test portraits are official and evenly lit, so 31 candid photos of the same people went through the app
  and each was compared with that person's portrait. At first 4 of 31 found no face: the detector misses small faces, so it now
  looks again through crops of the photo. All 31 now find one. It also takes the biggest face in a group, and crops in on a small one before
  measuring, because the hair mask comes at a fixed size and a small face gets only a few pixels of hair. On the 250 portraits this changed the 38 with
  small faces, slightly, and found a face for the one that had none. Candid photos differ a lot from portraits even so: skin exactly the same on 4 of 31 (average lightness change 9), hair
  colour on 15, hair style on 9, though many of those are near neighbours. Eight built on the Switch: Alexandria Ocasio-Cortez, Kirsten Gillibrand, Kathryn Sullivan and Tammy
  Duckworth are decent, Amy Klobuchar with her head turned got a heavy fringe over her eyes, and Stacey Abrams came out too light under strong light. A turned head (over 0.45 of a half
  face; 95% of portraits are under 0.4) now gets a note saying a straight-on photo will be closer, and no short fringe, since the hairline can't be trusted.
  On 80 candid photos, 2 still find no face. Strong stage light shadows the eye whites, and correcting for that lifted skin to lightness 100 (Ted Cruz), so that correction now stops once skin reaches
  82. Coloured stage light turned brown hair purple (Mike Johnson), so faint blue or purple now counts as light, while real dye (Rosa DeLauro, far stronger) stays. Over 74 comparisons with the portraits: skin exactly the same on 18, average lightness change 9.5,
  16 over 15; hair style the same on 18, hair colour on 30, glasses on 63. One photo's colours depend heavily on its light, so the skin tone row matters most on these.
  Looking down is a case of its own (Kylian Mbappé, lit from above, 2026-11-11): the eyes' brightest pixels are mostly
  lid, so the eye-white correction lifts his skin to the palest preset. Two fixes were tried on the 137 labelled portraits
  (baseline 73% within one row, darker skin 0.51 of a row too light). Fading the lift out when the "white" is barely lighter
  than the skin moved 6 pale people a row closer but took Michael Bennet, pale in a dim photo, from row 0 to row 4, because a
  dim photo of pale skin measures the same; a lower cap on the lift (82 to 74) moved 2 a row closer, lost none, and left
  Mbappé at a light tan. Neither went in. The skin tone row is the fix for a photo like that.
- **Hair colour labelled.** 129 portraits' hair read by eye into families (black, dark brown, brown, light brown,
  blonde, auburn, grey, white, salt and pepper): the app's colour is in the right family for 96 (74%). Most misses are
  near ones (dark brown given black, salt and pepper given brown, because greying hair photographs brownish). A
  lightness and colour map like skin's gained nothing on held-out halves (+1 and -2), so it isn't used. One rule is: the
  grid has no mid or light brown, so lit brown hair (lightness about 50) went taupe grey (Andrew Garfield). A clearly
  coloured sample, chroma 15 or more, now takes the nearest colour that isn't grey. On the labels it changed only Jon
  Tester, for the better; rerun on 163 photos, only he and Andrew changed. Labels: `driver/calibration/labels/`.
- **Microphones.** A microphone held to the mouth read as a beard: its black head as the hair, its highlight as the
  colour, so Andrew Garfield and Quentin Tarantino got white goatees. A beard paler than the skin, under dark brows and
  hair that isn't grey, is now left off. Of 342 photos, 6 had one and 5 of those had no beard; the sixth, Bennie
  Thompson's white beard, is kept because he's bald, so there's no hair to compare it with. Rerun on 163 photos, only
  the 4 false beards among them changed.
- **Hats.** The segmenter calls a hat an accessory. When accessories cover 30% of the band above the face, the photo
  page now says a hat hides the hair and the hairstyle is a guess. Over 380 photos the four hats read 33% to 94% (Dave
  Lister's cap, SpaceGhostPurrp's beanie, Frederica Wilson, Alma Adams) and no other face more than 26%. The hair it
  picks is still a guess: a cap's dark crown can pass for hair.
- **Not solved.** A hat is read as hair, and a very short afro or a thick beard's stubble can come out wrong. Age doesn't show.
  Long dark hair is the weakest group: see the line-up below.

A second line-up, once all of this was in: 15 people chosen at random from 129, with every part picked by the app and
built on the Switch. Each Mii was matched blind to a line-up of 20 photos, five of them with no Mii.

| | Best guess right | Right photo in top three |
|---|---|---|
| App only | 9 of 15 | 10 of 15 |

Chance would be under 1 of 15 for the best guess. As with the first line-up, this shows a Mii can be told apart from other
people, not that it looks like them. The answers were often unsure (confidence 35 or under on 5 of the 9 right ones), and
only three rested on more than hair and skin colour: glasses, a bald head and a moustache. All six
misses were women with long dark hair, who look alike once the hair is the main clue. This ran just before the
last hair and skin colour changes above.

Run again with the same 15 after the new eyes and noses, this came to 4, 7 and 6 of 15 on three fresh shuffles, with the earlier
Miis scoring 9, 7 and 5. So the same pictures move by about 2 of 15 between fresh tries, and the test can't separate the two.
In every try only two or three rested on more than hair and skin, and eyes, nose and mouth read as generic, so
changes to those have to be judged by eye. Three people were never matched in either round: one whose long hair is tied back
and reads as short, one whose grey layered hair came out long and brown, and one whose skin came out too dark.

The labels on all of these are one person's reading of portraits, and the portraits are mostly official
ones with even lighting. The lighting test above used altered copies of those portraits, so everyday photos may still do worse.

## Photo-real faces

The other style: the photo itself, painted onto a Mii's head. The app lines the face up with the head
(`web/src/facefit.ts`), removes the eyes, nose, mouth and other parts because parts draw over paint, and
picks a skin and game hair to go behind the painted face.

What the tests on the console showed:

- From the front it's striking. Painted people in 32 colours read as a painted portrait of the person
  (Ossoff, Haley and Abrams, 42 to 55 thousand pixels, 0 to 3 pixels left wrong).
- The head behind the paint shows at an angle, and the palette has only a vivid orange between light and
  dark skin, so a brown face can sit on a salmon head (Pressley, bald, shows it most). Game hair hides most of it.
- From the side it's a flat mask, whatever you do, and a painted mouth doesn't move when the Mii talks. That's
  the game: paint is a flat layer on the head.
- Hair needs care. A hair set's front strands draw over painted cheeks, so long hair is fringe 0 (a high
  smooth hairline) plus a back piece. Bald plus a back piece brings back the old fringe. The hair colour
  palette is greyed when bald or on a tab with no choice, so colour goes on before the fringe and back.
- The game hair behind the painted hair should use the plain nearest colour, not the rules that make a
  game-parts Mii look right, or it comes out visibly different.
- A photo that cuts the hair off at its top edge leaves a flat top, so the top is rounded.
- Fine photo noise costs time and looks blotchy, so with more than 9 colours it's smoothed first and colours
  are chosen with colour differences counting 1.6 times lightness. Merging specks only traded quality for time.

Where the time goes, and what changed it. A 24-colour burger took 33.7 minutes, and now takes 21.2:

| Change | Effect |
|---|---|
| One touch snakes across rows instead of one stroke per row | Far fewer strokes: about 700 instead of 3,000 |
| `pollRate` 17 instead of 34, once tested in 1 px steps | Touch points 42 ms instead of 71 ms, nothing lost |
| Each stroke's full time waited out | Overlapping strokes painted streaks |
| Each stroke opens straight past the 12 px dead zone | The game draws one line from touch-down, which painted streaks |
| 3x3 pen for Quick paint | About half the time again, blockier close up |

Setting a colour takes about 15 seconds, and it hardly matters which order colours are drawn in.

## Photo-real items

Paint items from a real photo, and keep the thing's real proportions wherever that's viable. Consoles and phones drawn from memory looked like counterfeits next to the same things cut from photos. Small details such as camera lenses can be enlarged if they'd be too small to read otherwise.

- A picture is scaled to fit the canvas and never stretched. A photo taken at an angle can be straightened to its real dimensions when only one face matters (an iPhone's back, 71.5 x 149.6 mm).
- A photo on white, or one that's already a cut-out, comes out cleanly by itself. Elsewhere a rough outline plus GrabCut finds the edge, or the outline alone where the edge doesn't stand out, such as a black console against a dark box.
- Phone photos in shade come out blue, so the whites are lifted to white before colours are chosen.
- Use 48 colours for smooth shading: at 24, big soft surfaces show stripes.
- Look at what will paint before spending console time on it: the layer rendered at the colours it will use.

## Results

Best guess and confidence (0-100), from the picture alone.

| Style | Character | Guess |
|---|---|---|
| Mostly paint | Spider-Man | right, 95 |
| Mostly paint | Minion | right, 93 |
| Mostly paint | Hello Kitty | right, 93 |
| Mostly paint | Batman | right, 92 |
| Mostly paint | Garfield | right, 92 |
| Mostly paint | Mickey Mouse | right, 90 |
| Mostly paint | Kermit | right, 90 |
| Mostly paint | Sonic | right, 85 |
| Mostly paint | Stormtrooper | right, 75 |
| Mostly paint | Yoda | right, 70 |
| Parts only | Gandalf | right, 65 |
| Parts only | Einstein | right, 60 |
| Parts only | Naruto | right, 55 |
| Parts only | Goku | right, 55 |
| Parts only | Dolly Parton | right, 45 |
| Parts only | Marge Simpson | right but unsure, 25 |
| Parts only | Freddie Mercury | wrong, 20 |
| Parts only | Lisa Simpson | wrong, 15 |
| Parts only | Cartman | no idea, 10 |
| Parts only | Elvis | no idea, 10 |

## Eye colour from a photo (tried 2026-11-10, not adopted)

The photo page reads eye colour as a small disc at each iris centre, which is mostly pupil, so nearly every eye
comes out dark grey to black. Reading the ring between pupil and iris edge instead (below the lid, without the
catchlight or skin-coloured pixels) gave browner browns, but in 32 portraits of 500 to 600 pixels a blue iris still
measured neutral grey (b around 0 to 3, against 5 to 15 for brown), and some dark brown eyes picked up enough lid to
look pinkish. Blue and grey eyes can't be told apart reliably at that size, so the old reading stayed. Bigger photos
(an iris over about 20 pixels across) might change that.
