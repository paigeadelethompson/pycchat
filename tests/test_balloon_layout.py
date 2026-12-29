import random

from pycchat.engine.balloon_layout import (
    BalloonState,
    Rect,
    adjust_route_rgns,
    get_balloon_rect,
    get_cloud_estimate,
    get_intervening_bbox,
    layout_balloon,
    lowest_previous_bottom,
)


def test_get_balloon_rect():
    r = get_balloon_rect(640, 420, has_border=True, border_width=0)
    assert r.left == 0
    assert r.top == 0
    assert r.right == 640
    assert r.bottom == 210


def test_lowest_previous_bottom_uses_placed():
    states = [
        BalloonState("a", 100, 90, 110, placed=True, bbox=Rect(0,0,100,80)),
        BalloonState("b", 200, 190, 210, placed=False, bbox=Rect(0,0,100,150)),
    ]
    assert lowest_previous_bottom(states, 2, 0) == 80


def test_get_cloud_estimate_basic():
    rng = random.Random(0)
    free = Rect(0, 0, 640, 210)
    b = BalloonState("hello world", speaker_arrow_x=200, speaker_left=180, speaker_right=220, text_len=88, area=88*18, line_height=18, widest_word=40)
    r = get_cloud_estimate([b], 0, free, rng)
    assert r.right > r.left
    assert r.bottom > r.top
    assert r.left >= 0


def test_layout_balloon_places_single():
    rng = random.Random(1)
    free = Rect(0, 0, 640, 210)
    b = BalloonState("hello", speaker_arrow_x=200, speaker_left=180, speaker_right=220, text_len=40, area=40*18, line_height=18, widest_word=40)
    ok = layout_balloon([b], 0, free, rng)
    assert ok is True
    assert b.placed is True
    assert b.bbox.right > b.bbox.left


def test_layout_balloon_multiple_and_route_adjust():
    rng = random.Random(2)
    free = Rect(0, 0, 640, 210)
    b1 = BalloonState("first balloon", speaker_arrow_x=150, speaker_left=130, speaker_right=170, text_len=104, area=104*18, line_height=18, widest_word=60)
    b2 = BalloonState("second balloon", speaker_arrow_x=450, speaker_left=430, speaker_right=470, text_len=112, area=112*18, line_height=18, widest_word=60)
    states = [b1, b2]
    assert layout_balloon(states, 0, free, rng) is True
    assert layout_balloon(states, 1, free, rng) is True
    adjust_route_rgns(states, 1)
    assert b2.placed and b1.placed


def test_get_intervening_bbox_shifts():
    free = Rect(0, 0, 640, 210)
    b1 = BalloonState("a", 100, 80, 120, placed=True, bbox=Rect(80,0,160,60), route_rgn=Rect(80,0,160,60))
    b2 = BalloonState("b", 120, 100, 140)
    irect = Rect(100, 0, 180, 50)
    ok = get_intervening_bbox([b1, b2], 1, free, irect)
    assert ok is True
    assert irect.right > irect.left

from pycchat.engine.balloon_layout import query_route_rgn, set_route_rgn


def test_query_and_set_route_rgn_original_sides():
    free = Rect(0, 0, 640, 210)
    b = BalloonState("a", 100, 80, 120, placed=True, bbox=Rect(80,0,160,60), route_rgn=Rect(80,0,160,60))
    # Other speaker is to the right of this balloon's speaker.
    left_allow, right_allow = query_route_rgn(b, 200, free)
    assert left_allow >= 100
    assert right_allow >= 640  # LARGEINTEGER clamped to free rect
    # Other speaker to the left.
    left_allow2, right_allow2 = query_route_rgn(b, 50, free)
    assert left_allow2 <= 0
    assert right_allow2 <= 100

    # set_route_rgn narrows route region depending on side
    b2 = BalloonState("x", 100, 80, 120, placed=True, bbox=Rect(80,0,160,60), route_rgn=Rect(80,0,160,60))
    set_route_rgn(b2, 200, 90, 120)  # other is to right => route_rgn.right may shrink to left bound
    assert b2.route_rgn.right <= 90


def test_layout_balloon_returns_bool_and_sets_bbox_when_placed():
    rng = random.Random(0)
    free = Rect(0, 0, 120, 80)
    b = BalloonState("short", speaker_arrow_x=60, speaker_left=40, speaker_right=80, text_len=40, area=400, line_height=18, widest_word=40)
    ok = layout_balloon([b], 0, free, rng)
    assert isinstance(ok, bool)
    if ok:
        assert b.placed is True
        assert b.bbox.right > b.bbox.left
        assert b.bbox.bottom >= b.bbox.top
