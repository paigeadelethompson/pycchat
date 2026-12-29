from pycchat import ComicRenderer, Message


def test_visual_smoke_panel_has_content(tmp_path):
    r = ComicRenderer(seed=1, background='clouds', panel_size=(320, 240))
    img = r.render_panel([
        Message('Alice', 'Hello there!'),
        Message('Bob', 'Nice day!'),
    ])
    out = tmp_path / 'smoke.png'
    img.save(out)
    assert img.size == (320, 240)
    # ensure it's not a blank white image
    extrema = img.convert('L').getextrema()
    assert extrema[0] < 250  # some dark pixels exist


def test_visual_smoke_all_modes_render(tmp_path):
    r = ComicRenderer(seed=2, background='field', panel_size=(320, 240))
    img = r.render_panel([
        Message('Alice', 'Hello!', mode='say'),
        Message('Bob', 'Psst', mode='whisper'),
        Message('Carol', 'Hmm', mode='think'),
    ])
    out = tmp_path / 'modes.png'
    img.save(out)
    assert img.size == (320, 240)
