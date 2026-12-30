"""Replan original SVG geometry at the current browser's physical size."""
from __future__ import annotations
import base64
import math
from src.embroidery.planner import StitchConfig, StitchPlan, plan_embroidery
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale


def _same_rings(item: dict[str, object], region) -> bool:
    raw = item.get("thumbnail")
    if not isinstance(raw, list) or len(raw) != len(region.outline):
        return False
    for sent, original in zip(raw, region.outline):
        if len(sent) != len(original):
            return False
        for point, vertex in zip(sent, original):
            if len(point) != 2 or abs(float(point[0])-vertex[0]) > .01:
                return False
            if abs(float(point[1])-vertex[1]) > .01:
                return False
    return True


def _distance(source, target, sx: float, sy: float) -> float:
    ax=(source.bbox[0]+source.bbox[2])*.5*sx
    ay=(source.bbox[1]+source.bbox[3])*.5*sy
    bx=(target.bbox[0]+target.bbox[2])*.5
    by=(target.bbox[1]+target.bbox[3])*.5
    return math.hypot(ax-bx,ay-by)


def _frame_dims(payload: dict[str, object]) -> tuple[int, int] | None:
    """Declared thumbnail frame (W2D.3): ``{"width": W, "height": H}`` of the
    planning grid the submitted thumbnails live in, or None if absent/invalid."""
    frame = payload.get("thumbnail_frame") if isinstance(payload, dict) else None
    if not isinstance(frame, dict): return None
    try:
        w, h = int(frame.get("width", 0)), int(frame.get("height", 0))
    except (TypeError, ValueError):
        return None
    return (w, h) if w > 0 and h > 0 else None


def _rings_close(sent, original) -> bool:
    """True when two ring sets coincide within 0.01 cells (W2D.3 no-op test)."""
    if len(sent) != len(original): return False
    for s_ring, o_ring in zip(sent, original):
        if len(s_ring) != len(o_ring): return False
        for point, vertex in zip(s_ring, o_ring):
            try:
                if abs(float(point[0]) - vertex[0]) > .01: return False
                if abs(float(point[1]) - vertex[1]) > .01: return False
            except (TypeError, ValueError, IndexError):
                return False
    return True


def _valid_rings(raw):
    """Validated float rings from a thumbnail value, or None when malformed."""
    if not isinstance(raw, list) or not raw: return None
    rings = []
    for ring in raw:
        if not isinstance(ring, list) or len(ring) < 3: return None
        pts = []
        for p in ring:
            if not isinstance(p, (list, tuple)) or len(p) != 2: return None
            try:
                pts.append((float(p[0]), float(p[1])))
            except (TypeError, ValueError):
                return None
        if not all(math.isfinite(x + y) for x, y in pts): return None
        rings.append(pts)
    return rings


def _explicit_pin(old, target, by_piece):
    """Only carry an explicit choice across a one-to-one source-piece mapping."""
    key = (target.shape_id, target.piece_index)
    if target.piece_index < 0 or len(by_piece.get(key, ())) != 1:
        return None
    matches = [(r, item) for r, item in old if (r.shape_id, r.piece_index) == key]
    if len(matches) != 1:
        return None
    src, item = matches[0]
    if src.color_id != target.color_id or not isinstance(item, dict):
        return None
    return item if item.get("type_override") is True else None


