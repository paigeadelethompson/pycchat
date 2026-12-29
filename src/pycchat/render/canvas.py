from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

Color = Tuple[int, int, int] | Tuple[int, int, int, int]
Point = Tuple[int, int]


class PILCanvas:
    """Default canvas backend wrapping PIL (same behavior as existing renderer)."""

    def __init__(self, width: int, height: int, color: Color = (255, 255, 255, 255)):
        self.width = width
        self.height = height
        self.image = Image.new('RGBA', (width, height), color)
        self.draw = ImageDraw.Draw(self.image)
        self.info: dict[str, Any] = {}

    @classmethod
    def create(cls, width: int, height: int, color: Color = (255, 255, 255, 255)) -> 'PILCanvas':
        return cls(width, height, color)

    # primitives
    def rectangle(self, xy: Sequence[int], *, fill: Color | None = None, outline: Color | None = None, width: int = 1) -> None:
        self.draw.rectangle(list(xy), fill=fill, outline=outline, width=width)

    def line(self, xy: Sequence[Point], *, fill: Color = (0, 0, 0, 255), width: int = 1, joint: str | None = None) -> None:
        kwargs = dict(fill=fill, width=width)
        if joint is not None:
            kwargs['joint'] = joint
        try:
            self.draw.line(list(xy), **kwargs)
        except TypeError:
            kwargs.pop('joint', None)
            self.draw.line(list(xy), **kwargs)

    def polygon(self, points: Sequence[Point], *, fill: Color | None = None, outline: Color | None = None) -> None:
        # PIL draw.polygon supports fill+outline
        if outline is None:
            self.draw.polygon(list(points), fill=fill)
        else:
            self.draw.polygon(list(points), fill=fill, outline=outline)

    def ellipse(self, xy: Sequence[int], *, fill: Color | None = None, outline: Color | None = None, width: int = 1) -> None:
        self.draw.ellipse(list(xy), fill=fill, outline=outline, width=width)

    def text(self, xy: Point, text: str, *, font: Any, fill: Color = (0, 0, 0, 255)) -> None:
        self.draw.text(xy, text, font=font, fill=fill)

    def textbbox(self, xy: Point, text: str, *, font: Any) -> Tuple[int, int, int, int]:
        return self.draw.textbbox(xy, text, font=font)

    # image ops
    def paste(self, image: Image.Image, xy: Point) -> None:
        self.image.paste(image, xy)

    def alpha_composite(self, image: Image.Image, xy: Point) -> None:
        self.image.alpha_composite(image, xy)

    def resize_image(self, image: Image.Image, size: Tuple[int, int], resample: Any = Image.LANCZOS) -> Image.Image:
        return image.resize(size, resample)

    def crop_image(self, image: Image.Image, box: Tuple[int, int, int, int]) -> Image.Image:
        return image.crop(box)

    def scale_to_cover(self, image: Image.Image, width: int, height: int) -> Image.Image:
        src_w, src_h = image.size
        if src_w <= 0 or src_h <= 0:
            return Image.new('RGBA', (width, height), (200, 200, 200, 255))
        scale = max(width / src_w, height / src_h)
        nw, nh = int(src_w * scale), int(src_h * scale)
        resized = image.convert('RGBA').resize((max(1, nw), max(1, nh)), Image.LANCZOS)
        left = (nw - width) // 2
        top = (nh - height) // 2
        return resized.crop((left, top, left + width, top + height))

    # fonts
    def load_font(self, path: str | None, size: int) -> Any:
        if path:
            return ImageFont.truetype(path, size=size)
        return ImageFont.load_default()

    def result(self) -> Image.Image:
        out = self.image.convert('RGB')
        # preserve metadata like layout_failed
        try:
            out.info.update(self.info)
        except Exception:
            pass
        return out
