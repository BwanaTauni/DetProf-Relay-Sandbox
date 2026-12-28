"""JSON and multipart API for the stdlib embroidery service."""
from __future__ import annotations
from copy import copy, deepcopy
from uuid import uuid4
from src.web.drawing import add_rectangle, thread
import base64, math, os, tempfile, re, xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path
from src.embroidery.dst_io import export_dst, export_exp, export_pes
from src.embroidery.machine_plan import (MachineExecutionPlan, Penetration, Jump, Trim,
                                         ColorChange, build_machine_plan)
from src.embroidery.planner import (RenderCancelled, StitchConfig, StitchPlan, plan_embroidery,
                                    plan_embroidery_png, tech_summary)
from src.embroidery.svg_io import _sanitize_svg
from src.embroidery.motifs import motif_quality_scale
from src.embroidery.png_io import resize_nn, write_png_rgba
from src.embroidery.satin import KIND_UNDERLAY  # W35: тип стежка для JSON плана
from src.embroidery.renderer import _LAYERS, render_plan; from src.embroidery.shader import RenderConfig
from src.web.svg_replan import edited_region, render_vector_plan as _render_plan
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale, fit_document  # W33
from src.embroidery.svg_io import load_svg  # W33
_edited_region = edited_region
def _plan_mm_per_px(plan) -> float:
    """W2B.1: a plan's stored scale is authoritative; legacy fallback only for
    scale-less plan objects."""
    scale = getattr(plan, "scale", None)
    return scale.mm_per_px if isinstance(scale, PhysicalScale) else LEGACY_MM_PER_PX
class ApiState:
    """State for one in-memory browser session."""
    def __init__(self):
        self.plan: StitchPlan | None = None
        self.snapshot = None
        self.filename = "design.svg"
        self.source_url = ""
        self.source_text = ""  # W35: очищенный SVG-текст для контуров; пусто для PNG
        self.rendered: bytes = b""
        self.last_plan: StitchPlan | None = None
        self.last_tech: dict[str, object] = {}
        self.machine_cache: tuple[StitchPlan, MachineExecutionPlan] | None = None
        self.machine_mm_per_px: float | None = None
def _data_url(data: bytes, mime: str) -> str:
    return "data:" + mime + ";base64," + base64.b64encode(data).decode("ascii")
def _mask_rings(region) -> tuple[tuple[tuple[int, int], ...], ...]:
    """Trace cell boundaries when source SVG rings cannot represent a component."""
    bw, bh, mask = region.bw, region.bh, region.mask
    edges = {}
    def add(a, b):
        edges.setdefault(a, []).append(b)
    for y in range(bh):
        for x in range(bw):
            i = y * bw + x
            if not mask[i]:
                continue
            if y == 0 or not mask[i-bw]: add((x, y), (x+1, y))
            if x+1 == bw or not mask[i+1]: add((x+1, y), (x+1, y+1))
            if y+1 == bh or not mask[i+bw]: add((x+1, y+1), (x, y+1))
            if x == 0 or not mask[i-1]: add((x, y+1), (x, y))
    rings = []
    while edges:
        start = min(edges); point = start; ring = []
        while point in edges:
            ring.append((point[0]+region.bbox[0], point[1]+region.bbox[1]))
            targets = edges[point]
            next_point = targets.pop()
            if not targets:
                del edges[point]
            point = next_point
            if point == start:
                break
        if len(ring) >= 3: rings.append(tuple(ring))
    return tuple(rings)
def _vector_json(region) -> dict[str, object]:
    """W56: the true vector geometry of a region: the world ring, the holes, the area."""
    ring = [list(p) for p in region.rings[0]] if region.rings else []
    holes = [[list(p) for p in hole[0]] for hole in region.holes if hole]
    area = 0.0
    if len(ring) >= 3:
        from shapely.geometry import Polygon
        poly = Polygon([tuple(p) for p in ring])
        for hole in holes:
            if len(hole) >= 3:
                poly = poly.difference(Polygon([tuple(p) for p in hole]))
        area = abs(poly.area)
    return {"ring": ring, "holes": holes, "area": round(area, 3)}
def _region_json(regions) -> list[dict[str, object]]:
    return [{"id":r.rid,"color":"#%02x%02x%02x"%r.rgb,"type":r.mode,
             "angle":math.degrees(r.stitch_angle),"bbox":list(r.bbox),"area":r.area,
             "enabled":not r.is_background,"is_background":r.is_background,
             "shape_id":r.shape_id,"thumbnail":[[list(p) for p in ring]
             for ring in (r.outline or _mask_rings(r))],
             "vector":_vector_json(r)} for r in regions]
