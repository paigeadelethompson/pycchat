from __future__ import annotations

import io
import logging
import struct
import zlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

log = logging.getLogger(__name__)

from PIL import Image

# Constants from Microsoft Comic Chat source (avbfile.h)
AF_MAGICNUM = 0x81
AF_MAGICNUM_NEW = 0x8181
AT_SIMPLE = 1
AT_COMPLEX = 2
AT_BACKDROP = 3

AIF_DIB = 0
AIF_LZDEFLATE = 1

AIP_NOPALETTE = 0
AIP_GLOBALPALETTE = 1
AIP_LOCALPALETTE = 2
AIP_MONOCHROME = 3
AIP_MASKEDMONO = 4
AIP_DUALMASK = 5

# Record tags
AK_NAME = 1
AK_FLAGS = 2
AK_ICON = 3
AK_NFACES = 4
AK_NTORSOS = 5
AK_STARTDATA = 6
AK_ENDDATA = 7
AK_STYLE = 8
AK_NBODIES = 9
AK_NFACES2 = 10
AK_NTORSOS2 = 11
AK_NBODIES2 = 12
AK_ICON_NEW = 256
AK_COLORPALETTE = 257
AK_BACKDROP = 258
AK_COPYRIGHT = 259
AK_ORIGINAL_URL = 260
AK_OVERRIDE_URL = 261
AK_USAGE_FLAGS = 262
AK_OFFSET_ADJUSTMENT = 263

# Emotion constants from avatar.h
import math
PI = math.pi
NEMOTIONS = 8
EM_HAPPY = 0 * 2 * PI / 8
EM_COY = 1 * 2 * PI / 8
EM_BORED = 2 * 2 * PI / 8
EM_SCARED = 3 * 2 * PI / 8
EM_SAD = 4 * 2 * PI / 8
EM_ANGRY = 5 * 2 * PI / 8
EM_SHOUT = 6 * 2 * PI / 8
EM_LAUGH = 7 * 2 * PI / 8
EM_NEUTRAL = 0.0
EM_WAVE = 1001.0
EM_POINTOTHER = 1002.0
EM_POINTSELF = 1003.0
EM_DOUBLEPOINT = 1004.0
EM_SHRUG = 1005.0
EM_3QRWALK = 1006.0
EM_SIDEWALK = 1007.0
EM_3QFWALK = 1008.0

# From avatario.cpp emFloats table (index -> float emotion value)
EM_FLOATS = [0.0,
    EM_HAPPY, EM_COY, EM_BORED, EM_SCARED, EM_SAD, EM_ANGRY, EM_SHOUT, EM_LAUGH,
    EM_NEUTRAL, EM_WAVE, EM_POINTOTHER, EM_POINTSELF, EM_DOUBLEPOINT, EM_SHRUG,
    EM_3QRWALK, EM_SIDEWALK, EM_3QFWALK,
]

def emotion_index_to_float(index: int) -> float:
    if 0 <= index < len(EM_FLOATS):
        return float(EM_FLOATS[index])
    return 0.0


def _u16(data: bytes, off: int) -> int:
    return struct.unpack_from('<H', data, off)[0]

def _s16(data: bytes, off: int) -> int:
    return struct.unpack_from('<h', data, off)[0]

def _u32(data: bytes, off: int) -> int:
    return struct.unpack_from('<I', data, off)[0]

def _s32(data: bytes, off: int) -> int:
    return struct.unpack_from('<i', data, off)[0]


@dataclass
class PoseImage:
    drawing: Optional[Image.Image] = None  # RGBA
    mask: Optional[Image.Image] = None
    aura: Optional[Image.Image] = None


@dataclass
class Pose:
    pose_id: int
    offsets: Tuple[int, int, int] = (0, 0, 0)
    formats: Tuple[int, int, int] = (0, 0, 0)
    palette_types: Tuple[int, int, int] = (0, 0, 0)
    image: Optional[PoseImage] = None


@dataclass
class BodyRec:
    pose_id: int
    emotion: float
    intensity: float
    face_x: int = 0
    face_y: int = 0


@dataclass
class FaceRec:
    pose_id: int
    emotion: float
    intensity: float
    cx: int = 0
    cy: int = 0
    delta_cx: int = 0
    delta_cy: int = 0
    x: int = 0
    y: int = 0


@dataclass
class TorsoRec:
    pose_id: int
    emotion: float
    intensity: float
    cx: int = 0
    cy: int = 0


@dataclass
class AvatarAsset:
    name: str = ""
    avatar_type: int = 0
    version: int = 0
    style: int = 0
    flags: int = 0
    icon_pose_id: int = 0
    poses: List[Pose] = field(default_factory=list)
    bodies: List[BodyRec] = field(default_factory=list)  # simple avatar
    faces: List[FaceRec] = field(default_factory=list)   # complex
    torsos: List[TorsoRec] = field(default_factory=list) # complex
    palette: List[Tuple[int, int, int, int]] = field(default_factory=list)
    original_url: str = ""
    new_url: str = ""
    copyright: str = ""


