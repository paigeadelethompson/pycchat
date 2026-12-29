from __future__ import annotations

import random
from typing import Dict, List, Optional, Sequence, Tuple, Union

from PIL import Image

from .assets.store import AssetStore, default_store
from .models import Message, Panel, Strip
from .render.compose import render_panel_image


class ComicRenderer:
    """Render Comic Chat-style panels from chat messages.

    This is a library API (no UI, no bot). It uses the original Comic Chat
    character/background assets (.avb/.bgb) and implements composition rules
    inspired by the original Microsoft Comic Chat source and the SIGGRAPH 1996
    "Comic Chat" paper.
    """

    def __init__(
        self,
        *,
        store: Optional[AssetStore] = None,
        background: Optional[str] = None,
        panel_size: Tuple[int, int] = (640, 420),
        seed: int = 0,
        character_map: Optional[Dict[str, str]] = None,
        canvas_class=None,
    ):
        self.store = store or default_store(load_images=True)
        self.background = background
        self.panel_size = panel_size
        self.seed = seed
        self.character_map = dict(character_map or {})
        self.canvas_class = canvas_class
        self._hist = {}

    def assign_character(self, speaker: str, avatar: str) -> None:
        self.character_map[speaker.lower()] = avatar.lower()

    def render_panel(self, messages: Sequence[Union[Message, dict]], *, background: Optional[str] = None, panel_size: Optional[Tuple[int,int]] = None) -> Image.Image:
        msgs = _coerce_messages(messages)
        # AddLine-style retry: if layout fails, split panel and retry.
        cur = list(msgs)
        for _ in range(20):
            rng = random.Random(self.seed + _messages_seed(cur))
            _canvas = self.canvas_class.create(*(panel_size or self.panel_size)) if self.canvas_class else None
            img = render_panel_image(
                cur,
                self.store,
                background=background or self.background,
                panel_size=panel_size or self.panel_size,
                rng=rng,
                character_map=self.character_map,
                hist=self._hist,
                canvas=_canvas,
            )
            if not img.info.get('layout_failed'):
                return img
            if len(cur) <= 1:
                return img
            # retry by moving last message to next panel (caller gets single panel here; render_strip handles multi)
            cur = cur[:-1]
        return img

    def render_strip(
        self,
        messages: Sequence[Union[Message, dict]],
        *,
        background: Optional[str] = None,
        panel_size: Optional[Tuple[int,int]] = None,
        max_messages_per_panel: int = 2,
        cols: Optional[int] = None,
        gap: int = 8,
        bg_color: Tuple[int,int,int] = (255,255,255),
    ) -> Strip:
        msgs = _coerce_messages(messages)
        panels_msgs = _split_panels(msgs, max_messages_per_panel=max_messages_per_panel)
        panels: List[Panel] = []
        i = 0
        queue = list(panels_msgs)
        while i < len(queue):
            pm = queue[i]
            # AddLine-style layout retry: if non-single layout fails, split panel.
            cur = list(pm)
            rendered = None
            for _ in range(20):
                rng = random.Random(self.seed + i + _messages_seed(cur))
                img = render_panel_image(
                    cur,
                    self.store,
                    background=background or self.background,
                    panel_size=panel_size or self.panel_size,
                    rng=rng,
                    character_map=self.character_map,
                    hist=self._hist,
                )
                if not img.info.get('layout_failed') or len(cur) <= 1:
                    rendered = (cur, img)
                    break
                # move last message to a new panel after current
                overflow = cur[-1]
                cur = cur[:-1]
                if i + 1 < len(queue):
                    queue[i+1] = [overflow] + queue[i+1]
                else:
                    queue.append([overflow])
            if rendered is None:
                rng = random.Random(self.seed + i + _messages_seed(cur))
                _canvas = self.canvas_class.create(*(panel_size or self.panel_size)) if self.canvas_class else None
                img = render_panel_image(cur, self.store, background=background or self.background, panel_size=panel_size or self.panel_size, rng=rng, character_map=self.character_map, hist=self._hist, canvas=_canvas)
                rendered = (cur, img)
            panels.append(Panel(image=rendered[1], speakers=[m.speaker for m in rendered[0]]))
            i += 1

        strip_img = _compose_strip([p.image for p in panels], cols=cols, gap=gap, bg_color=bg_color)
        return Strip(panels=panels, image=strip_img)


def render_messages(messages: Sequence[Union[Message, dict]], **kwargs) -> Image.Image:
    """Convenience function: render a single panel image from messages."""
    r = ComicRenderer(**{k:v for k,v in kwargs.items() if k in {'store','background','panel_size','seed','character_map','canvas_class'}})
    return r.render_panel(messages)


def _coerce_messages(messages: Sequence[Union[Message, dict]]) -> List[Message]:
    out: List[Message] = []
    for m in messages:
        if isinstance(m, Message):
            out.append(m)
        elif isinstance(m, dict):
            talk_to = m.get('talk_to')
            if isinstance(talk_to, str):
                talk_to = [talk_to]
            out.append(Message(
                speaker=m.get('speaker') or m.get('name') or 'Unknown',
                text=m.get('text') or m.get('message') or '',
                emotion=m.get('emotion'),
                character=m.get('character') or m.get('avatar'),
                action=bool(m.get('action', False)),
                mode=m.get('mode') or ('action' if m.get('action') else 'say'),
                talk_to=talk_to,
            ))
        else:
            raise TypeError(f"Unsupported message type: {type(m)!r}")
    return out



