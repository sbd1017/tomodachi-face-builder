# sys-botbase reference

Notes for driving Tomodachi Life: Living the Dream's Mii creator from a computer. Researched on
2026-10-30 from the upstream source code (read line by line, not just the README), the release notes
and issues, and the local SysBot.NET checkout. Things that only hardware can settle are marked
**unverified**.

## Which repository and version

| Item | Value |
| --- | --- |
| Repository | <https://github.com/olliz0r/sys-botbase> (still the active upstream, not archived) |
| Latest release | **v2.5**, published 2026-05-24 ("Various metadata-related fixes") |
| Previous release | v2.41, published 2025-11-15 ("Support for HOS 21.0.0+ and Atmosphere 1.10.0+") |
| Last commit on `master` | `ae13548`, 2026-06-01 ("Missed a metadata check"), after the v2.5 tag. Not in a release. |
| `getVersion` reply | `2.5` (v2.41 replies `2.41`) |
| Program ID | `430000000000000B` |
| Port | TCP **6000**, hard-coded, listens on all interfaces |

The Switch used here ran **v2.41** until 2026-11-08, then **v2.5** (firmware 23.0.1, Atmosphère
1.12.1). On v2.5, tested on the console that day:

- `getVersion` replies `2.5`. With no game running, `getTitleID` and `getBuildID` reply with an empty
  line and `getSystemLanguage` still answers, so tfb's game check says the game isn't running.
- Memory reads (`peek`) work: three exact copies from files read the creator's memory back and came
  out exact (one needed two corrections), and two copies from pictures alone were entered as read.
  Issue #110's memory-read error didn't show up here.
- Installing over FTP: ftpd (Homebrew Menu, port 5000) can replace `exefs.nsp` while the Switch runs;
  it starts at the next boot. Closing ftpd from the Homebrew Menu (album applet) then crashed the
  applet once (2168-0002, program `010000000000100D`), which needed the POWER button. Nothing else
  was affected.

v2.5 changes compared with v2.41 are mostly code formatting plus safer metadata handling. One
behaviour change that matters to clients: in v2.5, `getTitleID`, `getTitleVersion`, `getBuildID`,
`getHeapBase`, `getMainNsoBase` and the heap/main `peek`/`poke` commands reply with an **empty line**
when no game is running. In v2.41, `getTitleID` printed whatever the metadata call returned. Button,
stick and `pixelPeek` code is functionally identical in both.

Issue #110 (open) reports SysBot.ACNHOrders hitting a hex-decode error with v2.5 that went away on
v2.41. It involves memory peeks, not buttons. It is not relevant to this project, but it is a reason
not to rush an upgrade from 2.41 if it already works.

### Alternative: sys-botbase-cpp

<https://github.com/PokemonAutomation/sys-botbase-cpp> is a C++ rewrite (latest 3.32/3.33,
2026-03-01; also has a "FW 21.0.0" build). It uses the same program ID and port and is designed to be
backwards compatible with SysBot.NET. Differences worth knowing: it accepts **one client at a time**,
splits commands on `\r\n` only, has a tick-precise controller queue (`cqControllerState`), has no
`clickSeq`, and `getVersion` replies `3.33` (`3.32` if backwards compatibility is turned off, which
makes replies raw binary). Stick with olliz0r's v2.x unless there's a reason to switch.

## Firmware and Atmosphère support (late October 2026)

Current state of the platform:

| Atmosphère | Date | Firmware added |
| --- | --- | --- |
| 1.12.1 | 2026-10-16 | Fixes for 23.0.0 (DNS mitm, fs BatchRead), 40 MB for custom sysmodules again |
| 1.12.0 | 2026-09-27 | **23.0.0** (warned that even less memory was left for custom sysmodules) |
| 1.11.2 | 2026-06-16 | - |
| 1.11.1 | 2026-04-07 | - |
| 1.11.0 | 2026-04-03 | **22.0.0** (patches `am` so libnx homebrew keeps working) |
| 1.10.x | 2025-11 to 2026-01 | 21.x |

