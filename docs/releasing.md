# Releasing the desktop app (Mac first)

## Build

```bash
driver/.venv/bin/pip install -e 'driver[dev,desktop]'
driver/desktop/build.sh
```

This gives `dist/Face Builder.app` and `dist/Face Builder.dmg` (the app beside a link to Applications). The build
leaves out the FFmpeg that OpenCV's Apple silicon package carries (`driver/desktop/bundle.py`: it's GPL and the app
never reads video), puts every licence in the app's `licences.txt`, and runs the app's own `tfb` on a picture before
it makes the `.dmg`. Before handing one out:

1. `driver/.venv/bin/python -m pytest tests -q` and `npm --prefix web test`.
2. `driver/.venv/bin/python driver/desktop/selftest.py some-portrait.jpg`: the photo page in the app's own window
   finds the face and samples skin, hair and brows.
3. Open the app, **On the Switch › Find it for me**, then copy one shared Mii with a file to the summary and choose
   Leave it. Checked on 2026-11-10: from the built app, Find it for me, Picture the parts (847 icons into the
   app's own folder) and a photo character through the screens after the face; through `tfb app` in a browser,
   an exact copy with paint up to the summary. Later that night the rebuilt app's own `tfb` copied 54161 (a
   cropped Features picture) from the picture alone, with glasses and nose rightly None, and 50 more shared Miis
   from their files all came out exact (19 needed the read-back's corrections; about 6 minutes each). The next
   day the built app ran a whole exact copy with face paint (Harley Quinn, 103559) through its own server and
   job runner, answering its questions as the window's buttons do: 70 of 70 numbers right after one
   correction, paint applied, on to the summary, Leave it, 13 minutes. (Clicks in the app's own window weren't
   part of that test; the same page was checked in a browser.)

On a GitHub release the files are `Face-Builder-Mac.dmg`, `Face-Builder-Mac-Intel.dmg` and `Face-Builder-Windows.zip`
(GitHub turns spaces in file names into dots). The README links to those names.

## What a user's Mac does with it

- The app keeps everything the user makes in `~/Library/Application Support/Face Builder` (characters, runs,
  parts pictures, the Switch's address). Deleting the app leaves them; deleting that folder starts afresh.
- The first time it talks to the Switch, macOS asks whether Face Builder may find devices on the local network.
  It needs Allow.
- Copies of shared Miis that have no file need **Picture the parts** once (about 45 minutes, a new Mii open; 42
  measured on 2 December). Copies from a picture alone need **Picture the parts for it** once (under 4 hours; 3 hours
  45 minutes from scratch on 4 December); they don't use the first set (checked on 10 December with no icons at all).

## Not done yet

- **Signing and notarising.** Built on your own Mac it opens as it is. A copy downloaded from the internet is
  quarantined, and macOS refuses it until the user goes to System Settings › Privacy & Security › Open Anyway.
  Fixing that needs an Apple Developer ID (paid membership): sign the app with the Developer ID Application
  certificate and hardened runtime, submit the .dmg with `xcrun notarytool submit … --wait`, then
  `xcrun stapler staple` it. Not tried here, so the exact entitlements a PyInstaller and WebKit app needs
  under hardened runtime still have to be found by doing it.
- **Intel Macs.** OpenCV has no universal2 wheel, so Intel gets its own build, made on Apple silicon through
  Rosetta. Once:

  ```bash
  python3 -m venv /tmp/uvenv && /tmp/uvenv/bin/pip install uv
  UV_PYTHON_INSTALL_DIR=build/py-x86_64 /tmp/uvenv/bin/uv python install cpython-3.13-macos-x86_64-none
  arch -x86_64 build/py-x86_64/cpython-3.13.*-macos-x86_64-none/bin/python3.13 -m venv build/venv-x86_64
  arch -x86_64 build/venv-x86_64/bin/pip install -e 'driver[desktop]'
  ```

  Then `ARCH=x86_64 driver/desktop/build.sh` gives `dist/intel/Face Builder.app` and
  `dist/intel/Face Builder (Intel).dmg`. Checked on 2026-11-10 under Rosetta: every binary inside is x86_64, the
  window's server starts, and reading Princess Bubblegum's Features picture gives the same 252-line plan as the
  Apple silicon build. Rebuilt on 2 December: all 64 libraries inside are x86_64 and its own `tfb` lists the parts
  under Rosetta. Rebuilt as 1.0.0 on 10 December: all 63 libraries x86_64, and its plans from a shared Mii's file and
  its Features picture are line for line the Apple silicon build's; on the Switch, through its own server, it copied a
  shared Mii exactly (71 of 71 numbers, 6 minutes). Keep the two venvs' packages the same (compare `pip freeze`; pin
  the Intel one to match) so both apps ship what the tests ran on. Not yet run on a real Intel Mac.
- **Windows.** Not yet on a real PC. `.github/workflows/windows-app.yml` (run by hand from the Actions tab once
  pushed) runs the tests on Windows, builds the web app with its models, then `FaceBuilder-windows.spec`, checks
  the .exe runs its own `tfb`, and keeps the folder as a zip. User files go to `%APPDATA%\Face Builder`. Stop uses a
  stop-file the driver checks before each command, because a windowed program's jobs can't be sent Ctrl+C there.
  First run on 2026-11-10 (after the model download moved to `web/scripts/fetch-models.mjs`, since npm runs
  scripts through cmd.exe there): the tests passed on Windows, the build finished, and the windowed
  `Face Builder.exe --tfb parts nose round` printed its parts through the pipe, so jobs' output does reach the
  windowed program. The zip is about 115 MB before `bundle.py` took FFmpeg out of it. On 25 December its window was
  opened and worked on GitHub's machines (`windows-window.yml`, run by hand with the number of a `windows-app` run:
  `driver/desktop/windows_check.py` clicks with the real mouse, uses the real Open and Save windows and keeps a
  screenshot of each step, at 1920x1080 and at a small laptop's 1366x768, with `tests/mock_sysbot.py` as the Switch).
  A photo, Download JSON, a job started and stopped, Copy report, a link, an item file and closing in the middle of a
  job all work. It found two faults, both fixed: on 1366x768 the window hung off the screen with its X out of reach, and
  a Downloads panel stayed open over the app after a save. Run it before each release. Still to find out on a real PC:
  the firewall's question about the local network, SmartScreen, and a real Switch. On 26 December it also passed with the
  display scaled to 125% and 150%, in folders with accented and Japanese names, with .js files registered as plain text (as
  some programs leave them) and opened a second time. That run showed names in other alphabets as question marks in the
  log; fixed the same day.
