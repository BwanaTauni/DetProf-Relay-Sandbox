"""Replan original SVG geometry at the current browser's physical size."""
from __future__ import annotations
import base64
import math
from src.embroidery.planner import StitchConfig, StitchPlan, plan_embroidery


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


def _scaled_settings(base: StitchPlan, fresh: StitchPlan,
                     payload: dict[str, object]) -> dict[str, object]:
    settings=payload.get("regions",{})
    if not isinstance(settings,dict):
        return settings
    sx,sy=fresh.width/base.width,fresh.height/base.height
    old=[(r,settings.get(str(r.rid))) for r in base.regions]
    edits={}
    for src,item in old:
        if not isinstance(item,dict) or _same_rings(item,src):
            continue
        targets=[r for r in fresh.regions
                 if (r.shape_id,r.color_id)==(src.shape_id,src.color_id)]
        if targets:
            target=min(targets,key=lambda r:_distance(src,r,sx,sy))
            edits[target.rid]=[[[float(x)*sx,float(y)*sy] for x,y in ring]
                               for ring in item.get("thumbnail",[])]
    mapped={}
    for target in fresh.regions:
        candidates=[(r,item) for r,item in old if isinstance(item,dict) and
                    (r.shape_id,r.color_id)==(target.shape_id,target.color_id)]
        if not candidates:
            continue
        _,item=min(candidates,key=lambda pair:_distance(pair[0],target,sx,sy))
        value=dict(item); value.pop("thumbnail",None)
        if target.rid in edits:
            value["thumbnail"]=edits[target.rid]
        mapped[str(target.rid)]=value
    return mapped


def prepare_vector_plan(source_url: str, base: StitchPlan,
                        payload: dict[str, object], final: bool
                        ) -> tuple[StitchPlan, dict[str, object], float]:
    """Return a freshly digitized SVG plan at preview or final physical density."""
    if not source_url.startswith("data:image/svg+xml;base64,"):
        return base,payload,.145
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
    updated={**payload,"regions":_scaled_settings(base,fresh,payload),
             "_mm_per_px":mm_per_px}
    return fresh,updated,mm_per_px