def _scaled_settings(base: StitchPlan, fresh: StitchPlan,
                     payload: dict[str, object]) -> tuple[dict[str, object], int]:
    """Map browser settings from the declared thumbnail frame to the fresh plan.

    W2D.3 coordinate contract: ``payload["thumbnail_frame"]`` declares the
    grid (width/height) the submitted thumbnails live in — the dimensions of
    the plan whose regions the client holds, as reported by the load/render
    responses. Thumbnails are scaled from that declared frame to the fresh
    grid **exactly once** and matched to fresh regions by stable
    ``(shape_id, piece_index)`` identity; the scaled centre must lie near
    the target. An edit that cannot be mapped unambiguously (no declared
    frame, stale rid, ambiguous piece, malformed or far-away geometry) is
    dropped and counted in the returned unmapped count — never guessed via
    nearest-centre matching. A thumbnail that is unchanged after scaling
    (within 0.01 cells) is a no-op and is not counted. Non-thumbnail
    settings keep the legacy nearest-centre mapping. Returns
    ``(mapped_settings, unmapped_edits)``."""
    settings = payload.get("regions", {})
    if not isinstance(settings, dict):
        return settings, 0
    frame = _frame_dims(payload)
    fx = fresh.width / frame[0] if frame else None
    fy = fresh.height / frame[1] if frame else None
    sx, sy = (fresh.width / max(1, base.width), fresh.height / max(1, base.height))
    by_piece: dict[tuple[int, int], list] = {}
    by_shape_color: dict[tuple[int, int], list] = {}
    for r in fresh.regions:
        by_shape_color.setdefault((r.shape_id, r.color_id), []).append(r)
        if r.piece_index >= 0:
            by_piece.setdefault((r.shape_id, r.piece_index), []).append(r)
    old = [(r, settings.get(str(r.rid))) for r in base.regions]
    edits: dict[int, list] = {}
    unmapped = 0
    for src, item in old:
        if not isinstance(item, dict): continue
        raw = item.get("thumbnail")
        if not (isinstance(raw, list) and raw): continue
        rings = _valid_rings(raw)
        if rings is None:
            unmapped += 1; continue
        if (frame is None or frame == (base.width, base.height)) \
                and _rings_close(rings, src.outline):
            continue      # provably unchanged: identical values are a no-op in any frame
        if frame is None:
            unmapped += 1; continue       # edit without a declared frame: never guess
        scaled = [[(x * fx, y * fy) for x, y in ring] for ring in rings]
        if src.piece_index >= 0:
            cands = by_piece.get((src.shape_id, src.piece_index), [])
        else:
            cands = by_shape_color.get((src.shape_id, src.color_id), [])
        if len(cands) != 1:
            unmapped += 1; continue       # ambiguous (missing or fragmented piece)
        target = cands[0]
        if _rings_close(scaled, target.outline):
            continue                      # no-op in the fresh frame: not an edit
        xs = [x for ring in scaled for x, _y in ring]
        ys = [y for ring in scaled for _x, y in ring]
        cx, cy = (min(xs) + max(xs)) * .5, (min(ys) + max(ys)) * .5
        bx0, by0, bx1, by1 = target.bbox
        mx = max(2.0, .35 * (bx1 - bx0)); my = max(2.0, .35 * (by1 - by0))
        if not (bx0 - mx <= cx <= bx1 + mx and by0 - my <= cy <= by1 + my):
            unmapped += 1; continue       # scaled geometry does not belong to target
        edits[target.rid] = [[[float(x), float(y)] for x, y in ring] for ring in scaled]
    base_rids = {str(r.rid) for r in base.regions}
    for rid_key, item in settings.items():
        if rid_key not in base_rids and isinstance(item, dict):
            raw = item.get("thumbnail")
            if isinstance(raw, list) and raw:
                unmapped += 1             # stale thumbnail for an unknown region
    mapped = {}
    for target in fresh.regions:
        candidates = [(r, item) for r, item in old if isinstance(item, dict) and
                    (r.shape_id, r.color_id) == (target.shape_id, target.color_id)]
        if not candidates:
            continue
        _, item = min(candidates, key=lambda pair: _distance(pair[0], target, sx, sy))
        value = dict(item); value.pop("thumbnail", None)
        value.pop("type_override", None)
        pin = _explicit_pin(old, target, by_piece)
        if pin is not None and payload.get("digitizer_mode") == "auto":
            value.update(type=pin.get("type"), type_override=True)
        if target.rid in edits:
            value["thumbnail"] = edits[target.rid]
        mapped[str(target.rid)] = value
    return mapped, unmapped


def prepare_vector_plan(source_url: str, base: StitchPlan,
                        payload: dict[str, object], final: bool
                        ) -> tuple[StitchPlan, dict[str, object], float]:
    """Return a freshly digitized SVG plan at preview or final physical density."""
    if not source_url.startswith("data:image/svg+xml;base64,"):
        base_mpp = (base.scale.mm_per_px
                    if isinstance(getattr(base, "scale", None), PhysicalScale)
                    else LEGACY_MM_PER_PX)
        return base,payload,base_mpp
    source=base64.b64decode(source_url.partition(",")[2]).decode("utf-8")
    ratio=base.width/max(1,base.height)
    default_w,default_h=90*min(1,ratio),90*min(1,1/ratio)
    wm=float(payload.get("width_mm",default_w))
    hm=float(payload.get("height_mm",default_h))
    pxmm=10.0 if final else min(10.0,680/max(wm,hm))
    scale=max(wm*pxmm/base.width,hm*pxmm/base.height)
    scale=min(scale,2400/max(base.width,base.height))
    cfg=StitchConfig(underlay=False,work_scale=scale,
                     mm_per_px=wm/max(1,base.width*scale))
    fresh=plan_embroidery(source,cfg)
    mm_per_px=wm/max(1,fresh.width)
    mapped,unmapped=_scaled_settings(base,fresh,payload)
    updated={**payload,"regions":mapped,"_mm_per_px":mm_per_px,
             "_diag_unmapped_edit":unmapped}
    return fresh,updated,mm_per_px
