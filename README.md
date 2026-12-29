# pycchat

`pycchat` is a Python library for rendering Microsoft Comic Chat–style comic panels from chat messages.

It uses the original Comic Chat avatar/background assets (`.avb`/`.bgb`) and ports rendering/layout behavior from the original Microsoft Comic Chat source.

- Source reference: https://github.com/microsoft/comic-chat
- Paper: *Comic Chat* (Kurlander, Skelly, Salesin, SIGGRAPH 1996) https://grail.cs.washington.edu/wp-content/uploads/2015/08/comics.pdf
- NT5 GDI source used as reference for text/font semantics (where applicable)

This library renders images (no UI, no bot).

## Install

From the project directory:

```bash
python3 -m pip install -e .
```

Requires Python 3.10+ and Pillow.

## Quick start

```python
from pycchat import ComicRenderer

renderer = ComicRenderer(panel_size=(640, 420), seed=1)

img = renderer.render_panel([
    {"speaker": "Alice", "text": "Hello!"},
    {"speaker": "Bob", "text": "Hey there!"},
])

img.save("panel.png")
```

Render a multi-panel strip:

```python
from pycchat import ComicRenderer

renderer = ComicRenderer(panel_size=(480, 320), seed=1)

strip = renderer.render_strip(
    [
        {"speaker": "Alice", "text": "Hi everyone."},
        {"speaker": "Bob", "text": "Howdy!"},
        {"speaker": "Carol", "text": "What's up?"},
    ],
    cols=2,
)

strip.image.save("strip.png")
```

## Messages

Messages can be dicts or `Message` objects.

Supported dict fields:

- `speaker` / `name` (string)
- `text` / `message` (string)
- `emotion` (optional string, e.g. `"happy"`, `"sad"`, `"shout"`, `"wave"`)
- `character` / `avatar` (optional avatar name, e.g. `"tiki"`)
- `mode` (`"say"`, `"whisper"`, `"think"`, `"action"`, `"shout"`)
- `action` (bool, convenience)
- `talk_to` (optional string or list of speaker names)

Example:

```python
from pycchat import ComicRenderer, Message

renderer = ComicRenderer()
img = renderer.render_panel([
    Message("Alice", "I have an idea...", mode="think"),
    Message("Bob", "WHAT?!", emotion="shout"),
])
img.save("out.png")
```

## Renderer options

```python
ComicRenderer(
    background="clouds",      # backdrop name (or None for random)
    panel_size=(640, 420),
    seed=0,
    character_map={"alice": "tiki", "bob": "cyclops"},
)
```

- Avatars/backgrounds are loaded from bundled package data.
- Character assignments are deterministic for a given input/seed.

## Custom canvas backend

The default backend is `PILCanvas`, which renders to a Pillow image (same as the default renderer behavior).

You can provide a custom canvas class to change the output format. For best accuracy, keep the same drawing/compositing and only change `result()`.

```python
# (not tested for example only)
from pycchat import ComicRenderer, PILCanvas

def rgba_to_ansi_halfblocks(img, *, width=None):
    """Encode a PIL RGBA/RGB image to ANSI (▀ half-block pixels)."""
    img = img.convert("RGBA")
    if width and width != img.size[0]:
        h = max(1, int(img.size[1] * (width / img.size[0])))
        img = img.resize((width, h))

    w, h = img.size
    px = img.load()
    out = []

    def fg(r, g, b):
        return f"\x1b[38;2;{r};{g};{b}m"
    def bg(r, g, b):
        return f"\x1b[48;2;{r};{g};{b}m"

    for y in range(0, h, 2):
        row = []
        for x in range(w):
            r1, g1, b1, a1 = px[x, y]
            if y + 1 < h:
                r2, g2, b2, a2 = px[x, y + 1]
            else:
                r2, g2, b2, a2 = (0, 0, 0, 255)

            r1, g1, b1 = (r1 * a1 // 255, g1 * a1 // 255, b1 * a1 // 255)
            r2, g2, b2 = (r2 * a2 // 255, g2 * a2 // 255, b2 * a2 // 255)

            row.append(f"{fg(r1,g1,b1)}{bg(r2,g2,b2)}▀")
        out.append("".join(row) + "\x1b[0m")
    return "\n".join(out)


class ANSICanvas(PILCanvas):
    def __init__(self, width, height, color=(255, 255, 255, 255), *, ansi_width=80):
        super().__init__(width, height, color)
        self.ansi_width = ansi_width

    def result(self):
        return rgba_to_ansi_halfblocks(self.image, width=self.ansi_width)


renderer = ComicRenderer(canvas_class=ANSICanvas, panel_size=(320, 240))
ansi = renderer.render_panel([
    {"speaker": "Alice", "text": "Hello!"},
    {"speaker": "Bob", "text": "Hey there!"},
])
print(ansi)
```

## Development

Run tests:

```bash
PYTHONPATH=src python3 -m pytest -q
```

## Notes

- Bundled data in `src/pycchat/data/`: 31 avatar `.avb` files, 9 background `.bgb` files, and Comic Sans fonts (`ComicSansMS.ttf`, `ComicSansMSBold.ttf`).
- AVB/BGB parsing follows original structures (DIB/CORE headers, RLE8/RLE4 expansion, zlib image/compressed-blob layouts, palette handling). Masked-mono mask colors are mapped deterministically.
- Layout/rendering is source-ported from Comic Chat v2.5-beta-1 (text breaking/balloon/woodring/panel rules) with Pillow/FreeType as the drawing backend.
- Not a complete pixel-identical reproduction of original Win32 GDI/MFC rendering. Tests are source-shaped/deterministic; there is no original golden-output parity harness.
