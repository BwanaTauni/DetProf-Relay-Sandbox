"""Immutable one-rectangle overlay on a confirmed high quality vector plan."""
import math
from dataclasses import replace

from src.embroidery.machine_plan import Jump, Penetration, Trim, build_machine_plan
from src.embroidery.planner import StitchConfig, _compute_stats
from src.embroidery.regions import SourceShape, rebuild_regions, fragmented_piece_keys
from src.web.svg_replan import _digitize_scale


def thread(plan, machine):
    """Decline partial, hidden, ambiguous or remapped source pieces."""
    if not plan.sources or not plan.regions or len(set(plan.palette)) != len(plan.palette):
        raise ValueError("drawing_unsupported")
    records = plan.sources[2]
    keys = {(s.index, i) for s in records if not s.is_background for i in range(len(s.pieces))}
    visible = {(r.shape_id, r.piece_index) for r in plan.regions}
    if keys != visible or len(keys) != len(plan.regions) or fragmented_piece_keys(plan.regions, plan.sources):
        raise ValueError("drawing_unsupported")
    if any(plan.stats.get(k) for k in plan.stats if "rejected" in k or "unmapped" in k):
        raise ValueError("drawing_unsupported")
    for event in reversed(machine.events):
        if isinstance(event, Penetration) and event.via == "stitch":
            return event.color_id
    raise ValueError("drawing_empty")


def _bounds(plan, rect, mm):
    if not isinstance(rect, list) or len(rect) != 4 or any(
            type(t) not in (float, int) or not 0 <= t <= 1 for t in rect):
        raise ValueError("drawing_unsupported")
    x, y, u, v = rect
    w, h = plan.width, plan.height
    if min((u-x)*w, (v-y)*h)*mm < 1:
        raise ValueError("drawing_empty")
    # Reserve 1 mm for locks, pull compensation and grid rounding.
    pad = 1/mm
    l, t, right, bottom = x*w-pad, y*h-pad, u*w+pad, v*h+pad
    if min(l, t, w-right, h-bottom) < 0:
        raise ValueError("drawing_overlap")
    for region in plan.regions:
        a, b, c, d = region.bbox
        if a < right and c > l and b < bottom and d > t:
            raise ValueError("drawing_overlap")
    return l, t, right, bottom


def _verify(old, new, rid, cid, bounds):
    n = len(old.events)
    tail = new.events[n:]
    if new.events[:n] != old.events or not tail or not isinstance(tail[0], Trim):
        raise ValueError("drawing_route_changed")
    l, t, r, b = bounds
    w, h = new.source_size
    scale = 10*new.mm_per_px
    previous = None
    count = 0
    for event in tail:
        if isinstance(event, Trim):
            previous = None
            continue
        if not isinstance(event, (Jump, Penetration)) or event.color_id != cid or event.region_id != rid:
            raise ValueError("drawing_route_changed")
        if not (l <= event.x/scale+w/2 <= r and t <= h/2-event.y/scale <= b):
            if isinstance(event, Penetration):
                raise ValueError("drawing_overlap")
        if isinstance(event, Penetration):
            if previous is None or math.dist(previous, (event.x, event.y)) > 65:
                raise ValueError("drawing_route_changed")
            count += event.via == "stitch"
        previous = event.x, event.y
    if not count:
        raise ValueError("drawing_empty")


def add_rectangle(plan, machine, payload, drawing):
    """Append only to a verified baseline. Never transform existing stitches."""
    cid = thread(plan, machine)
    if drawing.get("id") != "draw-1" or drawing.get("rgb") != "#%02x%02x%02x" % plan.palette[cid]:
        raise ValueError("drawing_unsupported")
    mm = machine.mm_per_px
    bounds = _bounds(plan, drawing.get("rect"), mm)
    x, y, u, v = drawing["rect"]
    w, h, records = plan.sources
    ring = ((x*w, y*h), (u*w, y*h), (u*w, v*h), (x*w, v*h))
    sid = max(s.index for s in records)+1
    rid = max(r.rid for r in plan.regions)+1
    shape = SourceShape(sid, cid, plan.palette[cid], False, False, 0., "nonzero", ((ring, ()),))
    cfg = StitchConfig()
    regions, mask = rebuild_regions((w, h, (shape,)), plan.width, plan.height,
                                    plan.scale.cells(cfg.satin_max_hw),
                                    max(1, round(plan.scale.area_cells(cfg.min_area))), plan.scale)
    if len(regions) != 1:
        raise ValueError("drawing_empty")
    region = replace(regions[0], rid=rid, mode="tatami", stitch_angle=0.)
    cmap = plan.color_map[:]
    for i, color in enumerate(mask):
        if color >= 0:
            if cmap[i] >= 0:
                raise ValueError("drawing_overlap")
            cmap[i] = color
    cfg, _, extra, gw, gh = _digitize_scale(plan, [region], payload, mm)
    if (gw, gh) != (plan.width, plan.height) or not extra:
        raise ValueError("drawing_unsupported")
    records = tuple(replace(s, color_id=plan.palette.index(s.rgb)) for s in records)
    regions = plan.regions+(region,)
    stitches = plan.stitches+tuple(extra)
    stats = {**plan.stats, **_compute_stats(regions, stitches, plan.palette, cfg)}
    result = replace(plan, regions=regions, stitches=stitches, color_map=cmap,
                     sources=(w, h, records+(shape,)), stats=stats)
    updated = build_machine_plan(result, mm)
    _verify(machine, updated, rid, cid, bounds)
    return result, updated
