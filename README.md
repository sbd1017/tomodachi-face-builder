# Tomodachi Face Builder

Face Builder makes characters in **Tomodachi Life: Living the Dream** for you. Give it a photo, a shared Mii or a
picture of food, and it works the game's Mii creator or Palette House on your Switch, pressing buttons and
touching the screen as a player would. It never edits your save file, and it stops and asks you before anything
is added to your island.

It is for Switch consoles that already run custom firmware with **sys-botbase**. It is free, needs no account,
and everything runs on your own computer and Switch. When it opens it asks GitHub whether there's a newer version, and
shows a link if there is; nothing about you or your characters is sent.

<p align="center"><img src="docs/examples/harley-quinn.jpg" width="560" alt="A Harley Quinn Mii on the game's summary screen, entered by Face Builder"></p>
<p align="center"><sub>Harley Quinn by nightliite on TomodachiShare (no. 103559), rebuilt from its shared file, face paint
included, and stopped on the summary without adding it. Captured from the Switch.</sub></p>

## What it does

- **Copy a Mii someone shared.** Paste a TomodachiShare link or number, choose a `.ltd` file, or search. With the
  Mii's file the copy is exact: every part and slider, checked against the creator's memory afterwards, in about
  2 to 8 minutes. It can also fill in the name, birthday, voice and personality from the file. Without a file it
  reads the parts from the Mii's Features picture: close rather than exact, and without its face paint.
- **Photo to character.** Drop in a photo of a person. The app finds the face, picks the skin, hair, eye and lip
  colours, suggests the parts and sliders, and lets you change anything before it makes the character.
- **Photo-real faces.** One button paints the photo itself onto a Mii's face. About 20 minutes, or about 12 with
  Quick paint (blockier close up). It looks like the person from the front; from the side it's a flat mask.
- **Make an item.** Food, pets, toys, records, books, TV shows, video games and framed paintings, painted from your
  photo in the Palette House, with the details filled in for you.

**Experimental:** copy a Mii from a picture alone (no file). It tries the game's parts on your Switch until the
front view matches, about an hour to an hour and a half. Good copies are close but not exact. Painted faces,
masks and helmets come out poorly. Check the hair, brows and eyes before you keep one.

## What it never does

- It never edits or writes your save file.
- It never presses the creator's **I'm done!**, **Add Mii**, or finishes an item without asking you first.
- **Stop** in the app lets go of every button at once.

## What you need

