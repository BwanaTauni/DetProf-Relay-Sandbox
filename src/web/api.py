"""JSON and multipart API for the stdlib embroidery service."""
from __future__ import annotations
import base64
import math
import os
from array import array
import tempfile
from dataclasses import replace
from pathlib import Path
from src.embroidery.dst_io import (_encode_body, export_dst, export_exp,
                                   export_pes, inspect_dst)
from src.embroidery.planner import (StitchConfig, StitchPlan, _compute_stats,
                                    _digitize_region, _sewing_order,
                                    plan_embroidery, plan_embroidery_png, tech_summary)
from src.embroidery.png_io import resize_nn, write_png_rgba
from src.embroidery.renderer import render_plan
from src.embroidery.regions import chamfer_dist, point_in_region
from src.embroidery.shader import RenderConfig
from src.web.vector_plan import prepare_vector_plan
class ApiState:
    """State for one in-memory browser session."""
    def __init__(self):
        self.plan: StitchPlan | None = None
        self.filename = "design.svg"
        self.source_url = ""
        self.rendered: bytes = b""
        self.last_plan: StitchPlan | None = None
        self.last_tech: dict[str, object] = {}
def _data_url(data: bytes, mime: str) -> str:
    return "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")
def _region_json(regions) -> list[dict[str, object]]:
    return [{"id": r.rid, "color": "#%02x%02x%02x" % r.rgb,
             "type": r.mode, "angle": math.degrees(r.stitch_angle),
             "bbox": list(r.bbox), "area": r.area,
             "enabled": not r.is_background, "is_background": r.is_background,
             "thumbnail": [[list(p) for p in ring] for ring in r.outline]}
            for r in regions]
def load_file(state: ApiState, payload: dict[str, object]) -> dict[str, object]:
    """Plan an uploaded SVG/PNG and return source preview and editable regions."""
    name = str(payload.get("filename", "design.svg"))[:128]
    data = payload.get("file", b"")
    if isinstance(data, str):
        data = data.encode("utf-8")
    if not isinstance(data, bytes) or not data:
        raise ValueError("upload a non-empty SVG or PNG file")
    cfg = StitchConfig(underlay=False)
    if name.lower().endswith(".png") or data.startswith(b"\x89PNG\r\n\x1a\n"):
        fd, name_tmp = tempfile.mkstemp(suffix=".png"); os.close(fd)
        try:
            Path(name_tmp).write_bytes(data)
            plan = plan_embroidery_png(name_tmp, cfg)
        finally:
            Path(name_tmp).unlink(missing_ok=True)
        mime = "image/png"
    else:
        text = data.decode("utf-8-sig")
        plan = plan_embroidery(text, cfg)
        data = text.encode("utf-8")
        mime = "image/svg+xml"
    state.plan, state.filename = plan, name
    state.source_url = _data_url(data, mime)
    state.last_plan, state.last_tech = plan, {}
    return {"filename": name, "width": plan.width, "height": plan.height,
            "preview": state.source_url, "regions": _region_json(plan.regions),
            "palette": ["#%02x%02x%02x" % c for c in plan.palette]}

def _edited_region(region, item: dict[str, object], width: int, height: int):
    """Apply browser-edited rings and rebuild the tight raster mask."""
    raw = item.get("thumbnail")
    if not isinstance(raw, list):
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
        raise ValueError("edited polygon has no filled pixels")
    _, max_dist = chamfer_dist(mask, bw, bh)
    return replace(edited, area=area, max_dist=max_dist)
def _split_long_stitch(stitch):
    """Split tatami spans so larger physical designs stay DST-record safe."""
    dx, dy = stitch.x1-stitch.x0, stitch.y1-stitch.y0
    count = max(1, math.ceil(math.hypot(dx,dy)*0.145/10.0))
    return [stitch._replace(x0=stitch.x0+dx*i/count,
                            y0=stitch.y0+dy*i/count,
                            x1=stitch.x0+dx*(i+1)/count,
                            y1=stitch.y0+dy*(i+1)/count) for i in range(count)]
