"""Read machine B without inventing A. Coordinates in tenths of mm, +Y up.

Events retain source byte spans [start, stop). Compound records share a span.
A color command can also signal a stop. DST travel never proves a cut.
RGB is an embedded chart in file order, not a guessed thread assignment.
"""
from dataclasses import dataclass
from src.embroidery.dst_io import decode_record


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    x: int
    y: int
    start: int
    stop: int
    uncertainty: str = ""


@dataclass(frozen=True, slots=True)
class ImportedB:
    format: str
    source: bytes
    events: tuple[Event, ...]
    rgb: tuple[str, ...] = ()
    pec_indices: bytes = b""


def _require(ok, offset):
    if not ok:
        raise ValueError(f"Truncated, invalid or unsupported machine data at byte {offset}")


def _dst(data):
    _require(len(data) >= 515 and data.startswith(b"LA:"), 0)
    x = y = 0
    for i in range(512, len(data), 3):
        raw = data[i:i+3]
        _require(len(raw) == 3 and raw[2] & 3 == 3, i)
        dx, dy, kind = decode_record(raw)
        if kind == "end":
            _require(not data[i+3:].strip(b"\x00\x1a "), i+3)
            yield Event("end", x, y, i, i+3)
            return
        _require(raw[2] & 0xc0 != 0x40, i)  # sequin mode affects subsequent records
        for byte in (raw[0], raw[1], raw[2] & 0x3c):
            _require(not (byte & (byte >> 1) & 0x55), i)
        note = ""
        if kind == "color":
            _require(not (dx or dy), i)
            note = "color-or-stop"
        elif kind == "jump":
            note = "possible-trim" if not (dx or dy) else ""
        x += dx
        y += dy
        yield Event(kind, x, y, i, i+3, note)
    raise ValueError("Missing DST end")


def _exp(data):
    i = x = y = 0
    _require(len(data) > 0, 0)
    while i < len(data):
        start = i
        _require(i+2 <= len(data), i)
        control = None
        if data[i] == 128:
            control = data[i+1]
            i += 2
            _require(i+2 <= len(data) and control in (1, 2, 4, 128), start)
        dx, dy = ((v ^ 128) - 128 for v in data[i:i+2])
        i += 2
        if control == 128:
            _require((dx, dy) == (7, 0), start)
            yield Event("trim", x, y, start, i)
            continue
        if control == 1:
            yield Event("color", x, y, start, i, "color-or-stop")
            if not (dx or dy):
                continue
        x += dx
        y += dy
        kind = "jump" if control in (1, 4) else "stitch"
        yield Event(kind, x, y, start, i, "vendor-02" if control == 2 else "")
    yield Event("end", x, y, i, i, "implicit-eof")


def _chart(header):
    """PES v6 standard header without user-defined fill tables."""
    def skip_string(pos):
        _require(pos < len(header), pos)
        return pos + 1 + header[pos]

    pos = 16
    for _ in range(5):
        pos = skip_string(pos)
    pos = skip_string(pos+36) + 24
    _require(pos+8 <= len(header) and header[pos:pos+6] == bytes(6), pos)
    count = int.from_bytes(header[pos+6:pos+8], "little")
    pos += 8
    colors = []
    for _ in range(count):
        pos = skip_string(pos)
        colors.append("#" + header[pos:pos+3].hex())
        pos += 8
        for _ in range(3):
            pos = skip_string(pos)
        _require(pos <= len(header), pos)
    return tuple(colors)


def _axis(data, i, end):
    _require(i < end, i)
    first = data[i]
    if first < 128:
        return (first ^ 64) - 64, 0, i+1
    _require(i+1 < end and not first & 0x40, i)
    n = ((first & 15) << 8) | data[i+1]
    return (n ^ 2048) - 2048, first & 0x30, i+2


def _pec(data, i, end):
    x = y = 0
    while i < end:
        start = i
        if data[i] == 255:
            _require(end-i == 1 or (end-i == 2 and data[i+1] == 0), i)
            yield Event("end", x, y, i, end)
            return
        if data[i:i+2] == b"\xfe\xb0":
            _require(i+3 <= end, i)
            yield Event("color", x, y, i, i+3, "color-or-stop")
            i += 3
            continue
        dx, a, i = _axis(data, i, end)
        dy, b, i = _axis(data, i, end)
        flags = a | b
        if flags == 32:
            yield Event("trim", x, y, start, i)
        x += dx
        y -= dy
        note = "jump-and-trim-flags" if flags == 48 else ""
        yield Event("jump" if flags else "stitch", x, y, start, i, note)
    raise ValueError("Missing PEC end")


def _pes(data):
    _require(data[:8] in (b"#PES0060", b"#PES0001"), 0)
    offset = int.from_bytes(data[8:12], "little")
    block = offset + 512
    _require(offset >= 12 and data[offset:offset+3] == b"LA:", offset)
    _require(data[block+5:block+8] == b"\x31\xff\xf0", block)
    end = block + int.from_bytes(data[block+2:block+5], "little")
    _require(block+16 < end <= len(data), block)
    count = (data[offset+48]+1) % 256
    indices = data[offset+49:offset+49+count]
    colors = _chart(data[:offset]) if data[:8] == b"#PES0060" else ()
    return ImportedB("pes", data, tuple(_pec(data, block+16, end)), colors, indices)


def read_machine(source: bytes, fmt: str) -> ImportedB:
    """Strict supported profiles only. EXP has no signature or explicit end."""
    data = bytes(source)
    fmt = fmt.lower().lstrip(".")
    if fmt == "pes":
        return _pes(data)
    if fmt == "exp":
        return ImportedB(fmt, data, tuple(_exp(data)))
    if fmt == "dst":
        events = tuple(_dst(data))
        colors = []
        for line in data[:512].split(b"\r"):
            if line.startswith(b"TC:#"):
                rgb = line[4:].split(b",")[0]
                _require(len(rgb) == 6 and all(c in b"0123456789abcdefABCDEF" for c in rgb), 0)
                colors.append("#" + rgb.decode("ascii").lower())
        return ImportedB(fmt, data, events, tuple(colors))
    raise ValueError("Expected DST, EXP or PES")
