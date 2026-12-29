from pycchat import ComicRenderer, Message


def test_render_whisper_think_action_shout_modes(tmp_path):
    r = ComicRenderer(seed=3, background='room')
    img = r.render_panel([
        Message('Alice', 'psst', mode='whisper'),
        Message('Bob', 'hmm...', mode='think'),
        Message('Carol', 'does a thing', mode='action', action=True),
        Message('Dave', 'WOW!', mode='shout'),
    ])
    out = tmp_path / 'modes.png'
    img.save(out)
    assert out.exists()
    assert img.size == (640, 420)


def test_dict_mode_coercion():
    r = ComicRenderer(seed=4, background='field')
    img = r.render_panel([
        {'speaker': 'Alice', 'text': 'hello', 'mode': 'whisper'},
        {'speaker': 'Bob', 'text': 'thinking', 'mode': 'think'},
    ])
    assert img.size == (640, 420)
