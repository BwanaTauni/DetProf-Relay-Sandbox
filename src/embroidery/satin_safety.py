"""Satin span splitting and bounded sharp-corner reinforcement."""
from __future__ import annotations
import math
from src.embroidery.satin import KIND_SATIN, Stitch


def _mid(stitch: Stitch) -> tuple[float, float]:
    """Return the center of a satin crossbar."""
    return (stitch.x0 + stitch.x1) * 0.5, (stitch.y0 + stitch.y1) * 0.5


def _split(stitch: Stitch, scale: float) -> list[Stitch]:
    """Split satin spans above 7.5 mm with a small physical overlap.

    W2C.1: only degenerate stitches are dropped here. The span length of a
    satin stitch is its crossbar width, so a blanket minimum (the former
    0.4 mm drop) erased legitimately narrow columns that the generators
    had already emitted under their physical minimum-segment floors
    (Wave 2C). Short-but-nonzero stitches are valid machine penetrations;
    a zero-length stitch (duplicate needle point) is not."""
    length = math.hypot(stitch.x1 - stitch.x0, stitch.y1 - stitch.y0) * scale
    if length <= 1e-6:
        return []
    if stitch.kind != KIND_SATIN or length <= 7.5:
        return [stitch]
    count = math.ceil(length / 7.5)
    overlap = 0.15 / scale
    dx, dy = stitch.x1 - stitch.x0, stitch.y1 - stitch.y0
    result = []
    for index in range(count):
        start = max(0.0, index / count - (overlap / math.hypot(dx, dy)))
        end = min(1.0, (index + 1) / count + (overlap / math.hypot(dx, dy)))
        result.append(stitch._replace(x0=stitch.x0 + dx * start,
                                      y0=stitch.y0 + dy * start,
                                      x1=stitch.x0 + dx * end,
                                      y1=stitch.y0 + dy * end))
    return result


def _is_corner(before: Stitch, current: Stitch, after: Stitch) -> bool:
    """Detect a strong centerline turn across three satin bars."""
    a, b, c = _mid(before), _mid(current), _mid(after)
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], c[0] - b[0], c[1] - b[1]
    la, lb = math.hypot(ux, uy), math.hypot(vx, vy)
    return la > 1e-6 and lb > 1e-6 and (ux * vx + uy * vy) / (la * lb) < 0.5


def smart_corner_fan(stitches: tuple[Stitch, ...],
                     mm_per_px: float) -> tuple[Stitch, ...]:
    """Split long spans and reinforce sharp satin turns with a short fan bridge."""
    expanded = [piece for stitch in stitches for piece in _split(stitch, mm_per_px)]
    out: list[Stitch] = []
    for index, stitch in enumerate(expanded):
        if 0 < index < len(expanded) - 1:
            prev, nxt = expanded[index - 1], expanded[index + 1]
            if (stitch.kind == KIND_SATIN and prev.region_id == stitch.region_id == nxt.region_id
                    and _is_corner(prev, stitch, nxt)):
                p, q = _mid(prev), _mid(nxt)
                out.append(Stitch(p[0], p[1], q[0], q[1], stitch.color_id,
                                  stitch.kind, stitch.width, stitch.region_id))
        out.append(stitch)
    return tuple(out)