What is known about sys-botbase on each firmware:

- **HOS 21.x:** officially supported from v2.41 ("HOS 21.0.0+ and Atmosphere 1.10.0+").
- **HOS 22.x and 23.0.0:** **no official statement** from the sys-botbase maintainers. Issues #106
  ("Firmware 22.1.0") and #107 ("supports Atmosphere 22.0") are open with no reply. However, the
  third-party bot CFW bundle hexbyt3/CFW4SysBots shipped **sys-botbase 2.5 with Atmosphère 1.12.0
  for firmware 23.0.0** on 2026-09-29, and issue #110's reporter ran v2.5 after updating to "the new
  Nintendo firmware" with only a memory-read bug. So in practice v2.5 appears to run on 22.x/23.0.0
  with a current Atmosphère. **Unverified by us.**
- **Boot crashes are nearly always "too many sysmodules"**, not firmware. Error `2001-0132`
  (`0x10801`) at boot = too many sysmodules running (issues #95, #99, #103, #104, maintainer
  berichan: "Crash on boot always means too many sysmodules"). One GBAtemp report (FW 22.1.0,
  Atmosphère 1.11.1) crashed only when sys-botbase **and** ldn_mitm were both installed. Atmosphère
  1.12.0 cut sysmodule memory further on 23.0.0; 1.12.1 restored it. Keep the SD card's
  `atmosphere/contents` lean.
- Error `2001-0123` (`0xF601`) naming `430000000000000B` = sys-botbase build incompatible with the
  installed Atmosphère (switch.hacks.guide).
- Issue #105: a crash on 21.2.0 was traced to an out-of-date hekate/Nyx, not sys-botbase.

Atmosphère only runs on the original Switch family (hackable V1, or modchipped V2/Lite/OLED). There
is no CFW for Switch 2. Living the Dream is a Switch 1 game, so this is fine.

## Installing

1. Download `sys-botbase25.zip` (or `sys-botbase241.zip`) from the GitHub releases page.
2. Put the SD card in a computer (or use hekate › Tools › USB Tools › SD Card).
3. Copy the **contents** of the zip to the **root** of the SD card. This creates
   `atmosphere/contents/430000000000000B/`, which holds the module as `exefs.nsp` and an empty
   `flags/boot2.flag` that makes Atmosphère start it at boot (layout per the README mirror and the
   NH Switch Guide; we did not unpack the zip). The repository also has a `toolbox.json` for the
   sysmodule-toggling overlays.
4. **On a Mac, fix the archive bit afterwards.** Files copied from macOS often break sysmodules. In
   hekate: Tools › Arch bit • RCM Touch • Pkg1/2 › Fix Archive Bit, for all files
   (switch.hacks.guide). Also delete the `._*` files macOS leaves behind if any appear.
5. Boot into CFW (a full reboot, not just wake from sleep).
6. sys-botbase **sleeps 20 seconds** after boot before it starts (`svcSleepThread(20000000000L)` in
   `__appInit`). When ready it flashes the LEDs: docked Joy-Cons' HOME buttons glow, and a wireless
   controller flashes. No glow = not installed correctly.
7. Find the Switch's IP (System Settings › Internet) and reserve it in the router.

To remove it, delete `atmosphere/contents/430000000000000B/` and reboot.

## Wire protocol

### Framing

- Plain ASCII over TCP. One command per line.
- **Terminator: send `\r\n`.** sys-botbase v2.x reads one byte at a time until it sees `\n`. The
  tokenizer splits on space, `\r` and `\n`, so a trailing `\r` is harmless. sys-botbase-cpp needs
  `\r\n`. SysBot.NET always appends `\r\n` (see below). `\r\n` works for both.
