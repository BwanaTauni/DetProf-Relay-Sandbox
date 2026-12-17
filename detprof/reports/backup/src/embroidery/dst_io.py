"""Tajima DST binary embroidery format exporter and lossless verification reader."""
from __future__ import annotations

import math
from pathlib import Path

from src.embroidery.planner import StitchPlan
from src.embroidery.satin import KIND_SATIN, Stitch

_HEADER_SIZE = 512
_MAX_STEP = 121
_FLAG_STITCH = 0x03
_FLAG_JUMP = 0x83
_FLAG_COLOR = 0xC3
_FLAG_END = 0xF3
_X_BITS = ((40, 81, 2, 0x04, 0x08), (13, 27, 1, 0x04, 0x08), (4, 9, 0, 0x04, 0x08),
           (1, 3, 1, 0x01, 0x02), (0, 1, 0, 0x01, 0x02))
_Y_BITS = ((40, 81, 2, 0x20, 0x10), (13, 27, 1, 0x20, 0x10), (4, 9, 0, 0x20, 0x10),
           (1, 3, 1, 0x80, 0x40), (0, 1, 0, 0x80, 0x40))


def encode_record(dx: int, dy: int, flag: int = _FLAG_STITCH) -> bytes:
    """Encode a single balanced-ternary DST 3-byte record (dx, dy in [-121, 121], +Y up)."""
    if not (-_MAX_STEP <= dx <= _MAX_STEP and -_MAX_STEP <= dy <= _MAX_STEP):
        raise ValueError(f"DST delta out of range [-121, 121]: ({dx}, {dy})")
    b = [0, 0, flag]
    for thresh, val, bi, pos_m, neg_m in _X_BITS:
        if dx > thresh:
            b[bi] |= pos_m; dx -= val
        elif dx < -thresh:
            b[bi] |= neg_m; dx += val
    for thresh, val, bi, pos_m, neg_m in _Y_BITS:
        if dy > thresh:
            b[bi] |= pos_m; dy -= val
        elif dy < -thresh:
            b[bi] |= neg_m; dy += val
    return bytes(b)


def decode_record(rec: bytes | memoryview) -> tuple[int, int, str]:
    """Decode a 3-byte DST record into (dx, dy, kind) with +Y up."""
    b0, b1, b2 = rec[0], rec[1], rec[2]
    if b2 == _FLAG_END and b0 == 0 and b1 == 0:
        return 0, 0, "end"
    dx = ((1 if b0 & 0x01 else 0) - (1 if b0 & 0x02 else 0)
          + (9 if b0 & 0x04 else 0) - (9 if b0 & 0x08 else 0)
          + (3 if b1 & 0x01 else 0) - (3 if b1 & 0x02 else 0)
          + (27 if b1 & 0x04 else 0) - (27 if b1 & 0x08 else 0)
          + (81 if b2 & 0x04 else 0) - (81 if b2 & 0x08 else 0))
    dy = ((1 if b0 & 0x80 else 0) - (1 if b0 & 0x40 else 0)
          + (9 if b0 & 0x20 else 0) - (9 if b0 & 0x10 else 0)
          + (3 if b1 & 0x80 else 0) - (3 if b1 & 0x40 else 0)
          + (27 if b1 & 0x20 else 0) - (27 if b1 & 0x10 else 0)
          + (81 if b2 & 0x20 else 0) - (81 if b2 & 0x10 else 0))
    kind = "color" if (b2 & 0x40) else ("jump" if (b2 & 0x80) else "stitch")
    return dx, dy, kind


def _fmt_signed(val: int) -> str:
    sign = "-" if val < 0 else "+"
    return f"{sign}{abs(val):5d}"


def _build_header(label: str, count: int, colors: int,
                  bounds: tuple[int, int, int, int], end_xy: tuple[int, int]) -> bytes:
    clean = "".join(ch if 32 <= ord(ch) < 127 else "_" for ch in label)[:16]
    min_x, max_x, min_y, max_y = bounds
    fields = (
        f"LA:{clean:<16}\r",
        f"ST:{min(9999999, count):7d}\r",
        f"CO:{min(999, max(0, colors)):3d}\r",
        f"+X:{max(0, max_x):5d}\r",
        f"-X:{max(0, -min_x):5d}\r",
        f"+Y:{max(0, max_y):5d}\r",
        f"-Y:{max(0, -min_y):5d}\r",
        f"AX:{_fmt_signed(end_xy[0])}\r",
        f"AY:{_fmt_signed(end_xy[1])}\r",
        "MX:+    0\r",
        "MY:+    0\r",
        "PD:******\r",
    )
    head = "".join(fields).encode("ascii") + b"\x1a"
    if len(head) > _HEADER_SIZE:
        raise ValueError("DST header exceeds 512 bytes")
    return head + b" " * (_HEADER_SIZE - len(head))


def _emit_move(body: bytearray, dx: int, dy: int, jump: bool) -> int:
    span = max(abs(dx), abs(dy))
    if span == 0:
        return 0
    steps = (span + _MAX_STEP - 1) // _MAX_STEP
    flag = _FLAG_JUMP if (jump or steps > 1) else _FLAG_STITCH
    rx = ry = 0
    for i in range(1, steps + 1):
        nx = round(dx * i / steps)
        ny = round(dy * i / steps)
        body.extend(encode_record(nx - rx, ny - ry, flag))
        rx, ry = nx, ny
    return steps


