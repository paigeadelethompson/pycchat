from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple
from PIL import Image


@dataclass
class Message:
    """A single chat message/event to render."""

    speaker: str
    text: str
    # Optional explicit emotion name (e.g. "happy", "sad", "shout", "neutral").
    # When None, emotion is inferred from text like the original Comic Chat.
    emotion: Optional[str] = None
    # Optional character/avatar name (e.g. "tiki"). When None, assigned automatically.
    character: Optional[str] = None
    # If True, treat as an action/emote (whisper/action style can be extended later).
    action: bool = False
    # Balloon mode: "say" (default), "whisper", "think", "shout", "action"
    mode: str = "say"
    # Optional list of speaker names this message is directed to (talk-to graph).
    # Enables 1:1 ordering/eval_pair behavior from panel.cpp when provided.
    talk_to: Optional[List[str]] = None


@dataclass
class Character:
    """Resolved character assignment for a speaker."""

    name: str  # speaker name
    avatar: str  # avatar id/name (e.g. "tiki")
    flip: bool = False


@dataclass
class Panel:
    """A rendered panel."""

    image: Image.Image
    speakers: List[str] = field(default_factory=list)


@dataclass
class Strip:
    """A rendered comic strip (one or more panels)."""

    panels: List[Panel]
    image: Image.Image  # composed strip image
