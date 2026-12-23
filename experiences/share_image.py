"""Draws the picture shown when someone shares a story: its title and who wrote it.

The letters come from GNU Unifont, a pixel font for nearly every language. Each one is a few
numbers in a text file, so Python can draw them without an image library.
"""

import gzip
import struct
import unicodedata
import zlib
from functools import lru_cache
from pathlib import Path

FONT = Path(__file__).parent / "font" / "unifont_all-18.0.02.hex.gz"
FONT_HEIGHT = 16
NARROW = 32  # A letter 8 pixels wide has 32 hex digits. Wide ones, like Chinese, have 64.

# Every pixel is drawn twice as big, so the picture is 1200 by 630.
WIDTH, HEIGHT, PIXEL = 600, 315, 2
BACKGROUND, LINE, DIM, TEXT, ACCENT = range(5)
COLORS = bytes.fromhex("1c1712 4a3f33 9a8b75 e8dcc8 e0a040")

EDGE, LEFT = 24, 52
# Letter size, letters in a line, height of a line, most lines. A short title gets big letters.
TITLE_SIZES = [(3, 20, 52, 3), (2, 31, 35, 5)]
AUTHOR_CELLS = 61
MORE, UNKNOWN = "…", "\ufffd"


def can_draw(text):
    """No right-to-left scripts and no marks that join letters: here they'd come out wrong."""
    return not any(
        unicodedata.bidirectional(char) in {"R", "AL"}
        or unicodedata.category(char) in {"Mn", "Mc", "Me", "Cf"}
        for char in unicodedata.normalize("NFC", text)
    )


def read_glyphs(text):
    # The font writes a character's number with four digits, and rarer ones with six.
    wanted = {digits % ord(char) for char in text for digits in (b"%04X", b"%06X")}
    with gzip.open(FONT) as lines:
        found = (line.rstrip().split(b":") for line in lines if line.split(b":")[0] in wanted)
        return {chr(int(code, 16)): bits.decode() for code, bits in found}


def shorten(lines, most):
    if len(lines) <= most:
        return lines
    return [*lines[: most - 1], lines[most - 1][:-1] + MORE]


class Canvas:
    def __init__(self, text):
        self.rows = [bytearray([BACKGROUND]) * WIDTH for _ in range(HEIGHT)]
        self.glyphs = read_glyphs(text + UNKNOWN)

    def glyph(self, char):
        return self.glyphs.get(char, self.glyphs[UNKNOWN])

    def cells(self, text):
        """How wide the text is, counted in narrow letters."""
        return sum(len(self.glyph(char)) // NARROW for char in text)

    def box(self, left, top, width, height, color):
        for row in self.rows[top : top + height]:
            row[left : left + width] = bytes([color]) * width

    def write(self, text, left, top, color, size=1):
        for char in text:
            bits = self.glyph(char)
            width = len(bits) * 4 // FONT_HEIGHT
            shape = f"{int(bits, 16):0{width * FONT_HEIGHT}b}"
            for place, filled in enumerate(shape):
                if filled == "1":
                    down, right = divmod(place, width)
                    self.box(left + right * size, top + down * size, size, size, color)
            left += width * size

    def wrap(self, text, limit):
        lines, line = [], ""
        for word in text.split():
            rest = word
            while rest:
                joined = f"{line} {rest}".strip()
                if self.cells(joined) <= limit:
                    line, rest = joined, ""
                elif line:
                    lines.append(line)
                    line = ""
                else:  # One word longer than a line, or a script without spaces.
                    fits = len(rest)
                    while self.cells(rest[:fits]) > limit:
                        fits -= 1
                    lines.append(rest[:fits])
                    rest = rest[fits:]
        return [*lines, line] if line else lines

    def fit_title(self, title):
        for size, limit, height, most in TITLE_SIZES:
            lines = self.wrap(title, limit)
            if len(lines) <= most:
                return size, height, lines
        return size, height, shorten(lines, most)

    def png(self):
        def chunk(kind, data):
            checksum = zlib.crc32(kind + data)
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

        # Eight bits a pixel, each the number of a color.
        header = struct.pack(">IIBBBBB", WIDTH * PIXEL, HEIGHT * PIXEL, 8, 3, 0, 0, 0)
        pixels = b"".join(
            (b"\0" + bytes(color for color in row for _ in range(PIXEL))) * PIXEL
            for row in self.rows
        )
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"PLTE", COLORS)
            + chunk(b"IDAT", zlib.compress(pixels, 9))
            + chunk(b"IEND", b"")
        )


@lru_cache(maxsize=256)
def draw(title, author):
    """The picture as a PNG. Kept in memory, because one shared link is fetched many times."""
    name, button, address = "mettakin", "me too", "mettakin.com"
    title = unicodedata.normalize("NFC", title)
    author = unicodedata.normalize("NFC", author)
    canvas = Canvas(title + author + name + button + address + MORE)

    frame_width, frame_height = WIDTH - 2 * EDGE, HEIGHT - 2 * EDGE
    canvas.box(EDGE, EDGE, frame_width, frame_height, LINE)
    canvas.box(EDGE + 1, EDGE + 1, frame_width - 2, frame_height - 2, BACKGROUND)
    canvas.box(38, EDGE, 8 * len(name) + 14, 1, BACKGROUND)
    canvas.write(name, 45, EDGE - 8, ACCENT)

    top = 48
    size, height, lines = canvas.fit_title(title)
    for line in lines:
        canvas.write(line, LEFT, top, TEXT, size)
        top += height
    canvas.write(*shorten(canvas.wrap(author, AUTHOR_CELLS), 1), LEFT, top + 5, DIM)

    bottom = HEIGHT - EDGE - 34
    canvas.box(LEFT, bottom - 4, 8 * len(button) + 18, 24, ACCENT)
    canvas.write(button, LEFT + 9, bottom, BACKGROUND)
    canvas.write(address, WIDTH - LEFT - 8 * len(address), bottom, ACCENT)
    return canvas.png()
