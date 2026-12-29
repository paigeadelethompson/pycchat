from __future__ import annotations

import logging
import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from PIL import Image

log = logging.getLogger(__name__)

from ..assets.store import get_font_path
from ..assets.avb import AvatarAsset, BackdropAsset, get_pose_image
from ..engine.director import ActorState, choose_pose, compose_complex_image
from ..engine.emotion import EM_SHOUT
from ..engine.balloon_layout import BalloonState, Rect, get_balloon_rect, layout_balloon as layout_balloon_state
from ..engine.emotion import EmotionResult, infer_emotion
from ..engine.textlayout import break_into_lines, CFontInfo, draw_formatted_text, FontInfo as TLFontInfo
from ..engine.ordering import BodyRecord, Historesis, order_avatars, update_historesis
from .canvas import PILCanvas

class _LegacyCanvas:
    def __init__(self, image, draw):
        self.image = image
        self.draw = draw
        self.width, self.height = image.size
        self.info = getattr(image, 'info', {})
    def rectangle(self, xy, *, fill=None, outline=None, width=1):
        self.draw.rectangle(list(xy), fill=fill, outline=outline, width=width)
    def line(self, xy, *, fill=(0,0,0,255), width=1, joint=None):
        kwargs=dict(fill=fill,width=width)
        if joint is not None: kwargs['joint']=joint
        self.draw.line(list(xy), **kwargs)
    def polygon(self, points, *, fill=None, outline=None):
        if outline is None: self.draw.polygon(list(points), fill=fill)
        else: self.draw.polygon(list(points), fill=fill, outline=outline)
    def ellipse(self, xy, *, fill=None, outline=None, width=1):
        self.draw.ellipse(list(xy), fill=fill, outline=outline, width=width)
    def text(self, xy, text, *, font, fill=(0,0,0,255)):
        self.draw.text(xy, text, font=font, fill=fill)
    def textbbox(self, xy, text, *, font):
        return self.draw.textbbox(xy, text, font=font)
    def textbbox_compat(self, xy, text, font):
        return self.draw.textbbox(xy, text, font=font)

from .woodring import build_woodring_cloud, FormatInfoLike, FontInfoLike, CCardinal, CBeta, build_normal_balloon_bezpts, build_normal_balloon_shape
from ..models import Message, Panel, Strip


def _load_font(size: int, canvas: PILCanvas | None = None):
    fp = get_font_path()
    c = canvas or PILCanvas.create(1, 1)
    if not fp:
        raise RuntimeError("Bundled Comic Sans font not found (no fallback; original metrics require bundled font)")
    try:
        return c.load_font(str(fp), size=size)
    except Exception:
        log.exception("Failed to load bundled font %s", fp)
        raise


def _text_wrap(canvas, text: str, font, max_width: int) -> List[str]:
    text = (text or '').replace('\r\n', '\n').replace('\r', '\n')
    paras = text.split('\n')
    lines: List[str] = []
    for para in paras:
        words = para.split()
        if not words:
            lines.append('')
            continue
        cur = words[0]
        for w in words[1:]:
            trial = cur + ' ' + w
            bbox = canvas.textbbox((0,0), trial, font=font)
            if bbox[2] - bbox[0] <= max_width:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    if not lines:
        lines = ['']
    # hard-wrap very long single words
    out: List[str] = []
    for line in lines:
        if not line:
            out.append(line)
            continue
        while True:
            bbox = canvas.textbbox((0,0), line, font=font)
            if bbox[2] - bbox[0] <= max_width or len(line) <= 1:
                out.append(line)
                break
            # split
            cut = len(line) - 1
            for i in range(1, len(line)):
                bb = canvas.textbbox((0,0), line[:i], font=font)
                if bb[2]-bb[0] > max_width:
                    cut = max(1, i-1)
                    break
            out.append(line[:cut])
            line = line[cut:]
    return out


