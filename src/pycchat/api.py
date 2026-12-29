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
            info = getattr(img, 'info', {}) or {}
            if info.get('layout_failed') == '1' and len(cur) > 1:
                # retry by moving last message to next panel
                cur = cur[:-1]
                continue
            leftover = info.get('leftover_text')
            if leftover and len(cur) == 1:
                # Original would continue on a new panel; render_panel returns one image.
                # Preserve content by rendering as a 1-col strip.
                cont = [Message(speaker=cur[0].speaker, text=str(leftover), emotion=cur[0].emotion, character=cur[0].character, action=cur[0].action, mode=cur[0].mode, talk_to=cur[0].talk_to)]
                strip = self.render_strip([cur[0]] + cont, background=background, panel_size=panel_size, max_messages_per_panel=1, cols=1)
                return strip.image
            return img
        return img

    def _layout_panel_messages(self, msgs: List[Message], *, background=None, panel_size=None, seed_index: int = 0):
        rng = random.Random(self.seed + seed_index + _messages_seed(msgs))
        _canvas = self.canvas_class.create(*(panel_size or self.panel_size)) if self.canvas_class else None
        img = render_panel_image(
            msgs,
            self.store,
            background=background or self.background,
            panel_size=panel_size or self.panel_size,
            rng=rng,
            character_map=self.character_map,
            hist=self._hist,
            canvas=_canvas,
        )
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
        # Expand long messages into continuations (ForceFitBalloon/SplitHeight-style pre-split).
        expanded: List[Message] = []
        for m in msgs:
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

        # AddLine-style mutable page state (panel.cpp CUnitPanelPage::AddLine).
        page_panels: List[List[Message]] = []
        new_panel = True

        def avatar_in_panel(panel: List[Message], speaker: str) -> bool:
            s = (speaker or "").lower()
            return any((mm.speaker or "").lower() == s for mm in panel)

        def add_line(msg: Message, *, depth: int = 0) -> None:
            nonlocal new_panel, page_panels
            if depth > 40:
                page_panels.append([msg])
                new_panel = False
                return
            text = msg.text or ""
            is_break = text.strip() == "<Brk>"
            is_action = bool(getattr(msg, 'action', False)) or (getattr(msg, 'mode', '') == 'action')
            if is_action:
                new_panel = True  # StartNewPanel() for actions, line still added
            if is_break:
                new_panel = True
                return

            p_old = page_panels[-1] if page_panels else []
            create_new = bool(
                new_panel
                or (len(p_old) >= 5)
                or (len(page_panels) < 2)
                or avatar_in_panel(p_old, msg.speaker)
                or (len(p_old) >= max_messages_per_panel and len(p_old) > 0)
            )

            if create_new or not page_panels:
                # new panel
                p_new = [msg]
                b_replace_last = False
            else:
                # clone last panel then append (original clone+replace)
                p_new = list(p_old) + [msg]
                b_replace_last = True

            img = self._layout_panel_messages(p_new, background=background, panel_size=panel_size, seed_index=len(page_panels))
            info = getattr(img, 'info', {}) or {}
            if info.get('layout_failed') == '1':
                # Original: delete pNewP; StartNewPanel(); AddLine(...)
                new_panel = True
                add_line(msg, depth=depth + 1)
                return

            if b_replace_last:
                page_panels[-1] = p_new
            else:
                page_panels.append(p_new)
                new_panel = False

            leftover = info.get('leftover_text')
            if leftover:
                cont = Message(
                    speaker=msg.speaker,
                    text=str(leftover),
                    emotion=msg.emotion,
                    character=msg.character,
                    action=msg.action,
                    mode=msg.mode,
                    talk_to=msg.talk_to,
                )
                add_line(cont, depth=depth + 1)

        for m in expanded:
            add_line(m)

        panels: List[Panel] = []
        for i, pm in enumerate(page_panels):
            # Final render for committed panel (layout already validated; re-render deterministically).
            img = self._layout_panel_messages(pm, background=background, panel_size=panel_size, seed_index=i)
            panels.append(Panel(image=img, speakers=[m.speaker for m in pm]))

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

    Original decision (AddLine):
      - if uModes == BM_ACTION: StartNewPanel()  (force new panel for boxes; line still added)
      - if "<Brk>": StartNewPanel(); return TRUE  (no balloon)
      - new panel when: m_newPanel || oldPanel.elements >= 5 || panels.count < 2 || AvatarInPanel(uID)
        else clone last panel and replace it (append-in-place equivalent here)
    """
    if not messages:
        return []
    # Expand long messages into continuations (ForceFitBalloon/SplitHeight-style pre-split).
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
    new_panel = True  # original starts with m_newPanel true

    for m in messages:
        text = m.text or ""
        is_break = text.strip() == "<Brk>"
        is_action = bool(getattr(m, 'action', False)) or (getattr(m, 'mode', '') == 'action')
        speaker = (m.speaker or "").lower()

        if is_action:
            # Original: StartNewPanel() then continue adding the action line.
            new_panel = True
        if is_break:
            # Original: StartNewPanel(); return TRUE
            new_panel = True
            if cur:
                out.append(cur)
                cur = []
                cur_speakers = set()
            continue

        # Original condition for creating new panel vs cloning/replacing last.
        create_new = bool(
            new_panel
            or (len(cur) >= 5)
            or (len(out) + (1 if cur else 0) < 2)  # m_panels.GetCount() < 2
            or (speaker in cur_speakers)  # AvatarInPanel(uID)
            or (len(cur) >= max_messages_per_panel and cur)  # API cap (non-original; keeps default behavior bounded)
        )
        if create_new and cur:
            out.append(cur)
            cur = []
            cur_speakers = set()
            new_panel = False

        # "new panel" case means start fresh; clone-replace means append to existing cur.
        if not cur:
            new_panel = False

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