@dataclass
class BackdropAsset:
    name: str = ""
    version: int = 0
    image: Optional[Image.Image] = None
    original_url: str = ""
    new_url: str = ""
    copyright: str = ""


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.n = len(data)

    def read(self, n: int) -> bytes:
        if self.pos + n > self.n:
            raise EOFError(f"read past end: {self.pos}+{n} > {self.n}")
        b = self.data[self.pos:self.pos + n]
        self.pos += n
        return b

    def read_u8(self) -> int:
        return self.read(1)[0]

    def read_s16(self) -> int:
        return struct.unpack('<h', self.read(2))[0]

    def read_u16(self) -> int:
        return struct.unpack('<H', self.read(2))[0]

    def read_u32(self) -> int:
        return struct.unpack('<I', self.read(4))[0]

    def read_s32(self) -> int:
        return struct.unpack('<i', self.read(4))[0]

    def read_string(self, max_len: int = 4096) -> str:
        out = bytearray()
        while len(out) < max_len:
            ch = self.read(1)
            if ch == b'\x00':
                break
            out += ch
        else:
            # consume until null if over max
            while self.read(1) != b'\x00':
                pass
        return out.decode('latin-1', errors='replace')

    def seek(self, pos: int) -> None:
        if pos < 0 or pos > self.n:
            raise EOFError(f"seek out of range: {pos}")
        self.pos = pos

    def tell(self) -> int:
        return self.pos


def _decode_bmp_bytes(bmp_bytes: bytes) -> Image.Image:
    """Decode a BMP/DIB byte blob (faithful DIB path; no silent fallback)."""
    if bmp_bytes[:2] == b'BM':
        return _decode_raw_dib(bmp_bytes).convert('RGBA')
    # Raw DIB blob
    return _decode_raw_dib(bmp_bytes).convert('RGBA')