def _measure_lines(canvas, lines: List[str], font) -> Tuple[int, int, int]:
    max_w = 0
    total_h = 0
    line_h = 0
    for line in lines:
        bbox = canvas.textbbox((0,0), line or ' ', font=font)
        w = bbox[2]-bbox[0]
        h = bbox[3]-bbox[1]
        max_w = max(max_w, w)
        line_h = max(line_h, h)
    line_h = max(line_h, font.size if hasattr(font,'size') else 14) + 4
    total_h = line_h * max(1, len(lines))
    return max_w, total_h, line_h


@dataclass
class Balloon:
    text: str
    speaker: str
    x: int
    y: int
    w: int
    h: int
    tail_x: int
    tail_y: int
    tail_dir: str = 'down'  # down-left/down-right
    is_shout: bool = False
    is_whisper: bool = False
    is_think: bool = False
    is_action: bool = False
    mode: str = 'say'
    route_left: int = 0
    route_right: int = 0
    # GDI-SPECIFIC: DrawFormattedText/URL hit-test result (CDWordArray link ranges).
    url_hits: list = field(default_factory=list)
    # Original-shaped geometry (ComputeCloudBBox/GetCloudBBox trueBox in panel coords).
    true_box: tuple | None = None


def _cloud_points(x, y, w, h, wobble=0.12, seed=0):
    """Build a woodring-like cloud control polygon around rect."""
    rng = random.Random(seed)
    cx, cy = x+w/2, y+h/2
    rx, ry = w/2, h/2
    n = max(18, (w+h)//18)
    pts = []
    for i in range(n):
        ang = 2*math.pi*i/n
        # rounded-rect-ish radius with slight wobble
        cos_a = math.cos(ang); sin_a = math.sin(ang)
        rr = 1.0 / (((abs(cos_a)/(rx+1e-6))**2.6 + (abs(sin_a)/(ry+1e-6))**2.6) ** (1/2.6))
        rr *= (1.0 + (rng.random()*2-1)*wobble)
        pts.append((cx + cos_a*rr, cy + sin_a*rr))
    return pts


def _build_format_info(canvas, lines, font, x, y, w, h):
    widths = []
    lefts = []
    maxw = 0
    for line in lines:
        bbox = canvas.textbbox((0,0), line or ' ', font=font)
        lw = bbox[2]-bbox[0]
        widths.append(lw)
        maxw = max(maxw, lw)
    for lw in widths:
        lefts.append(x + (w - lw)//2)
    # y in original is top baseline; we use top of text area
    top = y + 10
    fi = FormatInfoLike(
        nLines=len(lines),
        bbox_left=x+10,
        bbox_top=top,
        bbox_right=x+10+maxw,
        bbox_bottom=top + len(lines)*max(18, getattr(font,'size',14)+4),
        iMaxWidth=maxw,
        rgiLeftX=lefts,
        rgiWidths=widths,
    )
    return fi


# GDI-SPECIFIC (original drawing): Comic Chat drew balloons/text via Win32 GDI (CDC/CPen/CBrush/
# BeginPath/EndPath/StrokeAndFillPath, dashed pens, nimbus pen, TextOut/DrawFormattedText).
# This renderer draws the same logical shapes with PIL primitives via the Canvas backend.
def draw_balloon(canvas_or_img, balloon_or_draw=None, font_or_balloon=None, font=None) -> None:
    # Canvas API: draw_balloon(canvas, balloon, font)
    # Legacy API:  draw_balloon(img, draw, balloon, font)
    if font is None and hasattr(canvas_or_img, 'textbbox'):
        canvas = canvas_or_img
        balloon = balloon_or_draw
        font = font_or_balloon
    else:
        # legacy
        img = canvas_or_img
        draw = balloon_or_draw
        balloon = font_or_balloon
        canvas = _LegacyCanvas(img, draw)
    draw = canvas
    img = getattr(canvas, 'image', None)
    if img is None:
        class _Img:
            size = (canvas.width, canvas.height)
        img = _Img()

    x,y,w,h = balloon.x, balloon.y, balloon.w, balloon.h
    tail_base_left = balloon.tail_x - 12
    tail_base_right = balloon.tail_x + 12
    tail_tip = (balloon.tail_x, min(img.size[1]-5, balloon.tail_y))
    base_y = y + h - 2
    tail_poly = [(tail_base_left, base_y), (tail_base_right, base_y), tail_tip]

    # CBWoodringNormal capitalizes text (original: Capitalize(m_str))
    text = (balloon.text or "")
    try:
        text = text.upper()
    except Exception:
        pass
    # GDI-SPECIFIC: original used CFontInfo (TEXTMETRIC/logfont metrics) + BreakIntoLines/FormatInfo.
    fontI_c = CFontInfo.from_canvas_font(draw, font)
    line_h = max(1, fontI_c.lineHeight)
    fi_layout = break_into_lines(draw, font, max(10, w-28), text)
    lines = list(fi_layout.rgszStarts) if fi_layout.rgszStarts else [""]
    # keep FormatInfo widths/offsets for draw/hit-test; compute height from GDI-like lineHeight
    th = line_h * max(1, len(lines))

    if balloon.is_think:
        # CBWoodringThink-style: normal cloud + tail shape, then thought bubbles
        try:
            fi = _build_format_info(draw, lines, font, x, y, w, h)
            fontI = FontInfoLike(lineHeight=line_h, topOffset=fontI_c.topOffset, baseAdd=fontI_c.baseAdd)
            route_left = balloon.route_left if (balloon.route_left or balloon.route_right) else x + w//4
            route_right = balloon.route_right if (balloon.route_left or balloon.route_right) else x + 3*w//4
            pts = build_normal_balloon_shape(fi, fontI, tail_tip=tail_tip, bbox_left=x, bbox_top=y, speaker_arrow_x=balloon.tail_x, route_left=route_left, route_right=route_right)
        except Exception:
            log.exception("Woodring think cloud generation failed (no fallback; original algorithm required)")
            raise
        # GDI-SPECIFIC: original used white "nimbus" pen + black pen/path stroke (GDI paths).
        # Normal cloud body (same as normal) + thought bubbles to speaker.
        draw.polygon(pts, fill='white')
        draw.line(pts + [pts[0]], fill='white', width=4, joint='curve')
        draw.line(pts + [pts[0]], fill='black', width=2, joint='curve')
        bx = balloon.tail_x
        by = y + h
        for r, offy, offx in [(7, 10, 0), (5, 24, -4), (3, 36, -8)]:
            yy = min(img.size[1] - r - 1, by + offy)
            draw.ellipse([bx + offx - r, yy - r, bx + offx + r, yy + r], fill='white', outline='black', width=1)
    elif balloon.is_action:
        draw.rectangle([x, y, x + w, y + h], fill='white', outline='black', width=2)
    elif balloon.is_whisper:
        # CBWoodringWhisper-style: normal woodring shape, dashed outline
        try:
            fi = _build_format_info(draw, lines, font, x, y, w, h)
            fontI = FontInfoLike(lineHeight=line_h, topOffset=fontI_c.topOffset, baseAdd=fontI_c.baseAdd)
            route_left = balloon.route_left if (balloon.route_left or balloon.route_right) else x + w//4
            route_right = balloon.route_right if (balloon.route_left or balloon.route_right) else x + 3*w//4
            pts = build_normal_balloon_shape(fi, fontI, tail_tip=tail_tip, bbox_left=x, bbox_top=y, speaker_arrow_x=balloon.tail_x, route_left=route_left, route_right=route_right)
        except Exception:
            log.exception("Woodring whisper cloud generation failed (no fallback; original algorithm required)")
            raise
        # GDI-SPECIFIC: original whisper used dashed GDI pen (byteDashed/nimbusPen + StrokeAndFillPath).
        # Original: nimbus (thick white) then dashed black stroke.
        draw.polygon(pts, fill='white')
        draw.line(pts + [pts[0]], fill='white', width=4, joint='curve')
        dash = 10
        gap = 6
        # dashed stroke along polygon edges
        for i in range(len(pts)):
            p1 = pts[i]
            p2 = pts[(i + 1) % len(pts)]
            x1,y1 = p1; x2,y2 = p2
            dx,dy = x2-x1, y2-y1
            seglen = math.hypot(dx,dy)
            if seglen <= 0:
                continue
            ux,uy = dx/seglen, dy/seglen
            pos = 0.0
            draw_on = True
            step = dash
            while pos < seglen:
                npos = min(seglen, pos + (dash if draw_on else gap))
                if draw_on:
                    ax,ay = x1+ux*pos, y1+uy*pos
                    bx_,by_ = x1+ux*npos, y1+uy*npos
                    draw.line([(ax,ay),(bx_,by_)], fill='black', width=1)
                pos = npos
                draw_on = not draw_on
    else:
        # CBWoodringNormal-style: ported CBeta cloud geometry with tail break/arcs
        try:
            fi = _build_format_info(draw, lines, font, x, y, w, h)
            fontI = FontInfoLike(lineHeight=line_h, topOffset=fontI_c.topOffset, baseAdd=fontI_c.baseAdd)
            route_left = balloon.route_left if (balloon.route_left or balloon.route_right) else x + w//4
            route_right = balloon.route_right if (balloon.route_left or balloon.route_right) else x + 3*w//4
            pts = build_normal_balloon_shape(fi, fontI, tail_tip=tail_tip, bbox_left=x, bbox_top=y, speaker_arrow_x=balloon.tail_x, route_left=route_left, route_right=route_right)
            if len(pts) < 3:
                raise ValueError("empty woodring spline")
            # Original: white nimbus under-stroke then black stroke/fill.
            draw.polygon(pts, fill='white')
            draw.line(pts + [pts[0]], fill='white', width=4, joint='curve')
            draw.line(pts + [pts[0]], fill='black', width=2, joint='curve')
        except Exception:
            log.exception("Woodring normal cloud generation failed (no fallback; original algorithm required)")
            raise

    # Original ComputeCloudBBox/GetCloudBBox: true cloud bbox from spline points.
    pts_local = locals().get('pts')
    if pts_local:
        xs = [p[0] for p in pts_local]
        ys = [p[1] for p in pts_local]
        balloon.true_box = (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))
        # Original: balloon->GetCloudBBox(&balloon->m_routeRgn);
        balloon.route_left = int(balloon.true_box[0])
        balloon.route_right = int(balloon.true_box[2])

    # GDI-SPECIFIC: original drew text with CDC::TextOut/DrawFormattedText using CFontInfo metrics
    # and CDWordArray formatting runs (links/URL hit-test ranges).
    ty = y + max(4, (h - th) // 2)
    balloon.url_hits = []
    for li, line in enumerate(lines):
        line_off = fi_layout.rgiStartOffsets[li] if li < len(fi_layout.rgiStartOffsets) else 0
        bbox = draw.textbbox((0,0), line, font=font)
        tw = bbox[2]-bbox[0]
        tx = x + (w - tw) // 2
        line_fmt = None
        if fi_layout.formatting:
            # Pull formatting runs for this line (offsets relative to line start).
            line_fmt = []
            for r in fi_layout.formatting:
                ro = int(r.offset) - int(line_off)
                if 0 <= ro <= len(line):
                    line_fmt.append(type(r)(offset=ro, format=r.format))
                elif ro < 0:
                    # run started before line; keep active format at line start
                    line_fmt.append(type(r)(offset=0, format=r.format))
            if not line_fmt:
                line_fmt = None
        hits = draw_formatted_text(draw, tx, ty, line, line_fmt, font, fill='black')
        for hhit in hits:
            hhit["start"] += line_off
            hhit["end"] += line_off
            balloon.url_hits.append(hhit)
        ty += line_h


def _pick_avatar_for_speaker(speaker: str, store, assignments: Dict[str, str], rng: random.Random) -> Optional[AvatarAsset]:
    key = speaker.lower()
    if key in assignments:
        av = store.get_avatar(assignments[key])
        if av:
            return av
    # deterministic assignment based on existing pool
    names = store.list_avatars()
    if not names:
        return None
    # stable pick by hash of speaker
    idx = sum(ord(c) for c in speaker) % len(names)
    # avoid collisions when possible
    used = set(assignments.values())
    for offset in range(len(names)):
        cand = names[(idx + offset) % len(names)]
        if cand not in used or len(used) >= len(names):
            assignments[key] = cand
            return store.get_avatar(cand)
    assignments[key] = names[idx]
    return store.get_avatar(names[idx])



def _capitalize_for_shout(text: str) -> str:
    # Original balloon.cpp Capitalize() uppercased text for shout balloons.
    return (text or "").upper()



def render_panel_image(messages: List[Message], store, *, background: str | None = None, panel_size: Tuple[int,int]=(640, 420), rng: Optional[random.Random]=None, character_map: Optional[Dict[str,str]] = None, hist: Optional[Dict[str, Historesis]] = None, canvas: PILCanvas | None = None) -> Image.Image:
    rng = rng or random.Random(0)
    W,H = panel_size
    canvas = canvas or PILCanvas.create(W, H, (255,255,255,255))

    # background
    bd = store.get_backdrop(background) if background else None
    if bd is None:
        bd = store.random_backdrop(rng)
    if bd and bd.image:
        bg = canvas.scale_to_cover(bd.image, W, H)
        canvas.paste(bg, (0,0))
    else:
        canvas.rectangle([0,0,W,H], fill=(235,235,235,255))

    # assign actors (stable by speaker)
    assignments: Dict[str,str] = {}
    if character_map:
        for k,v in character_map.items():
            assignments[k.lower()] = v.lower()
    actor_states: Dict[str, ActorState] = {}
    order: List[str] = []
    for m in messages:
        k = m.speaker.lower()
        if k not in actor_states:
            av_name = m.character.lower() if m.character else None
            if av_name:
                assignments[k] = av_name
            av = _pick_avatar_for_speaker(m.speaker, store, assignments, rng)
            avn = assignments.get(k, (av.name.lower() if av and av.name else 'unknown'))
            actor_states[k] = ActorState(speaker=m.speaker, avatar_name=avn, side='left', flip=False)
            order.append(k)

    # Order avatars (ported from panel.cpp OrderAvatars/DoGreedyOrdering/UpdateHistoresis)
    hist = hist if hist is not None else {}
    talk_to_map: Dict[str, List[str]] = {}
    for m in messages:
        if getattr(m, 'talk_to', None):
            talk_to_map[m.speaker.lower()] = [str(x).lower() for x in (m.talk_to or [])]
    records = [BodyRecord(avatar_key=k, requested=True, talk_to=talk_to_map.get(k, [])) for k in order[:5]]
    if records:
        records = order_avatars(records, hist)
        update_historesis(records, hist)
    visible = [r.avatar_key for r in records[:3]]
    for i, r in enumerate(records):
        if r.avatar_key in actor_states:
            actor_states[r.avatar_key].side = 'left' if i < max(1, len(records)//2) else 'right'
            actor_states[r.avatar_key].flip = bool(r.flip)
    font = _load_font(16, canvas)
    name_font = _load_font(12, canvas)

    # last emotion per speaker
    last_emotion: Dict[str, EmotionResult] = {}
    for m in messages:
        last_emotion[m.speaker.lower()] = infer_emotion(m.text, m.emotion)

    # --- Layout avatars (inspired by CUnitPanel::LayoutAvatars) ---
    items = []
    for k in visible:
        st = actor_states[k]
        av = store.get_avatar(st.avatar_name)
        if not av:
            continue
        emo = last_emotion.get(k)
        emoval = emo.emotion if emo else 0.0
        inten = emo.intensity if emo else 0.0
        choice = choose_pose(av, emoval, inten, st)
        if choice.kind == 'simple':
            pose_img = choice.pose_image
            face_anchor = choice.face_anchor
        else:
            pose_img, face_anchor = compose_complex_image(choice)
        if pose_img is None:
            # No silent fallback: if pose selection/composition failed, surface error.
            for p in av.poses:
                pi = get_pose_image(av, p.pose_id)
                if pi:
                    pose_img = pi
                    log.warning("Pose selection returned no image for %s; used first decodable pose", st.avatar_name)
                    break
        if pose_img is None:
            raise RuntimeError(f"No decodable pose image for avatar {st.avatar_name}")
        pose_img = pose_img.convert('RGBA')
        if face_anchor is None:
            face_anchor = (pose_img.size[0]//2, pose_img.size[1]//4)
        items.append({'key':k, 'state':st, 'img':pose_img, 'face_anchor':face_anchor})

    # Compute sizes similar to original: scale to fit bottom area, center with margins
    bottom_area_top = H // 2
    max_body_height = int(H / 1.9)
    min_margin = 10
    sizes = []
    max_norm = 1
    for it in items:
        w0,h0 = it['img'].size
        norm_h = h0
        sizes.append({'w0':w0,'h0':h0,'norm':norm_h,'head_h':h0//2})
        max_norm = max(max_norm, norm_h)
    bdy_width = 0
    for i,it in enumerate(items):
        s = sizes[i]
        new_h = int(round(max_body_height * (s['norm'] / max_norm)))
        scale = new_h / max(1, s['h0'])
        s['h'] = max(1, int(round(s['h0']*scale)))
        s['w'] = max(1, int(round(s['w0']*scale)))
        s['scale'] = scale
        bdy_width += s['w']
    sum_width = bdy_width + (len(items)+1)*min_margin
    zoom = 1.0
    if sum_width > W-10 and sum_width > 0:
        reduction = (W-10) / sum_width
        bdy_width = 0
        for s in sizes:
            s['h'] = max(1, int(round(s['h']*reduction)))
            s['w'] = max(1, int(round(s['w']*reduction)))
            s['scale'] = s['scale']*reduction
            bdy_width += s['w']
        sum_width = bdy_width + (len(items)+1)*min_margin
    margin = max(10, (W - bdy_width) // (len(items)+1)) if items else 10
    x_offset = margin

    char_bounds: Dict[str, Tuple[int,int,int,int]] = {}
    char_face: Dict[str, Tuple[int,int]] = {}
    for i,it in enumerate(items):
        s = sizes[i]
        st = it['state']
        pose_img = canvas.resize_image(it['img'], (s['w'], s['h']))
        face_anchor = it['face_anchor']
        # original flips by m_flip; we flip right-side characters to face left
        if st.flip:
            pose_img = pose_img.transpose(Image.FLIP_LEFT_RIGHT)
            ax = s['w'] - int(face_anchor[0]*s['scale'])
        else:
            ax = int(face_anchor[0]*s['scale'])
        ay = int(face_anchor[1]*s['scale'])
        px = x_offset
        py = H - 18 - s['h']
        if py < bottom_area_top - 20:
            py = max(40, bottom_area_top - 20)
        canvas.alpha_composite(pose_img, (px, py))
        char_bounds[it['key']] = (px, py, s['w'], s['h'])
        char_face[it['key']] = (px + ax, py + ay)
        # name label
        name = st.speaker
        bbox = canvas.textbbox((0,0), name, font=name_font)
        nwid = bbox[2]-bbox[0]
        lx = px + s['w']//2
        canvas.rectangle([lx-nwid//2-3, H-16, lx+nwid//2+3, H-2], fill=(255,255,255,220))
        canvas.text((lx-nwid//2, H-16), name, font=name_font, fill='black')
        x_offset += s['w'] + margin

    # --- Balloons (ported from panel.cpp layout flow) ---
    free_rect = get_balloon_rect(W, H, has_border=True, border_width=0)
    metas = []
    for mi, m in enumerate(messages):
        k = m.speaker.lower()
        emo = infer_emotion(m.text, m.emotion)
        anchor = None
        if k in char_face:
            anchor = char_face[k]
        elif k in char_bounds:
            px,py,nw,nh = char_bounds[k]
            anchor = (px + nw//2, py + nh//4)
        else:
            anchor = (W//2, H//2)
        mode = (getattr(m, 'mode', None) or ('action' if m.action else 'say')).lower()
        is_shout = (emo.emotion == EM_SHOUT or emo.label == 'shout' or mode == 'shout')
        is_whisper = mode == 'whisper'
        is_think = mode == 'think'
        is_action = mode == 'action' or m.action
        # Original CBWoodringNormal capitalizes all balloon text.
        text = (m.text or "").upper()
        # Measured text metrics (original used GDI GetTextExtent/AreaEstimate/WidestWord).
        line_h = (font.getbbox('Ay')[3] - font.getbbox('Ay')[1] + 6) if hasattr(font, 'getbbox') else 18
        space_w = max(1, canvas.textbbox((0,0), ' ', font=font)[2] - canvas.textbbox((0,0), ' ', font=font)[0])
        words = text.split() or ['']
        widest_word = 0
        text_len_px = 0
        for wi, w in enumerate(words):
            ww = max(0, canvas.textbbox((0,0), w, font=font)[2] - canvas.textbbox((0,0), w, font=font)[0])
            widest_word = max(widest_word, ww)
            text_len_px += ww + (space_w if wi else 0)
        area = max(1, text_len_px * max(1, line_h))
        metas.append({'anchor': anchor, 'is_shout': is_shout, 'is_whisper': is_whisper, 'is_think': is_think, 'is_action': is_action, 'text': text, 'speaker': m.speaker, 'mode': mode, 'line_h': line_h, 'widest_word': widest_word, 'text_len_px': text_len_px, 'area': area})

    # Layout pass (original LayoutBalloons/LayoutBalloon flow)
    states = []
    for meta in metas:
        stt = BalloonState(
            text=meta['text'],
            speaker_arrow_x=int(meta['anchor'][0]),
            speaker_left=int(meta['anchor'][0]-20),
            speaker_right=int(meta['anchor'][0]+20),
            is_box=meta['is_action'],
            area=meta['area'],
            line_height=meta['line_h'],
            widest_word=max(40, meta['widest_word']),
            text_len=meta['text_len_px'],
        )
        states.append(stt)
        placed = layout_balloon_state(states, len(states)-1, free_rect, rng, canvas=canvas, font=font)
        if placed and not stt.is_box:
            # Layout-time ComputeInternals/ComputeCloudBBox shape: build spline points and
            # set route region from true cloud bbox (original GetCloudBBox -> m_routeRgn).
            try:
                fontI_c = CFontInfo.from_canvas_font(canvas, font)
                line_h = max(1, fontI_c.lineHeight)
                fi_layout = break_into_lines(canvas, font, max(10, (stt.bbox.right - stt.bbox.left) - 28), stt.text)
                lines = list(fi_layout.rgszStarts) if fi_layout.rgszStarts else [""]
                fi = _build_format_info(canvas, lines, font, stt.bbox.left, stt.bbox.top, max(40, stt.bbox.right-stt.bbox.left), max(30, stt.bbox.bottom-stt.bbox.top))
                fontI = FontInfoLike(lineHeight=line_h, topOffset=fontI_c.topOffset, baseAdd=fontI_c.baseAdd)
                tail_tip = (max(stt.bbox.left + 20, min(stt.bbox.right - 20, int(meta['anchor'][0]))), max(stt.bbox.bottom + 10, int(meta['anchor'][1] - 4)))
                route_left = stt.route_rgn.left
                route_right = stt.route_rgn.right
                pts = build_normal_balloon_shape(fi, fontI, tail_tip=tail_tip, bbox_left=stt.bbox.left, bbox_top=stt.bbox.top, speaker_arrow_x=stt.speaker_arrow_x, route_left=route_left, route_right=route_right)
                if pts:
                    xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
                    stt.route_rgn = Rect(int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys)))
            except Exception:
                log.exception("Layout-time balloon trueBox/route computation failed (no fallback; original ComputeInternals required)")
                raise
        if not placed:
            # ForceFitBalloon (panel.cpp): if only balloon, fit to freeRect and split by height.
            if len(states) == 1:
                stt.bbox = Rect(free_rect.left, free_rect.top, free_rect.right, free_rect.bottom)
                stt.route_rgn = stt.bbox.copy()
                stt.placed = True
                # SplitHeight by available pixel height
                try:
                    from ..engine.textlayout import split_height_plain, FontInfo
                    fi_font = FontInfo(lineHeight=max(12, meta['line_h']), continuationWidth=max(8, canvas.textbbox((0,0), '...', font=font)[2]))
                    kept, rest = split_height_plain(canvas, font, fi_font, stt.text, max(40, stt.bbox.right - stt.bbox.left - 28), max(12, stt.bbox.bottom - stt.bbox.top))
                    if rest:
                        # Original AddLine: keep fitted part, then AddLine(rest...) on next panel.
                        stt.text = kept
                        meta['text'] = kept
                        canvas.info['leftover_text'] = rest
                        canvas.info['leftover_speaker'] = meta.get('speaker', '')
                        canvas.info['leftover_mode'] = meta.get('mode', 'say')
                        canvas.info['leftover_character'] = ''
                        log.warning("ForceFitBalloon split produced leftover; API should continue with remainder")
                except Exception:
                    log.exception("ForceFitBalloon split failed")
                    raise
            else:
                # Original: LayoutBalloons fails => AddLine retries on a new panel.
                # Signal failure; do not invent a fake placement.
                log.warning("Balloon layout failed for non-single balloon; requesting AddLine retry/new panel")
                canvas.info['layout_failed'] = '1'
                canvas.info['failed_balloon_index'] = str(len(states)-1)
                # remove unplaced state so caller can retry with fewer messages
                states.pop()
                break

    balloons: List[Balloon] = []
    for stt, meta in zip(states, metas):
        b = Balloon(
            text=meta['text'],
            speaker=meta['speaker'],
            x=stt.bbox.left,
            y=stt.bbox.top,
            w=max(40, stt.bbox.right - stt.bbox.left),
            h=max(30, stt.bbox.bottom - stt.bbox.top),
            tail_x=max(stt.bbox.left + 20, min(stt.bbox.right - 20, int(meta['anchor'][0]))),
            tail_y=max(stt.bbox.bottom + 10, int(meta['anchor'][1] - 4)),
            is_shout=meta['is_shout'],
            is_whisper=meta['is_whisper'],
            is_think=meta['is_think'],
            is_action=meta['is_action'],
            mode=meta['mode'],
            route_left=stt.route_rgn.left,
            route_right=stt.route_rgn.right,
        )
        balloons.append(b)

    for b in balloons:
        draw_balloon(canvas, b, font)

    # panel border (original draws border)
    canvas.rectangle([0,0,W-1,H-1], outline='black', width=3)
    return canvas.result()
