# Face Builder 1.0.4

- **Copy report**, under the log on the **On the Switch** tab. When something goes wrong, it copies the app's version, the
  kind of computer, the Switch's state and the job's whole log, ready to paste into an issue here. Addresses, your user
  name and folders, and the names of your own characters and pictures are taken out. You see what was copied, and nothing
  is sent until you post it.
- If the app itself hits a fault, it says so in plain words. Some faults showed only a code.

New in 1.0.3: the app tells you when there's a newer version. When it opens it asks GitHub for the latest version number;
nothing about you or your characters is sent, and it never downloads or installs anything itself.

Fixed in 1.0.2: Download JSON replaced the Mac app's window with the file's text, opening an item file as a character
left the app blank, copied Miis couldn't be made again from the gallery, and searches like "café" failed.

Fixed in 1.0.1: characters named in Japanese, Cyrillic or another alphabet replaced each other, pictures over 2 MB were
refused, and the same file couldn't be chosen twice in a row.

To update, replace the old app with the new one. Your characters, runs and parts pictures are kept.

## What Face Builder is

It makes characters in **Tomodachi Life: Living the Dream** for you: give it a shared Mii, a
photo or a picture of food, and it works the game's Mii creator or Palette House on your Switch.

## Downloads

- `Face-Builder-Mac.dmg`: Macs with Apple silicon (M1 or later).
- `Face-Builder-Mac-Intel.dmg`: Intel Macs. Checked on Apple silicon under Rosetta, not yet on a real Intel Mac.
- `Face-Builder-Windows.zip`: Windows. Built and checked on GitHub's Windows machines, not yet on a real PC.

The Mac app isn't signed. The first time, macOS refuses it: click **Done**, open **System Settings › Privacy &
Security**, and next to "Face Builder was blocked to protect your Mac" click **Open Anyway**, enter your password,
then **Open Anyway** again. When it first looks for the Switch, macOS asks whether Face Builder may find devices on
your local network: click **Allow**.

On Windows, unzip it and open `Face Builder.exe`. If Windows shows "Windows protected your PC", click **More info**,
then **Run anyway**.

## What you need

- A Switch with custom firmware (Atmosphère) running sys-botbase. Tested with sys-botbase 2.41 and 2.5, on firmware
  23.0.1 with Atmosphère 1.12.1.
- Tomodachi Life: Living the Dream, with the Switch set to British English (in other languages the app asks before
  going on).
- The Switch and the computer on the same Wi-Fi.

## What it does

- **Copy a Mii someone shared**, from a TomodachiShare link, number, search or `.ltd` file. Exact: every part and
  slider is checked against the creator's memory afterwards. 2 to 8 minutes, about 35 with face paint. It can fill in
  the name, birthday, voice and personality too. Without a file it's close, and has no face paint.
- **Photo to character**: finds the face, picks the colours and parts, and lets you change anything first.
- **Photo-real faces**: paints the photo onto a Mii's face (about 20 minutes, 12 with Quick paint).
- **Make an item** in the Palette House from a photo: food, pets, toys, records, books, TV shows, video games and
  framed paintings.

## Experimental: copy a Mii from a picture alone

With no file to read, it tries the game's parts on your Switch until the front view matches. An hour to an hour and a
half, after **Picture the parts for it** once (under 4 hours).

Recent test copies scored around 6 out of 10. Colours, skin and eyes are usually right. The hairstyle is the part most
often wrong, eye make-up is rarely right, and painted faces, masks and helmets come out poorly. If it can't find the
face it says so before it starts, and **Mark the face** lets you point it out in three clicks.

## What it never does

- It never edits or writes your save file.
- It never presses the creator's **I'm done!**, **Add Mii**, or finishes an item without asking you first.
- **Stop** lets go of every button at once.

## If something goes wrong

The [README](https://github.com/sbd1017/tomodachi-face-builder#if-something-goes-wrong) covers the common problems.
For anything else, click **Copy report** under **On the Switch now** and paste it into a new issue.