def _render_plan(plan: StitchPlan, payload: dict[str, object],
                 source_url: str = "") -> StitchPlan:
    """Re-digitize SVG geometry at the requested physical size, then apply edits."""
    plan, payload, mm_per_px = prepare_vector_plan(source_url, plan, payload,
                                                   bool(payload.get("final_quality", False)))
    settings = payload.get("regions", {})
    updated = []
    for r in plan.regions:
        item = settings.get(str(r.rid), {}) if isinstance(settings, dict) else {}
        if item.get("enabled", not r.is_background):
            mode = str(item.get("type", r.mode))
            angle = math.radians(float(item.get("angle", math.degrees(r.stitch_angle))))
            edited = _edited_region(r, item, plan.width, plan.height)
            updated.append(replace(edited, mode=mode, stitch_angle=angle))
    thread_width = float(payload.get("thread_width_mm", 0.35))
    if not math.isfinite(thread_width) or not 0.05 <= thread_width <= 2.0:
        raise ValueError("thread_width_mm must be between 0.05 and 2.0")
    width_scale = thread_width / 0.35
    cfg = StitchConfig(mm_per_px=mm_per_px,
                       material=str(payload.get("material", "rayon")),
                       texture=str(payload.get("texture", "silky")),
                       pull_comp=float(payload.get("pull_comp", 0.45)),
                       tatami_pitch=float(payload.get("density", 1.22)),
                       tatami_width=1.46 * width_scale,
                       satin_width=1.10 * width_scale, underlay=False)
    ordered = _sewing_order(updated)
    stitches = [s for r in ordered for s in _digitize_region(r, cfg)]
    sx = float(payload.get("width_mm", plan.width * cfg.mm_per_px))
    sy = float(payload.get("height_mm", plan.height * cfg.mm_per_px))
    sx /= max(1, plan.width * cfg.mm_per_px)
    sy /= max(1, plan.height * cfg.mm_per_px)
    if sx <= 0 or sy <= 0 or not math.isfinite(sx * sy):
        raise ValueError("target dimensions must be finite and positive")
    w, h = max(1, round(plan.width * sx)), max(1, round(plan.height * sy))
    scaled = [s._replace(x0=s.x0*sx, x1=s.x1*sx,
                         y0=s.y0*sy, y1=s.y1*sy) for s in stitches]
    stitches = [part for s in scaled for part in _split_long_stitch(s)]
    order = payload.get("spool_order", list(range(len(plan.palette))))
    order = [int(i) for i in order if 0 <= int(i) < len(plan.palette)]
    order += [i for i in range(len(plan.palette)) if i not in order]
    remap = {old: new for new, old in enumerate(order)}
    palette = tuple(plan.palette[i] for i in order)
    ordered = [replace(r, color_id=remap[r.color_id]) for r in ordered]
    stitches = [s._replace(color_id=remap[s.color_id]) for s in stitches]
    cmap = array(plan.color_map.typecode,
                 (remap[v] if v >= 0 else v for v in plan.color_map))
    stats = _compute_stats(ordered, stitches, palette, cfg)
    return replace(plan, width=w, height=h, palette=palette, color_map=cmap,
                   regions=tuple(ordered), stitches=tuple(stitches), stats=stats)

def _png_bytes(plan: StitchPlan, material: str, texture: str,
               width_mm: float, height_mm: float, final: bool) -> bytes:
    out_w, out_h = max(1, round(width_mm*10)), max(1, round(height_mm*10))
    limit = 1000 if final else 680
    factor = max(1.0, limit/max(out_w,out_h)) if final else min(1.0,limit/max(out_w,out_h))
    out_w, out_h = round(out_w*factor), round(out_h*factor)
    scale = max(out_w/plan.width, out_h/plan.height)
    w, h, rgba = render_plan(plan, RenderConfig(scale=scale, padding=8,
                      material=material, texture=texture, recessed_base=False))
    if (w, h) != (out_w, out_h):
        rgba = resize_nn(w, h, rgba, out_w, out_h)
        w, h = out_w, out_h
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "render.png"
        write_png_rgba(path, w, h, rgba)
        return path.read_bytes()

