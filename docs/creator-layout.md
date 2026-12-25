# The Mii creator as seen on the console (2026-11-03)

Observed through sys-botbase 2.41 with a virtual Pro Controller as player 1, on a test character.
Text notes only; no screenshots in the repo. The numbers here are in `config/menu_map.yaml`.

## Controller and timing

- After Controllers › Change Grip/Order the Switch drops the virtual controller while sys-botbase
  still thinks it's attached. It also went stale on its own after idle minutes. `tfb --reattach …`
  (or **G** in explore) attaches a fresh one; the game then shows its own "Press L+R" screen,
  closed with A.
- In-game `pixelPeek` works (about 300 ms for 1280x720).
- **The game drops presses that come too fast.** At 0.15 s apart 2 of 4 were lost; at 0.25 s none
  were. Presses made while Reset is animating are lost too (wait about 0.8 s). The planner keeps
  0.3 s between adjustment presses and 0.25 s between moves, and checks the screen before anything
  that matters.

## Layout

There is no separate start screen. The creator opens on **Face** with a category bar on the left.

- **Category bar:** 10 icons, top to bottom: face, hair, eyebrows, eyes, nose, mouth, ears,
  glasses, extras (sparkle face), face paint (brush face). **Y** puts the cursor on the open
  category's icon from anywhere outside a palette. D-pad up/down moves along the bar and wraps.
  Moving only highlights; **A** opens the category.
- **Tabs:** **L/R** switch tabs and wrap round. Each category remembers its tab. A tab switch puts
  the cursor on that tab's current choice (top-left if there is none).
  - Hair: Sets | Fringe | Back. Colour belongs to the Sets tab.
  - Eyes: eyes | upper lashes | lower lashes | eyelid creases | eye bags | eye area | highlights.
  - Extras: upper lines | lower lines | facial hair A (chin) | B (around the mouth) |
    C (chin tip) | mole | eye makeup | cheeks and freckles.
- **Grids:** 5 columns, scrolling vertically (one long list, no pages). Opening a category scrolls
  so the current choice is the 3rd visible row. D-pad right from the bar lands on column 1 of the
  top *visible* row. Down from the last row wraps to the first; up from the first wraps to the
  last row's last item. Left from column 1 goes back to the bar. Moving only highlights; **A**
  selects (the choice keeps a dark orange square).
  - The eye sub-tabs (lashes to highlights) have an **Undo** item after their options, which the
    cursor stops on like an option.
  - The first option removes the part (**None**, or a blank face) everywhere except hair (bald)
    and ears (plain ears, whose adjustment buttons are greyed out). With None chosen the
    right-hand column has no palette or buttons.
- **Right-hand column:** D-pad right past the grid's last column. Entering from the top visible
  row lands on its top item.
  - Palette button (current colour shown beside it); glasses have two (frame, then lens).
  - The 5x2 adjustment buttons. Blank slots are still cursor stops.
  - **Reset**, then sometimes more (the mouth's lip toggle; on Face the 14 skin presets in 2
    columns sit beside the grid instead).
- **Adjustment buttons ("sliders"):** pairs, one step per press: down/up, closer/apart, rotate
  one way/the other, smaller/bigger, flatter/taller. The right button moves up, apart, bigger or
  taller. A button greys out at its limit, so extra presses are harmless. Reset restores the
  defaults.
  - Mouth rotation, upper and lower lash rotation, crease and eye-bag rotation and highlight
    rotation have **no limit**: they turn all the way round.
  - One eye-rotation step turns each eye about 13 degrees; the right button raises the outer
    corners.
  - The mole's second row moves it left/right instead of spacing a pair. Each step moves it about
    13 px across the screen; each vertical step about 8 px up. Vertical 0 is below the chin,
    the default (10) is on the cheek and 30 is on the forehead.
  - The cursor does stop on a greyed-out button, but shows no orange highlight there, only the
    hand. tfb looks for the glove when the top button is greyed out.
- **Short rows:** the option grid is 5 per row except that glasses' row 8 has 4 (then 5 per row
  again, 12 rows in all). The eye tabs' second row is short too (the last option, then Undo). Going
  down from the end of a row into a shorter one, or right from the end of a row, leaves the grid
  for the right-hand column, so move left first.
