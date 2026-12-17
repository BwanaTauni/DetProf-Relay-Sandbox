"""Re-digitize SVG source and preserve browser region edits across resolutions."""
from __future__ import annotations
import base64
import math
from dataclasses import replace
from src.embroidery.planner import StitchConfig, StitchPlan, plan_embroidery
from src.embroidery.regions import chamfer_dist, point_in_region
from src.web.vector_plan import _scaled_settings

def edited_region(region, item: dict[str, object], width: int, height: int):
    """Apply only a non-empty, valid edited polygon; untouched outlines are kept."""
    raw = item.get("thumbnail")
    if not isinstance(raw, list) or not raw:
        return region
    rings = []
    for ring in raw:
        if not isinstance(ring, list) or len(ring) < 3:
            continue
        points = tuple((float(p[0]), float(p[1])) for p in ring
                       if isinstance(p, (list, tuple)) and len(p) == 2)
        if len(points) >= 3 and all(math.isfinite(x+y) for x, y in points):
            rings.append(points)
    if not rings:
        return region
    x0 = max(0, math.floor(min(x for ring in rings for x, _ in ring)))
    y0 = max(0, math.floor(min(y for ring in rings for _, y in ring)))
    x1 = min(width, math.ceil(max(x for ring in rings for x, _ in ring)))
    y1 = min(height, math.ceil(max(y for ring in rings for _, y in ring)))
    bw, bh = x1-x0, y1-y0
    if bw < 1 or bh < 1 or bw*bh > 4_000_000:
        raise ValueError("edited polygon bounds are invalid")
    mask = bytearray(bw*bh)
    edited = replace(region, outline=tuple(rings), bbox=(x0,y0,x1,y1), mask=mask)
    for y in range(bh):
        for x in range(bw):
            mask[y*bw+x] = point_in_region(edited, x0+x+.5, y0+y+.5)
    area = sum(mask)
    if not area:
        return region
    _, max_dist = chamfer_dist(mask, bw, bh)
    return replace(edited, area=area, max_dist=max_dist)

def prepare_vector_plan(source_url: str, base: StitchPlan,
                        payload: dict[str, object], final: bool
                        ) -> tuple[StitchPlan, dict[str, object], float]:
    """Re-digitize SVG geometry at a density appropriate to requested millimeters."""
    if not source_url.startswith("data:image/svg+xml;base64,"):
        return base, payload, .145
    source = base64.b64decode(source_url.partition(",")[2]).decode("utf-8")
    wm = float(payload.get("width_mm", base.width*.145))
    hm = float(payload.get("height_mm", base.height*.145))
    if not all(math.isfinite(v) and v > 0 for v in (wm, hm)):
        raise ValueError("target dimensions must be finite and positive")
    pxmm = 10.0 if final else min(10.0, 680/max(wm, hm))
    scale = min(max(wm*pxmm/base.width, hm*pxmm/base.height),
                2400/max(base.width, base.height))
    cfg = StitchConfig(underlay=False, work_scale=scale,
                       mm_per_px=wm/max(1, base.width*scale))
    fresh = plan_embroidery(source, cfg)
    mm_per_px = wm/max(1, fresh.width)
    mapped = _scaled_settings(base, fresh, payload)
    return fresh, {**payload, "regions": mapped}, mm_per_px
