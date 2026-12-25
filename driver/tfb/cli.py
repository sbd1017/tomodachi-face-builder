"""tfb: command-line entry point."""

from __future__ import annotations

import logging
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import typer

from . import config as cfg

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Tomodachi Face Builder: Switch driver for sys-botbase.")


class State:
    host: str | None = None
    port: int = 6000
    dry_run: bool = False
    reattach: bool = False


state = State()


@app.callback()
def main(
    host: Optional[str] = typer.Option(None, "--host", "-H", help="Switch IP (else TFB_HOST from env or .env)."),
    port: Optional[int] = typer.Option(None, "--port", "-p", help="sys-botbase port (default 6000)."),
    dry_run: bool = typer.Option(False, "--dry-run", "-n", help="Log commands instead of sending them."),
    reattach: bool = typer.Option(False, "--reattach", help="Start with a fresh virtual controller (use when inputs do nothing)."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    logging.basicConfig(level=logging.INFO if verbose else logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    for stream in (sys.stdout, sys.stderr):  # a Windows pipe is cp1252: show ? rather than crash on a name
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if os.name == "nt" and os.environ.get("TFB_STOP"):  # a job from the app: no sleeping on its own until it ends
        try:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
        except (AttributeError, OSError):
            pass
    state.host = cfg.switch_host(host)
    state.port = cfg.switch_port(port)
    state.dry_run = dry_run
    state.reattach = reattach


def make_bot(speed: float = 1.0, input_delay: float | None = None, check_game: bool = True):
    from . import game
    from .sysbot import SysBot, SysBotError

    meta = (cfg.load_yaml(cfg.MENU_MAP).get("meta") or {}) if cfg.MENU_MAP.exists() else {}
    hold_ms = meta.get("button_hold_ms")
    hold_ms = int(hold_ms) if isinstance(hold_ms, (int, float)) else 90
    if input_delay is None:
        delay = meta.get("input_delay")
        input_delay = float(delay) if isinstance(delay, (int, float)) else 0.15
    log_cmd = (lambda c: typer.echo(f"  -> {c}")) if state.dry_run else None
    bot = SysBot(state.host, state.port, dry_run=state.dry_run, speed=speed, input_delay=input_delay, on_command=log_cmd)
    try:
        bot.connect()
        if not state.dry_run:
            bot.configure("echoCommands", 0)
            if check_game:  # before any button is pressed
                game.check(bot, meta.get("game") or {}, out=lambda s: typer.secho(s, fg="yellow"))
            # This game drops very short presses; sys-botbase's default click is 50 ms.
            bot.configure("buttonClickSleepTime", hold_ms)
            if state.reattach:
                # The game may then show its own "Press L+R" screen: press A (K in explore) to close it.
                bot.reattach()
            else:
                bot.prime()
    except (SysBotError, game.WrongGame) as exc:
        typer.secho(str(exc), fg="red", err=True)
        bot.close()
        raise typer.Exit(2)
    return bot


@app.command()
def ping() -> None:
    """Check sys-botbase is reachable and report its version and round-trip time."""
    from .sysbot import SysBotError

    bot = make_bot(check_game=False)
    try:
        try:
            ver, ms = bot.ping()
        except SysBotError as exc:
            typer.secho(f"Connected, but: {exc}", fg="red", err=True)
            raise typer.Exit(1)
        typer.secho(f"sys-botbase {ver} at {state.host}:{state.port}, {ms:.0f} ms", fg="green")
        try:
            start = time.monotonic()
            img = bot.screenshot()
        except SysBotError as exc:
            typer.secho(f"Screenshot failed: {exc}", fg="yellow", err=True)
            typer.echo("Button input still works. Try again on the HOME menu: if it works there but not in the game,\n"
                       "the game blocks capture. calibrate and run carry on without screenshots (you check the TV at\n"
                       "each checkpoint, and swatch colours can't be sampled).")
            raise typer.Exit(1)
        typer.echo(f"Screenshot OK: {img.width}x{img.height} in {(time.monotonic() - start) * 1000:.0f} ms")
        from . import game

        worried = []
        try:
            game.check(bot, (cfg.load_yaml(cfg.MENU_MAP).get("meta") or {}).get("game") or {},
                       ask=lambda p: "go", out=worried.append)
        except game.WrongGame as exc:
            typer.secho(str(exc), fg="yellow")
        else:
            for w in worried:
                typer.secho(w, fg="yellow")
            if not worried and not state.dry_run:
                typer.echo("Game: Living the Dream, the same build and language this was mapped on.")
    finally:
        bot.close()


@app.command()
def screenshot(out: Path = typer.Argument(Path("screenshot.png"))) -> None:
    """Save one screenshot from the Switch."""
    bot = make_bot(check_game=False)
    try:
        bot.screenshot().save(out)
        typer.echo(f"Saved {out}")
    finally:
        bot.close()


@app.command()
def explore(
    poll: float = typer.Option(1.5, help="Seconds between preview screenshots."),
    web_port: int = typer.Option(8765, help="Local port for the teleop page."),
    no_browser: bool = typer.Option(False, help="Don't open the browser automatically."),
) -> None:
    """Drive the Switch from the Mac keyboard with a live preview (opens a browser tab)."""
    from .explore import run_explore

    bot = make_bot(input_delay=0.05, check_game=False)
    try:
        run_explore(bot, poll=poll, port=web_port, open_browser=not no_browser)
    finally:
        bot.close()


calibrate_app = typer.Typer(help="Measure what the menu map still has as TODO(calibrate), on the console.", no_args_is_help=True)
app.add_typer(calibrate_app, name="calibrate")


def _measurer():
    from .calibrate import Measurer

    menu_map = cfg.load_yaml(cfg.MENU_MAP)
    bot = make_bot(input_delay=0.12)
    return bot, Measurer(bot, menu_map, out=typer.echo, run_dir=cfg.RUNS / "calibrate")


@calibrate_app.command("status")
def calibrate_status() -> None:
    """List the measurements still missing, and the command for each."""
    from .calibrate import todo_status

    lines = todo_status(cfg.load_yaml(cfg.MENU_MAP))
    typer.echo("\n".join(lines) if lines else "Nothing left to measure.")


@calibrate_app.command("sliders")
def calibrate_sliders(
    feature: str = typer.Argument(..., help="Feature id from config/menu_map.yaml, e.g. mouth."),
    option: Optional[int] = typer.Option(None, help="Choose this option first (1-based); some options grey the buttons out."),
    dry: bool = typer.Option(False, "--no-write", help="Measure but don't write the menu map."),
    discover: bool = typer.Option(False, help="Measure every row of buttons that's showing, not just the listed sliders."),
) -> None:
    """Press each adjustment button until it greys out, and record the range and default."""
    from .calibrate import CalibrateError, write_sliders

    typer.echo(f"Measuring {feature}. Have the Mii creator open with no palette showing. The buttons get Reset at the end.")
    bot, m = _measurer()
    try:
        with bot.emergency_stop():
            results = m.sliders(feature, None if option is None else option - 1, discover=discover)
    except CalibrateError as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(1)
    finally:
        bot.close()
    if not dry:
        n = write_sliders(feature, results)
        typer.echo(f"Wrote {n} slider(s) to {cfg.MENU_MAP}.")


@calibrate_app.command("palette")
def calibrate_palette(
    feature: str = typer.Argument(..., help="Feature id with a colour, e.g. glasses."),
    option: Optional[int] = typer.Option(None, help="Choose this option first (1-based); the palette is greyed out for 'none'."),
    dry: bool = typer.Option(False, "--no-write", help="Read but don't write the menu map."),
) -> None:
    """Open the feature's palette and read its presets (and check the 100-colour grid)."""
    from .calibrate import CalibrateError, write_presets
    from .inputs import is_todo
    from .runner import hex_distance

    bot, m = _measurer()
    try:
        with bot.emergency_stop():
            grid, presets = m.palette(feature, None if option is None else option - 1)
    except CalibrateError as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(1)
    finally:
        bot.close()
    pal = cfg.load_yaml(cfg.PALETTE)
    known = [e["hex"] for e in pal["palettes"]["grid"]["entries"]]
    worst = max(hex_distance(a, b) for a, b in zip(grid, known))
    typer.echo(f"Colour grid read; largest difference from palette.yaml: {worst:.0f} (under ~20 is JPEG noise).")
    typer.echo(f"{len(presets)} presets: " + " ".join(presets))
    for i, h in enumerate(presets):
        near = min(known, key=lambda k: hex_distance(k, h))
        if hex_distance(near, h) > 20:
            typer.echo(f"  preset {i + 1} {h} is not in the grid: add it to palette.yaml as palette_index {100 + i}")
    fmap = (cfg.load_yaml(cfg.MENU_MAP).get("features") or {})[feature]
    if not dry and is_todo((fmap.get("colour") or {}).get("presets")):
        write_presets(feature, len(presets))
        typer.echo(f"Wrote presets: {len(presets)} to {cfg.MENU_MAP}.")


def _load_plan(spec_path: Path, only: list[str] | None):
    from .planner import plan
    from .spec import SpecError, load

    try:
        spec = load(spec_path)
    except SpecError as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(2)
    menu_map = cfg.load_yaml(cfg.MENU_MAP)
    if menu_map.get("format") != 2:
        typer.secho(f"{cfg.MENU_MAP} is in the old format; this version needs format 2 (docs/menu-map.md).", fg="red", err=True)
        raise typer.Exit(2)
    palettes = cfg.load_yaml(cfg.PALETTE) if cfg.PALETTE.exists() else None
    return spec, menu_map, plan(spec, menu_map, only=only, palettes=palettes)


@app.command("plan")
def plan_cmd(
    spec_path: Path = typer.Argument(..., exists=True, help="Character spec JSON."),
    only: list[str] = typer.Option(None, "--only", help="Only these categories."),
) -> None:
    """Print the input sequence for a character without sending anything."""
    from .planner import count_inputs, format_plan

    spec, _, steps = _load_plan(spec_path, only)
    typer.echo(f"Plan for {spec['name']} ({spec_path})\n")
    typer.echo(format_plan(steps))
    manual = sum(1 for s in steps if s.kind == "manual")
    reads = sum(1 for s in steps if s.kind in ("bar", "tab", "seek", "colour_check", "ensure_bar", "ensure_right"))
    typer.echo(f"{count_inputs(steps)} button inputs, {reads} screen-reading steps, {manual} manual step(s).")


@app.command()
def run(
    spec_path: Path = typer.Argument(..., exists=True, help="Character spec JSON."),
    step: bool = typer.Option(False, "--step", help="Press Enter before every input."),
    from_category: Optional[str] = typer.Option(None, "--from", help="Resume from this category."),
    only: list[str] = typer.Option(None, "--only", help="Only these categories."),
    speed: float = typer.Option(1.0, help="Speed multiplier for the gaps between inputs (0.5 = slower)."),
) -> None:
    """Enter a character into the creator. Always asks before pressing + (I'm done!)."""
    from .runner import Runner

    spec, menu_map, steps = _load_plan(spec_path, only)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = cfg.RUNS / f"{stamp}-{spec_path.stem}"
    typer.echo(f"Running {spec['name']}: have the Mii creator open (any category, no palette open).")
    if input("Press Enter to start (or type q to quit): ").strip().lower() == "q":
        raise typer.Exit()
    bot = make_bot(speed=speed)
    try:
        runner = Runner(bot, steps, menu_map, run_dir=run_dir, step_mode=step, from_category=from_category)
        result = runner.run()
    finally:
        bot.close()
    typer.echo(f"\nResult: {result.status}. Log and screenshots: {result.run_dir}")
    if result.skipped:
        typer.echo("Skipped: " + ", ".join(result.skipped))
    if result.status == "aborted":
        raise typer.Exit(1)


@app.command()
def paint(
    image: Path = typer.Argument(..., exists=True, help="Image to paint (PNG transparency = unpainted; fitted into the 256x256 canvas)."),
    colours: int = typer.Option(9, min=1, max=128, help="Reduce to this many colours. Over 9, slots are reset as it goes, which keeps what's painted and takes longer."),
    smooth: int = typer.Option(1, min=0, max=3, help="Passes of a speck-removing filter (each speck costs a tap)."),
    pen: int = typer.Option(1, min=1, max=3, help="3 draws in 3x3 blocks: about half the time, a blockier picture."),
    cover: bool = typer.Option(True, "--cover/--no-cover", help="Fill see-through parts over the Mii's head so the bare head doesn't show."),
    face: Optional[Path] = typer.Option(None, exists=True, help="A screenshot of the empty paint editor, for --preview to know where the head is."),
    preview: Optional[Path] = typer.Option(None, help="Save what would be painted to this PNG and stop (no Switch needed)."),
    resume: int = typer.Option(0, min=0, max=128, help="Carry on an interrupted paint from this colour, slots already set."),
    before: Optional[Path] = typer.Option(None, exists=True, help="With --resume: the earlier run's before.png (the canvas before painting)."),
) -> None:
    """Draw an image in the open paint editor, by touch: face paint on a Mii, or an item in the Palette House."""
    from PIL import Image

    from .paint import PaintError, Painter, estimate_seconds, head_mask, make_layer, plan_strokes, render, stroke_counts

    pcfg = cfg.load_yaml(cfg.MENU_MAP)["paint"]
    picture = Image.open(image)
    empty = Image.open(before or face).convert("RGB") if (before or face) else None

    def build(mask):
        layer = make_layer(picture, max_colours=colours, smooth=smooth, cover=mask, pen=pen)
        strokes = plan_strokes(layer, pcfg["stroke"]["min_drag"])
        drags, taps = stroke_counts(strokes)
        typer.echo(f"{layer.painted()} pixels in {len(layer.colours)} colours: {drags} drags and {taps} taps, "
                   f"about {estimate_seconds(strokes, pcfg, pen) / 60:.0f} min.")
        for i, c in enumerate(layer.colours):
            typer.echo(f"  slot {i + 1}: #{'%02x%02x%02x' % c}  {layer.counts()[i]} px")
        return layer

    if preview:
        if cover and empty is None:
            typer.echo("(No --face screenshot, so the preview can't fill gaps over the head.)")
        render(build(head_mask(empty, pcfg) if cover and empty is not None else None)).save(preview)
        typer.echo(f"Preview saved to {preview}")
        return
    if resume and before is None:
        typer.secho("--resume needs --before (the earlier run's before.png).", fg="red", err=True)
        raise typer.Exit(1)
    typer.echo("Open the paint editor on the Mii you're editing (Face paint > Add face paint). Nothing is saved:\n"
               "at the end tfb asks before pressing the editor's I'm done!, and the Mii still needs the creator's own.")
    if input("Press Enter to start (or type q to quit): ").strip().lower() == "q":
        raise typer.Exit()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    bot = make_bot()
    try:
        painter = Painter(bot, pcfg, out=typer.echo, run_dir=cfg.RUNS / f"{stamp}-paint-{image.stem}")
        try:
            mask = None
            if cover:
                if empty is not None:
                    mask = head_mask(empty, pcfg)
                else:
                    painter.check_editor()
                    mask = painter.head_mask()  # the canvas is still empty: where the bare head shows
            layer = build(mask)
            painter.paint(layer, start=max(0, resume - 1), before=empty if resume else None)
            painter.finish()
        except PaintError as exc:
            typer.secho(f"Stopped: {exc}", fg="red", err=True)
            raise typer.Exit(1)
    finally:
        bot.close()


@app.command()
def catalogue(
    only: list[str] = typer.Option(None, "--only", help="Only these parts (hair, eyes, ...)."),
    sheets: bool = typer.Option(False, "--sheets", help="Just remake the contact sheets from the pictures already taken (no Switch needed)."),
) -> None:
    """Photograph every option of every part on a throwaway Mii, and make numbered contact sheets."""
    from .catalogue import CATALOGUE, CatalogueError, Cataloguer, catalogue_features, contact_sheets
    from .runner import Abort

    menu_map = cfg.load_yaml(cfg.MENU_MAP)
    known = catalogue_features(menu_map)
    features = list(only) if only else known
    unknown = [f for f in features if f not in known]
    if unknown:
        typer.secho(f"Unknown parts: {', '.join(unknown)}. Parts: {', '.join(known)}", fg="red", err=True)
        raise typer.Exit(1)
    if not sheets:
        typer.echo("Open Add a Mii > From scratch and leave the creator showing. This changes that Mii's parts and never\n"
                   "presses + or -, so nothing is saved. Afterwards, discard the Mii with I give up.")
        if input("Press Enter to start (or type q to quit): ").strip().lower() == "q":
            raise typer.Exit()
        bot = make_bot()
        try:
            try:
                cataloguer = Cataloguer(bot, menu_map, out=typer.echo)
                taken = cataloguer.run(features)
                for feature, real in cataloguer.short.items():
                    typer.secho(f"Correct the menu map: {feature} has {real} options.", fg="yellow")
            except (CatalogueError, Abort) as exc:
                typer.secho(f"Stopped: {exc}\nRun it again to carry on from where it stopped.", fg="red", err=True)
                raise typer.Exit(1)
        finally:
            bot.close()
        typer.echo(f"Took {taken} pictures.")
    pages = contact_sheets(CATALOGUE, features)
    typer.echo(f"{len(pages)} contact sheets in {CATALOGUE / 'sheets'}")


@app.command()
def parts(
    part: str = typer.Argument(..., help="Which part: hair, eyes, nose, mouth, ..."),
    words: list[str] = typer.Argument(None, help="Words to look for in the labels and tags (all must match)."),
    sheet: Optional[Path] = typer.Option(None, help="Save the matches' catalogue pictures to this PNG."),
) -> None:
    """Search the creator's options by what they look like."""
    from .catalogue import CATALOGUE, contact_sheet, search_labels

    labels = cfg.load_yaml(cfg.CONFIG / "part_labels.yaml")
    if part not in labels:
        typer.secho(f"Unknown part {part}. Parts: {', '.join(labels)}", fg="red", err=True)
        raise typer.Exit(1)
    hits = search_labels(labels[part], words or [])
    for i, e in hits:
        typer.echo(f"{i:4d}  {e['label']}  [{', '.join(map(str, e.get('tags') or []))}]")
    typer.echo(f"{len(hits)} of {len(labels[part])} options")
    if sheet and hits:
        if contact_sheet(CATALOGUE, part, [i for i, _ in hits], sheet):
            typer.echo(f"Pictures: {sheet}")
        else:
            typer.echo("No catalogue pictures yet: run tfb catalogue.")


@app.command()
def item(
    image: Path = typer.Argument(..., exists=True, help="A photo (cut out automatically if it isn't already), or an item file saved by the web app."),
    name: str = typer.Option("", help="What the game will call it, as typed on the Switch keyboard. An item file already has one."),
    colours: int = typer.Option(0, min=0, max=128, help="More looks more like the photo and takes longer: 16 is about 15 min, 24 about 20, 48 about 25, and 48 gives smooth shading. 0 = 48, or the item file's."),
    whole: bool = typer.Option(False, help="The whole photo is the thing, such as a record sleeve: don't cut anything out."),
    fill: int = typer.Option(100, min=20, max=100, help="How much of the canvas it fills, in per cent. A small thing can sit small."),
    smooth: int = typer.Option(-1, min=-1, max=3, help="Passes of a speck-removing filter. -1 = 1, or the item file's."),
    pen: int = typer.Option(0, min=0, max=3, help="3 draws in 3x3 blocks: about half the time, a blockier picture. 0 = 1, or the item file's."),
    plural: bool = typer.Option(False, help="The name is plural, as in Chips."),
    taste: str = typer.Option("", help="neutral, sweet, spicy, salty, sour, oily or awful."),
    kind: str = typer.Option("", help="none, vegetarian, meat, fish, egg, rice, noodle, bread, sweet treat, fruit or drink."),
    temperature: str = typer.Option("", help="room, hot or cold."),
    size: str = typer.Option("", help="tiny, small, medium or large."),
    pet: bool = typer.Option(False, help="It's a pet: open New creation > Treasures > Pets > Blank base instead."),
    treasure: bool = typer.Option(False, help="It's a toy or other thing: open New creation > Treasures > Anything > Blank base instead."),
    frame: bool = typer.Option(False, help="It's a painting: open New creation > Treasures > Anything > Wooden frame base. The picture fills the frame (cropped to a square) and the frame is left as it is."),
    music: bool = typer.Option(False, help="It's an album cover: open New creation > Treasures > Music > Blank base instead. The game adds the record; the picture fills its sleeve."),
    book: bool = typer.Option(False, help="It's a book cover: open New creation > Treasures > Books > Blank base, Okay on the colour. The picture fills the cover."),
    video: bool = typer.Option(False, help="It's something on TV: open New creation > Treasures > Videos > Blank base. The picture fills the wide screen."),
    game: bool = typer.Option(False, help="It's a video game: open New creation > Treasures > Video games > Blank base. The picture fills the 16:9 screen."),
    blurb: str = typer.Option("", help="A book's printed line, one of the game's: (no book text), What follows is 100% true., Thanks for everything, Nan., WARNING: DO NOT READ., Knowledge lights the dark., What makes a friend a friend?, 'Snot hard to quit nosepicking!, News that shook the world."),
    content: str = typer.Option("", help="A record's content: not set, upbeat, emotional, full-on, educational, challenging or charming. A book's, video's or game's: not set, funny, emotional, terrifying, educational, challenging or embarrassing."),
    trait: str = typer.Option("", help="A pet's trait: not set, funny, mystical, fierce, unusual, fascinating or charming. A treasure's: not set, funny, mysterious, terrifying, unusual, puzzling or embarrassing."),
    vibe: str = typer.Option("", help="A treasure's vibe: not set, shiny, delightful, striking, suspicious, old-fashioned, unapproachable or energetic. A record's: not set, elegant, intense, cool, dancy, chill, 8-bit, lively, cheerful or poppy. A video's: none in particular, kiddy, terrifying, nostalgic, fantasy, mystery, nature, variety show, educational or action. A game's: not set, retro, fighting, puzzle, terrifying, racing, sports, dance, cosy or adventure."),
    movement: str = typer.Option("", help="How a pet moves: trotting, hopping, floating, crawling or gliding."),
    sound: str = typer.Option("", help="The word a pet says, such as meow. Left out, it's silent."),
    preview: Optional[Path] = typer.Option(None, help="Save what would be painted to this PNG and stop (no Switch needed)."),
    resume: int = typer.Option(0, min=0, max=128, help="Carry on an interrupted paint from this colour."),
    finish_only: bool = typer.Option(False, "--finish-only", help="The picture is already painted on the open canvas (you answered no at the end): just name and finish it."),
) -> None:
    """Paint a food, pet, toy, album cover, book cover, TV picture or video game in the open Palette House canvas and finish it. Asks before finishing."""
    import base64
    import io
    import json

    from PIL import Image

    from .item import AREAS, BLURBS, CONTENTS, MOVEMENTS, MUSIC_VIBES, SCREEN_CONTENTS, SCREEN_VIBES, SIZES, TASTES, TEMPERATURES, TRAITS, TREASURE_TRAITS, TYPES, VIBES, FoodFinisher, cut_out, fit_area, fit_square, has_transparency
    from .paint import PaintError, Painter, estimate_seconds, make_layer, plan_strokes, render

    saved: dict = {}
    if image.suffix.lower() == ".json":
        saved = json.loads(image.read_text(encoding="utf-8"))
        picture = Image.open(io.BytesIO(base64.b64decode(saved["image"].split(",", 1)[1])))
    else:
        picture = Image.open(image)
    music = music or saved.get("kind") == "music"
    frame = frame or saved.get("kind") == "frame"
    treasure = treasure or frame
    screen_kind = "book" if book or saved.get("kind") == "book" else "video" if video or saved.get("kind") == "video" else "game" if game or saved.get("kind") == "game" else ""
    if not saved:  # an item file's picture is ready to paint, as the web page showed it
        if screen_kind or frame:  # a cover, a screen or a frame: the picture fills the part that shows
            picture = fit_area(picture, AREAS[screen_kind or "frame"])
        elif music:  # the sleeve is the whole canvas, edge to edge
            picture = picture.convert("RGBA").resize((256, 256), Image.LANCZOS)
        elif whole:
            picture = fit_square(picture.convert("RGBA"), margin=4 + (256 - 8) * (100 - fill) // 200)
        elif has_transparency(picture):
            picture = fit_square(picture, margin=4 + (256 - 8) * (100 - fill) // 200)
        else:
            picture = cut_out(picture, margin=4 + (256 - 8) * (100 - fill) // 200)
    name = name or saved.get("name", "")
    colours = colours or saved.get("colours", 48)
    smooth = smooth if smooth >= 0 else saved.get("smooth", 1)
    pen = pen or saved.get("pen", 1)
    taste = (taste or saved.get("taste", "neutral")).lower()
    kind = (kind or saved.get("type", "none")).lower()
    temperature = (temperature or saved.get("temperature", "room")).lower()
    size = (size or saved.get("size", "medium")).lower()
    plural = plural or bool(saved.get("plural"))
    pet = pet or saved.get("kind") == "pet"
    treasure = treasure or saved.get("kind") == "treasure"
    vibe = (vibe or saved.get("vibe", SCREEN_VIBES[screen_kind][0] if screen_kind in SCREEN_VIBES else "not set")).lower()
    blurb = blurb or saved.get("blurb", BLURBS[0])
    if blurb.lower() not in [x.lower() for x in BLURBS]:
        raise typer.BadParameter(f"{blurb!r} isn't one of the game's lines: {'; '.join(BLURBS)}")
    blurb = next(x for x in BLURBS if x.lower() == blurb.lower())
    content = (content or saved.get("content", "not set")).lower()
    trait = (trait or saved.get("trait", "not set")).lower()
    movement = (movement or saved.get("movement", "trotting")).lower()
    sound = sound or saved.get("sound", "")
    for value, allowed in ((taste, TASTES), (kind, TYPES), (temperature, TEMPERATURES), (size, SIZES), (trait, TREASURE_TRAITS if treasure else TRAITS), (movement, MOVEMENTS), (vibe, SCREEN_VIBES[screen_kind] if screen_kind in SCREEN_VIBES else ["not set"] if screen_kind else MUSIC_VIBES if music else VIBES), (content, SCREEN_CONTENTS if screen_kind else CONTENTS)):
        if value not in allowed:
            raise typer.BadParameter(f"{value!r} isn't one of: {', '.join(allowed)}")

    mm = cfg.load_yaml(cfg.MENU_MAP)
    pcfg = mm["paint"]
    layer = make_layer(picture, max_colours=colours, smooth=smooth, pen=pen)
    minutes = estimate_seconds(plan_strokes(layer, pcfg["stroke"]["min_drag"]), pcfg, pen) / 60
    typer.echo(f"{layer.painted()} pixels in {len(layer.colours)} colours, about {minutes:.0f} min.")
    if preview:
        render(layer).save(preview)
        typer.echo(f"Preview saved: {preview}")
        return
    if not name:
        raise typer.BadParameter("give it a --name")
    from .afterface import missing_key

    for word in (name, sound):
        bad = missing_key(word, mm["after_face"]["keyboard"])
        if bad:
            raise typer.BadParameter(f"the Switch keyboard has no {bad!r} (in {word!r})")

    where = {"book": "Treasures > Books > Blank base, Okay on the colour", "video": "Treasures > Videos > Blank base", "game": "Treasures > Video games > Blank base"}.get(screen_kind) or (
        ("Treasures > Pets" if pet else "Treasures > Music" if music else "Treasures > Anything" if treasure else "Food") + (" > Wooden frame base" if frame else " > Blank base"))
    typer.echo(f"Open the Palette House canvas: New creation > {where}. Nothing is saved to your island file.")
    showing = "painted" if finish_only else "empty"
    if input(f"Press Enter when the {showing} canvas is showing (or type q to stop): ").strip().lower() == "q":
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    bot = make_bot()
    try:
        painter = Painter(bot, pcfg, out=typer.echo, run_dir=cfg.RUNS / f"{stamp}-item-{image.stem}")
        try:
            if not finish_only:
                painter.paint(layer, start=max(0, resume - 1))
            details = f"{content}, {blurb}" if screen_kind == "book" else f"{content}, {vibe}" if screen_kind else f"{trait}, {movement}, {sound or 'silent'}" if pet else f"{content}, {vibe}" if music else f"{trait}, {vibe}" if treasure else f"{taste}, {kind}, {temperature}, {size}"
            if input(f"Finish it as {name!r} ({details})? Type 'yes': ").strip().lower() != "yes":
                typer.echo("Left the canvas open.")
                return
            finisher = FoodFinisher(bot, mm, out=typer.echo, run_dir=painter.run_dir)
            if screen_kind == "book":
                finisher.finish_book(name, plural, content, blurb)
            elif screen_kind:
                finisher.finish_screen(screen_kind, name, plural, content, vibe)
            elif pet:
                finisher.finish_pet(name, plural, trait, movement, sound)
            elif music:
                finisher.finish_music(name, plural, content, vibe)
            elif treasure:
                finisher.finish_treasure(name, plural, trait, vibe)
            else:
                finisher.finish(name, plural, taste, kind, temperature, size)
        except PaintError as exc:
            typer.secho(f"Stopped: {exc}", fg="red", err=True)
            raise typer.Exit(1)
    finally:
        bot.close()
    shop = "Treasure Shop" if pet or treasure or music or screen_kind else "Supermarket"
    typer.echo(f"{name} should now be at the {shop}. It's kept once you save the game yourself.")


def _shared_close(mii_id: str, info: dict, paint: bool, plan_only: bool, speed: float, fit: bool = False) -> None:
    """A Mii with no file: its Features picture plus its uploader's numbers. Close, not exact."""
    import io
    import json
    import re

    from PIL import Image

    from . import icons as I
    from . import shared as S
    from . import sitemii as M
    from .fit import paint_cover
    from .planner import count_inputs, format_plan, plan
    from .runner import Runner

    typer.secho("This Mii has no file, so the rebuild is close rather than exact: parts come from its Features picture, adjustments from its uploader's numbers.", fg="yellow")
    if not I.ICONS.exists() or not any(I.ICONS.iterdir()):
        typer.secho("That needs pictures of the creator's icons, taken from your own console once: open a new Mii and run: tfb icons", fg="red", err=True)
        raise typer.Exit(1)
    picture = S.fetch_image(mii_id, "features")
    from . import portrait as P

    shot = Image.open(io.BytesIO(picture)) if picture else None
    read = I.Reader().read(shot) if shot else None
    spec, notes = M.build_spec(info, read, P.colours(shot) if shot else None)
    for note in notes:
        typer.secho(f"  {note}", fg="yellow")
    name = spec["name"]
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "mii"
    cfg.SPECS.mkdir(parents=True, exist_ok=True)
    paint_share = 0.0
    art = S.fetch_image(mii_id, "facepaint") if paint or fit else None
    if not art and shot is not None and I.shows_paint(shot):
        # TomodachiShare draws the paint from a Mii's file, so one without a file never has it (none of 15 checked
        # on 11 December), and most shared Miis are painted: say so, or the copy just looks wrong
        typer.secho("  Its face is painted (its Features picture shows it). Without the Mii's file there's no copy of "
                    "the paint, so this copy leaves it off: anything drawn on, like hair, make-up or marks, won't be there.",
                    fg="yellow")
    if art:
        path = cfg.SPECS / f"shared-{slug}.png"
        path.write_bytes(art)
        fp = {"enabled": True, "image": str(path), "colours": 64, "smooth": 0, "cover_head": False}
        paint_share = paint_cover(fp)  # the picture shows the paint even when the copy leaves it off
        if paint:
            spec["face_paint"] = fp
    spec_path = cfg.SPECS / f"shared-{slug}.json"
    spec_path.write_text(json.dumps(spec, indent=1, ensure_ascii=False), encoding="utf-8")
    who = (info.get("user") or {}).get("name") if isinstance(info.get("user"), dict) else None
    typer.echo(f"{name}" + (f", made by {who}" if who else "") + f": spec in {spec_path}")
    menu_map = cfg.load_yaml(cfg.MENU_MAP)
    palette = cfg.load_yaml(cfg.PALETTE) if cfg.PALETTE.exists() else None
    steps = plan(spec, menu_map, only=[k for k in menu_map["order"] if k in spec["features"] or (k == "face_paint" and spec.get("face_paint"))], palettes=palette)
    if plan_only:
        typer.echo(format_plan(steps))
        typer.echo(f"{count_inputs(steps)} button inputs.")
        return
    typer.echo("Have a new Mii open in the creator (Add a Mii > From scratch).")
    if input("Press Enter to start (or type q to quit): ").strip().lower() == "q":
        raise typer.Exit()
    bot = make_bot(speed=speed)
    tables = S.load_tables()
    try:
        run_dir = cfg.RUNS / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-shared-{slug}"

        def run(part_steps) -> None:
            result = Runner(bot, part_steps, menu_map, run_dir=run_dir).run()
            if result.status == "aborted":
                raise typer.Exit(1)

        # Check what was entered against what the spec should give, as for files: the parts are only as
        # right as the picture reading, but no press goes missing.
        diffs, fixes = S.enter_and_check(bot, spec, S.simulate(spec, tables), tables, menu_map, palette, run)
        if diffs == ["unread"]:
            typer.secho("Couldn't read the creator's memory to check the presses landed. Compare it by eye.", fg="yellow")
        elif diffs:
            typer.secho("Not everything landed as planned:", fg="yellow")
            for d in diffs:
                typer.echo(f"  {d}")
        else:
            typer.secho("Entered as read" + (f" ({fixes} correction(s) made)." if fixes else "."), fg="green")
        if spec.get("face_paint"):
            run(plan(spec, menu_map, only=["face_paint"], palettes=palette))
        typer.echo(f"Log and screenshots: {run_dir}")
        if fit and _fit_close(bot, spec, shot, tables, menu_map, palette, run_dir, paint_share):
            return
    finally:
        bot.close()
    typer.echo("Nothing is saved. Compare it with the Mii's page, then press + yourself to go on, or - to give up.")


def _fit_close(bot, spec: dict, shot, tables: dict, menu_map: dict, palette, run_dir, cover: float = 0.0) -> bool:
    """On to the summary, then sizes and positions fitted to the upload's picture there. False if it can't be."""
    from . import shared as S
    from .afterface import AfterFace, AfterFaceError
    from .fit import PAINT_LIMIT, Fitter, FitError, creator, face

    if cover > PAINT_LIMIT:
        typer.secho(f"Its face paint covers {cover:.0%} of the middle of the face, and the fit reads paint as parts (in tests it "
                    "shrank parts to hide them under it), so sizes and positions are left as read.", fg="yellow")
        return False
    if shot is None or face(shot) is None:
        typer.secho("The picture doesn't show the Mii beside the panel, so sizes and positions can't be fitted to it.", fg="yellow")
        return False
    typer.echo("Next: the screens after the face (name from the page, the rest left as they come), then sizes and")
    typer.echo("positions fitted to the picture on the summary, about half an hour. It stops on the summary and asks")
    typer.echo("before Add Mii; nothing goes on your island without a typed 'add'.")
    if input("Press Enter to go on (or type q to leave it in the creator): ").strip().lower() == "q":
        return False
    start = S.read_live(bot, S.simulate(spec, tables), tables)
    if start is None or not creator(bot.screenshot().convert("RGB")):
        typer.secho("The creator isn't showing as expected, so it stopped here.", fg="yellow")
        return False

    def at_summary() -> None:
        try:
            rec, sc = Fitter(bot, spec, tables, menu_map, palette, run_dir, out=typer.echo).fit(shot, start)
            moved = [f"{k} {start[k]}->{v}" for k, v in rec.items() if start.get(k) != v]
            typer.secho("Fitted to the picture" + (f": {', '.join(moved)}." if moved else ": nothing needed moving."), fg="green")
        except FitError as exc:
            typer.secho(f"Stopped fitting: {exc}. What's set is left as it is.", fg="yellow")

    bot.click("PLUS")  # I'm done! (the face): checked above that the creator is showing
    try:
        AfterFace(bot, menu_map).run(spec, at_summary=at_summary)
    except AfterFaceError as exc:
        typer.secho(f"Stopped: {exc}. Finish that screen by hand.", fg="yellow")
    return True


_COPY_STEPS = (  # a copy's log line -> the step shown in the window
    ("placed by", "Lining up the picture"), ("started where", "Lining up the picture"),
    ("building the first guess", "Building a first guess"), ("  hair", "Trying hairstyles"),
    ("placement refined", "Lining the picture up on the copy"), ("  face shape", "Trying face shapes"),
    ("  face_shape", "Trying face shapes"), ("  facial hair", "Looking for facial hair"), ("  eyebrows", "Placing the brows"),
    ("   eyes:", "Working out the eyes, lashes and brows (a few minutes, no pressing)"), ("  eye stack", "Trying eyes"),
    ("hair-fit", "Lining up the picture"), ("  placed by the hair", "Lining up the picture"), ("  eye", "Trying eyes"), ("  mouth", "Trying mouths"), ("  nose", "Trying noses"),
    ("  ears", "Trying ears"), ("  eye_bags", "Trying the extras (blush, lines, make-up)"),
    ("  makeup", "Trying the extras (blush, lines, make-up)"), ("  cheeks", "Trying the extras (blush, lines, make-up)"),
    ("  face_features", "Trying the extras (blush, lines, make-up)"), ("  paint", "Painting the face"),
    ("  painted", "Painting the face"), ("  without our", "Checking the paint against the parts"),
)


def _copy_step(line: str) -> str | None:
    if ("shortlist" in line and "hair" not in line) or "the picture shows eye whites" in line:
        return "Choosing which parts to try..."
    if "started where a face usually sits" in line:
        return "Couldn't find the face for certain, so it starts from where one usually is. If the copy comes out wrong, crop the picture to the head and shoulders."
    if "the eyes are painted" in line:
        return "No eyes in the game are like the picture's, so the face will be painted..."
    for start, step in sorted(_COPY_STEPS, key=lambda t: -len(t[0])):  # the longest match first: eye_bags, not eye
        if line.startswith(start):
            return step + "..."
    return None


@app.command("copy-setup")
def copy_setup(
    check: int = typer.Option(0, "--check", min=0, help="Take only this many pictures of each set after the catalogue (a quick check)."),
) -> None:
    """Picture the parts the picture copier compares against, on your console: the catalogue, the hair facing
    forwards, tied backs, the eyes at each rotation, the eye builder's pictures, the mouths with their lip button
    pressed and the blush in black (about 1,960 pictures, under 4 hours, once; it carries on from where it stopped). Have a new Mii open; it
    never presses + or Add Mii: give the Mii up afterwards."""
    from .copier import capture as C

    menu_map = cfg.load_yaml(cfg.MENU_MAP)
    todo = C.to_do(menu_map)
    if not any(todo.values()):
        typer.secho("Everything the copier needs is pictured already.", fg="green")
        return
    from .copier.data import LABELS

    typer.echo("To take: " + ", ".join(f"{LABELS[k]} ({n})" for k, n in todo.items() if n) + ".")
    typer.echo("Have a new Mii open in the creator (Add a Mii > From scratch) and leave the console alone until it's done.")
    if input("Press Enter to start (or type q to quit): ").strip().lower() == "q":
        raise typer.Exit()
    bot = make_bot()
    try:
        taken = C.capture(bot, menu_map, out=typer.echo, limit=check or None)
    except Exception as exc:
        typer.secho(f"Stopped: {exc}. Run it again to carry on from there.", fg="red", err=True)
        raise typer.Exit(1)
    finally:
        bot.close()
    left = C.to_do(menu_map)
    typer.secho(f"Took {taken} pictures." + (" Everything the copier needs is pictured." if not any(left.values()) else
                " Still to take: " + ", ".join(f"{LABELS[k]} ({n})" for k, n in left.items() if n) + "."), fg="green")
    typer.echo("Nothing is saved: give the Mii up (- then I give up).")


@app.command("copy-picture")
def copy_picture(
    picture: Path = typer.Argument(..., exists=True, help="A picture of a Mii's face (a screenshot from the game or shared online)."),
    landmarks: Optional[Path] = typer.Option(None, exists=True, help="The picture's face landmarks: JSON, a list of [x, y] in picture px (the web app's face reader gives them). Without them the copy starts where a face usually sits."),
    marks: Optional[Path] = typer.Option(None, exists=True, help="The face marked by hand where no reader finds one: a JSON list of three x, y pairs in picture px (the middle of the left eye, of the right eye, the bottom of the chin). Trusted as they are, and used instead of --landmarks."),
    paint: bool = typer.Option(False, "--paint/--no-paint", help="Then paint the picture's face where the parts can't match it (painted faces, hats): about 20 minutes more."),
    keep_renders: bool = typer.Option(False, "--keep-renders", help="Save every candidate's render in the run folder."),
    name: Optional[str] = typer.Option(None, "--name", help="What to call the copy (the app passes the picture's own file name; it uploads under a random one)."),
) -> None:
    """Copy a Mii from a picture alone, by trying parts on the console (about an hour). Stops on the creator; never
    presses + or Add Mii. Needs the parts pictured on your console first (docs/picture-copier-in-the-app.md)."""
    import json

    import numpy as np
    from PIL import Image

    from .copier import data as D

    need = D.missing()
    if need:
        typer.secho("The copier needs pictures of the parts taken on your console first, and these are missing: "
                    + ", ".join(need) + ".", fg="red", err=True)
        raise typer.Exit(2)
    from .copier.console import AppConsole, CopyError
    from .copier.copy import copy_picture as run_copy

    pic = np.asarray(Image.open(picture).convert("RGB"))
    lm = json.loads(landmarks.read_text()) if landmarks else None
    mk = json.loads(marks.read_text()) if marks else None
    if mk is not None and not (isinstance(mk, list) and len(mk) == 3 and all(
            isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in mk)):
        typer.secho("--marks needs three [x, y] points: the left eye, the right eye, the chin.", fg="red", err=True)
        raise typer.Exit(2)
    title = (name or "").strip()[:60] or picture.stem
    slug = re.sub(r"[^a-z0-9._-]+", "-", title.lower()).strip("-.")[:50] or picture.stem
    run_dir = cfg.RUNS / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-picture-{slug}"
    run_dir.mkdir(parents=True, exist_ok=True)
    typer.echo("Have a new Mii open in the creator (Add a Mii > From scratch). It tries parts one by one and keeps")
    typer.echo("whichever looks closest to the picture; leave the console alone until it's done.")
    if input("Press Enter to start (or type q to quit): ").strip().lower() == "q":
        raise typer.Exit()
    bot = make_bot()
    log_file = open(run_dir / "copy.log", "w", encoding="utf-8")
    shown: list[str] = []

    def progress(line: str) -> None:
        """Every line to the run's copy.log; on screen, only which step it's on."""
        log_file.write(line + "\n")
        log_file.flush()
        step = _copy_step(line)
        if step and (not shown or shown[-1] != step):
            shown.append(step)
            typer.echo(step)

    try:
        flags = ["--parts", "--fitted", "--extras"] + (["--paint"] if paint else [])
        con = AppConsole(bot, run_dir / "runs")
        r = run_copy(pic, lm, con, flags=flags, log=progress, out_dir=str(run_dir) if keep_renders else None, marks=mk)
    except CopyError as exc:
        typer.secho(f"Stopped: {exc}.", fg="red", err=True)
        raise typer.Exit(1)
    finally:
        bot.close()
        log_file.close()
    spec = {"schema_version": 1, "name": title, "subject_type": "person", "mode": "caricature",
            "features": {k: {**v, "source": "manual"} for k, v in r["built"].items()}}
    spec_path = cfg.SPECS / f"picture-{slug}.json"
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    spec_path.write_text(json.dumps(spec, indent=1, default=str), encoding="utf-8")
    typer.secho(f"Copied in {r['minutes']:.0f} min. What was entered: {spec_path}", fg="green")
    typer.echo("Check the brows and eyes against the picture: ones half under hair can come out a wrong shape or size.")
    typer.echo("Nothing is saved: compare it with the picture, then press + yourself to go on, or - to give up.")


@app.command()
def icons(
    panel: bool = typer.Option(False, "--panel", help="Also picture the face shapes off the Features panel (the summary's Parts list): face shapes read right 93% of the time instead of 84%. About 15 more minutes."),
) -> None:
    """Picture the creator's option icons from your own console, for reading shared Miis' Features
    screens (about 10 minutes, once). Have a new Mii open; it's safe to discard it afterwards."""
    from . import icons as I

    menu_map = cfg.load_yaml(cfg.MENU_MAP)
    bot = make_bot()
    try:
        total = I.capture(bot, menu_map, out=typer.echo)
        if panel:
            typer.echo("Now the Features panel: on to the summary (it never presses Add Mii).")
            total += I.capture_panel(bot, menu_map, out=typer.echo)
            if I.back_to_creator(bot):
                typer.echo("Back on the creator: press - (I give up) to discard the Mii.")
            else:
                typer.echo("Left past the creator: press B until it shows, then - (I give up) to discard the Mii.")
    finally:
        bot.close()
    typer.echo(f"{total} icons pictured in {I.ICONS}.")


@app.command()
def find(words: str = typer.Argument(..., help="A character's name, say."), limit: int = typer.Option(10, min=1, max=30)) -> None:
    """Search TomodachiShare for Miis other people made. Rebuild one with: tfb shared <number>"""
    from urllib.error import URLError

    from . import shared as S

    try:
        rows = S.search(words, limit)
    except (URLError, OSError, ValueError) as exc:
        typer.secho(f"Couldn't reach TomodachiShare: {exc}", fg="red", err=True)
        raise typer.Exit(1)
    if not rows:
        typer.echo("Nothing found.")
        return
    for m in rows:
        who = (m.get("user") or {}).get("name") or "?"
        kind = "exact" if m["exact"] else "close"
        typer.echo(f"{m['id']:>7}  {kind}  {m.get('likeCount', 0):>5} likes  {m['name']}, by {who}")
    typer.echo("exact = has a file, rebuilt number for number. close = from its picture and uploader's notes.")


@app.command()
def shared(
    source: str = typer.Argument(..., help="A .ltd file, a TomodachiShare link, or a Mii's number on that site."),
    paint: bool = typer.Option(True, "--paint/--no-paint", help="Draw the Mii's face paint too (slower)."),
    plan_only: bool = typer.Option(False, "--plan", help="Write the spec and print the plan; send nothing."),
    speed: float = typer.Option(1.0, help="Speed multiplier for the gaps between inputs (0.5 = slower)."),
    picture: bool = typer.Option(False, "--picture", help="Ignore its file and copy it from its Features picture, as for Miis shared without one (to see how close that gets)."),
    from_category: Optional[str] = typer.Option(None, "--from", help="Carry on a copy that stopped, from this part (the Mii as it was left)."),
    fit: bool = typer.Option(False, "--fit", help="Without a file: go on to the summary and fit sizes and positions to the upload's picture there (about half an hour more)."),
) -> None:
    """Rebuild a Mii someone shared, exactly, on a new Mii in the open creator. Nothing goes on your
    island unless you finish it yourself; it asks before pressing + (I'm done!)."""
    import json
    import re
    from urllib.error import URLError

    from . import shared as S
    from .planner import count_inputs, format_plan, plan
    from .runner import Runner

    tables = S.load_tables()
    info: dict = {}
    path = Path(source)
    try:
        if path.exists():
            if picture:
                typer.secho("--picture needs a TomodachiShare link or a Mii's number: its Features picture comes from there.", fg="red", err=True)
                raise typer.Exit(2)
            data = path.read_bytes()
        else:
            mii_id = S.mii_id_from(source)
            if not mii_id:
                typer.secho(f"{source} isn't a file or a TomodachiShare link.", fg="red", err=True)
                raise typer.Exit(2)
            data, info = S.fetch_shared(mii_id)
            if info.get("allowedCopying") is False:
                typer.secho("Its creator has said this Mii isn't to be copied, so I won't rebuild it.", fg="red", err=True)
                raise typer.Exit(1)
            if data is None or picture:
                _shared_close(mii_id, info, paint, plan_only, speed, fit)
                return
        mii = S.parse_ltd(data)
    except (URLError, OSError, ValueError) as exc:
        typer.secho(f"Couldn't read it: {exc}", fg="red", err=True)
        raise typer.Exit(1)
    name = info.get("name") or mii.name or "Shared Mii"
    palette = cfg.load_yaml(cfg.PALETTE) if cfg.PALETTE.exists() else None
    grid = {e["index"]: e["hex"] for e in ((palette or {}).get("palettes", {}).get("grid", {}).get("entries") or [])}
    conv = S.to_spec(mii.char, tables, palette=grid, name=name)
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "mii"
    cfg.SPECS.mkdir(parents=True, exist_ok=True)
    spec = {"schema_version": 1, "subject_type": "person", **conv.spec, **S.profile_of(mii)}
    if paint:
        fp = S.save_paint(mii, cfg.SPECS / f"shared-{slug}.png")
        if fp:
            spec["face_paint"] = fp
    spec_path = cfg.SPECS / f"shared-{slug}.json"
    spec_path.write_text(json.dumps(spec, indent=1, ensure_ascii=False), encoding="utf-8")
    who = (info.get("user") or {}).get("name") if isinstance(info.get("user"), dict) else None
    typer.echo(f"{name}" + (f", made by {who}" if who else "") + f": spec in {spec_path}")
    for gap in conv.gaps:
        typer.secho(f"  Can't be matched exactly: {gap}", fg="yellow")
    menu_map = cfg.load_yaml(cfg.MENU_MAP)
    if plan_only:
        steps = plan(spec, menu_map, only=[k for k in menu_map["order"] if k in spec["features"] or (k == "face_paint" and spec.get("face_paint"))], palettes=palette)
        typer.echo(format_plan(steps))
        typer.echo(f"{count_inputs(steps)} button inputs.")
        return
    typer.echo("Carrying on from " + from_category.replace("_", " ") + ": have the creator open as it was left."
               if from_category else "Have a new Mii open in the creator (Add a Mii > From scratch).")
    if input("Press Enter to start (or type q to quit): ").strip().lower() == "q":
        raise typer.Exit()
    bot = make_bot(speed=speed)
    try:
        run_dir = cfg.RUNS / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-shared-{slug}"

        def run(steps) -> None:
            result = Runner(bot, steps, menu_map, run_dir=run_dir).run()
            if result.status == "aborted":
                raise typer.Exit(1)

        diffs, fixes = S.enter_and_check(bot, spec, mii.char, tables, menu_map, palette, run, start=from_category)
        total = len(S.relevant_fields(mii.char, tables))
        if diffs == ["unread"]:
            typer.secho("Couldn't read the creator's memory to check it (a different game version?). Compare it by eye.", fg="yellow")
        elif diffs:
            typer.secho(f"{total - len(diffs)} of {total} stored numbers match. Different:", fg="yellow")
            for d in diffs:
                typer.echo(f"  {d}")
        else:
            typer.secho(f"Exact: all {total} stored numbers match the file" + (f" ({fixes} correction(s) made)." if fixes else "."), fg="green")
        if spec.get("face_paint"):
            run(plan(spec, menu_map, only=["face_paint"], palettes=palette))
        typer.echo("The face is done. Next from the file: body, name, gender, birthday and age, voice and personality.")
        typer.echo("It stops on the summary and asks before Add Mii; nothing goes on your island without a typed 'add'.")
        if input("Press Enter to go on (or type q to leave it in the creator): ").strip().lower() != "q":
            from .afterface import AfterFace, AfterFaceError

            bot.click("PLUS")  # I'm done! (the face)
            try:
                AfterFace(bot, menu_map).run(spec)
            except AfterFaceError as exc:
                typer.secho(f"Stopped: {exc}. Finish that screen by hand.", fg="yellow")
            return
    finally:
        bot.close()
    typer.echo("Nothing is saved. Press + yourself to go on and add it, or - to give up.")


@app.command("app")
def app_cmd(
    port: int = typer.Option(8780, help="Local port (this Mac only)."),
    browser: bool = typer.Option(True, "--browser/--no-browser", help="Open it in the browser."),
) -> None:
    """Open Face Builder in one window: make characters, copy shared Miis and run them on the Switch,
    with buttons instead of terminal prompts. It still asks before I'm done! and Add Mii."""
    from .app import serve

    serve(port=port, open_browser=browser)


@app.command("measure-parts")
def measure_parts() -> None:
    """Measure the catalogue's hair pictures for the web app's hair matching."""
    from .partmeasures import OUTPUT, write

    typer.echo(f"{write()} hair sets measured: {OUTPUT}")


@app.command()
def validate(spec_path: Path = typer.Argument(..., exists=True)) -> None:
    """Check a character spec against the schema."""
    from .spec import SpecError, load

    try:
        spec = load(spec_path)
    except SpecError as exc:
        typer.secho(str(exc), fg="red", err=True)
        raise typer.Exit(1)
    typer.secho(f"{spec_path}: valid ({spec['name']}, {spec['subject_type']})", fg="green")


@app.command()
def todo() -> None:
    """List every TODO(calibrate) placeholder."""
    from .todo import find_todos, summarise

    typer.echo(summarise(find_todos()))


@app.command()
def mock(port: int = typer.Option(6000), quiet: bool = typer.Option(False),
         sim: bool = typer.Option(False, "--sim", help="Simulate the Mii creator so run/explore can be tried.")) -> None:
    """Start the fake sys-botbase server (for testing without the console)."""
    sys.path.insert(0, str(cfg.ROOT / "tests"))
    import mock_sysbot  # type: ignore

    mock_sysbot.main(["--port", str(port)] + (["--quiet"] if quiet else []) + (["--sim"] if sim else []))


if __name__ == "__main__":
    app()