def _split_text_for_balloon(text: str, max_chars: int = 180) -> List[str]:
    """ForceFitBalloon/SplitHeight-style split.

    Uses measured plain-text SplitHeight (Pillow font metrics) when available,
    falls back to char-count split. Continuation markers ("...") match original.
    """
    text = (text or "").strip()
    if not text:
        return [text]
    # Measured split (SplitHeight-style). No char-count fallback.
    from PIL import Image, ImageDraw, ImageFont
    from .assets.store import get_font_path
    from .engine.textlayout import split_height_plain, FontInfo

    fp = get_font_path()
    if not fp:
        raise RuntimeError("Bundled Comic Sans font missing; cannot measure text accurately")
    font = ImageFont.truetype(str(fp), size=14)
    img = Image.new('RGB', (10, 10))
    draw = ImageDraw.Draw(img)
    desired_width = 260
    line_h = (draw.textbbox((0,0), 'Ag', font=font)[3] - draw.textbbox((0,0), 'Ag', font=font)[1]) + 2
    fontI = FontInfo(lineHeight=max(12, line_h), continuationWidth=max(8, draw.textbbox((0,0), '...', font=font)[2]))
    max_h = fontI.lineHeight * 4
    parts: List[str] = []
    rest = text
    guard = 0
    while rest and guard < 20:
        guard += 1
        kept, remainder = split_height_plain(draw, font, fontI, rest, desired_width, max_h)
        parts.append(kept)
        if not remainder:
            break
        rest = remainder
    if not parts:
        return [text]
    out = []
    for i, p in enumerate(parts):
        p = p.strip()
        if i < len(parts) - 1 and not p.endswith('...'):
            p = p + '...'
        if i > 0 and not p.startswith('...'):
            p = '...' + p
        out.append(p)
    return out

def _split_panels(messages: List[Message], max_messages_per_panel: int = 2) -> List[List[Message]]:
    """Panel breaking rules ported from CUnitPanelPage::AddLine (panel.cpp).

    - BM_ACTION forces a new panel before adding.
    - <Brk> forces a new panel.
    - New panel when: current panel is marked new/empty, OR has >= 5 elements,
      OR fewer than 2 panels exist so far (bootstrap), OR the speaker is already in the panel.
    - Otherwise append to the current panel.
    """
    if not messages:
        return []
    # Expand long messages into continuations (simplified ForceFitBalloon/SplitHeight)
    expanded: List[Message] = []
    for m in messages:
        parts = _split_text_for_balloon(m.text or "")
        if len(parts) <= 1:
            expanded.append(m)
        else:
            for i, part in enumerate(parts):
                expanded.append(Message(
                    speaker=m.speaker,
                    text=part,
                    emotion=m.emotion,
                    character=m.character,
                    action=m.action,
                    mode=m.mode,
                    talk_to=m.talk_to,
                ))
    messages = expanded
    out: List[List[Message]] = []
    cur: List[Message] = []
    cur_speakers: set[str] = set()
    for m in messages:
        text = m.text or ""
        is_break = text.strip() == "<Brk>"
        is_action = bool(m.action)
        speaker = (m.speaker or "").lower()

        if is_break:
            if cur:
                out.append(cur)
                cur = []
                cur_speakers = set()
            # break itself doesn't add a balloon (matches original)
            continue

        if is_action and cur:
            out.append(cur)
            cur = []
            cur_speakers = set()

        start_new = False
        if not cur:
            start_new = True
        elif len(cur) >= 5:
            start_new = True
        elif speaker in cur_speakers:
            start_new = True
        elif len(cur) >= max_messages_per_panel:
            start_new = True

        if start_new and cur:
            out.append(cur)
            cur = []
            cur_speakers = set()

        cur.append(m)
        cur_speakers.add(speaker)

    if cur:
        out.append(cur)
    return out


def _messages_seed(messages: List[Message]) -> int:
    s = 0
    for m in messages:
        for ch in (m.speaker + '|' + m.text):
            s = (s * 31 + ord(ch)) & 0xFFFFFFFF
    return s


def _compose_strip(images: List[Image.Image], cols: Optional[int] = None, gap: int = 8, bg_color=(255,255,255)) -> Image.Image:
    if not images:
        return Image.new('RGB', (1, 1), bg_color)
    if cols is None:
        cols = min(3, len(images))
    cols = max(1, cols)
    rows = (len(images) + cols - 1) // cols
    w = max(im.size[0] for im in images)
    h = max(im.size[1] for im in images)
    W = cols * w + gap * (cols + 1)
    H = rows * h + gap * (rows + 1)
    canvas = Image.new('RGB', (W, H), bg_color)
    for i, im in enumerate(images):
        r = i // cols
        c = i % cols
        x = gap + c * (w + gap) + (w - im.size[0]) // 2
        y = gap + r * (h + gap) + (h - im.size[1]) // 2
        canvas.paste(im.convert('RGB'), (x, y))
    return canvas
