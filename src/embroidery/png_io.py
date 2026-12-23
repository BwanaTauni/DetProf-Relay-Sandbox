"""Pure-stdlib RGBA PNG reader, writer, and simple image helpers."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

_SIG = b"\x89PNG\r\n\x1a\n"


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _unfilter_row(ftype: int, row: bytearray, prev: bytearray, bpp: int) -> None:
    stride = len(row)
    if ftype == 1:
        for i in range(bpp, stride):
            row[i] = (row[i] + row[i - bpp]) & 255
    elif ftype == 2:
        for i in range(stride):
            row[i] = (row[i] + prev[i]) & 255
    elif ftype == 3:
        for i in range(stride):
            a = row[i - bpp] if i >= bpp else 0
            row[i] = (row[i] + ((a + prev[i]) >> 1)) & 255
    elif ftype == 4:
        for i in range(stride):
            a = row[i - bpp] if i >= bpp else 0
            c = prev[i - bpp] if i >= bpp else 0
            row[i] = (row[i] + _paeth(a, prev[i], c)) & 255


def _to_rgba(raw: bytearray, width: int, height: int, ctype: int) -> bytearray:
    if ctype == 6:
        return raw
    out = bytearray(width * height * 4)
    if ctype == 2:
        for i in range(width * height):
            s, d = i * 3, i * 4
            out[d:d + 3] = raw[s:s + 3]
            out[d + 3] = 255
    elif ctype == 0:
        for i in range(width * height):
            v, d = raw[i], i * 4
            out[d], out[d + 1], out[d + 2], out[d + 3] = v, v, v, 255
    elif ctype == 4:
        for i in range(width * height):
            v, a, d = raw[i * 2], raw[i * 2 + 1], i * 4
            out[d], out[d + 1], out[d + 2], out[d + 3] = v, v, v, a
    else:
        raise ValueError(f"Unsupported PNG color type: {ctype}")
    return out


def read_png_rgba(path: str | Path) -> tuple[int, int, bytearray]:
    """Read an 8-bit PNG file and return (width, height, rgba_bytearray)."""
    blob = Path(path).read_bytes()
    if blob[:8] != _SIG:
        raise ValueError("Invalid PNG signature")
    pos, idat = 8, bytearray()
    width = height = ctype = depth = 0
    while pos < len(blob):
        length = struct.unpack(">I", blob[pos:pos + 4])[0]
        tag = blob[pos + 4:pos + 8]
        chunk = blob[pos + 8:pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height, depth, ctype, _, _, _ = struct.unpack(">IIBBBBB", chunk)
        elif tag == b"IDAT":
            idat.extend(chunk)
        elif tag == b"IEND":
            break
    if depth != 8:
        raise ValueError(f"Unsupported PNG bit depth: {depth}")
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[ctype]
    raw = zlib.decompress(bytes(idat))
    stride = width * bpp
    pixels = bytearray(height * stride)
    prev = bytearray(stride)
    cursor = 0
    for y in range(height):
        ftype = raw[cursor]
        cursor += 1
        row = bytearray(raw[cursor:cursor + stride])
        cursor += stride
        _unfilter_row(ftype, row, prev, bpp)
        pixels[y * stride:(y + 1) * stride] = row
        prev = row
    return width, height, _to_rgba(pixels, width, height, ctype)


def _chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def write_png_rgba(path: str | Path, width: int, height: int, rgba: bytes | bytearray,
                   compress_level: int = 6) -> None:
    """Write an 8-bit RGBA bytearray to a PNG file using Sub filter per row."""
    stride = width * 4
    if len(rgba) != stride * height:
        raise ValueError(f"Expected {stride * height} bytes, got {len(rgba)}")
    raw = bytearray(height * (stride + 1))
    dst = 0
    for y in range(height):
        src = y * stride
        raw[dst] = 0
        raw[dst + 1:dst + 1 + stride] = rgba[src:src + stride]
        dst += stride + 1
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    data = _SIG + _chunk(b"IHDR", ihdr) + _chunk(
        b"IDAT", zlib.compress(bytes(raw), compress_level)) + _chunk(b"IEND", b"")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)


def resize_nn(width: int, height: int, rgba: bytearray, new_w: int,
              new_h: int) -> bytearray:
    """Fast area/bilinear-free nearest resize for diagnostic thumbnails."""
    out = bytearray(new_w * new_h * 4)
    for y in range(new_h):
        sy = min(height - 1, (y * height) // new_h)
        srow, drow = sy * width * 4, y * new_w * 4
        for x in range(new_w):
            sx = min(width - 1, (x * width) // new_w)
            sp, dp = srow + sx * 4, drow + x * 4
            out[dp:dp + 4] = rgba[sp:sp + 4]
    return out


def composite_bg(rgba: bytearray, bg: tuple[int, int, int] = (0, 0, 0)) -> bytearray:
    """Alpha-composite an RGBA buffer over a solid RGB background."""
    out = bytearray(len(rgba))
    br, bgc, bb = bg
    for i in range(0, len(rgba), 4):
        a = rgba[i + 3]
        ia = 255 - a
        out[i] = (rgba[i] * a + br * ia) // 255
        out[i + 1] = (rgba[i + 1] * a + bgc * ia) // 255
        out[i + 2] = (rgba[i + 2] * a + bb * ia) // 255
        out[i + 3] = 255
    return out


def crop_rgba(width: int, height: int, rgba: bytearray, x0: int, y0: int,
              cw: int, ch: int) -> bytearray:
    """Extract a clamped rectangular RGBA crop."""
    x0 = max(0, min(width - cw, x0))
    y0 = max(0, min(height - ch, y0))
    out = bytearray(cw * ch * 4)
    for y in range(ch):
        sp = ((y0 + y) * width + x0) * 4
        dp = y * cw * 4
        out[dp:dp + cw * 4] = rgba[sp:sp + cw * 4]
    return out


def hstack_rgba(panels: list[tuple[int, int, bytearray]], gap: int = 8,
                bg: tuple[int, int, int] = (18, 18, 18)) -> tuple[int, int, bytearray]:
    """Place multiple RGBA images side by side with a solid gap."""
    total_w = sum(p[0] for p in panels) + gap * max(0, len(panels) - 1)
    max_h = max(p[1] for p in panels)
    out = bytearray(total_w * max_h * 4)
    fill = bytes((*bg, 255)) * total_w
    for y in range(max_h):
        out[y * total_w * 4:(y + 1) * total_w * 4] = fill
    ox = 0
    for pw, ph, buf in panels:
        for y in range(ph):
            sp, dp = y * pw * 4, (y * total_w + ox) * 4
            out[dp:dp + pw * 4] = buf[sp:sp + pw * 4]
        ox += pw + gap
    return total_w, max_h, out
