"""Wave 1: MachineExecutionPlan (B) — materialized machine event sequence.

B is built once from the digitization plan (A, ``StitchPlan``) by
``build_machine_plan`` and consumed by the DST serializer. Wave 1 materialized
the legacy DST pipeline; W3A corrects thread-run boundaries and lock order:

    A -> machine_stitches -> order_for_dst -> event loop -> DST bytes

becomes

    A -> build_machine_plan -> B -> DST serializer

Coordinates are machine units of 0.1 mm, origin at the design center, +Y up,
using the same legacy conversion as the former ``dst_io._encode_body``:
``scale = mm_per_px * 10`` applied to plan pixel coordinates, rounded per
endpoint (``round((x - width/2) * scale)``, ``-round((y - height/2) * scale)``).
Event thresholds are the legacy ones, in 0.1 mm units unless noted: running
stitch <= 15 (1.5 mm), jump > 22 (2.2 mm), same-color trim > 60 (6.0 mm),
hidden travel <= 6.5 mm over covered masks, stitch-body delta splitting at
40 (4.0 mm), jump-move splitting at 121 (12.1 mm). Tie-offs are three
physical penetrations with deltas (5,0), (-3,4), (-2,-4) (net zero), marked
by ``tie=True`` on the penetrations themselves. W3A locks only the beginning
and end of a continuous thread run. A cut locks the previous run once, trims
before a color change, then jumps and locks the new run once. A concealed
connection without a cut stays within the same thread run.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from src.embroidery.dst_routes import can_hidden_travel, order_for_dst, split_dst_delta
from src.embroidery.planner import StitchPlan, machine_stitches
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale
from src.embroidery.satin import Stitch

_TIE_DELTAS = ((5, 0), (-3, 4), (-2, -4))
_VIA_STITCH, _VIA_CONNECT, _VIA_TIE = "stitch", "connect", "tie"


@dataclass(frozen=True)
class Penetration:
    """One physical needle penetration (a needle position in 0.1 mm units).

    ``via`` records how the needle arrived: ``stitch`` (body of a stitch,
    after legacy delta splitting), ``connect`` (single route-start stitch
    record, possibly ``hidden`` concealed travel) or ``tie`` (one of the
    three physical tie-off penetrations, also flagged ``tie=True``).
    Non-penetrating travel is never a Penetration; see ``Jump``."""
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
    """Materialized ordered machine operations derived from a StitchPlan.

    ``source_size``/``source_stitch_count`` are the deterministic source
    reference (the A plan this B was built from); ``mm_per_px`` and
    ``minimize_stops`` are the exact builder configuration. ``bounds`` and
    ``end_xy`` replicate the legacy header bookkeeping (bounds updated once
    per source stitch, tie penetrations do not expand them).
    ``thread_units`` is the legacy thread-length accumulator in 0.1 mm."""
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


def _tie_events(events: list, cx: int, cy: int, st: Stitch) -> None:
    """Append the three physical tie penetrations (net displacement zero)."""
    x, y = cx, cy
    for dx, dy in _TIE_DELTAS:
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
                 hidden: bool) -> tuple[int, int, float]:
    """Materialize one transition; locks belong to thread runs, not regions.

    Keep the existing travel/trim distance decisions for same-color routes.
    A color change closes the old thread run even if a region ID is reused.
    Previous-run lock penetrations must carry the previous stitch's metadata.
    """
    dist = math.hypot(sx - cx, sy - cy)
    if previous is None:
        cx, cy = _jump_events(events, cx, cy, sx, sy, st)
        _tie_events(events, cx, cy, st)
        return cx, cy, thread + 15.0

    boundary = previous.region_id != st.region_id
    color_change = previous.color_id != st.color_id
    needs_trim = not color_change and dist > 60.0
    sew_boundary = boundary and not color_change and (hidden or dist <= 15.0)

    if sew_boundary:
        # Concealed/short same-color connection remains one continuous thread run.
        events.append(Penetration(sx, sy, st.color_id, st.region_id, st.kind,
                                  _VIA_CONNECT, hidden=hidden))
        thread += dist
        cx, cy = sx, sy
    elif color_change or boundary or needs_trim:
        _tie_events(events, cx, cy, previous)
        events.append(Trim())
        if color_change:
            events.append(ColorChange(st.color_id))
        cx, cy = _jump_events(events, cx, cy, sx, sy, st)
        _tie_events(events, cx, cy, st)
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
    """W2B scale resolution precedence: explicit argument > plan scale > legacy.

    ``mm_per_px=None`` consumes ``plan.scale`` (the digitization scale carried
    with A). An explicit value is an export-time sizing decision by the caller
    (e.g. web/export paths recompute mm/px from a target physical width after
    resizing the plan grid); it wins, and the exact value used is recorded in
    B (``mm_per_px`` + ``scale_provenance``) — never silently invented here."""
    plan_scale = (plan.scale if isinstance(getattr(plan, "scale", None), PhysicalScale)
                  else PhysicalScale(LEGACY_MM_PER_PX))
    if mm_per_px is None:
        return plan_scale
    return PhysicalScale(mm_per_px, plan_scale.provenance)


def build_machine_plan(plan: StitchPlan, mm_per_px: float | None = None,
                       minimize_stops: bool = True) -> MachineExecutionPlan:
    """Build B from A once. Does not mutate ``plan``; deterministic.

    Scale (W2B): ``mm_per_px=None`` consumes ``plan.scale``; see
    ``_resolve_build_scale`` for the explicit-argument conflict rules."""
    phys = _resolve_build_scale(plan, mm_per_px)
    mm_per_px = phys.mm_per_px
    scale = mm_per_px * 10.0
    stitches = machine_stitches(plan, mm_per_px)
    items = order_for_dst(plan, minimize_stops, stitches, phys)
    ox, oy = plan.width * 0.5, plan.height * 0.5
    events: list[MachineEvent] = []
    cx = cy = min_x = max_x = min_y = max_y = 0
    previous: Stitch | None = None
    thread_units = 0.0
    for st in items:
        sx0, sy0 = round((st.x0 - ox) * scale), -round((st.y0 - oy) * scale)
        sx1, sy1 = round((st.x1 - ox) * scale), -round((st.y1 - oy) * scale)
        hidden = can_hidden_travel(plan, previous.region_id if previous else None, st.region_id,
                                   (ox + cx / scale, oy - cy / scale),
                                   (st.x0, st.y0), 6.5 / mm_per_px)
        cx, cy, thread_units = _route_start(events, st, sx0, sy0, cx, cy,
                                            previous, thread_units, hidden)
        dx, dy = sx1 - cx, sy1 - cy
        if dx or dy:
            for ax, ay in split_dst_delta(dx, dy, 40):
                cx, cy = cx + ax, cy + ay
                events.append(Penetration(cx, cy, st.color_id, st.region_id,
                                          st.kind, _VIA_STITCH))
            thread_units += math.hypot(dx, dy)
        previous = st
        min_x, max_x = min(min_x, cx), max(max_x, cx)
        min_y, max_y = min(min_y, cy), max(max_y, cy)
    if previous is not None:
        _tie_events(events, cx, cy, previous)
        thread_units += 15.0
    return MachineExecutionPlan(tuple(events), (min_x, max_x, min_y, max_y),
                                (cx, cy), thread_units,
                                (plan.width, plan.height), len(plan.stitches),
                                mm_per_px, minimize_stops,
                                scale_provenance=phys.provenance)
