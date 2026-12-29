"""Balloon layout logic ported from original Comic Chat panel.cpp.

GDI-SPECIFIC (original context): panel/balloon layout in Comic Chat ultimately fed GDI text
measurement (CDC/CFont/GetTextExtent) and GDI drawing coordinates. This port keeps the
layout algorithms but uses Pillow/font metrics and y-down canvas coordinates.

This is a Python port of the panel-side balloon placement algorithm:
- GetBalloonRect
- GetCloudEstimate
- LayoutBalloon
- GetInterveningBBox / LowestPreviousBottom / AdjustRouteRgns
- ForceFitBalloon (simplified split)

The original code lives in /home/comic-chat/v2.5-beta-1/panel.cpp.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple
import random

# Constants from panel.cpp
ONELINETHRESHOLD = 500
MINHOOKHEIGHT = 100


@dataclass
class Rect:
    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0

    def copy(self) -> "Rect":
        return Rect(self.left, self.top, self.right, self.bottom)


@dataclass
class BalloonState:
    text: str
    speaker_arrow_x: int
    speaker_left: int
    speaker_right: int
    is_box: bool = False
    # estimated/measured
    area: int = 0
    line_height: int = 18
    widest_word: int = 40
    text_len: int = 0
    # result bbox (cloud bbox) in panel coords (y down in our renderer, but original uses y-up math; we adapt)
    bbox: Rect = field(default_factory=Rect)
    route_rgn: Rect = field(default_factory=Rect)
    placed: bool = False


def randfloat(rng: random.Random) -> float:
    return rng.random()


def get_balloon_rect(panel_w: int, panel_h: int, has_border: bool = True, border_width: int = 0) -> Rect:
    # Original CUnitPanel::GetBalloonRect() (y-up coords):
    # top=0, bottom=-unitHeight/2. We use y-down coords for Pillow.
    # Equivalent top region is [0, panel_h/2].
    r = Rect(0, 0, panel_w, panel_h // 2)
    if has_border:
        pen = border_width
        r.left += pen
        r.right -= pen
        r.top += pen
    return r


def lowest_previous_bottom(balloons: List[BalloonState], index: int, low_y: int) -> int:
    # Original: returns min(lowY, balloons[i]->m_bbox.Bottom) over previous.
    # In original y-up coords "bottom" is more negative/lower; visually it's lower on screen.
    # In our y-down coords, "lower on screen" means larger y. We'll keep y-down consistently.
    for i in range(index):
        if balloons[i].placed:
            low_y = max(low_y, balloons[i].bbox.bottom)
    return low_y


def none_to_left(balloons: List[BalloonState], index: int) -> bool:
    if index >= len(balloons) - 1:
        return True
    this_to_left = balloons[index].speaker_left
    for i in range(index + 1, len(balloons)):
        if balloons[i].speaker_left < this_to_left:
            return False
    return True


def get_cloud_estimate(balloons: List[BalloonState], index: int, free_rect: Rect, rng: random.Random) -> Rect:
    """Port of CUnitPanel::GetCloudEstimate."""
    b = balloons[index]
    area = b.area
    line_height = max(1, b.line_height)
    max_width = free_rect.right - free_rect.left

    can_be_tall = True  # original: NoneToLeft(balloons, nb, index) (commented variants existed)
    if b.text_len <= ONELINETHRESHOLD:
        goal_width = b.text_len
    elif can_be_tall:
        # original: potentialHeight = LowestPreviousBottom(balloons,index,freeRect.top) - freeRect.bottom + MINHOOKHEIGHT
        # y-up: top is 0, bottom is negative. In y-down top-half, use available vertical space.
        lowest = lowest_previous_bottom(balloons, index, free_rect.top)
        potential_height = max(1, (free_rect.bottom - lowest) + MINHOOKHEIGHT)
        min_width = area // potential_height
        min_width = max(min_width, b.widest_word)
        if max_width <= min_width:
            goal_width = max_width
        else:
            goal_width = min_width + int(randfloat(rng) * (max_width - min_width))
    else:
        goal_lines = 1 + int(randfloat(rng) * 3.0)
        goal_lines = min(3, goal_lines)
        goal_width = area // max(1, (goal_lines * line_height))

    goal_width = min(goal_width + 200, max_width)
    goal_width = min(goal_width, b.text_len + 200)
    goal_width = max(60, goal_width)

    brect = Rect()
    if b.is_box:
        brect.left = free_rect.left
    else:
        to_pt_x = b.speaker_arrow_x
        left_limit = to_pt_x - goal_width
        right_limit = to_pt_x
        span = max(1, right_limit - left_limit)
        start_x = left_limit + int(randfloat(rng) * span)
        if start_x < free_rect.left:
            start_x = free_rect.left
        if start_x + goal_width > free_rect.right:
            start_x = free_rect.right - goal_width
        brect.left = start_x
    brect.right = brect.left + goal_width
    # top/bottom are computed later by balloon sizing; caller sets initial top/bottom
    brect.top = free_rect.top
    brect.bottom = min(free_rect.bottom, brect.top + max(40, area // max(1, goal_width)))
    return brect


def dock(b: Rect, top: int) -> None:
    # original Dock adjusts rect; in our simplified y-down model we clamp to top
    if b.top < top:
        dy = top - b.top
        b.top += dy
        b.bottom += dy


def get_intervening_bbox(balloons: List[BalloonState], index: int, free_rect: Rect, irect: Rect) -> bool:
    """Port of GetInterveningBBox (panel.cpp). Returns TRUE like original."""
    to_pt_x = balloons[index].speaker_arrow_x
    # find region between all routeRgns, above toPtX
    most_left = free_rect.left
    most_right = free_rect.right
    for i in range(index):
        left_allow, right_allow = query_route_rgn(balloons[i], to_pt_x, free_rect)
        most_left = max(left_allow, most_left)
        most_right = min(right_allow, most_right)

    if most_left > irect.left or most_right < irect.right:  # irect can't be placed as is
        potential_clearance = most_right - most_left
        if potential_clearance >= (irect.right - irect.left):  # we need only shift it
            if most_left > irect.left:
                delta = most_left - irect.left
            else:
                delta = most_right - irect.right
            irect.left += delta
            irect.right += delta
        else:  # grab maximal clearance
            irect.left = most_left
            irect.right = most_right

    # y-down adaptation of original top constraint.
    # Original (y-up): irect.top = freeRect.top; then min() to constrain downward.
    # y-down equivalent: irect.top starts at freeRect.top and may move down (increase).
    irect.top = free_rect.top
    for i in range(index):
        if not balloons[i].placed:
            continue
        cloudbox = balloons[i].bbox.copy()
        if cloudbox.right < irect.left:
            # original condition kept; y-down uses max to constrain below existing cloud top
            irect.top = max(irect.top, cloudbox.top)
        else:
            # original: Dock(cloudbox); irect.top = min(irect.top, cloudbox.bottom)
            # y-down: dock means move toward top boundary; constrain below docked bottom
            docked = cloudbox.copy()
            irect.top = max(irect.top, min(free_rect.bottom, docked.bottom))

    return True


MINROUTEWIDTH = 20
LARGEINTEGER = 10**9


def query_route_rgn(b: BalloonState, to_pt_x: int, free_rect: Rect) -> Tuple[int, int]:
    """Port of CBalloon::QueryRouteRgn."""
    if not b.placed:
        return free_rect.left, free_rect.right
    to_x = b.speaker_arrow_x
    rr = b.route_rgn
    if to_pt_x > to_x:
        # other balloon's toX is to right of this balloon's
        left_allow = max(to_x, rr.left + MINROUTEWIDTH)
        right_allow = LARGEINTEGER
    else:
        # other balloon's toX is to left of this balloon's
        left_allow = -LARGEINTEGER
        right_allow = min(to_x, rr.right - MINROUTEWIDTH)
    # clamp to free rect for our y-down canvas
    return max(free_rect.left, left_allow), min(free_rect.right, right_allow)


def set_route_rgn(b: BalloonState, other_to_x: int, left: int, right: int) -> None:
    """Port of CBalloon::SetRouteRgn."""
    if not b.placed:
        return
    to_x = b.speaker_arrow_x
    rr = b.route_rgn
    if other_to_x > to_x:
        rr.right = min(rr.right, left)
    else:
        rr.left = max(rr.left, right)


def adjust_route_rgns(balloons: List[BalloonState], index: int) -> None:
    # Port of AdjustRouteRgns
    b = balloons[index]
    left = b.route_rgn.left
    right = b.route_rgn.right
    to_x = b.speaker_arrow_x
    for i in range(index):
        set_route_rgn(balloons[i], to_x, left, right)


def _measure_text_width(canvas, text: str, font) -> int:
    if canvas is None or font is None:
        return len(text or "") * 8
    bbox = canvas.textbbox((0, 0), text or " ", font=font)
    return max(0, bbox[2] - bbox[0])


def compute_balloon_size(text: str, max_width: int, line_height: int, char_w: int = 8, pad_x: int = 28, pad_y: int = 20, *, canvas=None, font=None) -> Tuple[int, int, int]:
    """Measure balloon size using BreakIntoLines (closer to original FormatText/SetBBox layout)."""
    text = (text or "").strip()
    if not text:
        text = ""
    # widest word (original CLabel::WidestWord used GDI GetFormattedTextExtent)
    widest_word = 0
    for w in text.split():
        ww = _measure_text_width(canvas, w, font) if (canvas is not None and font is not None) else len(w) * char_w
        if ww > widest_word:
            widest_word = ww

    max_text_w = max(40, max_width - pad_x)
    if canvas is not None and font is not None:
        # Original path: width/height come from BreakIntoLines/FormatInfo + lineHeight.
        from .textlayout import break_into_lines, CFontInfo
        fi = break_into_lines(canvas, font, max_text_w, text)
        fontI = CFontInfo.from_canvas_font(canvas, font)
        lh = max(1, int(fontI.lineHeight))
        longest_w = max(fi.rgiWidths) if fi.rgiWidths else 0
        nlines = max(1, int(fi.nLines))
        width = min(max_width, max(widest_word + pad_x, longest_w + pad_x))
        height = max(lh + pad_y, (nlines * lh) + pad_y)
    else:
        # no-canvas fallback for callers that don't have measurement context
        words = text.split()
        if not words:
            lines = 1
            longest_w = 0
        else:
            lines = 1
            cur = words[0]
            longest_w = len(cur) * char_w
            cur_w = longest_w
            for w in words[1:]:
                ww = len(w) * char_w
                trial = cur_w + char_w + ww
                if trial <= max_text_w:
                    cur = cur + " " + w
                    cur_w = trial
                else:
                    lines += 1
                    if cur_w > longest_w:
                        longest_w = cur_w
                    cur = w
                    cur_w = ww
            if cur_w > longest_w:
                longest_w = cur_w
        width = min(max_width, max(widest_word + pad_x, longest_w + pad_x))
        height = max(line_height + pad_y, lines * line_height + pad_y)
    return width, height, widest_word + pad_x


def layout_balloon(balloons: List[BalloonState], index: int, free_rect: Rect, rng: random.Random, *, canvas=None, font=None) -> bool:
    """Port of CUnitPanel::LayoutBalloon."""
    b = balloons[index]
    brect = get_cloud_estimate(balloons, index, free_rect, rng)
    ok = get_intervening_bbox(balloons, index, free_rect, brect)
    if not ok:
        return False

    # set bbox by measuring text to chosen width (original SetBBox/BreakIntoLines used GDI metrics)
    bw, bh, widest = compute_balloon_size(b.text, max(60, brect.right - brect.left), b.line_height, canvas=canvas, font=font)
    b.widest_word = max(b.widest_word, widest)
    brect.right = min(free_rect.right, brect.left + bw)
    brect.bottom = min(free_rect.bottom, brect.top + bh)
    if brect.right <= brect.left or brect.bottom <= brect.top:
        return False

    # dock at top if very close to top (original: if m_bbox.Top > -250 DockAtTop; y-up)
    if brect.top <= free_rect.top + 10:
        brect.top = free_rect.top
        brect.bottom = min(free_rect.bottom, brect.top + bh)

    b.bbox = brect
    # route region roughly around cloud bbox
    b.route_rgn = Rect(brect.left, brect.top, brect.right, brect.bottom)

    # Original (y-up): if (balloon->m_routeRgn.Bottom < freeRect.bottom + MINHOOKHEIGHT) return FALSE;
    # y-down equivalent:
    if b.route_rgn.bottom > free_rect.bottom - MINHOOKHEIGHT:
        return False
    b.placed = True
    adjust_route_rgns(balloons, index)
    return True


# --- Original-shaped balloon geometry (balloon.cpp) ---
# y-up in original; we keep y-down screen coords but preserve field semantics.

TOPBORDER = -20
YBORDER = 40
HWAVEHEIGHT = 30  # original constant used by Dock (see balloon/wavies); value kept explicit
DOCK_DELTA_YUP = TOPBORDER + YBORDER + HWAVEHEIGHT


def dock_rect_yup(r: Rect) -> None:
    """Original Dock(): adds delta to top/bottom in y-up coords."""
    r.top += DOCK_DELTA_YUP
    r.bottom += DOCK_DELTA_YUP


def dock_rect_ydown(r: Rect) -> None:
    """y-down equivalent of Dock(): move rect upward toward top border."""
    r.top -= DOCK_DELTA_YUP
    r.bottom -= DOCK_DELTA_YUP


@dataclass
class BalloonGeom:
    # Mirrors key CBalloon fields used by layout/draw.
    text: str = ""
    m_bbox: Rect = field(default_factory=Rect)
    m_trueBox: Rect = field(default_factory=Rect)  # local cloud bbox
    m_routeRgn: Rect = field(default_factory=Rect)
    speaker_arrow_x: int = 0
    speaker_bbox: Rect = field(default_factory=Rect)
    placed: bool = False

    def compute_cloud_bbox_from_points(self, pts: List[Tuple[float, float]]) -> None:
        # Original ComputeCloudBBox() over spline control points.
        if not pts:
            self.m_trueBox = Rect(0, 0, 0, 0)
            return
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        self.m_trueBox = Rect(int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))

    def get_cloud_bbox(self) -> Rect:
        # Original GetCloudBBox: trueBox offset by m_bbox origin.
        return Rect(
            int(self.m_trueBox.left + self.m_bbox.left),
            int(self.m_trueBox.top + self.m_bbox.top),
            int(self.m_trueBox.right + self.m_bbox.left),
            int(self.m_trueBox.bottom + self.m_bbox.top),
        )

    def dock_at_top_ydown(self, top: int) -> None:
        # Original DockAtTop() adjusted m_bbox in y-up. y-down keeps top anchored.
        old_h = self.m_bbox.bottom - self.m_bbox.top
        self.m_bbox.top = top + abs(TOPBORDER)
        self.m_bbox.bottom = self.m_bbox.top + old_h

    def query_route_rgn(self, other_to_x: int) -> Tuple[int, int]:
        to_x = self.speaker_arrow_x
        if other_to_x > to_x:
            return max(to_x, self.m_routeRgn.left + MINROUTEWIDTH), LARGEINTEGER
        return -LARGEINTEGER, min(to_x, self.m_routeRgn.right - MINROUTEWIDTH)

    def set_route_rgn(self, other_to_x: int, left: int, right: int) -> None:
        to_x = self.speaker_arrow_x
        if other_to_x > to_x:
            self.m_routeRgn.right = min(self.m_routeRgn.right, left)
        else:
            self.m_routeRgn.left = max(self.m_routeRgn.left, right)