- Arguments are separated by single spaces. Command and button names are **case-sensitive**.
- Maximum line length is 22,016 bytes (`MAX_LINE_LENGTH = 344 * 32 * 2`), and the receive loop has
  **no bounds check**. Keep lines short.
- **Replies end in `\n` only** (no `\r`) on v2.x.
- There is no request ID. A reply is simply the next line on the socket.
- Several clients can connect at once. Commands are handled one at a time. Before running each
  command, sys-botbase points `stdout` at the socket that sent it, so replies go to the sender.

### Pacing

- The main loop handles **one line per iteration**, then sleeps `mainLoopSleepTime` (default 50 ms).
  If you send five lines in one TCP write, they run one by one, at least 50 ms apart.
- `click` blocks the main loop for `buttonClickSleepTime` (default 50 ms). So a bare `click A`
  costs about 100 ms of sys-botbase time with defaults.
- Commands run strictly in order (except `clickSeq`, `touchHold`, `touchDraw` and `key*`, which run
  on worker threads). So a **reply-producing command works as a barrier**: send a batch of inputs,
  then `getVersion`; when `2.5` comes back, every earlier input has been applied. The game still
  needs a frame or two to react, so wait a little before `pixelPeek`.
- On my network I measured `getVersion` round trips of 47 to 51 ms, which is the 50 ms
  loop sleep plus LAN latency.

### Which commands reply

This is the most important table for a client. Never wait for a reply from the right-hand column.

| Replies with one line | Never replies |
| --- | --- |
| `getVersion`, `getTitleID`, `getTitleVersion`, `getBuildID`, `getSystemLanguage`, `getHeapBase`, `getMainNsoBase`, `isProgramRunning`, `charge`, `game …`, `peek*`, `pointer`, `pointerAll`, `pointerRelative`, `pointerPeek*`, `freezeCount`, `fdCount`, `pixelPeek` | `click`, `press`, `release`, `setStick`, `detachController`, `clickCancel`, `configure …`, `touch`, `touchHold`, `touchDraw`, `touchCancel`, `key`, `keyMod`, `keyMulti`, `screenOn`, `screenOff`, `poke*`, `pointerPoke`, `freeze`, `unFreeze`, `freezeClear`, `freezePause`, `freezeUnpause` |
| `clickSeq`: replies `done` **later**, from another thread, when the sequence finishes | **Any unknown command.** **Any command with the wrong number of arguments** (it returns silently, even `peek`) |

Things that add unexpected lines and break request/response pairing:

- `configure echoCommands 1`: every command is echoed back after its own reply. Default off.
- `configure printDebugResultCodes 1`: failing system calls print lines such as
  `hiddbgSetHdlsState: <code>` from commands that normally say nothing, and a failed `pixelPeek`
  prints `capssc, 1204: <code>` before its hex line. Default off.
- `clickSeq`'s asynchronous `done`.
- A rare unconditional `workmem alloc failed` when the virtual controller is first set up.

Send `configure echoCommands 0` and `configure printDebugResultCodes 0` straight after connecting.
They are harmless if already off. If a reply times out, close the socket and reconnect: a late reply
would otherwise be read as the answer to the next command.

### Buttons

Accepted tokens (from `parseStringToButton` in `util.c`):

| Token | Button | Aliases |
| --- | --- | --- |
| `A` `B` `X` `Y` | face buttons | |
| `L` `R` `ZL` `ZR` | shoulders/triggers | |
| `PLUS` `MINUS` | + / − | |
| `LSTICK` `RSTICK` | stick clicks (L3/R3) | |
| `DUP` `DDOWN` `DLEFT` `DRIGHT` | D-pad | `DU` `DD` `DL` `DR` |
| `HOME` `CAPTURE` | system buttons | |
| `PALMA` | Poké Ball Plus button | |
| `UNUSED` | bit 20, does nothing in most games | dummy input for "first press eaten" cases |

