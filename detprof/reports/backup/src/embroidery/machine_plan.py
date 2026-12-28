"""MachineExecutionPlan (B), materialized from StitchPlan (A).

Grid 0.1 mm, centered with +Y up. Explicit rail blocks use interior locks.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from src.embroidery.hole_locks import orient_hole_locks, support_end_locks
from src.embroidery.dst_routes import can_hidden_travel, order_for_dst, split_dst_delta
from src.embroidery.planner import StitchPlan, machine_stitches
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale
from src.embroidery.rail_locks import _anchor_candidates, interior_locks
from src.embroidery.satin import KIND_SATIN, Stitch

_TIE_DELTAS = ((5, 0), (-3, 4), (-2, -4))
_VIA_STITCH, _VIA_CONNECT, _VIA_TIE = "stitch", "connect", "tie"

@dataclass(frozen=True)
class Penetration:
    """Needle position in 0.1 mm, via stitch, connect or tie."""
    x: int
    y: int
    color_id: int
    region_id: int
    kind: int
    via: str
    tie: bool = False
    hidden: bool = False

@dataclass(frozen=True)
class Jump:
    """Non-penetrating machine movement to (x, y) in 0.1 mm units.

    The needle does not pierce the fabric. ``color_id``/``region_id`` carry
    the destination stitch's metadata for diagnostics; there is deliberately
    no stitch ``kind`` — a jump is not a stitch. One logical jump travel may
    materialize as several Jump events (legacy 121-unit splitting)."""
    x: int
    y: int
    color_id: int
    region_id: int

@dataclass(frozen=True)
class Trim:
    """Thread trim at the current needle position (no movement)."""

@dataclass(frozen=True)
class ColorChange:
    """Thread (spool) change to ``color_id`` at the current needle position."""
    color_id: int


MachineEvent = Penetration | Jump | Trim | ColorChange

@dataclass(frozen=True)
class MachineExecutionPlan:
    """B includes travel bounds and separate needle bounds. Thread length in 0.1 mm."""
    events: tuple[MachineEvent, ...]
    bounds: tuple[int, int, int, int]
    end_xy: tuple[int, int]
    thread_units: float
    source_size: tuple[int, int]
    source_stitch_count: int
    mm_per_px: float
    minimize_stops: bool
    units_per_mm: float = 10.0
    origin: str = "design_center"
    y_up: bool = True
    scale_provenance: str = "assumed"   # W2B: provenance of mm_per_px (see PhysicalScale)
    needle_bounds: tuple[int, int, int, int] = (0, 0, 0, 0)
    quantized_zero_count: int = 0
    start_snap_count: int = 0
    rescued_short_stitch_count: int = 0

    def counts(self) -> tuple[int, int, int, int]:
        """Legacy (n_stitch, n_jump, n_color, n_trim) record counts."""
        n_st = n_jp = n_co = trims = 0
        for event in self.events:
            if isinstance(event, Jump):
                n_jp += 1
            elif isinstance(event, Penetration):
                n_st += 1
            elif isinstance(event, Trim):
                trims += 1
                n_jp += 3
            elif isinstance(event, ColorChange):
                n_co += 1
        return n_st, n_jp, n_co, trims

def _tie_events(events: list, cx: int, cy: int, st: Stitch, locks=None) -> None:
    """Append the three physical tie penetrations (net displacement zero)."""
    x, y = cx, cy
    for dx, dy in (locks or {}).get((st.region_id, cx, cy), _TIE_DELTAS):
        x, y = x + dx, y + dy
        events.append(Penetration(x, y, st.color_id, st.region_id, st.kind,
                                  _VIA_TIE, tie=True))

def _jump_events(events: list, cx: int, cy: int, sx: int, sy: int,
                 st: Stitch) -> tuple[int, int]:
    """Append non-penetrating jump movements with the legacy 121-unit splitting."""
    dx, dy = sx - cx, sy - cy
    span = max(abs(dx), abs(dy))
    if span == 0:
        return cx, cy
    steps = (span + 121 - 1) // 121
    for i in range(1, steps + 1):
        events.append(Jump(cx + round(dx * i / steps), cy + round(dy * i / steps),
                           st.color_id, st.region_id))
    return sx, sy

def _route_start(events: list, st: Stitch, sx: int, sy: int, cx: int, cy: int,
                 previous: Stitch | None, thread: float,
                 hidden: bool, force_cut: bool = False, locks=None) -> tuple[int, int, float]:
    """Locks belong to thread runs, including changes of color within one region."""
    dist = math.hypot(sx - cx, sy - cy)
    if previous is None:
        cx, cy = _jump_events(events, cx, cy, sx, sy, st)
        _tie_events(events, cx, cy, st, locks)
        return cx, cy, thread + 15.0

    boundary = previous.region_id != st.region_id
    color_change = previous.color_id != st.color_id
    needs_trim = not color_change and dist > 60.0
    sew_boundary = boundary and not force_cut and not color_change and (hidden or dist <= 15.0)

    if sew_boundary:
        # Concealed/short same-color connection remains one continuous thread run.
        events.append(Penetration(sx, sy, st.color_id, st.region_id, st.kind,
                                  _VIA_CONNECT, hidden=hidden))
        thread += dist
        cx, cy = sx, sy
    elif color_change or boundary or needs_trim or force_cut:
        _tie_events(events, cx, cy, previous, locks)
        events.append(Trim())
        if color_change:
            events.append(ColorChange(st.color_id))
        cx, cy = _jump_events(events, cx, cy, sx, sy, st)
        _tie_events(events, cx, cy, st, locks)
        thread += 30.0  # one lock-off and one lock-in
    elif dist > 22.0 and not hidden:
        cx, cy = _jump_events(events, cx, cy, sx, sy, st)
    elif dist > 1.5:
        events.append(Penetration(sx, sy, st.color_id, st.region_id, st.kind,
                                  _VIA_CONNECT, hidden=hidden))
        thread += dist
        cx, cy = sx, sy
    return cx, cy, thread

def _resolve_build_scale(plan: StitchPlan,
                         mm_per_px: float | None) -> PhysicalScale:
    """An explicit physical scale takes precedence over the plan and legacy defaults."""
    plan_scale = (plan.scale if isinstance(getattr(plan, "scale", None), PhysicalScale)
                  else PhysicalScale(LEGACY_MM_PER_PX))
    if mm_per_px is None:
        return plan_scale
    return PhysicalScale(mm_per_px, plan_scale.provenance)

def _event_bounds(events: list[MachineEvent]) -> tuple[tuple[int, int, int, int],
                                                       tuple[int, int, int, int]]:
    """W3B: separate machine-envelope bounds from the sewn needle bounds."""
    min_x = max_x = min_y = max_y = 0  # machine starts at the design origin
    needle = None
    for event in events:
        if isinstance(event, (Penetration, Jump)):
            x, y = event.x, event.y
            min_x, max_x = min(min_x, x), max(max_x, x)
            min_y, max_y = min(min_y, y), max(max_y, y)
            if isinstance(event, Penetration):
                if needle is None:
                    needle = x, x, y, y
                else:
                    nx0, nx1, ny0, ny1 = needle
                    needle = min(nx0, x), max(nx1, x), min(ny0, y), max(ny1, y)
    return (min_x, max_x, min_y, max_y), needle if needle is not None else (0, 0, 0, 0)

def _emit_stitch_body(events: list[MachineEvent], st: Stitch, sx0: int, sy0: int,
                      sx1: int, sy1: int, cx: int, cy: int, thread: float,
                      hidden: bool) -> tuple[int, int, float, int, int]:
    """W3B: keep short start tolerance, but never erase a representable stitch."""
    snapped = rescued = 0
    if (cx, cy) != (sx0, sy0):
        # If a tolerated start snap lands at the endpoint, restore the start
        # before sewing the intended segment instead of silently omitting it.
        if (cx, cy) == (sx1, sy1):
            events.append(Penetration(sx0, sy0, st.color_id, st.region_id, st.kind,
                                      _VIA_CONNECT, hidden=hidden))
            thread += math.hypot(sx0 - cx, sy0 - cy)
            cx, cy = sx0, sy0
            rescued = 1
        else:
            snapped = 1
    dx, dy = sx1 - cx, sy1 - cy
    if dx or dy:
        for ax, ay in split_dst_delta(dx, dy, 40):
            cx, cy = cx + ax, cy + ay
            events.append(Penetration(cx, cy, st.color_id, st.region_id,
                                      st.kind, _VIA_STITCH))
        thread += math.hypot(dx, dy)
    return cx, cy, thread, snapped, rescued

def _pair_links(plan, region, points, scale):
    """Classify both new joins on the machine grid. None keeps the original route."""
    from shapely.geometry import LineString, Polygon

    if len(region.outline) != 1 or region.is_background or region.is_stroke:
        return None
    if region.holes and len(region.holes) != len(region.hole_outlines):
        return None
    if any(len(r) < 3 for r in (*region.outline, *region.hole_outlines)):
        return None
    polygon = Polygon(region.outline[0], region.hole_outlines)
    if not polygon.is_valid:
        return None
    rid = region.rid
    grid = [(plan.width/2 + x/scale, plan.height/2 - y/scale) for x, y in points]
    # Only replace a pair of real cuts. Never remove existing sewn connections.
    for a, b in ((0, 1), (2, 3)):
        if math.dist(points[a], points[b]) <= 22:
            return None
        if can_hidden_travel(plan, rid, rid, grid[a], grid[b], 65/scale):
            return None
    links = []
    for a, b in ((0, 2), (1, 3)):
        distance = math.dist(points[a], points[b])
        if not 0 < distance <= 15:
            return None
        line = LineString([grid[a], grid[b]])
        links.append(can_hidden_travel(plan, rid, rid, grid[a], grid[b], 15/scale)
                     and polygon.contains_properly(line))
    return links if any(links) else None

def _route_pairs(plan, items, origins, scale):
    """Reverse isolated parallel bars between virtual cuts. Keep uncertain sides cut."""
    def point(x, y):
        return round((x-plan.width/2)*scale), -round((y-plan.height/2)*scale)

    regions = {r.rid: r for r in plan.regions}
    decisions = {}
    for i in range(1, len(items)-1):
        if i in decisions:
            continue
        a, b, c = items[i-1:i+2]
        if b.region_id not in origins or c.region_id not in origins:
            continue
        if len({s.region_id for s in (a, b, c)}) != 3:
            continue
        rid = origins[b.region_id]
        region = regions.get(rid)
        if not region or not region.mode.startswith("satin"):
            continue
        if any(s.kind != KIND_SATIN or s.color_id != region.color_id
               or origins.get(s.region_id, s.region_id) != rid for s in (a, b, c)):
            continue
        pts = [point(*p) for s in (a, b, c) for p in (s[:2], s[2:4])]
        vectors = [(q[0]-p[0], q[1]-p[1]) for p, q in zip(pts[::2], pts[1::2])]
        dx, dy = vectors[1]
        if max(abs(dx), abs(dy)) > 40 or any(dx*x+dy*y <= 0 for x, y in vectors):
            continue
        if any(abs(dx*y-dy*x) > (dx*x+dy*y)/4 for x, y in vectors):
            continue
        links = _pair_links(plan, region, pts[1:5], scale)
        if links:
            items[i] = b._replace(x0=b.x1, y0=b.y1, x1=b.x0, y1=b.y0)
            decisions[i], decisions[i+1] = links
    return decisions

def build_machine_plan(plan: StitchPlan, mm_per_px: float | None = None,
                       minimize_stops: bool = True) -> MachineExecutionPlan:
    """Build B from A once. Does not mutate ``plan``; deterministic.

    Scale (W2B): ``mm_per_px=None`` consumes ``plan.scale``; see
    ``_resolve_build_scale`` for the explicit-argument conflict rules."""
    phys = _resolve_build_scale(plan, mm_per_px)
    return _ordered_plan(plan, phys, minimize_stops, {}, {})[0]

def _rail_block(plan, region, selection, block, mm, options, reverse):
    from src.embroidery.rail_satin import UnsupportedRail, generate_rail_satin

    if region.holes or region.hole_outlines:
        raise UnsupportedRail("holes")
    if region.is_background or region.is_stroke or region.mode not in ("satin_curved", "satin_straight"):
        raise UnsupportedRail("not a satin fill")
    if len(region.outline) != 1 or len(region.outline[0]) != 6:
        raise UnsupportedRail("requires a single six-vertex outline")
    if any(s.kind != KIND_SATIN or s.color_id != region.color_id for s in block):
        raise UnsupportedRail("underlay or mixed block")
    if not isinstance(selection, tuple) or len(selection) != 2 or any(type(n) is not int for n in selection):
        raise UnsupportedRail("invalid rail selection")
    center, step = selection
    if not 0 <= center < 6 or abs(step) != 1:
        raise UnsupportedRail("invalid vertex or direction")
    ox, oy = plan.width/2, plan.height/2
    ring = [((x-ox)*mm, (oy-y)*mm) for x, y in region.outline[0]]
    inner = [ring[(center+i*step) % 6] for i in (-1, 0, 1)]
    outer = [ring[(center+i*step) % 6] for i in (4, 3, 2)]
    stroke = generate_rail_satin(inner, outer, **options)
    points, anchors = interior_locks(stroke.points, ring, region.rid, options["max_stitch_mm"], _anchor_candidates)
    # Keep lock cycles keyed by their grid anchors. The event loop rebuilds
    # both transitions and emits each cycle in its original winding order.
    if reverse:
        points = points[::-1]
    coords = [(ox+x/(10*mm), oy-y/(10*mm)) for x, y in points]
    return [block[0]._replace(x0=x, y0=y, x1=u, y1=v, region_id=region.rid)
            for (x, y), (u, v) in zip(coords, coords[1:])], anchors

def build_rail_plan(plan, selections, *, pitch_mm, compensation_mm, max_stitch_mm,
                    mm_per_px=None, minimize_stops=True, reverse_regions=()):
    """Opt in by {region_id: (inner vertex index, ring step ±1)}. Return B and decisions.

    reverse_regions explicitly swaps entry and exit after fitting locks. It never
    changes the rail sampling direction or reverses emitted machine events.
    Replace only whole ordered blocks after legacy fan processing. Rail compensation
    is measured from the uncompensated outline. Rejected blocks remain untouched.
    """
    options = dict(pitch_mm=pitch_mm, compensation_mm=compensation_mm, max_stitch_mm=max_stitch_mm)
    return _ordered_plan(plan, _resolve_build_scale(plan, mm_per_px), minimize_stops, selections, options,
                         frozenset(reverse_regions))

def _ordered_plan(plan, phys, minimize_stops, selections, options, reverse_regions=()):
    stitches = machine_stitches(plan, phys.mm_per_px)
    region_origins: dict[int, int] = {}
    items = order_for_dst(plan, minimize_stops, stitches, phys, region_origins=region_origins)
    decisions, locks = {}, {}
    if selections:
        from src.embroidery.rail_satin import UnsupportedRail

        for rid, selection in selections.items():
            regions = [r for r in plan.regions if r.rid == rid]
            ids = [i for i, s in enumerate(items) if region_origins.get(s.region_id, s.region_id) == rid]
            if len(regions) != 1 or not ids or ids[-1]-ids[0]+1 != len(ids):
                decisions[rid] = "fallback: missing, ambiguous or discontinuous block"
                continue
            span = slice(ids[0], ids[-1]+1)
            try:
                reverse = rid in reverse_regions
                items[span], anchors = _rail_block(plan, regions[0], selection, items[span],
                                                   phys.mm_per_px, options, reverse)
                locks.update(anchors)
                decisions[rid] = "applied reversed" if reverse else "applied"
            except UnsupportedRail as error:
                decisions[rid] = f"fallback: {error}"
    applied = {rid for rid, _, _ in locks}
    return _emit_plan(plan, phys, minimize_stops, items, region_origins, applied, locks), decisions

def _emit_plan(plan, phys, minimize_stops, items, region_origins, applied, locks):
    mm_per_px = phys.mm_per_px
    scale = mm_per_px * 10.0
    ox, oy = plan.width * 0.5, plan.height * 0.5
    events: list[MachineEvent] = []
    cx = cy = 0
    previous: Stitch | None = None
    thread_units = 0.0
    quantized_zero = start_snaps = rescued_shorts = 0
    links = _route_pairs(plan, items, region_origins, scale) if region_origins else {}
    guard = _hole_guard(plan, scale)
    for index, st in enumerate(items):
        sx0, sy0 = round((st.x0 - ox) * scale), -round((st.y0 - oy) * scale)
        sx1, sy1 = round((st.x1 - ox) * scale), -round((st.y1 - oy) * scale)
        # A nonzero geometric segment may still collapse on the 0.1 mm machine grid.
        # Skip it before thread-run decisions; do not generate fake locks or colors.
        if (sx0, sy0) == (sx1, sy1):
            quantized_zero += 1
            continue
        # Hidden travel uses actual coordinates and source masks, not virtual block IDs.
        prev_rid = region_origins.get(previous.region_id, previous.region_id) if previous else None
        rid = region_origins.get(st.region_id, st.region_id)
        hidden = can_hidden_travel(plan, prev_rid, rid, (ox + cx / scale, oy - cy / scale),
                                   (ox + sx0 / scale, oy - sy0 / scale), 6.5 / mm_per_px)
        cut = prev_rid != rid and (rid in applied or prev_rid in applied)
        local = locks
        if guard and previous and prev_rid == rid and previous.region_id == st.region_id:
            gap = math.hypot(cx-sx0, cy-sy0)
            crosses = 1.5 < gap <= 22 or (hidden and 1.5 < gap <= 60)
        else:
            crosses = False
        if crosses:
            steps = guard(rid, (cx,cy), (sx0,sy0), hidden)
            if steps is not None:
                cut, hidden = True, False
                local = {(s.region_id,x,y): steps[x,y] for s,x,y in ((previous,cx,cy),(st,sx0,sy0)) if (x,y) in steps}
        cx, cy, thread_units = _route_start(events, st, sx0, sy0, cx, cy,
                                            previous, thread_units, hidden, cut or links.get(index) is False, local)
        cx, cy, thread_units, snapped, rescued = _emit_stitch_body(
            events, st, sx0, sy0, sx1, sy1, cx, cy, thread_units, hidden)
        start_snaps += snapped
        rescued_shorts += rescued
        previous = st
    if previous is not None:
        _tie_events(events, cx, cy, previous, locks)
        thread_units += 15.0
    thread_units += sum(sum(math.hypot(*v) for v in steps)-15 for steps in locks.values())
    _orient_hole_locks(events, plan, scale, region_origins)
    if phys.provenance == "caller" and not applied:
        thread_units += support_end_locks(events, plan, scale, Penetration)
    bounds, needle_bounds = _event_bounds(events)
    return MachineExecutionPlan(tuple(events), bounds,
                                (cx, cy), thread_units,
                                (plan.width, plan.height), len(plan.stitches),
                                mm_per_px, minimize_stops,
                                scale_provenance=phys.provenance, needle_bounds=needle_bounds,
                                quantized_zero_count=quantized_zero, start_snap_count=start_snaps,
                                rescued_short_stitch_count=rescued_shorts)

def _orient_hole_locks(events, plan, scale, origins):
    orient_hole_locks(events, plan, scale, origins, Penetration)

def _hole_guard(plan, scale):
    """Check actual grid chords against vector holes, including virtual tatami blocks."""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import nearest_points
    holes = {}
    for r in plan.regions:
        if r.mode != "tatami" or not r.hole_outlines:
            continue
        for ring in r.hole_outlines:
            if len(ring) < 3:
                continue
            h = Polygon([((x-plan.width/2)*scale, (plan.height/2-y)*scale) for x,y in ring])
            if h.is_valid:
                holes.setdefault(r.rid, []).append(h)

    def guard(rid, a, b, hidden):
        if rid not in holes or a == b:
            return None
        line = LineString([a,b])
        for h in holes[rid]:
            if not line.relate_pattern(h, "T********"):
                continue
            ends = [Point(a), Point(b)]
            depth = max(p.distance(h.boundary) if h.contains(p) else 0 for p in ends)
            # A compensated edge may already start inside. Reject a chord going deeper.
            if not hidden and depth and not line.intersects(h.buffer(-depth-1e-6)):
                continue
            steps = {}
            for p in ends:
                if not h.contains(p):
                    continue
                target = nearest_points(p, h.boundary)[1]
                dx, dy = target.x-p.x, target.y-p.y
                u,v = (1 if dx>0 else -1,0) if abs(dx)>abs(dy) else (0,1 if dy>0 else -1)
                k = 1 if u*dy-v*dx >= 0 else -1
                steps[p.coords[0]] = ((5*u,5*v),(-3*u-4*k*v,-3*v+4*k*u),(-2*u+4*k*v,-2*v-4*k*u))
            return steps
        return None
    return guard if holes else None