def _order_for_dst(plan: StitchPlan, minimize_stops: bool) -> list[Stitch]:
    if not minimize_stops:
        return list(plan.stitches)
    rs = {r.rid: r.mode.startswith("satin") for r in plan.regions}
    base = [s for s in plan.stitches if not rs.get(s.region_id, False) and s.kind != KIND_SATIN]
    satin = [s for s in plan.stitches if rs.get(s.region_id, False) or s.kind == KIND_SATIN]
    satin.sort(key=lambda s: (s.color_id, s.region_id))
    return base + satin


def _encode_body(plan: StitchPlan, scale: float, minimize_stops: bool
                 ) -> tuple[bytearray, tuple[int, int, int], tuple[int, int, int, int],
                            tuple[int, int]]:
    ox, oy, body = plan.width * 0.5, plan.height * 0.5, bytearray()
    cx = cy = min_x = max_x = min_y = max_y = n_st = n_jp = n_co = 0
    cur_cid: int | None = None
    cur_rid: int | None = None
    for st in _order_for_dst(plan, minimize_stops):
        if cur_cid is not None and st.color_id != cur_cid:
            body.extend(encode_record(0, 0, _FLAG_COLOR)); n_co += 1
        sx0, sy0 = round((st.x0 - ox) * scale), -round((st.y0 - oy) * scale)
        sx1, sy1 = round((st.x1 - ox) * scale), -round((st.y1 - oy) * scale)
        dx0, dy0 = sx0 - cx, sy0 - cy
        dist = math.hypot(dx0, dy0)
        if cur_cid is None or st.region_id != cur_rid or dist > 22.0:
            n_jp += _emit_move(body, dx0, dy0, jump=True); cx, cy = sx0, sy0
            body.extend(encode_record(0, 0, _FLAG_STITCH)); n_st += 1
        elif dist > 1.5:
            k = _emit_move(body, dx0, dy0, jump=False)
            n_jp += k if max(abs(dx0), abs(dy0)) > _MAX_STEP else 0
            n_st += 0 if max(abs(dx0), abs(dy0)) > _MAX_STEP else k; cx, cy = sx0, sy0
        min_x = cx if cx < min_x else min_x; max_x = cx if cx > max_x else max_x
        min_y = cy if cy < min_y else min_y; max_y = cy if cy > max_y else max_y
        dx1, dy1 = sx1 - cx, sy1 - cy
        if dx1 or dy1:
            k = _emit_move(body, dx1, dy1, jump=False)
            n_jp += k if max(abs(dx1), abs(dy1)) > _MAX_STEP else 0
            n_st += 0 if max(abs(dx1), abs(dy1)) > _MAX_STEP else k; cx, cy = sx1, sy1
        cur_cid, cur_rid = st.color_id, st.region_id
        min_x = cx if cx < min_x else min_x; max_x = cx if cx > max_x else max_x
        min_y = cy if cy < min_y else min_y; max_y = cy if cy > max_y else max_y
    return body, (n_st, n_jp, n_co), (min_x, max_x, min_y, max_y), (cx, cy)


def export_dst(plan: StitchPlan, path: str | Path, mm_per_px: float = 0.145,
               label: str = "EMBROIDERY", minimize_stops: bool = True) -> dict[str, object]:
    """Export a StitchPlan to a binary Tajima .dst file and return export stats."""
    body, (n_st, n_jp, n_co), bounds, end_xy = _encode_body(plan, mm_per_px * 10.0, minimize_stops)
    total = n_st + n_jp + n_co
    body.extend(encode_record(0, 0, _FLAG_END))
    header = _build_header(label, total, n_co, bounds, end_xy)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(header + body)
    return {"bytes": len(header) + len(body), "records": total, "stitches": n_st, "jumps": n_jp,
            "color_changes": n_co, "width_mm": round((bounds[1] - bounds[0]) / 10.0, 1),
            "height_mm": round((bounds[3] - bounds[2]) / 10.0, 1)}


def inspect_dst(path: str | Path) -> dict[str, object]:
    """Decode a Tajima .dst file to verify header, extents, and EOF record."""
    blob = Path(path).read_bytes()
    if len(blob) < _HEADER_SIZE + 3:
        raise ValueError("DST file too short")
    hdr_txt = blob[:_HEADER_SIZE].split(b"\x1a", 1)[0].decode("ascii", errors="replace")
    hdr = dict(ln.split(":", 1) for ln in hdr_txt.split("\r") if ":" in ln)
    x = y = min_x = max_x = min_y = max_y = 0
    counts = {"stitch": 0, "jump": 0, "color": 0}
    has_eof = False
    mv = memoryview(blob)[_HEADER_SIZE:]
    for off in range(0, len(mv) - 2, 3):
        dx, dy, kind = decode_record(mv[off:off + 3])
        if kind == "end":
            has_eof = True
            break
        counts[kind] += 1
        x += dx; y += dy
        if kind == "stitch":
            if x < min_x: min_x = x
            if x > max_x: max_x = x
            if y < min_y: min_y = y
            if y > max_y: max_y = y
    return {"header": {k: v.strip() for k, v in hdr.items()}, "counts": counts,
            "bounds_01mm": (min_x, max_x, min_y, max_y), "end_01mm": (x, y), "eof": has_eof}
