"""Woodring balloon geometry ported from Microsoft Comic Chat source.

Primary source files:
- /home/comic-chat/v2.5-beta-1/balloon.cpp
- /home/comic-chat/v2.5-beta-1/spline.cpp / spline.h
- /home/comic-chat/v2.5-beta-1/splinutl.cpp

Ports control-point/filter/spline construction used by CBWoodringNormal-style
balloons. Drawing is done with Pillow but geometry is derived from the
original algorithm.
"""

from __future__ import annotations

# GDI-SPECIFIC (original drawing): original Comic Chat drew this geometry with Win32 GDI paths/pens
# (BeginPath/StrokeAndFillPath, nimbus/dashed pens). This file ports geometry/math; rasterization
# is performed by the canvas backend (PIL by default), not GDI.

import math
import random
from dataclasses import dataclass
from typing import Callable, List, Optional, Tuple

# Constants from balloon.cpp
XBOXDELTA = 90
YBOXDELTA = 50
VWAVEHEIGHT = 70
VWAVEINTERVAL = 300
HWAVEHEIGHT = 70
HWAVEINTERVAL = 300
THRESH1 = (-70)
THRESH2 = 70
XPERMUTE = 50
YPERMUTE = 10
XBORDER = 100
YBORDER = 40
TOPBORDER = (-20)
MAXLEFTSHIFT = 0
MAXCENTERSHIFT = 0  # 100
LARGEDELTA = 350
SMALLDELTA = 150
MINTAILHEIGHT = 100
FAREAST_TOPOFFSET = 50
BORDERFUDGE = 0
MAXPTS = 500

Point = Tuple[int, int]
DPoint = Tuple[float, float]


@dataclass
class Range:
    start: int = 0
    end: int = 0
    x: int = 0
    y: int = 0


@dataclass
class FontInfoLike:
    lineHeight: int = 18
    topOffset: int = FAREAST_TOPOFFSET
    baseAdd: int = 0


@dataclass
class FormatInfoLike:
    nLines: int = 0
    bbox_left: int = 0
    bbox_top: int = 0
    bbox_right: int = 0
    bbox_bottom: int = 0
    iMaxWidth: int = 0
    rgiLeftX: List[int] = None
    rgiWidths: List[int] = None

    def __post_init__(self):
        if self.rgiLeftX is None:
            self.rgiLeftX = []
        if self.rgiWidths is None:
            self.rgiWidths = []


def randfloat(rng: random.Random) -> float:
    return rng.random()


def point_dist(p1: Point | DPoint, p2: Point | DPoint) -> float:
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


# ---- Spline (ported from spline.cpp/spline.h) ----