def _entry_exit_plan(plan, payload):
    """Move each selected region's first and last stitches to serialized handles."""
    settings=payload.get("regions",{}); stitches=list(plan.stitches)
    for region in plan.regions:
        item=settings.get(str(region.rid),{}) if isinstance(settings,dict) else {}
        old=item.get("bbox",region.bbox)
        for key,first in (("entry",True),("exit",False)):
            point=item.get(key)
            if not isinstance(point,(list,tuple)) or len(point)!=2: continue
            ids=[i for i,s in enumerate(stitches) if s.region_id==region.rid]
            if not ids: continue
            index=ids[0] if first else ids[-1]; stitch=stitches[index]
            x=region.bbox[0]+(float(point[0])-old[0])*region.bw/max(1,old[2]-old[0])
            y=region.bbox[1]+(float(point[1])-old[1])*region.bh/max(1,old[3]-old[1])
            stitches[index]=stitch._replace(**({"x0":x,"y0":y} if first else {"x1":x,"y1":y}))
    return replace(plan,stitches=tuple(stitches))
def _svg_mm_size(text: str, width: int, height: int) -> tuple[float, float]:
    """Use declared physical SVG dimensions, otherwise normalize long side to 90 mm."""
    root = ET.fromstring(_sanitize_svg(text)); units = {"mm": 1., "cm": 10., "in": 25.4,
                                       "pt": 25.4/72, "pc": 25.4/6}
    vals = []
    for key in ("width", "height"):
        match = re.fullmatch(r"\s*([0-9.]+)\s*(mm|cm|in|pt|pc)?\s*",
                             root.attrib.get(key, ""))
        vals.append(float(match[1])*units[match[2]] if match and match[2] else None)
    ratio = width/max(height, 1)
    if vals[0] and vals[1]: return vals[0], vals[1]
    long = vals[0] or vals[1]
    if long and vals[0]: return long, long/ratio
    if long: return long*ratio, long
    long = 90.0
    return (long, long/ratio) if ratio >= 1 else (long*ratio, long)
def _fitted_preview_svg(text: str) -> str:
    """W33: превью источника в координатах вписанного холста (те же единицы, что у стежков)."""
    doc = fit_document(load_svg(text))
    w, h = f"{doc.width:g}", f"{doc.height:g}"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">']
    for shape in doc.shapes:
        r, g, b = shape.rgb
        d = " ".join("M" + " L".join(f"{x:.3f},{y:.3f}" for x, y in ring) + " Z"
                     for poly in shape.polygons for ring in (poly,) if len(ring) >= 3)
        if d:
            parts.append(f'<path d="{d}" fill="rgb({r},{g},{b})" fill-rule="{shape.fill_rule}"/>')
    parts.append("</svg>")
    return "".join(parts)


def load_file(state: ApiState, payload: dict[str, object]) -> dict[str, object]:
    """Plan an uploaded SVG/PNG and return source preview and editable regions."""
    state.rendered, state.last_plan, state.last_tech = b"", None, {}  # W27: без остатков прошлого файла
    state.snapshot = None
    state.source_text = ""  # W35: контуры прошлого файла не должны пережить новую загрузку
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
        text = _sanitize_svg(data.decode("utf-8-sig"))
        plan = plan_embroidery(text, cfg)
        physical_size = _svg_mm_size(text, plan.width, plan.height)
        data = text.encode("utf-8")
        state.source_text = text  # W35
        mime = "image/svg+xml"
        preview_url = _data_url(_fitted_preview_svg(text).encode("utf-8"), mime)
    preview_url = None
    if mime == "image/png":
        long = 90.0; ratio = plan.width/max(plan.height, 1)
        physical_size = (long, long/ratio) if ratio >= 1 else (long*ratio, long)
    state.plan, state.filename = plan, name
    state.source_url = _data_url(data, mime)
    state.last_plan, state.last_tech = plan, {}
    state.machine_cache = None
    state.machine_mm_per_px = physical_size[0] / plan.width
    return {"filename": name, "width": plan.width, "height": plan.height,
            "width_mm": physical_size[0], "height_mm": physical_size[1],
            "preview": preview_url or state.source_url, "regions": _region_json(plan.regions),
            "palette": ["#%02x%02x%02x" % c for c in plan.palette]}
