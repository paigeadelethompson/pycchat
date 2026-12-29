from PIL import Image, ImageDraw, ImageFont

from pycchat.assets.store import get_font_path
from pycchat.engine.textlayout import (
    FontInfo,
    FormatInfo,
    FormatRun,
    break_into_lines,
    find_furthest_line_break,
    split_height_plain,
)


def _font(size=14):
    fp = get_font_path()
    assert fp is not None
    return ImageFont.truetype(str(fp), size=size)


def _draw():
    img = Image.new('RGB', (400, 200), 'white')
    return ImageDraw.Draw(img)


def test_break_into_lines_basic_wrap():
    draw = _draw()
    font = _font()
    fi = break_into_lines(draw, font, 80, "hello world this wraps")
    assert fi.nLines >= 2
    assert fi.rgszStarts
    assert len(fi.rgszStarts) == len(fi.rgiLengths) == len(fi.rgiWidths)
    assert fi.iMaxWidth == max(fi.rgiWidths)


def test_break_into_lines_hard_newline_and_empty():
    draw = _draw()
    font = _font()
    fi = break_into_lines(draw, font, 200, "line1\n\nline3")
    assert fi.nLines == 3
    assert fi.rgszStarts[1] == ""


def test_break_into_lines_hard_wrap_long_token():
    draw = _draw()
    font = _font()
    fi = break_into_lines(draw, font, 40, "supercalifragilisticexpialidocious")
    assert fi.nLines >= 2
    assert "".join(fi.rgszStarts).startswith("super")


def test_find_furthest_line_break_prefers_whitespace():
    draw = _draw()
    font = _font()
    text = "hello world again"
    cut = find_furthest_line_break(draw, font, 60, text)
    assert cut > 0
    # should not cut in middle of "hello" if whitespace fits
    assert text[:cut].rstrip() in ("hello", "hello world", "hello world again")


def test_split_height_plain_no_split():
    draw = _draw()
    font = _font()
    fontI = FontInfo(lineHeight=18, continuationWidth=12)
    kept, rest = split_height_plain(draw, font, fontI, "short text", 200, 100)
    assert kept == "short text"
    assert rest is None


def test_split_height_plain_splits_with_ellipsis():
    draw = _draw()
    font = _font()
    line_h = (draw.textbbox((0, 0), 'Ag', font=font)[3] - draw.textbbox((0, 0), 'Ag', font=font)[1]) + 2
    fontI = FontInfo(lineHeight=max(12, line_h), continuationWidth=max(8, draw.textbbox((0,0), '...', font=font)[2]))
    text = "word " * 60
    kept, rest = split_height_plain(draw, font, fontI, text.strip(), 120, line_h * 2)
    assert rest is not None
    assert kept.endswith("...")
    assert rest.startswith("...")
    norm = (kept + " " + rest).replace("...", " ").split()
    assert norm[:3] == ["word", "word", "word"]


def test_format_structures():
    run = FormatRun(offset=3, format=7)
    fi = FormatInfo(formatting=[run], url_start="http://example.com")
    assert fi.formatting[0].offset == 3
    assert fi.url_start.startswith("http")
