"""Fallback digitizing and physical-size helpers."""
from __future__ import annotations
import math
from typing import TYPE_CHECKING, Any
if TYPE_CHECKING:
    from src.embroidery.regions import Region
from src.embroidery.regions import LEGACY_MM_PER_PX, PhysicalScale
from src.embroidery.satin import Stitch, KIND_SATIN
def scale_for_width(svg_width: float, target_mm: float = 70.0) -> float:
    """Return working pixels per SVG unit at 10 pixels per millimeter."""
    if svg_width <= 0 or target_mm <= 0:
        raise ValueError("widths must be positive")
    return target_mm * 10.0 / svg_width
def centerline_stitches(reg: Region, width: float,
                        scale: PhysicalScale | None = None) -> list[Stitch]:
    """Sew adjacent pixels along the dominant axis of a tiny satin component.

    ``width`` is in grid cells (generator space). The minimum-width floor is a
    physical value converted through ``scale`` (legacy default when omitted,
    the documented compatibility entry point for direct callers)."""
    scale = scale or PhysicalScale(LEGACY_MM_PER_PX)
    x0, y0 = reg.bbox[:2]
    ax, ay = math.cos(reg.major_angle), math.sin(reg.major_angle)
    pixels = [(x, y) for y in range(reg.bh) for x in range(reg.bw)
              if reg.mask[y * reg.bw + x]]
    pixels.sort(key=lambda p: (p[0] * ax + p[1] * ay, p[1], p[0]))
    hops = [(a, b) for a, b in zip(pixels, pixels[1:])
            if math.hypot(b[0] - a[0], b[1] - a[1]) <= 1.5]
    sw = max(scale.cells(0.65 * LEGACY_MM_PER_PX), width)
    # W2C: merge pixel hops into runs of at least the plan debris-filter length
    # (0.4 mm) so a hairline feature sews as a centreline run instead of
    # per-pixel micro-hops that the plan filter would erase.
    target = scale.cells(0.4)
    result: list[Stitch] = []
    def _emit(p, q) -> None:
        result.append(Stitch(x0+p[0]+.5, y0+p[1]+.5, x0+q[0]+.5, y0+q[1]+.5,
                             reg.color_id, KIND_SATIN, sw, reg.rid))
    start = end = None
    run = 0.0
    for a, b in hops:
        step = math.hypot(b[0] - a[0], b[1] - a[1])
        if start is None or a != end:
            if start is not None and end != start:
                _emit(start, end)
            start, end, run = a, b, step
        else:
            end, run = b, run + step
        if run >= target:
            _emit(start, end)
            start = end = None
            run = 0.0
    if start is not None and end != start:
        _emit(start, end)
    return result
FABRIC_PRESETS = {
    "felt_chevron": (0.75, 0.18),
    "cotton_twill": (0.45, 0.10),
    "knit_fleece": (0.95, 0.28),
}
def fabric_compensation(cfg: Any) -> tuple[float, float]:
    """Return pull/push millimeters for a named material or preset."""
    aliases = {"felt": "felt_chevron", "chevron": "felt_chevron",
               "cotton": "cotton_twill", "twill": "cotton_twill",
               "knit": "knit_fleece", "fleece": "knit_fleece",
               "rayon": "cotton_twill"}
    name = getattr(cfg, "fabric", cfg.material)
    name = aliases.get(name, name)
    try:
        return FABRIC_PRESETS[name]
    except KeyError as exc:
        raise ValueError(f"unknown fabric preset: {name}") from exc
def _push_compensate(stitches: list[Stitch], mm: float,
                     scale: PhysicalScale | float) -> list[Stitch]:
    """Shorten each stitch along its axis, capped at twenty percent.

    ``scale`` is a PhysicalScale; a bare float is accepted as legacy mm_per_px
    for existing direct callers."""
    import math
    if not isinstance(scale, PhysicalScale):
        scale = PhysicalScale(scale)
    result = []
    for stitch in stitches:
        dx, dy = stitch.x1 - stitch.x0, stitch.y1 - stitch.y0
        length = math.hypot(dx, dy)
        cut = min(scale.cells(mm), length * 0.2)
        if length > 1e-9 and cut > 0:
            ux, uy = dx / length, dy / length
            stitch = stitch._replace(x0=stitch.x0 + ux * cut,
                                     y0=stitch.y0 + uy * cut,
                                     x1=stitch.x1 - ux * cut,
                                     y1=stitch.y1 - uy * cut)
        result.append(stitch)
    return result


