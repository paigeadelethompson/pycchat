"""Text layout helpers ported (plain-text subset) from Comic Chat balloon.cpp.

Original uses GDI (CFont/GetTextExtent) and CDWordArray formatting runs.
This port keeps the same structure/semantics for plain text and uses Pillow
font metrics.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

BORDERFUDGE = 0
MAXLINES = 200


@dataclass
class FontInfo:
    lineHeight: int = 18
    topOffset: int = 0
    baseAdd: int = 0
    continuationWidth: int = 12


@dataclass
class FormatRun:
    # Mirrors CDWordArray element: HIWORD offset, LOWORD format flags.
    offset: int = 0
    format: int = 0


@dataclass
class FormatInfo:
    nLines: int = 0
    rgszStarts: List[str] = field(default_factory=list)
    rgiLengths: List[int] = field(default_factory=list)
    rgiWidths: List[int] = field(default_factory=list)
    rgiLeftX: List[int] = field(default_factory=list)
    iMaxWidth: int = 0
    bbox_left: int = 0
    bbox_top: int = 0
    bbox_right: int = 0
    bbox_bottom: int = 0
    # formatting/URL metadata (plain-text subset uses empty defaults)
    formatting: List[FormatRun] = field(default_factory=list)
    url_start: Optional[str] = None


def _text_width(canvas, text: str, font) -> int:
    if not text:
        return 0
    # Canvas interface: canvas.textbbox(xy, text, font=font)
    # Legacy PIL draw: draw.textbbox(xy, text, font=font)
    try:
        bbox = canvas.textbbox((0, 0), text, font=font)
    except TypeError:
        bbox = canvas.textbbox((0, 0), text, font)
    return max(0, bbox[2] - bbox[0])


def break_into_lines(draw, font, max_width: int, text: str) -> FormatInfo:
    """Plain-text subset of ::BreakIntoLines."""
    fi = FormatInfo()
    if text is None:
        text = ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Preserve explicit newlines as hard breaks
    paragraphs = text.split("\n")
    max_width = max(1, int(max_width))
    for para in paragraphs:
        if para == "":
            fi.rgszStarts.append("")
            fi.rgiLengths.append(0)
            fi.rgiWidths.append(0)
            continue
        words = []
        # split but keep spaces as separators; simple word scan
        i = 0
        n = len(para)
        while i < n:
            # consume whitespace
            j = i
            while j < n and para[j].isspace():
                j += 1
            # consume non-whitespace
            k = j
            while k < n and not para[k].isspace():
                k += 1
            if j == n:
                break
            words.append(para[j:k])
            i = k
        if not words:
            fi.rgszStarts.append("")
            fi.rgiLengths.append(0)
            fi.rgiWidths.append(0)
            continue
        cur = words[0]
        for w in words[1:]:
            trial = cur + " " + w
            if _text_width(draw, trial, font) <= max_width:
                cur = trial
            else:
                fi.rgszStarts.append(cur)
                fi.rgiLengths.append(len(cur))
                fi.rgiWidths.append(_text_width(draw, cur, font))
                cur = w
        # hard-wrap overlong single token/line
        while cur:
            wcur = _text_width(draw, cur, font)
            if wcur <= max_width or len(cur) <= 1:
                fi.rgszStarts.append(cur)
                fi.rgiLengths.append(len(cur))
                fi.rgiWidths.append(wcur)
                break
            # find cut
            cut = len(cur) - 1
            while cut > 1 and _text_width(draw, cur[:cut], font) > max_width:
                cut -= 1
            fi.rgszStarts.append(cur[:cut])
            fi.rgiLengths.append(cut)
            fi.rgiWidths.append(_text_width(draw, cur[:cut], font))
            cur = cur[cut:].lstrip()
            if not cur:
                break
    if not fi.rgszStarts:
        fi.rgszStarts = [""]
        fi.rgiLengths = [0]
        fi.rgiWidths = [0]
    fi.nLines = len(fi.rgszStarts)
    fi.iMaxWidth = max(fi.rgiWidths) if fi.rgiWidths else 0
    return fi


def find_furthest_line_break(draw, font, max_width: int, text: str) -> int:
    """Plain-text approximation of FindFurthestLineBreak.
    Returns index (chars) where remainder should start.
    """
    if not text:
        return 0
    max_width = max(1, int(max_width))
    # prefer breaking at whitespace boundary that fits
    cut = 0
    last_space = None
    for i in range(1, len(text) + 1):
        ch = text[i - 1]
        if ch.isspace():
            last_space = i
        if _text_width(draw, text[:i], font) > max_width:
            # break at previous whitespace if possible
            if last_space is not None and last_space > 0:
                return last_space
            return max(1, i - 1)
        cut = i
    return cut


def split_height_plain(draw, font, fontI: FontInfo, text: str, desired_width: int, iHeight: int, border_fudge: int = BORDERFUDGE) -> Tuple[str, Optional[str]]:
    """Plain-text subset of CLabel/CBalloon::SplitHeight.

    Returns (kept_text_with_ellipsis_or_original, rest_text_with_ellipsis_or_None).
    """
    text = text or ""
    fi = break_into_lines(draw, font, desired_width, text)
    iMaxLines = max(1, (int(iHeight) - border_fudge) // max(1, fontI.lineHeight))
    if fi.nLines <= iMaxLines:
        return text, None

    # Build prefix from lines that fit, then trim last fitting line by continuation width.
    # Approximate original: use FindFurthestLineBreak on the line at iMaxLines-1.
    kept_lines = fi.rgszStarts[:max(0, iMaxLines - 1)]
    line_idx = max(0, iMaxLines - 1)
    line_text = fi.rgszStarts[line_idx] if line_idx < len(fi.rgszStarts) else ""
    # Compute remaining text start in original by reconstructing from line starts.
    # Since break_into_lines loses exact original spacing, reconstruct best-effort.
    # Rebuild a linearized original for splitting.
    linear = " ".join(" ".join(p.split()) for p in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    # Find where this line begins in linear
    pos = 0
    for l in fi.rgszStarts[:line_idx]:
        # skip this line text
        idx = linear.find(l, pos)
        if idx >= 0:
            pos = idx + len(l)
            while pos < len(linear) and linear[pos].isspace():
                pos += 1
        else:
            pos = min(len(linear), pos + len(l))
    cont_width = getattr(fontI, 'continuationWidth', 12)
    break_at = find_furthest_line_break(draw, font, max(1, desired_width - cont_width), linear[pos:])
    split_pos = min(len(linear), pos + break_at)
    first = linear[:split_pos].rstrip()
    rest = linear[split_pos:].lstrip()
    if not rest:
        return text, None
    if not first.endswith("..."):
        first = first + "..."
    if not rest.startswith("..."):
        rest = "..." + rest
    return first, rest
