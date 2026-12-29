from pycchat.assets.store import AssetStore


def test_load_all_builtin_assets():
    store = AssetStore.load_builtin(load_images=True)
    assert len(store.avatars) == 31
    assert len(store.backdrops) == 9

    # every avatar should have poses and at least one loadable image
    for name, av in store.avatars.items():
        assert av.poses, name
        loaded = sum(1 for p in av.poses if p.image and p.image.drawing)
        assert loaded > 0, f"no images loaded for avatar {name}"

    # every backdrop should have an image
    for name, bd in store.backdrops.items():
        assert bd.image is not None, name
        assert bd.image.size[0] > 0 and bd.image.size[1] > 0


def test_complex_avatar_has_faces_and_torsos():
    store = AssetStore.load_builtin(load_images=False)
    # tiki is a complex avatar in the original assets
    tiki = store.get_avatar('tiki')
    assert tiki is not None
    assert len(tiki.faces) > 0
    assert len(tiki.torsos) > 0
