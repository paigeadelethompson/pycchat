"""Text layout ported from Comic Chat balloon.cpp (plain-text + formatting structure).

This keeps the original algorithmic structure (GetNextEnd/Start, BreakIntoLines,
FindFurthestLineBreak, ForceLineBreak, SplitHeight, formatting offsets/URLs).
Measurement is provided by the canvas/font backend (PIL/FreeType) instead of
Win32 GDI HDC, but the layout logic follows the original source.

GDI-SPECIFIC (original):
- Uses Win32 CDC/HDC + CFont/CFontInfo metrics (GetTextExtent/GetTextExtentEx,
  ExtTextOut/TextOut, LOGFONT/TEXTMETRIC-driven line heights/ascent/descent).
- Formatted runs come from CDWordArray (HIWORD offset, LOWORD format flags) and
  are measured/drawn via GetFormattedTextExtent/DrawFormattedText.
- Intl/DBCS path uses GetMime()/FindSubStringForINTLThatFits and charset/font
  switching (FixedPitch/Symbol, FAREAST_TOPOFFSET etc.).
- This port keeps the same algorithm/data shapes, but measurement/drawing is done
  through the canvas backend (Pillow/FreeType), not GDI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

BORDERFUDGE = 0
MAXLINES = 200
MAX_URL_INTEXT = 64

szContinuationStr1 = "..."
szContinuationStr2 = "..."

# format flags (subset; original uses wLink etc.)
wLink = 0x0001


# GDI-SPECIFIC: original measured text via CDC::GetTextExtent/GetTextExtentEx on an HDC.
# Here we use canvas.textbbox() (Pillow/FreeType) as the measurement backend.
def _text_width(canvas, text: str, font) -> int:
    if not text:
        return 0
    try:
        bbox = canvas.textbbox((0, 0), text, font=font)
    except TypeError:
        bbox = canvas.textbbox((0, 0), text, font)
    return max(0, bbox[2] - bbox[0])


def _text_height(canvas, text: str, font) -> int:
    if not text:
        text = " "
    try:
        bbox = canvas.textbbox((0, 0), text, font=font)
    except TypeError:
        bbox = canvas.textbbox((0, 0), text, font)
    return max(0, bbox[3] - bbox[1])


# GDI-SPECIFIC: original GetTextExtent/CDC::GetTextExtent (HDC+HFONT selected).
def GetTextExtent(canvas, text: str, n: int, font) -> Tuple[int, int]:
    # Original uses CDC::GetTextExtent / GetFormattedTextExtent.
    s = text[:max(0, n)]
    return _text_width(canvas, s, font), _text_height(canvas, s or " ", font)


def bSizorPresent(prgdwFormatting: Optional[List[FormatRun]]) -> bool:
    # Original checked for format flags that affect extent (bold/italic/underline/fixed/symbol/bg/fg etc.).
    if not prgdwFormatting:
        return False
    for r in prgdwFormatting:
        if (r.format & 0xFFFF) != 0:
            return True
    return False


# GDI-SPECIFIC: original GetFormattedTextExtent (format.cpp) walked CDWordArray runs,
# selected fonts per run, summed widths and took max height. This keeps the same
# run-walk structure; font face/style switching is limited by backend font support.
def GetFormattedTextExtent(canvas, text: str, n: int, prgdwFormatting, font) -> Tuple[int, int]:
    s = (text or "")[:max(0, n)]
    if not s:
        return 0, _text_height(canvas, " ", font)
    if not bSizorPresent(prgdwFormatting):
        return GetTextExtent(canvas, text, n, font)

    # normalize formatting runs (local, to avoid forward-ref issues)
    runs = [FormatRun(int(r.offset), int(r.format)) for r in (prgdwFormatting or [])]
    runs.sort(key=lambda r: r.offset)
    if not runs or runs[0].offset != 0:
        runs.insert(0, FormatRun(0, 0))
    dedup = []
    for r in runs:
        if dedup and dedup[-1].offset == r.offset:
            dedup[-1] = r
        else:
            dedup.append(r)
    runs = dedup
    # Walk runs like original: for each run, measure chunk up to next offset.
    total_w = 0
    max_h = 0
    wMaxLen = len(s)
    wCurLen = 0
    # original starts with old font/logfont state; we only have one font object.
    for i in range(len(runs)):
        wOffset = int(runs[i].offset)
        wNextLen = wOffset if wOffset <= wMaxLen else wMaxLen
        seg_font = select_font_for_format(font, runs[i].format if i < len(runs) else 0, canvas=canvas)
        if wNextLen > wCurLen:
            chunk = s[wCurLen:wNextLen]
            cw, ch = GetTextExtent(canvas, chunk, len(chunk), seg_font)
            if cw:
                total_w += cw
                if ch > max_h:
                    max_h = ch
        wCurLen = wOffset
        if wOffset >= wMaxLen:
            break
        # font/style changes would be applied here (bold/italic/underline/fixed/symbol/background transparency)
        # Backend currently uses a single font object; structure preserved.
    if wMaxLen > wCurLen:
        seg_font = select_font_for_format(font, runs[-1].format if runs else 0, canvas=canvas)
        chunk = s[wCurLen:wMaxLen]
        cw, ch = GetTextExtent(canvas, chunk, len(chunk), seg_font)
        total_w += cw
        if ch > max_h:
            max_h = ch
    if max_h <= 0:
        max_h = _text_height(canvas, " ", font)
    return total_w, max_h


# GDI-SPECIFIC: original CFontInfo held CFont*, default text color, leading/base/top offsets,
# continuation width, etc., derived from GDI font metrics (TEXTMETRIC/LOGFONT).
@dataclass
class FontInfo:
    lineHeight: int = 18
    topOffset: int = 0
    baseAdd: int = 0
    continuationWidth: int = 12


# GDI-SPECIFIC: original CDWordArray element packed (HIWORD offset, LOWORD format flags).
# Used for bold/italic/color/link formatting and URL hit-testing.
@dataclass
class FormatRun:
    # Mirrors CDWordArray element: HIWORD offset, LOWORD format flags.
    offset: int = 0
    format: int = 0

    @staticmethod
    def from_dword(dw: int) -> "FormatRun":
        return FormatRun(offset=(dw >> 16) & 0xFFFF, format=dw & 0xFFFF)

    def to_dword(self) -> int:
        return ((int(self.offset) & 0xFFFF) << 16) | (int(self.format) & 0xFFFF)


@dataclass
class FormatInfo:
    nLines: int = 0
    rgszStarts: List[str] = field(default_factory=list)
    rgiLengths: List[int] = field(default_factory=list)
    rgiWidths: List[int] = field(default_factory=list)
    rgiLeftX: List[int] = field(default_factory=list)
    rgiStartOffsets: List[int] = field(default_factory=list)  # offsets into normalized source text
    iMaxWidth: int = 0
    bbox_left: int = 0
    bbox_top: int = 0
    bbox_right: int = 0
    bbox_bottom: int = 0
    formatting: List[FormatRun] = field(default_factory=list)
    url_start: Optional[str] = None
    url_hits: List[dict] = field(default_factory=list)  # drawn URL hit-test rects (backend coords)


def UpcomingReturn(szString: str) -> bool:
    # Original: scan whitespace; return TRUE if '\n' encountered.
    i = 0
    n = len(szString)
    while i < n and szString[i].isspace():
        if szString[i] == '\n':
            return True
        i += 1
    return False


def GetNextEnd(szString: str) -> str:
    """Original: skip initial whitespace, then skip non-whitespace; return suffix."""
    i = 0
    n = len(szString)
    while i < n and szString[i].isspace():
        i += 1
    while i < n and (not szString[i].isspace()):
        i += 1
    return szString[i:]


def GetNextStart(szString: str) -> str:
    """Original: return first non-whitespace char (or end)."""
    i = 0
    n = len(szString)
    while i < n and szString[i].isspace():
        i += 1
    return szString[i:]


def PullFormattingOffsets(prgdwFormatting: Optional[List[FormatRun]], delta: int) -> Optional[List[FormatRun]]:
    if not prgdwFormatting:
        return None
    out = []
    for r in prgdwFormatting:
        off = r.offset - delta
        if off >= 0:
            out.append(FormatRun(offset=off, format=r.format))
    return out or None


def PushFormattingOffsets(prgdwFormatting: Optional[List[FormatRun]], delta: int) -> None:
    if not prgdwFormatting:
        return
    for r in prgdwFormatting:
        r.offset += delta


def FreeAndNullFormatting(prgdwFormatting):
    return None


def CutFormattingArray(prgdwFormatting: Optional[List[FormatRun]], nToCopy: int) -> Optional[List[FormatRun]]:
    if not prgdwFormatting:
        return None
    out = [FormatRun(r.offset, r.format) for r in prgdwFormatting if r.offset < nToCopy]
    return out or None


def InsertFormat(prgdwFormatting: Optional[List[FormatRun]], at_start: bool, fmt: int, offset: int) -> List[FormatRun]:
    out = list(prgdwFormatting or [])
    run = FormatRun(offset=offset, format=fmt)
    if at_start:
        out.insert(0, run)
    else:
        out.append(run)
    return out


# GDI-SPECIFIC: original ForceLineBreak used GDI extents to break a non-fitting token
# (no hyphen) against the HDC-selected font.
def ForceLineBreak(canvas, szString: str, prgdwFormatting, iMaxWidth: int, font) -> Tuple[int, int, int]:
    """Original ForceLineBreak: linear scan, return (iLength, iWidth, iHeight)."""
    iWidth = 0
    iHeight = 0
    iLength = 0
    n = len(szString)
    while True:
        iLastCharWidth = 1
        iLength += iLastCharWidth
        if iLength > n:
            # ran past end; keep last fitting
            return max(0, iLength - iLastCharWidth), iWidth, iHeight
        size_w, size_h = GetFormattedTextExtent(canvas, szString, iLength, prgdwFormatting, font)
        if iLength < n and (size_w <= iMaxWidth):
            iWidth = size_w
            if size_h > iHeight:
                iHeight = size_h
        else:
            # last one was OK (or doesn't fit)
            iLength -= iLastCharWidth
            return iLength, iWidth, iHeight


# GDI-SPECIFIC: original used CDC::GetTextExtent/GetFormattedTextExtent and GDI word boundaries.
def FindFurthestLineBreak(canvas, iMaxWidth: int, szString: str, prgdwFormatting, font) -> Tuple[str, int, int]:
    """Port of FindFurthestLineBreak (non-Intl path). Returns (szEndSuffix, iWidth, iHeight)."""
    szLineEnd = szString
    szLastEnd = szString
    iWidth = 0
    iHeight = 0
    while True:
        szLastEnd = szLineEnd
        szLineEnd = GetNextEnd(szLineEnd)
        iThisLength = len(szString) - len(szLineEnd)
        iWidth, iHeight = GetFormattedTextExtent(canvas, szString, iThisLength, prgdwFormatting, font)
        if iWidth <= iMaxWidth:
            if szLineEnd == "":
                return szLineEnd, iWidth, iHeight
            if UpcomingReturn(szLineEnd):
                return szLineEnd, iWidth, iHeight
        else:
            if szLastEnd == szString:
                iLength, iWidth, iHeight = ForceLineBreak(canvas, szString, prgdwFormatting, iMaxWidth, font)
                szLastEnd = szString[iLength:]
            return szLastEnd, iWidth, iHeight


# GDI-SPECIFIC (Intl/DBCS): original called FindSubStringForINTLThatFits() with HDC,
# MIME/charset info, fixed-pitch/symbol font names, and formatting runs.
# This port keeps the call shape but does not implement the Win32 MIME/DBCS helper.
def FindFurthestLineBreakIntl(canvas, iMaxWidth: int, szString: str, prgdwFormatting, font) -> Tuple[str, int, int, int]:
    # Original uses Win32/Mime intl helper. We don't have DBCS/Mime engine;
    # use the same break result as non-intl but keep the signature/structure.
    end, w, h = FindFurthestLineBreak(canvas, iMaxWidth, szString, prgdwFormatting, font)
    iLength = len(szString) - len(end)
    return end, iLength, w, h


# GDI-SPECIFIC: original BreakIntoLines used CDC/GetFormattedTextExtent, CDWordArray
# formatting offsets, and Intl path (GetMime) behavior.
def break_into_lines(canvas, font, max_width: int, text: str, prgdwFormatting: Optional[List[FormatRun]] = None) -> FormatInfo:
    """Port of BreakIntoLines (balloon.cpp). Plain-text measurement backend."""
    fi = FormatInfo()
    fi.formatting = list(prgdwFormatting or [])
    if text is None:
        text = ""
    # Keep \n semantics; normalize CRLF/CR to \n like text control input.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    max_width = max(1, int(max_width))

    nLines = 0
    iThisLength = 0
    iLastLength = 0
    iLastWidth = 0
    iLastHeight = 0
    szString = text
    szLineEnd = szString
    szStart = text

    while True:
        szLineEnd = GetNextEnd(szLineEnd)
        iLastLength = iThisLength
        iThisLength = len(szString) - len(szLineEnd)
        prgdwPulledFormatting = PullFormattingOffsets(prgdwFormatting, len(szStart) - len(szString))
        size_w, size_h = GetFormattedTextExtent(canvas, szString, iThisLength, prgdwPulledFormatting, font)
        bFoundReturn = UpcomingReturn(szLineEnd)
        if size_w <= max_width and not bFoundReturn:
            if szLineEnd == "":
                # ran over end
                line_off = len(szStart) - len(szString)
                fi.rgszStarts.append(szString)
                fi.rgiLengths.append(iThisLength)
                fi.rgiWidths.append(size_w)
                fi.rgiStartOffsets.append(line_off)
                nLines += 1
                break
            iLastWidth = size_w
            iLastHeight = size_h
            continue  # it fits -- try to fit more
        else:
            # doesn't fit
            if iLastLength == 0 and size_w > max_width:
                prgdwPulledFormatting = PullFormattingOffsets(prgdwFormatting, len(szStart) - len(szString))
                # Intl path omitted (no GetMime/DBCS helper in this backend); use ForceLineBreak like US path.
                iLastLength, iLastWidth, iLastHeight = ForceLineBreak(canvas, szString, prgdwPulledFormatting, max_width, font)
            elif bFoundReturn and size_w <= max_width:
                iLastLength = iThisLength
                iLastWidth = size_w
                iLastHeight = size_h

            line_off = len(szStart) - len(szString)
            fi.rgszStarts.append(szString[:iLastLength])
            fi.rgiLengths.append(iLastLength)
            fi.rgiWidths.append(iLastWidth)
            fi.rgiStartOffsets.append(line_off)
            nLines += 1
            szString = GetNextStart(szString[iLastLength:])
            szLineEnd = szString
            if szString == "":
                break
            if nLines >= MAXLINES:
                break
        iThisLength = 0

    if not fi.rgszStarts:
        fi.rgszStarts = [""]
        fi.rgiLengths = [0]
        fi.rgiWidths = [0]
        fi.rgiStartOffsets = [0]
    fi.nLines = len(fi.rgszStarts)
    fi.iMaxWidth = max(fi.rgiWidths) if fi.rgiWidths else 0
    return fi


def find_furthest_line_break(canvas, font, max_width: int, text: str, prgdwFormatting=None) -> int:
    """Compatibility wrapper returning char index (kept for existing callers)."""
    end_suffix, _, _ = FindFurthestLineBreak(canvas, max_width, text or "", prgdwFormatting, font)
    return len(text or "") - len(end_suffix)


def bURLPresent(prgdwFormatting: Optional[List[FormatRun]]) -> bool:
    if not prgdwFormatting:
        return False
    return any((r.format & wLink) != 0 for r in prgdwFormatting)


# GDI-SPECIFIC adjacency: original URL ranges came from CDWordArray formatting (wLink) and
# were hit-tested via DrawFormattedText/TextOut coordinate mapping.
def create_url_array(szText: str, prgdwFormatting: Optional[List[FormatRun]], szURLStart: Optional[str]) -> List[Optional[str]]:
    """Port of CLabel::CreateURLArray (structure)."""
    if not bURLPresent(prgdwFormatting):
        return []
    urls: List[Optional[str]] = [None] * MAX_URL_INTEXT
    if not prgdwFormatting:
        return urls
    iUpper = len(prgdwFormatting) - 1
    iURLCnt = -1
    bInURL = False
    szURLBeginIdx = 0
    for iFormatIndex in range(iUpper + 1):
        wFormat = prgdwFormatting[iFormatIndex].format & 0xFFFF
        if (not bInURL) and (wFormat & wLink):
            bInURL = True
            iURLCnt += 1
            szURLBeginIdx = prgdwFormatting[iFormatIndex].offset
        else:
            if bInURL and not (wFormat & wLink):
                bInURL = False
                szURLEndIdx = prgdwFormatting[iFormatIndex].offset
                if iURLCnt < MAX_URL_INTEXT:
                    if iURLCnt == 0 and szURLStart:
                        urls[iURLCnt] = szURLStart
                    else:
                        urls[iURLCnt] = szText[szURLBeginIdx:szURLEndIdx]
    return urls


# GDI-SPECIFIC: original SplitHeight used CFontInfo metrics (lineHeight/continuationWidth),
# GDI-measured BreakIntoLines/FindFurthestLineBreak, and CDWordArray offset slicing.
def split_height_plain(canvas, font, fontI: FontInfo, text: str, desired_width: int, iHeight: int, border_fudge: int = BORDERFUDGE,
                       prgdwFormatting: Optional[List[FormatRun]] = None, szURLStart: Optional[str] = None) -> Tuple[str, Optional[str]]:
    """Port-shaped SplitHeight for plain text.

    Returns (kept_text, rest_text_or_None).
    """
    text = text or ""
    fi = break_into_lines(canvas, font, desired_width, text, prgdwFormatting)
    iMaxLines = max(1, (int(iHeight) - border_fudge) // max(1, fontI.lineHeight))
    if fi.nLines <= iMaxLines:
        return text, None

    # Reconstruct split point from original text by summing kept line lengths in source order.
    # Walk the original string using FindFurthestLineBreak logic per line.
    # Simpler: use line starts/lengths directly against a normalized copy.
    # We built rgszStarts as substrings; find cumulative offset.
    # Build offset map by scanning forward.
    remaining = text.replace("\r\n", "\n").replace("\r", "\n")
    offset = 0
    for idx in range(max(0, iMaxLines - 1)):
        line = fi.rgszStarts[idx]
        pos = remaining.find(line, offset)
        if pos < 0:
            pos = offset
        offset = pos + len(line)
        # consume following whitespace/newline separator
        while offset < len(remaining) and remaining[offset] == ' ':
            offset += 1
        if offset < len(remaining) and remaining[offset] == '\n':
            # newline belongs to break
            pass

    # Split last visible line using continuation width
    cont_width = getattr(fontI, 'continuationWidth', 12)
    line_start = offset
    # find the target line text region
    target_line = fi.rgszStarts[iMaxLines - 1] if (iMaxLines - 1) < len(fi.rgszStarts) else remaining[line_start:]
    # compute actual start of this target line in remaining
    pos = remaining.find(target_line, line_start)
    if pos >= 0:
        line_start = pos
    rest_source = remaining[line_start:]
    end_suffix, _, _ = FindFurthestLineBreak(canvas, max(1, desired_width - cont_width), rest_source, prgdwFormatting, font)
    nToCopy = len(rest_source) - len(end_suffix)

    first = remaining[:line_start + nToCopy].rstrip()
    rest = remaining[line_start + nToCopy:].lstrip('\n')
    rest = rest.lstrip()
    if not rest:
        return text, None
    if not first.endswith(szContinuationStr1):
        first = first + szContinuationStr1
    if not rest.startswith(szContinuationStr2):
        rest = szContinuationStr2 + rest
    return first, rest


# GDI-SPECIFIC: original CFontInfo was populated from TEXTMETRIC/LOGFONT selected into HDC.
@dataclass
class CFontInfo:
    lineHeight: int = 18
    topOffset: int = 0
    baseAdd: int = 0
    continuationWidth: int = 12
    aveCharWidth: int = 8
    ascent: int = 12
    descent: int = 4

    @classmethod
    def from_canvas_font(cls, canvas, font, continuation_text: str = "...") -> "CFontInfo":
        # GDI-SPECIFIC analogue: TEXTMETRIC(tmHeight/tmAscent/tmDescent/tmAveCharWidth).
        # Pillow/FreeType gives bbox metrics; we derive a stable line box.
        try:
            ascent, descent = font.getmetrics()
        except Exception:
            bbox = canvas.textbbox((0, 0), "Hg", font=font)
            ascent = max(1, bbox[3] - bbox[1])
            descent = max(0, int(ascent * 0.2))
        line_h = max(1, int(ascent + descent))
        # average char width via sample (original had tmAveCharWidth).
        sample = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
        try:
            sw = max(1, canvas.textbbox((0, 0), sample, font=font)[2] - canvas.textbbox((0, 0), sample, font=font)[0])
            ave = max(1, int(round(sw / len(sample))))
        except Exception:
            ave = 8
        try:
            cont_w = max(1, canvas.textbbox((0, 0), continuation_text, font=font)[2] - canvas.textbbox((0, 0), continuation_text, font=font)[0])
        except Exception:
            cont_w = ave * max(1, len(continuation_text))
        # topOffset/baseAdd kept as simple GDI-like layout offsets.
        return cls(lineHeight=line_h, topOffset=0, baseAdd=0, continuationWidth=cont_w, aveCharWidth=ave, ascent=int(ascent), descent=int(descent))


def _normalize_formatting(prgdwFormatting: Optional[List[FormatRun]]) -> List[FormatRun]:
    runs = [FormatRun(int(r.offset), int(r.format)) for r in (prgdwFormatting or [])]
    runs.sort(key=lambda r: r.offset)
    # ensure a run at 0 exists (original callers often assume this)
    if not runs or runs[0].offset != 0:
        runs.insert(0, FormatRun(0, 0))
    # dedupe same offset (last wins)
    dedup: List[FormatRun] = []
    for r in runs:
        if dedup and dedup[-1].offset == r.offset:
            dedup[-1] = r
        else:
            dedup.append(r)
    return dedup


def iter_formatted_segments(text: str, prgdwFormatting: Optional[List[FormatRun]], start: int = 0, end: Optional[int] = None):
    """Yield (segment_text, format_flags, seg_start, seg_end) for [start,end)."""
    if end is None:
        end = len(text)
    start = max(0, min(start, len(text)))
    end = max(start, min(end, len(text)))
    # normalize formatting runs (local, to avoid forward-ref issues)
    runs = [FormatRun(int(r.offset), int(r.format)) for r in (prgdwFormatting or [])]
    runs.sort(key=lambda r: r.offset)
    if not runs or runs[0].offset != 0:
        runs.insert(0, FormatRun(0, 0))
    dedup = []
    for r in runs:
        if dedup and dedup[-1].offset == r.offset:
            dedup[-1] = r
        else:
            dedup.append(r)
    runs = dedup
    # find active format at start
    fmt = 0
    idx = 0
    while idx < len(runs) and runs[idx].offset <= start:
        fmt = runs[idx].format
        idx += 1
    pos = start
    while pos < end:
        next_off = end
        if idx < len(runs):
            next_off = min(end, max(pos, runs[idx].offset))
            if next_off == pos:
                fmt = runs[idx].format
                idx += 1
                continue
        seg = text[pos:next_off]
        if seg:
            yield seg, fmt, pos, next_off
        pos = next_off
        if idx < len(runs) and runs[idx].offset == pos:
            fmt = runs[idx].format
            idx += 1


# Format flags (intl.h / format.cpp)
wBold = 0x0100
wItalic = 0x0200
wUnderline = 0x0400
wFixedPitch = 0x0800
wSymbol = 0x1000

_font_cache: dict = {}


def _get_bold_font(canvas, base_font):
    # Original selected LOGFONT with lfWeight=700 for wBold.
    try:
        size = int(getattr(base_font, 'size', 14) or 14)
    except Exception:
        size = 14
    key = ('bold', size)
    if key in _font_cache:
        return _font_cache[key] or base_font
    try:
        from ..assets.store import get_bold_font_path
        p = get_bold_font_path()
        if p and canvas is not None:
            f = canvas.load_font(str(p), size=size)
            _font_cache[key] = f
            return f
    except Exception:
        _font_cache[key] = None
    _font_cache[key] = None
    return base_font


# GDI-SPECIFIC: format.cpp selected LOGFONT (bold/italic/underline/fixed/symbol) per run.
def select_font_for_format(base_font, fmt: int, canvas=None):
    fmt = int(fmt or 0)
    if fmt & wBold:
        return _get_bold_font(canvas, base_font)
    # wItalic/wFixedPitch/wSymbol not bundled as separate font files; keep explicit selection point.
    return base_font


# GDI-SPECIFIC: original DrawFormattedText drew text segments per CDWordArray run with
# selected fonts/colors and link formatting; URL hit-test used those ranges.
def draw_formatted_text(canvas, x: int, y: int, text: str, prgdwFormatting: Optional[List[FormatRun]], font, *,
                        fill=(0, 0, 0, 255), link_fill=(0, 0, 255, 255), underline_links: bool = True) -> list[dict]:
    """Draw text with formatting runs. Returns hit ranges for link segments."""
    hits = []
    cur_x = x
    for seg, fmt, seg_start, seg_end in iter_formatted_segments(text, prgdwFormatting, 0, len(text)):
        if not seg:
            continue
        seg_font = select_font_for_format(font, fmt, canvas=canvas)
        seg_fill = link_fill if (fmt & wLink) else fill
        canvas.text((cur_x, y), seg, font=seg_font, fill=seg_fill)
        bbox = canvas.textbbox((cur_x, y), seg, font=seg_font)
        w = max(0, bbox[2] - bbox[0])
        h = max(0, bbox[3] - bbox[1])
        if ((fmt & wLink) and underline_links and w > 0):
            uy = bbox[3] - 1
            canvas.line([(cur_x, uy), (cur_x + w, uy)], fill=seg_fill, width=1)
        if (fmt & wLink):
            hits.append({"start": seg_start, "end": seg_end, "format": fmt, "rect": (cur_x, y, cur_x + w, y + h)})
        cur_x += w
    return hits


def formatted_text_extent(canvas, text: str, prgdwFormatting: Optional[List[FormatRun]], font) -> Tuple[int, int]:
    # GDI-SPECIFIC analogue of GetFormattedTextExtent for a full string.
    # Formatting doesn't change font in this backend yet, but structure is run-aware.
    return GetFormattedTextExtent(canvas, text, len(text), prgdwFormatting, font)
