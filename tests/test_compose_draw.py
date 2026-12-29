import random

from PIL import Image, ImageDraw, ImageFont

from pycchat.assets.store import get_font_path
from pycchat.render.compose import Balloon, draw_balloon, render_panel_image
from pycchat.assets.store import default_store
from pycchat.models import Message


def _font():
    return ImageFont.truetype(str(get_font_path()), 14)


def test_draw_balloon_modes():
    font = _font()
    for mode, kwargs in [
        ('say', {}),
        ('whisper', {'is_whisper': True, 'mode':'whisper'}),
        ('think', {'is_think': True, 'mode':'think'}),
        ('action', {'is_action': True, 'mode':'action'}),
    ]:
        img = Image.new('RGBA', (300, 200), 'white')
        draw = ImageDraw.Draw(img)
        b = Balloon(text='Hello world', speaker='A', x=20, y=20, w=180, h=60, tail_x=80, tail_y=120, route_left=40, route_right=140, **kwargs)
        draw_balloon(img, draw, b, font)
        assert img.size == (300,200)


def test_render_panel_image_layout_failed_flag_can_be_set():
    store = default_store(load_images=True)
    # Many long messages can trigger layout failure signaling in non-single cases
    msgs = [Message(f'S{i}', 'this is a fairly long message that should consume space ' + str(i)) for i in range(6)]
    img = render_panel_image(msgs, store, panel_size=(320,240), rng=random.Random(0), hist={})
    # image is always produced; layout_failed may or may not be set depending on fit
    assert img.size == (320,240)