class CSpline:
    def __init__(self, cps: List[Point], closed: bool = False):
        self.cps = list(cps)
        self.closed = closed
        self.bezpts: List[Point] = []
        self.matrix = None

    def GetDups(self) -> int:
        raise NotImplementedError

    def KnotCount(self) -> int:
        raise NotImplementedError

    def BezierCount(self) -> int:
        return (3 * self.KnotCount()) - 8

    def GetKnot(self, index: int) -> Point:
        nCps = len(self.cps)
        if self.closed:
            if index == 0:
                return self.cps[nCps - 1]
            elif index == nCps + 1:
                return self.cps[0]
            elif index == nCps + 2:
                return self.cps[1]
            else:
                return self.cps[index - 1]
        else:
            dups = self.GetDups()
            if index < dups:
                return self.cps[0]
            elif index >= nCps + dups - 2:
                return self.cps[nCps - 1]
            else:
                return self.cps[index - dups + 1]

    def CvertsToCubic(self, k0, k1, k2, k3):
        m = self.matrix
        c3x = round(m[0][0] * k0[0] + m[0][1] * k1[0] + m[0][2] * k2[0] + m[0][3] * k3[0])
        c3y = round(m[0][0] * k0[1] + m[0][1] * k1[1] + m[0][2] * k2[1] + m[0][3] * k3[1])
        c2x = round(m[1][0] * k0[0] + m[1][1] * k1[0] + m[1][2] * k2[0] + m[1][3] * k3[0])
        c2y = round(m[1][0] * k0[1] + m[1][1] * k1[1] + m[1][2] * k2[1] + m[1][3] * k3[1])
        c1x = round(m[2][0] * k0[0] + m[2][1] * k1[0] + m[2][2] * k2[0] + m[2][3] * k3[0])
        c1y = round(m[2][0] * k0[1] + m[2][1] * k1[1] + m[2][2] * k2[1] + m[2][3] * k3[1])
        c0x = round(m[3][0] * k0[0] + m[3][1] * k1[0] + m[3][2] * k2[0] + m[3][3] * k3[0])
        c0y = round(m[3][0] * k0[1] + m[3][1] * k1[1] + m[3][2] * k2[1] + m[3][3] * k3[1])
        return (c0x, c0y), (c1x, c1y), (c2x, c2y), (c3x, c3y)

    def CubicToBezier(self, c0, c1, c2, c3):
        b0 = c0
        b1 = (c0[0] + round((1.0 / 3.0) * c1[0]), c0[1] + round((1.0 / 3.0) * c1[1]))
        b2 = (b1[0] + round((1.0 / 3.0) * (c1[0] + c2[0])), b1[1] + round((1.0 / 3.0) * (c1[1] + c2[1])))
        b3 = (c0[0] + c1[0] + c2[0] + c3[0], c0[1] + c1[1] + c2[1] + c3[1])
        return b0, b1, b2, b3

    def ComputeBezpts(self):
        nKnots = self.KnotCount()
        if nKnots < 4:
            self.bezpts = list(self.cps)
            return
        self.bezpts = [(0, 0)] * self.BezierCount()
        bezIndex = 1
        knot0 = self.GetKnot(0)
        knot1 = self.GetKnot(1)
        knot2 = self.GetKnot(2)
        knot3 = self.GetKnot(3)
        i = 0
        while True:
            c0, c1, c2, c3 = self.CvertsToCubic(knot0, knot1, knot2, knot3)
            b0, b1, b2, b3 = self.CubicToBezier(c0, c1, c2, c3)
            if i == 0:
                self.bezpts[0] = b0
            self.bezpts[bezIndex] = b1
            self.bezpts[bezIndex + 1] = b2
            self.bezpts[bezIndex + 2] = b3
            if i + 4 == nKnots:
                return
            bezIndex += 3
            knot0 = knot1
            knot1 = knot2
            knot2 = knot3
            knot3 = self.GetKnot(i + 4)
            i += 1

    def ClosestPoint(self, toPt: Point) -> Tuple[Point, int]:
        minDist = 10**9
        minPos = toPt
        knotIndex = 2
        bezCount = self.BezierCount()
        for i in range(0, bezCount - 1, 3):
            dist, pos = int_bezier_nearest_point(self.bezpts[i:i + 4], toPt)
            if dist < minDist:
                minDist = dist
                minPos = (int(pos[0]), int(pos[1]))
                knotIndex = (i // 3) + 2
        return minPos, knotIndex

    def WalkHorizontalDistance(self, fromPt: Point, fromKnotIndex: int, goalX: int) -> Tuple[Point, int]:
        bezCount = self.BezierCount()
        foundKnotIndex = -1
        index = (fromKnotIndex - 2) * 3
        furthest = (0.0, 0.0)
        lastFurthest = (-100000.0, -100000.0)
        for _ in range(0, bezCount - 1, 3):
            if index + 3 > bezCount - 1:
                index = 0
            found, furthest = walk_horizontal_dist(self.bezpts[index:index + 4], goalX)
            if found:
                foundKnotIndex = index // 3 + 2
                return (int(furthest[0]), int(furthest[1])), foundKnotIndex
            if furthest[0] > lastFurthest[0]:
                foundKnotIndex = index // 3 + 2
                lastFurthest = furthest
            index += 3
        if foundKnotIndex <= 0:
            foundKnotIndex = fromKnotIndex
        return (int(lastFurthest[0]), int(lastFurthest[1])), foundKnotIndex


class CCardinal(CSpline):
    defaultTension = 0.4

    def __init__(self, cps: List[Point], closed: bool = False):
        super().__init__(cps, closed)
        self.tension = self.defaultTension
        self.SetMatrix(self.tension)
        self.ComputeBezpts()

    def GetDups(self):
        return 2

    def KnotCount(self):
        return (len(self.cps) + 3) if self.closed else (len(self.cps) + 2)

    def SetMatrix(self, tension: float):
        m = [[0.0] * 4 for _ in range(4)]
        m[0][1] = 2.0 - tension
        m[0][2] = tension - 2.0
        m[1][0] = 2.0 * tension
        m[1][1] = tension - 3.0
        m[1][2] = 3.0 - 2.0 * tension
        m[3][1] = 1.0
        m[0][3] = tension
        m[2][2] = tension
        m[0][0] = -tension
        m[1][3] = -tension
        m[2][0] = -tension
        m[2][1] = 0.0
        m[2][3] = 0.0
        m[3][0] = 0.0
        m[3][2] = 0.0
        m[3][3] = 0.0
        self.matrix = m


class CBeta(CSpline):
    defaultTension = 5.0
    defaultBias = 1.0

    def __init__(self, cps: List[Point], closed: bool = False):
        super().__init__(cps, closed)
        self.tension = self.defaultTension
        self.bias = self.defaultBias
        self.SetMatrix(self.tension, self.bias)
        self.ComputeBezpts()

    def GetDups(self):
        return 3

    def KnotCount(self):
        return (len(self.cps) + 3) if self.closed else (len(self.cps) + 4)

    def SetMatrix(self, tension: float, bias: float):
        m = [[0.0] * 4 for _ in range(4)]
        b2 = bias * bias
        b3 = bias * b2
        d = 1.0 / (tension + (2.0 * b3) + (4.0 * (b2 + bias)) + 2.0)

        m[0][0] = -2.0 * b3
        m[0][1] = 2.0 * (tension + b3 + b2 + bias)
        m[0][2] = -2.0 * (tension + b2 + bias + 1.0)
        m[1][0] = 6.0 * b3
        m[1][1] = -3.0 * (tension + (2.0 * (b3 + b2)))
        m[1][2] = 3.0 * (tension + 2.0 * b2)
        m[2][0] = -6.0 * b3
        m[2][1] = 6.0 * (b3 - bias)
        m[2][2] = 6.0 * bias
        m[3][0] = 2.0 * b3
        m[3][1] = tension + (4.0 * (b2 + bias))
        m[0][3] = 2.0
        m[3][2] = 2.0
        m[1][3] = 0.0
        m[2][3] = 0.0
        m[3][3] = 0.0

        for i in range(4):
            for j in range(4):
                m[i][j] *= d
        self.matrix = m


# ---- Bezier utilities (ported from splinutl.cpp) ----

epsilon = 1.0
SMALLNUMBER = 1e-8
LARGENUMBER = 1e30


def _dpt_add(a: DPoint, b: DPoint) -> DPoint:
    return (a[0] + b[0], a[1] + b[1])


def _dpt_sub(a: DPoint, b: DPoint) -> DPoint:
    return (a[0] - b[0], a[1] - b[1])


def _dpt_scalmult(s: float, p: DPoint) -> DPoint:
    return (p[0] * s, p[1] * s)


def _dpt_dist(a: DPoint, b: DPoint) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def split_bezier(b: List[DPoint]) -> Tuple[List[DPoint], List[DPoint]]:
    # b = [p0,p1,p2,p3]
    p0, p1, p2, p3 = b
    left = [(0.0, 0.0)] * 4
    right = [(0.0, 0.0)] * 4
    left[0] = p0
    left[1] = _dpt_scalmult(0.5, _dpt_add(p0, p1))
    t = _dpt_scalmult(0.5, _dpt_add(p1, p2))
    left[2] = _dpt_scalmult(0.5, _dpt_add(left[1], t))
    right[3] = p3
    right[2] = _dpt_scalmult(0.5, _dpt_add(p2, p3))
    right[1] = _dpt_scalmult(0.5, _dpt_add(t, right[2]))
    left[3] = right[0] = _dpt_scalmult(0.5, _dpt_add(left[2], right[1]))
    return left, right


def inside_bbox_tol(pt: DPoint, bbox: Tuple[float, float, float, float], tol: float) -> bool:
    xmin, xmax, ymin, ymax = bbox
    if (pt[0] + tol < xmin) or (pt[0] - tol > xmax) or (pt[1] + tol < ymin) or (pt[1] - tol > ymax):
        return False
    return True


def flat_bezier(b: List[DPoint]) -> bool:
    p0, p1, p2, p3 = b
    xmin = min(p0[0], p3[0])
    xmax = max(p0[0], p3[0])
    ymin = min(p0[1], p3[1])
    ymax = max(p0[1], p3[1])
    bbox = (xmin, xmax, ymin, ymax)
    if not inside_bbox_tol(p1, bbox, 0.5 * epsilon) or not inside_bbox_tol(p2, bbox, 0.5 * epsilon):
        return False
    d1 = _dpt_sub(p1, p0)
    d2 = _dpt_sub(p2, p0)
    d = _dpt_sub(p3, p0)
    dx = abs(d[0])
    dy = abs(d[1])
    if dx + dy < epsilon:
        return True
    if dy < dx:
        dydx = d[1] / d[0] if d[0] != 0 else 0.0
        return (abs(d2[1] - (d2[0] * dydx)) < epsilon and abs(d1[1] - (d1[0] * dydx)) < epsilon)
    else:
        dxdy = d[0] / d[1] if d[1] != 0 else 0.0
        return (abs(d2[0] - (d2[1] * dxdy)) < epsilon and abs(d1[0] - (d1[1] * dxdy)) < epsilon)


def subdivide(bezier: List[DPoint], proc: Callable[[DPoint], bool], delta: float) -> bool:
    if flat_bezier(bezier):
        length = _dpt_dist(bezier[0], bezier[3])
        if length > SMALLNUMBER:
            step = delta / length
            alpha = 0.0
            while alpha <= 1.0:
                pt = _dpt_add(_dpt_scalmult(alpha, bezier[3]), _dpt_scalmult(1.0 - alpha, bezier[0]))
                if proc(pt):
                    return True
                alpha += step
        return proc(bezier[3])
    else:
        left, right = split_bezier(bezier)
        if subdivide(left, proc, delta) or subdivide(right, proc, delta):
            return True
        return False


def walk_path(beziers: List[List[DPoint]], proc: Callable[[DPoint], bool]) -> bool:
    for bez in beziers:
        if subdivide(bez, proc, epsilon):
            return True
    return False


def spline_nearest_point(bezier: List[DPoint], given_pt: DPoint) -> Tuple[float, DPoint]:
    near = {"dist": LARGENUMBER, "given_pt": given_pt, "found_pt": given_pt}

    def cb_nearest(pt: DPoint) -> bool:
        # manhattan distance as in original
        thisdist = abs(pt[0] - near["given_pt"][0]) + abs(pt[1] - near["given_pt"][1])
        if thisdist < near["dist"]:
            near["dist"] = thisdist
            near["found_pt"] = pt
        return False

    walk_path([bezier], cb_nearest)
    return near["dist"], near["found_pt"]


def int_bezier_nearest_point(bezpts: List[Point], given: Point) -> Tuple[int, DPoint]:
    b = [(float(p[0]), float(p[1])) for p in bezpts]
    d_dist, found = spline_nearest_point(b, (float(given[0]), float(given[1])))
    return int(d_dist), found


def walk_horizontal_dist(bezpts: List[Point], goalX: int) -> Tuple[bool, DPoint]:
    b = [(float(p[0]), float(p[1])) for p in bezpts]
    near = {"given_pt": (float(goalX), 0.0), "found_pt": (-1000000.0, -1000000.0)}

    def cb_beyond_deltaX(pt: DPoint) -> bool:
        if pt[0] > near["found_pt"][0]:
            near["found_pt"] = pt
        return pt[0] >= near["given_pt"][0]

    found = walk_path([b], cb_beyond_deltaX)
    return bool(found), near["found_pt"]


def GetFilters(fInfo: FormatInfoLike) -> tuple[List[Range], List[Range]]:
    nL = 0
    nR = 0
    l = [Range() for _ in range(max(1, fInfo.nLines + 4))]
    r = [Range() for _ in range(max(1, fInfo.nLines + 4))]
    if fInfo.nLines <= 0:
        return [Range()], [Range()]
    l[nL].x = fInfo.rgiLeftX[0]
    r[nR].x = fInfo.rgiLeftX[0] + fInfo.rgiWidths[0]
    l[nL].start = r[nR].start = 0

    for i in range(1, fInfo.nLines):
        thisLeft = fInfo.rgiLeftX[i]
        thisRight = fInfo.rgiLeftX[i] + fInfo.rgiWidths[i]
        leftDelta = thisLeft - l[nL].x
        rightDelta = thisRight - r[nR].x
        if leftDelta <= THRESH1:
            l[nL].end = i - 1
            nL += 1
            l[nL].start = i
            l[nL].x = thisLeft
        elif leftDelta <= 0:
            l[nL].x = thisLeft
        elif leftDelta >= THRESH2:
            nextLeft = fInfo.rgiLeftX[i + 1] if (i + 1 < fInfo.nLines) else thisLeft
            if nextLeft - l[nL].x >= THRESH2:
                l[nL].end = i - 1
                nL += 1
                l[nL].start = i
                l[nL].x = min(thisLeft, nextLeft)

        if rightDelta >= -THRESH1:
            r[nR].end = i - 1
            nR += 1
            r[nR].start = i
            r[nR].x = thisRight
        elif rightDelta >= 0:
            r[nR].x = thisRight
        elif rightDelta <= -THRESH2:
            nextRight = (fInfo.rgiLeftX[i + 1] + fInfo.rgiWidths[i + 1]) if (i + 1 < fInfo.nLines) else thisRight
            if nextRight - r[nR].x <= -THRESH2:
                r[nR].end = i - 1
                nR += 1
                r[nR].start = i
                r[nR].x = max(thisRight, nextRight)

    l[nL].end = r[nR].end = fInfo.nLines - 1
    nL += 1
    nR += 1
    return l[:nL], r[:nR]


def PermuteFilters(fontI: FontInfoLike, lFilters: List[Range], rFilters: List[Range]) -> int:
    baseY = 0
    lastX = 10**9
    for i in range(len(lFilters)):
        lFilters[i].x -= XBORDER
        if i == 0:
            lFilters[i].y = baseY + TOPBORDER + YBORDER + fontI.topOffset
        elif lFilters[i].x < lastX:
            lFilters[i].y = baseY + YBORDER
        else:
            lFilters[i].y = baseY - YBORDER - fontI.baseAdd
        baseY -= (lFilters[i].end - lFilters[i].start + 1) * fontI.lineHeight
        lastX = lFilters[i].x

    baseY = 0
    lastX = -10**9
    for i in range(len(rFilters)):
        rFilters[i].x += XBORDER
        if i == 0:
            rFilters[i].y = baseY + TOPBORDER + YBORDER + fontI.topOffset
        elif rFilters[i].x > lastX:
            rFilters[i].y = baseY + YBORDER
        else:
            rFilters[i].y = baseY - YBORDER - fontI.baseAdd
        baseY -= (rFilters[i].end - rFilters[i].start + 1) * fontI.lineHeight
        lastX = rFilters[i].x
    return baseY - TOPBORDER - YBORDER - fontI.baseAdd


def AddWavies(pt1: Point, pt2: Point, pts: List[Point], waveDiam: int, interval: int) -> None:
    dist = point_dist(pt1, pt2)
    if interval == 0:
        return
    nWaves = dist / interval
    if nWaves < 2:
        return
    iWaves = int(nWaves)
    waveLen = dist / iWaves
    unitVec = ((pt2[0] - pt1[0]) / dist, (pt2[1] - pt1[1]) / dist)
    incVec = (int(round(waveLen * unitVec[0])), int(round(waveLen * unitVec[1])))
    normalVec = (unitVec[1], -unitVec[0])
    extraVec = (int(round(waveDiam * normalVec[0])), int(round(waveDiam * normalVec[1])))
    thisBase = pt1
    for i in range(iWaves - 1):
        thisBase = (thisBase[0] + incVec[0], thisBase[1] + incVec[1])
        if not (i & 0x1):
            pts.append((thisBase[0] + extraVec[0], thisBase[1] + extraVec[1]))
        else:
            pts.append(thisBase)


def CreateBalloonSplinePoints(fInfo: FormatInfoLike, fontI: FontInfoLike) -> List[Point]:
    """Port of CBWoodringNormal::CreateBalloonSpline control-point construction.

    Returns closed control-point list (without duplicated closing point).
    """
    lFilters, rFilters = GetFilters(fInfo)
    if not lFilters or not rFilters:
        return []
    finalY = PermuteFilters(fontI, lFilters, rFilters)
    lastY = finalY
    pts: List[Point] = []

    # fill pts vector w/ corners of tightly-binding text box
    for i in range(len(lFilters)):
        thisPoint = (lFilters[i].x, lFilters[i].y)
        nextPoint = [lFilters[i].x, 0]
        if i > 0:
            AddWavies(pts[-1], thisPoint, pts, HWAVEHEIGHT, HWAVEINTERVAL)
        pts.append(thisPoint)
        nextPoint[1] = finalY if (i == len(lFilters) - 1) else lFilters[i + 1].y
        np = (nextPoint[0], nextPoint[1])
        AddWavies(pts[-1], np, pts, VWAVEHEIGHT, VWAVEINTERVAL)
        pts.append(np)

    for i in range(len(rFilters) - 1, -1, -1):
        thisPoint = (rFilters[i].x, lastY)
        AddWavies(pts[-1], thisPoint, pts, HWAVEHEIGHT, HWAVEINTERVAL)
        pts.append(thisPoint)
        nextPoint = (thisPoint[0], rFilters[i].y)
        lastY = nextPoint[1]
        AddWavies(pts[-1], nextPoint, pts, VWAVEHEIGHT, VWAVEINTERVAL)
        pts.append(nextPoint)

    AddWavies(pts[-1], pts[0], pts, HWAVEHEIGHT, HWAVEINTERVAL)
    # original does not append pts[0] again; CBeta closed handles closure
    return pts


def build_woodring_cloud(fInfo: FormatInfoLike, fontI: FontInfoLike, rng: random.Random = None) -> List[Point]:
    # rng kept for API compatibility; original construction does not random-permute here.
    return CreateBalloonSplinePoints(fInfo, fontI)


def BreakSpline(spline: CSpline, x: int, y: int, oFactor: float) -> None:
    """Port of BreakSpline from balloon.cpp. Mutates spline to open with tail gap."""
    nCps = len(spline.cps)
    if nCps < 2 or not spline.bezpts:
        return
    gapwidth = int((80 + 0) * oFactor)  # original: 80 + (int)(randfloat() * 15)
    left = (x - gapwidth, y)

    leftNearest, leftKnotIndex = spline.ClosestPoint(left)
    rightNearest, rightKnotIndex = spline.WalkHorizontalDistance(leftNearest, leftKnotIndex, leftNearest[0] + 2 * gapwidth)

    newCps: List[Point] = [(0, 0)] * (nCps + 2)
    newCps[0] = rightNearest
    for i in range(1, nCps + 1):
        newCps[i] = spline.cps[(rightKnotIndex + i - 2 + nCps) % nCps]
    nCpsNew = nCps + 2 - ((rightKnotIndex - leftKnotIndex + nCps) % nCps)
    if nCpsNew < 2:
        nCpsNew = 2
    if nCpsNew > len(newCps):
        nCpsNew = len(newCps)
    newCps[nCpsNew - 1] = leftNearest

    spline.cps = newCps[:nCpsNew]
    spline.closed = False
    spline.bezpts = []
    spline.ComputeBezpts()


def _arc_points(p1: Point, p2: Point, alt: int, steps: int = 8) -> List[Point]:
    # Approximate CArc used by AddArrow (quadratic bulge arc).
    if steps < 2:
        return [p1, p2]
    mx = (p1[0] + p2[0]) / 2.0
    my = (p1[1] + p2[1]) / 2.0
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-6:
        return [p1, p2]
    nx = -dy / dist
    ny = dx / dist
    cx = mx + nx * alt
    cy = my + ny * alt
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) * (1 - t) * p1[0] + 2 * (1 - t) * t * cx + t * t * p2[0]
        y = (1 - t) * (1 - t) * p1[1] + 2 * (1 - t) * t * cy + t * t * p2[1]
        pts.append((int(round(x)), int(round(y))))
    return pts


