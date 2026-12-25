# Save and Mii format research

Researched 2026-10-30. Research only: nothing here has been run against a real save or console yet.
Items marked **unconfirmed** come from a single community source or from inference.

## Short answer

- **Yes, there is public documentation and tooling** for Tomodachi Life: Living the Dream's save
  files, much more than expected. Within days of the demo (25 March 2026) and the launch
  (16 April 2026), the community had reverse-engineered the save container and the Mii appearance
  record. There are browser and CLI save editors and a Mii share format (`.ltd`).
- The game keeps its own Mii format, **`CharInfoEx`** (152 bytes), stored in `Mii.sav`. It is an
  extended relative of the Switch system's `nn::mii` CharInfo, with many extra fields. It is not the
  system Mii database.
- The game can **import** a Mii from the console's Mii Maker ("From Switch Console"), but LtD Miis
  cannot go back to the console (**unconfirmed**, community guides only).
- Button automation is still the right primary approach, but direct save injection is now a
  realistic alternative, and the published `CharInfoEx` layout and colour tables are directly useful
  for the button approach. See the Conclusion.

## Living the Dream's save data

### Files

Title ID **`010051F0207B2000`** (from the eShop URL and the ltdsave.app guide).

A dump made with Checkpoint or JKSV contains:

```
Player.sav    global state: money, inventory, progress, the in-progress ("draft") Mii
Mii.sav       everything about the island's Miis (about 2.9 MB in a sample save)
Map.sav       island layout
Ugc/          user-generated textures, e.g. UgcCloth000.canvas.zs, UgcCloth000.ugctex.zs
```

The game writes the three `.sav` files together and expects them together. Saves are not encrypted
once dumped by Checkpoint/JKSV (the editors read them directly).

### Container (shared by all three .sav files)

From the ltdsave.app save reference (alexislours/docs.ltdsave-app):

- Little-endian. 32-byte header: magic `0x01020304`, `format_version` (matches `FormatVersion` in
  the game's `GameDataList.Product.*.byml`), `save_data_offset` (start of the heap), zero padding.
- Then a flat table of 8-byte `(hash, slot)` entries grouped by data type. Each group starts with a
  sentinel entry (`hash == 0`, `slot == type`). Types run Bool, BoolArray, Int, IntArray, Float, …,
  Binary, BinaryArray, UInt, …, WString64Array, Bool64bitKey, in a fixed order.
- Values that fit in 4 bytes sit inline. Anything bigger is stored in the heap, and the slot holds a
  file offset. Variable-length payloads start with a 4-byte length or element count.
- **Field names are never stored**, only their **Murmur3 x86 32-bit hash** (seed 0, UTF-8 name).
  Names come from the game's own data (tlmodding/ltd-gamedata).
- This is the same hash-keyed "game data save" style used by other recent Nintendo EPD games. An
  ImHex pattern for it is published on the container page.

The format is tied to `format_version`. A game update could change it.

### The Mii appearance record: CharInfoEx

- Stored in `Mii.sav` as `Mii.CharInfoEx` (hash `0x881CA27A`, a `BinaryArray`), one element per
  Mii. Each element is a 4-byte length (`0x98`) plus **152 bytes** of `CharInfoEx`.
- ShareMii's code walks 69 regular slots in `Mii.sav` plus one draft slot, which suggests a 70-Mii
  island limit. **Unconfirmed.**
- The documentation state for this field is "partial": the layout is known, and most fields are
  named, but the last byte is called `unkDefault45`.
- Layout (from the hex pattern by Arian and SuperSpazzy, and tlmodding/charinfo-ex):
  - 16 bytes create ID (shown as a UUID), `name` as 11 UTF-16 characters, `fontRegion`, `gender`,
    `height`, `build`, `regionMove`, a flags byte (bangs side, dual-colour back/bangs, eye shadow
    on, mouth flip, moustache flip, mole high).
  - Face: `facelineType`, `facelineColor`; **two wrinkle layers** (lower and upper, each type, scale,
    aspect, x, y); **two make-up layers** (type, colour, scale, aspect, x, y).
  - Hair: `hairType` (u16), `hairColor0`, `hairColor1`, `hairTypeFront`, `hairTypeBack`, side flags.
  - Ears: type, scale, y.
  - Eyes: type, colour, scale, aspect, rotate, x, y, eye-shadow colour; **eye highlight**, **upper and
    lower eyelashes**, **upper and lower eyelids**, each with its own type, scale, aspect, rotate, x, y.
  - Eyebrows, nose (type, scale, y), mouth (type, colour, scale, aspect, rotate, y), beard and short
    beard, moustache, **two glasses layers**, mole (scale, x, y).
- Colours are indices into a **100-colour palette**. charinfo-ex publishes the RGB value of every
  index (`ColorIndex.ts`) and the order the colours appear in the game's picker (`ColorOrderLTD`,
  100 entries, plus the Mii Studio order). Example values from a real Mii: `facelineColor` 100,
  `hairType` 258, `height` 65, `build` 64.
