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
from pycchat import ComicRenderer, PILCanvas

class ANSICanvas(PILCanvas):
    """Example: reuse PIL drawing, return ANSI text instead of an image."""

    def result(self):
        # Convert self.image (PIL RGBA) to ANSI text here.
        return "<ansi output>"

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

## Bundled assets

- **Avatars (31):** anna, armando, bolo, buck, connor, cro, dan, denise, glenda, hugh, jordan, kevin, kirby, kwensa, lance, lynnea, margaret, maynard, mike, pedagog, rainbow, rebecca, sage, scotty, susan, tiki, tongtyed, tux, veronica, waf, xeno
- **Backgrounds (9):** buckroom, clouds, den, field, pastoral, room, space, volcano, yellow
- **Fonts:** `ComicSansMS.ttf`, `ComicSansMSBold.ttf`

## Notes
- AVB/BGB parsing follows original structures (DIB/CORE headers, RLE8/RLE4 expansion, zlib image/compressed-blob layouts, palette handling). Masked-mono mask colors are mapped deterministically.
- Layout/rendering is source-ported from Comic Chat v2.5-beta-1 (text breaking/balloon/woodring/panel rules) with Pillow/FreeType as the drawing backend.
- Not a complete pixel-identical reproduction of original Win32 GDI/MFC rendering. Tests are source-shaped/deterministic; there is no original golden-output parity harness.