def _png_bytes(plan: StitchPlan, material: str, texture: str,
               width_mm: float, height_mm: float, final: bool, cancel=None,
               layer: str = "full") -> bytes:
    out_w, out_h = max(1, round(width_mm*10)), max(1, round(height_mm*10))
    limit = 1000 if final else 680
    factor = max(1.0, limit/max(out_w,out_h)) if final else min(1.0,limit/max(out_w,out_h))
    out_w, out_h = round(out_w*factor), round(out_h*factor)
    scale = max(1.1, out_w/plan.width, out_h/plan.height)
    w, h, rgba = render_plan(plan, RenderConfig(scale=scale, padding=8,
                      material=material, texture=texture, recessed_base=False, layer=layer), cancel)
    if (w, h) != (out_w, out_h):
        rgba = resize_nn(w, h, rgba, out_w, out_h)
        w, h = out_w, out_h
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "render.png"
        write_png_rgba(path, w, h, rgba)
        return path.read_bytes()
def _edited_plan_for_quality(state: ApiState, payload: dict[str, object],
                              quality: str) -> tuple[StitchPlan, float, float]:
    """Use exactly the same geometry, edited handles and sizing for preview and export."""
    base = state.plan
    width_mm = float(payload.get("width_mm", base.width * _plan_mm_per_px(base)))
    height_mm = float(payload.get("height_mm", base.height * _plan_mm_per_px(base)))
    factor = motif_quality_scale(width_mm, height_mm, quality)
    plan_payload = {**payload, "width_mm": width_mm * factor,
                    "height_mm": height_mm * factor, "final_quality": quality == "high"}
    plan = _entry_exit_plan(_render_plan(base, plan_payload, state.source_url), plan_payload)
    return plan, width_mm, height_mm


def _cached_machine(state: ApiState, plan: StitchPlan, mmpp: float) -> MachineExecutionPlan:
    """Reuse B only with the same immutable plan and effective physical scale."""
    cache = state.machine_cache
    if cache is not None and cache[0] is plan and cache[1].mm_per_px == mmpp:
        return cache[1]
    result = build_machine_plan(plan, mmpp)
    state.machine_cache = (plan, result)
    return result


def _settings(payload):
    return {k: v for k, v in payload.items() if k not in ("quality", "final_quality", "layer", "format", "drawing_v1")}


def _candidate(state, payload):
    d = payload["drawing_v1"]
    if not isinstance(d, dict) or set(d) != {"snapshot", "id", "rect", "rgb"}:
        raise ValueError("drawing_unsupported")
    saved = state.snapshot
    if not saved or saved[0] != d["snapshot"] or saved[1] != _settings(payload):
        raise ValueError("drawing_stale")
    _, _, base, plan, machine = saved
    local = copy(state)
    if local.plan is not base or local.last_plan is not plan or local.snapshot is not saved:
        raise ValueError("drawing_stale")
    local.snapshot = local.export_cache = None
    local.last_plan, updated = add_rectangle(plan, machine, payload, d)
    local.machine_cache = (local.last_plan, updated)
    if state.snapshot is not saved or state.plan is not base or state.last_plan is not plan:
        raise ValueError("drawing_stale")
    return local


def render(state, payload, cancel=None):
    if "drawing_v1" not in payload:
        return _render(state, payload, cancel)
    saved = state.snapshot
    local = _candidate(state, payload)
    result = _render(local, payload, cancel)
    data = plan_data(local)
    r = data["regions"][-1]
    data["source"].append(dict(color=r["color"], fill_rule="nonzero", background=False, polygons=r["thumbnail"]))
    if cancel and cancel():
        raise RenderCancelled("render")
    if saved is not state.snapshot or state.plan is not local.plan:
        raise ValueError("drawing_stale")
    result["drawing_result_v1"] = dict(snapshot=saved[0], id="draw-1", shape_id=r["shape_id"], rid=r["id"],
                                       plan_data=data)
    return result


