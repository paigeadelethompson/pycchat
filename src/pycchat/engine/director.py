from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..assets.avb import AvatarAsset, BackdropAsset, BodyRec, FaceRec, TorsoRec, get_pose_image
from ..assets.store import AssetStore
from .emotion import EmotionResult, EM_NEUTRAL, NEMOTIONS

PI = math.pi


def subtract_angles(a: float, b: float) -> float:
    # smallest signed-ish angular difference on circle (matches C subtract_angles behavior roughly)
    d = (a - b) % (2 * PI)
    if d > PI:
        d -= 2 * PI
    return d


@dataclass
class ActorState:
    speaker: str
    avatar_name: str
    side: str = 'left'  # 'left' or 'right'
    flip: bool = False
    last_body: int = -1
    last_torso: int = -1


@dataclass
class PoseChoice:
    kind: str  # 'simple' or 'complex'
    body_index: Optional[int] = None
    face_index: Optional[int] = None
    torso_index: Optional[int] = None
    pose_image: object = None  # PIL image
    head_image: object = None
    torso_image: object = None
    face_rec: Optional[FaceRec] = None
    torso_rec: Optional[TorsoRec] = None
    body_rec: Optional[BodyRec] = None
    # face anchor within composed image (x,y), for balloon tail targeting
    face_anchor: Optional[Tuple[int, int]] = None


def pick_simple_pose(av: AvatarAsset, emotion: float, intensity: float, last_body: int = -1) -> Tuple[Optional[int], Optional[BodyRec]]:
    """Port of CAvatarSimple::GetBodyFromEmotion."""
    if not av.bodies:
        return None, None
    nearest_angle = 3 * PI
    intensity_of_nearest = 2.0
    nearest_i = -1
    for i in range(len(av.bodies)):
        index = (last_body + 1 + i) % len(av.bodies)
        rec = av.bodies[index]
        if rec.emotion > 7:  # gesture/non-wheel poses in this search
            continue
        this_angle = abs(subtract_angles(rec.emotion, emotion))
        is_first_neutral = (rec.emotion == EM_NEUTRAL and rec.intensity == 0.0 and nearest_i == -1)
        if this_angle < (PI / NEMOTIONS) or is_first_neutral:
            if is_first_neutral and intensity > 0.0:
                delta_i = 1.5
            else:
                delta_i = abs(intensity - rec.intensity)
            if delta_i < intensity_of_nearest:
                nearest_angle = this_angle
                intensity_of_nearest = delta_i
                nearest_i = index
    if nearest_i < 0:
        # fallback: try any non-gesture
        for i, rec in enumerate(av.bodies):
            if rec.emotion <= 7 or rec.emotion == EM_NEUTRAL:
                nearest_i = i
                break
    if nearest_i < 0:
        nearest_i = 0
    return nearest_i, av.bodies[nearest_i]


def pick_complex_pose(av: AvatarAsset, emotion: float, intensity: float, last_torso: int = -1) -> Tuple[Optional[int], Optional[int], Optional[FaceRec], Optional[TorsoRec]]:
    """Port of CAvatarComplex::GetBodyFromEmotion / GetHeadAndBodyFromEmotion."""
    if not av.faces or not av.torsos:
        return None, None, None, None
    # face selection
    nearest_angle = 3 * PI
    intensity_of_nearest = 2.0
    f_index = 0
    if emotion <= 2 * PI:
        for i, rec in enumerate(av.faces):
            this_angle = abs(subtract_angles(rec.emotion, emotion))
            if this_angle <= nearest_angle:
                delta_i = abs(intensity - rec.intensity)
                if this_angle == nearest_angle and delta_i >= intensity_of_nearest:
                    continue
                nearest_angle = this_angle
                intensity_of_nearest = delta_i
                f_index = i
    else:
        # gesture/emotion out of wheel range - try to find matching face by emotion value
        for i, rec in enumerate(av.faces):
            if rec.emotion == emotion:
                f_index = i
                break

    # torso selection
    intensity_of_nearest = 2.0
    t_index = 0
    found = False
    for i in range(len(av.torsos)):
        index = (last_torso + 1 + i) % len(av.torsos)
        rec = av.torsos[index]
        if rec.emotion > 7:
            continue
        this_angle = abs(subtract_angles(rec.emotion, emotion))
        if this_angle < (PI / NEMOTIONS) or (rec.emotion == EM_NEUTRAL and rec.intensity == 0):
            delta_i = abs(intensity - rec.intensity)
            if delta_i < intensity_of_nearest:
                intensity_of_nearest = delta_i
                t_index = index
                found = True
    if not found:
        # fallback: neutral torso
        for i, rec in enumerate(av.torsos):
            if rec.emotion == EM_NEUTRAL:
                t_index = i
                found = True
                break
        if not found:
            t_index = 0
    return f_index, t_index, av.faces[f_index], av.torsos[t_index]


