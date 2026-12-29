import random

from PIL import Image, ImageDraw

from pycchat.assets.store import AssetStore, default_store
from pycchat.engine.director import ActorState, choose_pose, compose_complex_image
from pycchat.engine.emotion import EM_HAPPY
from pycchat.render.compose import _build_format_info, _text_wrap


def test_default_store_load_images_false():
    # load_builtin respects load_images flag
    store = AssetStore.load_builtin(load_images=False)
    names = store.list_avatars()
    assert 'tiki' in names
    av = store.get_avatar('tiki')
    assert av is not None
    any_img = None
    for p in av.poses:
        img = getattr(getattr(p, 'image', None), 'drawing', None)
        if img is not None:
            any_img = img
            break
    assert any_img is None


def test_asset_store_backdrop_lookup():
    store = default_store(load_images=True)
    bgs = store.list_backdrops()
    assert len(bgs) >= 1
    bg = store.get_backdrop(bgs[0])
    assert bg is not None
    assert bg.image is not None


def test_director_choose_pose_and_compose():
    store = default_store(load_images=True)
    av = store.get_avatar('tiki')
    assert av is not None
    st = ActorState(speaker='A', avatar_name='tiki')
    choice = choose_pose(av, EM_HAPPY, 1.0, st)
    if choice.kind == 'simple':
        assert choice.pose_image is not None
    else:
        img, anchor = compose_complex_image(choice)
        assert img is None or isinstance(img, Image.Image)


def test_compose_helpers():
    img = Image.new('RGB', (200, 100), 'white')
    draw = ImageDraw.Draw(img)
    from pycchat.assets.store import get_font_path
    from PIL import ImageFont
    font = ImageFont.truetype(str(get_font_path()), 14)
    lines = _text_wrap(draw, 'hello world this is a wrap test', font, 60)
    assert len(lines) >= 2
    fi = _build_format_info(draw, lines, font, 10, 10, 120, 60)
    assert fi.nLines == len(lines)
    assert len(fi.rgiLeftX) == len(lines)