def _render(state: ApiState, payload: dict[str, object], cancel=None) -> dict[str, object]:
    """Render an edited plan and return PNG data, regions and machine tech metrics."""
    if state.plan is None:
        raise ValueError("load a design first")
    if cancel is not None and cancel():
        raise RenderCancelled("render")
    quality = str(payload.get("quality", "high" if payload.get("final_quality") else "fast"))
    layer = str(payload.get("layer", "full"))  # W26: слой из переключателей UI
    if layer not in _LAYERS:
        raise ValueError(f"unknown layer: {layer}")
    base = state.plan
    if "drawing_v1" in payload:
        quality, plan = "high", state.last_plan
        width_mm = plan.width * state.machine_mm_per_px
        height_mm = float(payload.get("height_mm", plan.height * state.machine_mm_per_px))
    else:
        plan, width_mm, height_mm = _edited_plan_for_quality(state, payload, quality)
    png = _png_bytes(plan, str(payload.get("material", "rayon")),
                     str(payload.get("texture", "silky")), width_mm, height_mm,
                     quality == "high", cancel, layer)
    mmpp = width_mm/plan.width
    machine = _cached_machine(state, plan, mmpp)
    nst, _, stops, trims = machine.counts()
    tech = tech_summary(plan, mmpp, nst, trims, stops, machine.thread_units / 10000.0)
    if state.plan is not base or (cancel and cancel()):
        raise RenderCancelled("render")
    state.snapshot = None
    state.rendered, state.last_plan, state.last_tech = png, plan, tech
    state.machine_mm_per_px = mmpp
    if quality == "high" and state.source_text and "drawing_v1" not in payload:
        state.snapshot = (uuid4().hex, deepcopy(_settings(payload)), base, plan, machine)
    return {"preview": _data_url(png, "image/png"), "width": plan.width,
            "height": plan.height,
            "quality": quality,
            "regions": _region_json(plan.regions), "tech": tech,
            "layer": layer, "stats": {"skipped": plan.stats.get("skipped", [])}}
_MACHINE_FORMAT = ("kind", "x0", "y0", "x1", "y1", "color", "region",
                   "stitch_kind", "via", "tie", "hidden")


def _machine_items(machine: MachineExecutionPlan) -> list[list[object]]:
    """Real B events, 0.1 mm, design-center origin and Y up; no invented travel."""
    items: list[list[object]] = []
    x = y = 0
    for e in machine.events:
        if isinstance(e, Penetration):
            kind = "underlay" if e.kind == KIND_UNDERLAY else "stitch"
            items.append([kind, x, y, e.x, e.y, e.color_id, e.region_id,
                          e.kind, e.via, e.tie, e.hidden])
            x, y = e.x, e.y
        elif isinstance(e, Jump):
            items.append(["jump", x, y, e.x, e.y, e.color_id, e.region_id,
                          None, None, False, False])
            x, y = e.x, e.y
        elif isinstance(e, Trim):
            items.append(["trim", x, y, x, y, None, None, None, None, False, False])
        elif isinstance(e, ColorChange):
            items.append(["color", x, y, x, y, e.color_id, None, None, None, False, False])
    return items


def dst_preview(state: ApiState, payload: dict[str, object]) -> dict[str, object]:
    """Exact high-quality machine preview, constructed once directly from B."""
    if state.plan is None:
        raise ValueError("load a design first")
    if "drawing_v1" in payload:
        machine = _candidate(state, payload).machine_cache[1]
    else:
        plan, width_mm, _ = _edited_plan_for_quality(state, payload, "high")
        machine = build_machine_plan(plan, width_mm / plan.width)
    paths, events = [], []
    for item in _machine_items(machine):
        record = dict(zip(_MACHINE_FORMAT, item))
        if record["kind"] in ("stitch", "underlay"):
            paths.append({**record, "kind": record["stitch_kind"]})
            record["kind"] = "stitch"
        events.append(record)
    _, record_jumps, stops, trims = machine.counts()
    return {"stitches": paths, "events": events, "jumps": record_jumps - 3 * trims,
            "dst_jump_records": record_jumps, "trims": trims, "color_changes": stops,
            "bounds_01mm": machine.bounds, "needle_bounds_01mm": machine.needle_bounds,
            "end_01mm": machine.end_xy, "mm_per_px": machine.mm_per_px}


def _pt(x: float, y: float) -> list[float]:
    """Округлить точку до 0.01 для компактного JSON."""
    return [round(x, 2), round(y, 2)]
def _source_polylines(text: str, kx: float = 1.0, ky: float = 1.0) -> list[dict[str, object]]:
    """W35: исходные контуры SVG в координатах вписанного холста (как у стежков); kx/ky — W40."""
    if not text:
        return []
    doc = fit_document(load_svg(text))
    return [{"color": "#%02x%02x%02x" % shape.rgb, "fill_rule": shape.fill_rule,
             "background": shape.is_background,
             "polygons": [[[round(x * kx, 3), round(y * ky, 3)] for x, y in ring]
                          for ring in shape.polygons if len(ring) >= 3]}
            for shape in doc.shapes]
def _stitch_items(plan: StitchPlan) -> list[list[object]]:
    """Стежки в порядке шитья; разрыв больше порога между концами соседних стежков — jump.

    W2B.1: порог 2.2 мм в клетках через масштаб самого плана."""
    jump_px = 2.2 / _plan_mm_per_px(plan)
    out: list[list[object]] = []
    end = None
    for s in plan.stitches:
        if end is not None and math.hypot(s.x0 - end[0], s.y0 - end[1]) > jump_px:
            out.append(["jump", *_pt(*end), *_pt(s.x0, s.y0), s.color_id, s.region_id])
        kind = "underlay" if s.kind == KIND_UNDERLAY else "stitch"
        out.append([kind, *_pt(s.x0, s.y0), *_pt(s.x1, s.y1), s.color_id, s.region_id])
        end = (s.x1, s.y1)
    return out
