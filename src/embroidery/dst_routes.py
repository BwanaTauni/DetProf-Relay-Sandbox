"""Deterministic nearest-endpoint routing for DST region stitch blocks."""
from __future__ import annotations
import math
from src.embroidery.planner import StitchPlan
from src.embroidery.satin import KIND_SATIN, Stitch


def _reverse(block: list[Stitch]) -> list[Stitch]:
    """Reverse a sewn block without changing stitch identity or width."""
    return [s._replace(x0=s.x1, y0=s.y1, x1=s.x0, y1=s.y0)
            for s in reversed(block)]


def _closest_blocks(blocks: dict[int, list[Stitch]]) -> list[Stitch]:
    """Greedily connect the closest region endpoint, reversing blocks when useful."""
    remaining = sorted(blocks.items())
    result: list[Stitch] = []
    current: tuple[float, float] | None = None
    while remaining:
        if current is None:
            _, block = remaining.pop(0)
            chosen = block
        else:
            candidates = []
            for index, (rid, block) in enumerate(remaining):
                for reverse, point in ((False, (block[0].x0, block[0].y0)),
                                       (True, (block[-1].x1, block[-1].y1))):
                    dist = math.hypot(point[0] - current[0], point[1] - current[1])
                    candidates.append((dist, rid, reverse, index))
            _, _, reverse, index = min(candidates)
            _, block = remaining.pop(index)
            chosen = _reverse(block) if reverse else block
        result.extend(chosen)
        current = chosen[-1].x1, chosen[-1].y1
    return result


def order_for_dst(plan: StitchPlan, minimize_stops: bool,
                  stitches: tuple[Stitch, ...]) -> list[Stitch]:
    """Keep tatami before satin and route each color group by nearest endpoint."""
    if not minimize_stops:
        return list(stitches)
    satin_regions = {r.rid: r.mode.startswith("satin") for r in plan.regions}
    groups: dict[tuple[bool, int], dict[int, list[Stitch]]] = {}
    for stitch in stitches:
        satin = satin_regions.get(stitch.region_id, False) or stitch.kind == KIND_SATIN
        key = satin, stitch.color_id
        groups.setdefault(key, {}).setdefault(stitch.region_id, []).append(stitch)
    return [stitch for key in sorted(groups)
            for stitch in _closest_blocks(groups[key])]