def classify_auto_region(region: Region, scale: PhysicalScale | None = None) -> str:
    """Classify regions and suppress pixel-scale seams before satin digitizing.

    Thresholds are physical (mm/mm2) through ``scale``; ``scale=None`` is the
    legacy compatibility entry point used by existing direct callers."""
    scale = scale or PhysicalScale(LEGACY_MM_PER_PX)
    L = LEGACY_MM_PER_PX
    if region.is_background or region.max_dist<=scale.cells(.6*L): return "disabled"
    short,long=min(region.bw,region.bh),max(region.bw,region.bh)
    fill=region.area/max(1,region.bw*region.bh)
    light=min(region.rgb)>=238
    white_seam=light and region.max_dist<=scale.cells(3.0*L) and (short<=scale.cells(8*L) or fill<=.18)
    if white_seam: return "disabled"
    if region.max_dist<=scale.cells(2.5*L) and region.area>scale.area_cells(30*L*L): return "bean_outline"
    if short<=scale.cells(12*L) or (short<=scale.cells(24*L) and long>=short*4): return "satin_straight"
    return ("tatami" if (region.area>=scale.area_cells(4200*L*L) or fill>=.76
                         or region.max_dist>=scale.cells(9*L)) else "satin_curved")

def digitize_region(reg: Region, cfg: Any) -> list[Stitch]:
    """Generate compensated stitches with a centerline fallback.

    W2B conversion boundary: ``cfg`` physical lengths (mm) are converted to grid
    cells exactly once here, through the plan scale; generators stay cell-space."""
    from types import SimpleNamespace
    scale = getattr(cfg, "scale", None)
    if not isinstance(scale, PhysicalScale):
        scale = PhysicalScale(cfg.mm_per_px,
                              getattr(cfg, "scale_provenance", "assumed"))
    pull_mm, push_mm = fabric_compensation(cfg)
    cfg = SimpleNamespace(**vars(cfg))
    cfg.pull_comp = scale.cells(pull_mm)
    cfg.tatami_pitch = scale.cells(cfg.tatami_pitch)
    cfg.tatami_len = scale.cells(cfg.tatami_len)
    cfg.tatami_width = scale.cells(cfg.tatami_width)
    cfg.satin_pitch = scale.cells(cfg.satin_pitch)
    cfg.satin_width = scale.cells(cfg.satin_width)
    cfg.underlay_pitch = scale.cells(cfg.underlay_pitch)
    cfg.motif_pitch = scale.cells(cfg.motif_pitch)
    from src.embroidery.motifs import MOTIFS
    from src.embroidery.tatami import (generate_bean_outline, generate_motif_tatami,
        generate_satin_dot, generate_tatami, generate_underlay)
    from src.embroidery.satin import generate_curved_satin, generate_straight_satin
    from src.embroidery.planner import _merge_motif_stitches
    if reg.mode in MOTIFS:
        raw = generate_motif_tatami(reg, reg.mode, cfg.motif_pitch, cfg.tatami_width,
                                    scale=scale)
        if raw:
            return _push_compensate(_merge_motif_stitches(raw, scale=scale), push_mm, scale)
    if reg.mode == "bean_outline":
        bean = generate_bean_outline(reg, pitch=scale.cells(3.0 * LEGACY_MM_PER_PX),
                                     width=scale.cells(0.8 * LEGACY_MM_PER_PX))
        return _push_compensate(_merge_motif_stitches(bean, bean=True, scale=scale), push_mm, scale)
    if reg.mode == "satin_dot":
        dot = generate_satin_dot(reg, width=scale.cells(1.2 * LEGACY_MM_PER_PX))
        return _push_compensate(dot, push_mm, scale)
    out = generate_underlay(reg, cfg.underlay_pitch, cfg.tatami_len,
                            cfg.tatami_width, scale=scale) if cfg.underlay else []
    if reg.mode == "tatami":
        out.extend(generate_tatami(reg, cfg.tatami_pitch, cfg.tatami_len,
            cfg.tatami_stagger, cfg.pull_comp, cfg.tatami_width, scale=scale))
    elif reg.mode == "satin_curved":
        out.extend(generate_curved_satin(reg, cfg.satin_pitch, cfg.pull_comp,
                                         cfg.satin_width, scale=scale))
    else:
        out.extend(generate_straight_satin(reg, cfg.satin_pitch, cfg.pull_comp,
                                           cfg.satin_width, scale=scale))
    if not out and reg.mode.startswith("satin_"):
        out = centerline_stitches(reg, cfg.satin_width, scale)
    return _push_compensate(out, push_mm, scale)


def fit_transform(x0: float, y0: float, x1: float, y1: float, width: float, height: float,
                  margin: float) -> tuple[float, float, float]:
    """W11: масштаб k и сдвиг (dx, dy): bbox вписан в холст с полем margin и отцентрирован."""
    bw, bh = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    k = min(width * (1 - 2 * margin) / bw, height * (1 - 2 * margin) / bh)
    return k, (width - bw * k) / 2 - x0 * k, (height - bh * k) / 2 - y0 * k
