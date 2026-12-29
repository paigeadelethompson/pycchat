import struct

from pycchat.assets.avb import (
    _decode_rle8,
    _decode_rle4,
    _decode_dib_core_or_info,
    _postprocess_image,
    AIP_MASKEDMONO,
)


def _make_bmp_8bit(width, height, pixels, palette):
    # Build a simple BI_RGB 8-bit BITMAPINFO + bits
    row_size = ((width * 8 + 31) // 32) * 4
    bits = bytearray(row_size * height)
    for y in range(height):
        for x in range(width):
            bits[y * row_size + x] = pixels[y][x]
    hdr_size = 40
    clr_used = len(palette)
    buf = bytearray()
    buf += struct.pack('<I', hdr_size)
    buf += struct.pack('<i', width)
    buf += struct.pack('<i', height)  # bottom-up
    buf += struct.pack('<HH', 1, 8)
    buf += struct.pack('<IIiiII', 0, 0, 0, 0, clr_used, 0)
    for (r,g,b,a) in palette:
        buf += struct.pack('<BBBB', b, g, r, 0)
    buf += bits
    return bytes(buf)


def test_decode_dib_core_8bit():
    palette = [(255,0,0,255), (0,255,0,255), (0,0,255,255), (255,255,255,255)]
    pixels = [[0,1],[2,3]]
    data = _make_bmp_8bit(2,2,pixels,palette)
    img = _decode_dib_core_or_info(data)
    assert img.size == (2,2)
    # bottom-up: row 0 in pixels is bottom row
    assert img.getpixel((0,1))[:3] == (255,0,0)
    assert img.getpixel((1,0))[:3] == (255,255,255)


def test_decode_rle8_basic():
    # 2 pixels of color 5, end of line, end of bitmap
    # for width=2 height=1
    raw = bytes([2, 5, 0, 0, 0, 1])
    out = _decode_rle8(raw, 2, 1)
    assert out[0] == 5
    assert out[1] == 5


def test_decode_rle4_basic():
    # 2 pixels alternating nibbles 0x1,0x2 encoded as count=2 value=0x12
    raw = bytes([2, 0x12, 0, 0, 0, 1])
    out = _decode_rle4(raw, 2, 1)
    # first pixel high nibble, second low nibble
    assert (out[0] >> 4) & 0xF == 0x1
    assert out[0] & 0xF == 0x2


def test_maskedmono_postprocess_maps_mask_colors_transparent():
    # build a tiny RGBA image with the 4 original palette colors
    from PIL import Image
    img = Image.new('RGBA', (2,2), (0,0,0,0))
    img.putpixel((0,0), (255,255,255,255))  # white
    img.putpixel((1,0), (0,0,0,255))        # black
    img.putpixel((0,1), (128,0,0,255))      # mask color
    img.putpixel((1,1), (0,0,128,255))      # mask color
    out = _postprocess_image(img, AIP_MASKEDMONO)
    assert out.getpixel((0,0)) == (255,255,255,255)
    assert out.getpixel((1,0)) == (0,0,0,255)
    assert out.getpixel((0,1))[3] == 0
    assert out.getpixel((1,1))[3] == 0