def render(state: ApiState, payload: dict[str, object]) -> dict[str, object]:
    """Render an edited plan and return PNG data, regions and machine tech metrics."""
    if state.plan is None:
        raise ValueError("load a design first")
    plan = _render_plan(state.plan, payload, state.source_url)
    png = _png_bytes(plan, str(payload.get("material", "rayon")),
                     str(payload.get("texture", "silky")),
                     float(payload.get("width_mm", plan.width*.145)),
                     float(payload.get("height_mm", plan.height*.145)),
                     bool(payload.get("final_quality", False)))
    _, counts, _, _, thread_mm = _encode_body(plan, 0.145, True)
    nst, _, stops, trims = counts
    tech = tech_summary(plan, 0.145, nst, trims, stops, thread_mm / 1000.0)
    state.rendered, state.last_plan, state.last_tech = png, plan, tech
    return {"preview": _data_url(png, "image/png"), "width": plan.width,
            "height": plan.height,
            "quality": "final" if payload.get("final_quality") else "preview",
            "regions": _region_json(plan.regions), "tech": tech}
def _dst_events(records: list[dict[str, object]]) -> list[dict[str, object]]:
    events, x, y, i = [], 0, 0, 0
    while i < len(records):
        rec = records[i]; nx, ny = int(rec["x"]), int(rec["y"])
        kind = str(rec["kind"]); trim = False
        if kind == "jump" and i + 2 < len(records):
            group = records[i:i+3]
            trim = all(r["kind"] == "jump" and r["x"] == nx and r["y"] == ny
                       for r in group)
        events.append({"x0": x, "y0": y, "x1": nx, "y1": ny,
                       "kind": "trim" if trim else kind})
        x, y = nx, ny; i += 3 if trim else 1
    return events

def dst_preview(state: ApiState, payload: dict[str, object]) -> dict[str, object]:
    """Return machine-coordinate stitch paths and DST event counts."""
    if state.plan is None:
        raise ValueError("load a design first")
    plan = _render_plan(state.plan, payload, state.source_url)
    scale = float(payload.get("mm_per_px", 0.145)) * 10
    paths = []
    for stitch in plan.stitches:
        paths.append({"x0": round((stitch.x0-plan.width/2)*scale),
                      "y0": round(-(stitch.y0-plan.height/2)*scale),
                      "x1": round((stitch.x1-plan.width/2)*scale),
                      "y1": round(-(stitch.y1-plan.height/2)*scale),
                      "color": stitch.color_id, "kind": stitch.kind})
    _, counts, bounds, _, _ = _encode_body(plan, scale / 10, True)
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "preview.dst"
        export_dst(plan, dst, scale / 10, minimize_stops=True)
        records = inspect_dst(dst, include_records=True).get("records", [])
    events = _dst_events(records)
    return {"stitches": paths, "events": events, "jumps": counts[1],
            "trims": counts[3], "color_changes": counts[2], "bounds_01mm": bounds}

def export(state: ApiState, payload: dict[str, object]) -> dict[str, object]:
    """Generate an embroidery file or operator text sheet as base64."""
    render(state, {**payload, "final_quality": True})
    plan, kind = state.last_plan, str(payload.get("format", "DST")).upper()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / ("output." + kind.lower())
        if kind == "DST":
            export_dst(plan, path)
        elif kind == "PES":
            export_pes(plan, path, label=Path(state.filename).stem.upper())
        elif kind == "EXP":
            export_exp(plan, path)
        elif kind == "PNG":
            path.write_bytes(state.rendered)
        elif kind == "TXT":
            text = state.last_tech
            path.write_text("\n".join(f"{k}: {v}" for k, v in text.items()) + "\n",
                            encoding="utf-8", newline="\n")
        else:
            raise ValueError("format must be DST, PES, EXP, PNG or TXT")
        data = path.read_bytes()
    return {"filename": Path(state.filename).stem + "." + kind.lower(),
            "data": base64.b64encode(data).decode("ascii"), "bytes": len(data)}
