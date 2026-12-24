"""Fallback digitizing and physical-size helpers."""
from __future__ import annotations
import math
from typing import TYPE_CHECKING, Any
if TYPE_CHECKING:
    from src.embroidery.regions import Region
from src.embroidery.satin import Stitch, KIND_SATIN
def scale_for_width(svg_width: float, target_mm: float = 70.0) -> float:
    """Return working pixels per SVG unit at 10 pixels per millimeter."""
    if svg_width <= 0 or target_mm <= 0:
        raise ValueError("widths must be positive")
    return target_mm * 10.0 / svg_width
def centerline_stitches(reg: Region, width: float) -> list[Stitch]:
    """Sew adjacent pixels along the dominant axis of a tiny satin component."""
    x0, y0 = reg.bbox[:2]
    ax, ay = math.cos(reg.major_angle), math.sin(reg.major_angle)
    pixels = [(x, y) for y in range(reg.bh) for x in range(reg.bw)
              if reg.mask[y * reg.bw + x]]
    pixels.sort(key=lambda p: (p[0] * ax + p[1] * ay, p[1], p[0]))
    result = []
    for a, b in zip(pixels, pixels[1:]):
        if math.hypot(b[0] - a[0], b[1] - a[1]) <= 1.5:
            result.append(Stitch(x0+a[0]+.5, y0+a[1]+.5,
                                 x0+b[0]+.5, y0+b[1]+.5,
                                 reg.color_id, KIND_SATIN, max(.65, width), reg.rid))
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
                     mm_per_px: float) -> list[Stitch]:
    """Shorten each stitch along its axis, capped at twenty percent."""
    import math
    result = []
    for stitch in stitches:
        dx, dy = stitch.x1 - stitch.x0, stitch.y1 - stitch.y0
        length = math.hypot(dx, dy)
        cut = min(mm / mm_per_px, length * 0.2)
        if length > 1e-9 and cut > 0:
            ux, uy = dx / length, dy / length
            stitch = stitch._replace(x0=stitch.x0 + ux * cut,
                                     y0=stitch.y0 + uy * cut,
                                     x1=stitch.x1 - ux * cut,
                                     y1=stitch.y1 - uy * cut)
        result.append(stitch)
    return result


def classify_auto_region(region: Region) -> str:
    """Classify regions and suppress pixel-scale seams before satin digitizing."""
    if region.is_background or region.max_dist<=.6: return "disabled"
    short,long=min(region.bw,region.bh),max(region.bw,region.bh)
    fill=region.area/max(1,region.bw*region.bh)
    light=min(region.rgb)>=238
    white_seam=light and region.max_dist<=3.0 and (short<=8 or fill<=.18)
    if white_seam: return "disabled"
    if region.max_dist<=2.5 and region.area>30: return "bean_outline"
    if short<=12 or (short<=24 and long>=short*4): return "satin_straight"
    return "tatami" if region.area>=4200 or fill>=.76 or region.max_dist>=9 else "satin_curved"

def digitize_region(reg: Region, cfg: Any) -> list[Stitch]:
    """Generate compensated stitches with a centerline fallback."""
    from types import SimpleNamespace
    pull_mm, push_mm = fabric_compensation(cfg)
    cfg = SimpleNamespace(**vars(cfg))
    cfg.pull_comp = pull_mm / cfg.mm_per_px
    from src.embroidery.motifs import MOTIFS
    from src.embroidery.tatami import (generate_bean_outline, generate_motif_tatami,
        generate_satin_dot, generate_tatami, generate_underlay)
    from src.embroidery.satin import generate_curved_satin, generate_straight_satin
    from src.embroidery.planner import _merge_motif_stitches
    if reg.mode in MOTIFS:
        raw = generate_motif_tatami(reg, reg.mode, cfg.motif_pitch, cfg.tatami_width)
        if raw:
            return _push_compensate(_merge_motif_stitches(raw), push_mm, cfg.mm_per_px)
    if reg.mode == "bean_outline":
        return _push_compensate(_merge_motif_stitches(generate_bean_outline(reg), bean=True),
                                push_mm, cfg.mm_per_px)
    if reg.mode == "satin_dot":
        return _push_compensate(generate_satin_dot(reg), push_mm, cfg.mm_per_px)
    out = generate_underlay(reg, cfg.underlay_pitch, cfg.tatami_len,
                            cfg.tatami_width) if cfg.underlay else []
    if reg.mode == "tatami":
        out.extend(generate_tatami(reg, cfg.tatami_pitch, cfg.tatami_len,
            cfg.tatami_stagger, cfg.pull_comp, cfg.tatami_width))
    elif reg.mode == "satin_curved":
        out.extend(generate_curved_satin(reg, cfg.satin_pitch, cfg.pull_comp,
                                         cfg.satin_width))
    else:
        out.extend(generate_straight_satin(reg, cfg.satin_pitch, cfg.pull_comp,
                                           cfg.satin_width))
    if not out and reg.mode.startswith("satin_"):
        out = centerline_stitches(reg, cfg.satin_width)
    return _push_compensate(out, push_mm, cfg.mm_per_px)


def fit_transform(x0: float, y0: float, x1: float, y1: float, width: float, height: float,
                  margin: float) -> tuple[float, float, float]:
    """W11: масштаб k и сдвиг (dx, dy): bbox вписан в холст с полем margin и отцентрирован."""
    bw, bh = max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)
    k = min(width * (1 - 2 * margin) / bw, height * (1 - 2 * margin) / bh)
    return k, (width - bw * k) / 2 - x0 * k, (height - bh * k) / 2 - y0 * k
