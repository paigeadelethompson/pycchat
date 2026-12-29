"""pycchat - Comic Chat rendering library.

Renders chat messages into Comic Chat-style comic panels/images, using the
original Microsoft Comic Chat assets and algorithms described in:
- Microsoft Comic Chat source (MIT, https://github.com/microsoft/comic-chat)
- Kurlander, Skelly, Salesin, "Comic Chat" (SIGGRAPH 1996)
"""

from .api import ComicRenderer, render_messages
from .models import Message, Character, Panel, Strip
from .render.canvas import PILCanvas

__all__ = ["ComicRenderer", "render_messages", "Message", "Character", "Panel", "Strip", "PILCanvas"]
__version__ = "0.1.0"
