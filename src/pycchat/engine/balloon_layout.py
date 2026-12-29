"""Balloon layout logic ported from original Comic Chat panel.cpp.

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
    """Port of GetInterveningBBox (panel.cpp)."""
    to_pt_x = balloons[index].speaker_arrow_x
    most_left = free_rect.left
    most_right = free_rect.right
    for i in range(index):
        left_allow, right_allow = query_route_rgn(balloons[i], to_pt_x, free_rect)
        most_left = max(left_allow, most_left)
        most_right = min(right_allow, most_right)

    if most_left > irect.left or most_right < irect.right:
        potential_clearance = most_right - most_left
        if potential_clearance >= (irect.right - irect.left):
            if most_left > irect.left:
                delta = most_left - irect.left
            else:
                delta = most_right - irect.right
            irect.left += delta
            irect.right += delta
        else:
            irect.left = most_left
            irect.right = most_right

    # y-down adaptation of original top constraint
    irect.top = free_rect.top
    for i in range(index):
        if not balloons[i].placed:
            continue
        cloudbox = balloons[i].bbox.copy()
        if cloudbox.right < irect.left:
            # cloud is to the right (original condition) -> constrain top
            irect.top = max(irect.top, cloudbox.top)
        else:
            # dock the cloudbox so that irect's top will be higher
            # original used Dock(cloudbox) then min(irect.top, cloudbox.bottom)
            docked = cloudbox.copy()
            irect.top = max(irect.top, min(free_rect.bottom, docked.bottom))

    return irect.right > irect.left


def query_route_rgn(b: BalloonState, to_pt_x: int, free_rect: Rect) -> Tuple[int, int]:
    # Simplified route region query: disallow tail corridor overlap.
    if not b.placed:
        return free_rect.left, free_rect.right
    rr = b.route_rgn
    # If target x is within route region, shrink available space.
    if rr.left <= to_pt_x <= rr.right:
        # split around route region; prefer side with more room
        left_space = rr.left - free_rect.left
        right_space = free_rect.right - rr.right
        if left_space >= right_space:
            return free_rect.left, rr.left
        return rr.right, free_rect.right
    return free_rect.left, free_rect.right


def set_route_rgn(b: BalloonState, to_x: int, left: int, right: int) -> None:
    # Simplified: shrink route region to avoid crossing
    if not b.placed:
        return
    rr = b.route_rgn
    if left <= to_x <= right:
        # overlapping corridor; narrow
        if rr.left < left < rr.right:
            rr.left = left
        if rr.left < right < rr.right:
            rr.right = right


def adjust_route_rgns(balloons: List[BalloonState], index: int) -> None:
    # Port of AdjustRouteRgns
    b = balloons[index]
    left = b.route_rgn.left
    right = b.route_rgn.right
    to_x = b.speaker_arrow_x
    for i in range(index):
        set_route_rgn(balloons[i], to_x, left, right)


def compute_balloon_size(text: str, max_width: int, line_height: int, char_w: int = 8, pad_x: int = 28, pad_y: int = 20) -> Tuple[int, int, int]:
    """Simple text measurement stand-in for original CBalloon::AreaEstimate/SetBBox."""
    text = (text or "").strip()
    if not text:
        text = ""
    # rough width estimate
    widest_word = 0
    for w in text.split():
        widest_word = max(widest_word, len(w) * char_w)
    # estimate wrapped lines
    max_text_w = max(40, max_width - pad_x)
    words = text.split()
    if not words:
        lines = 1
        longest = 0
    else:
        lines = 1
        cur = len(words[0])
        longest = cur
        for w in words[1:]:
            if (cur + 1 + len(w)) * char_w <= max_text_w:
                cur = cur + 1 + len(w)
            else:
                lines += 1
                longest = max(longest, cur)
                cur = len(w)
        longest = max(longest, cur)
    width = min(max_width, max(widest_word + pad_x, longest * char_w + pad_x))
    height = max(line_height + pad_y, lines * line_height + pad_y)
    area = width * height
    return width, height, widest_word + pad_x


def layout_balloon(balloons: List[BalloonState], index: int, free_rect: Rect, rng: random.Random) -> bool:
    """Port of CUnitPanel::LayoutBalloon."""
    b = balloons[index]
    brect = get_cloud_estimate(balloons, index, free_rect, rng)
    ok = get_intervening_bbox(balloons, index, free_rect, brect)
    if not ok:
        return False

    # set bbox by measuring text to chosen width
    bw, bh, widest = compute_balloon_size(b.text, max(60, brect.right - brect.left), b.line_height)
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

    if b.route_rgn.bottom > free_rect.bottom - MINHOOKHEIGHT:
        # not enough room for hook/tail; still allow but mark tight
        pass
    b.placed = True
    adjust_route_rgns(balloons, index)
    return True
