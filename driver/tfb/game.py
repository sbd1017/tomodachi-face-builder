"""Before driving anything: is it the game, and the build and language the menu map was made on?

Menus, screen checks and the keyboard were all mapped on one console. A game update can move things,
and another system language changes the keyboard layout (German has Z and Y swapped, French is AZERTY)
and the game's words. Screens are still checked before each step, so a mismatch is asked about, not
refused; names are then left for you to type.
"""
from __future__ import annotations

from typing import Callable

# nn::settings::Language, as getSystemLanguage reports it.
LANGUAGES = {
    0: "Japanese", 1: "American English", 2: "French", 3: "German", 4: "Italian", 5: "Spanish",
    6: "Chinese", 7: "Korean", 8: "Dutch", 9: "Portuguese", 10: "Russian", 11: "Taiwanese",
    12: "British English", 13: "Canadian French", 14: "Latin American Spanish",
    15: "Simplified Chinese", 16: "Traditional Chinese", 17: "Brazilian Portuguese",
}


class WrongGame(Exception):
    pass


def language_name(code: str) -> str:
    try:
        return LANGUAGES.get(int(code), f"language {code}")
    except ValueError:
        return f"language {code!r}"


def check(bot, mapped: dict, *, ask: Callable[[str], str] | None = None, out: Callable[[str], None] = print) -> None:
    """Raises WrongGame if the game isn't running or you decline to go on. Sets bot.keyboard_known."""
    if not mapped or bot.dry_run:
        return
    title = bot.send("getTitleID", expect_reply=True).strip().upper()
    if title != str(mapped["title_id"]).upper():
        raise WrongGame("Tomodachi Life: Living the Dream isn't running on the Switch"
                        + (f" (it reports {title})" if title else "") + ". Start it, then run this again.")
    worries = []
    build = bot.send("getBuildID", expect_reply=True).strip().lower()
    if build not in [str(b).lower() for b in mapped.get("builds", [])]:
        worries.append(f"Your game's build ({build}) isn't the one this was mapped on, so an update may have "
                       "moved some menus. Every screen is checked before it's used, and it stops if one looks wrong.")
    lang = bot.send("getSystemLanguage", expect_reply=True).strip()
    known = [str(x) for x in mapped.get("languages", [])]
    if lang not in known:
        bot.keyboard_known = False
        worries.append(f"Your Switch is set to {language_name(lang)}; this was mapped in "
                       f"{', '.join(language_name(x) for x in known)}. Screens are checked as it goes, but the "
                       "keyboard may be laid out differently, so it will ask you to type names yourself.")
    if worries:
        for w in worries:
            out(w)
        if (ask or input)("Type 'go' to carry on anyway, or anything else to stop: ").strip().lower() != "go":
            raise WrongGame("Stopped before pressing anything.")