def choose_pose(av: AvatarAsset, emotion: float, intensity: float, state: Optional[ActorState] = None) -> PoseChoice:
    # Complex avatar (has faces+torsos)
    if av.faces and av.torsos:
        last_torso = state.last_torso if state else -1
        f_idx, t_idx, f_rec, t_rec = pick_complex_pose(av, emotion, intensity, last_torso)
        head_img = get_pose_image(av, f_rec.pose_id) if f_rec else None
        torso_img = get_pose_image(av, t_rec.pose_id) if t_rec else None
        if state is not None and t_idx is not None:
            state.last_torso = t_idx
        return PoseChoice(kind='complex', face_index=f_idx, torso_index=t_idx, head_image=head_img, torso_image=torso_img, face_rec=f_rec, torso_rec=t_rec)
    # Simple avatar
    last_body = state.last_body if state else -1
    b_idx, b_rec = pick_simple_pose(av, emotion, intensity, last_body)
    pose_img = get_pose_image(av, b_rec.pose_id) if b_rec else None
    if state is not None and b_idx is not None:
        state.last_body = b_idx
    face_anchor = None
    if b_rec and pose_img is not None:
        # bodyRec.faceX/faceY are in avatar image coordinates (from original source)
        face_anchor = (int(b_rec.face_x), int(b_rec.face_y))
    return PoseChoice(kind='simple', body_index=b_idx, pose_image=pose_img, body_rec=b_rec, face_anchor=face_anchor)


def compose_complex_image(choice: PoseChoice):
    """Compose head+torso into a single image using face/torso placement records.

    Based on original CAvatarComplex drawing logic: torso is base, face is placed
    at torso (cx,cy) with face delta offsets.
    Returns (image, face_anchor_in_image).
    """
    from PIL import Image
    head = choice.head_image
    torso = choice.torso_image
    f = choice.face_rec
    t = choice.torso_rec
    if torso is None and head is None:
        return None, None
    if torso is None:
        return torso, (torso.size[0] // 2, torso.size[1] // 4)
    if head is None or f is None or t is None:
        return torso, (torso.size[0] // 2, torso.size[1] // 4)
    torso = torso.convert('RGBA')
    head = head.convert('RGBA')
    # Compute placement similar to source: xOffset = torso.cx + face.delta_cx - face.cx; yOffset = torso.cy + face.delta_cy - face.cy
    x_off = int(t.cx + f.delta_cx - f.cx)
    y_off = int(t.cy + f.delta_cy - f.cy)
    left = min(0, x_off)
    top = min(0, y_off)
    right = max(torso.size[0], x_off + head.size[0])
    bottom = max(torso.size[1], y_off + head.size[1])
    w = max(1, right - left)
    h = max(1, bottom - top)
    canvas = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    canvas.alpha_composite(torso, (-left, -top))
    canvas.alpha_composite(head, (x_off - left, y_off - top))
    # face anchor: use face record's point within head, mapped into composed image
    face_ax = int(x_off - left + (f.x if f.x else head.size[0] // 2))
    face_ay = int(y_off - top + (f.y if f.y else head.size[1] // 3))
    return canvas, (face_ax, face_ay)
