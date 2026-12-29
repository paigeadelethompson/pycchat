from pycchat import ComicRenderer, Message


def test_render_panel_smoke(tmp_path):
    r = ComicRenderer(seed=1, background='room')
    img = r.render_panel([
        Message('Alice', 'Hello there!'),
        Message('Bob', 'Hey! How are you?'),
    ])
    out = tmp_path / 'panel.png'
    img.save(out)
    assert out.exists()
    assert img.size[0] > 100


def test_render_strip_smoke(tmp_path):
    r = ComicRenderer(seed=2, background='field')
    strip = r.render_strip([
        Message('Alice', 'Hello!'),
        Message('Bob', 'Hi!'),
        Message('Alice', 'Nice day.'),
        Message('Bob', 'Sure is!'),
    ], max_messages_per_panel=2)
    out = tmp_path / 'strip.png'
    strip.image.save(out)
    assert len(strip.panels) == 2
    assert out.exists()
