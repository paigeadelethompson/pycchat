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
    # Original bootstrap/count rules may split more than the API cap alone.
    assert len(strip.panels) >= 2
    assert out.exists()

def test_render_strip_leftover_continuation_same_speaker():
    # ForceFit/SplitHeight leftover should be continued (same speaker) on next panel.
    r = ComicRenderer(seed=3, background='room', panel_size=(220, 180))
    long_text = "this is a long message " * 20
    strip = r.render_strip([Message('Alice', long_text)], max_messages_per_panel=1, cols=1)
    assert len(strip.panels) >= 1
    # When split occurs, continuation panels should keep the same speaker.
    assert all('Alice' in p.speakers for p in strip.panels)