def _decode_rle8(bits: bytes, width: int, height: int) -> bytes:
    # BI_RLE8 expansion to uncompressed 8bpp rows (row_size padded to 4).
    row_size = ((width * 8 + 31) // 32) * 4
    out = bytearray(row_size * height)
    x = 0
    y = 0  # bottom-up row index
    i = 0
    def _set(px, py, val):
        if 0 <= px < width and 0 <= py < height:
            out[py * row_size + px] = val
    while i + 1 <= len(bits) and y < height:
        b0 = bits[i]; b1 = bits[i+1] if i+1 < len(bits) else 0; i += 2
        if b0 != 0:
            count = b0
            val = b1
            for _ in range(count):
                if x < width:
                    _set(x, y, val)
                x += 1
        else:
            if b1 == 0:  # end of line
                x = 0; y += 1
            elif b1 == 1:  # end of bitmap
                break
            elif b1 == 2:  # delta
                if i + 1 > len(bits):
                    break
                dx = bits[i]; dy = bits[i+1]; i += 2
                x += dx; y += dy
            else:  # absolute mode
                count = b1
                for k in range(count):
                    if i >= len(bits):
                        break
                    val = bits[i]; i += 1
                    if x < width:
                        _set(x, y, val)
                    x += 1
                if count % 2 == 1 and i < len(bits):
                    i += 1  # pad byte
    return bytes(out)


def _decode_rle4(bits: bytes, width: int, height: int) -> bytes:
    row_size = ((width * 4 + 31) // 32) * 4
    out = bytearray(row_size * height)
    x = 0
    y = 0
    i = 0
    def _set(px, py, val):
        if 0 <= px < width and 0 <= py < height:
            off = py * row_size + (px // 2)
            if px % 2 == 0:
                out[off] = (out[off] & 0x0F) | ((val & 0x0F) << 4)
            else:
                out[off] = (out[off] & 0xF0) | (val & 0x0F)
    while i + 1 <= len(bits) and y < height:
        b0 = bits[i]; b1 = bits[i+1] if i+1 < len(bits) else 0; i += 2
        if b0 != 0:
            count = b0
            for n in range(count):
                val = ((b1 >> 4) & 0x0F) if (n % 2 == 0) else (b1 & 0x0F)
                if x < width:
                    _set(x, y, val)
                x += 1
        else:
            if b1 == 0:
                x = 0; y += 1
            elif b1 == 1:
                break
            elif b1 == 2:
                if i + 1 > len(bits):
                    break
                dx = bits[i]; dy = bits[i+1]; i += 2
                x += dx; y += dy
            else:
                count = b1
                bytes_needed = (count + 1) // 2
                for n in range(count):
                    byte_index = n // 2
                    if i + byte_index >= len(bits):
                        break
                    byte = bits[i + byte_index]
                    val = ((byte >> 4) & 0x0F) if (n % 2 == 0) else (byte & 0x0F)
                    if x < width:
                        _set(x, y, val)
                    x += 1
                i += bytes_needed
                if bytes_needed % 2 == 1 and i < len(bits):
                    i += 1
    return bytes(out)


def _decode_dib_core_or_info(data: bytes, *, bits_offset: int | None = None) -> Image.Image:
    """Faithful-ish DIB decode (BITMAPINFOHEADER/CORE), including RLE8/RLE4 expansion."""
    if len(data) < 12:
        raise ValueError("DIB too small")
    hdr_size = struct.unpack_from('<I', data, 0)[0]
    if hdr_size == 12:
        # BITMAPCOREHEADER
        width = struct.unpack_from('<h', data, 4)[0]
        height_raw = struct.unpack_from('<h', data, 6)[0]
        planes = struct.unpack_from('<H', data, 8)[0]
        bpp = struct.unpack_from('<H', data, 10)[0]
        compression = 0  # BI_RGB
        clr_used = 0
    elif hdr_size >= 40:
        width = struct.unpack_from('<i', data, 4)[0]
        height_raw = struct.unpack_from('<i', data, 8)[0]
        planes = struct.unpack_from('<H', data, 12)[0]
        bpp = struct.unpack_from('<H', data, 14)[0]
        compression = struct.unpack_from('<I', data, 16)[0]
        clr_used = struct.unpack_from('<I', data, 32)[0] if len(data) >= 36 else 0
    else:
        raise ValueError(f"Unsupported DIB header size: {hdr_size}")

    if bpp == 0:
        raise ValueError("Invalid bpp 0")
    height = abs(int(height_raw))
    top_down = int(height_raw) < 0

    if clr_used == 0 and bpp <= 8:
        clr_used = 1 << bpp
    palette_off = hdr_size
    palette: List[Tuple[int,int,int,int]] = []
    if hdr_size == 12:
        # RGBTRIPLE entries
        for i in range(clr_used):
            off = palette_off + i * 3
            if off + 3 <= len(data):
                b, g, r = data[off:off+3]
                palette.append((r, g, b, 255))
        colors_bytes = clr_used * 3
    else:
        for i in range(clr_used):
            off = palette_off + i * 4
            if off + 4 <= len(data):
                b, g, r, _a = data[off:off+4]
                palette.append((r, g, b, 255))
        colors_bytes = clr_used * 4

    # Determine bits offset.
    if bits_offset is None:
        bits_offset = palette_off + colors_bytes
    bits = data[bits_offset:]
    row_size = ((width * bpp + 31) // 32) * 4

    # Convert RLE to uncompressed rows (bottom-up) like original draw path expects non-RLE.
    if compression == 1:  # BI_RLE8
        if bpp != 8:
            raise ValueError("BI_RLE8 but bpp != 8")
        bits = _decode_rle8(bits, width, height)
        compression = 0
        top_down = False
    elif compression == 2:  # BI_RLE4
        if bpp != 4:
            raise ValueError("BI_RLE4 but bpp != 4")
        bits = _decode_rle4(bits, width, height)
        compression = 0
        top_down = False
    elif compression not in (0,):
        # BI_BITFIELDS and others not expected in these assets.
        raise ValueError(f"Unsupported DIB compression: {compression}")

    if bpp == 8:
        img = Image.new('RGBA', (width, height))
        pixels = img.load()
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            for col in range(width):
                off = src_row * row_size + col
                idx = bits[off] if off < len(bits) else 0
                pixels[col, row] = palette[idx] if idx < len(palette) else (idx, idx, idx, 255)
        return img
    if bpp == 4:
        img = Image.new('RGBA', (width, height))
        pixels = img.load()
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            for col in range(width):
                off = src_row * row_size + col // 2
                byte = bits[off] if off < len(bits) else 0
                idx = (byte >> 4) if (col % 2 == 0) else (byte & 0x0F)
                pixels[col, row] = palette[idx] if idx < len(palette) else (idx*17, idx*17, idx*17, 255)
        return img
    if bpp == 1:
        colors = palette if len(palette) >= 2 else [(0,0,0,255),(255,255,255,255)]
        img = Image.new('RGBA', (width, height))
        pixels = img.load()
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            for col in range(width):
                off = src_row * row_size + col // 8
                byte = bits[off] if off < len(bits) else 0
                bit = (byte >> (7 - (col % 8))) & 1
                pixels[col, row] = colors[bit] if bit < len(colors) else (255,255,255,255)
        return img
    if bpp == 24:
        raw = bytearray(width * height * 3)
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            src_off = src_row * row_size
            dst_off = row * width * 3
            raw[dst_off:dst_off+width*3] = bits[src_off:src_off+width*3]
        img = Image.frombytes('RGB', (width, height), bytes(raw), 'raw', 'BGR')
        return img.convert('RGBA')
    if bpp == 32:
        raw = bytearray(width * height * 4)
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            src_off = src_row * row_size
            dst_off = row * width * 4
            raw[dst_off:dst_off+width*4] = bits[src_off:src_off+width*4]
        img = Image.frombytes('RGBA', (width, height), bytes(raw), 'raw', 'BGRA')
        return img
    raise ValueError(f"Unsupported DIB bpp: {bpp}")


def _decode_raw_dib(data: bytes) -> Image.Image:
    """DIB decode (BITMAPINFOHEADER/CORE) with RLE expansion (ConvertToNonRLE equivalent)."""
    # If a BMP file header is present, respect bfOffBits.
    if data[:2] == b'BM' and len(data) >= 14:
        bf_off_bits = struct.unpack_from('<I', data, 10)[0]
        return _decode_dib_core_or_info(data[14:], bits_offset=max(0, bf_off_bits - 14))
    return _decode_dib_core_or_info(data)


def _read_compressed_buffer(r: _Reader) -> bytes:
    uncomp_size = r.read_u32()
    comp_size = r.read_u32()
    comp = r.read(comp_size)
    if uncomp_size == 0:
        return b''
    out = zlib.decompress(comp)
    # some files may not match exactly; be tolerant
    return out


def _read_local_palette_if_present(r: _Reader, palette_type: int, global_palette: List[Tuple[int,int,int,int]]) -> List[Tuple[int,int,int,int]]:
    if palette_type == AIP_NOPALETTE:
        return []
    if palette_type == AIP_GLOBALPALETTE:
        return list(global_palette)
    if palette_type == AIP_LOCALPALETTE:
        # Local palette stored inline: INT16 tag (AK_COLORPALETTE), INT16 size, then palette entries
        ntag = r.read_s16()
        if ntag != AK_COLORPALETTE:
            # Some files may not include the tag; try to recover by treating ntag as count? unlikely.
            raise ValueError(f"Expected AK_COLORPALETTE tag, got {ntag}")
        _size = r.read_s16()
        return _read_palette(r)
    if palette_type == AIP_MONOCHROME:
        return [(255,255,255,255), (0,0,0,255)]
    if palette_type == AIP_MASKEDMONO:
        # 00=blank,01=aura,10=black,11=white (source comment)
        return [(255,255,255,0), (0,0,0,128), (0,0,0,255), (255,255,255,255)]
    if palette_type == AIP_DUALMASK:
        return [(255,255,255,0), (255,255,255,255), (0,0,0,255), (0,0,0,255)]
    return list(global_palette)


def _load_zlib_image(r: _Reader, palette_type: int, global_palette: List[Tuple[int,int,int,int]]) -> Optional[Image.Image]:
    """Port of CAvatarFileZlibImage::Read (avbfile.cpp)."""
    palette = _read_local_palette_if_present(r, palette_type, global_palette)

    dw_header_size = r.read_u32()
    if dw_header_size < 40 or dw_header_size > 40 * 16:
        # Some files may have different layout; try fallback
        raise ValueError(f"Bad BITMAPINFOHEADER size: {dw_header_size}")

    # Read rest of BITMAPINFOHEADER (dw_header_size total including the size field already read)
    rest = r.read(dw_header_size - 4)
    hdr = struct.pack('<I', dw_header_size) + rest
    # Parse key fields
    width = struct.unpack_from('<i', hdr, 4)[0]
    height_raw = struct.unpack_from('<i', hdr, 8)[0]
    planes = struct.unpack_from('<H', hdr, 12)[0]
    bpp = struct.unpack_from('<H', hdr, 14)[0]
    compression = struct.unpack_from('<I', hdr, 16)[0]
    clr_used = struct.unpack_from('<I', hdr, 32)[0] if len(hdr) >= 36 else 0
    if bpp == 0:
        raise ValueError("Invalid bpp 0")
    height = abs(height_raw)
    top_down = height_raw < 0

    # Read compressed pixel bits
    uncomp_size = r.read_u32()
    comp_size = r.read_u32()
    comp = r.read(comp_size)
    bits = zlib.decompress(comp) if comp_size else b''
    if uncomp_size and len(bits) != uncomp_size:
        log.debug("zlib decompressed size mismatch: expected=%s got=%s offset=%s", uncomp_size, len(bits), r.tell())

    # Build palette for PIL
    if not palette:
        if bpp <= 8:
            ncolors = clr_used or (1 << bpp)
            palette = [(i, i, i, 255) for i in range(ncolors)]
        else:
            palette = []

    # Construct image from bits
    row_size = ((width * bpp + 31) // 32) * 4
    if bpp == 8:
        img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        px = img.load()
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            for col in range(width):
                off = src_row * row_size + col
                idx = bits[off] if off < len(bits) else 0
                if idx < len(palette):
                    px[col, row] = palette[idx]
                else:
                    px[col, row] = (idx, idx, idx, 255)
        return img
    elif bpp == 4:
        img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        px = img.load()
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            for col in range(width):
                off = src_row * row_size + col // 2
                byte = bits[off] if off < len(bits) else 0
                idx = (byte >> 4) if (col % 2 == 0) else (byte & 0x0F)
                if idx < len(palette):
                    px[col, row] = palette[idx]
                else:
                    px[col, row] = (idx*17, idx*17, idx*17, 255)
        return img
    elif bpp == 1:
        colors = palette if len(palette) >= 2 else [(0,0,0,255),(255,255,255,255)]
        img = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        px = img.load()
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            for col in range(width):
                off = src_row * row_size + col // 8
                byte = bits[off] if off < len(bits) else 0
                bit = (byte >> (7 - (col % 8))) & 1
                px[col, row] = colors[bit] if bit < len(colors) else (255,255,255,255)
        return img
    elif bpp == 24:
        # raw BGR rows
        out = Image.new('RGBA', (width, height))
        # build BGR buffer in top-down form for PIL
        raw = bytearray(width * height * 3)
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            dst_row = row
            src_off = src_row * row_size
            dst_off = dst_row * width * 3
            raw[dst_off:dst_off+width*3] = bits[src_off:src_off+width*3]
        img = Image.frombytes('RGB', (width, height), bytes(raw), 'raw', 'BGR')
        return img.convert('RGBA')
    elif bpp == 32:
        raw = bytearray(width * height * 4)
        for row in range(height):
            src_row = row if top_down else (height - 1 - row)
            dst_row = row
            src_off = src_row * row_size
            dst_off = dst_row * width * 4
            raw[dst_off:dst_off+width*4] = bits[src_off:src_off+width*4]
        img = Image.frombytes('RGBA', (width, height), bytes(raw), 'raw', 'BGRA')
        return img
    else:
        raise ValueError(f"Unsupported DIB bpp in zlib image: {bpp}")


def _load_dib_image(r: _Reader) -> Optional[Image.Image]:
    """Port of CAvatarFileDIBImage::Read / CAvatarDIB::Load for DIB-stored images."""
    start = r.tell()
    filehdr = r.read(14)
    if filehdr[:2] != b'BM':
        # Raw DIB (no BITMAPFILEHEADER) - decode from offset.
        r.seek(start)
        data = r.read()
        return _decode_raw_dib(data)
    bf_size = struct.unpack_from('<I', filehdr, 2)[0]
    if bf_size < 14:
        raise ValueError(f"Invalid BMP bfSize: {bf_size}")
    rest = r.read(bf_size - 14)
    return _decode_bmp_bytes(filehdr + rest)


def _load_pose_image(r: _Reader, offset: int, fmt: int, palette_type: int, global_palette: List[Tuple[int,int,int,int]]) -> Optional[Image.Image]:
    if offset == 0:
        return None
    r.seek(offset)
    if fmt == AIF_LZDEFLATE:
        # Detect layout deterministically (no fallback guessing).
        # 1) CAvatarFileZlibImage layout: [local palette tag?] + BITMAPINFOHEADER size + header + compressed pixel bits
        # 2) Compressed BMP blob: (uncomp_size, comp_size, zlib(BMP file bytes))
        peek = r.read(4)
        r.seek(offset)
        v0 = struct.unpack_from('<H', peek, 0)[0]
        v1 = struct.unpack_from('<I', peek, 0)[0]
        if v0 == AK_COLORPALETTE or v1 in (40, 108, 124):
            img = _load_zlib_image(r, palette_type, global_palette)
            return _postprocess_image(img, palette_type) if img is not None else None
        # Compressed BMP blob layout
        bmp_bytes = _read_compressed_buffer(r)
        img = _decode_bmp_bytes(bmp_bytes)
        return _postprocess_image(img, palette_type) if img is not None else None
    elif fmt == AIF_DIB:
        img = _load_dib_image(r)
        return _postprocess_image(img, palette_type) if img is not None else None
    else:
        # Unknown format: treat as compressed buffer containing DIB/BMP bytes.
        bmp_bytes = _read_compressed_buffer(r)
        img = _decode_bmp_bytes(bmp_bytes)
        return _postprocess_image(img, palette_type) if img is not None else None


def _postprocess_image(img: Image.Image, palette_type: int) -> Image.Image:
    rgba = img.convert('RGBA')
    if palette_type == AIP_MASKEDMONO:
        # Original masked mono uses a 4-color palette (see avbfile.cpp MaskedMonoPalette).
        # Map mask/blank colors to transparency for composition; keep drawing colors opaque.
        px = rgba.load()
        w,h = rgba.size
        out = Image.new('RGBA',(w,h),(0,0,0,0))
        op = out.load()
        for y in range(h):
            for x in range(w):
                r,g,b,a = px[x,y]
                if (r,g,b) == (255,255,255):
                    op[x,y] = (255,255,255,255)  # white
                elif (r,g,b) == (0,0,0):
                    op[x,y] = (0,0,0,255)        # black
                elif (r,g,b) == (128,0,0):
                    # aura/mask color in original palette
                    op[x,y] = (0,0,0,0)
                elif (r,g,b) == (0,0,128):
                    # mask color in original palette
                    op[x,y] = (0,0,0,0)
                else:
                    # preserve unexpected colors
                    op[x,y] = (r,g,b,a)
        return out
    if palette_type == AIP_DUALMASK:
        # Dual-mask: keep alpha from decoded values where possible.
        return rgba
    return rgba


def _read_palette(r: _Reader) -> List[Tuple[int, int, int, int]]:
    n = r.read_s16()
    if n < 0 or n > 2048:
        raise ValueError(f"bad palette size: {n}")
    out = []
    for _ in range(n):
        # stored as 3-byte RGB values per source
        rgb = r.read(3)
        out.append((rgb[0], rgb[1], rgb[2], 255))
    return out


def _make_pose(poses: List[Pose], offsets, formats, palette_types) -> int:
    # CAvatarX::CreatePoseWithMask: appends pose and returns 1-based index
    p = Pose(pose_id=len(poses) + 1, offsets=tuple(offsets), formats=tuple(formats), palette_types=tuple(palette_types))
    poses.append(p)
    return p.pose_id


def _load_pose_images(avatar: AvatarAsset, data: bytes) -> None:
    r = _Reader(data)
    for p in avatar.poses:
        if p.image is not None:
            continue
        imgs = [None, None, None]
        for i in range(3):
            off = p.offsets[i]
            if off and off < len(data):
                try:
                    imgs[i] = _load_pose_image(r, off, p.formats[i], p.palette_types[i], avatar.palette)
                except Exception:
                    log.exception("Failed to load pose image (avatar=%s pose_id=%s slot=%s offset=%s fmt=%s pal=%s)", avatar.name, p.pose_id, i, off, p.formats[i], p.palette_types[i])
                    raise
        if any(imgs):
            p.image = PoseImage(drawing=imgs[0], mask=imgs[1], aura=imgs[2])


def _apply_mask(drawing: Optional[Image.Image], mask: Optional[Image.Image]) -> Optional[Image.Image]:
    if drawing is None:
        return None
    d = drawing.convert('RGBA')
    if mask is None:
        return d
    m = mask.convert('L')
    # Original draws drawing and mask as separate DIBs blitted at same top-left origin.
    # Sizes can differ (mask may be smaller/larger than drawing) in real assets.
    if m.size != d.size:
        log.debug("Mask size differs from drawing: drawing=%s mask=%s (aligning at top-left)", d.size, m.size)
        # Align at top-left on a canvas matching drawing size.
        # Areas outside mask are treated as opaque (255) to preserve drawing,
        # matching "no mask there" rather than forcing transparency.
        m_canvas = Image.new('L', d.size, 255)
        m_canvas.paste(m, (0, 0))
        m = m_canvas
    d.putalpha(m)
    return d


def get_pose_image(avatar: AvatarAsset, pose_id: int) -> Optional[Image.Image]:
    if pose_id <= 0 or pose_id > len(avatar.poses):
        return None
    p = avatar.poses[pose_id - 1]
    if p.image is None:
        return None
    # Prefer composed drawing+mask
    img = _apply_mask(p.image.drawing, p.image.mask)
    return img


def parse_avatar(data: bytes, load_images: bool = True) -> AvatarAsset:
    r = _Reader(data)
    magic = r.read_s16() & 0xFFFF
    atype = r.read_s16()
    version = r.read_s16()
    if magic not in (AF_MAGICNUM, AF_MAGICNUM_NEW):
        raise ValueError(f"Not an AVB file (magic=0x{magic:04x})")
    av = AvatarAsset(avatar_type=atype, version=version)

    n_resources_adjustment = 0
    # tag loop
    while r.tell() < r.n:
        tag = r.read_s16()
        size = None
        if tag >= AK_ICON_NEW:
            size = r.read_s16()
        if tag == AK_STARTDATA:
            break
        if tag == AK_NAME:
            av.name = r.read_string(60)
        elif tag == AK_ORIGINAL_URL:
            av.original_url = r.read_string(512)
        elif tag == AK_OVERRIDE_URL:
            av.new_url = r.read_string(512)
        elif tag == AK_COPYRIGHT:
            av.copyright = r.read_string(256)
        elif tag == AK_STYLE:
            av.style = r.read_s16() & 0xFF
        elif tag == AK_FLAGS:
            av.flags = r.read_s16() & 0xFF
        elif tag == AK_USAGE_FLAGS:
            _ = r.read_u8()
        elif tag == AK_COLORPALETTE:
            av.palette = _read_palette(r)
        elif tag == AK_OFFSET_ADJUSTMENT:
            n_resources_adjustment += r.read_s32()
        elif tag in (AK_ICON, AK_ICON_NEW):
            if tag == AK_ICON:
                off = r.read_u32()
                fmt = AIF_DIB
                pal = AIP_NOPALETTE
            else:
                off = r.read_u32(); fmt = r.read_u8(); pal = r.read_u8()
            if n_resources_adjustment and off:
                off = (off + n_resources_adjustment) & 0xFFFFFFFF
            av.icon_pose_id = _make_pose(av.poses, [off,0,0], [fmt,0,0], [pal,0,0])
        elif tag in (AK_NBODIES, AK_NBODIES2):
            _read_body_recs(r, av, old_tag=(tag == AK_NBODIES), adj=n_resources_adjustment)
        elif tag in (AK_NFACES, AK_NFACES2):
            _read_face_recs(r, av, old_tag=(tag == AK_NFACES), adj=n_resources_adjustment)
        elif tag in (AK_NTORSOS, AK_NTORSOS2):
            _read_torso_recs(r, av, old_tag=(tag == AK_NTORSOS), adj=n_resources_adjustment)
        elif tag == AK_BACKDROP:
            # should not appear in avatar files, but skip if present
            if size is not None:
                r.read(size)
            else:
                pass
        elif tag == AK_ENDDATA:
            break
        else:
            if size is not None:
                # skip unknown new tag
                r.seek(r.tell() + size)
            else:
                # unknown old tag without size - cannot safely skip; bail
                break

    if load_images:
        # load images from the original full data buffer (offsets are absolute in file)
        _load_pose_images(av, data)
    return av


def _read_body_recs(r: _Reader, av: AvatarAsset, old_tag: bool, adj: int) -> None:
    n = r.read_s16()
    prev_off = 0
    for _ in range(n):
        if old_tag:
            # olddata: 4*3 + 2 + 1 + 2 + 2 + 16 = 35
            buf = r.read(35)
            dwImageOffset, dwMaskOffset, dwAuraOffset, nEmotion, byIntensity, x, y = struct.unpack_from('<iii h B h h', buf, 0)
            byImageFormat = byMaskFormat = byAuraFormat = 0
            byImagePaletteType = byMaskPaletteType = byAuraPaletteType = 0
        else:
            # newdata: 4*3 + 2 + 1 + 2 + 2 + 6 = 25
            buf = r.read(25)
            dwImageOffset, dwMaskOffset, dwAuraOffset, nEmotion, byIntensity, x, y, byImageFormat, byMaskFormat, byAuraFormat, byImagePaletteType, byMaskPaletteType, byAuraPaletteType = struct.unpack_from('<iii h B h h BBBBBB', buf, 0)
        offsets = [dwImageOffset & 0xFFFFFFFF, dwMaskOffset & 0xFFFFFFFF, dwAuraOffset & 0xFFFFFFFF]
        formats = [byImageFormat, byMaskFormat, byAuraFormat]
        paltypes = [byImagePaletteType, byMaskPaletteType, byAuraPaletteType]
        if offsets[0] != prev_off:
            if adj:
                offsets = [((o + adj) & 0xFFFFFFFF) if o else 0 for o in offsets]
            pose_id = _make_pose(av.poses, offsets, formats, paltypes)
            prev_off = offsets[0]
        else:
            pose_id = av.bodies[-1].pose_id if av.bodies else 0
        av.bodies.append(BodyRec(pose_id=pose_id, emotion=emotion_index_to_float(nEmotion), intensity=byIntensity/255.0, face_x=x, face_y=y))


def _read_face_recs(r: _Reader, av: AvatarAsset, old_tag: bool, adj: int) -> None:
    n = r.read_s16()
    prev_off = 0
    for _ in range(n):
        if old_tag:
            # olddata: 4*3 + 2 + 1 + 2+2+2+2+2+2 + 16 = 43
            buf = r.read(43)
            dwImageOffset, dwMaskOffset, dwAuraOffset, nEmotion, byIntensity, cx, cy, d_cx, d_cy, x, y = struct.unpack_from('<iii h B h h h h h h', buf, 0)
            byImageFormat = byMaskFormat = byAuraFormat = 0
            byImagePaletteType = byMaskPaletteType = byAuraPaletteType = 0
        else:
            # newdata: 27 + 6 = 33
            buf = r.read(33)
            dwImageOffset, dwMaskOffset, dwAuraOffset, nEmotion, byIntensity, cx, cy, d_cx, d_cy, x, y, byImageFormat, byMaskFormat, byAuraFormat, byImagePaletteType, byMaskPaletteType, byAuraPaletteType = struct.unpack_from('<iii h B h h h h h h BBBBBB', buf, 0)
        offsets = [dwImageOffset & 0xFFFFFFFF, dwMaskOffset & 0xFFFFFFFF, dwAuraOffset & 0xFFFFFFFF]
        formats = [byImageFormat, byMaskFormat, byAuraFormat]
        paltypes = [byImagePaletteType, byMaskPaletteType, byAuraPaletteType]
        if offsets[0] != prev_off:
            if adj:
                offsets = [((o + adj) & 0xFFFFFFFF) if o else 0 for o in offsets]
            pose_id = _make_pose(av.poses, offsets, formats, paltypes)
            prev_off = offsets[0]
        else:
            pose_id = av.faces[-1].pose_id if av.faces else 0
        av.faces.append(FaceRec(pose_id=pose_id, emotion=emotion_index_to_float(nEmotion), intensity=byIntensity/255.0, cx=cx, cy=cy, delta_cx=d_cx, delta_cy=d_cy, x=x, y=y))


def _read_torso_recs(r: _Reader, av: AvatarAsset, old_tag: bool, adj: int) -> None:
    n = r.read_s16()
    prev_off = 0
    for _ in range(n):
        if old_tag:
            # 4*3+2+1+2+2+16 = 35
            buf = r.read(35)
            dwImageOffset, dwMaskOffset, dwAuraOffset, nEmotion, byIntensity, cx, cy = struct.unpack_from('<iii h B h h', buf, 0)
            byImageFormat = byMaskFormat = byAuraFormat = 0
            byImagePaletteType = byMaskPaletteType = byAuraPaletteType = 0
        else:
            # 19 + 6 = 25
            buf = r.read(25)
            dwImageOffset, dwMaskOffset, dwAuraOffset, nEmotion, byIntensity, cx, cy, byImageFormat, byMaskFormat, byAuraFormat, byImagePaletteType, byMaskPaletteType, byAuraPaletteType = struct.unpack_from('<iii h B h h BBBBBB', buf, 0)
        offsets = [dwImageOffset & 0xFFFFFFFF, dwMaskOffset & 0xFFFFFFFF, dwAuraOffset & 0xFFFFFFFF]
        formats = [byImageFormat, byMaskFormat, byAuraFormat]
        paltypes = [byImagePaletteType, byMaskPaletteType, byAuraPaletteType]
        if offsets[0] != prev_off:
            if adj:
                offsets = [((o + adj) & 0xFFFFFFFF) if o else 0 for o in offsets]
            pose_id = _make_pose(av.poses, offsets, formats, paltypes)
            prev_off = offsets[0]
        else:
            pose_id = av.torsos[-1].pose_id if av.torsos else 0
        av.torsos.append(TorsoRec(pose_id=pose_id, emotion=emotion_index_to_float(nEmotion), intensity=byIntensity/255.0, cx=cx, cy=cy))


def parse_backdrop(data: bytes, load_image: bool = True) -> BackdropAsset:
    r = _Reader(data)
    # Detect BMP
    if data[:2] == b'BM':
        img = _decode_bmp_bytes(data)
        return BackdropAsset(name='backdrop', image=img)

    magic = r.read_s16() & 0xFFFF
    atype = r.read_s16()
    version = r.read_s16()
    if magic not in (AF_MAGICNUM, AF_MAGICNUM_NEW):
        raise ValueError(f"Not a backdrop AVB (magic=0x{magic:04x})")
    if atype != AT_BACKDROP:
        raise ValueError(f"Not a backdrop type: {atype}")
    bd = BackdropAsset(version=version)
    n_resources_adjustment = 0
    while r.tell() < r.n:
        tag = r.read_s16()
        size = None
        if tag >= AK_ICON_NEW:
            size = r.read_s16()
        if tag == AK_STARTDATA:
            break
        b_handled = False
        if tag == AK_ORIGINAL_URL:
            bd.original_url = r.read_string(512); b_handled = True
        elif tag == AK_OVERRIDE_URL:
            bd.new_url = r.read_string(512); b_handled = True
        elif tag == AK_COPYRIGHT:
            bd.copyright = r.read_string(256); b_handled = True
        elif tag == AK_OFFSET_ADJUSTMENT:
            n_resources_adjustment += r.read_s32(); b_handled = True
        elif tag == AK_BACKDROP:
            off = r.read_u32(); fmt = r.read_u8(); pal = r.read_u8()
            if n_resources_adjustment and off:
                off = (off + n_resources_adjustment) & 0xFFFFFFFF
            if load_image:
                bd.image = _load_pose_image(_Reader(data), off, fmt, pal, [])
            break
        if not b_handled and size is not None:
            r.seek(r.tell() + size)
        elif not b_handled and size is None and tag not in (AK_BACKDROP,):
            # old tag in backdrop file not supported
            break
    return bd