- A Switch with custom firmware (Atmosphère) running **sys-botbase**. The app's **Setting up sys-botbase** steps
  (On the Switch tab, shown while the Switch isn't found) cover installing it. Tested with sys-botbase 2.41 and
  2.5, on firmware 23.0.1 with Atmosphère 1.12.1.
- Tomodachi Life: Living the Dream. Its menus were mapped with the Switch set to British English. In another
  language the app asks before carrying on, and may ask you to type names yourself.
- A Mac (Apple silicon or Intel) on the same Wi-Fi as the Switch. The Windows app has been worked through in its
  own window on GitHub's Windows machines, with a stand-in for the Switch, but not on a real PC with a real one yet.

## Install on a Mac

1. Download `Face-Builder-Mac.dmg` from the [latest release](https://github.com/sbd1017/tomodachi-face-builder/releases/latest)
   (`Face-Builder-Mac-Intel.dmg` for an Intel Mac).
2. Open the `.dmg` and drag **Face Builder** onto **Applications**.
3. Open Face Builder from Applications. The first time, macOS refuses because the app isn't signed: click
   **Done**.
4. Open **System Settings › Privacy & Security**, scroll down to **Security**, and next to
   "Face Builder was blocked to protect your Mac" click **Open Anyway**. Enter your password, then click
   **Open Anyway** again.
5. The first time it looks for the Switch, macOS asks whether Face Builder may find devices on your local network.
   Click **Allow**.

## Install on Windows (not yet tried with a real Switch)

1. Download `Face-Builder-Windows.zip` from the [latest release](https://github.com/sbd1017/tomodachi-face-builder/releases/latest)
   and unzip it.
2. Open `Face Builder.exe`. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**.

## First time

1. On the Switch, open the game.
2. In Face Builder, open the **On the Switch** tab and click **Find it for me**. When it shows **Switch connected**,
   you're ready. If it can't find it, type the Switch's address (System Settings › Internet on the Switch) into
   **Address** and click **Save**.
3. Only if you'll copy shared Miis that have no file: click **Picture the parts** (about 45 minutes, once, with a
   new Mii open in the creator). Only if you'll copy Miis from a picture: under **Copy a Mii from a picture**, click
   **Picture the parts for it** (under 4 hours, once, with a new Mii open). Nothing is saved on your island.

## Using it

Start each job with a new Mii open in the creator (**Add a Mii › From scratch**), unless it's an item.

**Copy a Mii someone shared**

1. On the **On the Switch** tab, under **Copy a Mii someone shared**, paste the link or number and click **Copy**,
   or click **Or choose a .ltd file…**, or search and click **Copy** next to the one you want.
2. Tick **Include its face paint (slower)** if you want the paint too.
3. Watch it on **On the Switch now**, and answer its questions with the buttons there. It stops before Add Mii.

**Make a character from a photo**

1. On **Photo & colours**, drop in a front-facing photo. The face, colours and parts are filled in for you.
2. Check **Features** and **Personality & voice**, and change anything you like.
3. On **Summary & save**, click **Make it on the Switch…**, then **Make it on the Switch**.

For a photo-real face instead, after step 1 click **Make a photo-real face** on **Features** (in **Paint from a
picture**, beside the photo; tick **Quick paint** there to save about a third of the time), then step 3.

**Make an item**

1. On **Make an item**, add a photo and tap the thing to cut it out, or click **Use the whole photo**.
   If the cut-out picks up a stray bit (a corner of plate, the thing behind), click **Take a bit away** and tap it.
2. Choose what it is and describe it.
3. In the game, open the Palette House: **New creation**, the item's type, **Blank base** (the page names the
   exact menus).
4. Click **Make it on the Switch**. It asks before it finishes the item, and the game only keeps it when you save.

**Copy a Mii from a picture (experimental)**

1. Crop a screenshot of the Mii to its head and shoulders, facing forwards.
2. On **On the Switch**, under **Copy a Mii from a picture**, click **Choose a picture…**. Tick the paint box if
   the face is painted or wears a hat. If it can't find a face (a mask, a helmet, drawn-on eyes), click **Mark the
   face** and click each eye's middle, then the bottom of the chin where it meets the neck.
3. It takes an hour to an hour and a half and stops before I'm done!. With the paint box ticked it applies the
   paint itself (the paint editor's I'm done!) and goes back to the creator; nothing is saved.

## If something goes wrong

- **Switch not found:** check sys-botbase is running (after a full restart into Atmosphère, the HOME buttons on
  docked Joy-Con glow), that the Switch and the computer are on the same Wi-Fi, and that the game is open.
- **"macOS is stopping Face Builder":** the Mac hasn't allowed it on the local network. Open **System Settings ›
  Privacy & Security › Local Network**, turn **Face Builder** on, then click **Check again**. If it's on already,
  turn it off and on again: macOS can show it on while still refusing it.
- **It stopped half way:** a character or a copy that stopped on the face parts offers **Carry on from** that part.
  **Picture the parts** and **Picture the parts for it** carry on from where they stopped: click them again.
  If the Switch drops off the Wi-Fi, it waits up to three minutes and carries on by itself.
- **The computer went to sleep:** while a job runs, the app keeps the computer from sleeping on its own, but
  closing a laptop's lid still sends it to sleep and stops the job.
- **Something else:** click **Stop**, then **Copy report** under **On the Switch now**, and paste it into a new
  [issue](https://github.com/sbd1017/tomodachi-face-builder/issues/new) with what you were doing. It holds the app's
  version, the kind of computer and the job's log. Addresses and names are taken out, and nothing is sent until you
  post it.

Your characters, runs and parts pictures live in `~/Library/Application Support/Face Builder` on a Mac and
`%APPDATA%\Face Builder` on Windows. Deleting the app leaves them; deleting that folder starts afresh.

## More

- [For developers](docs/developers.md): running from source, the `tfb` command line, face paint, calibration and
  tests.
- [Roadmap](docs/roadmap.md).
- [Copying from a picture](docs/copy-from-a-picture.md): how the experimental copier works and how well.

## Licence

MIT: see [LICENSE](LICENSE). The licences of the open-source work inside the app are in its `licences.txt`.
Tomodachi Life and Mii are Nintendo's; this project isn't made or endorsed by Nintendo. No game files or ripped art are
in this repository: the one game picture is the screenshot above.
