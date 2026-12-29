"""Avatar ordering/placement logic ported from original Comic Chat panel.cpp.

Ports (simplified to library context, no IRC/CUserInfo graph):
- ComputeDisplacementPenalty
- EvalPair (without talk-to graph; talk-to requires chat user state not present in library)
- EvalPlacement
- DoGreedyOrdering
- OrderAvatars
- UpdateHistoresis

Original source: /home/comic-chat/v2.5-beta-1/panel.cpp
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class BodyRecord:
    avatar_key: str
    # body/pose is represented by actor state in our renderer
    flip: bool = False
    requested: bool = True
    priority: int = 0  # BR_SPEAKER=0, BR_IMPORTANT=1, BR_GOODIDEA=2, BR_OK=3
    # Talk-to targets (speaker keys). When empty/None, treated as "talking to world".
    talk_to: list[str] = field(default_factory=list)


@dataclass
class Historesis:
    last_dir: bool = False
    last_left: Optional[str] = None
    last_right: Optional[str] = None


def compute_displacement_penalty(bdy_array: List[BodyRecord], n_entries: int, hist: Dict[str, Historesis]) -> int:
    penalty = 0
    for i in range(n_entries):
        r = bdy_array[i]
        av = hist.setdefault(r.avatar_key, Historesis())
        if i > 0:
            left_neighbor = bdy_array[i - 1].avatar_key
            if av.last_right != left_neighbor:
                penalty += 1
        if i < n_entries - 1:
            right_neighbor = bdy_array[i + 1].avatar_key
            if av.last_left != right_neighbor:
                penalty += 1
    return penalty


def eval_pair(b1: BodyRecord, b2: BodyRecord, delta_placement: int) -> int:
    """Port of EvalPair (panel.cpp).

    Supports talk-to graph when BodyRecord.talk_to is provided.
    """
    rating = 0
    if delta_placement > 0:
        desired_dir = False
    else:
        desired_dir = True
        delta_placement = -delta_placement

    n_talk_tos = len(b1.talk_to or [])
    if n_talk_tos == 0:
        if b1.flip != desired_dir:  # talking to world, but I'm not facing other's direction
            rating += 4
        if b2.flip == desired_dir:  # talking to world, but he's not facing my direction
            rating += 2
    else:
        b2_id = b2.avatar_key
        for target in b1.talk_to:
            if target == b2_id:
                if b1.flip == desired_dir:  # if I'm facing him, then rating gets 2*adjacency
                    rating += 4 * (delta_placement - 1)
                else:
                    rating += 40  # if I'm facing away, then heavy penalty
                if b2.flip == desired_dir:  # if he's facing away, while I'm talking to him, minor penalty
                    rating += 4
    return rating


def eval_placement(bdy_array: List[BodyRecord], n_placed: int, bdy: BodyRecord, index: int, hist: Dict[str, Historesis]) -> tuple[int, bool]:
    arr = list(bdy_array)
    arr.insert(index, bdy)

    penalty = compute_displacement_penalty(arr, n_placed + 1, hist)
    rating_r = penalty
    rating_l = penalty

    bdy.flip = False
    for i in range(n_placed + 1):
        rec1 = arr[i]
        for j in range(i + 1, n_placed + 1):
            rec2 = arr[j]
            rating_r += eval_pair(rec1, rec2, j - i) + eval_pair(rec2, rec1, i - j)

    bdy.flip = True
    for i in range(n_placed + 1):
        rec1 = arr[i]
        for j in range(i + 1, n_placed + 1):
            rec2 = arr[j]
            rating_l += eval_pair(rec1, rec2, j - i) + eval_pair(rec2, rec1, i - j)

    # arr is local copy; no removal needed

    if rating_r < rating_l:
        direction = False
        return rating_r, direction
    elif rating_r > rating_l:
        direction = True
        return rating_l, direction
    else:
        # equiv, so return avatar's last dir
        direction = hist.setdefault(bdy.avatar_key, Historesis()).last_dir
        return rating_r, direction


def do_greedy_ordering(bdys: List[BodyRecord], hist: Dict[str, Historesis]) -> List[BodyRecord]:
    placed: List[BodyRecord] = []
    for i in range(len(bdys)):
        best_rating = 1000
        best_position = 0
        best_dir = False
        for j in range(len(placed) + 1):
            rating, direction = eval_placement(placed, len(placed), bdys[i], j, hist)
            if rating < best_rating:
                best_rating = rating
                best_position = j
                best_dir = direction
        bdys[i].flip = best_dir
        placed.insert(best_position, bdys[i])
    return placed


def order_avatars(bdys: List[BodyRecord], hist: Dict[str, Historesis]) -> List[BodyRecord]:
    placed = do_greedy_ordering(bdys, hist)
    return placed


def update_historesis(placed: List[BodyRecord], hist: Dict[str, Historesis]) -> None:
    for i, r in enumerate(placed):
        av = hist.setdefault(r.avatar_key, Historesis())
        av.last_dir = r.flip
        if i > 0:
            av.last_right = placed[i - 1].avatar_key
        if i < len(placed) - 1:
            av.last_left = placed[i + 1].avatar_key
