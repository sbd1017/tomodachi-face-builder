"""Picture the parts walks back from the summary to the creator itself, with B only (2 December)."""
from PIL import Image

from tfb import icons as I
from tfb.fit import creator


def screen(on_creator: bool) -> Image.Image:
    im = Image.new("RGB", (1280, 720), (255, 255, 255))
    if on_creator:
        im.putpixel((4, 300), (255, 200, 0))  # the creator's yellow bar
        im.putpixel((975, 31), (240, 130, 40))  # its orange I give up
    return im


class Bot:
    def __init__(self, screens_back: int):
        self.left, self.pressed = screens_back, []

    def screenshot(self):
        return screen(self.left <= 0)

    def click(self, button):
        self.pressed.append(button)
        self.left -= 1

    def pause(self, s):
        pass


def test_the_test_screens_read_as_meant():
    assert creator(screen(True)) and not creator(screen(False))


def test_walks_back_with_b_only():
    bot = Bot(8)  # the summary is eight screens past the creator
    assert I.back_to_creator(bot)
    assert bot.pressed == ["B"] * 8


def test_gives_up_rather_than_pressing_on():
    bot = Bot(40)
    assert not I.back_to_creator(bot, tries=14)
    assert bot.pressed == ["B"] * 14