**Any token not in this list is pressed as `A`** (`return HidNpadButton_A; //I guess lol`). A typo
such as `click Dup` or `click a` presses A. Only ever send tokens from a fixed table.

Commands:

| Command | Effect | Reply |
| --- | --- | --- |
| `click X` | press, sleep `buttonClickSleepTime` (default 50 ms), release. Blocks the main loop. | none |
| `press X` | set the button bit and push the state immediately (held until released) | none |
| `release X` | clear the button bit and push the state | none |
| `detachController` | detach the virtual controller (re-attaches on the next input) | none |

### Sticks

`setStick LEFT|RIGHT <x> <y>`

- `LEFT` or `RIGHT`, upper case. Anything else is ignored silently.
- x and y are parsed with `strtol(…, 0)`: decimal (`-32768`), hex (`0x7FFF`, `-0x8000`) and, by
  accident, **octal for a leading zero** (`010` = 8). Send plain decimal with no leading zeros.
- Range −32768 to 32767 (`-0x8000` to `0x7FFF`); out-of-range values are clamped. 0 0 is centre.
- The stick stays where you put it until you send `setStick LEFT 0 0`.
- Direction convention (is +y up?) is **unverified on hardware**. The HID convention is +y = up.

### clickSeq and clickCancel

`clickSeq <one comma-separated string, no spaces>`, for example
`clickSeq A,W1000,B,W200,DUP,W500,DD,W350,%5000,1500,W2650,%0,0`

- Items: `BUTTON` = click, `+BUTTON` = press, `-BUTTON` = release, `W<ms>` = wait,
  `%x,y` = left stick, `&x,y` = right stick.
- Runs on a separate thread and prints `done` when finished. If a sequence is already running, the
  main loop blocks until it ends.
- `clickCancel` stops the current sequence (no reply).
- **Avoid it.** The tokenizer is passed a pointer to a single `','` character that is not
  null-terminated, so whatever bytes follow it in memory are also treated as delimiters. The source
  itself notes `DDOWN` does not parse (use `DD`), and open issue #93 reports `PLUS` and `DRIGHT`
  arriving as `A` or as extra presses, with the mismatch changing between reboots. Plain
  `press`/`release`/`click` do not have this problem.

### pixelPeek (screenshot)

- Command: `pixelPeek`
- sys-botbase calls `caps:sc` command 1204 with a 0x7D000-byte (512,000-byte) buffer, then prints
  every byte as **two upper-case hex digits**, then one `\n`.
- So the reply is **one line of hex text** encoding a **JPEG**: at most 1,024,000 hex characters plus
  `\n`. Decode with `bytes.fromhex(line[:-1])`. Check the result starts with `FF D8`.
- If the capture fails, the reply is just `\n` (an empty line), unless `printDebugResultCodes` is on,
  in which case an extra `capssc, 1204: <code>` line comes first.
- **Read until `\n`; never do a single `recv`.** The reply arrives in many TCP segments. Issue #51 is
  someone getting a corrupt image from one `recv(512000)`. Python's `asyncio` stream reader has a
  64 KiB line limit by default, so raise `limit` to at least 1,100,000.
- The source has a comment saying it "errors with 0x668CE, unless debugunit flag is patched".
  Switchbrew's Display services page says command 1204's debug-flag requirement was removed in
  firmware 10.0.0, so on current firmware it should work as-is. **Unverified** when this was
  written.
- Resolution: expected 1280×720 (the standard Switch capture size). **Unverified**; check the first
  capture.
- Speed: not documented anywhere. Each byte goes through its own `printf`, so expect hundreds of
  milliseconds or more per frame. Measure it before designing a feedback loop around it.
- Living the Dream: Nintendo restricted image **sharing** at launch (no posting to phone or social
  media). Press coverage says the Capture button itself still works. Whether `caps:sc` captures are
  affected is **unverified**; test it in the game early.

### configure

`configure <name> <value>`. No reply. Values are decimal or `0x` hex.