def _plan_steps(state: ApiState) -> list[dict[str, object]]:
    """W35: 4 шага прогресса 1/4 SVG -> 2/4 Regions -> 3/4 Stitches -> 4/4 Route."""
    plan = state.plan
    done = [plan is not None, bool(plan and plan.regions), bool(plan and plan.stitches),
            bool(state.last_tech)]
    names = ["SVG", "Regions", "Stitches", "Route"]
    return [{"text": f"{i}/4 {name}", "done": ok}
            for i, (name, ok) in enumerate(zip(names, done), 1)]
def plan_data(state: ApiState) -> dict[str, object]:
    """W35: JSON для клиентского Canvas: контуры, регионы, стежки, цвета и прогресс."""
    if state.plan is None:
        raise ValueError("load a design first")
    base = state.plan
    # W40: после «Пересчитать» показываем последний расчёт (с правками); контуры — в его масштабе
    plan = state.last_plan or base
    kx, ky = plan.width / max(1, base.width), plan.height / max(1, base.height)
    mmpp = state.machine_mm_per_px if state.last_plan is plan and state.machine_mm_per_px else _plan_mm_per_px(plan)
    machine = _cached_machine(state, plan, mmpp)
    extra = {}
    saved = state.snapshot
    if saved and saved[2] is base and saved[3] is plan:
        try:
            cid = thread(plan, machine)
            extra["drawing_base_v1"] = dict(snapshot=saved[0], last_rgb="#%02x%02x%02x" % plan.palette[cid])
        except ValueError:
            pass
    return {**extra, "filename": state.filename, "width": plan.width, "height": plan.height,
            "palette": ["#%02x%02x%02x" % c for c in plan.palette],
            "source": _source_polylines(state.source_text, kx, ky),
            "regions": _region_json(plan.regions),
            "stitch_format": ["kind", "x0", "y0", "x1", "y1", "color", "region"],
            "stitches": _stitch_items(plan),
            "machine_format": _MACHINE_FORMAT, "machine_events": _machine_items(machine),
            "machine_mm_per_px": machine.mm_per_px, "machine_bounds_01mm": machine.bounds,
            "machine_end_01mm": machine.end_xy, "progress": _plan_steps(state)}
def export(state: ApiState, payload: dict[str, object], cancel=None) -> dict[str, object]:
    """Generate an embroidery file or operator text sheet as base64."""
    if "drawing_v1" in payload:
        original, saved = state, state.snapshot
        state = _candidate(state, payload)
    # W47: план уже рассчитан для тех же параметров (plan и last_plan — те же объекты) — повторный рендер не нужен
    ckey = repr(sorted((k, str(v)) for k, v in payload.items() if k != "format"))
    cache = getattr(state, "export_cache", None)
    fresh = bool(cache) and cache[0] == ckey and cache[1] is state.plan and cache[2] is state.last_plan
    if not (fresh and state.last_plan is not None):
        _render(state, {**payload, "quality": "high", "final_quality": True}, cancel)
        state.export_cache = (ckey, state.plan, state.last_plan)
    plan, kind = state.last_plan, str(payload.get("format", "DST")).upper()
    mmpp = float(payload.get("width_mm", plan.width*_plan_mm_per_px(plan)))/plan.width
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / ("output." + kind.lower())
        if kind == "DST":
            export_dst(plan, path, mmpp)
        elif kind == "PES":
            export_pes(plan, path, mmpp, label=Path(state.filename).stem.upper())
        elif kind == "EXP":
            export_exp(plan, path, mmpp)
        elif kind == "PNG":
            path.write_bytes(state.rendered)
        elif kind == "TXT":
            text = state.last_tech
            path.write_text("\n".join(f"{k}: {v}" for k, v in text.items()) + "\n",
                            encoding="utf-8", newline="\n")
        else:
            raise ValueError("format must be DST, PES, EXP, PNG or TXT")
        data = path.read_bytes()
    if "drawing_v1" in payload and (original.snapshot is not saved or original.plan is not state.plan):
        raise ValueError("drawing_stale")
    return {"filename": Path(state.filename).stem + "." + kind.lower(),
            "data": base64.b64encode(data).decode("ascii"), "bytes": len(data)}
