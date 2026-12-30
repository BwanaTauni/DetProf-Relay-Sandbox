"""Re-digitize SVG source and preserve browser region edits across resolutions."""
from __future__ import annotations
import base64
import math
from array import array
from dataclasses import replace
from src.embroidery.planner import (StitchConfig, StitchPlan, _compute_stats,
                                    _digitize_region, _sewing_order,
                                    plan_embroidery)
from src.embroidery.regions import (LEGACY_MM_PER_PX, PhysicalScale, chamfer_dist,
                                    fragmented_piece_keys, point_in_region,
                                    rebuild_regions)
from src.web.vector_plan import _scaled_settings
def _thumbnail_rings(item: dict[str, object]):
    """Validated edited rings (cell coords) from a settings item, or None."""
    raw = item.get("thumbnail")
    if not isinstance(raw, list) or not raw:
        return None
    rings = []
    for ring in raw:
        if not isinstance(ring, list) or len(ring) < 3:
            continue
        points = tuple((float(p[0]), float(p[1])) for p in ring
                       if isinstance(p, (list, tuple)) and len(p) == 2)
        if len(points) >= 3 and all(math.isfinite(x+y) for x, y in points):
            rings.append(points)
    return tuple(rings) if rings else None
def _sources_with_edits(sources, applied):
    """New immutable sources with accepted edits written back (W2D.2/F2).

    ``applied`` maps ``(shape_id, piece_index)`` to the effective spec used
    by the rebuild (the edit spec when accepted, the source spec when the
    edit fell back), so a rejected edit never enters the authoritative
    geometry and the original sources tuple is never mutated. Returns None
    when no edit was applied."""
    if not applied: return None
    doc_w,doc_h,records=sources
    updated=tuple(replace(rec,pieces=tuple(
        applied.get((rec.index,pi),spec) for pi,spec in enumerate(rec.pieces)))
        for rec in records)
    # Fallback-only applications reproduce the original specs: no effective
    # edit was accepted, so there is nothing new to publish.
    return (doc_w,doc_h,updated) if updated!=records else None
def _same_shape_overlap(regions):
    """``(cells, involved piece keys)``: filled cells covered by two or more
    distinct regions of the same source shape (W2D.2/F4). Cross-shape
    overlap is normal paint/occlusion semantics and is never counted."""
    groups={}
    for r in regions: groups.setdefault(r.shape_id,[]).append(r)
    total=0; involved=set()
    for regs in groups.values():
        if len(regs)<2: continue
        seen={}; counted=set()
        for r in regs:
            key=(r.shape_id,r.piece_index)
            for gy in range(r.bbox[1],r.bbox[3]):
                row=(gy-r.bbox[1])*r.bw
                for gx in range(r.bbox[0],r.bbox[2]):
                    if not r.mask[row+gx-r.bbox[0]]: continue
                    cell=(gx,gy)
                    if cell in seen:
                        involved.add(seen[cell]); involved.add(key); counted.add(cell)
                    else:
                        seen[cell]=key
        total+=len(counted)
    return total,involved
def edited_region(region, item: dict[str, object], width: int, height: int):
    """Apply only a non-empty, valid edited polygon; untouched outlines are kept.

    W2D/C-09: the browser thumbnail carries the exterior ring only, so a
    single-ring edit retains the region's holes (subtracted from the new
    exterior) instead of filling them. A multi-ring thumbnail on a region
    with known holes replaces the full ring set (exterior minus holes).
    Regions without hole information keep the legacy even-odd behaviour."""
    rings = _thumbnail_rings(item)
    if rings is None:
        return region
    has_holes = bool(region.hole_outlines or region.holes)
    retained_holes = region.hole_outlines if (has_holes and len(rings) == 1) else ()
    x0 = max(0, math.floor(min(x for ring in rings for x, _ in ring)))
    y0 = max(0, math.floor(min(y for ring in rings for _, y in ring)))
    x1 = min(width, math.ceil(max(x for ring in rings for x, _ in ring)))
    y1 = min(height, math.ceil(max(y for ring in rings for _, y in ring)))
    bw, bh = x1-x0, y1-y0
    if bw < 1 or bh < 1 or bw*bh > 4_000_000:
        raise ValueError("edited polygon bounds are invalid")
    mask = bytearray(bw*bh)
    if has_holes:
        exterior = replace(region, outline=tuple(rings))
        holes_region = (replace(region, outline=tuple(retained_holes))
                        if retained_holes else None)
        for y in range(bh):
            for x in range(bw):
                inside = point_in_region(exterior, x0+x+.5, y0+y+.5)
                if inside and holes_region is not None:
                    inside = not point_in_region(holes_region, x0+x+.5, y0+y+.5)
                mask[y*bw+x] = inside
        new_hole_outlines = (tuple(retained_holes) if len(rings) == 1
                             else tuple(rings[1:]))
        new_holes = region.holes if len(rings) == 1 else ()
    else:
        edited = replace(region, outline=tuple(rings), bbox=(x0,y0,x1,y1), mask=mask)
        for y in range(bh):
            for x in range(bw):
                mask[y*bw+x] = point_in_region(edited, x0+x+.5, y0+y+.5)
        new_hole_outlines, new_holes = region.hole_outlines, region.holes
    area = sum(mask)
    if not area:
        return region
    _, max_dist = chamfer_dist(mask, bw, bh)
    return replace(region, outline=tuple(rings), bbox=(x0,y0,x1,y1), mask=mask,
                   area=area, max_dist=max_dist, hole_outlines=new_hole_outlines,
                   holes=new_holes)
