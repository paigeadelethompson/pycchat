import pytest

from pycchat.assets.avb import get_pose_image
from pycchat.assets.store import AssetStore
from pycchat import ComicRenderer, Message


@pytest.fixture(scope="module")
def store():
    return AssetStore.load_builtin(load_images=True)


def test_all_backdrops_load_and_have_images(store):
    names = store.list_backdrops()
    assert names, "no backdrops found"
    # ensure we cover every bundled background
    assert len(names) == 9
    for name in names:
        bd = store.get_backdrop(name)
        assert bd is not None, name
        assert bd.image is not None, f"backdrop has no image: {name}"
        w, h = bd.image.size
        assert w > 0 and h > 0, f"invalid backdrop size for {name}: {bd.image.size}"


def test_all_avatars_load_and_all_pose_images_decode(store):
    names = store.list_avatars()
    assert names, "no avatars found"
    assert len(names) == 31
    for name in names:
        av = store.get_avatar(name)
        assert av is not None, name
        assert av.name, f"avatar missing name: {name}"
        assert av.poses, f"avatar has no poses: {name}"

        # every pose slot that exists must have decoded image data where offsets exist
        for pose in av.poses:
            assert pose.pose_id > 0
            # if any offset is present, the corresponding image should have been loaded
            for slot, off in enumerate(pose.offsets):
                if off:
                    assert pose.image is not None, f"pose image container missing: {name} pose={pose.pose_id}"
                    imgs = [pose.image.drawing, pose.image.mask, pose.image.aura]
                    assert imgs[slot] is not None, (
                        f"missing decoded image slot for {name} pose={pose.pose_id} slot={slot} "
                        f"offset={off} fmt={pose.formats[slot]} pal={pose.palette_types[slot]}"
                    )
                    w, h = imgs[slot].size
                    assert w > 0 and h > 0

            # composed pose image (drawing+mask) should be obtainable when drawing exists
            if pose.image and pose.image.drawing is not None:
                composed = get_pose_image(av, pose.pose_id)
                assert composed is not None, f"composed pose image missing: {name} pose={pose.pose_id}"
                assert composed.size[0] > 0 and composed.size[1] > 0


def test_every_avatar_can_render_a_panel(store):
    # exercise full render path for every character
    for name in store.list_avatars():
        r = ComicRenderer(store=store, background='room', seed=1, character_map={'Speaker': name})
        img = r.render_panel([Message('Speaker', f'Hello from {name}!')])
        assert img.size == (640, 420)
        # ensure not fully empty/constant (basic sanity)
        extrema = img.convert('L').getextrema()
        assert extrema[0] != extrema[1], f"rendered panel looks blank for avatar {name}"


def test_every_background_can_render_a_panel(store):
    # exercise every background
    avatar = store.list_avatars()[0]
    for bg in store.list_backdrops():
        r = ComicRenderer(store=store, background=bg, seed=2, character_map={'A': avatar, 'B': avatar})
        img = r.render_panel([Message('A', f'Background {bg}'), Message('B', 'Reply')])
        assert img.size == (640, 420)
        extrema = img.convert('L').getextrema()
        assert extrema[0] != extrema[1], f"rendered panel looks blank for background {bg}"
