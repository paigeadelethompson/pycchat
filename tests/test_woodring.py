import random

from pycchat.engine.textlayout import FormatInfo, FontInfo
from pycchat.render.woodring import (
    AddWavies,
    CBeta,
    CCardinal,
    CreateBalloonSplinePoints,
    GetFilters,
    PermuteFilters,
    BreakSpline,
    build_normal_balloon_shape,
    build_woodring_cloud,
)


def _fi():
    # 2 lines, second indented
    return FormatInfo(
        nLines=2,
        rgiLeftX=[10, 20],
        rgiWidths=[100, 60],
        rgszStarts=['HELLO', 'WORLD'],
        rgiLengths=[5, 5],
        iMaxWidth=100,
    )


def test_get_filters_returns_ranges():
    l, r = GetFilters(_fi())
    assert len(l) >= 1
    assert len(r) >= 1
    assert l[0].start == 0
    assert r[-1].end == 1


def test_permute_filters_sets_coords_and_returns_basey():
    l, r = GetFilters(_fi())
    fontI = FontInfo(lineHeight=18, topOffset=0, baseAdd=0)
    baseY = PermuteFilters(fontI, l, r)
    assert isinstance(baseY, int)
    # first filter gets top border offset
    assert l[0].y > baseY
    assert r[0].x >= 10


def test_add_wavies_noop_for_short_distance():
    pts = []
    AddWavies((0, 0), (10, 0), pts, 70, 300)
    assert pts == []


def test_add_wavies_adds_points_for_long_distance():
    pts = []
    AddWavies((0, 0), (1000, 0), pts, 70, 300)
    assert len(pts) > 0


def test_create_balloon_spline_points_closed_shape():
    cps = CreateBalloonSplinePoints(_fi(), FontInfo(lineHeight=18))
    assert len(cps) >= 4
    # points should form a loop around text area
    xs = [p[0] for p in cps]
    ys = [p[1] for p in cps]
    assert min(xs) < max(xs)
    assert min(ys) < max(ys)


def test_build_woodring_cloud_compat():
    cps = build_woodring_cloud(_fi(), FontInfo(lineHeight=18), random.Random(0))
    assert cps == CreateBalloonSplinePoints(_fi(), FontInfo(lineHeight=18))


def test_cbeta_and_ccardinal_generate_bezpts():
    cps = CreateBalloonSplinePoints(_fi(), FontInfo(lineHeight=18))
    beta = CBeta(cps, True)
    card = CCardinal(cps, True)
    assert len(beta.bezpts) > len(cps)
    assert len(card.bezpts) > len(cps)
    # different spline families should not be identical
    assert beta.bezpts != card.bezpts


def test_break_spline_makes_open_spline():
    cps = CreateBalloonSplinePoints(_fi(), FontInfo(lineHeight=18))
    spline = CBeta(cps, True)
    before = len(spline.bezpts)
    BreakSpline(spline, x=cps[0][0], y=min(p[1] for p in cps), oFactor=1.0)
    assert spline.closed is False
    assert len(spline.bezpts) > 0
    # opening should change endpoint behavior
    assert spline.cps[0] != spline.cps[-1]


def test_build_normal_balloon_shape_returns_outline():
    outline = build_normal_balloon_shape(
        _fi(), FontInfo(lineHeight=18),
        tail_tip=(50, 120), bbox_left=0, bbox_top=0,
        speaker_arrow_x=50, route_left=20, route_right=80,
    )
    assert len(outline) >= 4
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    # outline spans area and extends downward toward tail
    assert min(xs) < 50 < max(xs)
    assert max(ys) > min(ys)