- **Palette screen** (A on the palette button): a left column (two for skin) of the category's
  presets plus the shared **10x10 grid of 100 colours**. The cursor opens on the current colour.
  - The **D-pad can't cross from the presets to the grid**; the **left stick** can (it keeps the
    row). Holding the stick left, then up, parks on the first preset.
  - **A** picks a colour and leaves the palette open; **B** closes it. R closes it and also
    switches tab.
  - Only skin's presets are colours of their own; every other part's presets are grid colours.
    Eye area has 8 presets and no adjustment buttons.
  - Facial hair A's options 2-4 (grey stubble shading) have no colour: the palette button is
    greyed out and the cursor shows only the hand there.
  - Glasses have a second palette button for the lens colour (6 presets, all grid colours). It's
    greyed out, so A does nothing, unless the glasses have tinted lenses (e.g. option 21).
- **X** = Undo (once something changed). **−** = "I give up" (never sent), **+** = "I'm done!"
  (sent only after you type `done`).
- **Face paint** (last bar icon) opens a menu: Add face paint, Copy from another Mii, Remove face
  paint. "Add face paint" opens the drawing screen with any existing paint loaded:
  - A square canvas at screen x 385-895, y 155-665 (510 px); paint pixels are 2 screen px at the
    default zoom, so the canvas is about 256x256. Transparent where unpainted; paint can go past the
    face outline (ears, whiskers). The canvas shows the face's parts faded behind the paint, but on
    the Mii itself the **parts draw on top of the paint**: paint can't hide a part, only sit behind it.
  - Toolbar: undo/redo (L/R), move, select, text, stamp, shapes, fill, pen, eraser, eyedropper,
    effects, settings, then I'm done! (+) and Quit (-).
  - Pen menu (tap the pen again): hard, soft and pixel pens; 6 round and 6 square sizes (smallest
    1 px); Straight and Smooth lines; Lighten/Darken/Overlay blending; Outline; Alpha lock.
  - Colours: 9 slots down the right edge. Y on a slot opens Palette (84 colours, 12x7, plus the
    Mii's hair and skin colours) and Colour picker (R): a saturation/brightness square at
    x 415-988, y 252-553 and a hue bar at y 609, x 490-940.
  - **Touch input from sys-botbase works here**, and drawing by touch was tested on a throwaway
    Mii (2026-11-03): a 60x80 patch of a painted cat ear, 4 colours, came out 3431 of 3432
    pixels right in 141 s.
    - Canvas pixel (x, y), 0-255, is screen (384 + 2x, 154 + 2y); a tap paints exactly that pixel.
    - `touchDraw` steps up to 96 px are fine; repeat the last point, or the stroke can stop short.
      It runs on sys-botbase's worker thread and a touch point really takes about 2 x `pollRate` + 8 ms
      (42 ms at 17, 71 ms at 34), so **wait the whole time before sending anything else**: a getVersion
      barrier doesn't wait for it, and an overlapping stroke paints streaks. Tested on the canvas in
      1 px steps: nothing lost at `pollRate` 11 to 34; at 8, strokes break. Taps queue in the main
      loop and land about 58 ms apart at 14 and over; at 11 they start to get lost.
    - Drags that never get 12 screen px from touch-down draw only their first pixel (a tap/drag dead
      zone). Once past it the whole path draws, from touch-down, even when it got there in 1 px
      steps, and from then on 1 px steps draw exactly, across rows or diagonally. So one touch can
      snake through a whole patch of a colour; only what can't get that far is tapped.
    - The square pens paint 1, 3, 7, 13... canvas px, centred on the touch (there's no 2 px one). The
      second square button is the 3 px; its middle is navy, so read the orange from a corner of the button.
    - Tapping a colour slot selects it; tapping the **selected** slot opens its colour editor
      (and later taps then land in the editor). Track the selected slot.
    - Eraser menu (tap the eraser twice): hard and pixel erasers, 6 round and 6 square sizes in the
      same places as the pen's (1 px square at 446, 331), **Erase all** at 632, 427 (never tapped),
      Straight, Smooth, Outline. Dragging along canvas row y erases just that row at 1 px.
    - Under an empty canvas the Mii's head shows against a checkerboard of two cool greys,
      (201, 205, 204) and (232, 236, 235). The JPEG bleeds the cream frame into the lower half of
      the canvas's last row, so read the head from cells whose every screen pixel is off the
      checkerboard.
    - Head height by face shape (0-based option, crown y in the creator's preview; chin 558 on all):
      0, 2, 5, 7 = 252 (lowest); 4 = 248; 1, 3, 6, 8, 9 = 243; 14, 15 = 236; 10-13 = 225. Width is
      x 165-407, except 7 and 8 (161-411). 1 is the default for a new Mii.
    - In the pen menu, tapping the pen type or size that's **already chosen** closes the menu, so
      the next tap lands on the canvas. A new Mii's editor starts on the hard pen, 3rd round size.
    - The colour picker's square isn't linear and isn't drawn in the colours it gives. Measured
      on the slot swatch (which matches the paint): saturation 0 / .10 / .21 / .34 / .53 / 1 at
      x 420 / 533 / 646 / 759 / 872 / 985; brightness 1 / .90 / .79 / .65 / .47 / .05 at
      y 256 / 316 / 376 / 436 / 496 / 549. One correction from the swatch then gets within ~4.
  - Quit asks "Are you sure you want to stop without changing the face paint?" (Hang on! /
    Yeah, I'll stop). After that the creator's Undo stays greyed if nothing else changed, and
    I give up (-) leaves the edit with no prompt.
- **Getting to Add a Mii after starting the game** (checked 2026-11-12; sys-botbase's controller works with the
  Joy-Cons attached): the title screen's Press A; the day's MiiNews if there is one (A through it, then A once more
  for "Thank you for watching."); on the island, **X** opens the menu with the cursor on **Add a Mii** at the top
  (Save is at the bottom), and A opens it. Don't press A on the island itself: it chats with the nearest resident.
- **Discarding a new Mii** (Add a Mii › From scratch): I give up (-) asks "Exit without finalising
  the Mii?" (Hang on! / Yep, cursor on Yep). After a lot of work (seen after a full face paint) a
  second prompt follows: "Do you want to temporarily save the Mii you're working on so you can
  continue editing it later?" with the cursor on **Yes, please!**; pick **No need.** (left) to
  discard. Back on Add a Mii the resident count is unchanged.
- **Edit screen** (A on a resident): Edit face, Body type, Remove Mii (never pressed), name,
  birthday, voice, personality... **Y = Parts list**: a read-only summary of every part used.

## After the face

Seen once, adding a new Mii on 2026-11-03. In order, after the creator's I'm done! (+):

1. **Height / Body type**: two sliders with your other Miis lined up for comparison. D-pad up/down
   picks the slider, left/right moves it; a press is a small step (about 2 screen px, so about 60 from the middle to either end). + = Okay.
2. **Name**: the system keyboard. Touch works on its keys (Shift at 195, 620). + accepts the
   suggestion first and turns Done into OK, so it takes two presses. Then a name screen with Okay (+).
3. **Gender**: Male, Female, Non-binary (D-pad, A). X opens dating preferences. + = Okay, greyed
   until one is ticked. **Male and Female skip straight to the birthday**, with a dating default
   already ticked (Female got Male); screens 4 to 6 only come up for Non-binary.
4. **Pronouns**: He/Him, She/Her, They/Them. A moves straight on.
5. **Dating preferences**: any, several or none (none shows as "Not interested"). + = Okay.
6. **Event outfits**: three choices across the bottom, Either is okay in the middle. A moves on.
7. **Birthday and age**: day, month and age start as ??. **Touch does nothing here.** D-pad
   left/right picks the field, up changes it, A does nothing on a field. The first press on Day sets
   it to 01 and fills Month with 01 as well; the first press on Age sets 18. Right of Age is a "Don't age" tick box (A). + = Okay.
8. **Voice**: Simple and Custom tabs (L/R). Simple is 5x2 plus a random button; A picks. + = Okay.
9. **Real-world family**: Yes or No. No moves straight on.
10. **Personality**: 5 rows (Movement, Speech, Energy, Attitude, Overall) of 8 squares. D-pad moves,
    A ticks; the column carries between rows. + = Okay, greyed until all 5 are ticked.
11. **Summary**: "Does everything look good?" with Edit face, Body type and every setting. Y = Parts
    list. **+ = Add Mii, which adds it to the island.**
12. The game then names a personality type (+ = Okay), says it's time to build a home (A), and
    offers placing the house: L/R rotate, A place, Y **Let Mii choose**. The Mii then introduces
    itself in its room.

Tested on a throwaway Mii on 2026-11-04, all the way to the summary and back:

- The system keyboard takes touch for letters, Shift and Space ("Test Mii" came out right).
- **The whole keyboard** (pictured 2026-11-08): four rows of 11 keys on every page, and tabs along the
  bottom: ABC, #+= (symbols), ÀÁÂ and ÑŃŅ (accented letters).
  - ABC also has - / : ' , . ? ! at the ends of its rows.
  - It always opens on ABC, even if it was left on another page.
  - A page stays until another tab is tapped.
  - Shift lasts one key on the accent pages too: Shift then á types Á.
  - The accent pages have three keys of two letters (dž, dz, ij), which tfb doesn't use.
  - B deletes a letter; B on an empty box closes the keyboard, and more B steps back out of the screens.
  - Typed by tfb's map and checked on the TV: Sebastián, Green M&M, Leon S. Kennedy, César Zeppeli,
    Ñoño Øster-Łódź.
  - Of 338 names in shared files, 11 used something beyond letters and digits (- . & á é). All can be
    typed now. For a character the keyboard lacks (Japanese, say), tfb asks you to type the name on the
    Switch, checks the name screen is showing when you press Enter, and carries on (tested on the TV).
- **B** steps back one screen at a time from the summary to the creator, keeping what was entered,
  so nothing has to be added to try these screens.
- The summary's only way forward is **+ = Add Mii**. tfb's after-face code refuses to press + there
  unless the typed yes has come first.
- On the voice screen the Mii says a line when you pick a voice: **the mouth part animates** (a black
  open oval in the mouth's place), so a painted mouth won't move, and a mouth part must exist to talk.

## Hair, in more detail (2026-11-04)

- Choosing a **set** replaces fringe and back, and the Fringe and Back tabs then show nothing chosen.
  Choosing a fringe or a back after that brings back the **previous** fringe or back, not the one from
  the set, so a character built from separate parts should set both.
- The right-hand column is palette, **Sub colour** tick box, second palette, then the mirror button
  (Back has the tying styles above it). Greyed items are still cursor stops. The column is greyed out
  on a tab with no choice in it, and the tick is per part, so it goes on the tab of the last choice.
- **Sub colour** paints streaks on short styles and an ombre on the tips of long ones. Its palette is
  the same 8 presets and 100-colour grid as hair.
- **Mirror button:** flips the style left to right. A again flips it back.
- **Tying styles:** three choices on long back hair (options from about 54; none on shorter ones).
  Coming down from the second palette the cursor lands on the middle one. The mirror button only comes
  alive on some of them. A tying style chosen on a long back **carries over** to a short back chosen
  after it (greyed but highlighted; measured 2026-11-09), so shared Miis can have a short back with a
  tying style. tfb's correction ties back 61 first, then picks the short one.
- The Back tab turns the Mii side-on while it's open.

## What the creator stores (measured by reading its memory)

Each choice was made on a throwaway Mii and the record read back (`config/part_ids.json` has the numbers).

- **Sliders:** one press is one step of the stored number. Most store the presses from the left limit, or a fixed
  number minus them for "vertical".
- **Eye details** (lashes, creases, bags, highlights) store an offset from the eye shape's own default, wrapped
  round (size 15 values, stretch 7, position 32, 33 or 37). Reset always gives 0. **Where the buttons stop depends
  on the eye shape**, not on which detail is chosen: eyelid size stops at stored 7 on eye option 22 and 12 on option 61.
  Eye bags stretch on eye options 24 and 34 stops at stored 2 going right and 3 going left, so 3 is six presses
  left of 2 rather than one right (measured 2026-11-09; the eyes' own sliders and the bags' size don't move these
  stops). Choosing another eye shape shows that shape's own detail values, and choosing the first one again brings
  the old ones back.
- **Mouth lip toggle:** the seventh stop down from the palette button, below Reset. Options 21 to 31 start with it on.
- **Moustache:** the third row's right button turns it upside down, the left one back.
- **Hair:** a set stores its number. A fringe and back store the back's number, the fringe's and a back piece's. Back
  hair's low bits are the tying style: none 0, both sides 3, one side 1, and the mirror button changes 1 to 2.
- **Sub colour:** the tick on the sets and back tabs and the one on the fringe tab are separate flags; the colour is shared.
- **Height and build:** 0 to 127, one press a step, default 64.

## Palette House (making your own items)

Seen on the console, 2026-11-06. On the island map it's the building labelled **Studio Workshop**; tapping it opens the Palette House.

- **New creation** › What do you want to create? Food, Clothing, Treasures, Interiors/Exteriors, Objects, Landscaping (some greyed until unlocked; on this island Food and Treasures were open), with a count of creations out of 100.
- **Food** › Which base? Blank, plate, bowl, box, can, or Base on existing creation.
- The drawing screen is the same as face paint: same tools, same 9 colour slots, same canvas position (screen 384 + 2x, 154 + 2y). The colour editor sits **40 px further right**, with no column of the Mii's colours (`paint.item_shift`). `tfb paint` detects this.
- **Changing a slot's colour doesn't change what it already painted**, so a picture isn't limited to 9 colours. Each colour past that only costs the time to set it.
- **Quit** (-) asks "If you stop now, you'll be returned to the menu" (Hang on! / Yeah, I'll stop, cursor on the second), then **"Do you want to temporarily save your progress?" with the cursor on Save**. DLEFT moves it to Don't save.
- **I'm done!** (+) opens the Switch keyboard, "What kind of food is this?". + takes the suggestion and + again finishes. Then Singular or Plural, Okay (+). Then the name page, Next (+).
- **Describe this creation**: Taste (Neutral, Sweet, Spicy, Salty, Sour, Oily, Awful), Type (None, Vegetarian dish, Meat dish, Fish dish, Egg dish, Rice dish, Noodle dish, Bread, Sweet treat, Fruit, Drink), Temperature (Room temperature, Hot, Cold), Size (Tiny, Small, Medium, Large), Lighting (off by default, with a style). That's right (+) finishes.
- "This creation is now available at the Supermarket." The food then shows first in Fresh Kingdom's Daily Specials at £5.00.
- On the singular or plural screen the d-pad goes to **Okay**, not to the choices, so A there moves on as singular. Tap Plural instead (843, 364). `tfb item` checks the screen before every step, because presses that run past the end land in the Supermarket and buy things (one test bought six items).
- Choosing an option closes its list, with the cursor back on that row.
- Quit and its two dialogs also work by touch: Quit (1184, 86), Yeah, I'll stop (812, 540), Don't save (466, 540).
- A finished item opens on its name with **Go shopping!**, Keep creating and Finish, the cursor on Go shopping!. DDOWN goes to Finish, which returns to the island.
- **Treasures** › Anything, Books, Music, Videos, Video games, **Pets**. Clothing and the rest stay greyed until unlocked, and each has its own count (Food x/100, Treasures x/100, Clothing x/300).
- **Pets**: the game explains that you can recreate real-life pets, and that whatever you draw, residents take it for walks and treat it like family. Bases: Blank, dog, cat, bird, teddy bear, or Base on existing creation. Those two messages show the first time only. The canvas, keyboard ("What kind of pet is this?"), singular or plural and name screens are the same as a food's.
- **Describe** for a pet: Trait (Not set, Funny, Mystical, Fierce, Unusual, Fascinating, Charming), Movement (Trotting, Hopping, Floating, Crawling, Gliding), Sound (a word typed on the keyboard, which the game then says, with a Voice type), Lighting, and Y for which way it faces.
- **Anything** (Treasures): bases Blank, plinth, wooden frame, photo frame, display case, or Base on existing creation. The keyboard asks "What kind of thing is this?". **Describe**: Trait (Not set, Funny, Mysterious, Terrifying, Unusual, Puzzling, Embarrassing), Vibe (Not set, Shiny, Delightful, Striking, Suspicious, Old-fashioned, Unapproachable, Energetic), Lighting.
- **Music** (Treasures): "create album covers for records". Bases: Blank (a plain sleeve) and four ready-made ones, each a 3D sleeve with a real record sliding out, and the preview beside the canvas shows it. The canvas is the sleeve, edge to edge. The keyboard asks "What kind of music is this?". **Describe**: Content (Not set, Upbeat, Emotional, Full-on, Educational, Challenging, Charming), Vibe (Not set, Elegant, Intense, Cool, Dancy, Chill, 8-Bit, Lively, Cheerful, Poppy, each with a note), Lighting. The Vibe list stays open after A, and + (Okay) closes it.
- From the finished item, DDOWN then DLEFT reaches Keep creating, which goes straight back to the same category's bases
  (cursor on Blank base again, 2026-11-08).
- A painting kept to finish later: answer no at the end of `tfb item`, leave the canvas open, then run the same
  command with `--finish-only`. (`--resume` is for a paint that was interrupted part-way.)
- A finished pet goes on sale at **your Treasure Shop**, £5.00. Reaching 10 creations set off a MiiNews bulletin and a bronze palette trophy, showing the creations on screen.
- Reaching 20 creations set off a second bulletin and a silver palette trophy.
- **Books** (Treasures, right of Anything): two first-time messages ("draw covers for books, magazines,
  newspapers, or anything else a Mii might like to read"; gifts for the island's bookworms). Bases: Blank,
  Comic, Book, Notebook, Newspaper, or Base on existing creation. The blank base first asks "What should
  the book colour be?" (a 12 x 7 palette, a Colour picker tab on R, Okay on +). The canvas is the usual
  square, but only its middle is the cover: screen x 460-819 (canvas x 38-217, 180 wide), the sides grey.
- **Videos** (Treasures, below Anything): two first-time messages (images "that'll show on TV screens";
  shows or films residents watch). Bases: Blank, Scenic vista, Theatre, Cinematic, News. The picture is a
  wide strip: screen y 280-541 (canvas y 63-193, 131 high, about 2:1).
- **Video games** (Treasures, below Books): no first-time message seen. Bases: Blank, Fighting game,
  Platformer, Heroic quest, Cyberpunk. A 16:9 strip: screen y 266-553 (canvas y 56-199, 144 high).
- **Describe** for Videos and Video games: Content (Not set, Funny, Emotional, Terrifying, Educational,
  Challenging, Embarrassing), Vibe, Lighting (on). Videos' Vibe: None in particular, Kiddy, Terrifying,
  Nostalgic, Fantasy, Mystery, Nature, Variety show, Educational, Action. Video games': Not set, Retro,
  Fighting, Puzzle, Terrifying, Racing, Sports, Dance, Cosy, Adventure. The Vibe list stays open after A and
  takes neither B nor an early +; + (Okay) closes it once it has settled. The keyboard asks "What kind of
  video game is this?" (or video, book).
- **Describe** for Books: Content (the same seven), Blurb ("Something that might be written in this book":
  I'll type it!, or (No book text), What follows is 100% true., Thanks for everything, Nan., WARNING: DO NOT
  READ., Knowledge lights the dark., What makes a friend a friend?, 'Snot hard to quit nosepicking!, News
  that shook the world.; stays open until Okay), Cover style (three), Colour, Lighting (off).
- Quitting a Treasures canvas asks "Do you want to temporarily save your progress on your treasure?",
  cursor on Save; DLEFT, A = Don't save.
- On the island map the Palette House is the round red building with a brush on its roof, by the water
  south-west of the Ferris wheel ("Studio Workshop"). The map takes no touch; steer with the d-pad and A.
  - The island view is the map: a hand cursor sits in the middle of the screen and **holding the d-pad
    pans the view** under it (about a screen width every 2 seconds). The right stick zooms a little
    (down out, up in). Minus and plus did nothing visible here. A building's name shows when the cursor
    is on it, and A goes in. (2026-11-08)
- **Anything › Wooden frame base** (the third base) puts a wooden frame and a thin grey edge on the canvas
  itself. The picture shows in canvas x and y 21 to 234 (214 x 214); `tfb item --frame` paints only
  there, so the frame stays. The canvas starts light grey (#f0f0f0) inside it.
- **List of creations** (Palette House, right of New creation): tabs by category (L and R), newest first (- sorts), ZL and ZR for more pages. A on an item shows its picture, name, Singular or Plural and settings, with **Redraw** (cursor starts here), **Edit** for the settings and **Delete** top right. Delete hasn't been pressed.