| Name | Default | What it does |
| --- | --- | --- |
| `mainLoopSleepTime` | 50 ms | sleep after every command |
| `buttonClickSleepTime` | 50 ms | hold time for `click` (and clicks inside `clickSeq`). Global. Keep it above the game's frame time |
| `echoCommands` | 0 | 1 = echo every command back (breaks pairing) |
| `printDebugResultCodes` | 0 | 1 = print system-call error codes (breaks pairing) |
| `keySleepTime` | 25 ms | key hold time for the USB-keyboard `key*` commands |
| `fingerDiameter` | 50 | touch finger size, 0 to 150 |
| `pollRate` | 17 ms | hold/step time for touch and keyboard events |
| `freezeRate` | 3 ms | how often `freeze` values are rewritten |
| `controllerType` | 3 | libnx `HidDeviceType` for the virtual controller (3 = `FullKey3`, the Pro Controller). Setting it **detaches** the current controller |

SysBot.NET's enum only knows `mainLoopSleepTime`, `buttonClickSleepTime`, `echoCommands`,
`pollRate` and `keySleepTime`.

### Other commands that may be useful

| Command | Reply |
| --- | --- |
| `getVersion` | `2.5\n` |
| `getTitleID` | 16 upper-case hex digits, e.g. `010051F0207B2000\n` for Living the Dream (title ID from the eShop URL). Empty line on v2.5 when no game is running |
| `isProgramRunning 0x<16 hex>` | `1\n` or `0\n` |
| `charge` | battery percentage, e.g. `87\n` |
| `screenOff` / `screenOn` | none. Turns the console's own screen off to save power |
| `touch x y [x y …]` | none. Sequential taps, x 0 to 1280, y 0 to 720 |
| `touchHold x y ms` | none. Runs on its own thread (minimum 15 ms) |
| `touchDraw x1 y1 x2 y2 …` | none. Drags through the points |
| `touchCancel` | none |
| `key <HidKeyboardKey…>` | none. Types USB keyboard keys in sequence |

Touch might be a faster way to pick grid items in the Mii creator than D-pad navigation, but whether
the game accepts touch input from sys-botbase, and whether touch works while docked, is
**unverified**.

## The local C# client (SysBot.NET)

Checked in SysBot.NET (kwsch/SysBot.NET,
commit `844c1f3`, 2026-09-08).

- **Terminator:** `SwitchCommand.Encode(command, crlf = true)` appends `"\r\n"` and ASCII-encodes.
  The USB protocol passes `crlf: false` (USB uses a length prefix instead).
- **Commands sent:** `click {button}`, `press {button}` (SysBot calls it `Hold`), `release {button}`,
  `setStick {LEFT|RIGHT} {x} {y}` with `short` decimal values, `detachController`,
  `configure {param} {ms}`, `getVersion`, `getTitleID`, `screenOn`/`screenOff`, `key …`, peeks and
  pokes. Button names come from the `SwitchButton` enum (`A B X Y RSTICK LSTICK L R ZL ZR PLUS MINUS
  DUP DDOWN DLEFT DRIGHT HOME CAPTURE`), so they always match sys-botbase's tokens.
- **Input commands are fire-and-forget.** `SwitchRoutineExecutor.Click` sends `click X`, then does
  `Task.Delay(delay)` on the client. `Hold`/`Release` are separate sends with client-side delays.
  It never reads a reply for inputs.