def prepare_vector_plan(source_url: str, base: StitchPlan,
                        payload: dict[str, object], final: bool
                        ) -> tuple[StitchPlan, dict[str, object], float]:
    """Re-digitize SVG geometry at a density appropriate to requested millimeters."""
    base_mpp = (base.scale.mm_per_px if isinstance(getattr(base, "scale", None), PhysicalScale)
                else LEGACY_MM_PER_PX)
    if not source_url.startswith("data:image/svg+xml;base64,"):
        return base, payload, base_mpp
    source = base64.b64decode(source_url.partition(",")[2]).decode("utf-8")
    wm = float(payload.get("width_mm", base.width*base_mpp))
    hm = float(payload.get("height_mm", base.height*base_mpp))
    if not all(math.isfinite(v) and v > 0 for v in (wm, hm)):
        raise ValueError("target dimensions must be finite and positive")
    pxmm = 10.0
    scale = min(max(wm*pxmm/base.width, hm*pxmm/base.height),
                2400/max(base.width, base.height))
    cfg = StitchConfig(underlay=False, work_scale=scale,
                       mm_per_px=wm/max(1, base.width*scale))
    fresh = plan_embroidery(source, cfg)
    mm_per_px = wm/max(1, fresh.width)
    mapped, unmapped = _scaled_settings(base, fresh, payload)
    return fresh, {**payload, "regions": mapped,
                   "_diag_unmapped_edit": unmapped}, mm_per_px
def _stable_neighbours(records, applied, disabled, fragmented):
    """Preserve the fresh plan's exact rings only for provably isolated unchanged fills.

    Rebuilding from retained world coordinates rounds vertices a second time.
    Even tiny changes to a hole can rotate a machine lock. Always use the
    rebuilt region for changed visibility, identity, masks or ambiguous pieces.
    """
    if disabled or not applied:
        return set()
    from shapely.geometry import Polygon
    pieces = {(rec.index, i): spec for rec in records if not rec.is_stroke
              for i, spec in enumerate(rec.pieces)}
    if not applied.keys() <= pieces.keys():
        return set()
    affected = [Polygon(*spec) for key in applied for spec in (pieces[key], applied[key])]
    if any(g.is_empty or not g.is_valid for g in affected):
        return set()
    stable = set()
    for key, spec in pieces.items():
        if key in applied or key in fragmented:
            continue
        g = Polygon(*spec)
        if g.is_valid and not g.is_empty and all(g.disjoint(other) for other in affected):
            stable.add(key)
    return stable


def _pinned_mode(item, fragmented):
    """A UI selection is explicit only for an unambiguous supported region."""
    if fragmented or item.get("type_override") is not True:
        return None
    mode = item.get("type")
    allowed = ("tatami", "satin_straight", "satin_curved", "diamonds",
               "basketweave", "wave", "circles", "cross", "bean_outline", "satin_dot", "disabled")
    return mode if mode in allowed else None


