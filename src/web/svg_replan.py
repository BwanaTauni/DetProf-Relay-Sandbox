"""Re-digitize SVG source and preserve browser region edits across resolutions."""
from __future__ import annotations
import base64
import math
from array import array
from dataclasses import replace
from src.embroidery.planner import (StitchConfig, StitchPlan, _compute_stats,
                                    _digitize_region, _sewing_order,
                                    plan_embroidery)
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
    pxmm = 10.0
    scale = min(max(wm*pxmm/base.width, hm*pxmm/base.height),
                2400/max(base.width, base.height))
    cfg = StitchConfig(underlay=False, work_scale=scale,
                       mm_per_px=wm/max(1, base.width*scale))
    fresh = plan_embroidery(source, cfg)
    mm_per_px = wm/max(1, fresh.width)
    mapped = _scaled_settings(base, fresh, payload)
    return fresh, {**payload, "regions": mapped}, mm_per_px
def _selected_regions(plan, payload):
    """Apply enable, stitch-style, angle, and polygon edits to fresh regions."""
    settings=payload.get("regions",{}); updated=[]
    auto=payload.get("digitizer_mode")=="auto"
    for region in plan.regions:
        item=settings.get(str(region.rid),{}) if isinstance(settings,dict) else {}
        if item.get("enabled",not region.is_background):
            edited=edited_region(region,item,plan.width,plan.height)
            mode=(__import__("src.embroidery.plan_helpers",fromlist=["classify_auto_region"])
                  .classify_auto_region(edited) if auto else str(item.get("type",region.mode)))
            if mode!="disabled":
                angle=math.radians(float(item.get("angle",math.degrees(region.stitch_angle))))
                updated.append(replace(edited,mode=mode,stitch_angle=angle))
    return updated

def _digitize_scale(plan, regions, payload, mm_per_px):
    """Digitize edited regions and scale all coordinates to exact target mm."""
    width=float(payload.get("thread_width_mm",.35))
    if not math.isfinite(width) or not .05<=width<=2:
        raise ValueError("thread_width_mm must be between 0.05 and 2.0")
    factor=width/.35
    cfg=StitchConfig(mm_per_px=mm_per_px,material=str(payload.get("material","rayon")),
        texture=str(payload.get("texture","silky")),pull_comp=float(payload.get("pull_comp",.45)),
        tatami_pitch=float(payload.get("density",1.22)),tatami_width=1.46*factor,
        satin_width=1.10*factor,underlay=False)
    ordered=_sewing_order(regions)
    stitches=[s for r in ordered for s in _digitize_region(r,cfg)]
    sx=float(payload.get("width_mm",plan.width*cfg.mm_per_px))/max(1,plan.width*cfg.mm_per_px)
    sy=float(payload.get("height_mm",plan.height*cfg.mm_per_px))/max(1,plan.height*cfg.mm_per_px)
    if sx<=0 or sy<=0 or not math.isfinite(sx*sy):
        raise ValueError("target dimensions must be finite and positive")
    w,h=max(1,round(plan.width*sx)),max(1,round(plan.height*sy))
    mmpp=float(payload.get("width_mm",w*.145))/w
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

def _remap_plan(plan, cfg, regions, stitches, width, height, payload):
    """Apply spool order and rebuild statistics for the resulting stitch plan."""
    order=payload.get("spool_order",list(range(len(plan.palette))))
    order=[int(i) for i in order if 0<=int(i)<len(plan.palette)]
    order += [i for i in range(len(plan.palette)) if i not in order]
    remap={old:new for new,old in enumerate(order)}
    palette=tuple(plan.palette[i] for i in order)
    regions=[replace(r,color_id=remap[r.color_id]) for r in regions]
    stitches=[s._replace(color_id=remap[s.color_id]) for s in stitches]
    cmap=array(plan.color_map.typecode,(remap[v] if v>=0 else v for v in plan.color_map))
    stats=_compute_stats(regions,stitches,palette,cfg)
    return replace(plan,width=width,height=height,palette=palette,color_map=cmap,
        regions=tuple(regions),stitches=tuple(stitches),stats=stats)

def render_vector_plan(base, payload, source_url=""):
    """Build a resolution-aware editable plan from source SVG or raster state."""
    plan,payload,mmpp=prepare_vector_plan(source_url,base,payload,
                                         bool(payload.get("final_quality",False)))
    regions=_selected_regions(plan,payload)
    cfg,ordered,stitches,width,height=_digitize_scale(plan,regions,payload,mmpp)
    return _remap_plan(plan,cfg,ordered,stitches,width,height,payload)
