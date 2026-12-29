from PIL import Image

from pycchat.api import ComicRenderer, _coerce_messages, _split_panels, _split_text_for_balloon
from pycchat.models import Message


def test_coerce_messages_dict_variants():
    msgs = _coerce_messages([
        {'name': 'Alice', 'message': 'hi', 'avatar': 'tiki', 'emotion': 'happy'},
        {'speaker': 'Bob', 'text': 'yo', 'mode': 'think', 'talk_to': 'Alice'},
        {'speaker': 'Carol', 'text': 'hey', 'action': True, 'talk_to': ['Alice','Bob']},
    ])
    assert msgs[0].speaker == 'Alice' and msgs[0].text == 'hi' and msgs[0].character == 'tiki'
    assert msgs[1].mode == 'think' and msgs[1].talk_to == ['Alice']
    assert msgs[2].action is True and msgs[2].mode == 'action'
    assert msgs[2].talk_to == ['Alice', 'Bob']


def test_split_text_for_balloon_returns_ellipsis():
    text = ' '.join(['word'] * 120)
    parts = _split_text_for_balloon(text)
    assert len(parts) >= 1
    if len(parts) > 1:
        assert parts[0].endswith('...')
        assert parts[1].startswith('...')


def test_render_strip_composes_images():
    r = ComicRenderer(panel_size=(320, 240), seed=1)
    strip = r.render_strip([
        {'speaker': 'Alice', 'text': 'Hello there!'},
        {'speaker': 'Bob', 'text': 'Hi Alice!'},
        {'speaker': 'Carol', 'text': 'Howdy.'},
    ], cols=2)
    assert len(strip.panels) >= 1
    assert isinstance(strip.image, Image.Image)
    assert strip.image.size[0] > 0 and strip.image.size[1] > 0


def test_render_panel_retry_single():
    r = ComicRenderer(panel_size=(320, 240), seed=2)
    img = r.render_panel([Message('Alice', 'short message')])
    assert isinstance(img, Image.Image)
    assert img.size == (320, 240)