def _selected_regions(plan, payload):
    """Apply enable, stitch-style, angle, and polygon edits to fresh regions.

    W2D: when the plan carries retained source pieces and the settings disable
    or edit a piece, visibility is recomputed from source geometry
    (``rebuild_regions``) — disabled pieces stop occluding, edited pieces
    re-occlude at their new contour, and holes survive exterior edits.
    Enable/disable granularity on this path is the source piece.

    W2D.2 safety/persistence: a thumbnail describing only a visible fragment
    of its source piece (``fragmented_piece_keys``) is rejected with
    ``regions_fragment_edit_rejected`` — never installed as the whole piece,
    so sibling fragments and hidden geometry survive (F1/F5). Accepted
    edits are written back into a new immutable sources tuple (F2).
    Rejected thumbnails count once per rid (F6). Returns
    ``(regions, cmap_override, stats_extra, sources_updated)``;
    ``cmap_override`` is None on the legacy path (raster plans, or nothing
    changed) and ``sources_updated`` is None when no edit was accepted."""
    settings=payload.get("regions",{})
    auto=payload.get("digitizer_mode")=="auto"
    def _item(region):
        return settings.get(str(region.rid),{}) if isinstance(settings,dict) else {}
    sources=getattr(plan,"sources",()) or ()
    fragmented=fragmented_piece_keys(plan.regions,sources) if sources else set()
    # W2D.3: edits the frame mapper could not map unambiguously (counted in
    # prepare_vector_plan) surface through the same plan.stats diagnostics.
    unmapped0=int(payload.get("_diag_unmapped_edit",0) or 0) if isinstance(payload,dict) else 0
    disabled=set(); edits={}; rejected_rids=set(); fragment_keys=set()
    changed=False; originals={}
    for region in plan.regions:
        item=_item(region); key=(region.shape_id,region.piece_index)
        originals.setdefault(key,(region,item))
        manual_disabled=(str(item.get("type",region.mode))=="disabled" if not auto
                         else _pinned_mode(item,key in fragmented)=="disabled")
        if not item.get("enabled",not region.is_background) or manual_disabled:
            if region.piece_index>=0: disabled.add(key)
            changed=True
            continue
        raw=item.get("thumbnail")
        if isinstance(raw,list) and raw:
            rings=_thumbnail_rings(item)
            if rings is None: rejected_rids.add(region.rid)
            elif region.piece_index>=0 and rings!=tuple(region.outline):
                if key in fragmented:
                    fragment_keys.add(key); changed=True
                else:
                    edits[key]=rings; changed=True
    rebuildable=bool(sources) and all(r.piece_index>=0 for r in plan.regions)
    if rebuildable and changed:
        doc_w,doc_h,records=sources
        sx,sy=plan.width/max(doc_w,1e-9),plan.height/max(doc_h,1e-9)
        def _world(ring): return tuple((round(x/sx,4),round(y/sy,4)) for x,y in ring)
        by_index={rec.index:rec for rec in records}
        edited_world={}
        for key,rings in edits.items():
            rec=by_index[key[0]]; spec=rec.pieces[key[1]]
            if rec.is_stroke:
                edited_world[key]=(_world(rings[0]),)
            else:
                holes_world=(spec[1] if len(rings)==1
                             else tuple(_world(r) for r in rings[1:]))
                edited_world[key]=(_world(rings[0]),holes_world)
        enabled_pieces={(rec.index,pi) for rec in records
                        for pi in range(len(rec.pieces))}-disabled
        diag={}
        defaults=StitchConfig()
        applied={}
        def _rebuild():
            return rebuild_regions(sources,plan.width,plan.height,
                plan.scale.cells(defaults.satin_max_hw),
                max(1,round(plan.scale.area_cells(defaults.min_area))),
                plan.scale,enabled_pieces=enabled_pieces,
                edited_pieces=edited_world,diag=diag,applied_out=applied)
        regions2,cmap2=_rebuild()
        cells,involved=_same_shape_overlap(regions2)
        culprits=(involved & set(edited_world)) if cells else set()
        if culprits:
            # W2D.2/F4: an accepted edit made two same-source pieces cover the
            # same cells (duplicate coverage). Reject the culprit edits and
            # rebuild from the retained source geometry; the overlap is
            # reported in cells, never silently merged.
            overlap_cells=cells
            for bad in culprits: edited_world.pop(bad,None)
            applied.clear(); diag.clear()
            regions2,cmap2=_rebuild()
            cells2,_inv2=_same_shape_overlap(regions2)
            diag["regions_overlapping_cells"]=overlap_cells+cells2
        if rejected_rids: diag["regions_edit_rejected"]=len(rejected_rids)
        if fragment_keys: diag["regions_fragment_edit_rejected"]=len(fragment_keys)
        if unmapped0: diag["regions_unmapped_edit"]=diag.get("regions_unmapped_edit",0)+unmapped0
        sources_updated=_sources_with_edits(sources,applied)
        stable = _stable_neighbours(records, applied, disabled, fragmented)
        out=[]
        rebuilt_fragmented=fragmented_piece_keys(regions2,sources_updated or sources)
        for r in regions2:
            orig,item=originals.get((r.shape_id,r.piece_index),(r,{}))
            if (r.shape_id, r.piece_index) in stable:
                candidate = replace(r, outline=orig.outline, rings=orig.rings,
                                    holes=orig.holes, hole_outlines=orig.hole_outlines)
                if candidate == orig:
                    r = orig
            if auto:
                key=(r.shape_id,r.piece_index)
                mode=_pinned_mode(item,key in fragmented or key in rebuilt_fragmented) or r.mode
            else:
                mode=str(item.get("type",orig.mode))
                if mode=="disabled": continue
            angle=math.radians(float(item.get("angle",math.degrees(orig.stitch_angle))))
            out.append(replace(r,mode=mode,stitch_angle=angle))
        return out,cmap2,diag,sources_updated
    updated=[]
    for region in plan.regions:
        item=_item(region); key=(region.shape_id,region.piece_index)
        if item.get("enabled",not region.is_background):
            raw=item.get("thumbnail")
            # W2D.2/F1: a fragmented piece keeps its region untouched on every
            # path (the scan above already counted the rejection once).
            edited=region if key in fragmented else edited_region(region,item,plan.width,plan.height)
            if isinstance(raw,list) and raw and edited is region and key not in fragmented:
                rejected_rids.add(region.rid)
            mode=(__import__("src.embroidery.plan_helpers",fromlist=["classify_auto_region"])
                  .classify_auto_region(edited) if auto else str(item.get("type",region.mode)))
            if auto:
                mode=_pinned_mode(item,key in fragmented) or mode
            if mode!="disabled":
                angle=math.radians(float(item.get("angle",math.degrees(region.stitch_angle))))
                updated.append(replace(edited,mode=mode,stitch_angle=angle))
    extra={}
    if rejected_rids: extra["regions_edit_rejected"]=len(rejected_rids)
    if fragment_keys: extra["regions_fragment_edit_rejected"]=len(fragment_keys)
    if unmapped0: extra["regions_unmapped_edit"]=extra.get("regions_unmapped_edit",0)+unmapped0
    return updated,None,extra,None