- Face paint (drawing over the face) is separate. `MiiMisc` holds `FacePaintIndex` and
  `IsFacePaintFront`, and the texture lives in the `Ugc/` folder as a 256×256 image
  (TomoKoreFacepaintTool converts it; ltdsave.app can replace it with your own image).

### The draft Mii

The Mii creator's in-progress Mii is kept in **`Player.sav`**, under `UGC.SuspendMii` (its own
`CharInfoEx` plus `IsCopy`, `IsFacePaintFront`, `ImportHeadwearId`, `ImportHeadwearColorIndex`; all
"undocumented" so far). ShareMii can import a `.ltd` file into this draft slot and resets the
face-paint slots so the game "doesn't get confused". Its README notes that importing into the draft
keeps only the appearance.

### Tools

| Tool | What it does | Status |
| --- | --- | --- |
| [alexislours/ltd-save-editor](https://github.com/alexislours/ltd-save-editor) (ltdsave.app) | Browser editor for Player/Mii/Map, UGC texture replacement, ShareMii import/export, raw hash browser. Publishes `@alexislours/ltd-savedata`, `ltd-sharemii`, `ltd-textures` on npm | Active (updated 2026-09-16), AGPL-3.0 |
| [alexislours/docs.ltdsave-app](https://github.com/alexislours/docs.ltdsave-app) | Field-level save reference, container, hash and data-type docs | Updated 2026-06-16 |
| [tlmodding/charinfo-ex](https://github.com/tlmodding/charinfo-ex) | `CharInfoEx` parser/writer (TypeScript), colour tables, ImHex pattern | 0.0.5, April 2026, MIT |
| [Azkun/ShareMii](https://github.com/Azkun/ShareMii) | Web tool: export one Mii as `.ltd`, import into a slot or the draft | Updated 2026-10-17 |
| [Star-F0rce/ShareMii](https://github.com/Star-F0rce/ShareMii) | Original Python ShareMii, defines the `.ltd` format | GPL-3.0 |
| [alexislours/tomo](https://github.com/alexislours/tomo) | Rust CLI for the game's file formats (SARC, BYML, MSBT, BNTX, zstd, …) | Updated 2026-08-31 |
| [tlmodding/living-the-dream-save-editor](https://github.com/tlmodding/living-the-dream-save-editor) | Early C# editor; the base the browser editor credits | Archived 2026-04-30 |
| [Timiimiimii/TomoKoreFacepaintTool](https://github.com/Timiimiimii/TomoKoreFacepaintTool) | Converts face-paint textures to and from normal images | 2026 |

### The `.ltd` share file, as checked on 370 real files

| Offset | Size | What |
| --- | --- | --- |
| 0 | 1 | Version (3 on every file seen) |
| 4 | 4 | `98 00 00 00`, the record's length |
| 8 | 152 | `CharInfoEx` |
| 160 | 72 | 18 four-byte numbers, below. |
| 232 | 64 | Name, UTF-16 |
| 296 | 128 | How the name is pronounced |
| 424 | 3 | Dating: male, female, non-binary |
| 428 | | `A3 A3 A3 A3`, then the face paint as one zstd frame (262,144 bytes when expanded), or nothing at all if there's no paint |
| | | `A4 A4 A4 A4`, then the game's texture of it |

Things that caught me out:

- **Search for the frame's end, not the next marker.** The compressed paint can happen to contain `A4 A4 A4 A4`, so
  let the frame end itself.
- **Paint is not a plain image.** It's 1024 bytes a row, in the Switch's block-linear layout
  (block height 16 lines of 8), RGBA with linear colour: raise to the power 1/2.2 to get what's on screen. Checked
  against the sharing site's pictures: 38 of 39 identical in colour.
- **Soft edges.** 16 of 297 painted files have part-transparent pixels, from pictures imported with other tools.
  The game's pen is solid, so those get painted or left out at half opacity.

Button-automation prior art in this game (for drawing, not Mii creation):
[JeanSamGirard/tomodachi-print](https://github.com/JeanSamGirard/tomodachi-print) (NXBT Bluetooth
macros; 80 ms presses with 150 ms waits to stop the game dropping inputs),
[ztc0611/printing-the-dream](https://github.com/ztc0611/printing-the-dream) (microcontroller), and
maurovideosmr-wq/Tomodachi-Life-Living-the-Dream-Texture-draw (Pro Micro as a USB gamepad).

No public sys-botbase memory offsets turned up, so I looked for my own. The creator's working copy of the
record can be **read** with `peek` while you build a Mii, at heap offsets `0xBA3F53A4` and `0x8A925E40` (and
`0xBA723BC0`, `0xBA725620`, where height and build are live), on game build `b39fef373fb12154`. They stayed put when
leaving and re-entering the creator; a game restart isn't tested. `tfb shared` reads them only to check its work.
It never pokes, and never touches the save.

#### The 18 numbers at 160 (checked 2026-11-07)

| Row | What | Range | How it was checked |
| --- | --- | --- | --- |
| 0-4 | Personality: thinking (Attitude), energy, speech, overall, movement | 1-8 | Rick Sanchez's upload shows his summary ("Outgoing: Dynamo"); this order gives that type, as do 24 of the 120 possible orders. Not otherwise checked. |
| 5 | Voice depth | 0-50 | The console's 10 Simple voices each set fixed Custom values. 33 of 370 files match one exactly with rows 5, 6, 8, 9, 7 as depth, speed, pitch, rise and fall, melody; no other order of 5, 6, 8 matches more than 5. |
| 6 | Voice speed | 0-50 | as above |
| 7 | Voice melody | 0-5 (shown 1-6) | as above |
| 8 | Voice pitch | 0-50 | as above |
| 9 | Voice rise and fall | -25..25 (slider 0-50) | as above |
| 10-13 | Not known (look like ids) | | |
| 14 | Birth year, or -1 | | 199 files have a year (the Mii ages); the rest -1 |
| 15 | Birthday day, 0 = none | 0-31 | Rick: 26 January, as his upload shows |
| 16 | Fixed age, or -1 | 0-151 seen | With no year: Don't age is ticked (Rick: 82, as shown) |
| 17 | Birthday month, 0 = none | 0-12 | 66 files have no birthday |

On the console: a birthday can be left empty, and so can the age. With no age, Okay leads to "Is X a
child or an adult?" (where that answer is stored isn't known). Ages run 0 up (holding up passes 134);
"Born in" is this year minus the age, one less if this year's birthday is still to come. The Custom
voice tab (R) has Speed, Pitch, Depth and Rise and fall, 51 positions each, and Melody 1-6.

Greyed-out palettes (swept 2026-11-07 over every option of every coloured part): only cheeks 6,
facial hair 1-3 and bald hair. The colour still carries over from another option (`colour_first`).

## Earlier Switch Mii formats (context)

The console's own Mii system (`nn::mii`, the `mii:e`/`mii:u` services), as implemented in the
Ryujinx emulator's source and described on Switchbrew and in community references:

| Format | Size | Notes |
| --- | --- | --- |
| `CharInfo` | 0x58 (88) bytes | Unpacked, one byte (or so) per field. What games and the MiiEdit applet pass around. No checksum |
| `CoreData` | 0x30 (48) bytes | Bit-packed appearance |
| `StoreData` | 0x44 (68) bytes | `CoreData` + 16-byte create ID + `DataCrc` (CRC16) + `DeviceCrc` (CRC16 seeded with the console's device ID) |
| `Ver3StoreData` | 0x60 (96) bytes | The 3DS/Wii U format, used for amiibo and Mii QR codes; Switch converts to and from it |
| Database | `MiiDatabase.dat` in system save `0x8000000000000030` | Magic `NFDB`, up to 100 `StoreData` entries (0x1A98 bytes) |
| Mii Studio | Browser local storage / encoded string | Nintendo's web Mii editor; community calls the local-storage format "MNMS" |

`CharInfoEx` reuses CharInfo's field names (faceline, hair, eye, eyebrow, nose, mouth, beard,
moustache, glasses, mole) but adds the second wrinkle, make-up and glasses layers, eye highlights,
eyelashes, eyelids, two hair colours and front/back hair, and a much bigger colour palette. So a
system Mii can be imported into LtD, but a CharInfo cannot express everything LtD's creator can.
How the game maps a system Mii on import is **unconfirmed**.

### Does LtD use system Miis?

No, it has its own store in `Mii.sav`. It can **read** the system database when you choose "From
Switch Console" in the game's Add Mii menu (community guides only; the Wikipedia article does not
mention it). The game has no online features, so Miis cannot be shared online. Guides say the way to bring a Mii in from a 3DS or amiibo is
to copy it to the console's Mii Maker first. Guides also say LtD Miis cannot be copied back to the
console or other games. No in-game QR scanner is confirmed.

Note for this project: the system Mii Maker route is another possible input path (write a system
Mii, then import it), but it would lose LtD's extra features and still needs button work in the
game, so it does not help.

## Backups: JKSV and Checkpoint

Back up before any experiment, even with button automation only (a bad macro can still save over a
Mii).

- **Checkpoint** ([BernardoGiordano/Checkpoint](https://github.com/BernardoGiordano/Checkpoint),
  latest 5.3.0, 2026-10-13). Launch it from the Homebrew Menu (start any game while holding R). Pick Tomodachi Life: Living the Dream, press A on "New..." and name the backup.
  It lands in `sd:/switch/Checkpoint/saves/0x010051F0207B2000 Living the Dream/<name>/`. Restore by
  selecting the backup and choosing Restore. 5.3.0 fixed restores inflating saves to over 64 MB and
  added a configurable wireless-transfer port (default 8000).
- **JKSV** ([J-D-K/JKSV](https://github.com/J-D-K/JKSV), latest release 2025-12-02). Same idea; the
  steps differ slightly. ShareMii's README names both.
- Keep an untouched copy of the first dump on the computer. Restore with the same tool you dumped
  with, and keep the folder name.

## Conclusion

**Button automation stays the primary approach.** Reasons:

1. It goes through the game's own creator, so the game validates every value, and the Mii gets a
   normal creation history, name, personality and voice the way a player would set them.
2. No save writes, no closing the game, no restore step, and nothing depends on reverse-engineered
   fields that are still "partial" or "undocumented", or on a `format_version` a patch could change.
3. It needs only sys-botbase, already working here (v2.41, tested 2026-10-20).

What the research changes:

- **Use `CharInfoEx` as the internal face model.** The photo-to-Mii step should output CharInfoEx
  field values, because those are exactly the parameters the creator exposes (types, scales,
  aspects, rotations, positions, colour indices). The button driver then turns each field into
  presses. The charinfo-ex colour table and `ColorOrderLTD` give the RGB value for each colour index
  and its position in the picker, which is what nearest-colour matching and grid navigation need.
  The same JSON can later be written to a `.ltd` file for the save route.
- **Save injection is a realistic fallback.** If button entry proves too slow or unreliable, write
  the CharInfoEx into the **draft Mii** slot in `Player.sav` (as ShareMii does), restore the save
  with Checkpoint/JKSV, then open the creator in game and finish name, personality and voice by
  hand. This avoids touching existing Miis in `Mii.sav`. It costs a game exit and a restore per
  Mii, and carries a corruption risk, so always keep backups.
- **Face paint is the one place where save injection beats buttons outright.** The game accepts a
  256×256 face-paint texture, and ltdsave.app can replace it with any image. A photo-derived face
  paint could look far more like the person than parts alone. Drawing it with button presses is
  possible (tomodachi-print does this for Palette House drawings) but slow.
- Things that would push further towards save injection: Nintendo patching the creator's controls,
  sys-botbase stopping working on a future firmware, or button entry needing more than a few
  minutes per Mii. Things that would push further towards buttons: a game update changing
  `format_version` before the editors catch up.

## Sources

- ltdsave.app save reference (container, hash, data types, Mii and Player fields, Checkpoint
  guide): <https://github.com/alexislours/docs.ltdsave-app> (site: <https://ltdsave.app>)
- ltd-save-editor: <https://github.com/alexislours/ltd-save-editor>
- tlmodding save editor guide: <https://tlmodding.com/living-the-dream/tools/save-editor/>
- charinfo-ex (CharInfoEx parser, colour tables, sample `.ltd`): <https://github.com/tlmodding/charinfo-ex>
- ltd-gamedata (field names for hashes): <https://github.com/tlmodding/ltd-gamedata>
- ShareMii (web): <https://github.com/Azkun/ShareMii>; original: <https://github.com/Star-F0rce/ShareMii>
- tomo CLI: <https://github.com/alexislours/tomo>
- Archived C# editor: <https://github.com/tlmodding/living-the-dream-save-editor>
- TomoKoreFacepaintTool: <https://github.com/Timiimiimii/TomoKoreFacepaintTool>
- tomodachi-print: <https://github.com/JeanSamGirard/tomodachi-print>
- printing-the-dream: <https://github.com/ztc0611/printing-the-dream>
- GameBanana listing of the save editor: <https://gamebanana.com/tools/22541>
- Wikipedia, Tomodachi Life: Living the Dream (release dates, creator features, sharing):
  <https://en.wikipedia.org/wiki/Tomodachi_Life:_Living_the_Dream>
- Importing Miis (community guide, unconfirmed by Nintendo):
  <https://games.gg/tomodachi-life-living-the-dream/guides/how-to-import-miis-into-tomodachi-life-living-the-dream/>
- Mii creation paths and import limits (community guide):
  <https://www.itechguides.com/tomodachi-life-living-the-dream-mii-creation-every-path-and-customization-option/>
- eShop page (title ID in URL): <https://ec.nintendo.com/apps/010051f0207b2000/NZ?lang=en>
- Ryujinx Mii service source (CharInfo, CoreData, StoreData, Ver3StoreData, database), mirror:
  <https://github.com/NextendoNetwork/Ryujinx-Nextendo/tree/main/src/Ryujinx.HLE/HOS/Services/Mii>
- Switchbrew, MiiEdit applet (CharInfo 0x58): <https://switchbrew.org/wiki/MiiEdit_Applet>
- Mii file formats overview (CHARINFO, NFSD, MNMS): <https://github.com/HEYimHeroic/MiiDataFiles>
- Checkpoint: <https://github.com/BernardoGiordano/Checkpoint/releases/tag/v5.3.0>
- JKSV: <https://github.com/J-D-K/JKSV/releases>
