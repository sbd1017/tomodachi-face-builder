# Roadmap

The goal is a free app for Windows and Mac, and maybe Linux, for Switch owners with custom firmware who've
never opened a terminal. Today's tool assumes the opposite. Nothing a user needs can depend on an
account or a paid service.

**The app**

- [ ] One installer per platform, with no Python, Node or terminal to set up. (Mac: `Face Builder.app` builds
      and runs, for Apple silicon and, through Rosetta, Intel; it still needs signing and notarising. Windows:
      `Face Builder.exe` builds and runs its jobs on GitHub's Windows machines; its window is untried on a PC.)
- [x] One window: drop in a photo, or pick a character idea, and press Make (`tfb app`, or the Mac app).
- [x] Find the Switch by itself on the network, instead of typing an IP address into a file.
- [ ] Plain-language messages for every failure ("Your Switch isn't answering. Is the game open?"). The window
      covers the common ones; deeper driver errors still come through in the driver's words.
- [x] A live view of the Switch beside big, obvious Stop and Yes, add this Mii buttons.
- [x] Before and after pictures, and a gallery of saved characters to remake with one click (the window's
      Made on this computer keeps each job's last picture with Again; saved characters open from the gallery).

**Making characters**

- [ ] Match parts to a picture automatically, using the catalogue, rather than choosing them by hand.
- [ ] Describe a character in words and get a first draft of parts, colours and paint, without a paid service.
- [ ] Ready-made flat paint shapes for common jobs: eye whites, muzzles, cheeks, whiskers.
- [x] Rescue a dropped connection and carry on where it stopped. If the Switch drops off the Wi-Fi it waits up to
      three minutes for it and carries on. A character or a copy that stopped on the face parts has **Carry on from
      <part>** (a copy is then checked against its file as usual: tested on the console, stopped on the eyebrows,
      carried on, exact). A copy that had reached its paint or the screens after the face starts again.

**Copying Miis**

- [x] Search and copy from inside the app: paste a link or drop in a file, press Make. The app fetches
      from TomodachiShare itself, because the site doesn't let web pages fetch from it.
- [ ] Copy from a portrait alone (a screenshot from social media): colours from the picture, a shortlist of
      parts, then checking candidates on the console until the front view matches. A research prototype
      does this now (each part tried at sizes read from the picture, with guards against hair hiding the
      eyes; hair and face shape picked again once the picture is lined up). On its test Miis eyes, mouths
      and noses match the file about half the time and skin and hair colour nearly always. Eyes, lashes, lids
      and brows are fitted together, the way the game draws them, and paint fills in what no part can. A
      face no game part fits (its two eyes don't mirror each other) is painted whole. The ten pictures copied so
      far score 6-9/10 by eye; the hairstyle is the part most often wrong. In the app as "Copy a Mii from a
      picture" (`tfb copy-picture`); it first pictures the parts on your own console, once. Progress in `docs/copy-from-a-picture.md`,
      the plan in `docs/picture-copier-in-the-app.md`.
- [x] The rest of a shared Mii's file: name, birthday, age, voice and personality.
- [x] Colours for copies without a file: skin and hair from the Mii beside the Features panel (about
      6 in 10 uploads show it), eye colour from the panel's eye icon. Right 90%, 73% and 87% of the time.

**Making items**

- [ ] The game's other Treasures (books, music, videos, video games) and, once they're unlocked on an island, clothing, interiors and objects.
- [ ] Start from the game's own bases (plate, bowl, dog, cat, bird) so a picture can sit on them, and see how each looks in use.
- [ ] Paint a family's real pets with a whole-body cut-out, and check how a pet looks out on a walk with its resident.
- [ ] Choose which way a pet faces and give items a Lighting style.

**Who it's for**

People whose Switch already runs custom firmware with sys-botbase. Setting that up is outside this app; the
window's **Setting up sys-botbase** steps cover the part it needs.