def _digitize_scale(plan, regions, payload, mm_per_px):
    """Digitize edited regions and scale all coordinates to exact target mm."""
    width=float(payload.get("thread_width_mm",.35))
    if not math.isfinite(width) or not .05<=width<=2:
        raise ValueError("thread_width_mm must be between 0.05 and 2.0")
    factor=width/.35
    # W2B.1 boundary: UI density/thread widths are legacy working-pixel values at
    # the digitize scale (density slider is labelled in px); config fields are mm,
    # so convert exactly once here. An explicit pull override is already mm.
    override=payload.get("pull_comp_override") is True
    try:
        pull=float(payload.get("pull_comp",.45))
    except (TypeError, ValueError) as exc:
        raise ValueError("pull_comp must be numeric") from exc
    if override and ("pull_comp" not in payload or not math.isfinite(pull) or not 0<=pull<=1.5):
        raise ValueError("manual pull_comp must be between 0 and 1.5 mm")
    cfg=StitchConfig(mm_per_px=mm_per_px,material=str(payload.get("material","rayon")),
        texture=str(payload.get("texture","silky")),pull_comp=pull,
        tatami_pitch=float(payload.get("density",1.22))*mm_per_px,
        tatami_width=1.46*factor*mm_per_px,
        satin_width=1.10*factor*mm_per_px,underlay=False)
    ordered=_sewing_order(regions)
    # Older clients supplied just material. Explicit fabric drives compensation
    # while thread material stays available to the renderer and statistics.
    digitizer = cfg
    if "fabric" in payload or override:
        from types import SimpleNamespace
        # vars(cfg) omits the scale property. Keep the source provenance even
        # when an explicit grid happens to equal the legacy default.
        source_scale = getattr(plan, "scale", None)
        scale = (PhysicalScale(mm_per_px, source_scale.provenance)
                 if isinstance(source_scale, PhysicalScale) else cfg.scale)
        digitizer = SimpleNamespace(**vars(cfg), scale=scale, pull_comp_override=override)
        if "fabric" in payload:
            digitizer.fabric=str(payload["fabric"])
    stitches=[s for r in ordered for s in _digitize_region(r,digitizer)]
    sx=float(payload.get("width_mm",plan.width*cfg.mm_per_px))/max(1,plan.width*cfg.mm_per_px)
    sy=float(payload.get("height_mm",plan.height*cfg.mm_per_px))/max(1,plan.height*cfg.mm_per_px)
    if sx<=0 or sy<=0 or not math.isfinite(sx*sy):
        raise ValueError("target dimensions must be finite and positive")
    w,h=max(1,round(plan.width*sx)),max(1,round(plan.height*sy))
    mmpp=float(payload.get("width_mm",w*cfg.mm_per_px))/w
    scaled=[s._replace(x0=s.x0*sx,x1=s.x1*sx,y0=s.y0*sy,y1=s.y1*sy)
            for s in stitches]
    stitches=[part for s in scaled for part in _split_stitch(s,mmpp)]
    return cfg,ordered,stitches,w,h