def build_normal_balloon_shape(fInfo: FormatInfoLike, fontI: FontInfoLike, *, tail_tip: Point, bbox_left: int, bbox_top: int, speaker_arrow_x: int, route_left: int, route_right: int) -> List[Point]:
    # Build normal woodring balloon outline (spline + tail arc) closer to original.
    # Coordinates are screen coords. Local spline y is inverted: local_y = (bbox_top + 10) - screen_y.
    cps = CreateBalloonSplinePoints(fInfo, fontI)
    if len(cps) < 3:
        return [(bbox_left, bbox_top), (bbox_left+10, bbox_top), (bbox_left+10, bbox_top+10)]
    spline = CBeta(cps, True)

    xbreak = int((route_left + route_right) / 2)
    local_bottom = min(p[1] for p in cps)
    cloud_bottom_screen = (bbox_top + 10) - local_bottom

    tip_screen_y = tail_tip[1]
    if cloud_bottom_screen - tip_screen_y < MINTAILHEIGHT:
        tip_screen_y = cloud_bottom_screen - MINTAILHEIGHT
    top2 = (xbreak, cloud_bottom_screen)
    bottom2 = (tail_tip[0], tip_screen_y)
    dx = top2[0] - bottom2[0]
    dy = top2[1] - bottom2[1]
    ang = math.atan2(dy, dx) if (dx != 0 or dy != 0) else math.pi / 2
    if abs(ang) - math.pi / 2.0 > math.pi / 4.0:
        if ang > 3 * math.pi / 4.0:
            ang = 3 * math.pi / 4.0
        else:
            ang = math.pi / 4.0
        heightDelta = top2[1] - bottom2[1]
        xbreak = int(math.cos(ang) * heightDelta + bottom2[0])

    oFactor = 1.0
    try:
        BreakSpline(spline, int(xbreak), int(local_bottom), oFactor)
    except Exception:
        spline = CBeta(cps, True)

    bez = spline.bezpts if spline.bezpts else cps
    screen_pts = [(int(px), int((bbox_top + 10) - py)) for px, py in bez]

    if len(screen_pts) >= 2:
        left = screen_pts[-1]
        right = screen_pts[0]
        tailLen = point_dist(((left[0] + right[0]) / 2.0, (left[1] + right[1]) / 2.0), (float(bottom2[0]), float(bottom2[1])))
        alt = int(0.05 * tailLen)
        sign = 1 if bottom2[0] > left[0] else -1
        arc1 = _arc_points(left, (int(bottom2[0]), int(bottom2[1])), sign * alt, steps=6)
        arc2 = _arc_points((int(bottom2[0]), int(bottom2[1])), right, -sign * alt, steps=6)
        outline = list(screen_pts) + arc1[1:] + arc2[1:-1]
        return outline
    return screen_pts


def build_normal_balloon_bezpts(fInfo: FormatInfoLike, fontI: FontInfoLike, break_x: int | None = None, break_y: int | None = None, oFactor: float = 1.0) -> List[Point]:
    """Build CBeta spline for normal woodring; optionally break for tail."""
    cps = CreateBalloonSplinePoints(fInfo, fontI)
    if len(cps) < 3:
        return cps
    spline = CBeta(cps, True)
    if break_x is not None:
        try:
            if break_y is None:
                break_y = min(p[1] for p in cps)
            BreakSpline(spline, int(break_x), int(break_y), oFactor)
        except Exception:
            spline = CBeta(cps, True)
    return spline.bezpts if spline.bezpts else cps
