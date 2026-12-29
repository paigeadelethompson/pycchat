from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .avb import AvatarAsset, BackdropAsset, parse_avatar, parse_backdrop, get_pose_image

log = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent / 'data'
AVATARS_DIR = DATA_DIR / 'avatars'
BACKGROUNDS_DIR = DATA_DIR / 'backgrounds'
FONTS_DIR = DATA_DIR / 'fonts'


@dataclass
class AssetStore:
    avatars: Dict[str, AvatarAsset] = field(default_factory=dict)
    backdrops: Dict[str, BackdropAsset] = field(default_factory=dict)

    @classmethod
    def load_builtin(cls, load_images: bool = True) -> 'AssetStore':
        store = cls()
        if AVATARS_DIR.exists():
            for p in sorted(AVATARS_DIR.glob('*.avb')):
                try:
                    av = parse_avatar(p.read_bytes(), load_images=load_images)
                except Exception:
                    log.exception("Failed to load avatar asset: %s", p)
                    raise
                key = p.stem.lower()
                if not av.name:
                    av.name = p.stem
                store.avatars[key] = av
        if BACKGROUNDS_DIR.exists():
            for p in sorted(BACKGROUNDS_DIR.glob('*.bgb')):
                try:
                    bd = parse_backdrop(p.read_bytes(), load_image=load_images)
                except Exception:
                    log.exception("Failed to load backdrop asset: %s", p)
                    raise
                key = p.stem.lower()
                if not bd.name:
                    bd.name = p.stem
                store.backdrops[key] = bd
            # also accept bmp backdrops if any
            for p in sorted(BACKGROUNDS_DIR.glob('*.bmp')):
                try:
                    bd = parse_backdrop(p.read_bytes(), load_image=load_images)
                except Exception:
                    log.exception("Failed to load backdrop bmp: %s", p)
                    raise
                key = p.stem.lower()
                bd.name = p.stem
                store.backdrops[key] = bd
        return store

    def list_avatars(self) -> List[str]:
        return sorted(self.avatars.keys())

    def list_backdrops(self) -> List[str]:
        return sorted(self.backdrops.keys())

    def get_avatar(self, name: str) -> Optional[AvatarAsset]:
        if not name:
            return None
        return self.avatars.get(name.lower())

    def get_backdrop(self, name: str) -> Optional[BackdropAsset]:
        if not name:
            return None
        return self.backdrops.get(name.lower())

    def random_avatar(self, rng: random.Random) -> Optional[AvatarAsset]:
        if not self.avatars:
            return None
        return self.avatars[rng.choice(self.list_avatars())]

    def random_backdrop(self, rng: random.Random) -> Optional[BackdropAsset]:
        if not self.backdrops:
            return None
        return self.backdrops[rng.choice(self.list_backdrops())]


_default_store: Optional[AssetStore] = None


def default_store(load_images: bool = True) -> AssetStore:
    global _default_store
    if _default_store is None or (load_images and not _any_images_loaded(_default_store)):
        _default_store = AssetStore.load_builtin(load_images=load_images)
    return _default_store


def _any_images_loaded(store: AssetStore) -> bool:
    for av in store.avatars.values():
        for p in av.poses:
            if p.image and p.image.drawing is not None:
                return True
    for bd in store.backdrops.values():
        if bd.image is not None:
            return True
    return False


def get_font_path() -> Optional[Path]:
    # Prefer bundled Comic Sans MS (no spaces filename)
    p = FONTS_DIR / 'ComicSansMS.ttf'
    if p.exists():
        return p
    # fallback: any ttf
    if FONTS_DIR.exists():
        ttfs = sorted(FONTS_DIR.glob('*.ttf'))
        if ttfs:
            return ttfs[0]
    return None


def get_bold_font_path() -> Optional[Path]:
    p = FONTS_DIR / 'ComicSansMSBold.ttf'
    if p.exists():
        return p
    return None
