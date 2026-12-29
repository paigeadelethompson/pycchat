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


def test_break_into_lines_hard_newline():
    draw = _draw()
    font = _font()
    fi = break_into_lines(draw, font, 200, "line1\nline2")
    assert fi.nLines == 2
    assert fi.rgszStarts[0] == "line1"
    assert fi.rgszStarts[1] == "line2"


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

from pycchat.engine.textlayout import (
    GetNextEnd,
    GetNextStart,
    UpcomingReturn,
    ForceLineBreak,
    GetFormattedTextExtent,
    select_font_for_format,
    wBold,
    wLink,
)


def test_get_next_start_end_upcoming_return_original_semantics():
    # Original GetNextStart skips whitespace.
    assert GetNextStart("  hello world") == "hello world"
    # Original GetNextEnd skips initial whitespace then token chars.
    assert GetNextEnd("  hello world") == " world"
    assert GetNextEnd("hello") == ""
    # UpcomingReturn scans whitespace and returns True only when \n is encountered.
    assert UpcomingReturn("   \nfoo") is True
    assert UpcomingReturn("   foo") is False
    assert UpcomingReturn("\n") is True


def test_force_line_break_returns_progress():
    draw = _draw()
    font = _font()
    # Force break on a long token that doesn't fit.
    n, w, h = ForceLineBreak(draw, "supercalifragilisticexpialidocious", None, 30, font)
    assert n > 0
    assert w >= 0
    assert h > 0
    assert n < len("supercalifragilisticexpialidocious")


def test_break_into_lines_with_formatting_offsets_runs():
    draw = _draw()
    font = _font()
    # Formatting runs should be accepted and preserved in FormatInfo.
    runs = [FormatRun(offset=0, format=0), FormatRun(offset=6, format=wLink)]
    fi = break_into_lines(draw, font, 200, "hello world", prgdwFormatting=runs)
    assert fi.nLines >= 1
    assert fi.formatting
    assert any(r.format == wLink for r in fi.formatting)


def test_get_formatted_text_extent_run_walk_basic():
    draw = _draw()
    font = _font()
    text = "hello world"
    plain_w, plain_h = GetFormattedTextExtent(draw, text, len(text), None, font)
    fmt_w, fmt_h = GetFormattedTextExtent(draw, text, len(text), [FormatRun(0, 0), FormatRun(6, wLink)], font)
    # With same font backend, widths should be close; run-walk must still measure full string.
    assert plain_w > 0
    assert fmt_w > 0
    assert abs(fmt_w - plain_w) <= max(2, plain_w // 5)
    assert plain_h > 0 and fmt_h > 0


def test_select_font_for_format_bold_uses_bold_font():
    # Uses bundled bold TTF when wBold is set.
    from pycchat.render.canvas import PILCanvas
    canvas = PILCanvas.create(10, 10)
    base = canvas.load_font(str(get_font_path()), size=14)
    bold = select_font_for_format(base, wBold, canvas=canvas)
    # Either a different font object/path is returned, or (at minimum) not the same as base when bold exists.
    assert bold is not base

from pycchat.engine.textlayout import draw_formatted_text


def test_draw_formatted_text_returns_link_hits():
    from pycchat.render.canvas import PILCanvas
    canvas = PILCanvas.create(200, 60)
    font = canvas.load_font(str(get_font_path()), size=14)
    runs = [FormatRun(offset=0, format=0), FormatRun(offset=6, format=wLink)]
    hits = draw_formatted_text(canvas, 10, 10, "hello world", runs, font)
    assert isinstance(hits, list)
    assert len(hits) >= 1
    assert hits[0]["start"] == 6
    assert hits[0]["end"] == 11