def _split_stitch(stitch, mmpp):
    """Split physically long stitches to preserve machine-coordinate limits."""
    dx,dy=stitch.x1-stitch.x0,stitch.y1-stitch.y0
    count=max(1,math.ceil(math.hypot(dx,dy)*mmpp/10))
    return [stitch._replace(x0=stitch.x0+dx*i/count,y0=stitch.y0+dy*i/count,
        x1=stitch.x0+dx*(i+1)/count,y1=stitch.y0+dy*(i+1)/count)
        for i in range(count)]

def _remap_plan(plan, cfg, regions, stitches, width, height, payload,
                cmap_override=None, stats_extra=None, sources_override=None):
    """Apply spool order and rebuild statistics for the resulting stitch plan."""
    order=payload.get("spool_order",list(range(len(plan.palette))))
    order=[int(i) for i in order if 0<=int(i)<len(plan.palette)]
    order += [i for i in range(len(plan.palette)) if i not in order]
    remap={old:new for new,old in enumerate(order)}
    palette=tuple(plan.palette[i] for i in order)
    regions=[replace(r,color_id=remap[r.color_id]) for r in regions]
    stitches=[s._replace(color_id=remap[s.color_id]) for s in stitches]
    src_cmap=cmap_override if cmap_override is not None else plan.color_map
    cmap=array(src_cmap.typecode,(remap[v] if v>=0 else v for v in src_cmap))
    stats=_compute_stats(regions,stitches,palette,cfg)
    if stats_extra: stats.update(stats_extra)
    # W2B.1: the remapped grid was rescaled to exact target mm; carry that scale
    # with the plan so downstream export/preview consume it (no stale scale).
    new_mpp=float(payload.get("width_mm",width*cfg.mm_per_px))/max(1,width)
    # W2D.2/F2: accepted source edits are written back so the returned plan
    # (retained by the API in state.last_plan) is self-consistent: its
    # regions are derivable from its own sources on later rebuilds.
    return replace(plan,width=width,height=height,palette=palette,color_map=cmap,
        regions=tuple(regions),stitches=tuple(stitches),stats=stats,
        sources=sources_override if sources_override is not None else plan.sources,
        scale=PhysicalScale(new_mpp,"caller"))

def render_vector_plan(base, payload, source_url=""):
    """Build a resolution-aware editable plan from source SVG or raster state."""
    plan,payload,mmpp=prepare_vector_plan(source_url,base,payload,
                                         bool(payload.get("final_quality",False)))
    regions,cmap_override,stats_extra,sources_updated=_selected_regions(plan,payload)
    cfg,ordered,stitches,width,height=_digitize_scale(plan,regions,payload,mmpp)
    return _remap_plan(plan,cfg,ordered,stitches,width,height,payload,
                       cmap_override,stats_extra,sources_updated)
