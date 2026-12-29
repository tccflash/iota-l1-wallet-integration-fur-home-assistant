"""Draw the QR code with its captions."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import segno

_FONT = Path(__file__).parent / "fonts" / "archivo.ttf"
_SCALE = 20  # pixels per module
_BORDER = 4 * _SCALE  # the empty margin scanners need
_NAME_SIZES = range(84, 39, -4)
_NETWORK_SIZE = 56


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(_FONT, size, layout_engine=ImageFont.Layout.BASIC)


def can_draw(text: str) -> bool:
    """Return whether the font has all characters, which excludes emojis."""
    font = _font(40)
    missing = bytes(font.getmask("\U0010ffff"))
    return all(
        char == " " or (char.isprintable() and bytes(font.getmask(char)) != missing)
        for char in text
    )


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str] | None:
    """Return the lines, or None if a word is too long for one."""
    lines: list[str] = []
    for word in text.split():
        if font.getlength(word) > width:
            return None
        if lines and font.getlength(f"{lines[-1]} {word}") <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def _fit(text: str, width: int) -> tuple[list[str], ImageFont.FreeTypeFont]:
    """Choose the largest size at which the text needs at most two lines."""
    for size in _NAME_SIZES:
        font = _font(size)
        lines = _wrap(text, font, width)
        if lines is not None and len(lines) <= 2:
            return lines, font
    # One very long word: split it anywhere.
    lines = [""]
    for char in text:
        if font.getlength(lines[-1] + char) > width:
            lines.append("")
        lines[-1] += char
    return [line.strip() for line in lines], font


def draw(content: str, name: str, network: str) -> bytes:
    """Return a PNG: the name if there is one, the QR code and the network."""
    png = BytesIO()
    segno.make(content, error="m", micro=False).save(
        png, kind="png", scale=_SCALE, border=_BORDER // _SCALE
    )
    code = Image.open(png).convert("L")
    center = code.width // 2
    lines, name_font = _fit(name, code.width - _BORDER) if name else ([], _font(40))
    line_height = round(name_font.size * 1.15)
    # The code brings its own margin, so the captions never get too close to it.
    top = _BORDER // 2 + len(lines) * line_height if lines else 0

    picture = Image.new("L", (code.width, top + code.height + _NETWORK_SIZE), 255)
    picture.paste(code, (0, top))
    pen = ImageDraw.Draw(picture)
    for index, line in enumerate(lines):
        y = _BORDER // 2 + index * line_height
        pen.text((center, y), line, fill=0, font=name_font, anchor="ma")
    pen.text(
        (center, picture.height - _BORDER // 2),
        network,
        fill=0,
        font=_font(_NETWORK_SIZE),
        anchor="ms",
    )
    result = BytesIO()
    picture.save(result, "PNG", optimize=True)
    return result.getvalue()