- **Replies:** `ReadBytesFromCmdAsync` sends the command, then does a **single** `ReceiveAsync` into
  a buffer of `length * 2 + 1` bytes (hex text plus `\n`), drops the last byte ("Last byte is always
  a terminator") and hex-decodes. `GetBotbaseVersion` reads a fixed 10 bytes and trims `\0`;
  `GetTitleID` reads 17 bytes. A single receive can return short on a slow link; it works for small
  replies but is not a pattern to copy.
- **No `pixelPeek` in this checkout.** There is no `PixelPeek`, `Screengrab` or screenshot code
  anywhere in it (also checked the git history). Newer SysBot forks have one, for example
  hexbyt3/SVRaidBot's `SwitchSocketAsync.PixelPeek`: it sends `pixelPeek`, loops `ReceiveAsync`
  into a growing buffer in 64 KiB chunks until the last byte received is `\n`, then hex-decodes
  everything except that last byte. That is the right pattern.
- **Start-up:** `SwitchRoutineExecutor.InitialStartup` sends `configure echoCommands 0`, the same
  advice as above.
- **Chained clicks:** `DaisyChainCommands` is meant to set `mainLoopSleepTime` to the wanted gap,
  send all the `click` lines in one write, then set it back to 0. In this checkout the two
  `SwitchCommand.Configure(...)` calls build the bytes but never send them, so only the clicks go
  out and they run at whatever `mainLoopSleepTime` is current. It does show that several commands in
  one write are fine; sys-botbase runs them one per loop.

## Gotchas

1. **Virtual controller.** The first input command attaches a virtual **Pro Controller**
   (`FullKey3`, Bluetooth interface, white body, black buttons, yellow-green and dark-green grips).
   It appears as a new controller.
2. **First press can be eaten.** Issue #67: `click HOME` as the very first input after attaching
   does nothing; the second works. The maintainer added `UNUSED` and `PALMA` as dummy buttons for
   priming. Send `click UNUSED` once after connecting.
3. **Other controllers.** SysBot.NET's setup guide says to dock the Joy-Cons and disable extra
   controllers. Whether Living the Dream listens to the virtual controller when Joy-Cons are attached,
   or needs it moved to player 1 (Controllers › Change Grip/Order, then L+R on the virtual
   controller), is **unverified**.
4. **State persists.** Buttons and sticks live in globals inside the sysmodule. They stay held if
   the client disconnects. `detachController` does not clear the button bits, and the next attach
   re-applies them (sticks are reset to centre on attach, buttons are not). Always release
   everything (and centre both sticks) before disconnecting or detaching.
5. **No acknowledgement for inputs.** Use a `getVersion` barrier (see Pacing) and `pixelPeek` to
   confirm what happened on screen.
6. **Unknown or misspelt buttons press A.** Unknown commands and wrong argument counts are silent.
7. **Missed inputs.** Games sample input once per frame. Living the Dream's frame rate is not
   documented (Wikipedia only quotes a reviewer missing "higher frame rates" on Switch 2), so assume
   30 fps: a 50 ms click is then only about 1.5 frames. The tomodachi-print project (NXBT macros for this game's drawing tool) uses 80 ms presses
   plus 150 ms waits "to prevent the game dropping inputs". Start around 80 to 100 ms holds with
   100 to 150 ms gaps and tune down.
8. **Sleep kills the connection.** If the console sleeps, Wi-Fi drops and the socket dies. Set
   System Settings › Sleep Mode › Auto-Sleep to Never for both console screen and TV. Reconnect
   after any wake. `screenOff` saves power without sleeping.
9. **Wi-Fi.** SysBot.NET's guide: same network and same band as the PC, no VPN/DNS service. The
   socket binds all interfaces, so a LAN adapter in the dock should also work (**unverified**).
10. **Too many sysmodules** crash the console at boot (see Firmware). Keep other sysmodules to a
    minimum. SysBot.NET also warns against running cheat tools and overlays (EdiZon, Tesla,
    CaptureSight) alongside bots; issue #97 reports a conflict with nx-ovlloader.
11. **Error reports pile up.** CFW4SysBots notes that bots generate many files in
    `atmosphere/erpt_reports`; with 1,000 or more, Atmosphère deletes them at boot and the console
    looks stuck at the logo. Clear that folder occasionally.
12. **`pixelPeek` framing:** read to `\n`, allow about 1 MB, treat an empty line as a failed
    capture.

## Sources

- sys-botbase repository, source and `commands.md`: <https://github.com/olliz0r/sys-botbase>
  (`sys-botbase/source/main.c`, `commands.c`, `util.c`, `args.c` at `ae13548`)
- sys-botbase releases: <https://github.com/olliz0r/sys-botbase/releases>
  (v2.5: <https://github.com/olliz0r/sys-botbase/releases/tag/v2.5>,
  v2.41: <https://github.com/olliz0r/sys-botbase/releases/tag/v2.41>,
  1.8 (clickSeq): <https://github.com/olliz0r/sys-botbase/releases/tag/1.8>,
  1.7 (touch, key, configure options): <https://github.com/olliz0r/sys-botbase/releases/tag/1.7>)
- Issues: #51 <https://github.com/olliz0r/sys-botbase/issues/51>,
  #67 <https://github.com/olliz0r/sys-botbase/issues/67>,
  #73 <https://github.com/olliz0r/sys-botbase/issues/73>,
  #93 <https://github.com/olliz0r/sys-botbase/issues/93>,
  #95 <https://github.com/olliz0r/sys-botbase/issues/95>,
  #97 <https://github.com/olliz0r/sys-botbase/issues/97>,
  #99 <https://github.com/olliz0r/sys-botbase/issues/99>,
  #103 <https://github.com/olliz0r/sys-botbase/issues/103>,
  #104 <https://github.com/olliz0r/sys-botbase/issues/104>,
  #105 <https://github.com/olliz0r/sys-botbase/issues/105>,
  #106 <https://github.com/olliz0r/sys-botbase/issues/106>,
  #107 <https://github.com/olliz0r/sys-botbase/issues/107>,
  #110 <https://github.com/olliz0r/sys-botbase/issues/110>
- sys-botbase-cpp: <https://github.com/PokemonAutomation/sys-botbase-cpp>
- Atmosphère releases (1.10.0 to 1.12.1): <https://github.com/Atmosphere-NX/Atmosphere/releases>
- CFW4SysBots v23.0.0.1 (sys-botbase 2.5 with Atmosphère 1.12.0 on 23.0.0):
  <https://github.com/hexbyt3/CFW4SysBots/releases/tag/v23.0.0.1>
- GBAtemp report, sys-botbase + ldn_mitm crash on 22.1.0 / Atmosphère 1.11.1 (seen in search
  results; the page refused automated fetching): <https://gbatemp.net/posts/10844478/>
- NH Switch Guide, sys-botbase page (install, `0xF601`, archive bit):
  <https://switch.hacks.guide/homebrew/sys-botbase>
- README mirror describing `exefs.nsp` and `flags/boot2.flag`: <https://gitee.com/bobneo/sys-botbase>
- Switchbrew, Display services (caps:sc 1204 debug-flag note): <https://switchbrew.org/wiki/Display_services>
- SysBot.NET (local checkout, plus wiki): <https://github.com/kwsch/SysBot.NET>,
  <https://github.com/kwsch/SysBot.NET/wiki/Bot-Startup-Details>
- SVRaidBot `PixelPeek` read loop:
  <https://github.com/hexbyt3/SVRaidBot/blob/main/SysBot.Base/Connection/Switch/Wireless/SwitchSocketAsync.cs>
- SysCord `pixelpeek.py` (Python example, `readline` with a raised limit):
  <https://github.com/6A-Realm/SysCord/blob/main/core/pixelpeek.py>
- tomodachi-print (input timing in this game): <https://github.com/JeanSamGirard/tomodachi-print>
- Tomodachi Life: Living the Dream title ID (eShop URL): <https://ec.nintendo.com/apps/010051f0207b2000/NZ?lang=en>
- Image-sharing restrictions: <https://kotaku.com/tomodachi-life-living-the-dream-direct-image-sharing-screenshot-block-2000664167>
